package ru.oxide.offline

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import kotlin.math.floor
import kotlin.math.roundToInt
import kotlin.random.Random

data class EventSnapshot(val airdropNextAt: Long, val airdropActiveUntil: Long, val airdropJoined: Boolean, val heliNextAt: Long, val heliActiveUntil: Long, val heliHp: Int, val heliShooting: Boolean, val heliAmmo: Int, val equippedWeapon: String?)

data class FurnaceSnapshot(
    val built: Boolean, val burning: Boolean, val oreType: String?, val oreIn: Int,
    val woodIn: Int, val startedAt: Long, val durationSeconds: Int
) {
    val finishAt: Long get() = startedAt + durationSeconds
    val ready: Boolean get() = burning && startedAt > 0L && System.currentTimeMillis() / 1000L >= finishAt
    val secondsLeft: Long get() = (finishAt - System.currentTimeMillis() / 1000L).coerceAtLeast(0L)
}

class GameStore(context: Context) : SQLiteOpenHelper(context, "oxide_offline.db", null, 17) {
    private val inventoryStorage = InventoryStorageRepository()
    companion object {
        // Base wall HP and the minimum dedicated explosive raid requirement.
        // Twig is exactly half the wooden base and costs two Molotovs.
        val RAID_BASE_RULES = listOf(
            RaidBaseRule("twig", "Соломенная", 125, "molotov", 2),
            RaidBaseRule("wood", "Деревянная", 250, "molotov", 3),
            RaidBaseRule("stone", "Каменная", 500, "satchel", 14),
            RaidBaseRule("metal", "Железная", 1000, "rocket", 8),
            RaidBaseRule("hqm", "МВК", 2000, "c4", 8)
        )
    }
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE inventory (item TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
        db.execSQL("CREATE TABLE base_storage (item TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
        db.execSQL("CREATE TABLE blueprints (item TEXT PRIMARY KEY, unlocked_at INTEGER NOT NULL)")
        db.execSQL("CREATE TABLE furnace_state (id INTEGER PRIMARY KEY CHECK(id=1), wood_in INTEGER NOT NULL DEFAULT 0, ore_type TEXT, ore_in INTEGER NOT NULL DEFAULT 0, start_time INTEGER NOT NULL DEFAULT 0, duration_seconds INTEGER NOT NULL DEFAULT 0, is_burning INTEGER NOT NULL DEFAULT 0)")
        db.execSQL("INSERT INTO furnace_state (id) VALUES (1)")
        db.execSQL("CREATE TABLE large_furnace_state (id INTEGER PRIMARY KEY CHECK(id=1), wood_in INTEGER NOT NULL DEFAULT 0, ore_type TEXT, ore_in INTEGER NOT NULL DEFAULT 0, start_time INTEGER NOT NULL DEFAULT 0, duration_seconds INTEGER NOT NULL DEFAULT 0, is_burning INTEGER NOT NULL DEFAULT 0)")
        db.execSQL("INSERT INTO large_furnace_state (id) VALUES (1)")
        db.execSQL("CREATE TABLE event_state (id INTEGER PRIMARY KEY CHECK(id=1), airdrop_next_at INTEGER NOT NULL, airdrop_active_until INTEGER NOT NULL DEFAULT 0, airdrop_joined INTEGER NOT NULL DEFAULT 0, heli_next_at INTEGER NOT NULL, heli_active_until INTEGER NOT NULL DEFAULT 0, heli_hp INTEGER NOT NULL DEFAULT 300, heli_shooting INTEGER NOT NULL DEFAULT 0, heli_last_shot_at INTEGER NOT NULL DEFAULT 0)")
        db.execSQL("CREATE TABLE pending_event_loot (event TEXT NOT NULL, item TEXT NOT NULL, amount INTEGER NOT NULL, PRIMARY KEY(event, item))")
        createRaidScoutingTables(db)
        val eventNow = System.currentTimeMillis() / 1000L
        db.execSQL("INSERT INTO event_state (id, airdrop_next_at, heli_next_at) VALUES (1, ?, ?)", arrayOf(eventNow + 5 * 3600L, eventNow + 6 * 3600L))
        db.execSQL("CREATE TABLE profile (id INTEGER PRIMARY KEY CHECK(id=1), hp INTEGER NOT NULL, base_level TEXT NOT NULL, created_at INTEGER NOT NULL, farm_started_at INTEGER NOT NULL DEFAULT 0, road_started_at INTEGER NOT NULL DEFAULT 0, road_ready_at INTEGER NOT NULL DEFAULT 0, farm_search_ready_at INTEGER NOT NULL DEFAULT 0, workbench_level INTEGER NOT NULL DEFAULT 0, has_furnace INTEGER NOT NULL DEFAULT 0, has_large_furnace INTEGER NOT NULL DEFAULT 0, rad_deadline INTEGER NOT NULL DEFAULT 0, rad_card TEXT, radtown_started_at INTEGER NOT NULL DEFAULT 0, radtown_ready_at INTEGER NOT NULL DEFAULT 0, radtown_card TEXT, underwater_started_at INTEGER NOT NULL DEFAULT 0, underwater_ready_at INTEGER NOT NULL DEFAULT 0)");
        db.insert("profile", null, ContentValues().apply {
            put("id", 1); put("hp", 100); put("base_level", "twig")
            put("created_at", System.currentTimeMillis()); put("farm_started_at", 0)
        })
        seedRaidNpcBases(db)
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        if (oldVersion < 14) {
            db.execSQL("CREATE TABLE pending_event_loot (event TEXT NOT NULL, item TEXT NOT NULL, amount INTEGER NOT NULL, PRIMARY KEY(event, item))")
        }
        if (oldVersion < 15) {
            createRaidScoutingTables(db)
            seedRaidNpcBases(db)
        }
        if (oldVersion == 15) {
            db.execSQL("ALTER TABLE farm_scout_state ADD COLUMN current_target_npc_id INTEGER")
        }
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
        }
        if (oldVersion < 6) {
            db.execSQL("ALTER TABLE profile ADD COLUMN farm_search_ready_at INTEGER NOT NULL DEFAULT 0")
            db.execSQL("ALTER TABLE profile ADD COLUMN equipped_weapon TEXT")
            db.execSQL("ALTER TABLE profile ADD COLUMN armor_key TEXT NOT NULL DEFAULT 'naked'")
        }
        if (oldVersion < 7) {
            db.execSQL("ALTER TABLE profile ADD COLUMN workbench_level INTEGER NOT NULL DEFAULT 0")
            db.execSQL("ALTER TABLE profile ADD COLUMN rad_deadline INTEGER NOT NULL DEFAULT 0")
            db.execSQL("ALTER TABLE profile ADD COLUMN rad_card TEXT")
            db.execSQL("ALTER TABLE profile ADD COLUMN radtown_started_at INTEGER NOT NULL DEFAULT 0")
            db.execSQL("ALTER TABLE profile ADD COLUMN radtown_ready_at INTEGER NOT NULL DEFAULT 0")
            db.execSQL("ALTER TABLE profile ADD COLUMN radtown_card TEXT")
        }
        if (oldVersion < 8) {
            db.execSQL("CREATE TABLE blueprints (item TEXT PRIMARY KEY, unlocked_at INTEGER NOT NULL)")
        }
        if (oldVersion < 9) {
            db.execSQL("ALTER TABLE profile ADD COLUMN has_furnace INTEGER NOT NULL DEFAULT 0")
            db.execSQL("CREATE TABLE furnace_state (id INTEGER PRIMARY KEY CHECK(id=1), wood_in INTEGER NOT NULL DEFAULT 0, ore_type TEXT, ore_in INTEGER NOT NULL DEFAULT 0, start_time INTEGER NOT NULL DEFAULT 0, duration_seconds INTEGER NOT NULL DEFAULT 0, is_burning INTEGER NOT NULL DEFAULT 0)")
            db.execSQL("INSERT INTO furnace_state (id) VALUES (1)")
        }
        if (oldVersion < 10) {
            db.execSQL("ALTER TABLE profile ADD COLUMN underwater_started_at INTEGER NOT NULL DEFAULT 0")
            db.execSQL("ALTER TABLE profile ADD COLUMN underwater_ready_at INTEGER NOT NULL DEFAULT 0")
        }
        if (oldVersion < 11) {
            val eventNow = System.currentTimeMillis() / 1000L
            db.execSQL("CREATE TABLE event_state (id INTEGER PRIMARY KEY CHECK(id=1), airdrop_next_at INTEGER NOT NULL, airdrop_active_until INTEGER NOT NULL DEFAULT 0, airdrop_joined INTEGER NOT NULL DEFAULT 0, heli_next_at INTEGER NOT NULL, heli_active_until INTEGER NOT NULL DEFAULT 0, heli_hp INTEGER NOT NULL DEFAULT 300, heli_shooting INTEGER NOT NULL DEFAULT 0, heli_last_shot_at INTEGER NOT NULL DEFAULT 0)")
            db.execSQL("INSERT INTO event_state (id, airdrop_next_at, heli_next_at) VALUES (1, ?, ?)", arrayOf(eventNow + 5 * 3600L, eventNow + 6 * 3600L))
        }
        if (oldVersion < 12) {
            // Старый идентификатор "diving_suit" объединяем с каноническим "diving_tank".
            // Сохраняем предметы как в рюкзаке, так и на складе базы.
            listOf("inventory", "base_storage").forEach { table ->
                db.execSQL("UPDATE $table SET amount = amount + COALESCE((SELECT amount FROM $table WHERE item='diving_suit'), 0) WHERE item='diving_tank'")
                db.execSQL("INSERT OR IGNORE INTO $table (item, amount) SELECT 'diving_tank', amount FROM $table WHERE item='diving_suit'")
                db.execSQL("DELETE FROM $table WHERE item='diving_suit'")
            }
        }
        if (oldVersion < 13) {
            db.execSQL("ALTER TABLE profile ADD COLUMN has_large_furnace INTEGER NOT NULL DEFAULT 0")
            db.execSQL("CREATE TABLE large_furnace_state (id INTEGER PRIMARY KEY CHECK(id=1), wood_in INTEGER NOT NULL DEFAULT 0, ore_type TEXT, ore_in INTEGER NOT NULL DEFAULT 0, start_time INTEGER NOT NULL DEFAULT 0, duration_seconds INTEGER NOT NULL DEFAULT 0, is_burning INTEGER NOT NULL DEFAULT 0)")
            db.execSQL("INSERT INTO large_furnace_state (id) VALUES (1)")
        }
        if (oldVersion < 17) migrateLegacyEquipmentIntoBackpack(db)
    }

