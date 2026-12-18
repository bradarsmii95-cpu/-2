#!/usr/bin/env python3
"""
Скрипт автоматического проведения вайпа сервера Rust_TG
Запускается по расписанию в понедельник в 12:00:00 MSK
"""
import os
import sys
import time
import logging
from datetime import datetime

# Обеспечиваем пути импорта
BASE_DIR = "/root/rust_game_bot"
sys.path.insert(0, BASE_DIR)

import telebot
import database
import config
from bot import get_top_leaderboard

LOG_PATH = os.path.join(BASE_DIR, "wipe.log")
logging.basicConfig(
    filename=LOG_PATH,
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

def perform_wipe():
    logging.info("=== НАЧАЛО ПРОЦЕДУРЫ ВАЙПА СЕРВЕРА RUST_TG ===")
    print("=== НАЧАЛО ПРОЦЕДУРЫ ВАЙПА СЕРВЕРА RUST_TG ===")
    
    now = time.time()
    bot = telebot.TeleBot(config.BOT_TOKEN)
    chat_id = config.RUST_TG_CHAT_ID

    # 1. ПОДВЕДЕНИЕ ИТОГОВ УХОДЯЩЕГО СЕЗОНА (ДО ОЧИСТКИ БД!)
    ranked = get_top_leaderboard()
    winner = ranked[0] if ranked else None
    
    conn = database.get_connection()
    c = conn.cursor()
    
    # Создаем таблицу чемпионов вайпов, если её нет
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
    conn.commit()

    # Определяем номер завершившегося сезона
    c.execute("SELECT COALESCE(MAX(season_num), 0) FROM wipe_champions")
    last_season = c.fetchone()[0]
    season_num = last_season + 1
    
    winner_name = "Неизвестный выживший"
    winner_username = ""
    winner_pts = 0
    winner_kills = 0
    winner_raids = 0
    winner_helis = 0
    winner_uid = None
    
    if winner:
        winner_uid = winner["user_id"]
        winner_name = winner["first_name"] or winner["username"] or f"Игрок {winner_uid}"
        winner_username = winner["username"] or ""
        winner_pts = winner["score"]
        winner_kills = winner["pvp_kills"]
        winner_raids = winner["raids_won"]
        winner_helis = winner["helis_downed"]
        
        # Сохраняем Чемпиона в вечную таблицу Зала Славы
        c.execute("""
        INSERT OR REPLACE INTO wipe_champions 
        (season_num, user_id, name, username, score, pvp_kills, raids_won, helis_downed, crowned_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (season_num, winner_uid, winner_name, winner_username, winner_pts, winner_kills, winner_raids, winner_helis, now))
        conn.commit()

    # Формируем пост с итогами сезона
    top_list_str = ""
    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
    for i, p in enumerate(ranked[:5], 1):
        m = medals[i-1] if i <= len(medals) else f"#{i}"
        p_name = p["first_name"] or p["username"] or f"Игрок {p['user_id']}"
        top_list_str += f"{m} <b>{p_name}</b> — <b>{p['score']} PTS</b> (💀 {p['pvp_kills']} | 🚁 {p['helis_downed']} | 💥 {p['raids_won']})\n"
        
    tag_mention = f"@{winner_username}" if winner_username else winner_name
    results_msg = (
        f"🏆 <b>СЕЗОН #{season_num} ОФИЦИАЛЬНО ЗАВЕРШЁН! ИТОГИ ВАЙПА!</b> 🏆\n\n"
        f"Остров уходит на покой, время чествовать сильнейших выживших пустоши!\n\n"
        f"👑 <b>АБСОЛЮТНЫЙ ЧЕМПИОН И КОРОЛЬ ОСТРОВА:</b>\n"
        f"👉 <b>{winner_name}</b> ({tag_mention}) — <b>{winner_pts} PTS</b>! 👈\n\n"
        f"📊 <b>Боевые заслуги победителя:</b>\n"
        f"• Устранено соперников (PvP): <b>{winner_kills}</b>\n"
        f"• Сбито Патрульных вертолётов: <b>{winner_helis}</b>\n"
        f"• Успешных рейдов баз: <b>{winner_raids}</b>\n\n"
        f"🎖 <b>ТОП-5 ВЫЖИВШИХ СЕЗОНА #{season_num}:</b>\n"
        f"{top_list_str}\n"
        f"🎖 <b>ПОЧЁТНАЯ НАГРАДА:</b>\n"
        f"Игроку <b>{winner_name}</b> навечно присвоен эксклюзивный титул <b>[ 👑 ЧЕМПИОН {season_num} ВАЙПА ]</b>! Он будет гордо сиять рядом с его именем во всех рейтингах и боях следующего сезона! 👑🔥"
    )
    
    # 1. Отправляем сообщение с итогами уходящего сезона
    try:
        bot.send_message(chat_id, results_msg, parse_mode="HTML")
        logging.info(f"Пост с итогами сезона #{season_num} успешно опубликован.")
        print(f"Пост с итогами сезона #{season_num} успешно опубликован.")
    except Exception as e:
        logging.error(f"Ошибка при отправке итогов: {e}")
        print(f"Ошибка при отправке итогов: {e}")

    # Пробуем автоматически выдать кастомный титул в группе Telegram
    if winner_uid:
        try:
            bot.promote_chat_member(
                chat_id=chat_id,
                user_id=winner_uid,
                can_manage_chat=True
            )
            bot.set_chat_administrator_custom_title(chat_id, winner_uid, f"👑 ЧЕМПИОН {season_num} ВАЙПА")
            logging.info(f"Кастомный титул выдан чемпиону {winner_uid} в группе.")
            print(f"Кастомный титул выдан чемпиону {winner_uid} в группе.")
        except Exception as e:
            logging.info(f"Примечание по кастомному титулу (требуются права владельца группы): {e}")

    # Небольшая торжественная пауза перед вайпом
    time.sleep(3)

    # 2. ОЧИСТКА ВСЕХ ТАБЛИЦ МИРА (ВАЙП)
    try:
        c.execute("DELETE FROM storage")
        c.execute("DELETE FROM furnaces")
        c.execute("DELETE FROM large_furnaces")
        c.execute("DELETE FROM excursions")
        c.execute("DELETE FROM scouted_bases")
        c.execute("DELETE FROM active_raids")
        c.execute("DELETE FROM ruined_bases")
        c.execute("DELETE FROM ruin_looters")
        c.execute("DELETE FROM airdrops")
        c.execute("DELETE FROM airdrop_looters")
        c.execute("DELETE FROM active_heli")
        c.execute("DELETE FROM blueprints")
        c.execute("DELETE FROM cooldowns")
        c.execute("DELETE FROM rad_emergencies")
        
        # Сброс параметров всех игроков на голый старт
        c.execute("""
        UPDATE players SET
            hp = 100,
            equipped_weapon = NULL,
            equipped_armor = 'naked',
            equipped_pickaxe = NULL,
            equipped_knife = NULL,
            pocket_arrows = 0,
            pocket_pistol_ammo = 0,
            pocket_rifle_ammo = 0,
            pocket_bandages = 0,
            pocket_syringes = 0,
            pocket_keycard = NULL,
            pocket_harpoon = 0,
            base_tier = 'wood',
            cabinet_res = 240,
            cabinet_paid_until = ?,
            is_decaying = 0,
            decay_notified = 0,
            shield_until = 0,
            workbench_level = 0,
            has_furnace = 0,
            has_large_furnace = 0,
            has_turret = 0,
            turret_ammo = 0,
            pvp_kills = 0,
            raids_won = 0,
            airdrops_won = 0,
            helis_downed = 0
        """, (now + 24 * 3600,))
        
        conn.commit()
        logging.info("База данных успешно очищена (полный вайп выполнен).")
        print("База данных успешно очищена (полный вайп выполнен).")
    except Exception as e:
        logging.error(f"Ошибка при очистке БД: {e}")
        print(f"Ошибка при очистке БД: {e}")
        conn.rollback()
        conn.close()
        return False
    finally:
        conn.close()

    # 3. ОТКРЫТИЕ НОВОГО СЕЗОНА
    try:
        new_season_num = season_num + 1
        new_announcement = (
            f"💥 <b>ГЛОБАЛЬНЫЙ ВАЙП СТАРТОВАЛ! ДОБРО ПОЖАЛОВАТЬ НА СЕЗОН #{new_season_num}!</b> 💥\n\n"
            f"Все старые базы, чертежи, склады, печи и тайники обращены в пепел!\n"
            f"Карта чиста, радиация рассеялась, и над островом встаёт новое солнце! 🌅\n\n"
            f"Все выжившие очнулись на пляже абсолютно голышом с верным 🪨 <b>Камнем</b> и кулаками в руках!\n\n"
            f"👑 <b>Действующий Чемпион острова:</b> <b>{winner_name}</b> с титулом <b>[ 👑 ЧЕМПИОН {season_num} ВАЙПА ]</b>!\n"
            f"Сумеет ли кто-то сбросить короля с трона в этом сезоне? Вызов брошен!\n\n"
            f"🛡 <i>На все базы установлен стартовый щит неприкосновенности на 24 часа.</i>\n\n"
            f"🔥 <b>ПЛАН ДЕЙСТВИЙ СО СТАРТА:</b>\n"
            f"• Хватайте булыжник и бегите лутать бочки на дороге: /road\n"
            f"• Ныряйте за скрапом и топливом в океан: /water\n"
            f"• Рубите дерево и камень, ставьте первую хату и шкаф: /base\n"
            f"• Устраивайте потасовки на пляже и быстрее качайте верстаки!\n\n"
            f"<i>Сезон #{new_season_num} выживания открыт! Удачной охоты всем выжившим!</i> 🤝☢️"
        )

        photo_path = os.path.join(BASE_DIR, "images/wipe_farewell.jpg")
        if os.path.exists(photo_path):
            with open(photo_path, "rb") as photo:
                bot.send_photo(chat_id, photo, caption=f"💥 <b>СЕРВЕР RUST_TG ВАЙПНУТ! СТАРТ СЕЗОНА #{new_season_num}!</b>", parse_mode="HTML")

        text_msg = bot.send_message(chat_id, new_announcement, parse_mode="HTML")
        bot.pin_chat_message(chat_id, text_msg.message_id, disable_notification=False)
        
        logging.info(f"Анонс нового сезона #{new_season_num} успешно отправлен и закреплен (message_id: {text_msg.message_id})")
        print(f"Анонс нового сезона #{new_season_num} успешно отправлен и закреплен (message_id: {text_msg.message_id})")
        return True
    except Exception as e:
        logging.error(f"Ошибка при отправке анонса нового сезона в Telegram: {e}")
        print(f"Ошибка при отправке анонса нового сезона в Telegram: {e}")
        return False

if __name__ == "__main__":
    perform_wipe()
