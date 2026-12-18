package ru.oxide.offline

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import kotlin.math.floor
import kotlin.math.roundToInt
import kotlin.random.Random

class GameStore(context: Context) : SQLiteOpenHelper(context, "oxide_offline.db", null, 5) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE inventory (item TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
        db.execSQL("CREATE TABLE base_storage (item TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
        db.execSQL("CREATE TABLE profile (id INTEGER PRIMARY KEY CHECK(id=1), hp INTEGER NOT NULL, base_level TEXT NOT NULL, created_at INTEGER NOT NULL, farm_started_at INTEGER NOT NULL DEFAULT 0, pickaxe_key TEXT, road_started_at INTEGER NOT NULL DEFAULT 0, road_ready_at INTEGER NOT NULL DEFAULT 0)")
        db.insert("profile", null, ContentValues().apply {
            put("id", 1); put("hp", 100); put("base_level", "twig")
            put("created_at", System.currentTimeMillis()); put("farm_started_at", 0)
        })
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
        if (oldVersion < 4) {
            db.execSQL("ALTER TABLE profile ADD COLUMN road_started_at INTEGER NOT NULL DEFAULT 0")
            db.execSQL("ALTER TABLE profile ADD COLUMN road_ready_at INTEGER NOT NULL DEFAULT 0")
        }
        if (oldVersion < 5) {
            db.execSQL("CREATE TABLE base_storage (item TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
            db.execSQL("DELETE FROM inventory")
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

    fun storageInventory(): Map<String, Int> {
        val result = linkedMapOf<String, Int>()
        readableDatabase.rawQuery("SELECT item, amount FROM base_storage ORDER BY item", null).use { c ->
            while (c.moveToNext()) result[c.getString(0)] = c.getInt(1)
        }
        return result
    }
    fun storageAmount(item: String): Int = storageInventory()[item] ?: 0

    fun moveItem(item: String, amount: Int, toStorage: Boolean): Boolean {
        if (amount <= 0) return false
        val db = writableDatabase
        db.beginTransaction()
        try {
            val source = if (toStorage) "inventory" else "base_storage"
            val destination = if (toStorage) "base_storage" else "inventory"
            val available = readAmountFrom(db, source, item)
            if (available < amount) return false
            setAmountIn(db, source, item, available - amount)
            setAmountIn(db, destination, item, readAmountFrom(db, destination, item) + amount)
            db.setTransactionSuccessful()
            return true
        } finally { db.endTransaction() }
    }

    fun depositAll(): Int {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val items = mutableListOf<Pair<String, Int>>()
            db.rawQuery("SELECT item, amount FROM inventory WHERE amount > 0", null).use { c ->
                while (c.moveToNext()) items.add(c.getString(0) to c.getInt(1))
            }
            items.forEach { (item, count) ->
                setAmountIn(db, "base_storage", item, readAmountFrom(db, "base_storage", item) + count)
            }
            db.execSQL("DELETE FROM inventory")
            db.setTransactionSuccessful()
            return items.size
        } finally { db.endTransaction() }
    }

    private fun readAmountFrom(db: SQLiteDatabase, table: String, item: String): Int {
        require(table == "inventory" || table == "base_storage")
        db.rawQuery("SELECT amount FROM $table WHERE item=?", arrayOf(item)).use { c ->
            return if (c.moveToFirst()) c.getInt(0) else 0
        }
    }
    private fun setAmountIn(db: SQLiteDatabase, table: String, item: String, amount: Int) {
        require(table == "inventory" || table == "base_storage")
        db.insertWithOnConflict(table, null, ContentValues().apply {
            put("item", item); put("amount", amount.coerceAtLeast(0))
        }, SQLiteDatabase.CONFLICT_REPLACE)
    }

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
            val state = db.rawQuery("SELECT farm_started_at, road_started_at FROM profile WHERE id=1", null).use { c ->
                if (c.moveToFirst()) c.getLong(0) to c.getLong(1) else 0L to 0L
            }
            // Одновременно разрешена только одна активная вылазка.
            if (state.first > 0L || state.second > 0L) return false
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

    fun roadStartedAt(): Long {
        readableDatabase.rawQuery("SELECT road_started_at FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getLong(0) else 0L
        }
    }

    fun roadReadyAt(): Long {
        readableDatabase.rawQuery("SELECT road_ready_at FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getLong(0) else 0L
        }
    }

    fun startRoad(): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val state = db.rawQuery(
                "SELECT road_started_at, road_ready_at, farm_started_at FROM profile WHERE id=1", null
            ).use { c ->
                if (c.moveToFirst()) Triple(c.getLong(0), c.getLong(1), c.getLong(2))
                else Triple(0L, 0L, 0L)
            }
            val now = System.currentTimeMillis() / 1000L
            // Нельзя начинать дорогу, пока идёт сбор ресурсов.
            if (state.first > 0L || state.second > now || state.third > 0L) return false
            db.execSQL("UPDATE profile SET road_started_at=? WHERE id=1", arrayOf(now))
            db.setTransactionSuccessful()
            return true
        } finally { db.endTransaction() }
    }

    fun claimRoad(): Map<String, Int> {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val started = db.rawQuery("SELECT road_started_at FROM profile WHERE id=1", null).use { c ->
                if (c.moveToFirst()) c.getLong(0) else 0L
            }
            if (started <= 0L) return emptyMap()
            val now = System.currentTimeMillis() / 1000L
            if (now - started < 60L) return emptyMap()

            val loot = linkedMapOf(
                "scrap" to Random.nextInt(15, 31),
                "cloth" to Random.nextInt(10, 26),
                "fuel" to Random.nextInt(5, 16)
            )
            if (Random.nextDouble() < 0.35) loot["pipe"] = 1
            if (Random.nextDouble() < 0.20) loot["keycard_green"] = 1
            if (Random.nextDouble() < 0.15) loot["roadsign"] = 1

            loot.forEach { (item, count) -> setAmount(db, item, readAmount(db, item) + count) }
            db.execSQL(
                "UPDATE profile SET road_started_at=0, road_ready_at=? WHERE id=1",
                arrayOf(now + 300L)
            )
            db.setTransactionSuccessful()
            return loot
        } finally { db.endTransaction() }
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