    private fun migrateLegacyEquipmentIntoBackpack(db: SQLiteDatabase) {
        val columns = mutableSetOf<String>()
        db.rawQuery("PRAGMA table_info(profile)", null).use { c ->
            while (c.moveToNext()) columns += c.getString(1)
        }
        val select = listOf("equipped_weapon", "armor_key", "pickaxe_key").filter { it in columns }
        if (select.isEmpty()) return
        val values = mutableMapOf<String, String?>()
        db.rawQuery("SELECT ${select.joinToString(",")} FROM profile WHERE id=1", null).use { c ->
            if (c.moveToFirst()) select.forEachIndexed { index, name ->
                values[name] = if (c.isNull(index)) null else c.getString(index)
            }
        }
        values.forEach { (column, item) ->
            if (!item.isNullOrBlank() && item != "naked") {
                val valid = when (column) {
                    "equipped_weapon" -> item in BackpackCatalog.weapons
                    "armor_key" -> item in BackpackCatalog.armor
                    "pickaxe_key" -> item in BackpackCatalog.tools
                    else -> false
                }
                if (valid) setAmountIn(db, "inventory", item, readAmountFrom(db, "inventory", item) + 1)
            }
        }
    }

    private fun createRaidScoutingTables(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE IF NOT EXISTS raid_npc_bases (npc_id INTEGER PRIMARY KEY, nickname TEXT NOT NULL, base_tier TEXT NOT NULL, is_alive INTEGER NOT NULL DEFAULT 1)")
        db.execSQL("CREATE TABLE IF NOT EXISTS scouted_bases (npc_id INTEGER PRIMARY KEY, first_seen_at INTEGER NOT NULL, last_seen_at INTEGER NOT NULL, sightings INTEGER NOT NULL DEFAULT 1, material_known INTEGER NOT NULL DEFAULT 0)")
        db.execSQL("CREATE TABLE IF NOT EXISTS farm_scout_state (id INTEGER PRIMARY KEY CHECK(id=1), farm_started_at INTEGER NOT NULL DEFAULT 0, last_checkpoint INTEGER NOT NULL DEFAULT 0, found_this_farm INTEGER NOT NULL DEFAULT 0, current_target_npc_id INTEGER)")
        db.execSQL("INSERT OR IGNORE INTO farm_scout_state (id) VALUES (1)")
    }
    private fun seedRaidNpcBases(db: SQLiteDatabase) {
        val bases: List<Triple<Int, String, String>> = listOf(Triple(1, "Антон", "wood"), Triple(2, "Беркут", "stone"), Triple(3, "Седой", "metal"), Triple(4, "Клык", "hqm"), Triple(5, "Шаман", "twig"), Triple(6, "Грач", "stone"))
        bases.forEach { (id, name, tier) -> db.execSQL("INSERT OR IGNORE INTO raid_npc_bases (npc_id, nickname, base_tier, is_alive) VALUES (?, ?, ?, 1)", arrayOf<Any?>(id, name, tier)) }
    }
    data class RaidBaseRule(
    val tier: String,
    val name: String,
    val hp: Int,
    val raidItem: String,
    val raidCount: Int
)

data class RaidTarget(val nickname: String, val baseTier: String?, val sightings: Int, val isAlive: Boolean, val npcId: Int = -1)

data class RaidResult(val success: Boolean, val message: String, val loot: Map<String, Int> = emptyMap(), val defended: Boolean = false)
    data class FarmScoutNotice(val checkpoint: Int, val chancePercent: Int, val message: String, val target: RaidTarget?)
    data class FarmScoutingReport(val checkpoints: Int, val target: RaidTarget?)

    fun farmScoutingReport(): FarmScoutingReport {
        val db = readableDatabase
        val state = db.rawQuery(
            "SELECT last_checkpoint, current_target_npc_id FROM farm_scout_state WHERE id=1", null
        ).use { c ->
            if (c.moveToFirst()) c.getInt(0) to (if (c.isNull(1)) null else c.getInt(1)) else 0 to null
        }
        val target = state.second?.let { npcId ->
            db.rawQuery(
                "SELECT n.nickname, CASE WHEN s.material_known=1 THEN n.base_tier ELSE NULL END, s.sightings, n.is_alive FROM scouted_bases s JOIN raid_npc_bases n ON n.npc_id=s.npc_id WHERE n.npc_id=?",
                arrayOf(npcId.toString())
            ).use { c ->
                if (c.moveToFirst()) RaidTarget(c.getString(0), c.getString(1), c.getInt(2), c.getInt(3) == 1) else null
            }
        }
        return FarmScoutingReport(state.first.coerceIn(0, 4), target)
    }

    fun raidTargets(): List<RaidTarget> {
        val rows = mutableListOf<RaidTarget>()
        readableDatabase.rawQuery("SELECT n.nickname, CASE WHEN s.material_known=1 THEN n.base_tier ELSE NULL END, s.sightings, n.is_alive, n.npc_id FROM scouted_bases s JOIN raid_npc_bases n ON n.npc_id=s.npc_id ORDER BY s.last_seen_at DESC", null).use { c ->
            while (c.moveToNext()) rows.add(RaidTarget(c.getString(0), c.getString(1), c.getInt(2), c.getInt(3) == 1, c.getInt(4)))
        }
        return rows
    }

