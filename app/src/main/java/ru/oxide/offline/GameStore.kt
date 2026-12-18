package ru.oxide.offline

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

class GameStore(context: Context) : SQLiteOpenHelper(context, "oxide_offline.db", null, 1) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE inventory (item TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
        db.execSQL("CREATE TABLE profile (id INTEGER PRIMARY KEY CHECK(id=1), hp INTEGER NOT NULL, base_level TEXT NOT NULL, created_at INTEGER NOT NULL)")
        db.insert("profile", null, ContentValues().apply {
            put("id", 1); put("hp", 100); put("base_level", "wood"); put("created_at", System.currentTimeMillis())
        })
        val starter = mapOf("wood" to 250, "stone" to 100, "cloth" to 50, "scrap" to 25, "food" to 5)
        starter.forEach { (key, value) -> setAmount(db, key, value) }
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit

    private fun setAmount(db: SQLiteDatabase, item: String, amount: Int) {
        db.insertWithOnConflict("inventory", null, ContentValues().apply {
            put("item", item); put("amount", amount.coerceAtLeast(0))
        }, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun inventory(): Map<String, Int> {
        val result = linkedMapOf<String, Int>()
        readableDatabase.rawQuery("SELECT item, amount FROM inventory ORDER BY item", null).use { c ->
            while (c.moveToNext()) result[c.getString(0)] = c.getInt(1)
        }
        return result
    }

    fun amount(item: String): Int = inventory()[item] ?: 0

    fun add(item: String, amount: Int) {
        if (amount <= 0) return
        val db = writableDatabase
        db.beginTransaction()
        try {
            setAmount(db, item, (readAmount(db, item) + amount))
            db.setTransactionSuccessful()
        } finally { db.endTransaction() }
    }

    fun spend(cost: Map<String, Int>): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            if (cost.any { (item, count) -> readAmount(db, item) < count }) return false
            cost.forEach { (item, count) -> setAmount(db, item, readAmount(db, item) - count) }
            db.setTransactionSuccessful()
            return true
        } finally { db.endTransaction() }
    }

    private fun readAmount(db: SQLiteDatabase, item: String): Int {
        db.rawQuery("SELECT amount FROM inventory WHERE item=?", arrayOf(item)).use { c ->
            return if (c.moveToFirst()) c.getInt(0) else 0
        }
    }

    fun heal(amount: Int) {
        writableDatabase.execSQL("UPDATE profile SET hp=MIN(100,hp+?) WHERE id=1", arrayOf(amount))
    }

    fun hp(): Int {
        readableDatabase.rawQuery("SELECT hp FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getInt(0) else 100
        }
    }

    fun baseLevel(): String {
        readableDatabase.rawQuery("SELECT base_level FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getString(0) else "wood"
        }
    }

    fun upgradeBase(next: String) {
        writableDatabase.execSQL("UPDATE profile SET base_level=? WHERE id=1", arrayOf(next))
    }
}
