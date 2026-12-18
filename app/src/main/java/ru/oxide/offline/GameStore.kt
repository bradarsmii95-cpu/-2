package ru.oxide.offline

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import kotlin.math.floor
import kotlin.math.roundToInt
import kotlin.random.Random

class GameStore(context: Context) : SQLiteOpenHelper(context, "oxide_offline.db", null, 3) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE inventory (item TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
        db.execSQL("CREATE TABLE profile (id INTEGER PRIMARY KEY CHECK(id=1), hp INTEGER NOT NULL, base_level TEXT NOT NULL, created_at INTEGER NOT NULL, farm_started_at INTEGER NOT NULL DEFAULT 0, pickaxe_key TEXT)")
        db.insert("profile", null, ContentValues().apply {
            put("id", 1); put("hp", 100); put("base_level", "twig")
            put("created_at", System.currentTimeMillis()); put("farm_started_at", 0)
        })
        val starter = mapOf("wood" to 250, "stone" to 100, "cloth" to 50, "scrap" to 25, "food" to 5)
        starter.forEach { (key, value) -> setAmount(db, key, value) }
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        if (oldVersion < 2) {
            db.execSQL("ALTER TABLE profile ADD COLUMN farm_started_at INTEGER NOT NULL DEFAULT 0")
            db.execSQL("ALTER TABLE profile ADD COLUMN pickaxe_key TEXT")
        }
        if (oldVersion < 3) {
            // До появления соломенного уровня стартовая "wood" была фактически начальной хатой.
            db.execSQL("UPDATE profile SET base_level='twig' WHERE base_level='wood'")
        }
    }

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
            setAmount(db, item, readAmount(db, item) + amount)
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

    fun hp(): Int {
        readableDatabase.rawQuery("SELECT hp FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getInt(0) else 100
        }
    }

    fun heal(amount: Int) {
        writableDatabase.execSQL("UPDATE profile SET hp=MIN(100,hp+?) WHERE id=1", arrayOf(amount))
    }

    fun baseLevel(): String {
        readableDatabase.rawQuery("SELECT base_level FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getString(0) else "wood"
        }
    }

    fun upgradeBase(next: String) {
        writableDatabase.execSQL("UPDATE profile SET base_level=? WHERE id=1", arrayOf(next))
    }

    fun farmStartedAt(): Long {
        readableDatabase.rawQuery("SELECT farm_started_at FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getLong(0) else 0L
        }
    }

    fun startFarm(): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val started = db.rawQuery("SELECT farm_started_at FROM profile WHERE id=1", null).use { c ->
                if (c.moveToFirst()) c.getLong(0) else 0L
            }
            if (started > 0L) return false
            db.execSQL("UPDATE profile SET farm_started_at=? WHERE id=1 AND farm_started_at=0",
                arrayOf(System.currentTimeMillis() / 1000L))
            db.setTransactionSuccessful()
            return true
        } finally {
            db.endTransaction()
        }
    }

    fun claimFarm(): Map<String, Int> {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val profile = db.rawQuery(
                "SELECT farm_started_at, pickaxe_key FROM profile WHERE id=1", null
            ).use { c ->
                if (c.moveToFirst()) c.getLong(0) to c.getString(1) else 0L to null
            }
            val started = profile.first
            if (started <= 0L) return emptyMap()

            val now = System.currentTimeMillis() / 1000L
            val seconds = (now - started).coerceIn(0L, 3600L).toInt()
            if (seconds < 10) return emptyMap()

            val mult = when (profile.second) {
                "pickaxe" -> 2.0
                "pickaxe_stone" -> 1.5
                else -> 1.0
            }
            val minutes = seconds / 60.0
            val loot = linkedMapOf(
                "wood" to (minutes * Random.nextInt(110, 141) * mult).roundToInt(),
                "stone" to (minutes * Random.nextInt(80, 111) * mult).roundToInt(),
                "ore_metal" to (minutes * Random.nextInt(35, 56) * mult).roundToInt(),
                "cloth" to (minutes * Random.nextInt(12, 21) * mult).roundToInt()
            ).filterValues { it > 0 }.toMutableMap()
            val interval = if (mult >= 2.0) 2.0 else if (mult > 1.0) 2.5 else 3.5
            val hqm = floor(minutes / interval).toInt()
            if (hqm > 0) loot["ore_hqm"] = hqm

            loot.forEach { (item, count) -> setAmount(db, item, readAmount(db, item) + count) }
            db.execSQL("UPDATE profile SET farm_started_at=0 WHERE id=1 AND farm_started_at=?", arrayOf(started))
            db.setTransactionSuccessful()
            return loot
        } finally {
            db.endTransaction()
        }
    }

    fun smelt(ore: String, product: String, orePerUnit: Int = 1): Int {
        require(orePerUnit > 0)
        val available = amount(ore)
        val produced = available / orePerUnit
        if (produced <= 0) return 0
        val db = writableDatabase
        db.beginTransaction()
        try {
            val current = readAmount(db, ore)
            val actual = current / orePerUnit
            if (actual <= 0) return 0
            setAmount(db, ore, current - actual * orePerUnit)
            setAmount(db, product, readAmount(db, product) + actual)
            db.setTransactionSuccessful()
            return actual
        } finally { db.endTransaction() }
    }

    fun equipStonePickaxe(): Boolean {
        if (amount("pickaxe_stone") <= 0) return false
        writableDatabase.execSQL("UPDATE profile SET pickaxe_key='pickaxe_stone' WHERE id=1")
        return true
    }
}
