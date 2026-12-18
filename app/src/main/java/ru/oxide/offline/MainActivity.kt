package ru.oxide.offline

import android.app.Activity
import android.app.PendingIntent
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import android.os.Bundle
import android.graphics.Typeface
import android.graphics.BitmapFactory
import android.graphics.drawable.BitmapDrawable
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

class MainActivity : Activity() {
    private lateinit var store: GameStore
    private lateinit var content: LinearLayout
    private var page = "island"
    private var cardTone = 0
    private var updateStatus: TextView? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        try {
            hideSystemBars()
            store = GameStore(this)
            render()
        } catch (error: Throwable) {
            android.util.Log.e("OxideOffline", "Startup crash", error)
            val writer = java.io.StringWriter()
            error.printStackTrace(java.io.PrintWriter(writer))
            val details = writer.toString()
            val message = TextView(this).apply {
                text = "ОШИБКА ЗАПУСКА\n\n${error.javaClass.name}: ${error.message}\n\n$details"
                textSize = 13f
                setTextColor(0xFFFFFFFF.toInt())
                setPadding(32, 32, 32, 32)
            }
            val scroll = ScrollView(this).apply {
                setBackgroundColor(0xFF20272B.toInt())
                addView(message)
            }
            setContentView(scroll)
        }
    }

    override fun onResume() {
        super.onResume()
        hideSystemBars()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) hideSystemBars()
    }

    @Suppress("DEPRECATION")
    private fun hideSystemBars() {
        // WindowInsetsController can be null before DecorView is attached.
        // Legacy immersive flags are safe here and work across supported Android versions.
        window.decorView.systemUiVisibility = (
            View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                or View.SYSTEM_UI_FLAG_FULLSCREEN
                or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                or View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
            )
    }

    private fun loadBackground(resourceId: Int, alphaValue: Int): BitmapDrawable? {
        return try {
            val options = BitmapFactory.Options().apply {
                inSampleSize = 4
                inPreferredConfig = android.graphics.Bitmap.Config.RGB_565
            }
            val bitmap = BitmapFactory.decodeResource(resources, resourceId, options) ?: return null
            BitmapDrawable(resources, bitmap).apply {
                gravity = Gravity.FILL
                alpha = alphaValue
            }
        } catch (_: OutOfMemoryError) {
            null
        } catch (_: Exception) {
            null
        }
    }

    private fun tierHudBackground(): android.graphics.drawable.Drawable? {
        val resourceName = when (store.baseLevel()) {
            "wood" -> "home_wood"
            "stone" -> "home_stone"
            "metal" -> "home_iron"
            "hqm" -> "home_mwk"
            else -> "home_wood"
        }
        val resourceId = resources.getIdentifier(resourceName, "drawable", packageName)
        if (resourceId == 0) return null
        return loadBackground(resourceId, 150)
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun panel(color: Int = 0xFF343B40.toInt()): LinearLayout =
        LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(10), dp(14), dp(10))
            background = GradientDrawable().apply {
                setColor(color)
                cornerRadius = dp(16).toFloat()
            }
        }

    private fun label(text: String, size: Float = 15f, bold: Boolean = false, color: Int = 0xFFEAF0F2.toInt()): TextView =
        TextView(this).apply {
            this.text = text
            textSize = size
            setTextColor(color)
            if (bold) setTypeface(null, Typeface.BOLD)
            setPadding(dp(2), dp(5), dp(2), dp(5))
        }

    private fun button(text: String, selected: Boolean = false, transparent: Boolean = false, action: () -> Unit): Button =
        Button(this).apply {
            this.text = text
            isAllCaps = false
            textSize = 13f
            setTextColor(0xFFFFFFFF.toInt())
            background = GradientDrawable().apply {
                setColor(if (transparent) 0x00000000 else if (selected) 0xFF667C78.toInt() else 0xFF454D52.toInt())
                cornerRadius = dp(12).toFloat()
                if (transparent) setStroke(dp(1), 0x668FA7AD.toInt())
            }
            setOnClickListener { action() }
        }

    private fun render() {
        cardTone = 0
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            // Сильно приглушаем основной фон, чтобы он не спорил с отдельным HUD сверху.
            background = loadBackground(R.drawable.main_screen, 58)
                ?: GradientDrawable().apply { setColor(0xFF171D21.toInt()) }
            setPadding(dp(14), dp(12), dp(14), dp(8))
        }

        val header = panel(0xFF303A40.toInt())
        tierHudBackground()?.let { header.background = it }
        header.addView(label("🏝️ ОСТРОВ", 24f, true))
        header.addView(label("ВЫЖИВАНИЕ  ·  ОФЛАЙН 0.1.0", 11f, true, 0xFF8FA7AD.toInt()))
        header.addView(label("❤️  ${store.hp()} / 100       🏠  ${baseName(store.baseLevel())}", 14f, true, 0xFFB8D5D0.toInt()))
        header.addView(button("🔄 Проверить обновления", transparent = true) { checkForUpdates() })
        updateStatus = label("", 11f, false, 0xFFB8D5D0.toInt()).also { header.addView(it) }
        root.addView(header)

        val nav = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(0, dp(8), 0, dp(8))
        }
        listOf("🏝️ Остров" to "island", "🎒 Рюкзак" to "bag", "🛠️ Крафт" to "craft", "🏠 База" to "base").forEach { (title, key) ->
            nav.addView(button(title, page == key) { page = key; render() },
                LinearLayout.LayoutParams(0, dp(46), 1f).apply { setMargins(dp(2), 0, dp(2), 0) })
        }
        val scroll = ScrollView(this)
        content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, 0, 0, dp(18))
        }
        scroll.addView(content)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        root.addView(nav, LinearLayout.LayoutParams(-1, dp(58)))
        setContentView(root)

        when (page) {
            "bag" -> showBag()
            "craft" -> showCraft()
            "base" -> showBase()
            else -> showIsland()
        }
    }

    private fun card(title: String, subtitle: String? = null, body: LinearLayout.() -> Unit) {
        val tones = intArrayOf(0xFF353D43.toInt(), 0xFF39413F.toInt(), 0xFF414044.toInt(), 0xFF45413D.toInt(), 0xFF3B4148.toInt())
        val box = panel(tones[cardTone++ % tones.size])
        box.addView(label(title, 18f, true))
        if (subtitle != null) box.addView(label(subtitle, 13f, false, 0xFF9FB2B8.toInt()))
        box.body()
        content.addView(box, LinearLayout.LayoutParams(-1, -2).apply {
            setMargins(0, dp(5), 0, dp(7))
        })
    }

    private fun note(text: String) {
        content.addView(label(text, 14f, false, 0xFFCFDADD.toInt()))
    }

    private fun action(text: String, callback: () -> Unit) {
        content.addView(button(text) { callback() }, LinearLayout.LayoutParams(-1, dp(50)).apply {
            setMargins(0, dp(5), 0, dp(5))
        })
    }

    private fun showIsland() {
        card("🏝️ Берег", "Ты на острове. Здесь начинается твоя история.") {
            addView(label("Собирай материалы, развивай убежище и следи за запасами. Сохранение работает локально — интернет не нужен.", 14f))
        }

        card("🌾 Фарм ресурсов", "Время добычи сохраняется даже после закрытия приложения") {
            val started = store.farmStartedAt()
            if (started == 0L) {
                addView(button("⛏️ Начать сбор ресурсов") {
                    store.startFarm()
                    render()
                })
                addView(label("Минимум 10 секунд · максимум 60 минут за один заход", 12f, false, 0xFF9FB2B8.toInt()))
            } else {
                val elapsed = ((System.currentTimeMillis() / 1000L) - started).coerceIn(0L, 3600L)
                addView(label("Сбор продолжается: ${elapsed / 60} мин. ${elapsed % 60} сек.", 15f, true))
                addView(button("📦 Забрать добычу") {
                    val loot = store.claimFarm()
                    if (loot.isEmpty()) toast("Нужно подождать хотя бы 10 секунд")
                    else toast(loot.entries.joinToString(" · ") { (id, count) -> "${resourceName(id)} +$count" })
                    render()
                })
            }
        }
        card("🛣️ Дорога · бочки", "Вылазка на 1 минуту. После возвращения — отдых 5 минут.") {
            val now = System.currentTimeMillis() / 1000L
            val started = store.roadStartedAt()
            val readyAt = store.roadReadyAt()
            if (started > 0L) {
                val elapsed = (now - started).coerceAtLeast(0L)
                val remaining = (60L - elapsed).coerceAtLeast(0L)
                if (remaining > 0L) {
                    addView(label("Ты на дороге. До возвращения: $remaining сек.", 14f, true))
                    addView(label("Бочки вдоль трассы ещё не все собраны.", 12f, false, 0xFF9FB2B8.toInt()))
                } else {
                    addView(label("Вылазка завершена. Можно забрать добычу.", 14f, true))
                    addView(button("📦 Забрать добычу с дороги") {
                        val loot = store.claimRoad()
                        if (loot.isEmpty()) toast("Не удалось забрать добычу. Попробуй обновить экран.")
                        else toast(loot.entries.joinToString(" · ") { (id, count) -> "${resourceName(id)} +$count" })
                        render()
                    })
                }
            } else if (readyAt > now) {
                addView(label("Бочки ещё не восстановились. Отдых: ${readyAt - now} сек.", 14f, true))
            } else {
                addView(button("🛣 Выйти на дорогу · 1 минута") {
                    if (!store.startRoad()) toast("Дорога пока недоступна")
                    render()
                })
                addView(label("Добыча: скрап, ткань, топливо; шанс найти трубу, дорожный знак или зелёную карту.", 12f, false, 0xFF9FB2B8.toInt()))
            }
        }
        action("🎒 Открыть рюкзак") { page = "bag"; render() }
    }

    private fun showBag() {
        card("📦 Запасы", "Основные ресурсы") {
            addView(label("🪵 Дерево: ${store.amount("wood")}     🪨 Камень: ${store.amount("stone")}", 15f, true))
            addView(label("🧵 Ткань: ${store.amount("cloth")}     🔩 Скрап: ${store.amount("scrap")}", 15f, true))
            addView(label("🍖 Еда: ${store.amount("food")}     ⚙️ Металл: ${store.amount("metal")}", 15f, true))
            addView(label("💎 МВК: ${store.amount("hqm")}     ⛽ Топливо: ${store.amount("fuel")}", 15f, true))
        }
        card("🎒 Рюкзак", "Предметы и материалы") {
            val names = mapOf(
                "wood" to "Дерево", "stone" to "Камень", "cloth" to "Ткань",
                "scrap" to "Скрап", "metal" to "Металл", "hqm" to "МВК",
                "pipe" to "Труба", "keycard_green" to "Зелёная карта", "roadsign" to "Дорожный знак",
                "fuel" to "Топливо", "food" to "Еда", "bandage" to "Бинты",
                "pickaxe_stone" to "Каменная кирка", "ore_metal" to "Металлическая руда",
                "ore_hqm" to "МВК-руда"
            )
            val resourceIds = setOf("wood", "stone", "cloth", "scrap", "metal", "hqm", "fuel", "food")
            val items = store.inventory().filterKeys { it in names.keys && it !in resourceIds }
            if (items.isEmpty()) addView(label("Особых предметов пока нет. Отправляйся исследовать остров."))
            items.forEach { (id, count) ->
                addView(label("${itemEmoji(id)} ${names[id] ?: id}     × $count", 15f, true))
            }
        }
    }

    private fun showCraft() {
        card("🛠️ Верстак", "Создание полезных предметов") {
            addView(label("Каменная кирка", 15f, true))
            addView(label("Стоимость: 150 дерева и 100 камня", 13f, false, 0xFF9FB2B8.toInt()))
            addView(button("⛏️ Создать кирку") {
                if (store.spend(mapOf("wood" to 150, "stone" to 100))) {
                    store.add("pickaxe_stone", 1)
                    toast("Кирка создана")
                } else toast("Не хватает ресурсов")
                render()
            })
            addView(button("🪓 Экипировать кирку · +50% к добыче") {
                if (!store.equipStonePickaxe()) toast("Сначала создай кирку")
                else toast("Кирка экипирована")
                render()
            })
        }

        card("♻️ Переработка материалов", "Обрабатывай найденную руду") {
            addView(button("🔥 Переплавить металлическую руду · 1:1") {
                val count = store.smelt("ore_metal", "metal")
                if (count == 0) toast("Нет металлической руды") else toast("Получено металла: $count")
                render()
            })
            addView(button("♻️ Переработать МВК-руду · 2:1") {
                val count = store.smelt("ore_hqm", "hqm", 2)
                if (count == 0) toast("Нужно минимум 2 МВК-руды") else toast("Получено МВК: $count")
                render()
            })
        }

        card("❤️ Медицина", "Поддерживай здоровье") {
            addView(label("Бинт: 10 ткани", 14f))
            addView(button("🩹 Создать бинт") {
                if (store.spend(mapOf("cloth" to 10))) {
                    store.add("bandage", 1)
                    toast("Бинт создан")
                } else toast("Не хватает ткани")
                render()
            })
            addView(button("❤️ Использовать бинт · +15 здоровья") {
                if (store.spend(mapOf("bandage" to 1))) {
                    store.heal(15)
                    toast("Здоровье восстановлено")
                } else toast("Нет бинтов")
                render()
            })
        }
    }

    private fun showBase() {
        val level = store.baseLevel()
        card("🏠 Убежище", "Текущий уровень: ${baseName(level)}") {
            when (level) {
                "twig" -> addView(button("Деревянное убежище · 1000 дерева") {
                    if (store.spend(mapOf("wood" to 1000))) store.upgradeBase("wood")
                    else toast("Нужно 1000 дерева")
                    render()
                })
                "wood" -> addView(button("Каменное убежище · 2500 камня, 500 дерева") {
                    if (store.spend(mapOf("stone" to 2500, "wood" to 500))) store.upgradeBase("stone")
                    else toast("Не хватает материалов")
                    render()
                })
                "stone" -> addView(button("Металлическое убежище · 2500 камня, 500 дерева") {
                    if (store.spend(mapOf("stone" to 2500, "wood" to 500))) store.upgradeBase("metal")
                    else toast("Не хватает материалов")
                    render()
                })
                "metal" -> addView(button("Укреплённое убежище · 2000 металла, 500 камня") {
                    if (store.spend(mapOf("metal" to 2000, "stone" to 500))) store.upgradeBase("hqm")
                    else toast("Не хватает материалов")
                    render()
                })
                "hqm" -> addView(label("Максимальный уровень уже достигнут."))
            }
        }
        card("📈 Прогресс") {
            addView(label("Уровни убежища и стоимость улучшений перенесены из конфигурации оригинальной игры.", 14f))
        }
    }


    private fun compareVersions(first: String, second: String): Int {
        val a = first.split(".").map { it.toIntOrNull() ?: 0 }
        val b = second.split(".").map { it.toIntOrNull() ?: 0 }
        for (i in 0 until maxOf(a.size, b.size)) {
            val difference = (a.getOrElse(i) { 0 }).compareTo(b.getOrElse(i) { 0 })
            if (difference != 0) return difference
        }
        return 0
    }

    private fun setUpdateStatus(message: String) {
        runOnUiThread { updateStatus?.text = message }
    }

    private fun checkForUpdates() {
        setUpdateStatus("Проверяю GitHub Releases…")
        Thread {
            var connection: HttpURLConnection? = null
            try {
                connection = (URL("https://api.github.com/repos/bradarsmii95-cpu/-2/releases/latest").openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"
                    connectTimeout = 12000
                    readTimeout = 12000
                    setRequestProperty("Accept", "application/vnd.github+json")
                    setRequestProperty("User-Agent", "Oxide-Offline-Android")
                }
                if (connection.responseCode == 404) {
                    setUpdateStatus("Пока нет опубликованных обновлений. Текущая версия установлена.")
                    return@Thread
                }
                if (connection.responseCode !in 200..299) {
                    setUpdateStatus("Не удалось проверить обновления (${connection.responseCode}).")
                    return@Thread
                }
                val release = JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
                val latest = release.optString("tag_name").removePrefix("v")
                val current = packageManager.getPackageInfo(packageName, 0).versionName ?: "0.0.0"
                if (latest.isBlank() || compareVersions(latest, current) <= 0) {
                    setUpdateStatus("У тебя последняя версия: $current")
                    return@Thread
                }
                val assetList = release.optJSONArray("assets")
                var apkUrl: String? = null
                if (assetList != null) {
                    for (i in 0 until assetList.length()) {
                        val asset = assetList.getJSONObject(i)
                        if (asset.optString("name") == "oxide-offline.apk") {
                            apkUrl = asset.optString("browser_download_url")
                            break
                        }
                    }
                }
                if (apkUrl.isNullOrBlank() || !apkUrl.startsWith("https://")) {
                    setUpdateStatus("Найдена версия $latest, но APK ещё не прикреплён к релизу.")
                    return@Thread
                }
                setUpdateStatus("Найдена версия $latest. Загружаю APK…")
                val apkConnection = (URL(apkUrl).openConnection() as HttpURLConnection).apply {
                    connectTimeout = 15000
                    readTimeout = 30000
                    instanceFollowRedirects = true
                }
                val apkFile = java.io.File(cacheDir, "oxide-update.apk")
                apkConnection.inputStream.use { input ->
                    apkFile.outputStream().use { output -> input.copyTo(output) }
                }
                apkConnection.disconnect()
                if (apkFile.length() < 100_000L) {
                    apkFile.delete()
                    setUpdateStatus("Файл обновления повреждён или слишком мал.")
                    return@Thread
                }
                runOnUiThread { installDownloadedUpdate(apkFile) }
            } catch (e: Exception) {
                setUpdateStatus("Ошибка проверки: проверь интернет и попробуй ещё раз.")
            } finally {
                connection?.disconnect()
            }
        }.start()
    }

    private fun installDownloadedUpdate(apkFile: java.io.File) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !packageManager.canRequestPackageInstalls()) {
            setUpdateStatus("Разреши установку приложений для этого приложения, затем нажми обновление ещё раз.")
            startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName")))
            return
        }
        try {
            val installer = packageManager.packageInstaller
            val params = android.content.pm.PackageInstaller.SessionParams(
                android.content.pm.PackageInstaller.SessionParams.MODE_FULL_INSTALL
            )
            val sessionId = installer.createSession(params)
            installer.openSession(sessionId).use { session ->
                apkFile.inputStream().use { input ->
                    session.openWrite("oxide-update.apk", 0, apkFile.length()).use { output ->
                        input.copyTo(output)
                        session.fsync(output)
                    }
                }
                val callback = Intent(this, UpdateInstallReceiver::class.java)
                val pending = PendingIntent.getBroadcast(
                    this, sessionId, callback,
                    PendingIntent.FLAG_UPDATE_CURRENT or
                        (if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
                )
                session.commit(pending.intentSender)
            }
            setUpdateStatus("APK загружен. Откроется системное подтверждение установки.")
        } catch (e: Exception) {
            setUpdateStatus("Не удалось запустить установщик. Проверь разрешение на установку.")
        }
    }

    private fun itemEmoji(id: String) = when (id) {
        "pipe" -> "🧰"
        "keycard_green" -> "🟩"
        "roadsign" -> "🚧"
        "pickaxe_stone" -> "⛏️"
        "ore_metal" -> "🪨"
        "ore_hqm" -> "💎"
        "bandage" -> "🩹"
        else -> "📦"
    }

    private fun resourceName(id: String) = when (id) {
        "wood" -> "🪵 Дерево"
        "stone" -> "🪨 Камень"
        "cloth" -> "🧵 Ткань"
        "scrap" -> "🔩 Скрап"
        "fuel" -> "⛽ Топливо"
        "pipe" -> "🧰 Труба"
        "keycard_green" -> "🟩 Зелёная карта"
        "roadsign" -> "🚧 Дорожный знак"
        "ore_metal" -> "🪨 Металлическая руда"
        "ore_hqm" -> "💎 МВК-руда"
        else -> id
    }

    private fun baseName(level: String) = when (level) {
        "twig" -> "Соломенное"
        "wood" -> "Деревянное"
        "stone" -> "Каменное"
        "metal" -> "Металлическое"
        "hqm" -> "Укреплённое"
        else -> level
    }

    private fun toast(message: String) =
        android.widget.Toast.makeText(this, message, android.widget.Toast.LENGTH_SHORT).show()
}
