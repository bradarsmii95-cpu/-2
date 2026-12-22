package ru.oxide.offline

import android.content.ContentValues
import android.database.sqlite.SQLiteDatabase

/**
 * SQL boundary for the player's inventory and base storage.
 * GameStore keeps its public facade so existing screens and game systems
 * do not need to change while this domain is separated.
 */
internal class InventoryStorageRepository {
    fun inventory(db: SQLiteDatabase): Map<String, Int> {
        val result = linkedMapOf<String, Int>()
        db.rawQuery("SELECT item, amount FROM inventory ORDER BY item", null).use { cursor ->
            while (cursor.moveToNext()) result[cursor.getString(0)] = cursor.getInt(1)
        }
        return result
    }

    fun amount(db: SQLiteDatabase, item: String): Int = readInventoryAmount(db, item)

    fun storageInventory(db: SQLiteDatabase): Map<String, Int> {
        val result = linkedMapOf<String, Int>()
        db.rawQuery("SELECT item, amount FROM base_storage ORDER BY item", null).use { cursor ->
            while (cursor.moveToNext()) result[cursor.getString(0)] = cursor.getInt(1)
        }
        return result
    }

    fun storageAmount(db: SQLiteDatabase, item: String): Int = readAmountFrom(db, "base_storage", item)

    fun isOnOuting(db: SQLiteDatabase): Boolean =
        db.rawQuery(
            "SELECT farm_started_at, road_started_at, radtown_started_at, rad_deadline, underwater_started_at FROM profile WHERE id=1",
            null
        ).use { cursor ->
            cursor.moveToFirst() && (
                cursor.getLong(0) > 0L || cursor.getLong(1) > 0L ||
                    cursor.getLong(2) > 0L || cursor.getLong(3) > 0L || cursor.getLong(4) > 0L
                )
        }

    fun moveItem(db: SQLiteDatabase, item: String, amount: Int, toStorage: Boolean): Boolean {
        if (amount <= 0) return false
        db.beginTransaction()
        try {
            // Склад недоступен в обе стороны во время любой активной вылазки.
            if (isOnOuting(db)) return false
            val source = if (toStorage) "inventory" else "base_storage"
            val destination = if (toStorage) "base_storage" else "inventory"
            val available = readAmountFrom(db, source, item)
            if (available < amount) return false
            setAmountIn(db, source, item, available - amount)
            setAmountIn(db, destination, item, readAmountFrom(db, destination, item) + amount)
            db.setTransactionSuccessful()
            return true
        } finally {
            db.endTransaction()
        }
    }

    fun depositAll(db: SQLiteDatabase): Int {
        db.beginTransaction()
        try {
            // Нельзя выгружать рюкзак на склад, пока персонаж находится в вылазке.
            if (isOnOuting(db)) return 0
            val items = mutableListOf<Pair<String, Int>>()
            db.rawQuery("SELECT item, amount FROM inventory WHERE amount > 0", null).use { cursor ->
                while (cursor.moveToNext()) items.add(cursor.getString(0) to cursor.getInt(1))
            }
            items.forEach { (item, count) ->
                setAmountIn(db, "base_storage", item, readAmountFrom(db, "base_storage", item) + count)
            }
            db.execSQL("DELETE FROM inventory")
            db.setTransactionSuccessful()
            return items.size
        } finally {
            db.endTransaction()
        }
    }

    fun add(db: SQLiteDatabase, item: String, amount: Int) {
        if (amount <= 0) return
        db.beginTransaction()
        try {
            setInventoryAmount(db, item, readInventoryAmount(db, item) + amount)
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun spend(db: SQLiteDatabase, cost: Map<String, Int>): Boolean {
        db.beginTransaction()
        try {
            if (cost.any { (item, count) -> readInventoryAmount(db, item) < count }) return false
            cost.forEach { (item, count) ->
                setInventoryAmount(db, item, readInventoryAmount(db, item) - count)
            }
            db.setTransactionSuccessful()
            return true
        } finally {
            db.endTransaction()
        }
    }

    fun readInventoryAmount(db: SQLiteDatabase, item: String): Int =
        readAmountFrom(db, "inventory", item)

    fun setInventoryAmount(db: SQLiteDatabase, item: String, amount: Int) =
        setAmountIn(db, "inventory", item, amount)

    fun readAmountFrom(db: SQLiteDatabase, table: String, item: String): Int {
        require(table == "inventory" || table == "base_storage")
        db.rawQuery("SELECT amount FROM $table WHERE item=?", arrayOf(item)).use { cursor ->
            return if (cursor.moveToFirst()) cursor.getInt(0) else 0
        }
    }

    fun setAmountIn(db: SQLiteDatabase, table: String, item: String, amount: Int) {
        require(table == "inventory" || table == "base_storage")
        db.insertWithOnConflict(table, null, ContentValues().apply {
            put("item", item)
            put("amount", amount.coerceAtLeast(0))
        }, SQLiteDatabase.CONFLICT_REPLACE)
    }
}
