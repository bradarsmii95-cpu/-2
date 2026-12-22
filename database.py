"""
База данных SQLite для Rust Text Game Telegram Bot
"""
import sqlite3
import time
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "rust_game.db")

def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=15000;")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    c = conn.cursor()
    
    # 1. Таблица игроков
    c.execute("""
    CREATE TABLE IF NOT EXISTS players (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        first_name TEXT,
        hp INTEGER DEFAULT 100,
        equipped_weapon TEXT DEFAULT NULL,
        equipped_armor TEXT DEFAULT 'naked',
        pocket_arrows INTEGER DEFAULT 0,
        pocket_harpoon INTEGER DEFAULT 0,
        pocket_pistol_ammo INTEGER DEFAULT 0,
        pocket_rifle_ammo INTEGER DEFAULT 0,
        pocket_bandages INTEGER DEFAULT 0,
        pocket_syringes INTEGER DEFAULT 0,
        pocket_keycard TEXT DEFAULT NULL,
        base_tier TEXT DEFAULT 'wood',
        cabinet_res INTEGER DEFAULT 240,
        cabinet_paid_until REAL DEFAULT 0,
        is_decaying INTEGER DEFAULT 0,
        decay_notified INTEGER DEFAULT 0,
        shield_until REAL DEFAULT 0,
        workbench_level INTEGER DEFAULT 0,
        has_furnace INTEGER DEFAULT 0,
        equipped_pickaxe TEXT DEFAULT NULL,
        equipped_knife TEXT DEFAULT NULL,
        pvp_kills INTEGER DEFAULT 0,
        raids_won INTEGER DEFAULT 0,
        airdrops_won INTEGER DEFAULT 0,
        helis_downed INTEGER DEFAULT 0,
        created_at REAL DEFAULT 0,
        last_action REAL DEFAULT 0
    )
    """)
    
    # 2. Склад / Сундук базы (ресурсы и предметы)
    c.execute("""
    CREATE TABLE IF NOT EXISTS storage (
        user_id INTEGER,
        item_id TEXT,
        count INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, item_id)
    )
    """)
    
    # 3. Единый постоянный рюкзак игрока: все переносимые предметы и ресурсы.
    c.execute("""
    CREATE TABLE IF NOT EXISTS backpack (
        user_id INTEGER NOT NULL,
        item_id TEXT NOT NULL,
        item_type TEXT NOT NULL DEFAULT 'resource',
        count INTEGER NOT NULL DEFAULT 0 CHECK(count >= 0),
        PRIMARY KEY (user_id, item_id)
    )
    """)
    c.execute("CREATE INDEX IF NOT EXISTS idx_backpack_user ON backpack(user_id)")
    try:
        c.execute("ALTER TABLE backpack ADD COLUMN item_type TEXT NOT NULL DEFAULT 'resource'")
    except Exception:
        pass
    # Одноразовый перенос старого складского инвентаря в единый рюкзак.
    # После перехода storage больше не является источником предметов.
    c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (migration_id TEXT PRIMARY KEY, applied_at REAL)")
    c.execute("SELECT 1 FROM schema_migrations WHERE migration_id = ?",
              ("unified_backpack_storage_cutover_v1",))
    if not c.fetchone():
        c.execute("SELECT user_id, item_id, count FROM storage WHERE count > 0")
        for stored in c.fetchall():
            c.execute("""
                INSERT INTO backpack (user_id, item_id, item_type, count)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, item_id) DO UPDATE SET
                    count = count + excluded.count,
                    item_type = excluded.item_type
            """, (stored["user_id"], stored["item_id"],
                  config.get_item_class(stored["item_id"]), stored["count"]))
        c.execute("DELETE FROM storage")
        c.execute("INSERT INTO schema_migrations (migration_id, applied_at) VALUES (?, ?)",
                  ("unified_backpack_storage_cutover_v1", time.time()))

    # Поддерживаем типы строк в соответствии с актуальным реестром предметов.
    c.execute("SELECT item_id FROM backpack")
    for item_row in c.fetchall():
        c.execute("UPDATE backpack SET item_type = ? WHERE item_id = ?",
                  (config.get_item_class(item_row["item_id"]), item_row["item_id"]))

    # 3. Изученные чертежи
    c.execute("""
    CREATE TABLE IF NOT EXISTS blueprints (
        user_id INTEGER,
        item_id TEXT,
        unlocked_at REAL,
        PRIMARY KEY (user_id, item_id)
    )
    """)
    
    # 4. Печи (активная плавка)
    c.execute("""
    CREATE TABLE IF NOT EXISTS furnaces (
        user_id INTEGER PRIMARY KEY,
        wood_in INTEGER DEFAULT 0,
        ore_type TEXT DEFAULT NULL,
        ore_in INTEGER DEFAULT 0,
        start_time REAL DEFAULT 0,
        duration_seconds REAL DEFAULT 0,
        is_burning INTEGER DEFAULT 0
    )
    """)
    
    # 5. Активные вылазки
    c.execute("""
    CREATE TABLE IF NOT EXISTS excursions (
        user_id INTEGER PRIMARY KEY,
        excursion_type TEXT,
        card_used TEXT DEFAULT NULL,
        start_time REAL,
        finish_time REAL,
        chat_id INTEGER,
        message_id INTEGER,
        intercepted_by INTEGER DEFAULT NULL,
        last_scout_checkpoint INTEGER DEFAULT 0
    )
    """)
    # Старое временное хранилище вылазки больше не используется.
    try:
        c.execute("ALTER TABLE excursions DROP COLUMN backpack")
    except Exception:
        pass

    # 6. Кулдауны на вылазки
    c.execute("""
    CREATE TABLE IF NOT EXISTS cooldowns (
        user_id INTEGER,
        action_type TEXT,
        ready_at REAL,
        PRIMARY KEY (user_id, action_type)
    )
    """)
    
    # 7. Активные рейды
    c.execute("""
    CREATE TABLE IF NOT EXISTS active_raids (
        raid_id INTEGER PRIMARY KEY AUTOINCREMENT,
        attacker_id INTEGER,
        defender_id INTEGER,
        explosive_item TEXT,
        explosive_count INTEGER,
        start_time REAL,
        finish_time REAL,
        chat_id INTEGER,
        message_id INTEGER,
        defender_defended INTEGER DEFAULT 0,
        is_resolved INTEGER DEFAULT 0
    )
    """)
    
    # 8. Сгнившие руины (3-минутный ивент мародёрства)
    c.execute("""
    CREATE TABLE IF NOT EXISTS ruined_bases (
        base_id INTEGER PRIMARY KEY AUTOINCREMENT,
        owner_id INTEGER,
        owner_name TEXT,
        chat_id INTEGER,
        message_id INTEGER,
        expires_at REAL,
        is_looted INTEGER DEFAULT 0
    )
    """)
    
    # 9. Участники мародёрства на конкретных руинах
    c.execute("""
    CREATE TABLE IF NOT EXISTS ruin_looters (
        base_id INTEGER,
        user_id INTEGER,
        registered_at REAL,
        PRIMARY KEY (base_id, user_id)
    )
    """)
    
    # 10. Активные Аирдропы
    c.execute("""
    CREATE TABLE IF NOT EXISTS airdrops (
        airdrop_id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id INTEGER,
        message_id INTEGER,
        expires_at REAL,
        is_looted INTEGER DEFAULT 0
    )
    """)
    
    # 11. Участники захвата Аирдропа
    c.execute("""
    CREATE TABLE IF NOT EXISTS airdrop_looters (
        airdrop_id INTEGER,
        user_id INTEGER,
        registered_at REAL,
        PRIMARY KEY (airdrop_id, user_id)
    )
    """)
    
    # 12. Авторизованные чаты/группы сообщества (защита паролем)
    c.execute("""
    CREATE TABLE IF NOT EXISTS authorized_chats (
        chat_id INTEGER PRIMARY KEY,
        authorized_by INTEGER,
        authorized_at REAL,
        title TEXT
    )
    """)

    # 13. Радиационные тревоги на РТ без хазмата (10-секундный таймер спасения)
    c.execute("""
    CREATE TABLE IF NOT EXISTS rad_emergencies (
        user_id INTEGER PRIMARY KEY,
        deadline REAL,
        chat_id INTEGER,
        message_id INTEGER,
        card_lost TEXT
    )
    """)

    # Миграция: добавление pocket_arrows, если колонка отсутствует
    try:
        c.execute("ALTER TABLE players ADD COLUMN pocket_arrows INTEGER DEFAULT 0")
    except Exception:
        pass

    # Миграция: добавление thread_id в authorized_chats
    try:
        c.execute("ALTER TABLE authorized_chats ADD COLUMN thread_id INTEGER DEFAULT NULL")
    except Exception:
        pass

    # Миграция: добавление инструментов (кирка и нож) в players
    try:
        c.execute("ALTER TABLE players ADD COLUMN equipped_pickaxe TEXT DEFAULT NULL")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE players ADD COLUMN equipped_knife TEXT DEFAULT NULL")
    except Exception:
        pass

    # Миграция: статистика и суммарный рейтинг (PvP фраги, рейды, аирдропы)
    try:
        c.execute("ALTER TABLE players ADD COLUMN pvp_kills INTEGER DEFAULT 0")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE players ADD COLUMN raids_won INTEGER DEFAULT 0")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE players ADD COLUMN airdrops_won INTEGER DEFAULT 0")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE players ADD COLUMN has_turret INTEGER DEFAULT 0")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE players ADD COLUMN turret_ammo INTEGER DEFAULT 0")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE players ADD COLUMN has_large_furnace INTEGER DEFAULT 0")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE players ADD COLUMN pocket_harpoon INTEGER DEFAULT 0")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE players ADD COLUMN helis_downed INTEGER DEFAULT 0")
    except Exception:
        pass

    # Миграция: чекпоинт разведки баз на вылазке (excursions.last_scout_checkpoint)
    try:
        c.execute("ALTER TABLE excursions ADD COLUMN last_scout_checkpoint INTEGER DEFAULT 0")
    except Exception:
        pass

    # 13. Большие печи базы (до 2 печей на пользователя, слоты 1 и 2)
    c.execute("PRAGMA table_info(large_furnaces)")
    cols = [col[1] for col in c.fetchall()]
    if cols and "slot" not in cols:
        c.execute("""
        CREATE TABLE large_furnaces_v2 (
            user_id INTEGER,
            slot INTEGER DEFAULT 1,
            wood_in INTEGER DEFAULT 0,
            ore_type TEXT DEFAULT NULL,
            ore_in INTEGER DEFAULT 0,
            start_time REAL DEFAULT 0,
            duration_seconds REAL DEFAULT 0,
            is_burning INTEGER DEFAULT 0,
            PRIMARY KEY (user_id, slot)
        )
        """)
        c.execute("""
        INSERT INTO large_furnaces_v2 (user_id, slot, wood_in, ore_type, ore_in, start_time, duration_seconds, is_burning)
        SELECT user_id, 1, wood_in, ore_type, ore_in, start_time, duration_seconds, is_burning FROM large_furnaces
        """)
        c.execute("DROP TABLE large_furnaces")
        c.execute("ALTER TABLE large_furnaces_v2 RENAME TO large_furnaces")
    elif not cols:
        c.execute("""
        CREATE TABLE IF NOT EXISTS large_furnaces (
            user_id INTEGER,
            slot INTEGER DEFAULT 1,
            wood_in INTEGER DEFAULT 0,
            ore_type TEXT DEFAULT NULL,
            ore_in INTEGER DEFAULT 0,
            start_time REAL DEFAULT 0,
            duration_seconds REAL DEFAULT 0,
            is_burning INTEGER DEFAULT 0,
            PRIMARY KEY (user_id, slot)
        )
        """)

    # 14. Патрульный вертолёт
    c.execute("""
    CREATE TABLE IF NOT EXISTS active_heli (
        heli_id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id INTEGER,
        message_id INTEGER,
        hp INTEGER DEFAULT 300,
        max_hp INTEGER DEFAULT 300,
        current_target_id INTEGER,
        created_at REAL,
        expires_at REAL,
        is_downed INTEGER DEFAULT 0,
        is_shooting INTEGER DEFAULT 0,
        last_shot_time REAL DEFAULT 0,
        last_msg_edit REAL DEFAULT 0
    )
    """)
    for col_def in [
        "is_shooting INTEGER DEFAULT 0",
        "last_shot_time REAL DEFAULT 0",
        "last_msg_edit REAL DEFAULT 0"
    ]:
        try:
            c.execute(f"ALTER TABLE active_heli ADD COLUMN {col_def}")
        except Exception:
            pass
    
    # 15. Системные настройки и таймеры сервера (персистентное хранилище)
    c.execute("""
    CREATE TABLE IF NOT EXISTS server_settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)
    
    # 15. Зал Славы чемпионов вайпов (сохраняется при вайпах)
    c.execute("""
    CREATE TABLE IF NOT EXISTS wipe_champions (
        season_num INTEGER PRIMARY KEY,
        user_id INTEGER,
        name TEXT,
        username TEXT,
        score INTEGER,
        pvp_kills INTEGER,
        raids_won INTEGER,
        helis_downed INTEGER,
        crowned_at REAL
    )
    """)
    
    # 16. Разведанные базы игроков (открываются через разведку на ферме)
    c.execute("""
    CREATE TABLE IF NOT EXISTS scouted_bases (
        scout_id INTEGER,
        target_id INTEGER,
        discovered_at REAL,
        last_scouted_at REAL,
        PRIMARY KEY (scout_id, target_id)
    )
    """)

    # Одноразовый сброс старых полей карманов и ручной боевой экипировки.
    # Новая игровая логика читает только backpack; тестовые старые значения не мигрируются.
    c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (migration_id TEXT PRIMARY KEY, applied_at REAL)")
    c.execute("SELECT 1 FROM schema_migrations WHERE migration_id = ?", ("unified_backpack_cutover_v1",))
    if not c.fetchone():
        c.execute("""
            UPDATE players SET
                equipped_weapon = NULL,
                equipped_armor = 'naked',
                pocket_arrows = 0,
                pocket_harpoon = 0,
                pocket_pistol_ammo = 0,
                pocket_rifle_ammo = 0,
                pocket_bandages = 0,
                pocket_syringes = 0,
                pocket_keycard = NULL
        """)
        c.execute("INSERT INTO schema_migrations (migration_id, applied_at) VALUES (?, ?)",
                  ("unified_backpack_cutover_v1", time.time()))

    conn.commit()
    conn.close()

def get_setting(key, default=None):
    """Получение персистентной настройки из БД"""
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT value FROM server_settings WHERE key = ?", (key,))
    row = c.fetchone()
    conn.close()
    return row["value"] if row else default

def set_setting(key, value):
    """Сохранение персистентной настройки в БД"""
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO server_settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()

def get_scouted_bases(scout_id):
    """Получение списка разведанных баз для игрока"""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
    SELECT p.user_id, p.first_name, p.username, p.base_tier, p.shield_until, s.discovered_at, s.last_scouted_at 
    FROM scouted_bases s
    JOIN players p ON s.target_id = p.user_id
    WHERE s.scout_id = ? AND s.target_id != ?
    ORDER BY s.last_scouted_at DESC
    """, (scout_id, scout_id))
    rows = c.fetchall()
    conn.close()
    return rows

def is_base_scouted(scout_id, target_id):
    """Проверка, разведана ли база конкретного игрока"""
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT 1 FROM scouted_bases WHERE scout_id = ? AND target_id = ?", (scout_id, target_id))
    row = c.fetchone()
    conn.close()
    return row is not None

def is_blueprint_unlocked(user_id, item_id):
    """Проверяет, изучен ли чертёж предмета игроком"""
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT 1 FROM blueprints WHERE user_id = ? AND item_id = ?", (user_id, item_id))
    row = c.fetchone()
    conn.close()
    return row is not None

def unlock_blueprint(user_id, item_id):
    """Изучение чертежа игроком"""
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO blueprints (user_id, item_id, unlocked_at) VALUES (?, ?, ?)",
              (user_id, item_id, time.time()))
    conn.commit()
    conn.close()

def get_user_blueprints(user_id):
    """Получает множество изученных item_id для игрока"""
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT item_id FROM blueprints WHERE user_id = ?", (user_id,))
    rows = c.fetchall()
    conn.close()
    return {r["item_id"] for r in rows}

if __name__ == "__main__":
    init_db()
    print("Database initialized successfully at", DB_PATH)
