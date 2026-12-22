package ru.oxide.offline

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.net.Uri
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream

/**
 * Safe export/restore for the local game database.
 *
 * The helper is deliberately conservative: only known schema versions 13..16
 * are accepted for restore until older migration paths have dedicated fixtures.
 */
internal class GameDatabaseBackup(
    private val context: Context,
    private val store: GameStore
) {
    fun exportTo(destination: Uri): String? {
        return try {
            val database = store.writableDatabase
            database.rawQuery("PRAGMA wal_checkpoint(FULL)", null).use { cursor ->
                check(cursor.moveToFirst()) {
                    "SQLite не вернула результат контрольной точки WAL"
                }
                check(cursor.getInt(0) == 0) {
                    "SQLite не смогла завершить контрольную точку WAL: база занята"
                }
            }
            store.close()

            val source = context.getDatabasePath(DATABASE_NAME)
            check(source.isFile && source.length() > 0L) {
                "Файл сохранения не найден"
            }
            validateDatabase(source)
            val output = context.contentResolver.openOutputStream(destination, "w")
                ?: error("Не удалось открыть место для сохранения файла")
            output.use { target ->
                FileInputStream(source).use { input -> input.copyTo(target) }
            }
            null
        } catch (error: Exception) {
            "Не удалось создать резервную копию: ${error.message ?: error.javaClass.simpleName}"
        }
    }

    /**
     * Validates the selected file before touching the live database, then swaps
     * it in with a rollback copy. SQLiteOpenHelper performs any required upgrade
     * when the live database is opened again.
     */
    fun restoreFrom(sourceUri: Uri): String? {
        val databaseFile = context.getDatabasePath(DATABASE_NAME)
        val parent = databaseFile.parentFile ?: return "Не удалось определить папку сохранения"
        val stamp = System.currentTimeMillis()
        val staged = File(parent, "$DATABASE_NAME.restore-$stamp.tmp")
        val rollback = File(parent, "$DATABASE_NAME.rollback-$stamp")

        return try {
            val input = context.contentResolver.openInputStream(sourceUri)
                ?: error("Не удалось прочитать выбранный файл")
            input.use { source ->
                FileOutputStream(staged).use { target ->
                    source.copyTo(target)
                    target.fd.sync()
                }
            }
            check(staged.isFile && staged.length() > 0L) { "Выбранный файл пуст" }
            validateDatabase(staged)

            // Closing the helper flushes SQLite and releases its file handles.
            store.close()
            removeSidecars(databaseFile)

            val hadOriginal = databaseFile.exists()
            if (hadOriginal) {
                check(databaseFile.renameTo(rollback)) {
                    "Не удалось сохранить текущую базу перед восстановлением"
                }
            }

            try {
                check(staged.renameTo(databaseFile)) {
                    "Не удалось установить выбранную резервную копию"
                }
                val restored = store.writableDatabase
                check(restored.version == CURRENT_SCHEMA) {
                    "После миграции ожидалась схема $CURRENT_SCHEMA, получена ${restored.version}"
                }
                validateDatabase(databaseFile)
                rollback.delete()
                null
            } catch (restoreError: Exception) {
                store.close()
                removeSidecars(databaseFile)
                databaseFile.delete()
                if (rollback.exists()) {
                    check(rollback.renameTo(databaseFile)) {
                        "Критическая ошибка: не удалось вернуть исходное сохранение"
                    }
                }
                // Reopen the original database so the running app can continue.
                store.writableDatabase
                throw restoreError
            }
        } catch (error: Exception) {
            "Восстановление отменено: ${error.message ?: error.javaClass.simpleName}"
        } finally {
            staged.delete()
            // A rollback file is intentionally retained only if rollback itself failed.
        }
    }

    private fun validateDatabase(file: File) {
        val database = SQLiteDatabase.openDatabase(
            file.absolutePath,
            null,
            SQLiteDatabase.OPEN_READONLY
        )
        database.use { db ->
            db.rawQuery("PRAGMA integrity_check", null).use { cursor ->
                var foundResult = false
                while (cursor.moveToNext()) {
                    foundResult = true
                    val result = cursor.getString(0)
                    check(result.equals("ok", ignoreCase = true)) {
                        "SQLite integrity_check завершился с ошибкой: $result"
                    }
                }
                check(foundResult) {
                    "SQLite не вернула результат integrity_check"
                }
            }

            val version = db.version
            check(version in MIN_RESTORE_SCHEMA..CURRENT_SCHEMA) {
                "Версия сохранения $version не поддерживается. Допустимы схемы $MIN_RESTORE_SCHEMA–$CURRENT_SCHEMA"
            }

            val requiredTables = setOf("inventory", "profile", "base_storage")
            val actualTables = mutableSetOf<String>()
            db.rawQuery(
                "SELECT name FROM sqlite_master WHERE type='table'",
                null
            ).use { cursor ->
                while (cursor.moveToNext()) actualTables += cursor.getString(0)
            }
            check(actualTables.containsAll(requiredTables)) {
                "В файле отсутствуют обязательные таблицы игрового сохранения"
            }
        }
    }

    private fun removeSidecars(databaseFile: File) {
        listOf("-wal", "-shm", "-journal").forEach { suffix ->
            val sidecar = File(databaseFile.parentFile, databaseFile.name + suffix)
            check(!sidecar.exists() || sidecar.delete()) {
                "Не удалось удалить временный файл базы данных: ${sidecar.name}"
            }
        }
    }

    companion object {
        private const val DATABASE_NAME = "oxide_offline.db"
        private const val MIN_RESTORE_SCHEMA = 13
        private const val CURRENT_SCHEMA = 16
    }
}
