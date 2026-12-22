package ru.oxide.offline

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class GameStoreMigrationTest {
    private lateinit var context: Context

    @Before
    fun setUp() {
        context = InstrumentationRegistry.getInstrumentation().targetContext
        context.deleteDatabase(DATABASE_NAME)
    }

    @After
    fun tearDown() {
        context.deleteDatabase(DATABASE_NAME)
    }

    @Test
    fun migratesSchema4To17WithoutDeletingInventory() {
        createSchema4Database()

        val store = GameStore(context)
        try {
            val db = store.writableDatabase
            assertEquals(17, db.version)
            assertEquals(125, scalarInt(db, "SELECT amount FROM inventory WHERE item='stone'"))
            assertEquals(2, scalarInt(db, "SELECT amount FROM inventory WHERE item='diving_tank'"))
            assertEquals(0, scalarInt(db, "SELECT COUNT(*) FROM inventory WHERE item='diving_suit'"))
            assertEquals(61, scalarInt(db, "SELECT hp FROM profile WHERE id=1"))
            assertEquals(0, scalarInt(db, "SELECT COUNT(*) FROM base_storage"))
        } finally {
            store.close()
        }
    }

    @Test
    fun baseUpgradeSpendsResourcesAndChangesLevelInOneOperation() {
        createSchema13Database()
        val store = GameStore(context)
        try {
            assertTrue(store.upgradeBase("metal", mapOf("stone" to 100)))
            assertEquals("metal", store.baseLevel())
            assertEquals(25, store.amount("stone"))
        } finally {
            store.close()
        }
    }

    @Test
    fun rejectedBaseUpgradeDoesNotSpendResources() {
        createSchema13Database()
        val store = GameStore(context)
        try {
            assertTrue(!store.upgradeBase("metal", mapOf("stone" to 126)))
            assertEquals("stone", store.baseLevel())
            assertEquals(125, store.amount("stone"))
            assertTrue(!store.upgradeBase("hqm", mapOf("stone" to 1)))
            assertEquals(125, store.amount("stone"))
        } finally {
            store.close()
        }
    }

    @Test
    fun bandageHealingConsumesOneBandageAndRestoresFifteenHealth() {
        createSchema13Database()
        val store = GameStore(context)
        try {
            store.add("bandage", 1)
            assertTrue(store.healWithBandage())
            assertEquals(88, store.hp())
            assertEquals(0, store.amount("bandage"))
            assertTrue(!store.healWithBandage())
            assertEquals(88, store.hp())
        } finally {
            store.close()
        }
    }

    @Test
    fun workbenchUpgradeConsumesStorageAndAdvancesLevelAtomically() {
        createSchema13Database()
        val store = GameStore(context)
        try {
            val db = store.writableDatabase
            db.execSQL("INSERT OR REPLACE INTO base_storage (item, amount) VALUES ('scrap', 50)")
            db.execSQL("INSERT OR REPLACE INTO base_storage (item, amount) VALUES ('wood', 300)")
            assertTrue(store.upgradeWorkbench())
            assertEquals(1, store.workbenchLevel())
            assertEquals(0, store.storageAmount("scrap"))
            assertEquals(0, store.storageAmount("wood"))
            assertEquals(540, store.storageAmount("metal"))
        } finally {
            store.close()
        }
    }

    @Test
    fun rejectedWorkbenchUpgradeDoesNotConsumeStorage() {
        createSchema13Database()
        val store = GameStore(context)
        try {
            assertTrue(!store.upgradeWorkbench())
            assertEquals(0, store.workbenchLevel())
            assertEquals(640, store.storageAmount("metal"))
            assertEquals(0, store.storageAmount("scrap"))
        } finally {
            store.close()
        }
    }

    @Test
    fun underwaterStartCannotBeDuplicated() {
        createSchema13Database()
        val store = GameStore(context)
        try {
            store.add("diving_tank", 1)
            assertEquals("started", store.startUnderwater())
            assertEquals("busy", store.startUnderwater())
        } finally {
            store.close()
        }
    }

    @Test
    fun radtownStartConsumesOnlyOneCardAndBlocksSecondStart() {
        createSchema13Database()
        val store = GameStore(context)
        try {
            store.add("keycard_green", 2)
            store.add("hazmat", 1)
            assertEquals("started", store.startRadtown("keycard_green"))
            assertEquals("busy", store.startRadtown("keycard_green"))
            assertEquals(1, store.amount("keycard_green"))
        } finally {
            store.close()
        }
    }

    @Test
    fun equipmentIsDerivedAutomaticallyFromBackpackContents() {
        createSchema13Database()
        val store = GameStore(context)
        try {
            assertTrue(!store.setEquippedWeapon("ak47"))
            assertTrue(store.equippedWeapon() == null)

            store.add("revolver", 1)
            store.add("ammo_pistol", 10)
            assertTrue(store.setEquippedWeapon("revolver"))
            assertEquals("revolver", store.equippedWeapon())

            store.add("ak47", 1)
            store.add("ammo_556", 10)
            assertTrue(store.setEquippedWeapon("ak47"))
            assertEquals("ak47", store.equippedWeapon())

            // ПЭшка и СМГ используют 9мм патроны, а не 5.56.
            val fallbackBackpack = mapOf(
                "ak47" to 1,
                "semi_rifle" to 1,
                "ammo_pistol" to 8
            )
            assertEquals("semi_rifle", BackpackCatalog.bestWeapon(fallbackBackpack))
            assertEquals("smg", BackpackCatalog.bestWeapon(fallbackBackpack + ("smg" to 1)))

            assertTrue(!store.equipBow())
            store.add("pickaxe_stone", 1)
            assertTrue(store.equipStonePickaxe())
            assertTrue(!store.equipIronPickaxe())
            store.add("pickaxe", 1)
            assertTrue(store.equipIronPickaxe())
            assertEquals("pickaxe", BackpackCatalog.bestTool(store.inventory(), "pickaxe"))
        } finally {
            store.close()
        }
    }

    @Test
    fun migratesLegacyWeaponArmorAndToolSlotsIntoBackpack() {
        createSchema13Database()
        val legacy = SQLiteDatabase.openDatabase(
            context.getDatabasePath(DATABASE_NAME).absolutePath,
            null,
            SQLiteDatabase.OPEN_READWRITE
        )
        legacy.execSQL("INSERT INTO inventory (item, amount) VALUES ('revolver', 1)")
        legacy.execSQL("INSERT INTO inventory (item, amount) VALUES ('ammo_pistol', 10)")
        legacy.execSQL("INSERT INTO inventory (item, amount) VALUES ('armor_wood', 1)")
        legacy.execSQL("INSERT INTO inventory (item, amount) VALUES ('pickaxe_stone', 1)")
        legacy.execSQL("UPDATE profile SET equipped_weapon='revolver', armor_key='armor_wood', pickaxe_key='pickaxe_stone' WHERE id=1")
        legacy.version = 16
        legacy.close()

        val store = GameStore(context)
        try {
            store.writableDatabase
            assertEquals(1, store.amount("revolver"))
            assertEquals(1, store.amount("armor_wood"))
            assertEquals(1, store.amount("pickaxe_stone"))
            assertEquals("revolver", store.equippedWeapon())
            assertEquals("armor_wood", BackpackCatalog.bestArmor(store.inventory()))
        } finally {
            store.close()
        }
    }

    @Test
    fun craftingChecksWorkbenchBlueprintAndResourcesInSameTransaction() {
        createSchema13Database()
        val store = GameStore(context)
        try {
            val db = store.writableDatabase
            db.execSQL("UPDATE profile SET workbench_level=1 WHERE id=1")
            db.execSQL("INSERT INTO base_storage (item, amount) VALUES ('scrap', 20)")
            assertTrue(!store.craftItem("hazmat", 1, mapOf("scrap" to 10)))
            assertEquals(20, store.storageAmount("scrap"))
            assertEquals(0, store.amount("hazmat"))

            db.execSQL("INSERT INTO blueprints (item, unlocked_at) VALUES ('hazmat', 1)")
            assertTrue(store.craftItem("hazmat", 1, mapOf("scrap" to 10)))
            assertEquals(10, store.storageAmount("scrap"))
            assertEquals(1, store.amount("hazmat"))
        } finally {
            store.close()
        }
    }

    private fun createSchema4Database() {
        val file = context.getDatabasePath(DATABASE_NAME)
        file.parentFile?.mkdirs()
        val db = SQLiteDatabase.openOrCreateDatabase(file, null)
        db.execSQL("CREATE TABLE inventory (item TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
        db.execSQL("CREATE TABLE profile (id INTEGER PRIMARY KEY CHECK(id=1), hp INTEGER NOT NULL, base_level TEXT NOT NULL, created_at INTEGER NOT NULL, farm_started_at INTEGER NOT NULL DEFAULT 0, pickaxe_key TEXT, road_started_at INTEGER NOT NULL DEFAULT 0, road_ready_at INTEGER NOT NULL DEFAULT 0)")
        db.execSQL("INSERT INTO profile (id, hp, base_level, created_at, farm_started_at, road_started_at, road_ready_at) VALUES (1, 61, 'wood', 1700000000000, 0, 0, 0)")
        db.execSQL("INSERT INTO inventory (item, amount) VALUES ('stone', 125)")
        db.execSQL("INSERT INTO inventory (item, amount) VALUES ('diving_suit', 2)")
        db.version = 4
        db.close()
    }

    @Test
    fun migratesSchema13To17WithoutLosingPlayerData() {
        createSchema13Database()

        val store = GameStore(context)
        try {
            val db = store.writableDatabase
            assertEquals(17, db.version)
            assertEquals(125, scalarInt(db, "SELECT amount FROM inventory WHERE item='stone'"))
            assertEquals(640, scalarInt(db, "SELECT amount FROM base_storage WHERE item='metal'"))
            assertEquals(73, scalarInt(db, "SELECT hp FROM profile WHERE id=1"))
            assertEquals(0, scalarInt(db, "SELECT COUNT(*) FROM pending_event_loot"))
            assertEquals(6, scalarInt(db, "SELECT COUNT(*) FROM raid_npc_bases"))
            assertTrue(hasColumn(db, "farm_scout_state", "current_target_npc_id"))
        } finally {
            store.close()
        }
    }

    @Test
    fun migratesSchema15To17AndPreservesScoutingProgress() {
        createSchema13Database()
        val legacy = SQLiteDatabase.openDatabase(
            context.getDatabasePath(DATABASE_NAME).absolutePath,
            null,
            SQLiteDatabase.OPEN_READWRITE
        )
        legacy.execSQL(
            "CREATE TABLE pending_event_loot (event TEXT NOT NULL, item TEXT NOT NULL, amount INTEGER NOT NULL, PRIMARY KEY(event, item))"
        )
        legacy.execSQL(
            "INSERT INTO pending_event_loot (event, item, amount) VALUES ('airdrop', 'scrap', 17)"
        )
        createScoutingTablesWithoutTarget(legacy)
        legacy.execSQL(
            "INSERT INTO farm_scout_state (id, farm_started_at, last_checkpoint, found_this_farm) VALUES (1, 1234, 2, 1)"
        )
        legacy.version = 15
        legacy.close()

        val store = GameStore(context)
        try {
            val db = store.writableDatabase
            assertEquals(17, db.version)
            assertEquals(17, scalarInt(db, "SELECT amount FROM pending_event_loot WHERE event='airdrop' AND item='scrap'"))
            assertEquals(2, scalarInt(db, "SELECT last_checkpoint FROM farm_scout_state WHERE id=1"))
            assertTrue(hasColumn(db, "farm_scout_state", "current_target_npc_id"))
        } finally {
            store.close()
        }
    }

    private fun createSchema13Database() {
        val file = context.getDatabasePath(DATABASE_NAME)
        file.parentFile?.mkdirs()
        val db = SQLiteDatabase.openOrCreateDatabase(file, null)
        db.execSQL("CREATE TABLE inventory (item TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
        db.execSQL("CREATE TABLE base_storage (item TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
        db.execSQL("CREATE TABLE blueprints (item TEXT PRIMARY KEY, unlocked_at INTEGER NOT NULL)")
        db.execSQL("CREATE TABLE furnace_state (id INTEGER PRIMARY KEY CHECK(id=1), wood_in INTEGER NOT NULL DEFAULT 0, ore_type TEXT, ore_in INTEGER NOT NULL DEFAULT 0, start_time INTEGER NOT NULL DEFAULT 0, duration_seconds INTEGER NOT NULL DEFAULT 0, is_burning INTEGER NOT NULL DEFAULT 0)")
        db.execSQL("INSERT INTO furnace_state (id) VALUES (1)")
        db.execSQL("CREATE TABLE large_furnace_state (id INTEGER PRIMARY KEY CHECK(id=1), wood_in INTEGER NOT NULL DEFAULT 0, ore_type TEXT, ore_in INTEGER NOT NULL DEFAULT 0, start_time INTEGER NOT NULL DEFAULT 0, duration_seconds INTEGER NOT NULL DEFAULT 0, is_burning INTEGER NOT NULL DEFAULT 0)")
        db.execSQL("INSERT INTO large_furnace_state (id) VALUES (1)")
        db.execSQL("CREATE TABLE event_state (id INTEGER PRIMARY KEY CHECK(id=1), airdrop_next_at INTEGER NOT NULL, airdrop_active_until INTEGER NOT NULL DEFAULT 0, airdrop_joined INTEGER NOT NULL DEFAULT 0, heli_next_at INTEGER NOT NULL, heli_active_until INTEGER NOT NULL DEFAULT 0, heli_hp INTEGER NOT NULL DEFAULT 300, heli_shooting INTEGER NOT NULL DEFAULT 0, heli_last_shot_at INTEGER NOT NULL DEFAULT 0)")
        db.execSQL("INSERT INTO event_state (id, airdrop_next_at, heli_next_at) VALUES (1, 1000, 2000)")
        db.execSQL("CREATE TABLE profile (id INTEGER PRIMARY KEY CHECK(id=1), hp INTEGER NOT NULL, base_level TEXT NOT NULL, created_at INTEGER NOT NULL, farm_started_at INTEGER NOT NULL DEFAULT 0, pickaxe_key TEXT, road_started_at INTEGER NOT NULL DEFAULT 0, road_ready_at INTEGER NOT NULL DEFAULT 0, farm_search_ready_at INTEGER NOT NULL DEFAULT 0, equipped_weapon TEXT, armor_key TEXT NOT NULL DEFAULT 'naked', workbench_level INTEGER NOT NULL DEFAULT 0, has_furnace INTEGER NOT NULL DEFAULT 0, has_large_furnace INTEGER NOT NULL DEFAULT 0, rad_deadline INTEGER NOT NULL DEFAULT 0, rad_card TEXT, radtown_started_at INTEGER NOT NULL DEFAULT 0, radtown_ready_at INTEGER NOT NULL DEFAULT 0, radtown_card TEXT, underwater_started_at INTEGER NOT NULL DEFAULT 0, underwater_ready_at INTEGER NOT NULL DEFAULT 0)")
        db.execSQL("INSERT INTO profile (id, hp, base_level, created_at) VALUES (1, 73, 'stone', 1700000000000)")
        db.execSQL("INSERT INTO inventory (item, amount) VALUES ('stone', 125)")
        db.execSQL("INSERT INTO base_storage (item, amount) VALUES ('metal', 640)")
        db.version = 13
        db.close()
    }

    private fun createScoutingTablesWithoutTarget(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE raid_npc_bases (npc_id INTEGER PRIMARY KEY, nickname TEXT NOT NULL, base_tier TEXT NOT NULL, is_alive INTEGER NOT NULL DEFAULT 1)")
        db.execSQL("CREATE TABLE scouted_bases (npc_id INTEGER PRIMARY KEY, first_seen_at INTEGER NOT NULL, last_seen_at INTEGER NOT NULL, sightings INTEGER NOT NULL DEFAULT 1, material_known INTEGER NOT NULL DEFAULT 0)")
        db.execSQL("CREATE TABLE farm_scout_state (id INTEGER PRIMARY KEY CHECK(id=1), farm_started_at INTEGER NOT NULL DEFAULT 0, last_checkpoint INTEGER NOT NULL DEFAULT 0, found_this_farm INTEGER NOT NULL DEFAULT 0)")
        db.execSQL("INSERT OR IGNORE INTO farm_scout_state (id) VALUES (1)")
        val bases = listOf(
            Triple(1, "Антон", "wood"),
            Triple(2, "Беркут", "stone"),
            Triple(3, "Седой", "metal"),
            Triple(4, "Клык", "hqm"),
            Triple(5, "Шаман", "twig"),
            Triple(6, "Грач", "stone")
        )
        bases.forEach { (id, name, tier) ->
            db.execSQL(
                "INSERT INTO raid_npc_bases (npc_id, nickname, base_tier, is_alive) VALUES (?, ?, ?, 1)",
                arrayOf<Any>(id, name, tier)
            )
        }
    }

    private fun scalarInt(db: SQLiteDatabase, sql: String): Int =
        db.rawQuery(sql, null).use { cursor ->
            assertTrue("Expected a row for: $sql", cursor.moveToFirst())
            cursor.getInt(0)
        }

    private fun hasColumn(db: SQLiteDatabase, table: String, column: String): Boolean =
        db.rawQuery("PRAGMA table_info($table)", null).use { cursor ->
            val nameIndex = cursor.getColumnIndexOrThrow("name")
            var found = false
            while (cursor.moveToNext()) {
                if (cursor.getString(nameIndex) == column) found = true
            }
            found
        }

    companion object {
        private const val DATABASE_NAME = "oxide_offline.db"
    }
}
