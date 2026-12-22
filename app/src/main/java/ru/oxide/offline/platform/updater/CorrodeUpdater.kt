package ru.oxide.offline.platform.updater

import ru.oxide.offline.UpdateInstallReceiver

import android.app.Activity
import android.app.AlertDialog
import android.app.PendingIntent
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/** Android update transport and installation flow. */
class CorrodeUpdater(
    private val activity: Activity,
    private val statusCallback: (String) -> Unit
) {
    @Volatile private var updateCheckInProgress = false

    private fun compareVersions(first: String, second: String): Int {
        val a = first.split(".").map { it.toIntOrNull() ?: 0 }
        val b = second.split(".").map { it.toIntOrNull() ?: 0 }
        for (i in 0 until maxOf(a.size, b.size)) {
            val difference = (a.getOrElse(i) { 0 }).compareTo(b.getOrElse(i) { 0 })
            if (difference != 0) return difference
        }
        return 0
    }

    private fun setUpdateStatus(message: String) { statusCallback(message) }

    fun checkForUpdates(silent: Boolean = false) {
        if (updateCheckInProgress) return
        updateCheckInProgress = true
        if (!silent) setUpdateStatus("Проверяю наличие обновлений…")
        Thread {
            var connection: HttpURLConnection? = null
            try {
                // A unique query string prevents stale update.json responses from CDN/device caches.
                val manifestUrl = "https://raw.githubusercontent.com/bradarsmii95-cpu/-2/android-offline-mvp/update.json?check=${System.currentTimeMillis()}"
                connection = (URL(manifestUrl).openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"
                    connectTimeout = 15000
                    readTimeout = 15000
                    useCaches = false
                    setRequestProperty("Cache-Control", "no-cache, no-store, max-age=0")
                    setRequestProperty("Pragma", "no-cache")
                    setRequestProperty("User-Agent", "CORRODE-Android-Updater")
                }
                if (connection.responseCode !in 200..299) {
                    if (!silent) setUpdateStatus("Не удалось проверить обновления (HTTP ${connection.responseCode}).")
                    return@Thread
                }
                val release = JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
                val latest = release.optString("version").trim()
                val current = activity.packageManager.getPackageInfo(activity.packageName, 0).versionName ?: "0.0.0"
                if (latest.isBlank()) {
                    if (!silent) setUpdateStatus("Сервер обновлений вернул пустой номер версии.")
                    return@Thread
                }
                if (compareVersions(latest, current) <= 0) {
                    if (!silent) setUpdateStatus("Последняя версия: $current (сервер: $latest)")
                    return@Thread
                }
                val apkUrl = release.optString("apk_url").trim()
                activity.runOnUiThread {
                    if (activity.isFinishing || activity.isDestroyed) return@runOnUiThread
                                        setUpdateStatus("Доступно обновление $latest")
                    val builder = AlertDialog.Builder(activity)
                        .setTitle("Доступна новая версия")
                        .setMessage("Установлена версия $current. Доступна версия $latest.")
                        .setNegativeButton("Позже", null)
                    if (apkUrl.startsWith("https://")) {
                        builder.setPositiveButton("Обновить") { _, _ -> downloadUpdate(apkUrl, latest) }
                    } else {
                        builder.setPositiveButton("Понятно", null)
                            .setMessage("Версия $latest найдена, но APK пока не прикреплён к релизу.")
                    }
                    builder.show()
                }
            } catch (error: Exception) {
                if (!silent) setUpdateStatus("Ошибка проверки: ${error.javaClass.simpleName}: ${error.message ?: "нет подробностей"}")
            } finally {
                connection?.disconnect()
                updateCheckInProgress = false
            }
        }.start()
    }

    private fun downloadUpdate(apkUrl: String, latest: String) {
        if (updateCheckInProgress) return
        updateCheckInProgress = true
        setUpdateStatus("Загружаю обновление $latest…")
        Thread {
            var apkConnection: HttpURLConnection? = null
            try {
                apkConnection = (URL(apkUrl).openConnection() as HttpURLConnection).apply {
                    connectTimeout = 15000
                    readTimeout = 30000
                    instanceFollowRedirects = true
                    setRequestProperty("User-Agent", "Mini-RUST-Android")
                }
                val apkFile = java.io.File(activity.cacheDir, "oxide-update.apk")
                apkConnection.inputStream.use { input ->
                    apkFile.outputStream().use { output -> input.copyTo(output) }
                }
                if (apkFile.length() < 100_000L) {
                    apkFile.delete()
                    setUpdateStatus("Файл обновления повреждён или слишком мал.")
                    return@Thread
                }
                @Suppress("DEPRECATION")
                val archiveFlags = if (Build.VERSION.SDK_INT >= 28)
                    android.content.pm.PackageManager.GET_SIGNING_CERTIFICATES
                else android.content.pm.PackageManager.GET_SIGNATURES
                val archiveInfo = activity.packageManager.getPackageArchiveInfo(apkFile.absolutePath, archiveFlags)
                if (archiveInfo == null || archiveInfo.packageName != activity.packageName) {
                    apkFile.delete()
                    setUpdateStatus("APK не распознан или предназначен для другого приложения.")
                    return@Thread
                }
                @Suppress("DEPRECATION")
                val installedInfo = activity.packageManager.getPackageInfo(activity.packageName, archiveFlags)
                @Suppress("DEPRECATION")
                val archiveVersion = if (Build.VERSION.SDK_INT >= 28) archiveInfo.longVersionCode else archiveInfo.versionCode.toLong()
                @Suppress("DEPRECATION")
                val installedVersion = if (Build.VERSION.SDK_INT >= 28) installedInfo.longVersionCode else installedInfo.versionCode.toLong()
                if (archiveVersion <= installedVersion) {
                    apkFile.delete()
                    setUpdateStatus("Скачанный APK не новее установленного.")
                    return@Thread
                }
                val signaturesMatch = if (Build.VERSION.SDK_INT >= 28) {
                    val installedSigners = installedInfo.signingInfo?.apkContentsSigners?.map { it.toCharsString() }?.toSet()
                    val archiveSigners = archiveInfo.signingInfo?.apkContentsSigners?.map { it.toCharsString() }?.toSet()
                    installedSigners != null && installedSigners == archiveSigners
                } else {
                    @Suppress("DEPRECATION")
                    installedInfo.signatures?.map { it.toCharsString() }?.toSet() ==
                        archiveInfo.signatures?.map { it.toCharsString() }?.toSet()
                }
                if (!signaturesMatch) {
                    apkFile.delete()
                    setUpdateStatus("Подпись APK отличается. Поверх установленной версии обновить нельзя.")
                    return@Thread
                }
                activity.runOnUiThread { installDownloadedUpdate(apkFile) }
            } catch (_: Exception) {
                setUpdateStatus("Ошибка загрузки обновления. Проверь интернет и попробуй ещё раз.")
            } finally {
                apkConnection?.disconnect()
                updateCheckInProgress = false
            }
        }.start()
    }

    private fun installDownloadedUpdate(apkFile: java.io.File) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !activity.packageManager.canRequestPackageInstalls()) {
            setUpdateStatus("Разреши установку приложений для этого приложения, затем нажми обновление ещё раз.")
            activity.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${activity.packageName}")) )
            return
        }
        try {
            val installer = activity.packageManager.packageInstaller
            val params = android.content.pm.PackageInstaller.SessionParams(
                android.content.pm.PackageInstaller.SessionParams.MODE_FULL_INSTALL
            ).apply {
                setAppPackageName(activity.packageName)
                setSize(apkFile.length())
            }
            val sessionId = installer.createSession(params)
            installer.openSession(sessionId).use { session ->
                apkFile.inputStream().use { input ->
                    session.openWrite("oxide-update.apk", 0, apkFile.length()).use { output ->
                        input.copyTo(output)
                        session.fsync(output)
                    }
                }
                val callback = Intent(activity, UpdateInstallReceiver::class.java)
                val pending = PendingIntent.getBroadcast(
                    activity, sessionId, callback,
                    PendingIntent.FLAG_UPDATE_CURRENT or
                        (if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
                )
                session.commit(pending.intentSender)
            }
            setUpdateStatus("APK загружен. Откроется системное подтверждение установки.")
        } catch (e: Exception) {
            setUpdateStatus("Ошибка запуска установки: ${e.javaClass.simpleName}: ${e.message ?: "нет подробностей"}")
        }
    }
}