    fun performRaid(npcId: Int): RaidResult {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val target = db.rawQuery(
                "SELECT n.nickname, n.base_tier, n.is_alive, s.material_known FROM raid_npc_bases n JOIN scouted_bases s ON s.npc_id=n.npc_id WHERE n.npc_id=?",
                arrayOf(npcId.toString())
            ).use { c ->
                if (c.moveToFirst()) listOf(c.getString(0), c.getString(1), c.getInt(2).toString(), c.getInt(3).toString()) else null
            } ?: return RaidResult(false, "Эта база больше не найдена в разведданных.")
            val nickname = target[0]
            val tier = target[1]
            if (target[2] != "1") return RaidResult(false, "Эта база уже была разграблена.")
            if (target[3] != "1") return RaidResult(false, "Сначала нужно определить материал стен повторным сканированием.")
            val rule = RAID_BASE_RULES.firstOrNull { it.tier == tier }
                ?: return RaidResult(false, "Не удалось определить тип стен этой базы.")
            val available = readAmount(db, rule.raidItem)
            if (available < rule.raidCount) {
                val itemName = when (rule.raidItem) {
                    "molotov" -> "коктейлей Молотова"
                    "satchel" -> "сачелей"
                    "rocket" -> "ракет"
                    "c4" -> "зарядов С4"
                    else -> rule.raidItem
                }
                return RaidResult(false, "Для штурма базы «$nickname» нужно ${rule.raidCount} $itemName. В рюкзаке: $available.")
            }
            setAmount(db, rule.raidItem, available - rule.raidCount)
            val defended = Random.nextInt(100) < 35
            if (defended) {
                db.setTransactionSuccessful()
                return RaidResult(false, "Защитник базы «$nickname» успел выйти навстречу. Он отбил атаку, взрывчатка израсходована.", defended = true)
            }
            val loot = linkedMapOf("wood" to 35, "stone" to 20, "metal_fragments" to 8)
            loot.forEach { (item, count) -> setAmount(db, item, readAmount(db, item) + count) }
            db.execSQL("UPDATE raid_npc_bases SET is_alive=0 WHERE npc_id=?", arrayOf(npcId))
            db.setTransactionSuccessful()
            return RaidResult(true, "База «$nickname» пробита. Защитник не смог удержать стены — добыча доставлена в рюкзак.", loot)
        } finally {
            db.endTransaction()
        }
    }
    fun processFarmScoutingTick(): FarmScoutNotice? {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val started = db.rawQuery(
                "SELECT farm_started_at FROM profile WHERE id=1", null
            ).use { c -> if (c.moveToFirst()) c.getLong(0) else 0L }
            if (started <= 0L) return null

            val elapsed = (System.currentTimeMillis() / 1000L - started).coerceAtLeast(0L)
            val state = db.rawQuery(
                "SELECT farm_started_at, last_checkpoint, current_target_npc_id FROM farm_scout_state WHERE id=1", null
            ).use { c ->
                if (c.moveToFirst()) Triple(
                    c.getLong(0), c.getInt(1),
                    if (c.isNull(2)) null else c.getInt(2)
                ) else Triple(0L, 0, null)
            }
            val lastCheckpoint = if (state.first == started) state.second else 0
            val currentTargetId = if (state.first == started) state.third else null

            // Четыре тика идут строго по порядку. Если приложение было закрыто,
            // пропущенные точки будут обработаны последовательно при следующем запуске.
            val nextCheckpoint = lastCheckpoint + 1
            val checkpointSeconds = listOf(900L, 1800L, 2700L, 3600L)
            if (nextCheckpoint !in 1..4 || elapsed < checkpointSeconds[nextCheckpoint - 1]) {
                return null
            }

            val chance = listOf(5, 15, 30, 50)[nextCheckpoint - 1]
            db.execSQL(
                "UPDATE farm_scout_state SET farm_started_at=?, last_checkpoint=?, found_this_farm=? WHERE id=1",
                arrayOf<Any?>(started, nextCheckpoint, if (currentTargetId != null) 1 else 0)
            )

            // Вероятность применяется только к первому обнаружению базы в этой
            // вылазке. После обнаружения на следующих тиках фиксируем повторную
            // встречу именно с этой хатой и постепенно раскрываем разведданные.
            var targetId = currentTargetId
            if (targetId == null) {
                if (Random.nextInt(100) >= chance) {
                    db.setTransactionSuccessful()
                    return FarmScoutNotice(
                        nextCheckpoint, chance,
                        "Чужую базу не заметил. Шанс первого обнаружения на отметке ${nextCheckpoint * 15} минут был $chance%.",
                        null
                    )
                }

                val ids = mutableListOf<Int>()
                db.rawQuery(
                    "SELECT npc_id FROM raid_npc_bases WHERE is_alive=1", null
                ).use { c -> while (c.moveToNext()) ids.add(c.getInt(0)) }
                if (ids.isEmpty()) {
                    db.setTransactionSuccessful()
                    return FarmScoutNotice(
                        nextCheckpoint, chance,
                        "Шанс первого обнаружения был $chance%, но поблизости нет активных баз.",
                        null
                    )
                }
                targetId = ids.random()
                db.execSQL(
                    "UPDATE farm_scout_state SET current_target_npc_id=?, found_this_farm=1 WHERE id=1",
                    arrayOf(targetId)
                )
            }

            val now = System.currentTimeMillis() / 1000L
            val oldSightings = db.rawQuery(
                "SELECT sightings FROM scouted_bases WHERE npc_id=?",
                arrayOf(targetId.toString())
            ).use { c -> if (c.moveToFirst()) c.getInt(0) else 0 }

            if (oldSightings == 0) {
                db.execSQL(
                    "INSERT INTO scouted_bases(npc_id,first_seen_at,last_seen_at,sightings,material_known) VALUES(?,?,?,?,0)",
                    arrayOf<Any?>(targetId, now, now, 1)
                )
            } else {
                db.execSQL(
                    "UPDATE scouted_bases SET last_seen_at=?, sightings=sightings+1, material_known=CASE WHEN sightings+1>=2 THEN 1 ELSE material_known END WHERE npc_id=?",
                    arrayOf<Any?>(now, targetId)
                )
            }

            val npc = db.rawQuery(
                "SELECT nickname, base_tier, is_alive FROM raid_npc_bases WHERE npc_id=?",
                arrayOf(targetId.toString())
            ).use { c ->
                if (c.moveToFirst()) Triple(c.getString(0), c.getString(1), c.getInt(2) == 1)
                else null
            }
            if (npc == null) {
                db.setTransactionSuccessful()
                return FarmScoutNotice(nextCheckpoint, chance, "Разведданные не удалось обновить: цель больше недоступна.", null)
            }

            val sightings = oldSightings + 1
            val message = when (sightings) {
                1 -> "🔭 Обнаружена новая база: ${npc.first}. Ты отметил её на карте, но пока не определил материал стен."
                2 -> "🔭 Ты снова нашёл базу ${npc.first}. Теперь удалось определить материал стен: ${npc.second}."
                else -> "🔭 Пока фармил, снова видел хату ${npc.first}, он вроде ещё жив. Разведданные обновлены."
            }
            db.setTransactionSuccessful()
            return FarmScoutNotice(
                nextCheckpoint, if (currentTargetId == null) chance else 0, message,
                RaidTarget(npc.first, if (sightings >= 2) npc.second else null, sightings, npc.third)
            )
        } finally {
            db.endTransaction()
        }
    }

    fun inventory(): Map<String, Int> = inventoryStorage.inventory(readableDatabase)

    fun amount(item: String): Int = inventoryStorage.amount(readableDatabase, item)

    fun storageInventory(): Map<String, Int> = inventoryStorage.storageInventory(readableDatabase)

    fun storageAmount(item: String): Int = inventoryStorage.storageAmount(readableDatabase, item)

    fun isOnOuting(): Boolean = inventoryStorage.isOnOuting(readableDatabase)

    fun moveItem(item: String, amount: Int, toStorage: Boolean): Boolean {
        if (amount <= 0) return false
        return inventoryStorage.moveItem(writableDatabase, item, amount, toStorage)
    }

    fun depositAll(): Int = inventoryStorage.depositAll(writableDatabase)

    private fun readAmountFrom(db: SQLiteDatabase, table: String, item: String): Int =
        inventoryStorage.readAmountFrom(db, table, item)

    private fun setAmountIn(db: SQLiteDatabase, table: String, item: String, amount: Int) =
        inventoryStorage.setAmountIn(db, table, item, amount)

    fun add(item: String, amount: Int) {
        if (amount <= 0) return
        inventoryStorage.add(writableDatabase, item, amount)
    }

    fun spend(cost: Map<String, Int>): Boolean = inventoryStorage.spend(writableDatabase, cost)

    private fun readAmount(db: SQLiteDatabase, item: String): Int =
        inventoryStorage.readInventoryAmount(db, item)

    private fun setAmount(db: SQLiteDatabase, item: String, amount: Int) =
        inventoryStorage.setInventoryAmount(db, item, amount)

    fun furnaceSnapshot(large: Boolean = false): FurnaceSnapshot {
        val db = readableDatabase
        val builtColumn = if (large) "has_large_furnace" else "has_furnace"
        val table = if (large) "large_furnace_state" else "furnace_state"
        val built = db.rawQuery("SELECT $builtColumn FROM profile WHERE id=1", null).use { c -> c.moveToFirst() && c.getInt(0) == 1 }
        return db.rawQuery("SELECT wood_in, ore_type, ore_in, start_time, duration_seconds, is_burning FROM $table WHERE id=1", null).use { c ->
            if (c.moveToFirst()) FurnaceSnapshot(built, c.getInt(5) == 1, c.getString(1), c.getInt(2), c.getInt(0), c.getLong(3), c.getInt(4))
            else FurnaceSnapshot(built, false, null, 0, 0, 0L, 0)
        }
    }

    fun placeLargeFurnace(): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val alreadyPlaced = db.rawQuery("SELECT has_large_furnace FROM profile WHERE id=1", null).use { c -> c.moveToFirst() && c.getInt(0) == 1 }
            if (alreadyPlaced || readAmountFrom(db, "base_storage", "large_furnace") < 1) return false
            setAmountIn(db, "base_storage", "large_furnace", readAmountFrom(db, "base_storage", "large_furnace") - 1)
            db.execSQL("UPDATE profile SET has_large_furnace=1 WHERE id=1")
            db.setTransactionSuccessful()
            return true
        } finally { db.endTransaction() }
    }
    fun buildFurnace(): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val built = db.rawQuery("SELECT has_furnace FROM profile WHERE id=1", null).use { c -> c.moveToFirst() && c.getInt(0) == 1 }
            if (built) return false
            val cost = mapOf("stone" to 200, "wood" to 100, "fuel" to 50)
            if (cost.any { (item, count) -> readAmountFrom(db, "base_storage", item) < count }) return false
            cost.forEach { (item, count) -> setAmountIn(db, "base_storage", item, readAmountFrom(db, "base_storage", item) - count) }
            db.execSQL("UPDATE profile SET has_furnace=1 WHERE id=1")
            db.setTransactionSuccessful()
            return true
        } finally { db.endTransaction() }
    }

    fun startFurnaceSmelt(mode: String, requested: Int, large: Boolean = false): Int {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val table = if (large) "large_furnace_state" else "furnace_state"
            val builtColumn = if (large) "has_large_furnace" else "has_furnace"
            val built = db.rawQuery("SELECT $builtColumn FROM profile WHERE id=1", null).use { c -> c.moveToFirst() && c.getInt(0) == 1 }
            if (!built) return 0
            val active = db.rawQuery("SELECT is_burning FROM $table WHERE id=1", null).use { c -> c.moveToFirst() && c.getInt(0) == 1 }
            if (active) return 0
            val woodAvailable = readAmountFrom(db, "base_storage", "wood")
            val oreKey: String?
            val oreType: String
            val actual: Int
            val woodNeeded: Int
            val oreNeeded: Int
            val duration: Int
            val capacity = if (large) 1000 else 200
            when (mode) {
                "metal" -> {
                    oreKey = "ore_metal"; oreType = "Металл"
                    actual = minOf(capacity, requested.coerceAtLeast(0), readAmountFrom(db, "base_storage", oreKey), woodAvailable)
                    woodNeeded = actual; oreNeeded = actual; duration = (actual * if (large) 1.8 else 1.2).roundToInt()
                }
                "sulfur" -> {
                    oreKey = "ore_sulfur"; oreType = "Сера"
                    actual = minOf(capacity, requested.coerceAtLeast(0), readAmountFrom(db, "base_storage", oreKey), woodAvailable)
                    woodNeeded = actual; oreNeeded = actual; duration = (actual * if (large) 1.8 else 1.2).roundToInt()
                }
                "hqm" -> {
                    oreKey = "ore_hqm"; oreType = "МВК"
                    actual = minOf(if (large) 100 else 20, requested.coerceAtLeast(0), readAmountFrom(db, "base_storage", oreKey), woodAvailable / 10)
                    woodNeeded = actual * 10; oreNeeded = actual; duration = (actual * if (large) 18.0 else 12.0).roundToInt()
                }
                "coal" -> {
                    oreKey = null; oreType = "Чистый уголь"
                    actual = minOf(capacity, requested.coerceAtLeast(0), woodAvailable)
                    woodNeeded = actual; oreNeeded = 0; duration = (actual * if (large) 1.8 else 1.2).roundToInt()
                }
                else -> return 0
            }
            if (actual <= 0) return 0
            setAmountIn(db, "base_storage", "wood", woodAvailable - woodNeeded)
            if (oreKey != null) {
                val oreAvailable = readAmountFrom(db, "base_storage", oreKey)
                setAmountIn(db, "base_storage", oreKey, oreAvailable - oreNeeded)
            }
            db.execSQL("UPDATE $table SET wood_in=?, ore_type=?, ore_in=?, start_time=?, duration_seconds=?, is_burning=1 WHERE id=1",
                arrayOf<Any?>(woodNeeded, oreType, oreNeeded, System.currentTimeMillis() / 1000L, duration.coerceAtLeast(1)))
            db.setTransactionSuccessful()
            return actual
        } finally { db.endTransaction() }
    }

    fun collectFurnace(large: Boolean = false): Map<String, Int> {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val table = if (large) "large_furnace_state" else "furnace_state"
            val state = db.rawQuery("SELECT wood_in, ore_type, ore_in, start_time, duration_seconds, is_burning FROM $table WHERE id=1", null).use { c ->
                if (c.moveToFirst()) FurnaceSnapshot(true, c.getInt(5) == 1, c.getString(1), c.getInt(2), c.getInt(0), c.getLong(3), c.getInt(4))
                else FurnaceSnapshot(true, false, null, 0, 0, 0L, 0)
            }
            if (!state.burning || !state.ready) return emptyMap()
            val output = linkedMapOf("charcoal" to (state.woodIn * 0.8).roundToInt())
            when (state.oreType) {
                "Металл" -> output["metal"] = state.oreIn
                "Сера" -> output["sulfur"] = state.oreIn
                "МВК" -> output["hqm"] = state.oreIn
            }
            output.forEach { (item, amount) ->
                if (amount > 0) setAmountIn(db, "base_storage", item, readAmountFrom(db, "base_storage", item) + amount)
            }
            db.execSQL("UPDATE $table SET wood_in=0, ore_type=NULL, ore_in=0, start_time=0, duration_seconds=0, is_burning=0 WHERE id=1")
            db.setTransactionSuccessful()
            return output
        } finally { db.endTransaction() }
    }

    fun hp(): Int {
        readableDatabase.rawQuery("SELECT hp FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getInt(0) else 100
        }
    }

    fun heal(amount: Int) {
        writableDatabase.execSQL("UPDATE profile SET hp=MIN(100,hp+?) WHERE id=1", arrayOf(amount))
    }

    fun healWithBandage(): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val bandages = readAmount(db, "bandage")
            if (bandages < 1) return false
            setAmount(db, "bandage", bandages - 1)
            db.execSQL("UPDATE profile SET hp=MIN(100,hp+15) WHERE id=1")
            db.setTransactionSuccessful()
            return true
        } finally {
            db.endTransaction()
        }
    }

    fun baseLevel(): String {
        readableDatabase.rawQuery("SELECT base_level FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getString(0) else "wood"
        }
    }

    fun upgradeBase(next: String, cost: Map<String, Int>): Boolean {
        val nextLevel = mapOf(
            "twig" to "wood",
            "wood" to "stone",
            "stone" to "metal",
            "metal" to "hqm"
        )
        if (cost.isEmpty() || cost.any { (item, count) -> item.isBlank() || count <= 0 }) return false

        val db = writableDatabase
        db.beginTransaction()
        try {
            val current = db.rawQuery("SELECT base_level FROM profile WHERE id=1", null).use { c ->
                if (c.moveToFirst()) c.getString(0) else return false
            }
            if (nextLevel[current] != next) return false
            if (cost.any { (item, count) -> readAmount(db, item) < count }) return false

            cost.forEach { (item, count) ->
                setAmount(db, item, readAmount(db, item) - count)
            }
            db.execSQL("UPDATE profile SET base_level=? WHERE id=1", arrayOf(next))
            db.setTransactionSuccessful()
            return true
        } finally {
            db.endTransaction()
        }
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
            val state = db.rawQuery("SELECT farm_started_at, road_started_at, radtown_started_at, rad_deadline, underwater_started_at, underwater_ready_at FROM profile WHERE id=1", null).use { c ->
                if (c.moveToFirst()) listOf(c.getLong(0), c.getLong(1), c.getLong(2), c.getLong(3), c.getLong(4), c.getLong(5))
                else listOf(0L, 0L, 0L, 0L, 0L, 0L)
            }
            // underwater_ready_at блокирует только повторный подводный фарм.
            val now = System.currentTimeMillis() / 1000L
            if (state[0] > 0L || state[1] > 0L || state[2] > 0L ||
                state[3] > 0L || state[4] > 0L
            ) return false
            val startedAt = now
            db.execSQL("UPDATE profile SET farm_started_at=? WHERE id=1 AND farm_started_at=0",arrayOf(startedAt))
            db.execSQL("UPDATE farm_scout_state SET farm_started_at=?,last_checkpoint=0,found_this_farm=0,current_target_npc_id=NULL WHERE id=1",arrayOf(startedAt))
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
                "ore_sulfur" to (minutes * Random.nextInt(60, 96) * mult).roundToInt(),
                "cloth" to (minutes * Random.nextInt(12, 21) * mult).roundToInt()
            ).filterValues { it > 0 }.toMutableMap()
            val interval = if (mult >= 2.0) 2.0 else if (mult > 1.0) 2.5 else 3.5
            val hqm = floor(minutes / interval).toInt()
            if (hqm > 0) loot["ore_hqm"] = hqm

            loot.forEach { (item, count) -> setAmount(db, item, readAmount(db, item) + count) }
            // Возвращение на базу запускает эффект комфорта: полное восстановление здоровья.
            // Во время фарма и любых боёв автоматического лечения нет.
            db.execSQL("UPDATE profile SET farm_started_at=0, hp=100 WHERE id=1 AND farm_started_at=?", arrayOf(started))
            db.setTransactionSuccessful()
            return loot
        } finally {
            db.endTransaction()
        }
    }


    fun farmSearchReadyAt(): Long {
        readableDatabase.rawQuery("SELECT farm_search_ready_at FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getLong(0) else 0L
        }
    }

    fun searchFarmer(): FarmerSearchResult {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val state = db.rawQuery(
                "SELECT farm_started_at, road_started_at, radtown_started_at, rad_deadline, farm_search_ready_at, underwater_started_at, underwater_ready_at FROM profile WHERE id=1", null
            ).use { c ->
                if (c.moveToFirst()) listOf(c.getLong(0), c.getLong(1), c.getLong(2), c.getLong(3), c.getLong(4), c.getLong(5), c.getLong(6))
                else listOf(0L, 0L, 0L, 0L, 0L, 0L, 0L)
            }
            val now = System.currentTimeMillis() / 1000L

            // Поиск фармилы — отдельный выбор вылазки, а не действие во время другой вылазки.
            if (state[0] > 0L) return FarmerSearchResult(false, "Ты уже отправился собирать ресурсы. Сначала забери добычу.", emptyList(), emptyMap(), false)
            if (state[1] > 0L) return FarmerSearchResult(false, "Сначала заверши вылазку на дорогу.", emptyList(), emptyMap(), false)
            if (state[2] > 0L || state[3] > 0L) return FarmerSearchResult(false, "Сначала вернись с вылазки на РТ.", emptyList(), emptyMap(), false)
            if (state[4] > now) return FarmerSearchResult(false, "Поиск доступен через ${state[4] - now} сек.", emptyList(), emptyMap(), false)
            if (state[5] > 0L) return FarmerSearchResult(false, "Сначала заверши подводную вылазку.", emptyList(), emptyMap(), false)

            // Любая попытка поиска запускает общий двухминутный кулдаун.
            db.execSQL("UPDATE profile SET farm_search_ready_at=? WHERE id=1", arrayOf(now + 120L))
            if (Random.nextDouble() >= 0.50) {
                db.execSQL("UPDATE profile SET hp=100 WHERE id=1")
                db.setTransactionSuccessful()
                return FarmerSearchResult(true, "Фармила не встретилась. Повтори поиск через 2 минуты.", emptyList(), emptyMap(), false)
            }

            val carried = linkedMapOf<String, Int>()
            db.rawQuery("SELECT item, amount FROM inventory WHERE amount>0", null).use { c ->
                while (c.moveToNext()) carried[c.getString(0)] = c.getInt(1)
            }
            val profile = db.rawQuery("SELECT equipped_weapon, armor_key, hp FROM profile WHERE id=1", null).use { c ->
                if (c.moveToFirst()) Triple(c.getString(0), c.getString(1) ?: "naked", c.getInt(2)) else Triple(null, "naked", 100)
            }
            val selectedWeapon = CombatEngine.selectBestWeapon(carried)
            val weaponAmmoKey = when (selectedWeapon) {
                "bow" -> "arrow"
                "revolver" -> "ammo_pistol"
                "semi_rifle", "smg", "ak47" -> "ammo_556"
                else -> null
            }
            val selectedAmmo = weaponAmmoKey?.let { carried[it] ?: 0 } ?: 0
            db.execSQL("UPDATE profile SET equipped_weapon=? WHERE id=1", arrayOf(selectedWeapon))
            val player = Combatant(
                "Ты", profile.third, selectedWeapon,
                if (selectedWeapon == "bow") selectedAmmo else 0,
                carried["bandage"] ?: 0, carried["syringe"] ?: 0, profile.second,
                if (selectedWeapon != null && selectedWeapon != "bow") selectedAmmo else 0
            )
            val npcBow = Random.nextBoolean()
            val npc = Combatant(if (npcBow) "Фармила с луком" else "Фармила без оружия",
                Random.nextInt(75, 101), if (npcBow) "bow" else null,
                if (npcBow) Random.nextInt(2, 7) else 0, Random.nextInt(0, 2), 0, "naked")
            val fight = CombatEngine.resolve(player, npc, "Поиск фармилы")
            val won = fight.winner == "player"
            val loot = linkedMapOf<String, Int>()
            if (won) {
                if (selectedWeapon == "bow") setAmountIn(db, "inventory", "arrow", fight.playerFinal.arrows)
                else if (weaponAmmoKey != null) setAmountIn(db, "inventory", weaponAmmoKey, fight.playerFinal.firearmAmmo)
                setAmountIn(db, "inventory", "bandage", fight.playerFinal.bandages)
                setAmountIn(db, "inventory", "syringe", fight.playerFinal.syringes)
                val npcLoot = linkedMapOf("wood" to Random.nextInt(20, 101), "stone" to Random.nextInt(10, 81), "cloth" to Random.nextInt(1, 16))
                if (Random.nextDouble() < 0.35) npcLoot["scrap"] = Random.nextInt(5, 21)
                if (npcBow) {
                    npcLoot["bow"] = 1
                    if (fight.opponentFinal.arrows > 0) npcLoot["arrow"] = fight.opponentFinal.arrows
                }
                if (fight.opponentFinal.bandages > 0) npcLoot["bandage"] = fight.opponentFinal.bandages
                npcLoot.forEach { (k, v) -> loot[k] = (loot[k] ?: 0) + v }
                loot.forEach { (k, v) -> setAmountIn(db, "inventory", k, readAmountFrom(db, "inventory", k) + v) }
            } else {
                db.execSQL("DELETE FROM inventory")
                loot.putAll(carried)
            }
            // Бой завершён, персонаж вернулся домой: комфорт базы восстанавливает здоровье.
            db.execSQL("UPDATE profile SET hp=100 WHERE id=1")
            db.setTransactionSuccessful()
            val resultLines = fight.log + if (won)
                listOf("🏆 Победа! Добыча фармилы перенесена в рюкзак: " + loot.entries.joinToString { "${it.key}: ${it.value}" })
            else listOf("☠️ Поражение. Потеряно: " + loot.entries.joinToString { "${it.key}: ${it.value}" })
            return FarmerSearchResult(
                true, if (won) "Победа!" else "Поражение.", resultLines, loot, true,
                if (won) loot.toMap() else emptyMap(),
                if (won) emptyMap() else carried.toMap()
            )
        } finally { db.endTransaction() }
    }

    // Админские бои запускают тот же экран отчёта, но фиксируют выбранный исход для проверки обоих окон.
    fun adminBotFight(forceWin: Boolean): FarmerSearchResult {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val carried = linkedMapOf<String, Int>()
            db.rawQuery("SELECT item, amount FROM inventory WHERE amount>0", null).use { c ->
                while (c.moveToNext()) carried[c.getString(0)] = c.getInt(1)
            }
            val profile = db.rawQuery("SELECT armor_key FROM profile WHERE id=1", null).use { c ->
                if (c.moveToFirst()) (c.getString(0) ?: "naked") else "naked"
            }
            val selectedWeapon = CombatEngine.selectBestWeapon(carried)
            val weaponAmmoKey = when (selectedWeapon) {
                "bow" -> "arrow"
                "revolver" -> "ammo_pistol"
                "semi_rifle", "smg", "ak47" -> "ammo_556"
                else -> null
            }
            val selectedAmmo = weaponAmmoKey?.let { carried[it] ?: 0 } ?: 0
            db.execSQL("UPDATE profile SET equipped_weapon=? WHERE id=1", arrayOf(selectedWeapon))
            val player = Combatant(
                "Ты", 100, selectedWeapon,
                if (selectedWeapon == "bow") selectedAmmo else 0,
                carried["bandage"] ?: 0, carried["syringe"] ?: 0, profile,
                if (selectedWeapon != null && selectedWeapon != "bow") selectedAmmo else 0
            )
            val bot = Combatant(
                "Бот", 100, "bow", 8, 1, 0, "armor_wood"
            )
            val simulated = CombatEngine.resolve(player, bot, "Бой с ботом")
            val won = forceWin
            val forcedPlayer = simulated.playerFinal.copy(
                hp = if (won) simulated.playerFinal.hp.coerceAtLeast(1) else 0
            )
            val forcedBot = simulated.opponentFinal.copy(
                hp = if (won) 0 else simulated.opponentFinal.hp.coerceAtLeast(1)
            )
            val outcomeLine = if (won) "🏆 Победил игрок. Тестовый исход: победа."
                else "☠️ Победил противник. Тестовый исход: поражение."
            val fight = simulated.copy(
                winner = if (won) "player" else "opponent",
                log = simulated.log.dropLast(1) + outcomeLine,
                playerFinal = forcedPlayer,
                opponentFinal = forcedBot
            )
            val loot = linkedMapOf<String, Int>()
            if (won) {
                if (selectedWeapon == "bow") setAmountIn(db, "inventory", "arrow", forcedPlayer.arrows)
                else if (weaponAmmoKey != null) setAmountIn(db, "inventory", weaponAmmoKey, forcedPlayer.firearmAmmo)
                setAmountIn(db, "inventory", "bandage", forcedPlayer.bandages)
                setAmountIn(db, "inventory", "syringe", forcedPlayer.syringes)
                loot["scrap"] = Random.nextInt(15, 41)
                loot["wood"] = Random.nextInt(30, 81)
                loot["stone"] = Random.nextInt(20, 61)
                loot["cloth"] = Random.nextInt(2, 9)
                loot.forEach { (item, count) ->
                    setAmountIn(db, "inventory", item, readAmountFrom(db, "inventory", item) + count)
                }
            } else {
                db.execSQL("DELETE FROM inventory")
                loot.putAll(carried)
            }
            db.execSQL("UPDATE profile SET hp=100 WHERE id=1")
            db.setTransactionSuccessful()
            val resultLines = fight.log + if (won)
                listOf("🏆 Победа! Ты забрал добычу бота.")
            else listOf("☠️ Поражение. Весь лут из рюкзака потерян.")
            return FarmerSearchResult(
                true, if (won) "Победа!" else "Поражение.", resultLines, loot, true,
                if (won) loot.toMap() else emptyMap(),
                if (won) emptyMap() else carried.toMap()
            )
        } finally {
            db.endTransaction()
        }
    }

    fun equipBow(): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            if (readAmount(db, "bow") <= 0) return false
            db.execSQL("UPDATE profile SET equipped_weapon='bow' WHERE id=1")
            db.setTransactionSuccessful()
            return true
        } finally {
            db.endTransaction()
        }
    }

    fun equippedWeapon(): String? {
        readableDatabase.rawQuery("SELECT equipped_weapon FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getString(0) else null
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
                "SELECT road_started_at, road_ready_at, farm_started_at, radtown_started_at, rad_deadline, underwater_started_at, underwater_ready_at FROM profile WHERE id=1", null
            ).use { c ->
                if (c.moveToFirst()) listOf(c.getLong(0), c.getLong(1), c.getLong(2), c.getLong(3), c.getLong(4), c.getLong(5), c.getLong(6))
                else listOf(0L, 0L, 0L, 0L, 0L, 0L, 0L)
            }
            val now = System.currentTimeMillis() / 1000L
            // underwater_ready_at относится только к повторному подводному фарму.
            if (state[0] > 0L || state[1] > now || state[2] > 0L || state[3] > 0L || state[4] > 0L || state[5] > 0L) return false
            db.execSQL("UPDATE profile SET road_started_at=? WHERE id=1", arrayOf(now))
            db.setTransactionSuccessful()
            return true
        } finally { db.endTransaction() }
    }


    fun claimRoad(): FarmerSearchResult {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val started = db.rawQuery("SELECT road_started_at FROM profile WHERE id=1", null).use { c ->
                if (c.moveToFirst()) c.getLong(0) else 0L
            }
            if (started <= 0L) return FarmerSearchResult(false, "Вылазка не активна.", emptyList(), emptyMap(), false)
            val now = System.currentTimeMillis() / 1000L
            if (now - started < 60L) return FarmerSearchResult(false, "Вылазка ещё не завершена.", emptyList(), emptyMap(), false)

            val roadLoot = linkedMapOf(
                "scrap" to Random.nextInt(15, 31),
                "cloth" to Random.nextInt(10, 26),
                "fuel" to Random.nextInt(5, 16)
            )
            if (Random.nextDouble() < 0.35) roadLoot["pipe"] = 1
            if (Random.nextDouble() < 0.15) roadLoot["keycard_green"] = 1
            if (Random.nextDouble() < 0.10) roadLoot["hazmat"] = 1
            if (Random.nextDouble() < 0.10) roadLoot["diving_tank"] = 1
            if (Random.nextDouble() < 0.15) roadLoot["roadsign"] = 1

            val encounter = Random.nextDouble() < 0.25
            var report = emptyList<String>()
            var resultLoot = roadLoot.toMutableMap()
            var battleStarted = false
            var lootGained: Map<String, Int> = emptyMap()
            var lootLost: Map<String, Int> = emptyMap()
            if (encounter) {
                val carried = linkedMapOf<String, Int>()
                db.rawQuery("SELECT item, amount FROM inventory WHERE amount>0", null).use { c ->
                    while (c.moveToNext()) carried[c.getString(0)] = c.getInt(1)
                }
                val profile = db.rawQuery("SELECT equipped_weapon, armor_key, hp FROM profile WHERE id=1", null).use { c ->
                    if (c.moveToFirst()) Triple(c.getString(0), c.getString(1) ?: "naked", c.getInt(2))
                    else Triple(null, "naked", 100)
                }
                val selectedWeapon = CombatEngine.selectBestWeapon(carried)
                val weaponAmmoKey = when (selectedWeapon) {
                    "bow" -> "arrow"
                    "revolver" -> "ammo_pistol"
                    "semi_rifle", "smg", "ak47" -> "ammo_556"
                    else -> null
                }
                val selectedAmmo = weaponAmmoKey?.let { carried[it] ?: 0 } ?: 0
                db.execSQL("UPDATE profile SET equipped_weapon=? WHERE id=1", arrayOf(selectedWeapon))
                val player = Combatant(
                    "Ты", profile.third, selectedWeapon,
                    if (selectedWeapon == "bow") selectedAmmo else 0,
                    carried["bandage"] ?: 0, carried["syringe"] ?: 0, profile.second,
                    if (selectedWeapon != null && selectedWeapon != "bow") selectedAmmo else 0
                )
            val npcBow = Random.nextBoolean()
                val npc = Combatant(if (npcBow) "Путник с луком" else "Путник без оружия",
                    Random.nextInt(75, 101), if (npcBow) "bow" else null,
                    if (npcBow) Random.nextInt(2, 7) else 0,
                    Random.nextInt(0, 2), 0, "naked")
                val fight = CombatEngine.resolve(player, npc, "Дорога")
                battleStarted = true
                val won = fight.winner == "player"
                if (won) {
                    if (selectedWeapon == "bow") setAmountIn(db, "inventory", "arrow", fight.playerFinal.arrows)
                    else if (weaponAmmoKey != null) setAmountIn(db, "inventory", weaponAmmoKey, fight.playerFinal.firearmAmmo)
                    setAmountIn(db, "inventory", "bandage", fight.playerFinal.bandages)
                    setAmountIn(db, "inventory", "syringe", fight.playerFinal.syringes)
                    roadLoot.forEach { (k,v) -> setAmountIn(db, "inventory", k, readAmountFrom(db, "inventory", k) + v) }
                    val npcLoot = linkedMapOf("scrap" to Random.nextInt(5, 21), "cloth" to Random.nextInt(1, 11))
                    if (npcBow) {
                        npcLoot["bow"] = 1
                        if (fight.opponentFinal.arrows > 0) npcLoot["arrow"] = fight.opponentFinal.arrows
                    }
                    if (fight.opponentFinal.bandages > 0) npcLoot["bandage"] = fight.opponentFinal.bandages
                    npcLoot.forEach { (k,v) -> setAmountIn(db, "inventory", k, readAmountFrom(db, "inventory", k) + v) }
                    resultLoot.clear()
                    roadLoot.forEach { (k,v) -> resultLoot[k] = v }
                    npcLoot.forEach { (k,v) -> resultLoot[k] = (resultLoot[k] ?: 0) + v }
                    lootGained = resultLoot.toMap()
                    report = fight.log + listOf("🏆 Победа! Добыча с дороги и противника перенесена в рюкзак: " +
                        resultLoot.entries.joinToString { "${it.key}: ${it.value}" })
                } else {
                    db.execSQL("DELETE FROM inventory")
                    resultLoot.clear()
                    resultLoot.putAll(carried)
                    roadLoot.forEach { (k,v) -> resultLoot[k] = (resultLoot[k] ?: 0) + v }
                    lootLost = resultLoot.toMap()
                    report = fight.log + listOf("☠️ Поражение. Рюкзак и добыча вылазки потеряны: " +
                        resultLoot.entries.joinToString { "${it.key}: ${it.value}" })
                }
                db.execSQL("UPDATE profile SET hp=? WHERE id=1", arrayOf(fight.playerFinal.hp))
            } else {
                roadLoot.forEach { (item, count) ->
                    setAmount(db, item, readAmount(db, item) + count)
                }
            }
            // Персонаж вернулся на базу: комфорт полностью восстанавливает здоровье
            // только после завершения вылазки, а не во время дорожной встречи.
            db.execSQL("UPDATE profile SET road_started_at=0, road_ready_at=?, hp=100 WHERE id=1", arrayOf(now + 300L))
            db.setTransactionSuccessful()
            return FarmerSearchResult(true, if (battleStarted) "Встреча на дороге" else "Вылазка завершена",
                report, resultLoot, battleStarted, lootGained, lootLost)
        } finally { db.endTransaction() }
    }


    fun underwaterStartedAt(): Long = readableDatabase.rawQuery("SELECT underwater_started_at FROM profile WHERE id=1", null).use { c -> if (c.moveToFirst()) c.getLong(0) else 0L }

    fun underwaterReadyAt(): Long = readableDatabase.rawQuery("SELECT underwater_ready_at FROM profile WHERE id=1", null).use { c -> if (c.moveToFirst()) c.getLong(0) else 0L }

    fun startUnderwater(): String {
        val db = writableDatabase
        db.beginTransaction()
        try {
            if (readAmount(db, "diving_tank") <= 0) return "no_tank"
            val state = db.rawQuery(
                "SELECT farm_started_at, road_started_at, radtown_started_at, rad_deadline, underwater_started_at, underwater_ready_at FROM profile WHERE id=1",
                null
            ).use { c ->
                if (c.moveToFirst()) LongArray(6) { c.getLong(it) } else return "busy"
            }
            val now = System.currentTimeMillis() / 1000L
            if (state[0] > 0L || state[1] > 0L || state[2] > 0L ||
                state[3] > now || state[4] > 0L
            ) return "busy"
            if (state[5] > now) return "cooldown"

            db.execSQL(
                "UPDATE profile SET underwater_started_at=? WHERE id=1",
                arrayOf(now)
            )
            db.setTransactionSuccessful()
            return "started"
        } finally {
            db.endTransaction()
        }
    }

    fun claimUnderwater(): Triple<Map<String, Int>, Boolean, Boolean>? {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val started = db.rawQuery("SELECT underwater_started_at FROM profile WHERE id=1", null).use { c -> if (c.moveToFirst()) c.getLong(0) else 0L }
            val now = System.currentTimeMillis() / 1000L
            if (started <= 0L || now - started < 60L) return null
            val loot = linkedMapOf(
                "scrap" to Random.nextInt(15, 31) * 2,
                "cloth" to Random.nextInt(10, 26) * 2,
                "fuel" to Random.nextInt(5, 16) * 3
            )
            if (Random.nextDouble() < 0.35) loot["pipe"] = 1
            if (Random.nextDouble() < 0.15) loot["keycard_green"] = 1
            if (Random.nextDouble() < 0.10) loot["hazmat"] = 1
            if (Random.nextDouble() < 0.10) loot["roadsign"] = 1
            val shark = Random.nextDouble() < 0.05
            if (shark && readAmountFrom(db, "inventory", "harpoon") > 0) {
                val arrows = readAmountFrom(db, "inventory", "ammo_harpoon")
                if (arrows > 0) setAmountIn(db, "inventory", "ammo_harpoon", arrows - 1)
                val bonusFuel = Random.nextInt(10, 21)
                loot["fuel"] = (loot["fuel"] ?: 0) + bonusFuel
            }
            loot.forEach { (item, count) -> setAmountIn(db, "inventory", item, readAmountFrom(db, "inventory", item) + count) }
            db.execSQL("UPDATE profile SET underwater_started_at=0, underwater_ready_at=?, hp=100 WHERE id=1", arrayOf(now + 300L))
            db.setTransactionSuccessful()
            return Triple(loot, shark, shark && readAmountFrom(db, "inventory", "harpoon") > 0)
        } finally { db.endTransaction() }
    }

    private fun eventRow(db: SQLiteDatabase = readableDatabase): LongArray {
        db.rawQuery("SELECT airdrop_next_at, airdrop_active_until, airdrop_joined, heli_next_at, heli_active_until, heli_hp, heli_shooting, heli_last_shot_at FROM event_state WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) LongArray(8) { c.getLong(it) } else LongArray(8)
        }
    }

    private fun awardEventLoot(db: SQLiteDatabase, loot: Map<String, Int>, event: String) {
        // Любая награда события сначала попадает в рюкзак игрока.
        loot.forEach { (item, count) ->
            setAmountIn(db, "inventory", item, readAmountFrom(db, "inventory", item) + count)
            val previous = db.rawQuery(
                "SELECT amount FROM pending_event_loot WHERE event=? AND item=?",
                arrayOf(event, item)
            ).use { c -> if (c.moveToFirst()) c.getInt(0) else 0 }
            db.insertWithOnConflict("pending_event_loot", null, ContentValues().apply {
                put("event", event)
                put("item", item)
                put("amount", previous + count)
            }, SQLiteDatabase.CONFLICT_REPLACE)
        }
    }

    /** Returns and clears event rewards that have not yet been shown to the player. */
    fun takePendingEventLoot(): Map<String, Map<String, Int>> {
        val hasPendingLoot = readableDatabase.rawQuery(
            "SELECT 1 FROM pending_event_loot LIMIT 1", null
        ).use { it.moveToFirst() }
        if (!hasPendingLoot) return emptyMap()

        val db = writableDatabase
        db.beginTransaction()
        try {
            val result = linkedMapOf<String, MutableMap<String, Int>>()
            db.rawQuery("SELECT event, item, amount FROM pending_event_loot ORDER BY event, item", null).use { c ->
                while (c.moveToNext()) {
                    val event = c.getString(0)
                    val item = c.getString(1)
                    val amount = c.getInt(2)
                    result.getOrPut(event) { linkedMapOf() }[item] = amount
                }
            }
            if (result.isNotEmpty()) db.delete("pending_event_loot", null, null)
            db.setTransactionSuccessful()
            return result.mapValues { it.value.toMap() }
        } finally {
            db.endTransaction()
        }
    }

    private fun rollAirdropLoot(): Map<String, Int> {
        val loot = linkedMapOf("scrap" to Random.nextInt(150, 301), "ammo_pistol" to Random.nextInt(20, 41), "ammo_556" to Random.nextInt(20, 41), (if (Random.nextDouble() < 0.5) "smg" else "semi_rifle") to 1, (if (Random.nextDouble() < 0.7) "armor_roadsign" else "armor_metal") to 1)
        if (Random.nextDouble() < 0.20) loot[if (Random.nextDouble() < 0.5) "c4" else "rocket"] = 1
        return loot
    }

    private fun awardAdminLoot(loot: Map<String, Int>): Map<String, Int> {
        val db = writableDatabase
        db.beginTransaction()
        try {
            loot.forEach { (item, count) ->
                setAmountIn(db, "inventory", item, readAmountFrom(db, "inventory", item) + count)
            }
            db.setTransactionSuccessful()
            return loot
        } finally {
            db.endTransaction()
        }
    }

    // Админ-вызовы выдают награду сразу: без запуска таймера, ожидания события и кулдауна.
    fun adminAirdrop(): Map<String, Int> = awardAdminLoot(rollAirdropLoot())

    fun adminHelicopter(): Map<String, Int> {
        val loot = linkedMapOf(
            "scrap" to Random.nextInt(300, 601),
            "hqm" to Random.nextInt(150, 251),
            "ammo_556" to Random.nextInt(100, 201),
            (if (Random.nextBoolean()) "rocket" else "c4") to 1
        )
        if (Random.nextBoolean()) loot["turret"] = 1
        return awardAdminLoot(loot)
    }

    private fun refreshEventState(db: SQLiteDatabase, now: Long) {
        val state = eventRow(db)
        var aNext = state[0]; var aUntil = state[1]; var joined = state[2]
        var hNext = state[3]; var hUntil = state[4]; var hHp = state[5].toInt(); var shooting = state[6]; var lastShot = state[7]
        if (aUntil == 0L && now >= aNext) { aUntil = now + 300L; aNext = now + 5 * 3600L; joined = 0L }
        else if (aUntil > 0L && now >= aUntil) { if (joined == 1L) awardEventLoot(db, rollAirdropLoot(), "airdrop"); aUntil = 0L; joined = 0L }
        if (hUntil == 0L && now >= hNext) { hUntil = now + 600L; hNext = now + 6 * 3600L; hHp = 300; shooting = 0L; lastShot = 0L }
        else if (hUntil > 0L && now >= hUntil) { hUntil = 0L; hHp = 300; shooting = 0L; lastShot = 0L }
        else if (hUntil > 0L && shooting == 1L && now - lastShot >= 3L) {
            val steps = ((now - lastShot) / 3L).toInt()
            val bullets = minOf(steps * 5, readAmountFrom(db, "inventory", "ammo_556"), hHp)
            if (bullets > 0) { setAmountIn(db, "inventory", "ammo_556", readAmountFrom(db, "inventory", "ammo_556") - bullets); hHp -= bullets; lastShot += steps * 3L }
            if (hHp <= 0) {
                val loot = linkedMapOf("scrap" to Random.nextInt(300, 601), "hqm" to Random.nextInt(150, 251), "ammo_556" to Random.nextInt(100, 201), (if (Random.nextDouble() < 0.5) "rocket" else "c4") to 1)
                if (Random.nextDouble() < 0.5) loot["turret"] = 1
                awardEventLoot(db, loot, "helicopter"); hUntil = 0L; hHp = 0; shooting = 0L; lastShot = 0L
            } else if (readAmountFrom(db, "inventory", "ammo_556") <= 0) { shooting = 0L; lastShot = 0L }
        }
        if (aNext != state[0] || aUntil != state[1] || joined != state[2] ||
            hNext != state[3] || hUntil != state[4] || hHp.toLong() != state[5] ||
            shooting != state[6] || lastShot != state[7]
        ) {
            db.execSQL("UPDATE event_state SET airdrop_next_at=?, airdrop_active_until=?, airdrop_joined=?, heli_next_at=?, heli_active_until=?, heli_hp=?, heli_shooting=?, heli_last_shot_at=? WHERE id=1", arrayOf<Any?>(aNext, aUntil, joined, hNext, hUntil, hHp, shooting, lastShot))
        }
    }

    fun eventsSnapshot(): EventSnapshot {
        val db = writableDatabase; db.beginTransaction()
        try {
            refreshEventState(db, System.currentTimeMillis() / 1000L)
            val state = eventRow(db)
            val weapon = db.rawQuery("SELECT equipped_weapon FROM profile WHERE id=1", null).use { c -> if (c.moveToFirst()) c.getString(0) else null }
            db.setTransactionSuccessful()
            return EventSnapshot(state[0], state[1], state[2] == 1L, state[3], state[4], state[5].toInt(), state[6] == 1L, readAmountFrom(db, "inventory", "ammo_556"), weapon)
        } finally { db.endTransaction() }
    }

    fun joinAirdrop(): String {
        val db = writableDatabase; db.beginTransaction()
        try {
            val now = System.currentTimeMillis() / 1000L; refreshEventState(db, now); val state = eventRow(db)
            if (state[1] <= now) return "inactive"
            if (state[2] == 1L) return "joined"
            if (isOnOuting()) return "busy"
            db.execSQL("UPDATE event_state SET airdrop_joined=1 WHERE id=1"); db.setTransactionSuccessful(); return "joined"
        } finally { db.endTransaction() }
    }

    fun setEquippedWeapon(item: String): Boolean {
        if (item !in listOf("bow", "revolver", "semi_rifle", "smg", "ak47")) return false
        val db = writableDatabase
        db.beginTransaction()
        try {
            if (readAmount(db, item) <= 0) return false
            db.execSQL("UPDATE profile SET equipped_weapon=? WHERE id=1", arrayOf(item))
            db.setTransactionSuccessful()
            return true
        } finally {
            db.endTransaction()
        }
    }

    fun startHeliAttack(): String {
        val db = writableDatabase; db.beginTransaction()
        try {
            val now = System.currentTimeMillis() / 1000L; refreshEventState(db, now); val state = eventRow(db)
            if (state[4] <= now) return "inactive"
            if (state[6] == 1L) return "shooting"
            val weapon = db.rawQuery("SELECT equipped_weapon FROM profile WHERE id=1", null).use { c -> if (c.moveToFirst()) c.getString(0) else null }
            if (weapon != "ak47") return "no_ak"
            if (readAmountFrom(db, "inventory", "ammo_556") <= 0) return "no_ammo"
            db.execSQL("UPDATE event_state SET heli_shooting=1, heli_last_shot_at=? WHERE id=1", arrayOf(now)); db.setTransactionSuccessful(); return "started"
        } finally { db.endTransaction() }
    }

    fun stopHeliAttack(): Boolean {
        val db = writableDatabase; db.beginTransaction()
        try {
            val state = eventRow(db); if (state[6] != 1L) return false
            db.execSQL("UPDATE event_state SET heli_shooting=0, heli_last_shot_at=0 WHERE id=1")
            db.setTransactionSuccessful(); return true
        } finally { db.endTransaction() }
    }
    fun workbenchLevel(): Int {
        readableDatabase.rawQuery("SELECT workbench_level FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getInt(0) else 0
        }
    }

    fun upgradeWorkbench(): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val level = db.rawQuery(
                "SELECT workbench_level FROM profile WHERE id=1",
                null
            ).use { c -> if (c.moveToFirst()) c.getInt(0) else return false }
            if (level >= 3) return false

            val cost = when (level) {
                0 -> mapOf("scrap" to 50, "wood" to 300, "metal" to 100)
                1 -> mapOf("scrap" to 250, "metal" to 500, "hqm" to 15)
                else -> mapOf("scrap" to 750, "metal" to 1000, "hqm" to 50)
            }
            if (cost.any { (item, count) -> readAmountFrom(db, "base_storage", item) < count }) return false

            cost.forEach { (item, count) ->
                setAmountIn(db, "base_storage", item, readAmountFrom(db, "base_storage", item) - count)
            }
            db.execSQL("UPDATE profile SET workbench_level=? WHERE id=1", arrayOf(level + 1))
            db.setTransactionSuccessful()
            return true
        } finally {
            db.endTransaction()
        }
    }

    private fun spendStorage(cost: Map<String, Int>): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            if (cost.any { (item, count) -> readAmountFrom(db, "base_storage", item) < count }) return false
            cost.forEach { (item, count) ->
                setAmountIn(db, "base_storage", item, readAmountFrom(db, "base_storage", item) - count)
            }
            db.setTransactionSuccessful()
            return true
        } finally { db.endTransaction() }
    }

    fun isBlueprintUnlocked(item: String): Boolean {
        readableDatabase.rawQuery("SELECT 1 FROM blueprints WHERE item=?", arrayOf(item)).use { c ->
            return c.moveToFirst()
        }
    }

    fun learnBlueprint(item: String, tier: Int, researchCost: Int): Boolean {
        if (tier <= 0) return true
        if (workbenchLevel() < tier) return false
        val db = writableDatabase
        db.beginTransaction()
        try {
            val alreadyLearned = db.rawQuery("SELECT 1 FROM blueprints WHERE item=?", arrayOf(item)).use { c -> c.moveToFirst() }
            if (alreadyLearned) {
                db.setTransactionSuccessful()
                return true
            }
            if (readAmountFrom(db, "base_storage", "scrap") < researchCost) return false
            if (researchCost > 0) setAmountIn(db, "base_storage", "scrap",
                readAmountFrom(db, "base_storage", "scrap") - researchCost)
            db.execSQL("INSERT OR REPLACE INTO blueprints(item, unlocked_at) VALUES(?, ?)",
                arrayOf<Any?>(item, System.currentTimeMillis() / 1000L))
            db.setTransactionSuccessful()
            return true
        } finally { db.endTransaction() }
    }

    fun craftItem(item: String, tier: Int, cost: Map<String, Int>, count: Int = 1): Boolean {
        if (count <= 0) return false
        val db = writableDatabase
        db.beginTransaction()
        try {
            val currentTier = db.rawQuery(
                "SELECT workbench_level FROM profile WHERE id=1",
                null
            ).use { c -> if (c.moveToFirst()) c.getInt(0) else 0 }
            if (currentTier < tier) return false
            if (tier > 0) {
                val unlocked = db.rawQuery(
                    "SELECT 1 FROM blueprints WHERE item=?",
                    arrayOf(item)
                ).use { c -> c.moveToFirst() }
                if (!unlocked) return false
            }
            if (cost.any { (resource, amount) -> readAmountFrom(db, "base_storage", resource) < amount }) return false
            cost.forEach { (resource, amount) ->
                setAmountIn(db, "base_storage", resource,
                    readAmountFrom(db, "base_storage", resource) - amount)
            }
            setAmountIn(db, "inventory", item, readAmountFrom(db, "inventory", item) + count)
            db.setTransactionSuccessful()
            return true
        } finally {
            db.endTransaction()
        }
    }

    fun craftHazmat(): Boolean {
        return craftItem("hazmat", 2, mapOf("cloth" to 40, "fuel" to 15, "metal" to 50, "scrap" to 10))
    }

    fun radDeadline(): Long {
        readableDatabase.rawQuery("SELECT rad_deadline FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getLong(0) else 0L
        }
    }

    fun startRadtown(card: String, ignoreCooldown: Boolean = false): String {
        if (card !in listOf("keycard_green", "keycard_blue", "keycard_red")) return "bad_card"

        val db = writableDatabase
        db.beginTransaction()
        try {
            if (readAmount(db, card) <= 0) return "no_card"
            val state = db.rawQuery(
                "SELECT radtown_started_at, rad_deadline, farm_started_at, road_started_at, underwater_started_at, underwater_ready_at, radtown_ready_at FROM profile WHERE id=1",
                null
            ).use { c ->
                if (c.moveToFirst()) LongArray(7) { c.getLong(it) } else return "busy"
            }
            val now = System.currentTimeMillis() / 1000L
            if (state[0] > 0L || state[1] > now || state[2] > 0L ||
                state[3] > 0L || state[4] > 0L
            ) return "busy"
            if (!ignoreCooldown && state[6] > now) return "cooldown"

            if (readAmount(db, "hazmat") <= 0) {
                db.execSQL(
                    "UPDATE profile SET rad_deadline=?, rad_card=? WHERE id=1",
                    arrayOf<Any?>(now + 10L, card)
                )
                db.setTransactionSuccessful()
                return "danger"
            }

            setAmount(db, card, readAmount(db, card) - 1)
            db.execSQL(
                "UPDATE profile SET radtown_started_at=?, radtown_card=? WHERE id=1",
                arrayOf<Any?>(now, card)
            )
            db.setTransactionSuccessful()
            return "started"
        } finally {
            db.endTransaction()
        }
    }

    fun escapeRadiation(): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val state = db.rawQuery("SELECT rad_deadline, rad_card FROM profile WHERE id=1", null).use { c ->
                if (c.moveToFirst()) c.getLong(0) to c.getString(1) else 0L to null
            }
            val now = System.currentTimeMillis() / 1000L
            if (state.first <= now || state.second.isNullOrBlank()) return false
            val card = state.second!!
            setAmountIn(db, "inventory", card, (readAmountFrom(db, "inventory", card) - 1).coerceAtLeast(0))
            db.execSQL("UPDATE profile SET rad_deadline=0, rad_card=NULL, hp=100 WHERE id=1")
            db.setTransactionSuccessful()
            return true
        } finally { db.endTransaction() }
    }

    fun failRadiation(): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val state = db.rawQuery("SELECT rad_deadline, rad_card FROM profile WHERE id=1", null).use { c ->
                if (c.moveToFirst()) c.getLong(0) to c.getString(1) else 0L to null
            }
            val now = System.currentTimeMillis() / 1000L
            if (state.first <= 0L || now < state.first) return false
            if (!state.second.isNullOrBlank()) {
                val card = state.second!!
                setAmountIn(db, "inventory", card, (readAmountFrom(db, "inventory", card) - 1).coerceAtLeast(0))
            }
            db.execSQL("DELETE FROM inventory")
            db.execSQL("UPDATE profile SET rad_deadline=0, rad_card=NULL, hp=0 WHERE id=1")
            db.setTransactionSuccessful()
            return true
        } finally { db.endTransaction() }
    }

    fun radtownStartedAt(): Long {
        readableDatabase.rawQuery("SELECT radtown_started_at FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getLong(0) else 0L
        }
    }

    fun radtownReadyAt(): Long {
        readableDatabase.rawQuery("SELECT radtown_ready_at FROM profile WHERE id=1", null).use { c ->
            return if (c.moveToFirst()) c.getLong(0) else 0L
        }
    }

    fun claimRadtown(): Map<String, Int> {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val state = db.rawQuery("SELECT radtown_started_at, radtown_card FROM profile WHERE id=1", null).use { c ->
                if (c.moveToFirst()) c.getLong(0) to c.getString(1) else 0L to null
            }
            val started = state.first
            val card = state.second
            val now = System.currentTimeMillis() / 1000L
            if (started <= 0L || now - started < 180L || card.isNullOrBlank()) return emptyMap()
            val loot = linkedMapOf(
                "scrap" to Random.nextInt(60, 121),
                "pipe" to Random.nextInt(1, 4),
                "hqm" to Random.nextInt(5, 16)
            )
            when (card) {
                "keycard_green" -> {
                    loot["scrap"] = loot.getValue("scrap") + Random.nextInt(30, 51)
                    loot["pipe"] = loot.getValue("pipe") + 1
                    loot["roadsign"] = Random.nextInt(1, 3)
                    loot["keycard_blue"] = 1
                }
                "keycard_blue" -> {
                    loot["scrap"] = loot.getValue("scrap") + Random.nextInt(60, 101)
                    loot["keycard_red"] = 1
                    if (Random.nextDouble() < 0.50) loot["semi_body"] = 1
                    if (Random.nextDouble() < 0.50) loot["smg_body"] = 1
                    if ("semi_body" !in loot && "smg_body" !in loot) loot["semi_body"] = 1
                    if (Random.nextDouble() < 0.25) loot["diving_tank"] = 1
                }
                "keycard_red" -> {
                    loot["scrap"] = loot.getValue("scrap") + Random.nextInt(100, 181)
                    loot["hqm"] = loot.getValue("hqm") + Random.nextInt(15, 31)
                    if (Random.nextDouble() < 0.40) loot["rifle_body"] = 1
                    if (Random.nextDouble() < 0.10) loot["c4"] = 1
                    else if (Random.nextDouble() < 0.15) loot["rocket"] = 1
                    if (Random.nextDouble() < 0.25) loot["large_furnace"] = 1
                }
            }
            loot.forEach { (item, count) ->
                setAmountIn(db, "inventory", item, readAmountFrom(db, "inventory", item) + count)
            }
            db.execSQL("UPDATE profile SET radtown_started_at=0, radtown_card=NULL, radtown_ready_at=?, hp=100 WHERE id=1", arrayOf(now + 900L))
            db.setTransactionSuccessful()
            return loot
        } finally { db.endTransaction() }
    }

    fun smelt(ore: String, product: String, orePerUnit: Int = 1): Int {
        require(orePerUnit > 0)
        val available = storageAmount(ore)
        val produced = available / orePerUnit
        if (produced <= 0) return 0
        val db = writableDatabase
        db.beginTransaction()
        try {
            val current = readAmountFrom(db, "base_storage", ore)
            val actual = current / orePerUnit
            if (actual <= 0) return 0
            setAmountIn(db, "base_storage", ore, current - actual * orePerUnit)
            setAmountIn(db, "base_storage", product, readAmountFrom(db, "base_storage", product) + actual)
            db.setTransactionSuccessful()
            return actual
        } finally { db.endTransaction() }
    }

    fun equipStonePickaxe(): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            if (readAmount(db, "pickaxe_stone") <= 0) return false
            db.execSQL("UPDATE profile SET pickaxe_key='pickaxe_stone' WHERE id=1")
            db.setTransactionSuccessful()
            return true
        } finally {
            db.endTransaction()
        }
    }

    fun equipIronPickaxe(): Boolean {
        val db = writableDatabase
        db.beginTransaction()
        try {
            if (readAmount(db, "pickaxe") <= 0) return false
            db.execSQL("UPDATE profile SET pickaxe_key='pickaxe' WHERE id=1")
            db.setTransactionSuccessful()
            return true
        } finally {
            db.endTransaction()
        }
    }
}
