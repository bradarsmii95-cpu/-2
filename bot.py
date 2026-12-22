"""
Rust Text Game Telegram Bot — Основной исполняемый модуль
"""
import os
import sys
import time
import random
import threading
import json
import math
import telebot
from telebot import types, apihelper

import config
import database
import game_logic
from emojis import em
from telebot.handler_backends import CancelUpdate

# Включаем поддержку middleware
apihelper.ENABLE_MIDDLEWARE = True
bot = telebot.TeleBot(config.BOT_TOKEN, parse_mode="HTML", num_threads=24)

# Глобальная защита bot.answer_callback_query от падений при истечении 10с тайм-аута или повторном вызове
_orig_answer_callback_query = bot.answer_callback_query
def _safe_answer_callback_query(*args, **kwargs):
    try:
        return _orig_answer_callback_query(*args, **kwargs)
    except Exception:
        return False
bot.answer_callback_query = _safe_answer_callback_query

# Инициализируем базу данных при старте
database.init_db()

# Кэш проверенных участников сообщества (чтобы не тормозить главный поток запросами get_chat_member при каждом клике)
VERIFIED_MEMBERS = set()
try:
    _conn_vm = database.get_connection()
    _c_vm = _conn_vm.cursor()
    _c_vm.execute("SELECT user_id FROM players")
    for _r in _c_vm.fetchall():
        VERIFIED_MEMBERS.add(_r["user_id"])
    _conn_vm.close()
except Exception:
    pass

# Фиксация топика для форумных супергрупп теперь выполняется строго через /set_topic или /activate_game,
# чтобы случайные сообщения в других топиках чата не сбивали целевую ветку игры.

# ==========================================
# ГЕЙТКИПЕР: ПРОВЕРКА ЧЛЕНСТВА В ГРУППЕ DILDOKI
# ==========================================
def get_community_invite_link():
    """Получение ссылки на вступление в группу DILDOKI"""
    db_link = database.get_setting("community_invite_link")
    if db_link and "t.me/" in db_link:
        return db_link
    cfg_link = getattr(config, "COMMUNITY_INVITE_LINK", None)
    if cfg_link and "t.me/" in cfg_link:
        return cfg_link
    try:
        exported = bot.export_chat_invite_link(config.COMMUNITY_CHAT_ID)
        if exported:
            database.set_setting("community_invite_link", exported)
            return exported
    except Exception:
        pass
    try:
        chat = bot.get_chat(config.COMMUNITY_CHAT_ID)
        if chat.invite_link:
            database.set_setting("community_invite_link", chat.invite_link)
            return chat.invite_link
    except Exception:
        pass
    return "https://t.me/DILDOKI"

def is_user_community_member(user_id):
    """Проверка, состоит ли игрок в группе Rust_TG или DILDOKI (с мгновенным кэшем в RAM)"""
    if user_id in config.ADMIN_IDS or user_id in VERIFIED_MEMBERS:
        return True
    # 1. Проверяем в первую очередь игровую группу Rust_TG
    try:
        member = bot.get_chat_member(config.RUST_TG_CHAT_ID, user_id)
        if member.status in ['creator', 'administrator', 'member', 'restricted']:
            VERIFIED_MEMBERS.add(user_id)
            return True
    except Exception:
        pass
    # 2. Также даем доступ старичкам из DILDOKI
    try:
        member = bot.get_chat_member(config.DILDOKI_CHAT_ID, user_id)
        if member.status in ['creator', 'administrator', 'member', 'restricted']:
            VERIFIED_MEMBERS.add(user_id)
            return True
    except Exception:
        pass
    return False

def send_membership_required_alert(chat_id, message_id=None, is_callback=False, call_id=None):
    """Отправка требования вступить в группу Rust_TG с кнопкой перехода и проверки"""
    invite_url = get_community_invite_link()
    text = (
        "🔒 <b>ДОСТУП ЗАБЛОКИРОВАН!</b>\n\n"
        "Остров Rust доступен <b>только для участников группы Rust_TG</b>.\n\n"
        "Чтобы играть, строить базу, крафтить оружие и выходить на вылазки — сначала вступи в нашу группу по кнопке ниже!\n\n"
        "👉 <i>После вступления нажми «🔄 Я вступил! Проверить» для моментальной разблокировки.</i>"
    )
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("💥 Вступить в группу Rust_TG", url=invite_url),
        types.InlineKeyboardButton("🔄 Я вступил! Проверить", callback_data="check_membership")
    )
    if is_callback:
        if call_id:
            try:
                bot.answer_callback_query(call_id, "🔒 Сначала вступи в группу Rust_TG!", show_alert=True)
            except Exception:
                pass
        if message_id:
            try:
                bot.edit_message_text(text, chat_id, message_id, reply_markup=markup)
                return
            except Exception:
                pass
    send_chat_msg(chat_id, text, reply_markup=markup)

@bot.middleware_handler(update_types=['message', 'callback_query'])
def gatekeeper_community_membership(bot_instance, update):
    """
    Гейткипер приватного доступа:
    Блокирует любые команды, сообщения и кнопки в ЛС с ботом для тех, кто не состоит в группе DILDOKI.
    """
    msg = update.message if hasattr(update, 'message') and update.message else update
    if not msg:
        return
        
    chat = getattr(msg, 'chat', None)
    if not chat or chat.type != "private":
        return
        
    from_user = getattr(update, 'from_user', None) or getattr(msg, 'from_user', None)
    if not from_user:
        return
        
    uid = from_user.id
    if uid in config.ADMIN_IDS:
        return
        
    # Кнопку проверки членства пропускаем к обработчику
    if hasattr(update, 'data') and update.data == "check_membership":
        return
        
    if not is_user_community_member(uid):
        if hasattr(update, 'data'):
            send_membership_required_alert(msg.chat.id, getattr(msg, 'message_id', None), is_callback=True, call_id=update.id)
        else:
            send_membership_required_alert(msg.chat.id)
        return CancelUpdate()



def send_chat_msg(chat_id, text, reply_markup=None, thread_id=None, parse_mode="HTML"):
    """Безопасная отправка сообщений с поддержкой форумных топиков (message_thread_id)"""
    if thread_id is None and chat_id < 0:
        try:
            conn_th = database.get_connection()
            c_th = conn_th.cursor()
            c_th.execute("SELECT thread_id FROM authorized_chats WHERE chat_id = ?", (chat_id,))
            row_th = c_th.fetchone()
            conn_th.close()
            if row_th and row_th["thread_id"]:
                thread_id = row_th["thread_id"]
        except Exception:
            pass

    if thread_id is not None:
        try:
            return bot.send_message(chat_id, text, reply_markup=reply_markup, message_thread_id=thread_id, parse_mode=parse_mode)
        except Exception:
            pass
    try:
        return bot.send_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)
    except Exception as e:
        print(f"[send_chat_msg error]: {e}")
        return None

def safe_reply(message, text, reply_markup=None, parse_mode="HTML"):
    """Безопасный ответ на сообщение с учётом топиков и возможных удалений сообщений"""
    thread_id = getattr(message, 'message_thread_id', None)
    if thread_id is not None:
        try:
            return bot.send_message(message.chat.id, text, reply_markup=reply_markup, message_thread_id=thread_id, parse_mode=parse_mode)
        except Exception:
            pass
    try:
        return bot.reply_to(message, text, reply_markup=reply_markup, parse_mode=parse_mode)
    except Exception:
        try:
            return bot.send_message(message.chat.id, text, reply_markup=reply_markup, parse_mode=parse_mode)
        except Exception as e:
            print(f"[safe_reply error]: {e}")
            return None

def get_image_path(image_key):
    """Поиск файла картинки по известным путям и алиасам"""
    if not image_key:
        return None
    aliases = [image_key]
    if image_key == "death":
        aliases.extend(["deadh", "death_rt", "deadh_radiation", "death_radiation"])
    elif image_key in ("death_radiation", "deadh_radiation"):
        aliases.extend(["deadh_radiation", "death_radiation", "death_rt", "deadh", "death"])
    elif image_key == "death_rt":
        aliases.extend(["death", "deadh", "death_radiation"])
    elif image_key == "heli":
        aliases.extend(["airdrop"])
    elif image_key == "large_furnace":
        aliases.extend(["furnace", "airdrop"])
    elif image_key == "shark":
        aliases.extend(["death_shark", "shark", "death"])
    elif image_key == "water":
        aliases.extend(["water", "ocean", "underwater"])

    dirs = ["/root/rust_game_bot/images", "/root/1"]
    exts = [".jpg", ".png", ".jpeg"]

    for d in dirs:
        for a in aliases:
            for ext in exts:
                p = os.path.join(d, f"{a}{ext}")
                if os.path.exists(p) and os.path.getsize(p) > 0:
                    return p
    return None

IMAGE_CACHE = {}

def send_game_photo(chat_id, image_key, caption, reply_markup=None, thread_id=None, call=None):
    """
    Отправляет игровое атмосферное фото с текстом и кнопками.
    Использует кэширование Telegram file_id для мгновенной отдачи без повторной загрузки 1МБ с диска.
    Удаляет старое сообщение СТРОГО ПОСЛЕ успешной отправки нового, исключая исчезновение экрана.
    """
    if thread_id is None and isinstance(chat_id, int) and chat_id < 0:
        try:
            conn_th = database.get_connection()
            c_th = conn_th.cursor()
            c_th.execute("SELECT thread_id FROM authorized_chats WHERE chat_id = ?", (chat_id,))
            row_th = c_th.fetchone()
            conn_th.close()
            if row_th and row_th["thread_id"]:
                thread_id = row_th["thread_id"]
        except Exception:
            pass

    if call:
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass

    img_path = get_image_path(image_key)
    
    if img_path:
        final_caption = caption
        follow_up_text = None
        if len(final_caption) > 1020:
            clean_sub = final_caption[:900]
            last_nl = clean_sub.rfind("\n")
            if last_nl > 400:
                clean_sub = clean_sub[:last_nl]
            final_caption = clean_sub + "...\n<i>(Полный отчёт ниже)</i>"
            follow_up_text = caption

        msg = None
        cached_file_id = IMAGE_CACHE.get(image_key) or database.get_setting(f"img_fid_{image_key}")
        if cached_file_id:
            IMAGE_CACHE[image_key] = cached_file_id
            try:
                if thread_id is not None:
                    msg = bot.send_photo(chat_id, cached_file_id, caption=final_caption, reply_markup=reply_markup, parse_mode="HTML", message_thread_id=thread_id)
                else:
                    msg = bot.send_photo(chat_id, cached_file_id, caption=final_caption, reply_markup=reply_markup, parse_mode="HTML")
            except Exception as e_cache:
                IMAGE_CACHE.pop(image_key, None)
                msg = None

        if not msg:
            try:
                with open(img_path, "rb") as f:
                    if thread_id is not None:
                        msg = bot.send_photo(chat_id, f, caption=final_caption, reply_markup=reply_markup, parse_mode="HTML", message_thread_id=thread_id)
                    else:
                        msg = bot.send_photo(chat_id, f, caption=final_caption, reply_markup=reply_markup, parse_mode="HTML")
                if msg and getattr(msg, "photo", None):
                    fid = msg.photo[-1].file_id
                    IMAGE_CACHE[image_key] = fid
                    database.set_setting(f"img_fid_{image_key}", fid)
            except Exception as e:
                print(f"[send_game_photo upload error for {image_key} in {chat_id}]: {e}")
                try:
                    import re
                    plain_caption = re.sub(r'<[^>]+>', '', final_caption)
                    with open(img_path, "rb") as f:
                        if thread_id is not None:
                            msg = bot.send_photo(chat_id, f, caption=plain_caption, reply_markup=reply_markup, message_thread_id=thread_id)
                        else:
                            msg = bot.send_photo(chat_id, f, caption=plain_caption, reply_markup=reply_markup)
                    if msg and getattr(msg, "photo", None):
                        fid = msg.photo[-1].file_id
                        IMAGE_CACHE[image_key] = fid
                        database.set_setting(f"img_fid_{image_key}", fid)
                except Exception:
                    msg = None

        # Удаляем предыдущее сообщение СТРОГО ПОСЛЕ того, как новое успешно отправлено
        if msg:
            if call and call.message:
                try:
                    bot.delete_message(chat_id, call.message.message_id)
                except Exception:
                    pass
            if follow_up_text:
                send_chat_msg(chat_id, follow_up_text, thread_id=thread_id)
            return msg

    # Fallback на обычный текст при невозможности отправить фото
    if call and call.message:
        try:
            return bot.edit_message_text(caption, chat_id, call.message.message_id, reply_markup=reply_markup)
        except Exception:
            pass
    return send_chat_msg(chat_id, caption, reply_markup=reply_markup, thread_id=thread_id)

def safe_edit_message(call, text, reply_markup=None, prefer_caption=True):
    """
    Безопасно обновляет сообщение по callback:
    - Мгновенно гасит спиннер кнопки (answer_callback_query).
    - Игнорирует ошибку 'message is not modified' без дублирования сообщений.
    - При переходе с фото на текст сначала отправляет новое сообщение, затем удаляет старое.
    """
    try:
        bot.answer_callback_query(call.id)
    except Exception:
        pass
    chat_id = call.message.chat.id
    msg_id = call.message.message_id
    is_photo = getattr(call.message, 'content_type', None) == 'photo' or bool(getattr(call.message, 'photo', None))
    
    if is_photo:
        if prefer_caption and len(text) <= 1024:
            try:
                return bot.edit_message_caption(chat_id=chat_id, message_id=msg_id, caption=text, reply_markup=reply_markup, parse_mode="HTML")
            except Exception as e:
                if "message is not modified" in str(e).lower():
                    return call.message
        msg = send_chat_msg(chat_id, text, reply_markup=reply_markup)
        if msg:
            try:
                bot.delete_message(chat_id, msg_id)
            except Exception:
                pass
        return msg
    else:
        try:
            return bot.edit_message_text(text, chat_id, msg_id, reply_markup=reply_markup, parse_mode="HTML")
        except Exception as e:
            if "message is not modified" in str(e).lower():
                return call.message
            return send_chat_msg(chat_id, text, reply_markup=reply_markup)

# Русские названия ресурсов для красивого вывода с кастомными эмодзи Rust
RES_NAMES = {
    "wood": (f"{em('wood', '🪵')} Дерево", "ед."),
    "stone": (f"{em('stone', '🪨')} Камень", "ед."),
    "ore_metal": (f"{em('ore_metal', '⚙️')} Железная руда", "ед."),
    "metal": (f"{em('metal', '🔩')} Металл (плавленый)", "ед."),
    "ore_sulfur": (f"{em('ore_sulfur', '🟡')} Серная руда", "ед."),
    "sulfur": (f"{em('sulfur', '💥')} Чистая сера", "ед."),
    "ore_hqm": (f"{em('ore_hqm', '💎')} Руда МВК", "ед."),
    "hqm": (f"{em('hqm', '🦾')} Слитки МВК", "ед."),
    "charcoal": (f"{em('charcoal', '🖤')} Уголь", "ед."),
    "gunpowder": (f"{em('gunpowder', '🧨')} Порох", "ед."),
    "cloth": (f"{em('cloth', '🧵')} Ткань", "ед."),
    "fuel": (f"{em('fuel', '🛢')} Топливо (ТНК)", "ед."),
    "scrap": (f"{em('scrap', '⚙️')} Скрап (металлолом)", "ед."),
    "pipe": (f"{em('pipe', '🧪')} Металлическая труба", "шт."),
    "roadsign": (f"{em('roadsign', '🚧')} Дорожный знак", "шт."),
    "body_semi": (f"{em('body_semi', '📦')} Корпус ПА", "шт."),
    "body_smg": (f"{em('body_smg', '📦')} Корпус СМГ", "шт."),
    "body_rifle": (f"{em('ak47', '👑')} Корпус Винтовки (АК)", "шт."),
    "keycard_green": (f"{em('keycard_green', '🟢')} Зелёная карта", "шт."),
    "keycard_blue": (f"{em('keycard_blue', '🔵')} Синяя карта", "шт."),
    "keycard_red": (f"{em('keycard_red', '🔴')} Красная карта", "шт."),
    "ammo_pistol": (f"{em('ammo_556', '🔫')} Пистолетные патроны", "шт."),
    "ammo_556": (f"{em('ammo_556', '🎯')} Патроны 5.56 мм", "шт."),
    "bow": (f"{em('bow', '🏹')} Охотничий лук", "шт."),
    "ammo_arrows": (f"{em('ammo_arrows', '🏹')} Стрелы", "шт."),
    "bandage": (f"{em('bandage', '🩹')} Бинт", "шт."),
    "syringe": (f"{em('syringe', '💉')} Медшприц", "шт."),
    "pickaxe_stone": (f"{em('pickaxe', '⛏')} Каменная кирка", "шт."),
    "pickaxe": (f"{em('pickaxe', '⛏')} Железная кирка", "шт."),
    "knife_bone": (f"{em('knife', '🗡')} Костяной нож", "шт."),
    "knife": (f"{em('knife', '🗡')} Боевой нож", "шт."),
    "molotov": (f"{em('molotov', '🍾')} Коктейль Молотова", "шт."),
    "satchel": (f"{em('satchel', '🎒')} Сачель", "шт."),
    "rocket": (f"{em('rocket', '🚀')} Ракета", "шт."),
    "c4": (f"{em('c4', '💣')} Взрывчатка С4", "шт."),
    "revolver": (f"{em('revolver', '🔫')} Револьвер", "шт."),
    "semi_rifle": (f"{em('semi_rifle', '🔫')} Полуавтоматическая винтовка (ПЭшка)", "шт."),
    "smg": (f"{em('custom_smg', '🔫')} Пистолет-пулемёт (Custom SMG)", "шт."),
    "ak47": (f"{em('ak47', '👑')} Штурмовая винтовка (АК-47)", "шт."),
    "armor_cloth": (f"{em('cloth', '👕')} Тканевая одежда", "шт."),
    "armor_wood": (f"{em('wood', '🪵')} Деревянная броня", "шт."),
    "hazmat": (f"{em('hazmat', '☣️')} Хазмат (Антирадин)", "шт."),
    "armor_roadsign": (f"{em('armor_roadsign', '🛡')} Сет Дорожных знаков", "шт."),
    "armor_metal": (f"{em('armor_metal', '🦾')} МВК-броня (Тяжёлая)", "шт."),
    "turret": (f"{em('turret', '🔫')} Автоматическая турель", "шт."),
    "windmill": ("🌬 Ветрогенератор (Ветряк)", "шт."),
    "battery": ("🔋 Большой аккумулятор", "шт."),
    "large_furnace": (f"{em('large_furnace', '🏭')} Большая печь", "шт."),
    "diving_suit": (f"{em('diving_suit', '🤿')} Подводный сет (Акваланг)", "шт."),
    "harpoon": (f"{em('harpoon', '🔱')} Подводный гарпун", "шт."),
    "ammo_harpoon": (f"{em('ammo_harpoon', '🔱')} Гарпунные стрелы", "шт.")
}

def get_armor_info(a_key):
    """Возвращает информацию о броне с поддержкой legacy ключей"""
    if not a_key or a_key == "naked":
        return config.ARMOR_SETS["naked"]
    if a_key in config.ARMOR_SETS:
        return config.ARMOR_SETS[a_key]
    legacy_key = f"armor_{a_key}"
    if legacy_key in config.ARMOR_SETS:
        return config.ARMOR_SETS[legacy_key]
    return config.ARMOR_SETS["naked"]

def get_or_create_player(user_id, username, first_name):
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM players WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    now = time.time()
    
    if not row:
        # Новый игрок: спавн на пляже голым с камнем и кулаками
        c.execute("""
        INSERT INTO players (
            user_id, username, first_name, hp, equipped_weapon, equipped_armor,
            pocket_arrows, pocket_harpoon, pocket_pistol_ammo, pocket_rifle_ammo, pocket_bandages, pocket_syringes,
            base_tier, cabinet_res, cabinet_paid_until, is_decaying,
            workbench_level, has_furnace, created_at, last_action
        ) VALUES (?, ?, ?, 100, NULL, 'naked', 0, 0, 0, 0, 0, 0, 'wood', 240, ?, 0, 0, 0, ?, ?)
        """, (user_id, username or "", first_name or "Выживший", now + 24*3600, now, now))
        conn.commit()
        
        c.execute("SELECT * FROM players WHERE user_id = ?", (user_id,))
        row = c.fetchone()
    else:
        # Обновляем активность и имя (только если передано непустое имя)
        updates = ["last_action = ?"]
        params = [now]
        if username:
            updates.append("username = ?")
            params.append(username)
        if first_name:
            updates.append("first_name = ?")
            params.append(first_name)
        params.append(user_id)
        c.execute(f"UPDATE players SET {', '.join(updates)} WHERE user_id = ?", tuple(params))
        conn.commit()
        # Обновляем объект row актуальными данными из базы
        c.execute("SELECT * FROM players WHERE user_id = ?", (user_id,))
        row = c.fetchone()
        
    conn.close()
    return row

def is_chat_authorized(chat_id):
    """Проверка, активирован ли чат секретным паролем"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT 1 FROM authorized_chats WHERE chat_id = ?", (chat_id,))
    res = c.fetchone()
    conn.close()
    return bool(res)

def get_storage_item(user_id, item_id, conn=None):
    close_it = False
    if conn is None:
        conn = database.get_connection()
        close_it = True
    c = conn.cursor()
    c.execute("SELECT count FROM storage WHERE user_id = ? AND item_id = ?", (user_id, item_id))
    row = c.fetchone()
    if close_it:
        conn.close()
    return row["count"] if row else 0

def add_storage_item(user_id, item_id, amount, conn=None):
    close_it = False
    if conn is None:
        conn = database.get_connection()
        close_it = True
    c = conn.cursor()
    c.execute("""
    INSERT INTO storage (user_id, item_id, count) VALUES (?, ?, ?)
    ON CONFLICT(user_id, item_id) DO UPDATE SET count = count + ?
    """, (user_id, item_id, amount, amount))
    if close_it:
        conn.commit()
        conn.close()

def get_backpack_items(user_id, conn=None):
    """Получить единый постоянный рюкзак игрока: item_id -> count."""
    close_it = False
    if conn is None:
        conn = database.get_connection()
        close_it = True
    c = conn.cursor()
    c.execute("SELECT item_id, count FROM backpack WHERE user_id = ? AND count > 0", (user_id,))
    items = {row["item_id"]: row["count"] for row in c.fetchall()}
    if close_it:
        conn.close()
    return items


def get_backpack_item(user_id, item_id, conn=None):
    close_it = False
    if conn is None:
        conn = database.get_connection()
        close_it = True
    c = conn.cursor()
    c.execute("SELECT count FROM backpack WHERE user_id = ? AND item_id = ?", (user_id, item_id))
    row = c.fetchone()
    if close_it:
        conn.close()
    return row["count"] if row else 0


def add_backpack_item(user_id, item_id, amount, conn=None):
    """Изменить количество предмета в постоянном рюкзаке; отрицательное значение тратит предмет."""
    if not amount:
        return
    close_it = False
    if conn is None:
        conn = database.get_connection()
        close_it = True
    c = conn.cursor()
    c.execute("""
        INSERT INTO backpack (user_id, item_id, count) VALUES (?, ?, ?)
        ON CONFLICT(user_id, item_id) DO UPDATE SET count = MAX(0, count + excluded.count)
    """, (user_id, item_id, amount))
    c.execute("DELETE FROM backpack WHERE user_id = ? AND count <= 0", (user_id,))
    if close_it:
        conn.commit()
        conn.close()


def set_backpack_items(user_id, items_dict, conn=None):
    """Полностью заменить содержимое постоянного рюкзака."""
    close_it = False
    if conn is None:
        conn = database.get_connection()
        close_it = True
    c = conn.cursor()
    c.execute("DELETE FROM backpack WHERE user_id = ?", (user_id,))
    for item_id, count in (items_dict or {}).items():
        count = int(count or 0)
        if count > 0:
            c.execute("INSERT INTO backpack (user_id, item_id, count) VALUES (?, ?, ?)",
                      (user_id, item_id, count))
    if close_it:
        conn.commit()
        conn.close()


# Совместимые имена на время перевода всех сценариев вылазок на единый рюкзак.
# Эти функции больше не читают и не записывают excursions.backpack.
def get_backpack_weapon(user_id, conn=None, water_only=False):
    items = get_backpack_items(user_id, conn=conn)
    ammo_for = {"pistol":"ammo_pistol", "arrows":"ammo_arrows", "harpoon":"ammo_harpoon", "5.56":"ammo_556"}
    choices = []
    for key, info in config.WEAPONS.items():
        if items.get(key, 0) <= 0 or (water_only and key != "harpoon"):
            continue
        if items.get(ammo_for.get(info.get("ammo_type"), "ammo_556"), 0) <= 0:
            continue
        choices.append((info.get("damage", 0), info.get("accuracy", 0), info.get("shots_per_round", 1), key))
    return max(choices)[3] if choices else None


def get_backpack_armor(user_id, conn=None, require_hazmat=False, water_only=False):
    items = get_backpack_items(user_id, conn=conn)
    if require_hazmat:
        return "hazmat" if items.get("hazmat", 0) > 0 else "naked"
    if water_only:
        return "diving_suit" if items.get("diving_suit", 0) > 0 else "naked"
    choices = []
    for key, count in items.items():
        if count <= 0:
            continue
        armor_key = key if key in config.ARMOR_SETS else (f"armor_{key}" if f"armor_{key}" in config.ARMOR_SETS else None)
        if armor_key and armor_key != "naked":
            choices.append((config.ARMOR_SETS[armor_key].get("protection", 0), armor_key))
    return max(choices, default=(0, "naked"))[1]


def get_backpack_keycard(user_id, conn=None):
    items = get_backpack_items(user_id, conn=conn)
    for key in ("keycard_red", "keycard_blue", "keycard_green"):
        if items.get(key, 0) > 0:
            return key
    return None


def get_excursion_backpack(user_id, conn=None):
    return get_backpack_items(user_id, conn=conn)


def set_excursion_backpack(user_id, bp_dict, conn=None):
    set_backpack_items(user_id, bp_dict, conn=conn)


def add_excursion_backpack_items(user_id, items_dict, conn=None):
    """Добыча, ресурсы и предметы с вылазки сразу попадают в постоянный рюкзак."""
    for item_id, amount in (items_dict or {}).items():
        if amount > 0:
            add_backpack_item(user_id, item_id, amount, conn=conn)


# Постоянная нижняя клавиатура под строкой ввода сообщения (4 главные кнопки)
def get_persistent_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("🏕 Главное меню", "🏰 Моя база")
    markup.row("👤 Инвентарь", "🔨 Крафт")
    return markup

# Клавиатура главного меню в сообщении (InlineKeyboardMarkup)
def get_main_menu_markup():
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("⛏ Пойти фармить (до 1 ч, скрытно)", callback_data="go_farm"),
        types.InlineKeyboardButton("🎯 Искать фармилу (Охота)", callback_data="hunt_farmer"),
        types.InlineKeyboardButton("💣 Рейд чужой базы (Штурм)", callback_data="menu_raid"),
        types.InlineKeyboardButton("🛣 Дорога (бочки, скрап, карты) — 1 мин", callback_data="go_road"),
        types.InlineKeyboardButton("🌊 Подводный мир (затонувшие ящики) — 3 мин", callback_data="go_water"),
        types.InlineKeyboardButton("☢️ Радтаун (РТ, элитные ящики) — 3 мин", callback_data="go_radtown")
    )
    markup.row(
        types.InlineKeyboardButton("📦 Склад базы", callback_data="menu_chest"),
        types.InlineKeyboardButton("🔥 Печь", callback_data="menu_furnace")
    )
    markup.row(
        types.InlineKeyboardButton("🏆 Зал Славы (Топ-1)", callback_data="menu_top"),
        types.InlineKeyboardButton("📜 Правила игры и гайд", callback_data="menu_rules")
    )
    return markup

def get_group_menu_markup():
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("⛏ Пойти фармить (до 1 ч, скрытно)", callback_data="go_farm"),
        types.InlineKeyboardButton("🎯 Искать фармилу (Охота)", callback_data="hunt_farmer"),
        types.InlineKeyboardButton("💣 Рейд чужой базы (Штурм)", callback_data="menu_raid"),
        types.InlineKeyboardButton("🛣 Дорога (бочки, скрап, карты) — 1 мин", callback_data="go_road"),
        types.InlineKeyboardButton("🌊 Подводный мир (затонувшие ящики) — 3 мин", callback_data="go_water"),
        types.InlineKeyboardButton("☢️ Радтаун (РТ, элитные ящики) — 3 мин", callback_data="go_radtown"),
        types.InlineKeyboardButton("🏆 Зал Славы (Топ-1 сервера)", callback_data="menu_top"),
        types.InlineKeyboardButton("📜 Правила игры и механики", callback_data="menu_rules"),
        types.InlineKeyboardButton("🏰 Моя база и инвентарь (в личке)", url="https://t.me/rustdlkgame_bot")
    )
    return markup

def get_player_champion_badge(user_id, conn=None):
    """Возвращает чемпионскую плашку, если игрок побеждал в прошлых вайпах"""
    close_it = False
    if conn is None:
        conn = database.get_connection()
        close_it = True
    c = conn.cursor()
    c.execute("SELECT season_num FROM wipe_champions WHERE user_id = ? ORDER BY season_num ASC", (user_id,))
    rows = c.fetchall()
    if close_it:
        conn.close()
    if rows:
        seasons = ",".join(str(r["season_num"]) for r in rows)
        return f" [👑 ЧЕМПИОН {seasons} ВАЙПА]"
    return ""

def is_player_on_excursion(uid):
    """Проверяет, находится ли игрок на любой вылазке (РТ, дорога, фарм) или в радиационной опасности"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT excursion_type FROM excursions WHERE user_id = ?", (uid,))
    row = c.fetchone()
    conn.close()
    return bool(row)

def show_inventory(user_id, chat_id, message_id=None, is_edit=False, thread_id=None):
    """Отображение инвентаря и экипировки персонажа"""
    p = get_or_create_player(user_id, "", "")
    on_ex = is_player_on_excursion(user_id)
    
    leaderboard = get_top_leaderboard()
    user_rank = None
    user_pts = 0
    for idx, pl in enumerate(leaderboard, 1):
        if pl["user_id"] == user_id:
            user_rank = idx
            user_pts = pl["score"]
            break
            
    if user_rank == 1:
        rank_badge = f"👑 ТОП-1 КОРОЛЬ ОСТРОВА ({user_pts} PTS)"
    elif user_rank:
        rank_badge = f"#{user_rank} в Зале Славы ({user_pts} PTS)"
    else:
        rank_badge = "Новичок (0 PTS)"
    
    bp_items = get_backpack_items(user_id)
    armor_key = get_backpack_armor(user_id)
    weapon_key = get_backpack_weapon(user_id)
    armor_info = get_armor_info(armor_key)
    weapon_info = config.WEAPONS.get(weapon_key)
    w_name = weapon_info["name"] if weapon_info else "🪨 Булыжник и кулаки 👊 (нет подходящего оружия с боезапасом)"

    weapon_ammo_note = ""
    if weapon_info:
        req_type = weapon_info["ammo_type"]
        ammo_item = {"pistol":"ammo_pistol", "arrows":"ammo_arrows", "harpoon":"ammo_harpoon", "5.56":"ammo_556"}.get(req_type, "ammo_556")
        cur_ammo = bp_items.get(ammo_item, 0)
        req_label = weapon_info.get("ammo_name", "боеприпасы")
        weapon_ammo_note = f"\n• Боезапас в рюкзаке: <b>{cur_ammo} шт.</b> ({req_label}) ✅"

    prot_percent = int(armor_info["protection"] * 100)
    rad_text = "Есть (можно на РТ) ☢️" if armor_info.get("rad_protection") else "Нет (радиация убьёт) ❌"
    water_text = "Есть (можно на дно океана) 🌊" if armor_info.get("water_protection") else "Нет ❌"
    card_key = get_backpack_keycard(user_id)
    card_name = RES_NAMES.get(card_key, ("Нет", ""))[0] if card_key else "Нет"

    pickaxe_key = p["equipped_pickaxe"] if "equipped_pickaxe" in p.keys() else None
    knife_key = p["equipped_knife"] if "equipped_knife" in p.keys() else None
    
    pick_info = config.TOOLS.get(pickaxe_key)
    knife_info = config.TOOLS.get(knife_key)
    
    pick_text = f"{pick_info['name']} (+{pick_info['bonus_percent']}% фарма) ⛏" if pick_info else "🪨 Обычный булыжник (базовый фарм)"
    knife_text = f"{knife_info['name']} (+{knife_info['bonus_percent']}% с бочек) 🗡" if knife_info else "Нет (руками/камнем)"
    

    ex_warning = ""
    if on_ex:
        ex_warning = (
            "🚨 <b>ТЫ НАХОДИШЬСЯ НА ВЫЛАЗКЕ!</b>\n"
            "<i>Доступ к сундуку базы, смена экипировки (брони/оружия) и пополнение карманов закрыты до возвращения домой.</i>\n\n"
        )

    champ_badge = get_player_champion_badge(user_id)
    text = (
        ex_warning +
        f"👤 <b>ИНВЕНТАРЬ И ЭКИПИРОВКА: {p['first_name']}</b>{champ_badge}\n"
        f"🏆 Ранг: <b>{rank_badge}</b>\n\n"
        f"❤️ Здоровье: <b>{p['hp']} / 100 HP</b>\n\n"
        f"🛡 <b>Во что ты одет (Броня):</b>\n"
        f"• Комплект: <b>{armor_info['name']}</b>\n"
        f"• Защита от пуль: <b>{prot_percent}%</b>\n"
        f"• Защита от радиации: <b>{rad_text}</b>\n"
        f"• Акваланг (погружение в океан): <b>{water_text}</b>\n\n"
        f"🔫 <b>Оружие в руках:</b>\n"
        f"• Активно: <b>{w_name}</b>{weapon_ammo_note}\n\n"
        f"🛠 <b>Инструменты:</b>\n"
        f"• Кирка: <b>{pick_text}</b>\n"
        f"• Нож для бочек: <b>{knife_text}</b>\n\n"
        f"🎒 <b>Единый рюкзак:</b>\n"
        + ("\n".join([f"• {RES_NAMES.get(k, (k, ''))[0]}: <b>{v}</b>" for k, v in bp_items.items() if v > 0]) or "• Пусто")
        + "\n\n"
        "<i>(При гибели в поле экипированная кирка выпадает охотнику в трофеи!)</i>"
    )
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    if not on_ex:
        top_row = [
            types.InlineKeyboardButton("🎯 Боеприпасы (Взять/Скинуть)", callback_data="ammo_management_menu"),
            types.InlineKeyboardButton("🩹 Аптечки и бинты", callback_data="restock_meds")
        ]
        markup.add(*top_row)
        if p["hp"] < 100:
            markup.add(types.InlineKeyboardButton(f"🩹 Перевязаться / Использовать медицину ({p['hp']}/100 HP)", callback_data="use_meds"))
        markup.add(
            types.InlineKeyboardButton("💳 Взять ключ-карту", callback_data="equip_keycard_menu"),
            types.InlineKeyboardButton("🔄 Добрать всё", callback_data="quick_restock")
        )
        markup.add(
            types.InlineKeyboardButton("🛠 Сменить инструменты (кирка/нож)", callback_data="equip_tools_menu"),
            types.InlineKeyboardButton("🏆 Зал Славы (Топ-1)", callback_data="menu_top")
        )
        markup.add(
            types.InlineKeyboardButton("👕 Сменить броню", callback_data="equip_armor_menu"),
            types.InlineKeyboardButton("🔫 Сменить оружие", callback_data="equip_weapon_menu")
        )
        markup.add(
            types.InlineKeyboardButton("⛏ Пойти фармить", callback_data="menu_excursions"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
    else:
        # Во время вылазки доступна только карманная медицина и возврат
        if p["hp"] < 100:
            markup.add(types.InlineKeyboardButton(f"🩹 Использовать медицину из кармана ({p['hp']}/100 HP)", callback_data="use_meds"))
        markup.add(
            types.InlineKeyboardButton("🏆 Зал Славы (Топ-1)", callback_data="menu_top"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
    
    if is_edit and message_id:
        try:
            bot.edit_message_text(text, chat_id, message_id, reply_markup=markup)
        except Exception:
            send_chat_msg(chat_id, text, reply_markup=markup, thread_id=thread_id)
    else:
        send_chat_msg(chat_id, text, reply_markup=markup, thread_id=thread_id)

# Меню выбора вылазки
def get_excursions_markup():
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("⛏ Фарм ресурсов (до 1 ч) — высокий риск!", callback_data="go_farm"),
        types.InlineKeyboardButton("🎯 Найти фармилу (Охота на игроков)", callback_data="hunt_farmer"),
        types.InlineKeyboardButton("🛣 Дорога (бочки, скрап, ткань, ТНК, карты) — 1 мин", callback_data="go_road"),
        types.InlineKeyboardButton("🌊 Подводный мир (затонувшие ящики) — 3 мин", callback_data="go_water"),
        types.InlineKeyboardButton("☢️ Радтаун (РТ, элитные ящики, карты) — 3 мин", callback_data="go_radtown"),
        types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
    )
    return markup

def start_player_excursion(uid, chat_id, ex_type, username="", first_name="Выживший"):
    """Универсальный запуск вылазки для кнопок и команд"""
    p = get_or_create_player(uid, username, first_name)
    now = time.time()
    
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT excursion_type, finish_time FROM excursions WHERE user_id = ?", (uid,))
    active_ex = c.fetchone()
    
    if active_ex:
        left = max(0, int(active_ex["finish_time"] - now))
        conn.close()
        return False, f"⏳ Вы уже находитесь на вылазке ({config.EXCURSIONS[active_ex['excursion_type']]['name']})! Осталось подождать {left} сек."
        
    c.execute("SELECT ready_at FROM cooldowns WHERE user_id = ? AND action_type = ?", (uid, ex_type))
    cd_row = c.fetchone()
    if cd_row and cd_row["ready_at"] > now:
        left_cd = int(cd_row["ready_at"] - now)
        conn.close()
        return False, f"⏳ Отдых после вылазки: подождите ещё {left_cd} сек."
        
    card_used = None
    if ex_type == "radtown":
        if p["equipped_armor"] != "hazmat":
            conn.close()
            start_radtown_emergency(uid, chat_id)
            return False, "EMERGENCY"
        card_used = p["pocket_keycard"]
        if card_used:
            c.execute("UPDATE players SET pocket_keycard = NULL WHERE user_id = ?", (uid,))
        
    c.execute("SELECT equipped_knife FROM players WHERE user_id = ?", (uid,))
    pk_row = c.fetchone()
    equipped_k = pk_row["equipped_knife"] if (pk_row and pk_row["equipped_knife"]) else None
    initial_loot = game_logic.roll_excursion_loot(ex_type, card_used, has_knife=equipped_k)
    add_excursion_backpack_items(uid, initial_loot, conn=conn)

    duration = config.EXCURSIONS[ex_type]["duration"]
    finish_time = now + duration
    c.execute("""
    INSERT OR REPLACE INTO excursions (user_id, excursion_type, card_used, start_time, finish_time, chat_id, message_id)
    VALUES (?, ?, ?, ?, ?, ?, 0)
    """, (uid, ex_type, card_used, now, finish_time, chat_id))
    conn.commit()
    conn.close()
    
    return True, duration

@bot.message_handler(content_types=['new_chat_members'])
def on_bot_added_to_chat(message):
    thread_id = getattr(message, 'message_thread_id', None)
    for member in message.new_chat_members:
        if member.id == bot.get_me().id:
            if not is_chat_authorized(message.chat.id):
                text = (
                    "🔒 <b>ВНИМАНИЕ! БОТ ЗАЩИЩЁН ПАРОЛЕМ!</b>\n\n"
                    "Этот игровой сервер Rust работает только в закрытых авторизованных сообществах.\n\n"
                    "Чтобы активировать бота в этом чате, администратор должен ввести команду:\n"
                    "<code>/activate_game &lt;пароль_сервера&gt;</code>\n\n"
                    "<i>(Без ввода правильного пароля игровые функции будут заблокированы)</i>"
                )
                send_chat_msg(message.chat.id, text, thread_id=thread_id)

@bot.message_handler(commands=['set_topic', 'bind_topic', 'set_game_topic', 'game_topic'])
def cmd_set_topic(message):
    thread_id = getattr(message, 'message_thread_id', None)
    if message.chat.type == "private":
        safe_reply(message, "ℹ️ Эта команда предназначена для форумных групп сообщества (где включены темы).")
        return
        
    is_admin = message.from_user.id in config.ADMIN_IDS
    if not is_admin:
        try:
            member = bot.get_chat_member(message.chat.id, message.from_user.id)
            if member.status in ['administrator', 'creator']:
                is_admin = True
        except Exception:
            pass
            
    if not is_admin:
        safe_reply(message, "❌ Привязать тему для игры может только администратор чата.")
        return

    conn = database.get_connection()
    c = conn.cursor()
    c.execute("UPDATE authorized_chats SET thread_id = ? WHERE chat_id = ?", (thread_id, message.chat.id))
    conn.commit()
    conn.close()

    send_chat_msg(
        message.chat.id,
        "🎯 <b>Игровая ветка зафиксирована!</b>\n\n"
        "Теперь все события острова Rust (Аирдропы, оповещения о Радтауне, рейды и события) будут приходить <b>строго в эту тему</b>.",
        thread_id=thread_id
    )

@bot.message_handler(commands=['set_invite_link', 'invite_link'])
def cmd_set_invite_link(message):
    is_admin = message.from_user.id in config.ADMIN_IDS
    if not is_admin:
        try:
            member = bot.get_chat_member(config.COMMUNITY_CHAT_ID, message.from_user.id)
            if member.status in ['creator', 'administrator']:
                is_admin = True
        except Exception:
            pass
    if not is_admin:
        return
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        cur = get_community_invite_link()
        bot.reply_to(message, f"🔗 <b>Текущая ссылка на группу Rust_TG:</b>\n{cur}\n\nЧтобы обновить её, напиши:\n<code>/set_invite_link https://t.me/...</code>")
        return
    new_link = args[1].strip()
    database.set_setting("community_invite_link", new_link)
    global COMMUNITY_INVITE_CACHE
    COMMUNITY_INVITE_CACHE = new_link
    bot.reply_to(message, f"✅ <b>Ссылка на вступление в группу Rust_TG успешно сохранена!</b>\n\nТеперь все новички в личке бота будут получать эту ссылку:\n{new_link}")

@bot.message_handler(commands=['activate', 'activate_game', 'game_activate', 'rust_activate', 'game'])
def cmd_activate(message):
    thread_id = getattr(message, 'message_thread_id', None)
    if message.chat.type == "private":
        safe_reply(message, "ℹ️ Эта команда предназначена для авторизации групп и чатов сообщества.")
        return
        
    args = message.text.split()
    is_admin = message.from_user.id in config.ADMIN_IDS
    
    if len(args) < 2 and not is_admin:
        safe_reply(message, "Использование: <code>/activate_game &lt;пароль&gt;</code>")
        return
        
    pwd = args[1] if len(args) >= 2 else ""
    if pwd == config.SERVER_PASSWORD or is_admin:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("""
        INSERT OR REPLACE INTO authorized_chats (chat_id, authorized_by, authorized_at, title, thread_id)
        VALUES (?, ?, ?, ?, ?)
        """, (message.chat.id, message.from_user.id, time.time(), message.chat.title or "Chat", thread_id))
        conn.commit()
        conn.close()
        
        # Удаляем сообщение с паролем из соображений безопасности
        try:
            bot.delete_message(message.chat.id, message.message_id)
        except Exception:
            pass
            
        send_chat_msg(
            message.chat.id,
            "✅ <b>Чат успешно авторизован!</b>\n\n"
            "Сервер Rust активирован для этого сообщества. Добро пожаловать на остров!\n"
            "Используйте <b>/start</b> или <b>/farm</b> для вылазок.",
            thread_id=thread_id
        )
    else:
        safe_reply(message, "❌ Неверный пароль сервера. Доступ заблокирован.")

@bot.message_handler(commands=['start', 'help'])
def cmd_start(message):
    thread_id = getattr(message, 'message_thread_id', None)
    if message.chat.type != "private" and not is_chat_authorized(message.chat.id):
        safe_reply(message, "🔒 Этот чат не активирован. Введите пароль: <code>/activate_game &lt;пароль&gt;</code>")
        return
        
    player = get_or_create_player(message.from_user.id, message.from_user.username, message.from_user.first_name)
    
    if message.chat.type == "private":
        text = (
            f"🏕 <b>Добро пожаловать в Rust Text Game, {message.from_user.first_name}!</b>\n\n"
            "Ты очнулся на холодном пляже острова Rust голышом с верным 🪨 <b>Камнем</b> и кулаками в руках.\n"
            "Вокруг дикий остров, радиация и другие выжившие.\n\n"
            "<b>Первым делом:</b> сходи наруби дерева и камня, собери ткань на дороге и скрафти 🏹 <b>Охотничий лук</b> со стрелами, чтобы не драться врукопашную!\n\n"
            "<b>Выбирай действие на кнопках:</b>\n"
            "• ⛏ <b>Фарм ресурсов</b> — дерево, камень, руда металла, серы и МВК\n"
            "• 🛣 <b>Дорога (бочки)</b> — скрап, ткань, ТНК, трубы, зелёные карты\n"
            "• ☢️ <b>Радтаун (РТ)</b> — элитные ящики, синие/красные карты (нужен Хазмат)\n"
            "• 📜 <b>Правила игры</b> — подробный гайд по выживанию, рейдам и засадам\n\n"
            "<i>(Кнопки «База», «Инвентарь», «Крафт» и «Главное меню» закреплены внизу под графой сообщения 👇)</i>"
        )
        # Устанавливаем 4 постоянные кнопки под строкой ввода сообщения
        send_chat_msg(message.chat.id, "🏕 <b>Остров Rust. Быстрые разделы закреплены под строкой сообщения 👇</b>", reply_markup=get_persistent_reply_keyboard())
        
        # Инлайн-кнопки главного меню с выделенной кнопкой правил для новичков
        start_markup = types.InlineKeyboardMarkup(row_width=1)
        start_markup.add(
            types.InlineKeyboardButton("📜 Читать правила и гайд игры", callback_data="menu_rules"),
            types.InlineKeyboardButton("⛏ Пойти фармить (до 1 ч, скрытно)", callback_data="go_farm"),
            types.InlineKeyboardButton("🎯 Искать фармилу (Охота)", callback_data="hunt_farmer"),
            types.InlineKeyboardButton("💣 Рейд чужой базы (Штурм)", callback_data="menu_raid"),
            types.InlineKeyboardButton("🛣 Дорога (бочки, скрап, карты) — 1 мин", callback_data="go_road"),
            types.InlineKeyboardButton("🌊 Подводный мир (затонувшие ящики) — 3 мин", callback_data="go_water"),
            types.InlineKeyboardButton("☢️ Радтаун (РТ, элитные ящики) — 3 мин", callback_data="go_radtown")
        )
        start_markup.row(
            types.InlineKeyboardButton("📦 Склад базы", callback_data="menu_chest"),
            types.InlineKeyboardButton("🔥 Печь", callback_data="menu_furnace")
        )
        start_markup.row(
            types.InlineKeyboardButton("🏆 Зал Славы (Топ-1)", callback_data="menu_top")
        )
        send_chat_msg(message.chat.id, text, reply_markup=start_markup)
    else:
        text = (
            f"🔫 <b>{message.from_user.first_name}</b> на связи на сервере Rust!\n\n"
            "Выбирай вылазку или отправляйся на охоту прямо здесь:\n"
            "<i>(Личное управление базой, сундуком и инвентарём — строго в личке с ботом)</i>"
        )
        send_chat_msg(message.chat.id, text, reply_markup=get_group_menu_markup(), thread_id=thread_id)

@bot.message_handler(commands=['farm', 'go'])
def cmd_farm(message):
    thread_id = getattr(message, 'message_thread_id', None)
    if message.chat.type != "private" and not is_chat_authorized(message.chat.id):
        safe_reply(message, "🔒 Чат не активирован. Введите /activate_game <пароль>")
        return
    text = (
        "🗺 <b>МЕНЮ ВЫЛАЗОК НА ОСТРОВЕ RUST:</b>\n\n"
        "Выбери, куда отправиться за добычей:\n"
        "• <b>⛏ Фарм ресурсов</b> — динамический фарм до 1 часа (можно прервать в любой момент, но есть риск засады!)\n"
        "• <b>🎯 Найти фармилу</b> — выследить и перехватить чужого фармилу в поле с полным рюкзаком\n"
        "• <b>🛣 Дорога (Бочки)</b> — сбор скрапа, ткани, ТНК, труб и зелёных карт (1 мин)\n"
        "• <b>☢️ Радтаун (РТ)</b> — элитные ящики, головоломки с цветными карточками (3 мин, нужен Хазмат!)"
    )
    send_chat_msg(message.chat.id, text, reply_markup=get_excursions_markup(), thread_id=thread_id)

# Функции работы с кулдаунами в БД SQLite
def get_user_cooldown(uid, action_type):
    """Возвращает сколько секунд кулдауна осталось для пользователя (или 0)."""
    now = time.time()
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT ready_at FROM cooldowns WHERE user_id = ? AND action_type = ?", (uid, action_type))
    row = c.fetchone()
    conn.close()
    if row and row["ready_at"] > now:
        return int(row["ready_at"] - now)
    return 0

def set_user_cooldown(uid, action_type, seconds, conn=None):
    """Устанавливает кулдаун на seconds секунд в БД SQLite."""
    now = time.time()
    ready_at = now + seconds
    close_it = False
    if conn is None:
        conn = database.get_connection()
        close_it = True
    c = conn.cursor()
    c.execute("""
    INSERT INTO cooldowns (user_id, action_type, ready_at) VALUES (?, ?, ?)
    ON CONFLICT(user_id, action_type) DO UPDATE SET ready_at = ?
    """, (uid, action_type, ready_at, ready_at))
    if close_it:
        conn.commit()
        conn.close()

EMPTY_HUNT_MESSAGES = [
    "🌲 <b>ПУСТО... В ЛЕСУ ТОЛЬКО ВЕТЕР ШУМИТ!</b>\n\nТы полчаса крался по кустам с заряженным стволом, спугнул стаю ворон, споткнулся о замшелый пень и наступил в какахи спящего кабанчика. Ни одного фармилы поблизости нет — все трусливо заперлись по хатам и дрожат за лут!",
    "🪓 <b>НИ ДУШИ!</b>\n\nТы прочесал все каменные карьеры и лесные опушки до мозолей на берцах. Нашёл только пару пустых банок из-под бобов и сломанную каменную кирку в кустах. Никто сейчас не копает — остров вымер!",
    "🏕 <b>РАЗВЕДКА ВХОЛОСТУЮ!</b>\n\nТы выслеживал свежие следы на песке... А потом оказалось, что это следы голодного волка, который чуть не отгрыз тебе штаны! Пришлось дать дёру. Фармил на горизонте не обнаружено.",
    "👀 <b>ТИШИНА НА КАРЬЕРАХ...</b>\n\nТы залез на самую высокую скалу и вглядывался в бинокль во все стороны. Ни стука топоров, ни звука кирок. Все фармилы греются у печек на своих базах. Попробуй поискать чуть позже!"
]

def execute_hunt(uid, chat_id, message_id=None, is_edit=False, thread_id=None):
    now = time.time()
    
    # 0. Проверка кулдауна на атаку в БД (защита от спама и повторных атак)
    cooldown_left = get_user_cooldown(uid, "hunt")
    if cooldown_left > 0:
        msg = f"⏳ <b>Одышка после боя!</b>\n\nТы восстанавливаешь силы после схватки. Следующую атаку можно совершить через <b>{cooldown_left} сек.</b>"
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton(f"🎯 Искать фармилу ({cooldown_left}с)", callback_data="hunt_farmer"),
            types.InlineKeyboardButton("⛏ Пойти фармить самому", callback_data="go_farm"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
        if is_edit and message_id:
            try:
                bot.edit_message_text(msg, chat_id, message_id, reply_markup=markup)
            except Exception:
                send_chat_msg(chat_id, msg, reply_markup=markup, thread_id=thread_id)
        else:
            send_chat_msg(chat_id, msg, reply_markup=markup, thread_id=thread_id)
        return

    conn = database.get_connection()
    c = conn.cursor()
    
    # 1. Проверяем, не на вылазке ли сам охотник
    c.execute("SELECT excursion_type FROM excursions WHERE user_id = ?", (uid,))
    if c.fetchone():
        conn.close()
        msg = "❌ Ты сам находишься на вылазке! Нельзя охотиться, пока фармишь."
        if is_edit and message_id:
            bot.edit_message_text(msg, chat_id, message_id, reply_markup=get_excursions_markup())
        else:
            send_chat_msg(chat_id, msg, thread_id=thread_id)
        return
        
    # 2. Ищем других игроков на фарме, исключая тех, у кого активен щит защиты (hunt_shield)
    c.execute("""
    SELECT e.user_id, e.start_time, p.first_name, p.username 
    FROM excursions e
    JOIN players p ON e.user_id = p.user_id
    LEFT JOIN cooldowns cd ON cd.user_id = e.user_id AND cd.action_type = 'hunt_shield'
    WHERE e.excursion_type = 'farm' AND e.user_id != ?
      AND (cd.ready_at IS NULL OR cd.ready_at <= ?)
    """, (uid, now))
    farmers = c.fetchall()
    
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("🎯 Искать снова", callback_data="hunt_farmer"),
        types.InlineKeyboardButton("⛏ Пойти фармить самому", callback_data="go_farm"),
        types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
    )
    
    # 3. Если фармил нет на сервере
    if not farmers:
        set_user_cooldown(uid, "hunt", 30, conn=conn)
        conn.commit()
        conn.close()
        text = random.choice(EMPTY_HUNT_MESSAGES) + f"\n\n<i>(Время разведки: {time.strftime('%H:%M:%S')})</i>"
        if is_edit and message_id:
            try:
                bot.edit_message_text(text, chat_id, message_id, reply_markup=markup)
            except Exception:
                send_chat_msg(chat_id, text, reply_markup=markup, thread_id=thread_id)
        else:
            send_chat_msg(chat_id, text, reply_markup=markup, thread_id=thread_id)
        return

    # 4. Фармилы есть в поле! Проверяем 50% шанс успешного обнаружения (1 попытка, КД 3 минуты)
    # Если кубик выпал на неудачу (< 0.5):
    if random.random() < 0.5:
        # Устанавливаем кулдаун 3 минуты (180 секунд) на поиск
        set_user_cooldown(uid, "hunt", 180, conn=conn)
        conn.commit()
        
        # Оповещаем ВСЕХ фармил в поле о выстрелах поблизости
        alert_text = (
            "⚠️ <b>ТРЕВОГА В СЕКТОРЕ! ВЫСТРЕЛИ НЕПОДАЛЁКУ!</b>\n\n"
            "Недалеко от твоей делянки были слышны подозрительные шаги и выстрелы... 💥\n"
            "Возможно, в лесу рыщет вооружённый охотник!\n\n"
            "<i>Будь предельно осторожен или срочно нажми «Забрать нафармленное» и уноси ноги на базу!</i>"
        )
        for f_pl in farmers:
            try:
                f_markup = types.InlineKeyboardMarkup(row_width=1)
                f_markup.add(
                    types.InlineKeyboardButton("🏃‍♂️ Забрать лут и сбежать на базу", callback_data="claim_farm"),
                    types.InlineKeyboardButton("🎒 Проверить рюкзак фармилы", callback_data="check_farm")
                )
                bot.send_message(f_pl["user_id"], alert_text, reply_markup=f_markup)
            except Exception:
                pass
                
        conn.close()
        
        miss_text = (
            "👀 <b>СЛЕД ПОТЕРЯН! ФАРМИЛА УСКОЛЬЗНУЛ!</b>\n\n"
            "Ты заметил свежесрубленные деревья и брошенные щепки, вскинул ствол... Но цель вовремя почуяла неладное и юркнула в густой кустарник!\n\n"
            "Твои шаги спугнули добычу, а звук выстрелов разнёсся по округе.\n"
            "⏳ <b>Кулдаун на охоту: 3 минуты</b> <i>(нужно сменить позицию и выждать)</i>."
        )
        cd_markup = types.InlineKeyboardMarkup(row_width=1)
        cd_markup.add(
            types.InlineKeyboardButton("⛏ Пойти фармить самому", callback_data="go_farm"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
        if is_edit and message_id:
            try:
                bot.edit_message_text(miss_text, chat_id, message_id, reply_markup=cd_markup)
            except Exception:
                send_chat_msg(chat_id, miss_text, reply_markup=cd_markup, thread_id=thread_id)
        else:
            send_chat_msg(chat_id, miss_text, reply_markup=cd_markup, thread_id=thread_id)
        return
        
    # 5. УДАЧА (50%)! Охотник выследил фармилу — НАЧИНАЕТСЯ БОЙ ИЗ ЗАСАДЫ!
    set_user_cooldown(uid, "hunt", 180, conn=conn)
    target = random.choice(farmers)
    target_uid = target["user_id"]
    target_name = target["first_name"] or target["username"] or "Неизвестный фармила"
    target_elapsed = int(now - target["start_time"])
    mins = target_elapsed // 60
    secs = target_elapsed % 60
    
    c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
    attacker_row = c.fetchone()
    c.execute("SELECT * FROM players WHERE user_id = ?", (target_uid,))
    defender_row = c.fetchone()
    
    if not attacker_row or not defender_row:
        conn.close()
        return

    target_pick = defender_row["equipped_pickaxe"] if "equipped_pickaxe" in defender_row.keys() else None
    loot_drop = game_logic.calculate_farm_loot(target_elapsed, pickaxe_key=target_pick) or {}
    # Добавляем в дроп содержимое рюкзака фармилы (включая трофеи с прошлых убитых охотников!)
    bp = get_excursion_backpack(target_uid, conn=conn)
    for k, v in bp.items():
        loot_drop[k] = loot_drop.get(k, 0) + v
        
    attacker_combat = {
        "name": attacker_row["first_name"] or "Охотник",
        "backpack": get_backpack_items(uid, conn=conn),
        "hp": attacker_row["hp"],
        "weapon_key": attacker_row["equipped_weapon"],
        "armor_key": attacker_row["equipped_armor"],
        "ammo_arrows": attacker_row["pocket_arrows"] if "pocket_arrows" in attacker_row.keys() else 0,
        "ammo_pistol": attacker_row["pocket_pistol_ammo"],
        "ammo_rifle": attacker_row["pocket_rifle_ammo"],
        "bandages": attacker_row["pocket_bandages"],
        "syringes": attacker_row["pocket_syringes"]
    }
    defender_combat = {
        "name": defender_row["first_name"] or "Фармила",
        "backpack": get_backpack_items(target_uid, conn=conn),
        "hp": defender_row["hp"],
        "weapon_key": defender_row["equipped_weapon"],
        "armor_key": defender_row["equipped_armor"],
        "ammo_arrows": defender_row["pocket_arrows"] if "pocket_arrows" in defender_row.keys() else 0,
        "ammo_pistol": defender_row["pocket_pistol_ammo"],
        "ammo_rifle": defender_row["pocket_rifle_ammo"],
        "bandages": defender_row["pocket_bandages"],
        "syringes": defender_row["pocket_syringes"]
    }
    
    combat_res = game_logic.resolve_combat(attacker_combat, defender_combat, is_raid_def=False)
    winner = combat_res["winner"]
    log_text = "\n".join(combat_res["log"])
    
    att_fin = combat_res["attacker_final"]
    def_fin = combat_res["defender_final"]
    
    c.execute("""
    UPDATE players SET 
        hp = ?, pocket_arrows = ?, pocket_pistol_ammo = ?, pocket_rifle_ammo = ?, pocket_bandages = ?, pocket_syringes = ?
    WHERE user_id = ?
    """, (
        max(0, att_fin["hp"]) if winner == "attacker" else 100,
        att_fin.get("ammo_arrows", 0), att_fin["ammo_pistol"], att_fin["ammo_rifle"], att_fin["bandages"], att_fin["syringes"],
        uid
    ))
    
    c.execute("""
    UPDATE players SET 
        hp = ?, pocket_arrows = ?, pocket_pistol_ammo = ?, pocket_rifle_ammo = ?, pocket_bandages = ?, pocket_syringes = ?
    WHERE user_id = ?
    """, (
        max(0, def_fin["hp"]) if winner == "defender" else 100,
        def_fin.get("ammo_arrows", 0), def_fin["ammo_pistol"], def_fin["ammo_rifle"], def_fin["bandages"], def_fin["syringes"],
        target_uid
    ))
    
    if winner == "attacker":
        # Охотник победил! Забирает весь нафармленный лут
        c.execute("UPDATE players SET pvp_kills = pvp_kills + 1 WHERE user_id = ?", (uid,))
        c.execute("DELETE FROM excursions WHERE user_id = ?", (target_uid,))
        # Сбрасываем кулдаун на фарм для погибшего фармилы (может сразу идти фармить снова без ожидания)
        c.execute("DELETE FROM cooldowns WHERE user_id = ? AND action_type = 'farm'", (target_uid,))
        set_user_cooldown(uid, "hunt", 10, conn=conn)
        loot_report = []
        for item_id, count in loot_drop.items():
            add_backpack_item(uid, item_id, count, conn=conn)
            info = RES_NAMES.get(item_id, (item_id, ""))
            loot_report.append(f"• {info[0]}: <b>+{count}</b>")

        # Охотник также отбирает экипированную кирку фармилы!
        if target_pick:
            c.execute("UPDATE players SET equipped_pickaxe = NULL WHERE user_id = ?", (target_uid,))
            add_backpack_item(uid, target_pick, 1, conn=conn)
            pick_title = config.TOOLS.get(target_pick, {}).get("name", "Кирка")
            loot_report.append(f"⛏ <b>ТРОФЕЙ: Отобрана {pick_title}!</b>")

        # Переносим всё оружие, броню и припасы с погибшего фармилы охотнику
        target_w = defender_row["equipped_weapon"]
        if target_w:
            add_backpack_item(uid, target_w, 1, conn=conn)
            loot_report.append(f"🔫 <b>ТРОФЕЙ: Снято {config.WEAPONS.get(target_w, {}).get('name', 'Оружие')}!</b>")
        target_a = defender_row["equipped_armor"]
        if target_a and target_a != "naked":
            add_backpack_item(uid, target_a, 1, conn=conn)
            loot_report.append(f"🛡 <b>ТРОФЕЙ: Снята {get_armor_info(target_a).get('name', 'Броня')}!</b>")
        target_knife = defender_row["equipped_knife"] if "equipped_knife" in defender_row.keys() else None
        if target_knife:
            add_backpack_item(uid, target_knife, 1, conn=conn)
            loot_report.append(f"🗡 <b>ТРОФЕЙ: Отобран {config.TOOLS.get(target_knife, {}).get('name', 'Нож')}!</b>")

        # Переносим уцелевшие боеприпасы и аптечки погибшего фармилы
        rem_arr = def_fin.get("ammo_arrows", 0)
        if rem_arr > 0:
            add_backpack_item(uid, "ammo_arrows", rem_arr, conn=conn)
            loot_report.append(f"🏹 Стрелы: +{rem_arr} шт.")
        rem_p = def_fin.get("ammo_pistol", 0)
        if rem_p > 0:
            add_backpack_item(uid, "ammo_pistol", rem_p, conn=conn)
            loot_report.append(f"🔫 9мм патроны: +{rem_p} шт.")
        rem_r = def_fin.get("ammo_rifle", 0)
        if rem_r > 0:
            add_backpack_item(uid, "ammo_556", rem_r, conn=conn)
            loot_report.append(f"🎯 5.56 мм патроны: +{rem_r} шт.")
        rem_band = def_fin.get("bandages", 0)
        if rem_band > 0:
            add_backpack_item(uid, "bandage", rem_band, conn=conn)
            loot_report.append(f"🩹 Бинты: +{rem_band} шт.")
        rem_syr = def_fin.get("syringes", 0)
        if rem_syr > 0:
            add_backpack_item(uid, "syringe", rem_syr, conn=conn)
            loot_report.append(f"💉 Медшприцы: +{rem_syr} шт.")

        # Раздеваем погибшего фармилу до голого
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
            pocket_syringes = 0
        WHERE user_id = ?
        """, (target_uid,))
            
        loot_str = "\n".join(loot_report) if loot_report else "<i>У него в рюкзаке ещё ничего не было!</i>"
        conn.commit()
        conn.close()
        
        if attacker_combat["weapon_key"]:
            w_obj = config.WEAPONS.get(attacker_combat["weapon_key"])
            w_name = w_obj["name"] if w_obj else "оружие"
            intro_action = f"Ты вскинул <b>{w_name}</b> и открыл огонь на поражение!"
        else:
            intro_action = "Ты сжал верный булыжник в кулаке и ринулся в рукопашную!"

        res_msg = (
            f"💥 <b>ЗАСАДА! ТЫ ВЫСЛЕДИЛ ФАРМИЛУ!</b>\n\n"
            f"В кустах у карьера замечен <b>{target_name}</b> (шумел киркой {mins} мин. {secs} сек.).\n"
            f"{intro_action}\n\n"
            f"<b>Боевой лог схватки:</b>\n{log_text}\n\n"
            f"🏆 <b>ПОБЕДА!</b> Ты ликвидировал фармилу и забрал весь его рюкзак:\n"
            f"{loot_str}\n\n"
            f"<i>(Вся добыча сгружена в твой сундук базы!)</i>"
        )
        markup_win = types.InlineKeyboardMarkup(row_width=1)
        markup_win.add(
            types.InlineKeyboardButton("🎯 Искать снова (10с)", callback_data="hunt_farmer"),
            types.InlineKeyboardButton("⛏ Пойти фармить самому", callback_data="go_farm"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
        if is_edit and message_id:
            bot.edit_message_text(res_msg, chat_id, message_id, reply_markup=markup_win)
        else:
            send_chat_msg(chat_id, res_msg, reply_markup=markup_win, thread_id=thread_id)
            
        # Уведомление убитому фармиле в личку
        try:
            pick_loss_msg = f"\n⚠️ Твоя {config.TOOLS.get(target_pick, {}).get('name', 'кирка')} была отобрана охотником!" if target_pick else ""
            victim_msg = (
                f"☠️ <b>НА ТЕБЯ НАПАЛИ ИЗ ЗАСАДЫ!</b>\n\n"
                f"Охотник <b>{attacker_combat['name']}</b> выследил тебя на фарме и уничтожил в бою!\n"
                f"Весь нафармленный лут ({mins} мин. фарма) потерян...{pick_loss_msg}\n"
                f"Ты очнулся на базе голым!\n\n"
                f"<i>(Кулдаун на фарм сброшен — можешь сразу же выходить в поле!)</i>"
            )
            markup_victim = types.InlineKeyboardMarkup(row_width=1)
            markup_victim.add(
                types.InlineKeyboardButton("⛏ Пойти фармить снова (без КД)", callback_data="go_farm"),
                types.InlineKeyboardButton("🏰 Моя база", callback_data="menu_base")
            )
            send_game_photo(target_uid, "death", victim_msg, reply_markup=markup_victim)
        except Exception:
            pass
            
    else:
        # Фармила отбился и ликвидировал охотника!
        # Охотник (uid) погибает и роняет ВСЁ экипированное снаряжение и припасы в рюкзак фармилы!
        trophies = []
        trophies_dict = {}
        att_w = attacker_row["equipped_weapon"]
        if att_w:
            trophies_dict[att_w] = trophies_dict.get(att_w, 0) + 1
            trophies.append(f"🔫 {config.WEAPONS.get(att_w, {}).get('name', 'Оружие')}")
        att_a = attacker_row["equipped_armor"]
        if att_a and att_a != "naked":
            trophies_dict[att_a] = trophies_dict.get(att_a, 0) + 1
            trophies.append(f"🛡 {get_armor_info(att_a).get('name', 'Броня')}")
        att_pick = attacker_row["equipped_pickaxe"] if "equipped_pickaxe" in attacker_row.keys() else None
        if att_pick:
            trophies_dict[att_pick] = trophies_dict.get(att_pick, 0) + 1
            trophies.append(f"⛏ {config.TOOLS.get(att_pick, {}).get('name', 'Кирка')}")
        att_knife = attacker_row["equipped_knife"] if "equipped_knife" in attacker_row.keys() else None
        if att_knife:
            trophies_dict[att_knife] = trophies_dict.get(att_knife, 0) + 1
            trophies.append(f"🗡 {config.TOOLS.get(att_knife, {}).get('name', 'Нож')}")
        
        # Переносим уцелевшие патроны и аптечки охотника в рюкзак фармилы
        rem_arr = att_fin.get("ammo_arrows", 0)
        if rem_arr > 0:
            trophies_dict["ammo_arrows"] = trophies_dict.get("ammo_arrows", 0) + rem_arr
            trophies.append(f"🏹 Стрелы: +{rem_arr} шт.")
        rem_p = att_fin.get("ammo_pistol", 0)
        if rem_p > 0:
            trophies_dict["ammo_pistol"] = trophies_dict.get("ammo_pistol", 0) + rem_p
            trophies.append(f"🔫 9мм патроны: +{rem_p} шт.")
        rem_r = att_fin.get("ammo_rifle", 0)
        if rem_r > 0:
            trophies_dict["ammo_556"] = trophies_dict.get("ammo_556", 0) + rem_r
            trophies.append(f"🎯 5.56 мм патроны: +{rem_r} шт.")
        rem_band = att_fin.get("bandages", 0)
        if rem_band > 0:
            trophies_dict["bandage"] = trophies_dict.get("bandage", 0) + rem_band
            trophies.append(f"🩹 Бинты: +{rem_band} шт.")
        rem_syr = att_fin.get("syringes", 0)
        if rem_syr > 0:
            trophies_dict["syringe"] = trophies_dict.get("syringe", 0) + rem_syr
            trophies.append(f"💉 Медшприцы: +{rem_syr} шт.")

        # Складываем трофеи в походный рюкзак фармилы (не на базу!)
        add_excursion_backpack_items(target_uid, trophies_dict, conn=conn)

        # Раздеваем погибшего охотника до голого и сбрасываем карманы
        c.execute("UPDATE players SET pvp_kills = pvp_kills + 1 WHERE user_id = ?", (target_uid,))
        c.execute("""
        UPDATE players SET 
            equipped_weapon = NULL,
            equipped_armor = 'naked',
            equipped_pickaxe = NULL,
            equipped_knife = NULL,
            pocket_arrows = 0,
            pocket_pistol_ammo = 0,
            pocket_rifle_ammo = 0,
            pocket_bandages = 0,
            pocket_syringes = 0
        WHERE user_id = ?
        """, (uid,))

        # Охотнику 10 секунд кулдауна в БД SQLite
        set_user_cooldown(uid, "hunt", 10, conn=conn)
        # Фармиле 15 секунд щита передышки от любых атак в БД SQLite
        set_user_cooldown(target_uid, "hunt_shield", 15, conn=conn)
        conn.commit()
        conn.close()
        
        trophies_str = "\n".join([f"• {t}" for t in trophies]) if trophies else "<i>(Охотник нападал голым с кулаками)</i>"
        res_msg = (
            f"💥 <b>ЗАСАДА ПРОВАЛИЛАСЬ! ТЫ ПОГИБ И ПОТЕРЯЛ ВСЁ СНАРЯЖЕНИЕ!</b>\n\n"
            f"Ты выскочил из кустов на <b>{target_name}</b>, но тот оказался начеку и уложил тебя в схватке!\n\n"
            f"<b>Боевой лог схватки:</b>\n{log_text}\n\n"
            f"💀 <b>РАЗГРОМ:</b> Фармила снял с твоего трупа всё оружие, броню и припасы! Ты возродился на базе голым.\n"
            f"<i>(Возрождение и передышка: 10 секунд)</i>"
        )
        markup_loss = types.InlineKeyboardMarkup(row_width=1)
        markup_loss.add(
            types.InlineKeyboardButton("🎯 Искать снова (10с)", callback_data="hunt_farmer"),
            types.InlineKeyboardButton("⛏ Пойти фармить самому", callback_data="go_farm"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
        send_game_photo(chat_id, "death", res_msg, reply_markup=markup_loss, thread_id=thread_id)
            
        # Уведомление фармиле в личку с кнопками быстрого спасения лута и трофеями
        try:
            markup_def = types.InlineKeyboardMarkup(row_width=1)
            markup_def.add(
                types.InlineKeyboardButton("🏃‍♂️ Забрать лут и сбежать на базу", callback_data="claim_farm"),
                types.InlineKeyboardButton("🎒 Проверить рюкзак фармилы", callback_data="check_farm")
            )
            farm_alive_msg = (
                f"🛡 <b>ТЫ ЛИКВИДИРОВАЛ НАПАДАВШЕГО ОХОТНИКА И ОБЛУТАЛ ЕГО ТРУП!</b>\n\n"
                f"Охотник <b>{attacker_combat['name']}</b> попытался напасть на тебя, но ты одержал безоговорочную победу!\n\n"
                f"🎒 <b>ТРОФЕИ С ТРУПА ВРАГА (сложены в твой походный рюкзак):</b>\n"
                f"{trophies_str}\n\n"
                f"<b>Внимание: трофеи у тебя в рюкзаке!</b> У тебя осталось <b>{def_fin['hp']} HP</b>.\n"
                f"<i>Тебе дано 15 секунд передышки (щит от повторных атак). Срочно реши: продолжить фармить или забрать весь лут и сбежать на базу, пока не пришёл новый охотник!</i>"
            )
            bot.send_message(target_uid, farm_alive_msg, reply_markup=markup_def)
        except Exception:
            pass

# ----------------- ПЕРЕХВАТЫ И ОПОВЕЩЕНИЯ О ВЫЛАЗКАХ -----------------

def start_radtown_emergency(uid, chat_id, message_id=None, call=None, thread_id=None):
    """Запускает 10-секундный таймер радиационной тревоги для игрока, вошедшего на РТ без хазмата"""
    now = time.time()
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
    p = c.fetchone()
    card_in_pocket = p["pocket_keycard"]
    deadline = now + 10.0
    
    c.execute("""
    INSERT OR REPLACE INTO rad_emergencies (user_id, deadline, chat_id, message_id, card_lost)
    VALUES (?, ?, ?, ?, ?)
    """, (uid, deadline, chat_id, message_id or 0, card_in_pocket))
    
    c.execute("""
    INSERT OR REPLACE INTO excursions (user_id, excursion_type, card_used, start_time, finish_time, chat_id, message_id)
    VALUES (?, 'radtown_danger', ?, ?, ?, ?, ?)
    """, (uid, card_in_pocket, now, deadline, chat_id, message_id or 0))
    conn.commit()
    conn.close()
    
    card_note = f"\n\n⚠️ <i>Внимание: в кармане лежит <b>{RES_NAMES.get(card_in_pocket, (card_in_pocket, ''))[0]}</b>. При экстренном бегстве ты в панике её потеряешь!</i>" if card_in_pocket else ""
    alert_text = (
        f"☢️ <b>ВНИМАНИЕ! СМЕРТЕЛЬНАЯ ДОЗА РАДИАЦИИ!</b>\n\n"
        f"Ты ворвался на территорию Радтауна <b>БЕЗ костюма Хазмат</b>!\n"
        f"Счётчик Гейгера надрывно трещит, радиация сжигает кожу и лёгкие!\n\n"
        f"⏱ <b>У тебя есть ровно 10 СЕКУНД</b>, чтобы экстренно вернуться на базу, иначе ты погибнешь от радиации!{card_note}"
    )
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(types.InlineKeyboardButton("🏃‍♂️ Экстренно вернуться на базу (10 сек!)", callback_data="radtown_emergency_return"))
    send_game_photo(chat_id, "radtown", alert_text, reply_markup=markup, thread_id=thread_id, call=call)

def broadcast_radtown_alert(uid, card_used=None):
    """Отправляет громкую сирену радиационной тревоги в общий игровой чат выживших в отдельном потоке."""
    def _do_broadcast():
        try:
            p = get_or_create_player(uid, "", "")
            p_name = p["first_name"] or p["username"] or "Выживший"
            card_title = RES_NAMES.get(card_used, (card_used, ''))[0] if card_used else ""
            card_info = f"\n🗝 <b>Активировал карту доступа:</b> {card_title}!" if card_used else ""
            text = (
                f"☢️ <b>ТРЕВОГА В ЗОНЕ РАДТАУНА (РТ)!</b>\n\n"
                f"Выживший <b>{p_name}</b> в костюме Хазмат проник на закрытую территорию РТ!{card_info}\n"
                f"⏳ Он обыскивает элитные ящики и лаборатории (вылазка <b>3 минуты</b>).\n\n"
                f"<i>Кто рискнёт ворваться в радиационную зону в Хазмате и устроить засаду?</i>"
            )
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("🎯 Устроить засаду на РТ (Перехват)!", callback_data=f"ambush_rt_{uid}"))
            
            conn = database.get_connection()
            c = conn.cursor()
            # Отправляем сирену ТОЛЬКО в авторизованные группы (в общий боевой чат), не спамя в личку
            c.execute("SELECT chat_id, thread_id FROM authorized_chats WHERE chat_id < 0")
            groups = c.fetchall()
            conn.close()
            
            for grp in groups:
                try:
                    send_game_photo(grp["chat_id"], "radtown", text, reply_markup=markup, thread_id=grp["thread_id"])
                except Exception as e:
                    print(f"[broadcast_radtown_alert group to {grp['chat_id']} error]: {e}")
        except Exception as e_th:
            print(f"[broadcast_radtown_alert thread error]: {e_th}")

    threading.Thread(target=_do_broadcast, daemon=True).start()

def broadcast_road_alert(uid):
    """Оповещение о Дороге отключено по запросу (вылазка проходит скрытно)."""
    pass

def handle_road_excursion(uid, chat_id, username="", first_name="", message_id=None, call=None, thread_id=None):
    """
    Запуск вылазки на Дорогу с механикой встречного боя:
    - Без оповещений в группы и ЛС!
    - Если на дороге уже есть другие игроки (двое и более), шанс встречного боя за бочки составляет 50%.
      В остальных 50% игроки разминаются на длинной трассе и спокойно лутают бочки.
    - Если дорога свободна (или разминулись), игрок спокойно лутает бочки 60 секунд.
    """
    p = get_or_create_player(uid, username, first_name)
    now = time.time()
    conn = database.get_connection()
    c = conn.cursor()

    # 1. Проверяем, не на вылазке ли уже сам игрок
    c.execute("SELECT excursion_type, finish_time FROM excursions WHERE user_id = ?", (uid,))
    active_ex = c.fetchone()
    if active_ex:
        left = max(0, int(active_ex["finish_time"] - now))
        conn.close()
        msg_text = f"⏳ Вы уже находитесь на вылазке ({config.EXCURSIONS[active_ex['excursion_type']]['name']})! Осталось {left} сек."
        if call:
            bot.answer_callback_query(call.id, msg_text, show_alert=True)
        else:
            send_chat_msg(chat_id, msg_text, thread_id=thread_id)
        return

    # 2. Проверяем кулдаун на дорогу
    c.execute("SELECT ready_at FROM cooldowns WHERE user_id = ? AND action_type = 'road'", (uid,))
    cd_row = c.fetchone()
    if cd_row and cd_row["ready_at"] > now:
        left_cd = int(cd_row["ready_at"] - now)
        conn.close()
        msg_text = f"⏳ Дорога пуста: бочки ещё не заспавнились, подожди {left_cd} сек."
        if call:
            bot.answer_callback_query(call.id, msg_text, show_alert=True)
        else:
            send_chat_msg(chat_id, msg_text, thread_id=thread_id)
        return

    # 4. Проверяем, есть ли ДРУГОЙ игрок прямо сейчас на Дороге
    c.execute("SELECT * FROM excursions WHERE excursion_type = 'road' AND finish_time > ? AND user_id != ?", (now, uid))
    other_ex_list = c.fetchall()

    duration = config.EXCURSIONS["road"]["duration"]

    # Шанс встретить соперника при наличии 2 и более выживших на дороге — ровно 50%
    encounter = False
    other_ex = None
    if other_ex_list and random.random() < 0.50:
        encounter = True
        other_ex = random.choice(other_ex_list)

    if not encounter:
        # ДОРОГА СВОБОДНА (или игроки разминулись на длинной трассе): спокойный лутинг
        finish_time = now + duration
        c.execute("SELECT equipped_knife FROM players WHERE user_id = ?", (uid,))
        pk_row = c.fetchone()
        equipped_k = pk_row["equipped_knife"] if (pk_row and pk_row["equipped_knife"]) else None
        initial_loot = game_logic.roll_excursion_loot("road", None, has_knife=equipped_k)
        add_excursion_backpack_items(uid, initial_loot, conn=conn)
        c.execute("""
        INSERT OR REPLACE INTO excursions (user_id, excursion_type, card_used, start_time, finish_time, chat_id, message_id)
        VALUES (?, 'road', NULL, ?, ?, ?, ?)
        """, (uid, now, finish_time, chat_id, message_id or 0))
        conn.commit()
        conn.close()

        if call:
            bot.answer_callback_query(call.id, "🛣 Ты побежал лутать бочки у дороги!")

        other_hint = (
            "👀 <i>Трасса длинная — вы с другим выжившим разминулись в кустах и обочинах. Но будь начеку!</i>"
            if other_ex_list else
            "👀 <i>На дороге пока тихо. Шанс встречного столкновения при появлении соперников — 50%!</i>"
        )

        ex_text = (
            f"🛣 <b>{p['first_name']} вышел на Дорогу!</b>\n\n"
            "🛢 Ты разбиваешь бочки вдоль обочины, собираешь скрап, ткань, топливо и ищешь Зелёную карту...\n"
            f"⏳ Время вылазки: <b>{duration} сек.</b>\n\n"
            f"{other_hint}"
        )
        send_game_photo(chat_id, "road", ex_text, thread_id=thread_id, call=call)
        return

    # НА ДОРОГЕ ПРОИЗОШЛО СТОЛКНОВЕНИЕ (50% ШАНС)! ВСТРЕЧНЫЙ БОЙ НА ОБОЧИНЕ!
    other_uid = other_ex["user_id"]
    c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
    p1_row = c.fetchone()
    c.execute("SELECT * FROM players WHERE user_id = ?", (other_uid,))
    p2_row = c.fetchone()

    p1_combat = {
        "name": p1_row["first_name"] or "Выживший",
        "backpack": get_backpack_items(uid, conn=conn),
        "hp": p1_row["hp"],
        "weapon_key": p1_row["equipped_weapon"],
        "armor_key": p1_row["equipped_armor"],
        "ammo_arrows": p1_row["pocket_arrows"],
        "ammo_pistol": p1_row["pocket_pistol_ammo"],
        "ammo_rifle": p1_row["pocket_rifle_ammo"],
        "bandages": p1_row["pocket_bandages"],
        "syringes": p1_row["pocket_syringes"]
    }
    p2_combat = {
        "name": p2_row["first_name"] or "Выживший",
        "backpack": get_backpack_items(other_uid, conn=conn),
        "hp": p2_row["hp"],
        "weapon_key": p2_row["equipped_weapon"],
        "armor_key": p2_row["equipped_armor"],
        "ammo_arrows": p2_row["pocket_arrows"],
        "ammo_pistol": p2_row["pocket_pistol_ammo"],
        "ammo_rifle": p2_row["pocket_rifle_ammo"],
        "bandages": p2_row["pocket_bandages"],
        "syringes": p2_row["pocket_syringes"]
    }

    combat_res = game_logic.resolve_combat(p1_combat, p2_combat, is_raid_def=False, combat_context="road")
    winner = combat_res["winner"]
    winner_uid = uid if winner == "attacker" else other_uid
    loser_uid = other_uid if winner == "attacker" else uid
    winner_fin = combat_res["attacker_final"] if winner == "attacker" else combat_res["defender_final"]
    loser_fin = combat_res["defender_final"] if winner == "attacker" else combat_res["attacker_final"]
    winner_row = p1_row if winner == "attacker" else p2_row
    loser_row = p2_row if winner == "attacker" else p1_row

    winner_name = winner_row["first_name"] or "Выживший"
    loser_name = loser_row["first_name"] or "Выживший"
    log_text = "\n".join(combat_res["log"])

    # Снимаем вылазку с обоих
    c.execute("DELETE FROM excursions WHERE user_id IN (?, ?)", (uid, other_uid))

    # Начисляем победителю +1 фраг и обновляем HP/патроны
    c.execute("""
    UPDATE players SET 
        pvp_kills = pvp_kills + 1,
        hp = ?, pocket_arrows = ?, pocket_pistol_ammo = ?, pocket_rifle_ammo = ?, pocket_bandages = ?, pocket_syringes = ?
    WHERE user_id = ?
    """, (
        max(1, winner_fin["hp"]),
        winner_fin.get("ammo_arrows", 0), winner_fin.get("ammo_pistol", 0), winner_fin.get("ammo_rifle", 0),
        winner_fin.get("bandages", 0), winner_fin.get("syringes", 0),
        winner_uid
    ))

    # Проигравший погибает, спавнится голым на базе
    c.execute("""
    UPDATE players SET 
        hp = 100, equipped_weapon = NULL, equipped_armor = 'naked',
        equipped_pickaxe = NULL, equipped_knife = NULL,
        pocket_arrows = 0, pocket_pistol_ammo = 0, pocket_rifle_ammo = 0,
        pocket_bandages = 0, pocket_syringes = 0
    WHERE user_id = ?
    """, (loser_uid,))

    # Генерируем лут с бочек дороги для победителя
    winner_knife = winner_row["equipped_knife"] if "equipped_knife" in winner_row.keys() else None
    road_loot = game_logic.roll_excursion_loot("road", None, has_knife=winner_knife)
    loot_report = []
    for item_id, count in road_loot.items():
        add_backpack_item(winner_uid, item_id, count, conn=conn)
        info = RES_NAMES.get(item_id, (item_id, ""))
        loot_report.append(f"• {info[0]}: <b>+{count}</b>")

    # Переносим трофеи с трупа проигравшего победителю
    trophies = []
    l_w = loser_row["equipped_weapon"]
    if l_w:
        add_backpack_item(winner_uid, l_w, 1, conn=conn)
        trophies.append(f"🔫 {config.WEAPONS.get(l_w, {}).get('name', 'Оружие')}")
    l_a = loser_row["equipped_armor"]
    if l_a and l_a != "naked":
        add_backpack_item(winner_uid, l_a, 1, conn=conn)
        trophies.append(f"🛡 {get_armor_info(l_a).get('name', 'Броня')}")
    l_pick = loser_row["equipped_pickaxe"] if "equipped_pickaxe" in loser_row.keys() else None
    if l_pick:
        add_storage_item(winner_uid, l_pick, 1, conn=conn)
        trophies.append(f"⛏ {config.TOOLS.get(l_pick, {}).get('name', 'Кирка')}")
    l_knife = loser_row["equipped_knife"] if "equipped_knife" in loser_row.keys() else None
    if l_knife:
        add_storage_item(winner_uid, l_knife, 1, conn=conn)
        trophies.append(f"🗡 {config.TOOLS.get(l_knife, {}).get('name', 'Нож')}")

    # Переносим уцелевшие боеприпасы и аптечки
    rem_arr = loser_fin.get("ammo_arrows", 0)
    if rem_arr > 0:
        add_backpack_item(winner_uid, "ammo_arrows", rem_arr, conn=conn)
        trophies.append(f"🏹 Стрелы: +{rem_arr} шт.")
    rem_p = loser_fin.get("ammo_pistol", 0)
    if rem_p > 0:
        add_backpack_item(winner_uid, "ammo_pistol", rem_p, conn=conn)
        trophies.append(f"🔫 Пистолетные патроны 9мм: +{rem_p} шт.")
    rem_r = loser_fin.get("ammo_rifle", 0)
    if rem_r > 0:
        add_backpack_item(winner_uid, "ammo_556", rem_r, conn=conn)
        trophies.append(f"🎯 Патроны 5.56 мм: +{rem_r} шт.")
    rem_band = loser_fin.get("bandages", 0)
    if rem_band > 0:
        add_backpack_item(winner_uid, "bandage", rem_band, conn=conn)
        trophies.append(f"🩹 Бинты: +{rem_band} шт.")
    rem_syr = loser_fin.get("syringes", 0)
    if rem_syr > 0:
        add_backpack_item(winner_uid, "syringe", rem_syr, conn=conn)
        trophies.append(f"💉 Медшприцы: +{rem_syr} шт.")

    # Кулдаун на дорогу победителю
    set_user_cooldown(winner_uid, "road", 60, conn=conn)
    conn.commit()
    conn.close()

    if call:
        bot.answer_callback_query(call.id, f"💥 СТОЛКНОВЕНИЕ НА ДОРОГЕ!")

    trophies_str = "\n".join(trophies) if trophies else "<i>(Снаряжения не было)</i>"
    loot_str = "\n".join(loot_report) if loot_report else "<i>Пусто!</i>"

    # Сообщение победителю
    win_msg = (
        f"⚔️ <b>СТОЛКНОВЕНИЕ НА ДОРОГЕ! ВСТРЕЧНЫЙ БОЙ!</b>\n\n"
        f"Ты вышел лутать бочки и нос к носу столкнулся с выжившим <b>{loser_name}</b>!\n"
        f"Завязалась яростная дуэль за контроль над Дорогой:\n\n"
        f"<b>Боевой лог схватки:</b>\n{log_text}\n\n"
        f"🏆 <b>ТЫ ОДЕРЖАЛ ПОБЕДУ!</b>\n"
        f"Враг уничтожен и возродился голым на пляже!\n\n"
        f"🛢 <b>ЛУТ С БОЧЕК (сгружен в сундук базы):</b>\n{loot_str}\n\n"
        f"📦 <b>ТРОФЕИ С ТРУПА ВРАГА:</b>\n{trophies_str}\n\n"
        f"❤️ Твоё здоровье: <b>{winner_fin['hp']} HP</b>"
    )

    # Сообщение проигравшему
    lose_msg = (
        f"💀 <b>СТОЛКНОВЕНИЕ НА ДОРОГЕ! ТЫ ПОГИБ!</b>\n\n"
        f"Пока ты лутал бочки у обочины, на эту же дорогу вышел <b>{winner_name}</b>!\n"
        f"Внезапная встреча нос к носу переросла в смертельную перестрелку:\n\n"
        f"<b>Боевой лог схватки:</b>\n{log_text}\n\n"
        f"☠️ <b>{winner_name}</b> оказался сильнее или удачливее. Ты погиб и потерял своё экипированное снаряжение.\n"
        f"Ты очнулся на базе абсолютно голым (100 HP)."
    )

    # Отправляем сообщения участникам
    if uid == winner_uid:
        if call and message_id:
            try:
                bot.edit_message_text(win_msg, chat_id, message_id)
            except Exception:
                send_chat_msg(chat_id, win_msg, thread_id=thread_id)
        else:
            send_chat_msg(chat_id, win_msg, thread_id=thread_id)
        try:
            send_game_photo(loser_uid, "death", lose_msg)
        except Exception:
            pass
    else:
        send_game_photo(chat_id, "death", lose_msg, thread_id=thread_id, call=call)
        try:
            send_chat_msg(winner_uid, win_msg)
        except Exception:
            pass

    if chat_id < 0:
        group_msg = (
            f"💥 <b>СТОЛКНОВЕНИЕ НА ДОРОГЕ!</b>\n\n"
            f"Выжившие <b>{p1_combat['name']}</b> и <b>{p2_combat['name']}</b> одновременно вышли лутать одну Дорогу!\n"
            f"Встречный бой за бочки закончился победой <b>{winner_name}</b>!"
        )
        send_chat_msg(chat_id, group_msg, thread_id=thread_id)

def handle_water_excursion(uid, chat_id, username="", first_name="", message_id=None, call=None, thread_id=None):
    """
    Запуск вылазки в Подводный мир:
    - Требуется Подводный сет (акваланг), который редко выпадает в Синей комнате РТ.
    - Время лутания 3 минуты (180 сек).
    - Добыча как на дороге, но топлива в 3 раза больше!
    - Если два игрока зашли в воду одновременно (3-минутное окно), шанс встретить друг друга 50%.
      При встрече — бой на гарпунах. Огнестрел под водой не стреляет. Победитель забирает лут ящиков и трофеи проигравшего.
    - Шанс встретить акулу 20%:
      «Внезапно мимо вас проплыла стая испуганных рыб... Вы обернулись и увидели большую акулу, но бежать уже некуда!»
      Акула убивает игрока (потеря снаряжения и содержимого карманов, возрождение голым на базе).
    - Кулдаун 300 секунд (5 мин).
    """
    p = get_or_create_player(uid, username, first_name)
    now = time.time()
    conn = database.get_connection()
    c = conn.cursor()

    # 1. Проверяем, не на вылазке ли уже сам игрок
    c.execute("SELECT excursion_type, finish_time FROM excursions WHERE user_id = ?", (uid,))
    active_ex = c.fetchone()
    if active_ex:
        left = max(0, int(active_ex["finish_time"] - now))
        conn.close()
        msg_text = f"⏳ Вы уже находитесь на вылазке ({config.EXCURSIONS[active_ex['excursion_type']]['name']})! Осталось {left} сек."
        if call:
            bot.answer_callback_query(call.id, msg_text, show_alert=True)
        else:
            send_chat_msg(chat_id, msg_text, thread_id=thread_id)
        return

    # 2. Проверяем кулдаун на воду
    c.execute("SELECT ready_at FROM cooldowns WHERE user_id = ? AND action_type = 'water'", (uid,))
    cd_row = c.fetchone()
    if cd_row and cd_row["ready_at"] > now:
        left_cd = int(cd_row["ready_at"] - now)
        conn.close()
        msg_text = f"⏳ Вода ещё не успокоилась после погружения: подожди {left_cd} сек."
        if call:
            bot.answer_callback_query(call.id, msg_text, show_alert=True)
        else:
            send_chat_msg(chat_id, msg_text, thread_id=thread_id)
        return

    # 3. Проверяем наличие экипированного Подводного сета (акваланга)
    if p["equipped_armor"] != "diving_suit":
        conn.close()
        msg_text = (
            "🤿 <b>Погружение невозможно без акваланга!</b>\n\n"
            "Для исследования морских глубин необходим <b>🤿 Подводный сет</b>!\n"
            "Его можно найти среди редкого лута в <b>Синей комнате РТ 🔵</b>.\n\n"
            "<i>(Если он уже есть у тебя в сундуке базы — надень его в Инвентаре 🎒)</i>"
        )
        if call:
            bot.answer_callback_query(call.id, "❌ Нужен Подводный сет (акваланг) из Синей комнаты РТ!", show_alert=True)
        send_chat_msg(chat_id, msg_text, thread_id=thread_id)
        return

    duration = config.EXCURSIONS["water"]["duration"]

    # 4. Проверяем, есть ли ДРУГОЙ игрок прямо сейчас под водой
    c.execute("SELECT * FROM excursions WHERE excursion_type = 'water' AND finish_time > ? AND user_id != ?", (now, uid))
    other_ex = c.fetchone()

    # 5. Если другой игрок под водой, проверяем 50% шанс встречи
    encounter = False
    if other_ex and random.random() < 0.50:
        encounter = True

    if encounter:
        # ВСТРЕЧНЫЙ БОЙ НА ГАРПУНАХ ПОД ВОДОЙ!
        other_uid = other_ex["user_id"]
        c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
        p1_row = c.fetchone()
        c.execute("SELECT * FROM players WHERE user_id = ?", (other_uid,))
        p2_row = c.fetchone()

        # В воде огнестрел и луки не стреляют, работает только гарпун
        p1_w = p1_row["equipped_weapon"] if p1_row["equipped_weapon"] == "harpoon" else None
        p2_w = p2_row["equipped_weapon"] if p2_row["equipped_weapon"] == "harpoon" else None

        p1_combat = {
            "name": p1_row["first_name"] or "Водолаз",
            "backpack": get_backpack_items(uid, conn=conn),
            "hp": p1_row["hp"],
            "weapon_key": p1_w,
            "armor_key": p1_row["equipped_armor"],
            "ammo_arrows": 0,
            "ammo_pistol": 0,
            "ammo_rifle": 0,
            "ammo_harpoon": p1_row["pocket_harpoon"],
            "bandages": p1_row["pocket_bandages"],
            "syringes": p1_row["pocket_syringes"]
        }
        p2_combat = {
            "name": p2_row["first_name"] or "Водолаз",
            "backpack": get_backpack_items(other_uid, conn=conn),
            "hp": p2_row["hp"],
            "weapon_key": p2_w,
            "armor_key": p2_row["equipped_armor"],
            "ammo_arrows": 0,
            "ammo_pistol": 0,
            "ammo_rifle": 0,
            "ammo_harpoon": p2_row["pocket_harpoon"],
            "bandages": p2_row["pocket_bandages"],
            "syringes": p2_row["pocket_syringes"]
        }

        combat_res = game_logic.resolve_combat(p1_combat, p2_combat, is_raid_def=False, combat_context="water")
        winner = combat_res["winner"]
        winner_uid = uid if winner == "attacker" else other_uid
        loser_uid = other_uid if winner == "attacker" else uid
        winner_fin = combat_res["attacker_final"] if winner == "attacker" else combat_res["defender_final"]
        loser_fin = combat_res["defender_final"] if winner == "attacker" else combat_res["attacker_final"]
        winner_row = p1_row if winner == "attacker" else p2_row
        loser_row = p2_row if winner == "attacker" else p1_row

        winner_name = winner_row["first_name"] or "Водолаз"
        loser_name = loser_row["first_name"] or "Водолаз"
        log_text = "\n".join(combat_res["log"])

        # Снимаем вылазку с обоих
        c.execute("DELETE FROM excursions WHERE user_id IN (?, ?)", (uid, other_uid))

        # Начисляем победителю +1 фраг и обновляем HP/гарпуны/медицину
        c.execute("""
        UPDATE players SET 
            pvp_kills = pvp_kills + 1,
            hp = ?, pocket_harpoon = ?, pocket_bandages = ?, pocket_syringes = ?
        WHERE user_id = ?
        """, (
            max(1, winner_fin["hp"]),
            winner_fin.get("ammo_harpoon", 0),
            winner_fin.get("bandages", 0), winner_fin.get("syringes", 0),
            winner_uid
        ))

        # Проигравший погибает, спавнится голым на базе
        c.execute("""
        UPDATE players SET 
            hp = 100, equipped_weapon = NULL, equipped_armor = 'naked',
            equipped_pickaxe = NULL, equipped_knife = NULL,
            pocket_harpoon = 0, pocket_arrows = 0, pocket_pistol_ammo = 0, pocket_rifle_ammo = 0,
            pocket_bandages = 0, pocket_syringes = 0
        WHERE user_id = ?
        """, (loser_uid,))

        # Генерируем лут затонувших ящиков (вода, топлива в 3 раза больше) для победителя
        winner_knife = winner_row["equipped_knife"] if "equipped_knife" in winner_row.keys() else None
        water_loot = game_logic.roll_excursion_loot("water", None, has_knife=winner_knife)
        loot_report = []
        for item_id, count in water_loot.items():
            add_backpack_item(winner_uid, item_id, count, conn=conn)
            info = RES_NAMES.get(item_id, (item_id, ""))
            loot_report.append(f"• {info[0]}: <b>+{count}</b>")

        # Переносим трофеи с трупа проигравшего победителю
        trophies = []
        l_w = loser_row["equipped_weapon"]
        if l_w:
            add_backpack_item(winner_uid, l_w, 1, conn=conn)
            trophies.append(f"🔱 {config.WEAPONS.get(l_w, {}).get('name', 'Оружие')}")
        l_a = loser_row["equipped_armor"]
        if l_a and l_a != "naked":
            add_backpack_item(winner_uid, l_a, 1, conn=conn)
            trophies.append(f"🤿 {config.ARMOR_SETS.get(l_a, {}).get('name', 'Броня')}")
        l_pick = loser_row["equipped_pickaxe"] if "equipped_pickaxe" in loser_row.keys() else None
        if l_pick:
            add_storage_item(winner_uid, l_pick, 1, conn=conn)
            trophies.append(f"⛏ {config.TOOLS.get(l_pick, {}).get('name', 'Кирка')}")
        l_knife = loser_row["equipped_knife"] if "equipped_knife" in loser_row.keys() else None
        if l_knife:
            add_storage_item(winner_uid, l_knife, 1, conn=conn)
            trophies.append(f"🗡 {config.TOOLS.get(l_knife, {}).get('name', 'Нож')}")

        rem_harp = loser_fin.get("ammo_harpoon", 0)
        if rem_harp > 0:
            add_backpack_item(winner_uid, "ammo_harpoon", rem_harp, conn=conn)
            trophies.append(f"🔱 Стрелы для гарпуна: +{rem_harp} шт.")
        rem_band = loser_fin.get("bandages", 0)
        if rem_band > 0:
            add_backpack_item(winner_uid, "bandage", rem_band, conn=conn)
            trophies.append(f"🩹 Бинты: +{rem_band} шт.")
        rem_syr = loser_fin.get("syringes", 0)
        if rem_syr > 0:
            add_backpack_item(winner_uid, "syringe", rem_syr, conn=conn)
            trophies.append(f"💉 Медшприцы: +{rem_syr} шт.")

        # Кулдауны на воду
        set_user_cooldown(winner_uid, "water", 300, conn=conn)
        set_user_cooldown(loser_uid, "water", 300, conn=conn)
        conn.commit()
        conn.close()

        if call:
            bot.answer_callback_query(call.id, "💥 СТОЛКНОВЕНИЕ В ОКЕАНЕ!")

        trophies_str = "\n".join(trophies) if trophies else "<i>(Снаряжения не было)</i>"
        loot_str = "\n".join(loot_report) if loot_report else "<i>Пусто!</i>"

        win_msg = (
            f"🔱 <b>СТОЛКНОВЕНИЕ В ПОДВОДНОМ МИРЕ! ДУЭЛЬ НА ГАРПУНАХ!</b>\n\n"
            f"Ты собирал затонувшие ящики и нос к носу столкнулся с водолазом <b>{loser_name}</b>!\n"
            f"В толще воды огнестрел бессилен — завязалась ожесточённая подводная схватка:\n\n"
            f"<b>Боевой лог схватки:</b>\n{log_text}\n\n"
            f"🏆 <b>ТЫ ОДЕРЖАЛ ПОБЕДУ!</b>\n"
            f"Пробитый гидрокостюм врага пошёл на дно, а сам он очнулся на базе голым!\n\n"
            f"🌊 <b>ЛУТ С ЗАТОНУВШИХ ЯЩИКОВ (сгружен в сундук базы):</b>\n{loot_str}\n\n"
            f"📦 <b>ТРОФЕИ С ТРУПА ВОДОЛАЗА:</b>\n{trophies_str}\n\n"
            f"❤️ Твоё здоровье: <b>{winner_fin['hp']} HP</b>"
        )

        lose_msg = (
            f"💀 <b>СТОЛКНОВЕНИЕ В ПОДВОДНОМ МИРЕ! ТЫ ПОГИБ!</b>\n\n"
            f"Во время погружения ты наткнулся на вооружённого гарпуном <b>{winner_name}</b>!\n"
            f"Всплыть не успел — завязался подводный бой не на жизнь, а на смерть:\n\n"
            f"<b>Боевой лог схватки:</b>\n{log_text}\n\n"
            f"☠️ <b>{winner_name}</b> пробил твой акваланг. Твоё снаряжение досталось победителю.\n"
            f"Ты очнулся на базе абсолютно голым (100 HP)."
        )

        if uid == winner_uid:
            send_game_photo(chat_id, "water", win_msg, thread_id=thread_id, call=call)
            try:
                send_game_photo(loser_uid, "death", lose_msg)
            except Exception:
                pass
        else:
            send_game_photo(chat_id, "death", lose_msg, thread_id=thread_id, call=call)
            try:
                send_game_photo(winner_uid, "water", win_msg)
            except Exception:
                pass

        if chat_id < 0:
            group_msg = (
                f"🌊 <b>ПОДВОДНЫЙ БОЙ НА ГАРПУНАХ!</b>\n\n"
                f"Водолазы <b>{p1_combat['name']}</b> и <b>{p2_combat['name']}</b> одновременно исследовали морское дно!\n"
                f"Победителем из глубины вышел <b>{winner_name}</b> с богатой добычей!"
            )
            send_chat_msg(chat_id, group_msg, thread_id=thread_id)
        return

    # 6. Проверяем 20% шанс нападения акулы
    if random.random() < 0.20:
        # АКУЛА АТАКУЕТ! Игрок погибает, снаряжение теряется, спавн голым на базе
        c.execute("""
        UPDATE players SET 
            hp = 100, equipped_weapon = NULL, equipped_armor = 'naked',
            equipped_pickaxe = NULL, equipped_knife = NULL,
            pocket_harpoon = 0, pocket_arrows = 0, pocket_pistol_ammo = 0, pocket_rifle_ammo = 0,
            pocket_bandages = 0, pocket_syringes = 0
        WHERE user_id = ?
        """, (uid,))
        set_user_cooldown(uid, "water", 300, conn=conn)
        conn.commit()
        conn.close()

        if call:
            bot.answer_callback_query(call.id, "🦈 АКУЛА! СПАСАЙСЯ!")

        shark_msg = (
            "🦈 <b>АТАКА МОРСКОГО ХИЩНИКА! СМЕРТЬ В ГЛУБИНЕ!</b>\n\n"
            "<i>Внезапно мимо вас проплыла стая испуганных рыб... Вы обернулись и увидели большую акулу, но бежать уже некуда!</i>\n\n"
            "Огромные челюсти мгновенно разорвали акваланг. Твой гидрокостюм и гарпун навеки остались на морском дне.\n\n"
            "☠️ Ты погиб и очнулся на базе абсолютно голым (100 HP)."
        )
        send_game_photo(chat_id, "shark", shark_msg, thread_id=thread_id, call=call)

        if chat_id < 0:
            send_chat_msg(
                chat_id,
                f"🦈 <b>МОРСКАЯ ТРАГЕДИЯ!</b>\n\nВыживший <b>{p['first_name']}</b> погрузился на дно океана, но стал жертвой свирепой акулы и пошёл на корм рыбам!",
                thread_id=thread_id
            )
        return

    # 7. СПОКОЙНОЕ ПОГРУЖЕНИЕ (80% шанс, акула не напала, противников нет)
    finish_time = now + duration
    c.execute("SELECT equipped_knife FROM players WHERE user_id = ?", (uid,))
    pk_row = c.fetchone()
    equipped_k = pk_row["equipped_knife"] if (pk_row and pk_row["equipped_knife"]) else None
    initial_loot = game_logic.roll_excursion_loot("water", None, has_knife=equipped_k)
    add_excursion_backpack_items(uid, initial_loot, conn=conn)
    c.execute("""
    INSERT OR REPLACE INTO excursions (user_id, excursion_type, card_used, start_time, finish_time, chat_id, message_id)
    VALUES (?, 'water', NULL, ?, ?, ?, ?)
    """, (uid, now, finish_time, chat_id, message_id or 0))
    conn.commit()
    conn.close()

    if call:
        bot.answer_callback_query(call.id, "🌊 Ты погрузился на морское дно!")

    ex_text = (
        f"🌊 <b>{p['first_name']} погрузился в Подводный мир!</b>\n\n"
        "🤿 Ты плывёшь в толще воды среди рифов и затонувших ящиков, собираешь со дна ценный лут и держишь гарпун наготове...\n"
        f"⏳ Время погружения: <b>{duration // 60} мин. ({duration} сек.)</b>\n\n"
        "🦈 <i>Опасайся акул (20% шанс нападения) и других водолазов — в океане никто не услышит твой крик!</i>"
    )
    send_game_photo(chat_id, "water", ex_text, thread_id=thread_id, call=call)

def handle_excursion_ambush(attacker_uid, target_uid, ex_type, call):
    """Обработка перехвата/засады на игрока, находящегося на РТ."""
    if ex_type in ("road", "water"):
        bot.answer_callback_query(call.id, "❌ На дорогу и под воду нельзя напасть из засады! Бой там происходит только при одновременном выходе.", show_alert=True)
        return

    now = time.time()
    if attacker_uid == target_uid:
        bot.answer_callback_query(call.id, "❌ Нельзя напасть на самого себя!", show_alert=True)
        return

    conn = database.get_connection()
    c = conn.cursor()

    # 1. Проверяем, не на вылазке ли сам атакующий
    c.execute("SELECT excursion_type FROM excursions WHERE user_id = ?", (attacker_uid,))
    if c.fetchone():
        conn.close()
        bot.answer_callback_query(call.id, "❌ Ты сам находишься на вылазке/фарме! Нельзя атаковать.", show_alert=True)
        return

    # 2. Проверяем, находится ли цель всё ещё на этой вылазке
    c.execute("SELECT * FROM excursions WHERE user_id = ? AND excursion_type = ?", (target_uid, ex_type))
    ex_row = c.fetchone()
    if not ex_row or ex_row["finish_time"] <= now:
        conn.close()
        bot.answer_callback_query(call.id, "❌ Выживший уже завершил вылазку и скрылся в хате с лутом!", show_alert=True)
        return

    # 3. Проверяем экипировку для РТ (требуется Хазмат)
    c.execute("SELECT * FROM players WHERE user_id = ?", (attacker_uid,))
    attacker_row = c.fetchone()
    c.execute("SELECT * FROM players WHERE user_id = ?", (target_uid,))
    defender_row = c.fetchone()

    if ex_type == "radtown" and attacker_row["equipped_armor"] != "hazmat":
        conn.close()
        bot.answer_callback_query(call.id, "☢️ Радиация смертельна! Чтобы ворваться на РТ для засады, тебе нужен костюм Хазмат!", show_alert=True)
        return

    # 4. Проверяем кулдаун на атаку
    cd_hunt = get_user_cooldown(attacker_uid, "hunt")
    if cd_hunt > 0:
        conn.close()
        bot.answer_callback_query(call.id, f"⏳ Одышка после боя! Подожди ещё {cd_hunt} сек.", show_alert=True)
        return

    # 4.2 Проверяем 50% шанс перехвата на РТ (1 попытка, КД 3 минуты)
    if ex_type == "radtown":
        if random.random() < 0.5:
            # Неудача! Цель скрылась среди радиационных контейнеров
            set_user_cooldown(attacker_uid, "hunt", 180, conn=conn)
            conn.commit()
            conn.close()
            
            # Уведомляем перехватчика
            bot.answer_callback_query(
                call.id,
                "💨 ПЕРЕХВАТ ПРОВАЛЕН! (Шанс 50%)\n\n"
                "Ты ворвался на РТ, но цель вовремя заметила тебя и юркнула в подземные туннели!\n"
                "Пока ты проверял пустые лаборатории, выживший ускользнул. Кулдаун: 3 мин.",
                show_alert=True
            )
            
            # Уведомляем игрока на РТ, что за ним приходили, но он ускользнул
            try:
                rt_safe_msg = (
                    "☢️ <b>ОПАСНОСТЬ НА РТ! ЗАСАДА СОРВАЛАСЬ!</b>\n\n"
                    f"Охотник <b>{attacker_row['first_name'] or 'Враг'}</b> ворвался на РТ в Хазмате, чтобы перехватить тебя!\n"
                    "Но ты вовремя услышал треск дозиметра и скрылся в тени контейнеров. Враг потерял твой след!\n\n"
                    "<i>До окончания вылазки и эвакуации на базу остались считанные секунды!</i>"
                )
                bot.send_message(target_uid, rt_safe_msg)
            except Exception:
                pass
            return
        else:
            # Успех перехвата (50%)! Бой завязывается, ставим кулдаун 3 минуты
            set_user_cooldown(attacker_uid, "hunt", 180, conn=conn)

    # 5. Бой!
    card_used = ex_row["card_used"] if ex_type == "radtown" else None
    target_knife = defender_row["equipped_knife"] if "equipped_knife" in defender_row.keys() else None
    stolen_loot = game_logic.roll_excursion_loot(ex_type, card_used, has_knife=target_knife)

    attacker_combat = {
        "name": attacker_row["first_name"] or "Охотник",
        "backpack": get_backpack_items(attacker_uid, conn=conn),
        "hp": attacker_row["hp"],
        "weapon_key": attacker_row["equipped_weapon"],
        "armor_key": attacker_row["equipped_armor"],
        "ammo_arrows": attacker_row["pocket_arrows"],
        "ammo_pistol": attacker_row["pocket_pistol_ammo"],
        "ammo_rifle": attacker_row["pocket_rifle_ammo"],
        "bandages": attacker_row["pocket_bandages"],
        "syringes": attacker_row["pocket_syringes"]
    }
    defender_combat = {
        "name": defender_row["first_name"] or "Лутер",
        "backpack": get_backpack_items(target_uid, conn=conn),
        "hp": defender_row["hp"],
        "weapon_key": defender_row["equipped_weapon"],
        "armor_key": defender_row["equipped_armor"],
        "ammo_arrows": defender_row["pocket_arrows"],
        "ammo_pistol": defender_row["pocket_pistol_ammo"],
        "ammo_rifle": defender_row["pocket_rifle_ammo"],
        "bandages": defender_row["pocket_bandages"],
        "syringes": defender_row["pocket_syringes"]
    }

    combat_res = game_logic.resolve_combat(attacker_combat, defender_combat, is_raid_def=False)
    winner = combat_res["winner"]
    log_text = "\n".join(combat_res["log"])
    att_fin = combat_res["attacker_final"]
    def_fin = combat_res["defender_final"]

    # Обновляем HP и патроны
    c.execute("""
    UPDATE players SET 
        hp = ?, pocket_arrows = ?, pocket_pistol_ammo = ?, pocket_rifle_ammo = ?, pocket_bandages = ?, pocket_syringes = ?
    WHERE user_id = ?
    """, (
        max(0, att_fin["hp"]) if winner == "attacker" else 100,
        att_fin.get("ammo_arrows", 0), att_fin["ammo_pistol"], att_fin["ammo_rifle"], att_fin["bandages"], att_fin["syringes"],
        attacker_uid
    ))

    c.execute("""
    UPDATE players SET 
        hp = ?, pocket_arrows = ?, pocket_pistol_ammo = ?, pocket_rifle_ammo = ?, pocket_bandages = ?, pocket_syringes = ?
    WHERE user_id = ?
    """, (
        max(0, def_fin["hp"]) if winner == "defender" else 100,
        def_fin.get("ammo_arrows", 0), def_fin["ammo_pistol"], def_fin["ammo_rifle"], def_fin["bandages"], def_fin["syringes"],
        target_uid
    ))

    set_user_cooldown(attacker_uid, "hunt", 10, conn=conn)

    place_name = "в зоне Радтауна" if ex_type == "radtown" else "на обочине Дороги"

    if winner == "attacker":
        # Охотник победил: забирает весь лут вылазки и трофеи с трупа погибшего лутера
        c.execute("UPDATE players SET pvp_kills = pvp_kills + 1 WHERE user_id = ?", (attacker_uid,))
        bp = get_excursion_backpack(target_uid, conn=conn)
        if not bp:
            bp = stolen_loot
        c.execute("DELETE FROM excursions WHERE user_id = ?", (target_uid,))
        loot_report = []
        for item_id, count in bp.items():
            add_backpack_item(attacker_uid, item_id, count, conn=conn)
            info = RES_NAMES.get(item_id, (item_id, ""))
            loot_report.append(f"• {info[0]}: <b>+{count}</b>")

        # Переносим трофеи с трупа погибшего лутера охотнику
        target_w = defender_row["equipped_weapon"]
        if target_w:
            add_storage_item(attacker_uid, target_w, 1, conn=conn)
            loot_report.append(f"🔫 <b>ТРОФЕЙ: Снят {config.WEAPONS.get(target_w, {}).get('name', 'Оружие')}!</b>")
        target_a = defender_row["equipped_armor"]
        if target_a and target_a != "naked":
            add_storage_item(attacker_uid, target_a, 1, conn=conn)
            loot_report.append(f"🛡 <b>ТРОФЕЙ: Снят {get_armor_info(target_a).get('name', 'Броня')}!</b>")
        target_pick = defender_row["equipped_pickaxe"] if "equipped_pickaxe" in defender_row.keys() else None
        if target_pick:
            add_storage_item(attacker_uid, target_pick, 1, conn=conn)
            loot_report.append(f"⛏ <b>ТРОФЕЙ: Отобрана {config.TOOLS.get(target_pick, {}).get('name', 'Кирка')}!</b>")
        if target_knife:
            add_storage_item(attacker_uid, target_knife, 1, conn=conn)
            knife_title = config.TOOLS.get(target_knife, {}).get("name", "Нож")
            loot_report.append(f"🗡 <b>ТРОФЕЙ: Отобран {knife_title}!</b>")

        # Переносим уцелевшие боеприпасы и аптечки погибшего
        rem_arr = def_fin.get("ammo_arrows", 0)
        if rem_arr > 0:
            add_backpack_item(attacker_uid, "ammo_arrows", rem_arr, conn=conn)
            loot_report.append(f"🏹 Стрелы: +{rem_arr} шт.")
        rem_p = def_fin.get("ammo_pistol", 0)
        if rem_p > 0:
            add_backpack_item(attacker_uid, "ammo_pistol", rem_p, conn=conn)
            loot_report.append(f"🔫 9мм патроны: +{rem_p} шт.")
        rem_r = def_fin.get("ammo_rifle", 0)
        if rem_r > 0:
            add_backpack_item(attacker_uid, "ammo_556", rem_r, conn=conn)
            loot_report.append(f"🎯 5.56 мм патроны: +{rem_r} шт.")
        rem_band = def_fin.get("bandages", 0)
        if rem_band > 0:
            add_backpack_item(attacker_uid, "bandage", rem_band, conn=conn)
            loot_report.append(f"🩹 Бинты: +{rem_band} шт.")
        rem_syr = def_fin.get("syringes", 0)
        if rem_syr > 0:
            add_backpack_item(attacker_uid, "syringe", rem_syr, conn=conn)
            loot_report.append(f"💉 Медшприцы: +{rem_syr} шт.")

        # Раздеваем погибшего лутера до голого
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
            pocket_syringes = 0
        WHERE user_id = ?
        """, (target_uid,))

        loot_str = "\n".join(loot_report) if loot_report else "<i>Пусто!</i>"
        conn.commit()
        conn.close()

        bot.answer_callback_query(call.id, f"🏆 Ты ликвидировал цель {place_name}!")
        res_text = (
            f"💥 <b>ЗАСАДА УСПЕШНА {place_name.upper()}!</b>\n\n"
            f"Охотник <b>{attacker_combat['name']}</b> подкараулил <b>{defender_combat['name']}</b> и ликвидировал его в перестрелке!\n\n"
            f"<b>Боевой лог схватки:</b>\n{log_text}\n\n"
            f"🏆 <b>ЗАХВАЧЕННЫЙ ХАБАР:</b>\n{loot_str}\n\n"
            f"<i>(Вся добыча с вылазки сгружена в сундук охотника!)</i>"
        )
        send_chat_msg(call.message.chat.id, res_text)

        try:
            knife_loss_note = f"\n⚠️ Твой {config.TOOLS.get(target_knife, {}).get('name', 'нож')} был отобран победителем!" if (ex_type == "road" and target_knife) else ""
            send_game_photo(target_uid, "death_rt", f"☠️ <b>ТЕБЯ УБИЛИ НА ВЫЛАЗКЕ В РАДТАУНЕ!</b>\n\nОхотник {attacker_combat['name']} устроил засаду {place_name} и ликвидировал тебя!\nВесь лут потерян.{knife_loss_note}\nТы очнулся на базе голым.")
        except Exception:
            pass
    else:
        # Лутер отбился от засады и уничтожил нападавшего!
        trophies = []
        trophies_dict = {}
        att_w = attacker_row["equipped_weapon"]
        if att_w:
            trophies_dict[att_w] = trophies_dict.get(att_w, 0) + 1
            trophies.append(f"🔫 {config.WEAPONS.get(att_w, {}).get('name', 'Оружие')}")
        att_a = attacker_row["equipped_armor"]
        if att_a and att_a != "naked":
            trophies_dict[att_a] = trophies_dict.get(att_a, 0) + 1
            trophies.append(f"🛡 {get_armor_info(att_a).get('name', 'Броня')}")
        att_pick = attacker_row["equipped_pickaxe"] if "equipped_pickaxe" in attacker_row.keys() else None
        if att_pick:
            trophies_dict[att_pick] = trophies_dict.get(att_pick, 0) + 1
            trophies.append(f"⛏ {config.TOOLS.get(att_pick, {}).get('name', 'Кирка')}")
        att_knife = attacker_row["equipped_knife"] if "equipped_knife" in attacker_row.keys() else None
        if att_knife:
            trophies_dict[att_knife] = trophies_dict.get(att_knife, 0) + 1
            trophies.append(f"🗡 {config.TOOLS.get(att_knife, {}).get('name', 'Нож')}")
        
        # Переносим уцелевшие боеприпасы и медикаменты нападавшего
        rem_arr = att_fin.get("ammo_arrows", 0)
        if rem_arr > 0:
            trophies_dict["ammo_arrows"] = trophies_dict.get("ammo_arrows", 0) + rem_arr
            trophies.append(f"🏹 Стрелы: +{rem_arr} шт.")
        rem_p = att_fin.get("ammo_pistol", 0)
        if rem_p > 0:
            trophies_dict["ammo_pistol"] = trophies_dict.get("ammo_pistol", 0) + rem_p
            trophies.append(f"🔫 9мм патроны: +{rem_p} шт.")
        rem_r = att_fin.get("ammo_rifle", 0)
        if rem_r > 0:
            trophies_dict["ammo_556"] = trophies_dict.get("ammo_556", 0) + rem_r
            trophies.append(f"🎯 5.56 мм патроны: +{rem_r} шт.")
        rem_band = att_fin.get("bandages", 0)
        if rem_band > 0:
            trophies_dict["bandage"] = trophies_dict.get("bandage", 0) + rem_band
            trophies.append(f"🩹 Бинты: +{rem_band} шт.")
        rem_syr = att_fin.get("syringes", 0)
        if rem_syr > 0:
            trophies_dict["syringe"] = trophies_dict.get("syringe", 0) + rem_syr
            trophies.append(f"💉 Медшприцы: +{rem_syr} шт.")

        # Складываем трофеи охотника в рюкзак вылазки лутера (не на базу!)
        add_excursion_backpack_items(target_uid, trophies_dict, conn=conn)

        # Раздеваем погибшего нападавшего до голого
        c.execute("UPDATE players SET pvp_kills = pvp_kills + 1 WHERE user_id = ?", (target_uid,))
        c.execute("""
        UPDATE players SET 
            equipped_weapon = NULL,
            equipped_armor = 'naked',
            equipped_pickaxe = NULL,
            equipped_knife = NULL,
            pocket_arrows = 0,
            pocket_pistol_ammo = 0,
            pocket_rifle_ammo = 0,
            pocket_bandages = 0,
            pocket_syringes = 0
        WHERE user_id = ?
        """, (attacker_uid,))

        set_user_cooldown(target_uid, "hunt_shield", 20, conn=conn)
        conn.commit()
        conn.close()

        trophies_str = "\n".join([f"• {t}" for t in trophies]) if trophies else "<i>(Нападавший был голым с кулаками)</i>"
        bot.answer_callback_query(call.id, "💀 Засада провалилась! Ты погиб и потерял снаряжение.")
        res_text = (
            f"🛡 <b>ЗАСАДА ПРОВАЛИЛАСЬ {place_name.upper()}!</b>\n\n"
            f"Охотник <b>{attacker_combat['name']}</b> напал на <b>{defender_combat['name']}</b> {place_name}, но защитник оказался начеку и уложил нападавшего!\n\n"
            f"<b>Боевой лог схватки:</b>\n{log_text}\n\n"
            f"💀 Охотник уничтожен и полностью облутан! Защитник забрал его сет в свой походный рюкзак и продолжает лутать (осталось {def_fin['hp']} HP)."
        )
        send_chat_msg(call.message.chat.id, res_text)

        try:
            bot.send_message(
                target_uid,
                f"🛡 <b>ТЫ ОТБИЛ ЗАСАДУ И ПОЛНОСТЬЮ ОБЛУТАЛ ВРАГА!</b>\n\n"
                f"Охотник {attacker_combat['name']} напал на тебя {place_name}, но ты застрелил его!\n\n"
                f"🎒 <b>ТРОФЕИ С ТРУПА ВРАГА СЛОЖЕНЫ В ТВОЙ ПОХОДНЫЙ РЮКЗАК:</b>\n{trophies_str}\n\n"
                f"<b>Внимание:</b> трофеи лежат у тебя в рюкзаке! Дождись окончания вылазки для эвакуации на базу (осталось {def_fin['hp']} HP).\n"
                f"<i>Опасайся новых перехватов — если тебя убьют до эвакуации, победитель заберёт весь накопленный хабар!</i>"
            )
        except Exception:
            pass

@bot.message_handler(commands=['hunt', 'find'])
def cmd_hunt(message):
    thread_id = getattr(message, 'message_thread_id', None)
    if message.chat.type != "private" and not is_chat_authorized(message.chat.id):
        safe_reply(message, "🔒 Чат не активирован. Введите /activate_game <пароль>")
        return
    execute_hunt(message.from_user.id, message.chat.id, thread_id=thread_id)

# ----------------- СИСТЕМА РЕЙДОВ БАЗ (1 на 1) -----------------

def transfer_half_storage(victim_id, looter_id, conn):
    """Списывает ровно 50% всех ресурсов и предметов с базы жертвы рейдеру."""
    c = conn.cursor()
    c.execute("SELECT item_id, count FROM storage WHERE user_id = ? AND count > 0", (victim_id,))
    rows = c.fetchall()
    loot_report = []
    for r in rows:
        item_id = r["item_id"]
        count = r["count"]
        stolen = max(1, count // 2) if count > 1 else (1 if random.random() < 0.5 else 0)
        if stolen > 0:
            c.execute("UPDATE storage SET count = count - ? WHERE user_id = ? AND item_id = ?", (stolen, victim_id, item_id))
            c.execute("""
            INSERT INTO storage (user_id, item_id, count) VALUES (?, ?, ?)
            ON CONFLICT(user_id, item_id) DO UPDATE SET count = count + ?
            """, (looter_id, item_id, stolen, stolen))
            name_info = RES_NAMES.get(item_id, (item_id, ""))
            loot_report.append(f"• {name_info[0]}: <b>+{stolen}</b>")
    return "\n".join(loot_report) if loot_report else "<i>На складе было пусто!</i>"

def get_farm_scout_chance(elapsed_seconds):
    """
    Расчёт вероятности обнаружить базу во время фарма:
    Старт (0 сек) ➔ 10%
    15 минут (900 сек) ➔ 15%
    30 минут (1800 сек) ➔ 25%
    45 минут (2700 сек) ➔ 40%
    60 минут (3600 сек) ➔ 50%
    """
    if elapsed_seconds >= 3600:
        return 0.50
    elif elapsed_seconds >= 2700:
        return 0.40
    elif elapsed_seconds >= 1800:
        return 0.25
    elif elapsed_seconds >= 900:
        return 0.15
    return 0.10

def roll_farm_base_scouting(scout_id, elapsed_seconds, conn=None):
    """
    Разведка баз во время фарма (до 1 часа).
    Шанс: старт = 10%, 15м = 15%, 30м = 25%, 45м = 40%, 60м = 50%.
    Возвращает dict с результатом разведки и атмосферным описанием.
    """
    close_conn = False
    if conn is None:
        conn = database.get_connection()
        close_conn = True

    c = conn.cursor()
    chance = get_farm_scout_chance(elapsed_seconds)
    now = time.time()

    if chance <= 0:
        res = {
            "found": False,
            "reason": "short",
            "msg": "⏱ <i>Ты фармил меньше 15 минут — не успел отойти далеко от дома, поэтому чужих баз на пути не встретилось. (Шанс разведки баз открывается от 15 минут фарма).</i>"
        }
        if close_conn:
            conn.close()
        return res

    roll = random.random()
    if roll >= chance:
        res = {
            "found": False,
            "reason": "missed",
            "msg": f"👀 <i>Во время этой вылазки баз других выживших заметить не удалось (шанс был {int(chance*100)}%): вокруг был только глухой лес и скалы. В следующий раз повезёт!</i>"
        }
        if close_conn:
            conn.close()
        return res

    event = roll_farm_base_scouting_event(scout_id, conn=conn)
    if not event:
        res = {
            "found": False,
            "reason": "alone",
            "msg": "👀 <i>Ты обошёл всю округу, но остров пуст — других жителей на сервере пока нет!</i>"
        }
        if close_conn:
            conn.close()
        return res

    if close_conn:
        conn.close()
    return event

def roll_farm_base_scouting_event(scout_id, conn=None):
    """
    Событие обнаружения базы на острове во время фарма.
    Выбирает цель среди других игроков, вносит в scouted_bases и возвращает результат.
    """
    close_conn = False
    if conn is None:
        conn = database.get_connection()
        close_conn = True

    c = conn.cursor()
    c.execute("SELECT user_id, first_name, username, base_tier FROM players WHERE user_id != ?", (scout_id,))
    others = c.fetchall()
    if not others:
        if close_conn:
            conn.close()
        return None

    target = random.choice(others)
    target_id = target["user_id"]
    t_name = target["first_name"] or target["username"] or f"Игрок {target_id}"
    t_tier = target["base_tier"] or "wood"
    tier_name = config.BASE_TIERS.get(t_tier, {}).get("name", t_tier)

    c.execute("SELECT * FROM scouted_bases WHERE scout_id = ? AND target_id = ?", (scout_id, target_id))
    existing = c.fetchone()
    now = time.time()

    if not existing:
        c.execute("""
        INSERT INTO scouted_bases (scout_id, target_id, discovered_at, last_scouted_at)
        VALUES (?, ?, ?, ?)
        """, (scout_id, target_id, now, now))
        conn.commit()

        stories = [
            (
                f"🔭 <b>РАЗВЕДКА ОСТРОВА: ОБНАРУЖЕНА НОВАЯ БАЗА!</b>\n\n"
                f"Бродя по густому лесу с киркой, ты заприметил замаскированную хату среди скал. "
                f"Тихонько подкрался под стены и присел в кустах... "
                f"Изнутри раздался смачный пердёж и звук перекладывания лута по деревянным ящикам — сто процентов, это <b>{t_name}</b> обустраивает своё логово!\n"
                f"Ты внимательно осмотрел постройку: стены обшиты в <b>{tier_name}</b>.\n"
                f"<i>«Ага, голубчик... Я точно буду тебя рейдить!»</i> — довольно ухмыльнулся ты, нанёс точные координаты на карту и тихо растворился в тумане.\n\n"
                f"📍 <i>База внесена в твой штаб рейдов (/raid)!</i>"
            ),
            (
                f"🔭 <b>РАЗВЕДКА ОСТРОВА: ОБНАРУЖЕНА НОВАЯ БАЗА!</b>\n\n"
                f"Долбя каменную жилу, ты услышал приглушённые маты и топот неподалёку. "
                f"Пригнувшись, ты обошёл холм и увидел укреплённую постройку. "
                f"Подкрался под карниз и затаил дыхание: <b>{t_name}</b> яростно ворчал на дымящие печки и громко вздыхал, пересчитывая запасы серы.\n"
                f"Быстрый осмотр обшивки: стены прокачаны в <b>{tier_name}</b>.\n"
                f"Ты с усмешкой черканул пометку в блокнот: <i>«Жди в гости со взрывчаткой, сосед!»</i>\n\n"
                f"📍 <i>База внесена в твой штаб рейдов (/raid)!</i>"
            ),
            (
                f"🔭 <b>РАЗВЕДКА ОСТРОВА: ОБНАРУЖЕНА НОВАЯ БАЗА!</b>\n\n"
                f"На обратном пути с фарма ты наткнулся на свежие следы обуви в грязи и вышел к скрытой базе. "
                f"Подкрался вплотную к дверному проёму. Внутри кто-то звучно зевнул, смачно сплюнул и звякнул замком кодового замка — это без сомнений <b>{t_name}</b>!\n"
                f"Оценив материал стен (<b>{tier_name}</b>), ты на цыпочках отступил в кусты, потирая руки перед будущим штурмом.\n\n"
                f"📍 <i>База внесена в твой штаб рейдов (/raid)!</i>"
            ),
            (
                f"🔭 <b>РАЗВЕДКА ОСТРОВА: ОБНАРУЖЕНА НОВАЯ БАЗА!</b>\n\n"
                f"Пробираясь сквозь чащу, ты чуть не наткнулся на глухую стену постройки. "
                f"Прижавшись ухом к обшивке, ты услышал бормотание: <b>{t_name}</b> вслух пересчитывает ракеты и патроны в глубине хаты.\n"
                f"Стены базы прокачаны в <b>{tier_name}</b>. Отличная наводка для сочного рейда!\n\n"
                f"📍 <i>База внесена в твой штаб рейдов (/raid)!</i>"
            )
        ]
        res = {
            "found": True,
            "is_new": True,
            "target_id": target_id,
            "target_name": t_name,
            "target_tier": tier_name,
            "msg": random.choice(stories)
        }
    else:
        c.execute("UPDATE scouted_bases SET last_scouted_at = ? WHERE scout_id = ? AND target_id = ?", (now, scout_id, target_id))
        conn.commit()

        re_stories = [
            (
                f"🔭 <b>ПОВТОРНАЯ РАЗВЕДКА: ЗНАКОМАЯ ХАТА!</b>\n\n"
                f"Бродя по холмам, ты снова наткнулся на постройку. "
                f"Пригляделся, прислушался к знакомому сопению и пердежу из-за стен — да это же снова база <b>{t_name}</b>, которую ты уже осматривал ранее!\n"
                f"Ты освежил данные разведки: стены всё так же в <b>{tier_name}</b>.\n"
                f"Ты усмехнулся, убедился в координатах и пошёл дальше своей дорогой.\n\n"
                f"📍 <i>База уже есть в твоём штабе рейдов (/raid).</i>"
            ),
            (
                f"🔭 <b>ПОВТОРНАЯ РАЗВЕДКА: ЗНАКОМАЯ ХАТА!</b>\n\n"
                f"На выходе из леса ты наткнулся на знакомый частокол. "
                f"Подкрался, прислушался к бормотанию у верстака — ну точно, это снова хата <b>{t_name}</b>! Ты её уже давно занёс на свою карту.\n"
                f"Заодно проверил состояние стен: актуальная обшивка — <b>{tier_name}</b>. Данные подтверждены!\n\n"
                f"📍 <i>База уже есть в твоём штабе рейдов (/raid).</i>"
            )
        ]
        res = {
            "found": True,
            "is_new": False,
            "target_id": target_id,
            "target_name": t_name,
            "target_tier": tier_name,
            "msg": random.choice(re_stories)
        }

    if close_conn:
        conn.close()
    return res

def calculate_optimal_raid_mix(c4, rockets, satchels, molotovs, wall_hp, is_wood=False):
    """
    Рассчитывает оптимальный набор взрывчатки со склада для сноса стены:
    1 C4 = 250 HP
    1 Rocket = 135 HP
    1 Satchel = 38 HP
    1 Molotov = 84 HP (только по дереву)
    Возвращает (dict_used, total_dmg_used) или (None, total_available_dmg)
    """
    avail_molotovs = molotovs if is_wood else 0
    total_dmg = (c4 * 250) + (rockets * 135) + (satchels * 38) + (avail_molotovs * 84)
    if total_dmg < wall_hp:
        return None, total_dmg

    # Если деревянная хата и хватает чисто молотовых (3 шт = 252 HP)
    if is_wood and avail_molotovs >= 3:
        return {"molotov": 3}, 252

    rem_hp = wall_hp
    used = {}
    
    # 1. C4 (250 HP)
    take_c4 = min(c4, math.ceil(rem_hp / 250))
    if take_c4 * 250 >= rem_hp:
        return {"c4": take_c4}, take_c4 * 250
    if take_c4 > 0:
        used["c4"] = take_c4
        rem_hp -= take_c4 * 250
        
    # 2. Ракеты (135 HP)
    take_r = min(rockets, math.ceil(rem_hp / 135))
    if take_r * 135 >= rem_hp:
        used["rocket"] = take_r
        rem_hp -= take_r * 135
        return used, wall_hp - rem_hp
    if take_r > 0:
        used["rocket"] = take_r
        rem_hp -= take_r * 135

    # 3. Сачели (38 HP)
    take_s = min(satchels, math.ceil(rem_hp / 38))
    if take_s * 38 >= rem_hp:
        used["satchel"] = take_s
        rem_hp -= take_s * 38
        return used, wall_hp - rem_hp
    if take_s > 0:
        used["satchel"] = take_s
        rem_hp -= take_s * 38

    # 4. Молотовы (84 HP, если дерево)
    if is_wood and avail_molotovs > 0:
        take_m = min(avail_molotovs, math.ceil(rem_hp / 84))
        used["molotov"] = take_m
        rem_hp -= take_m * 84

    return used, wall_hp - rem_hp

def show_raid_menu(uid, chat_id, message_id=None, is_edit=False, thread_id=None):
    now = time.time()
    targets = database.get_scouted_bases(uid)

    if not targets:
        text = (
            "🗺 <b>ШТАБ РАЗВЕДКИ И РЕЙДОВ: КАРТА ПУСТА</b>\n\n"
            "👀 <i>Ты ещё не разведал ни одной базы других выживших на острове!</i>\n\n"
            "🌲 <b>Как находить чужие базы:</b>\n"
            "Отправляйся в поле на <b>⛏ Фарм ресурсов</b> (до 1 часа). Бродя по окрестностям с киркой, ты с шансом можешь выследить скрытую хату врага:\n"
            "• На старте фарма ➔ <b>10%</b> шанс обнаружить базу сразу при выходе\n"
            "• 15 минут фарма ➔ <b>15%</b> шанс обнаружить базу\n"
            "• 30 минут фарма ➔ <b>25%</b> шанс обнаружить базу\n"
            "• 45 минут фарма ➔ <b>40%</b> шанс обнаружить базу\n"
            "• 60 минут (1 час) ➔ <b>50%</b> шанс обнаружить базу\n\n"
            "<i>Чем дольше бродишь вдали от дома, тем выше шанс выследить чужую хату и нанести её координаты на карту рейдов!</i>"
        )
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton("⛏ Отправиться на фарм и разведку", callback_data="go_farm"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
    else:
        text = (
            "💣 <b>ШТАБ РАЗВЕДКИ И РЕЙДОВ БАЗ</b>\n\n"
            f"Здесь отображаются разведанные тобой базы острова (разведано: <b>{len(targets)}</b>).\n"
            "Выбери цель для разведки прочности стен и закладки взрывчатки:\n\n"
            "💥 <b>Прочность стен и базовые нормативы взрывчатки:</b>\n"
            "• Деревянная хата (250 HP) ➔ 3x Молотова / 2x Ракеты / 1x С4\n"
            "• Каменная база (500 HP) ➔ 14x Сачелей / 4x Ракеты / 2x С4\n"
            "• Железная база (1000 HP) ➔ 27x Сачелей / 8x Ракет / 4x С4\n"
            "• МВК-бункер (2000 HP) ➔ 53x Сачелей / 15x Ракет / 8x С4\n"
            "<i>💡 Можно использовать комбинированный урон разной взрывчатки со склада!</i>\n\n"
            "<i>При успешном рейде ты выносишь ровно 50% всех запасов сундука жертвы!</i>"
        )
        markup = types.InlineKeyboardMarkup(row_width=1)
        for t in targets:
            t_name = t["first_name"] or t["username"] or f"Игрок {t['user_id']}"
            t_tier = t["base_tier"] or "wood"
            tier_name = config.BASE_TIERS.get(t_tier, {}).get("name", t_tier)
            shield_active = t["shield_until"] > now
            status_icon = "🛡 Под щитом" if shield_active else "🟢 Открыта"
            btn_text = f"🏰 {t_name} — {tier_name} ({status_icon})"
            markup.add(types.InlineKeyboardButton(btn_text, callback_data=f"raid_tgt_{t['user_id']}"))

        markup.add(
            types.InlineKeyboardButton("⛏ Искать ещё базы (Фарм)", callback_data="go_farm"),
            types.InlineKeyboardButton("🔨 Скрафтить взрывчатку", callback_data="menu_craft"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )

    if is_edit and message_id:
        try:
            bot.edit_message_text(text, chat_id, message_id, reply_markup=markup)
        except Exception:
            send_chat_msg(chat_id, text, reply_markup=markup, thread_id=thread_id)
    else:
        send_chat_msg(chat_id, text, reply_markup=markup, thread_id=thread_id)

def show_raid_target_card(uid, target_uid, chat_id, message_id=None, is_edit=False, thread_id=None):
    if not database.is_base_scouted(uid, target_uid):
        msg = (
            "❌ <b>Координаты этой базы тебе неизвестны!</b>\n\n"
            "Отправляйся на фарм ресурсов, чтобы выследить чужие постройки на острове."
        )
        markup = types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("🔙 К списку баз", callback_data="menu_raid"))
        if is_edit and message_id:
            try:
                bot.edit_message_text(msg, chat_id, message_id, reply_markup=markup, parse_mode="HTML")
            except Exception:
                send_chat_msg(chat_id, msg, reply_markup=markup, thread_id=thread_id)
        else:
            send_chat_msg(chat_id, msg, reply_markup=markup, thread_id=thread_id)
        return

    now = time.time()
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM players WHERE user_id = ?", (target_uid,))
    target = c.fetchone()
    
    # Проверка, нет ли уже активного рейда на эту базу
    c.execute("SELECT raid_id, finish_time FROM active_raids WHERE defender_id = ? AND is_resolved = 0", (target_uid,))
    active_raid = c.fetchone()
    conn.close()

    if not target:
        msg = "❌ База этой цели не найдена!"
        markup = types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("🔙 Список баз", callback_data="menu_raid"))
        if is_edit and message_id:
            bot.edit_message_text(msg, chat_id, message_id, reply_markup=markup)
        else:
            send_chat_msg(chat_id, msg, reply_markup=markup, thread_id=thread_id)
        return

    t_name = target["first_name"] or target["username"] or f"Игрок {target_uid}"
    t_tier = target["base_tier"] or "wood"
    tier_info = config.BASE_TIERS.get(t_tier, config.BASE_TIERS["wood"])
    wall_hp = tier_info.get("hp", 2000)
    is_wood = (t_tier == "wood")

    have_c4 = get_storage_item(uid, "c4")
    have_rockets = get_storage_item(uid, "rocket")
    have_satchels = get_storage_item(uid, "satchel")
    have_molotovs = get_storage_item(uid, "molotov") if is_wood else 0

    optimal_mix, total_dmg = calculate_optimal_raid_mix(have_c4, have_rockets, have_satchels, have_molotovs, wall_hp, is_wood=is_wood)
    shield_left = max(0, int(target["shield_until"] - now))
    
    markup = types.InlineKeyboardMarkup(row_width=1)

    if active_raid:
        left_r = max(0, int(active_raid["finish_time"] - now))
        text = (
            f"🏰 <b>БАЗА: {t_name} ({tier_info['name']})</b>\n\n"
            f"⚠️ <b>ЭТУ БАЗУ ПРЯМО СЕЙЧАС УЖЕ ШТУРМУЮТ!</b>\n"
            f"Штурм в самом разгаре (до исхода: {left_r} сек.). Вмешательство третьих лиц запрещено правилами честного боя (1 на 1)!"
        )
        markup.add(types.InlineKeyboardButton("🔙 К списку баз", callback_data="menu_raid"))
    elif shield_left > 0:
        h = shield_left // 3600
        m = (shield_left % 3600) // 60
        text = (
            f"🏰 <b>БАЗА: {t_name} ({tier_info['name']})</b>\n\n"
            f"🛡 <b>БАЗА ПОД ЗАЩИТНЫМ ЩИТОМ!</b>\n"
            f"Недавно база пережила штурм. Хозяин заделывает пробоины в стенах.\n"
            f"Рейд невозможен ещё <b>{h} ч. {m} мин.</b> (или пока хозяин не починит стены в /base)."
        )
        markup.add(types.InlineKeyboardButton("🔙 К списку баз", callback_data="menu_raid"))
    else:
        stock_lines = []
        if have_c4 > 0:
            stock_lines.append(f"• 💥 С4: <b>{have_c4} шт.</b> (+{have_c4 * 250} HP)")
        if have_rockets > 0:
            stock_lines.append(f"• 🚀 Ракеты: <b>{have_rockets} шт.</b> (+{have_rockets * 135} HP)")
        if have_satchels > 0:
            stock_lines.append(f"• 💣 Сачели: <b>{have_satchels} шт.</b> (+{have_satchels * 38} HP)")
        if is_wood and have_molotovs > 0:
            stock_lines.append(f"• 🔥 Молотовы: <b>{have_molotovs} шт.</b> (+{have_molotovs * 84} HP)")
        stock_text = "\n".join(stock_lines) if stock_lines else "<i>У тебя в сундуке нет взрывчатки!</i>"

        if optimal_mix is None:
            missing_hp = wall_hp - total_dmg
            text = (
                f"🎯 <b>ПЛАН ШТУРМА БАЗЫ: {t_name}</b>\n\n"
                f"🧱 Тип постройки: <b>{tier_info['name']}</b>\n"
                f"❤️ Прочность стен: <b>{wall_hp} HP</b>\n\n"
                f"📦 <b>Твоя взрывчатка на складе:</b>\n"
                f"{stock_text}\n"
                f"📊 Твой потенциал: <b>{total_dmg} / {wall_hp} HP</b>\n"
                f"❌ <b>Не хватает: {missing_hp} HP урона!</b>\n\n"
                f"⏱ <b>Время штурма: 3 минуты</b>\n"
                f"После подрыва фитиля в общий чат и хозяину базы завоет сирена тревоги. Если хозяин не выйдет дефать базу — стена рухнет оффлайн, и ты заберёшь 50% всего хабара!"
            )
            markup.add(types.InlineKeyboardButton("🔨 Скрафтить взрывчатку", callback_data="menu_craft"))
        else:
            used_dmg = sum(optimal_mix[k] * config.EXPLOSIVE_DAMAGE[k] for k in optimal_mix)
            mix_desc = ", ".join([f"{c}x {config.EXPLOSIVES.get(k, {}).get('name', k)}" for k, c in optimal_mix.items()])
            text = (
                f"🎯 <b>ПЛАН ШТУРМА БАЗЫ: {t_name}</b>\n\n"
                f"🧱 Тип постройки: <b>{tier_info['name']}</b>\n"
                f"❤️ Прочность стен: <b>{wall_hp} HP</b>\n\n"
                f"📦 <b>Твоя взрывчатка на складе:</b>\n"
                f"{stock_text}\n"
                f"📊 Твой потенциал: <b>{total_dmg} HP</b>\n"
                f"🟢 <b>ГОТОВ К ШТУРМУ! ХВАТАЕТ ДЛЯ ПРОБИТИЯ!</b>\n"
                f"🧨 К списанию со склада: <b>{mix_desc}</b> ({used_dmg} HP)\n\n"
                f"⏱ <b>Время штурма: 3 минуты</b>\n"
                f"После подрыва фитиля в общий чат и хозяину базы завоет сирена тревоги. Если хозяин не выйдет дефать базу — стена рухнет оффлайн, и ты заберёшь 50% всего хабара!"
            )
            # Основная кнопка (оптимальный комбо-удар)
            markup.add(types.InlineKeyboardButton(f"💥 ПОДОЖЧЬ ФИТИЛЬ ({mix_desc})!", callback_data=f"do_raid_{target_uid}_opt"))

            # Проверяем чистые альтернативные варианты одного типа
            pure_r = math.ceil(wall_hp / 135)
            pure_c = math.ceil(wall_hp / 250)
            pure_s = math.ceil(wall_hp / 38)
            pure_m = math.ceil(wall_hp / 84) if is_wood else None

            if have_rockets >= pure_r and optimal_mix != {"rocket": pure_r}:
                markup.add(types.InlineKeyboardButton(f"🚀 Использовать только Ракеты ({pure_r}x)", callback_data=f"do_raid_{target_uid}_rocket"))

            if have_c4 >= pure_c and optimal_mix != {"c4": pure_c}:
                markup.add(types.InlineKeyboardButton(f"💥 Использовать только С4 ({pure_c}x)", callback_data=f"do_raid_{target_uid}_c4"))

            if have_satchels >= pure_s and optimal_mix != {"satchel": pure_s}:
                markup.add(types.InlineKeyboardButton(f"💣 Использовать только Сачели ({pure_s}x)", callback_data=f"do_raid_{target_uid}_satchel"))

            if is_wood and have_molotovs >= pure_m and optimal_mix != {"molotov": pure_m}:
                markup.add(types.InlineKeyboardButton(f"🔥 Использовать только Молотовы ({pure_m}x)", callback_data=f"do_raid_{target_uid}_molotov"))

        markup.add(
            types.InlineKeyboardButton("🔄 Обновить склад", callback_data=f"raid_tgt_{target_uid}"),
            types.InlineKeyboardButton("🔙 К списку баз", callback_data="menu_raid")
        )

    if is_edit and message_id:
        try:
            bot.edit_message_text(text, chat_id, message_id, reply_markup=markup)
        except Exception:
            send_chat_msg(chat_id, text, reply_markup=markup, thread_id=thread_id)
    else:
        send_chat_msg(chat_id, text, reply_markup=markup, thread_id=thread_id)

def start_raid(uid, target_uid, chat_id, message_id=None, thread_id=None, raid_mode="opt"):
    now = time.time()
    conn = database.get_connection()
    c = conn.cursor()

    # 0. Проверяем, разведана ли база
    if not database.is_base_scouted(uid, target_uid):
        conn.close()
        send_chat_msg(chat_id, "❌ Ты не можешь начать рейд: координаты этой базы тебе неизвестны! Разведай её во время фарма.", thread_id=thread_id)
        return
    
    # 1. Проверяем, не на вылазке ли сам рейдер
    c.execute("SELECT excursion_type FROM excursions WHERE user_id = ?", (uid,))
    if c.fetchone():
        conn.close()
        send_chat_msg(chat_id, "❌ Ты сам находишься на вылазке/фарме! Нельзя рейдить, пока не вернёшься на базу.", thread_id=thread_id)
        return

    # 2. Проверяем цель
    c.execute("SELECT * FROM players WHERE user_id = ?", (target_uid,))
    target = c.fetchone()
    if not target:
        conn.close()
        send_chat_msg(chat_id, "❌ База цели не найдена!", thread_id=thread_id)
        return

    if target["shield_until"] > now:
        conn.close()
        send_chat_msg(chat_id, "🛡 База цели находится под защитным щитом!", thread_id=thread_id)
        return

    # 3. Проверяем нет ли активного рейда
    c.execute("SELECT raid_id FROM active_raids WHERE defender_id = ? AND is_resolved = 0", (target_uid,))
    if c.fetchone():
        conn.close()
        send_chat_msg(chat_id, "⚠️ Эту базу прямо сейчас уже штурмуют!", thread_id=thread_id)
        return

    # 4. Проверяем взрывчатку
    t_tier = target["base_tier"] or "wood"
    tier_info = config.BASE_TIERS.get(t_tier, config.BASE_TIERS["wood"])
    wall_hp = tier_info.get("hp", 2000)
    is_wood = (t_tier == "wood")

    have_c4 = get_storage_item(uid, "c4", conn=conn)
    have_rockets = get_storage_item(uid, "rocket", conn=conn)
    have_satchels = get_storage_item(uid, "satchel", conn=conn)
    have_molotovs = get_storage_item(uid, "molotov", conn=conn) if is_wood else 0

    if raid_mode == "c4":
        need = math.ceil(wall_hp / 250)
        mix = {"c4": need}
    elif raid_mode == "rocket":
        need = math.ceil(wall_hp / 135)
        mix = {"rocket": need}
    elif raid_mode == "satchel":
        need = math.ceil(wall_hp / 38)
        mix = {"satchel": need}
    elif raid_mode == "molotov" and is_wood:
        need = math.ceil(wall_hp / 84)
        mix = {"molotov": need}
    else:
        mix, _ = calculate_optimal_raid_mix(have_c4, have_rockets, have_satchels, have_molotovs, wall_hp, is_wood=is_wood)

    if not mix:
        conn.close()
        send_chat_msg(chat_id, f"❌ Недостаточно взрывчатки для пробития {tier_info['name']} ({wall_hp} HP)!", thread_id=thread_id)
        return

    # Проверяем фактическое наличие каждого предмета
    for exp_k, exp_c in mix.items():
        cur_c = get_storage_item(uid, exp_k, conn=conn)
        if cur_c < exp_c:
            conn.close()
            item_name = config.EXPLOSIVES.get(exp_k, {}).get("name", exp_k)
            send_chat_msg(chat_id, f"❌ Недостаточно {item_name}! Требуется {exp_c} шт., а у тебя {cur_c} шт.", thread_id=thread_id)
            return

    # Списываем взрывчатку со склада
    for exp_k, exp_c in mix.items():
        c.execute("UPDATE storage SET count = count - ? WHERE user_id = ? AND item_id = ?", (exp_c, uid, exp_k))
    
    exp_desc = ", ".join([f"{exp_c}x {config.EXPLOSIVES.get(exp_k, {}).get('name', exp_k)}" for exp_k, exp_c in mix.items()])
    total_exp_count = sum(mix.values())

    # Создаём активный рейд (3 минуты = 180 сек)
    finish_time = now + 180
    c.execute("""
    INSERT INTO active_raids (attacker_id, defender_id, explosive_item, explosive_count, start_time, finish_time, chat_id, is_resolved)
    VALUES (?, ?, ?, ?, ?, ?, ?, 0)
    """, (uid, target_uid, exp_desc, total_exp_count, now, finish_time, chat_id))
    raid_id = c.lastrowid
    conn.commit()

    c.execute("SELECT first_name, username FROM players WHERE user_id = ?", (uid,))
    att_p = c.fetchone()
    att_name = att_p["first_name"] or att_p["username"] or f"Рейдер {uid}"
    target_name = target["first_name"] or target["username"] or f"Игрок {target_uid}"
    conn.close()

    # Оповещение рейдеру
    ack_text = (
        f"🧨 <b>ФИТИЛЬ ПОДОЖЖЁН! ТЫ НАЧАЛ РЕЙД БАЗЫ: {target_name}!</b>\n\n"
        f"🧱 Тип стен: <b>{tier_info['name']} ({wall_hp} HP)</b>\n"
        f"💥 Списано со склада: <b>{exp_desc}</b>\n"
        f"⏳ Стена рухнет через <b>3 минуты</b>!\n\n"
        f"<i>Если хозяин спит и не нажмёт кнопку защиты — ты автоматически вынесешь 50% его сундука!</i>"
    )
    send_chat_msg(chat_id, ack_text, thread_id=thread_id)

    # 🚨 Сирена в общий чат и уведомление защитнику
    siren_text = (
        f"🚨 <b>ТРЕВОГА! ИДЁТ РЕЙД БАЗЫ!</b> 🚨\n\n"
        f"🧨 Рейдер <b>{att_name}</b> заложил взрывчатку ({exp_desc}) под стены базы <b>{target_name}</b> ({tier_info['name']})!\n\n"
        f"💥 <b>Стена рухнет через 3 минуты!</b>\n"
        f"<i>Успеет ли хозяин проснуться, выйти на защиту базы и встретить рейдера со стволом?</i>"
    )
    siren_markup = types.InlineKeyboardMarkup(row_width=1)
    siren_markup.add(
        types.InlineKeyboardButton("🛡 Выйти на защиту (Дефать базу!)", callback_data=f"def_raid_{raid_id}")
    )
    
    # Отправляем в чат рейда (если это группа)
    if chat_id < 0:
        send_chat_msg(chat_id, siren_text, reply_markup=siren_markup, thread_id=thread_id)

    # Личное экстренное сообщение хозяину базы
    try:
        def_pm = (
            f"🚨 <b>ВНИМАНИЕ! ТВОЮ БАЗУ РЕЙДЯТ!</b> 🚨\n\n"
            f"Рейдер <b>{att_name}</b> заложил взрывчатку у твоих стен ({tier_info['name']})!\n"
            f"💥 До взрыва стены осталось <b>3 минуты</b>.\n\n"
            f"Выходи на защиту базы и вступай в честный бой с рейдером! Если победишь — спасёшь ресурсы, а вся его взрывчатка сгорит!\n"
            f"<i>Если не нажмёшь защиту — рейд завершится оффлайн со взломом 50% твоего склада!</i>"
        )
        bot.send_message(target_uid, def_pm, reply_markup=siren_markup)
    except Exception:
        pass

def handle_raid_defense(uid, raid_id, call):
    now = time.time()
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM active_raids WHERE raid_id = ?", (raid_id,))
    raid = c.fetchone()
    
    if not raid:
        conn.close()
        bot.answer_callback_query(call.id, "❌ Рейд не найден!", show_alert=True)
        return
        
    if raid["is_resolved"]:
        conn.close()
        bot.answer_callback_query(call.id, "⚠️ Этот рейд уже завершён!", show_alert=True)
        return
        
    if uid != raid["defender_id"]:
        conn.close()
        bot.answer_callback_query(call.id, "❌ Это не твоя база! Только хозяин базы может выйти на защиту.", show_alert=True)
        return

    # Защитник вышел на деф! Помечаем рейд как завершённый
    c.execute("UPDATE active_raids SET is_resolved = 1, defender_defended = 1 WHERE raid_id = ?", (raid_id,))
    conn.commit()

    attacker_id = raid["attacker_id"]
    defender_id = raid["defender_id"]

    c.execute("SELECT * FROM players WHERE user_id = ?", (attacker_id,))
    attacker_row = c.fetchone()
    c.execute("SELECT * FROM players WHERE user_id = ?", (defender_id,))
    defender_row = c.fetchone()

    if not attacker_row or not defender_row:
        conn.close()
        return

    attacker_combat = {
        "name": attacker_row["first_name"] or "Рейдер",
        "backpack": get_backpack_items(attacker_id, conn=conn),
        "hp": attacker_row["hp"],
        "weapon_key": attacker_row["equipped_weapon"],
        "armor_key": attacker_row["equipped_armor"],
        "ammo_arrows": attacker_row["pocket_arrows"] if "pocket_arrows" in attacker_row.keys() else 0,
        "ammo_pistol": attacker_row["pocket_pistol_ammo"],
        "ammo_rifle": attacker_row["pocket_rifle_ammo"],
        "bandages": attacker_row["pocket_bandages"],
        "syringes": attacker_row["pocket_syringes"]
    }
    defender_combat = {
        "name": defender_row["first_name"] or "Хозяин базы",
        "backpack": get_backpack_items(defender_id, conn=conn),
        "hp": defender_row["hp"],
        "weapon_key": defender_row["equipped_weapon"],
        "armor_key": defender_row["equipped_armor"],
        "ammo_arrows": defender_row["pocket_arrows"] if "pocket_arrows" in defender_row.keys() else 0,
        "ammo_pistol": defender_row["pocket_pistol_ammo"],
        "ammo_rifle": defender_row["pocket_rifle_ammo"],
        "bandages": defender_row["pocket_bandages"],
        "syringes": defender_row["pocket_syringes"]
    }

    # Честный онлайн-бой (без бойниц и бонусов стен)
    combat_res = game_logic.resolve_combat(attacker_combat, defender_combat, is_raid_def=True)
    winner = combat_res["winner"]
    log_text = "\n".join(combat_res["log"])
    att_fin = combat_res["attacker_final"]
    def_fin = combat_res["defender_final"]

    c.execute("""
    UPDATE players SET 
        hp = ?, pocket_arrows = ?, pocket_pistol_ammo = ?, pocket_rifle_ammo = ?, pocket_bandages = ?, pocket_syringes = ?
    WHERE user_id = ?
    """, (
        max(0, att_fin["hp"]) if winner == "attacker" else 100,
        att_fin.get("ammo_arrows", 0), att_fin["ammo_pistol"], att_fin["ammo_rifle"], att_fin["bandages"], att_fin["syringes"],
        attacker_id
    ))

    c.execute("""
    UPDATE players SET 
        hp = ?, pocket_arrows = ?, pocket_pistol_ammo = ?, pocket_rifle_ammo = ?, pocket_bandages = ?, pocket_syringes = ?
    WHERE user_id = ?
    """, (
        max(0, def_fin["hp"]) if winner == "defender" else 100,
        def_fin.get("ammo_arrows", 0), def_fin["ammo_pistol"], def_fin["ammo_rifle"], def_fin["bandages"], def_fin["syringes"],
        defender_id
    ))

    if winner == "defender":
        # Хозяин отбил рейд!
        # Рейдер attacker_id погибает: раздеваем до голого и переносим его трофеи хозяину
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
            pocket_syringes = 0
        WHERE user_id = ?
        """, (attacker_id,))

        trophies = []
        att_w = attacker_row["equipped_weapon"]
        if att_w:
            add_backpack_item(defender_id, att_w, 1, conn=conn)
            trophies.append(f"🔫 {config.WEAPONS.get(att_w, {}).get('name', 'Оружие')}")
        att_a = attacker_row["equipped_armor"]
        if att_a and att_a != "naked":
            add_backpack_item(defender_id, att_a, 1, conn=conn)
            trophies.append(f"🛡 {get_armor_info(att_a).get('name', 'Броня')}")
        att_pick = attacker_row["equipped_pickaxe"] if "equipped_pickaxe" in attacker_row.keys() else None
        if att_pick:
            add_storage_item(defender_id, att_pick, 1, conn=conn)
            trophies.append(f"⛏ {config.TOOLS.get(att_pick, {}).get('name', 'Кирка')}")
        att_knife = attacker_row["equipped_knife"] if "equipped_knife" in attacker_row.keys() else None
        if att_knife:
            add_storage_item(defender_id, att_knife, 1, conn=conn)
            trophies.append(f"🗡 {config.TOOLS.get(att_knife, {}).get('name', 'Нож')}")

        rem_arr = att_fin.get("ammo_arrows", 0)
        if rem_arr > 0:
            add_backpack_item(defender_id, "ammo_arrows", rem_arr, conn=conn)
            trophies.append(f"🏹 Стрелы: +{rem_arr} шт.")
        rem_p = att_fin.get("ammo_pistol", 0)
        if rem_p > 0:
            add_backpack_item(defender_id, "ammo_pistol", rem_p, conn=conn)
            trophies.append(f"🔫 9мм: +{rem_p} шт.")
        rem_r = att_fin.get("ammo_rifle", 0)
        if rem_r > 0:
            add_backpack_item(defender_id, "ammo_556", rem_r, conn=conn)
            trophies.append(f"🎯 5.56: +{rem_r} шт.")
        rem_band = att_fin.get("bandages", 0)
        if rem_band > 0:
            add_backpack_item(defender_id, "bandage", rem_band, conn=conn)
        rem_syr = att_fin.get("syringes", 0)
        if rem_syr > 0:
            add_backpack_item(defender_id, "syringe", rem_syr, conn=conn)

        c.execute("UPDATE players SET pvp_kills = pvp_kills + 1 WHERE user_id = ?", (defender_id,))
        conn.commit()
        conn.close()
        
        bot.answer_callback_query(call.id, "🏆 ТЫ УСПЕШНО ОТБИЛ РЕЙД СВОЕЙ БАЗЫ!")
        trophies_str = "\n".join([f"• {t}" for t in trophies]) if trophies else "<i>(Рейдер нападал голым)</i>"
        res_msg = (
            f"🛡 <b>РЕЙД ОТБИТ! ПОБЕДА ЗАЩИТНИКА!</b>\n\n"
            f"Хозяин базы <b>{defender_combat['name']}</b> вовремя вышел на защиту и встретил рейдера <b>{attacker_combat['name']}</b> ответным огнём!\n\n"
            f"<b>Боевой лог защиты базы:</b>\n{log_text}\n\n"
            f"💀 Рейдер уничтожен на пороге базы! Вся потраченная им взрывчатка сгорела, а его экипировка снята защитником:\n"
            f"{trophies_str}"
        )
        target_group = raid["chat_id"] if (raid["chat_id"] and raid["chat_id"] < 0) else -1004296336537
        try:
            send_chat_msg(target_group, res_msg)
        except Exception:
            pass
        try:
            bot.send_message(attacker_id, f"💀 <b>ТВОЙ РЕЙД ПРОВАЛИЛСЯ!</b>\n\nХозяин базы {defender_combat['name']} вышел на защиту и ликвидировал тебя в бою у ворот базы!\nТы очнулся на базе голым.\n\n📜 <b>Боевой лог боя:</b>\n{log_text}")
            bot.send_message(defender_id, f"🏆 <b>ТЫ ЗАЩИТИЛ СВОЮ БАЗУ!</b>\n\nТы ликвидировал рейдера {attacker_combat['name']}! Все ресурсы сундука в полной безопасности.\nУ тебя осталось {def_fin['hp']} HP.\n\n🎒 <b>Трофеи с трупа рейдера (сложены на склад):</b>\n{trophies_str}\n\n📜 <b>Боевой лог защиты:</b>\n{log_text}")
        except Exception:
            pass

    else:
        # Рейдер победил в онлайн-перестрелке!
        # Хозяин defender_id погибает в бою: раздеваем до голого и переносим его экипировку рейдеру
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
            pocket_syringes = 0
        WHERE user_id = ?
        """, (defender_id,))

        trophies = []
        def_w = defender_row["equipped_weapon"]
        if def_w:
            add_backpack_item(attacker_id, def_w, 1, conn=conn)
            trophies.append(f"🔫 {config.WEAPONS.get(def_w, {}).get('name', 'Оружие')}")
        def_a = defender_row["equipped_armor"]
        if def_a and def_a != "naked":
            add_backpack_item(attacker_id, def_a, 1, conn=conn)
            trophies.append(f"🛡 {get_armor_info(def_a).get('name', 'Броня')}")
        def_pick = defender_row["equipped_pickaxe"] if "equipped_pickaxe" in defender_row.keys() else None
        if def_pick:
            add_storage_item(attacker_id, def_pick, 1, conn=conn)
            trophies.append(f"⛏ {config.TOOLS.get(def_pick, {}).get('name', 'Кирка')}")
        def_knife = defender_row["equipped_knife"] if "equipped_knife" in defender_row.keys() else None
        if def_knife:
            add_storage_item(attacker_id, def_knife, 1, conn=conn)
            trophies.append(f"🗡 {config.TOOLS.get(def_knife, {}).get('name', 'Нож')}")

        rem_arr = def_fin.get("ammo_arrows", 0)
        if rem_arr > 0:
            add_backpack_item(attacker_id, "ammo_arrows", rem_arr, conn=conn)
            trophies.append(f"🏹 Стрелы: +{rem_arr} шт.")
        rem_p = def_fin.get("ammo_pistol", 0)
        if rem_p > 0:
            add_backpack_item(attacker_id, "ammo_pistol", rem_p, conn=conn)
            trophies.append(f"🔫 9мм: +{rem_p} шт.")
        rem_r = def_fin.get("ammo_rifle", 0)
        if rem_r > 0:
            add_backpack_item(attacker_id, "ammo_556", rem_r, conn=conn)
            trophies.append(f"🎯 5.56: +{rem_r} шт.")
        rem_band = def_fin.get("bandages", 0)
        if rem_band > 0:
            add_backpack_item(attacker_id, "bandage", rem_band, conn=conn)
        rem_syr = def_fin.get("syringes", 0)
        if rem_syr > 0:
            add_backpack_item(attacker_id, "syringe", rem_syr, conn=conn)

        c.execute("UPDATE players SET raids_won = raids_won + 1, pvp_kills = pvp_kills + 1 WHERE user_id = ?", (attacker_id,))
        loot_str = transfer_half_storage(defender_id, attacker_id, conn)
        # Включаем щит базе на 24 часа
        c.execute("UPDATE players SET shield_until = ? WHERE user_id = ?", (now + 86400, defender_id))
        conn.commit()
        conn.close()

        bot.answer_callback_query(call.id, "💥 СТЕНЫ БАЗЫ ПАЛИ!")
        trophies_str = "\n".join([f"• {t}" for t in trophies]) if trophies else "<i>(Защитник дефал голым)</i>"
        res_msg = (
            f"💥 <b>РЕЙД УСПЕШЕН! БАЗА ВЗЯТА ШТУРМОМ!</b>\n\n"
            f"Рейдер <b>{attacker_combat['name']}</b> сломил отчаянную оборону хозяина <b>{defender_combat['name']}</b> и ворвался в дом!\n\n"
            f"<b>Боевой лог штурма:</b>\n{log_text}\n\n"
            f"🏆 <b>НАГРАБЛЕНО (50% сундука базы):</b>\n{loot_str}\n\n"
            f"💀 <b>ТРОФЕИ С ТРУПА ЗАЩИТНИКА:</b>\n{trophies_str}\n\n"
            f"🛡 <i>База получила щит неприкосновенности на 24 часа (до починки стен хозяином).</i>"
        )
        target_group = raid["chat_id"] if (raid["chat_id"] and raid["chat_id"] < 0) else -1004296336537
        try:
            send_game_photo(target_group, "raid_win", res_msg)
        except Exception:
            pass
        try:
            send_game_photo(attacker_id, "raid_win", f"🏆 <b>ТЫ УСПЕШНО ЗАРЕЙДИЛ БАЗУ {defender_combat['name']}!</b>\n\nТы уничтожил защитника и вынес 50% склада:\n{loot_str}\n(У тебя осталось {att_fin['hp']} HP)")
            bot.send_message(attacker_id, f"📜 <b>Боевой лог штурма базы:</b>\n\n{log_text}")
            bot.send_message(defender_id, f"☠️ <b>ТВОЯ БАЗА БЫЛА ВЗЯТА ШТУРМОМ!</b>\n\nРейдер {attacker_combat['name']} одолел тебя в бою и вынес 50% склада.\nБаза переведена в режим щита на 24 часа. Почини стены в /base!\n\n📜 <b>Боевой лог штурма:</b>\n{log_text}")
        except Exception:
            pass

@bot.message_handler(commands=['raid', 'raids'])
def cmd_raid(message):
    thread_id = getattr(message, 'message_thread_id', None)
    if message.chat.type != "private" and not is_chat_authorized(message.chat.id):
        safe_reply(message, "🔒 Чат не активирован. Введите /activate_game <пароль>")
        return
    show_raid_menu(message.from_user.id, message.chat.id, thread_id=thread_id)

def render_base_menu(uid, chat_id, message_id=None, is_edit=False, call=None, thread_id=None):
    """Единый рендер меню базы (шкаф, стены, печи, турель) для команд и callback-кнопок"""
    p = get_or_create_player(uid, "", "")
    now = time.time()
    
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT excursion_type FROM excursions WHERE user_id = ?", (uid,))
    on_ex = c.fetchone()
    if not on_ex and p["hp"] < 100:
        c.execute("UPDATE players SET hp = 100 WHERE user_id = ?", (uid,))
        conn.commit()
        p = get_or_create_player(uid, "", "")

    tier_info = config.BASE_TIERS.get(p["base_tier"], config.BASE_TIERS["wood"])
    time_left = max(0, int(p["cabinet_paid_until"] - now))
    hours_left = time_left // 3600
    mins_left = (time_left % 3600) // 60
    
    shield_left = max(0, int(p["shield_until"] - now))
    shield_text = ""
    if shield_left > 0:
        h_s = shield_left // 3600
        m_s = (shield_left % 3600) // 60
        shield_text = f"\n🛡 <b>Защитный щит после рейда:</b> активен ещё {h_s} ч. {m_s} мин. (базу нельзя рейдить)\n"

    wb_text = "Нет" if p["workbench_level"] == 0 else f"Уровень {p['workbench_level']}"
    furnace_text = "Построена 🔥" if p["has_furnace"] else "Не построена ❌"
    
    has_large_furnace = p["has_large_furnace"] if "has_large_furnace" in p.keys() else 0
    st_lf = get_storage_item(uid, "large_furnace", conn=conn)
    if has_large_furnace >= 2:
        large_furnace_text = f"Установлено 2 шт. (МАКС) {em('large_furnace', '🏭')}{em('large_furnace', '🏭')}"
    elif has_large_furnace == 1:
        extra_txt = f" (в сундуке ещё {st_lf} шт. 📦)" if st_lf > 0 else ""
        large_furnace_text = f"Установлена 1 шт. {em('large_furnace', '🏭')}{extra_txt}"
    else:
        large_furnace_text = f"В сундуке ({st_lf} шт.) 📦" if st_lf > 0 else "Не установлена ❌ (Добывается на Красной карте 🔴)"
    
    has_turret = p["has_turret"] if "has_turret" in p.keys() else 0
    turret_ammo = p["turret_ammo"] if "turret_ammo" in p.keys() else 0
    st_turrets = get_storage_item(uid, "turret", conn=conn)
    st_wm = get_storage_item(uid, "windmill", conn=conn)
    st_bat = get_storage_item(uid, "battery", conn=conn)
    
    can_install_turret = (st_turrets > 0 and st_wm > 0 and st_bat > 0)
    has_any_turret_part = (st_turrets > 0 or st_wm > 0 or st_bat > 0)
    
    if has_turret:
        turret_status = f"Подключена ⚡{em('turret', '🔫')} (Заряжено: <b>{turret_ammo} / 300</b> патронов 5.56)"
        if turret_ammo == 0:
            turret_status += " ⚠️ <b>НЕТ ПАТРОНОВ!</b>"
        elif turret_ammo >= 300:
            turret_status += " ✅ (Полная боеготовность)"
    else:
        if can_install_turret:
            turret_status = "Готова к монтажу ⚡ (В сундуке: турель, ветряк и АКБ)"
        elif has_any_turret_part:
            parts = [
                f"Турель: {'✅' if st_turrets > 0 else '❌'}",
                f"Ветряк: {'✅' if st_wm > 0 else '❌'}",
                f"АКБ: {'✅' if st_bat > 0 else '❌'}"
            ]
            turret_status = f"Не хватает питания ❌ ({', '.join(parts)})"
        else:
            turret_status = "Не установлена ❌ (Требуется: Турель с вертушки 🚁 + Ветряк и АКБ с Т3)"

    hp_status = "(у костра 🔥)" if not on_ex else "(на вылазке)"
    text = (
        f"🏰 <b>Твоя база: {tier_info['name']}</b>\n\n"
        f"❤️ Здоровье: <b>{p['hp']} / 100 HP</b> {hp_status}\n"
        f"🔫 В руках: <b>{config.WEAPONS.get(p['equipped_weapon'], {}).get('name', '🪨 Булыжник и кулаки 👊')}</b>\n"
        f"🛡 Броня: <b>{get_armor_info(p['equipped_armor']).get('name', 'Голышом')}</b>\n"
        f"🛠 Верстак: <b>{wb_text}</b>\n"
        f"🔥 Печь: <b>{furnace_text}</b>\n"
        f"{'🏭 Большие печи' if has_large_furnace > 1 else '🏭 Большая печь'}: <b>{large_furnace_text}</b>\n"
        f"🎯 Авто-турель: <b>{turret_status}</b>\n"
        f"{shield_text}\n"
        f"🗄 <b>Состояние Шкафа:</b>\n"
        f"• Налог: <b>{tier_info['upkeep_rate_per_hour']}</b> {tier_info['upkeep_res']}/час\n"
        f"• Оплачено на: <b>{hours_left} ч. {mins_left} мин.</b> (макс. {tier_info['max_cabinet_hours']} ч.)\n"
    )
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("⛏ Пойти фармить", callback_data="menu_excursions"),
        types.InlineKeyboardButton("🗄 Заправить шкаф на 24ч", callback_data="cabinet_fill"),
        types.InlineKeyboardButton("⬆️ Улучшить стены", callback_data="upgrade_base")
    )
    if shield_left > 0:
        markup.add(types.InlineKeyboardButton("🛡 Снять защитный щит", callback_data="repair_walls"))
        
    if has_large_furnace > 0:
        btn_label = f"🏭 Большие печи ({has_large_furnace} шт.)" if has_large_furnace > 1 else "🏭 Большая печь базы"
        markup.add(
            types.InlineKeyboardButton(btn_label, callback_data="menu_large_furnace")
        )
    if has_large_furnace < 2 and st_lf > 0:
        install_label = f"🏭 Установить 2-ю Большую печь ({st_lf} в сундуке)" if has_large_furnace == 1 else f"🏭 Установить Большую печь ({st_lf} в сундуке)"
        markup.add(
            types.InlineKeyboardButton(install_label, callback_data="install_large_furnace")
        )
            
    if has_turret:
        markup.add(
            types.InlineKeyboardButton(f"🎯 Заправить турель патронами ({turret_ammo}/300)", callback_data="fill_turret_ammo")
        )
    else:
        if can_install_turret:
            markup.add(
                types.InlineKeyboardButton("⚡ Смонтировать авто-турель на базу", callback_data="install_turret")
            )
        elif has_any_turret_part:
            markup.add(
                types.InlineKeyboardButton("⚡ Комплект турели (Электрика Т3)", callback_data="install_turret")
            )
            
    markup.add(
        types.InlineKeyboardButton("📦 Склад базы", callback_data="menu_chest"),
        types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
    )
    conn.close()
    
    if is_edit and call:
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
    elif is_edit and message_id:
        try:
            bot.edit_message_text(text, chat_id, message_id, reply_markup=markup, parse_mode="HTML")
        except Exception:
            send_chat_msg(chat_id, text, reply_markup=markup, thread_id=thread_id)
    else:
        send_chat_msg(chat_id, text, reply_markup=markup, thread_id=thread_id)

@bot.message_handler(commands=['base'])
def cmd_base(message):
    if message.chat.type != "private":
        bot.reply_to(message, "🏰 Управление базой доступно только в личных сообщениях с ботом!")
        return
        
    thread_id = getattr(message, 'message_thread_id', None)
    render_base_menu(message.from_user.id, message.chat.id, thread_id=thread_id)

@bot.message_handler(commands=['chest'])
def cmd_chest(message):
    if message.chat.type != "private":
        bot.reply_to(message, "📦 Просмотр склада доступен только в личных сообщениях с ботом!")
        return
        
    if is_player_on_excursion(message.from_user.id):
        safe_reply(message, "⛔ Твой сундук находится дома на базе! Ты сейчас на вылазке.")
        return

    p = get_or_create_player(message.from_user.id, message.from_user.username, message.from_user.first_name)
    
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT item_id, count FROM storage WHERE user_id = ? AND count > 0", (message.from_user.id,))
    rows = c.fetchall()
    conn.close()
    
    text = f"📦 <b>Склад (Сундук) базы игрока {p['first_name']}:</b>\n\n"
    if not rows:
        text += "<i>Сундук абсолютно пуст... Пора отправиться на вылазку и нафармить ресурсов!</i>"
    else:
        for r in rows:
            info = RES_NAMES.get(r["item_id"], (r["item_id"], ""))
            text += f"• {info[0]}: <b>{r['count']}</b> {info[1]}\n"
            
    markup = types.InlineKeyboardMarkup(row_width=2)
    has_turret = p["has_turret"] if "has_turret" in p.keys() else 0
    st_turrets = get_storage_item(message.from_user.id, "turret")
    st_wm = get_storage_item(message.from_user.id, "windmill")
    st_bat = get_storage_item(message.from_user.id, "battery")
    if not has_turret and (st_turrets > 0 or st_wm > 0 or st_bat > 0):
        if st_turrets > 0 and st_wm > 0 and st_bat > 0:
            markup.add(types.InlineKeyboardButton("⚡ Смонтировать авто-турель на базу", callback_data="install_turret"))
        else:
            markup.add(types.InlineKeyboardButton("⚡ Монтаж турели (Требуется ветряк + АКБ)", callback_data="install_turret"))

    has_lf = p["has_large_furnace"] if "has_large_furnace" in p.keys() else 0
    st_lf = get_storage_item(message.from_user.id, "large_furnace")
    if has_lf < 2 and st_lf > 0:
        btn_txt = f"🏭 Установить 2-ю Большую печь ({st_lf} в сундуке)" if has_lf == 1 else f"🏭 Установить Большую печь ({st_lf} в сундуке)"
        markup.add(types.InlineKeyboardButton(btn_txt, callback_data="install_large_furnace"))

    markup.add(
        types.InlineKeyboardButton("⛏ Пойти фармить", callback_data="menu_excursions"),
        types.InlineKeyboardButton("🔥 Печь", callback_data="menu_furnace"),
        types.InlineKeyboardButton("🔨 Крафт", callback_data="menu_craft"),
        types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
    )
    bot.send_message(message.chat.id, text, reply_markup=markup)

def get_top_leaderboard():
    """Получение отсортированного списка лидеров по суммарному рейтингу PTS"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT p.user_id, p.first_name, p.username, p.base_tier, p.workbench_level,
               p.pvp_kills, p.raids_won, p.airdrops_won, COALESCE(p.helis_downed, 0) as helis_downed,
               COALESCE(s.count, 0) as scrap_count
        FROM players p
        LEFT JOIN storage s ON p.user_id = s.user_id AND s.item_id = 'scrap'
    """)
    rows = c.fetchall()
    conn.close()
    
    ranked = []
    for r in rows:
        d = dict(r)
        d["score"] = game_logic.calculate_player_score(d, d["scrap_count"])
        ranked.append(d)
        
    ranked.sort(key=lambda x: (x["score"], x["helis_downed"], x["pvp_kills"], x["raids_won"], x["airdrops_won"]), reverse=True)
    return ranked

def build_top_message(user_id=None):
    """Формирование красивого табло Зала Славы и суммарного рейтинга с кастомными эмодзи"""
    leaderboard = get_top_leaderboard()
    text = f"🏆 <b>ЗАЛ СЛАВЫ И РЕЙТИНГ ДОМИНИРОВАНИЯ RUST:</b>\n\n"
    if not leaderboard:
        text += "<i>Пока на сервере тихо... Все спят на пляже.</i>\n"
        return text
        
    medals = ["👑", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
    user_rank = None
    user_pts = 0
    
    for idx, pl in enumerate(leaderboard, 1):
        if user_id and pl["user_id"] == user_id:
            user_rank = idx
            user_pts = pl["score"]
        
        if idx <= 10:
            prefix = medals[idx - 1] if idx <= len(medals) else f"<b>#{idx}</b>"
            name = pl["first_name"] or pl["username"] or f"Игрок {pl['user_id']}"
            
            champ_badge = get_player_champion_badge(pl["user_id"])
            if idx == 1:
                text += f"👑 <b>#1 {name}</b>{champ_badge} — <b>{pl['score']} PTS</b> 👑\n"
            else:
                text += f"{prefix} <b>#{idx} {name}</b>{champ_badge} — <b>{pl['score']} PTS</b>\n"
                
            text += (
                f"🚁 Вертолёты: <b>{pl['helis_downed']}</b> | {em('skull', '💀')} Фраги: <b>{pl['pvp_kills']}</b>\n"
                f"{em('c4', '💥')} Рейды: <b>{pl['raids_won']}</b> | 🪂 Аирдропы: <b>{pl['airdrops_won']}</b>\n\n"
            )
            
    text += f"📊 <b>СИСТЕМА НАЧИСЛЕНИЯ ОЧКОВ (PTS):</b>\n"
    text += f"• 🚁 Сбитый вертолёт: <b>+300 PTS</b>\n"
    text += f"• {em('c4', '💥')} Победа в рейде: <b>+250 PTS</b>\n"
    text += f"• 🪂 Захваченный Аирдроп (самолёт ✈️): <b>+150 PTS</b>\n"
    text += f"• {em('skull', '💀')} PvP Убийство: <b>+100 PTS</b>\n"
    text += f"• 🏰 Тир базы: {em('wood', '🪵')} Дерево (+50) | {em('stone', '🪨')} Камень (+150) | {em('metal', '⚙️')} Металл (+350) | {em('hqm', '🛡')} МВК (+750)\n"
    text += f"• ⚒ Верстак: {em('workbench_1', '1️⃣')} I (+100) | {em('workbench_2', '2️⃣')} II (+250) | {em('workbench_3', '3️⃣')} III (+500)\n"
    text += f"• {em('scrap', '⚙️')} Скрап в сундуке: <b>+1 PTS за каждые 2 шт.</b>\n"
    
    if user_id and user_rank:
        king_tag = " 👑 <b>(КОРОЛЬ ОСТРОВА)</b>" if user_rank == 1 else ""
        text += f"\n👤 <b>ТВОЙ РАНГ:</b> <b>#{user_rank}</b> из {len(leaderboard)} (<b>{user_pts} PTS</b>){king_tag}\n"
        
    return text

def show_top_menu(chat_id, user_id=None, message_id=None, is_edit=False, thread_id=None):
    """Отображение Зала Славы в чате или редактирование сообщения"""
    text = build_top_message(user_id=user_id)
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("🔄 Обновить рейтинг", callback_data="menu_top"),
        types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
    )
    if is_edit and message_id:
        try:
            bot.edit_message_text(text, chat_id, message_id, reply_markup=markup)
            return
        except Exception:
            pass
    send_chat_msg(chat_id, text, reply_markup=markup, thread_id=thread_id)

@bot.message_handler(commands=['top', 'stats', 'leaderboard'])
def cmd_top(message):
    thread_id = getattr(message, 'message_thread_id', None)
    if message.chat.type != "private" and not is_chat_authorized(message.chat.id):
        safe_reply(message, "🔒 Этот чат не активирован. Введите пароль: <code>/activate_game &lt;пароль&gt;</code>")
        return
    show_top_menu(message.chat.id, user_id=message.from_user.id, thread_id=thread_id)

def build_rules_message(page=1):
    """Справочник актуальных правил игры и механик острова Rust (по страницам)"""
    if page == 1:
        return (
            "📜 <b>ПРАВИЛА И РУКОВОДСТВО ОСТРОВА RUST (Часть 1/2):</b>\n\n"
            "🏕 <b>1. СТАРТ И ВЫЖИВАНИЕ:</b>\n"
            "• Ты начинаешь голым на пляже с камнем в руках. Первым делом отправляйся на <b>⛏ Фарм ресурсов</b> (дерево, камень, руда).\n"
            "• Скрафти кирку (увеличивает добычу до +100%) и 🏹 <b>Охотничий лук со стрелами</b>, чтобы не драться врукопашную.\n\n"
            "🛣 <b>2. ВЫЛАЗКИ И ЗОНЫ ДОБЫЧИ:</b>\n"
            "• <b>⛏ Фарм в поле (до 1 ч):</b> добыча дерева, камня, руды. Добыча серной руды увеличена почти в 3 раза для быстрого крафта взрывчатки и патронов! Чем дольше фармишь — тем больше лута, но выше риск встретить охотника! Если тебя убили из засады на фарме — кулдаун отсутствует (0 сек), можно сразу выходить в поле снова!\n"
            "• <b>🛣 Дорога (1 мин):</b> разбивание бочек на обочине (скрап, ткань, ТНК, трубы, зелёные карты). Скрафти нож для бочек (Костяной +50% или Боевой +80% к луту) в меню «Крафт» ➔ «Инструменты»! Опасность: если на дороге одновременно находятся двое или больше выживших — шанс встречного боя за бочки составляет 50% (в остальных 50% игроки разминаются на трассе и лутают бочки спокойно)!\n"
            "• <b>🌊 Подводный мир (3 мин):</b> исследование морского дна и затонувших ящиков! Доступен строго в 🤿 <b>Подводном сете (акваланге)</b> из Синей комнаты РТ 🔵. Лут как на дороге, а топлива выпадает от 100 до 150 ед.! В воде огнестрел не работает — бери с собой скрафченный 🔱 <b>Гарпун</b> и стрелы! Опасности: 50% шанс встретить другого водолаза (дуэль на гарпунах) и 20% шанс атаки свирепой белой акулы (мгновенная гибель).\n"
            "• <b>☢️ Радтаун (3 мин):</b> лаборатории и военные ящики. Требуется костюм Хазмат! Даёт синие и красные карты, детали пушек и скрап.\n\n"
            "🎯 <b>3. ОХОТА, ПЕРЕХВАТЫ И ПОХОДНЫЙ РЮКЗАК:</b>\n"
            "• <b>Охота на фармил:</b> 1 попытка с <b>шансом 50%</b> выследить копающего игрока. При неудаче — кулдаун 3 минуты, а фармилы слышат эхо выстрелов!\n"
            "• <b>Засада на РТ:</b> при тревоге в Радтауне перехватчик в Хазмате имеет 1 попытку (<b>шанс 50%</b>) перехватить цель. При срыве — кд 3 минуты, а лутер успевает уйти на базу.\n"
            "• <b>🎒 Походный рюкзак вылазок:</b> весь хабар (с ящиков РТ, руда с делянки, лут со дна океана), а также <b>сеты и оружие убитых тобою врагов</b> теперь лежат строго в твоём походном рюкзаке до возвращения в хату! Если тебя убьют на вылазке — новый охотник заберёт абсолютно ВСЁ из твоего рюкзака (включая трофеи с твоих прошлых жертв)!\n\n"
            "🎒 <b>4. ВЕРСТАКИ, ЧЕРТЕЖИ И КРАФТ:</b>\n"
            "• <b>Дерево технологий:</b> базовые вещи (лук, стрелы, порох, бинты, деревянный сет, каменная кирка, костяной нож) доступны <b>бесплатно со старта</b> без верстака!\n"
            "• <b>Изучение чертежей:</b> всё продвинутое снаряжение требует постройки Верстака (Т1/Т2/Т3) и изучения чертежа за скрап в меню «🛠 Верстаки базы» ➔ <b>«🔬 Изучение чертежей»</b>:\n"
            "  — <i>Т1 (50 скрапа):</i> Револьвер (75 ⚙️), 9мм (50 ⚙️), Молотов (50 ⚙️), Хазмат (75 ⚙️);\n"
            "  — <i>Т2 (250 скрапа):</i> ПЭшка (175 ⚙️), СМГ (250 ⚙️), Гарпун (150 ⚙️) и стрелы (75 ⚙️), Железная кирка (125 ⚙️), Боевой нож (125 ⚙️), Медшприц (125 ⚙️), Сачель (150 ⚙️);\n"
            "  — <i>Т3 (750 скрапа):</i> АК-47 (750 ⚙️), 5.56 (250 ⚙️), Сет дорожных знаков (350 ⚙️), МВК-броня (750 ⚙️), Ракета (500 ⚙️), С4 (500 ⚙️), Ветряк (300 ⚙️), АКБ (300 ⚙️);\n"
            "• Изученные чертежи <b>сохраняются навсегда до вайпа</b> и позволяют крафтить предметы в сундук в любом количестве!\n"
            "• В меню «Инвентарь» оружие, броня, кирки и ножи при надевании <b>забираются из сундука в руки</b> (а не копируются). При гибели вне базы экипированное снаряжение теряется безвозвратно!\n"
            "• В меню «Инвентарь» ➔ «🎯 Боеприпасы» можно свободно брать и скидывать стрелы, патроны 9mm и 5.56 (вместимость карманов до <b>300 шт.</b> каждого типа). Ствол стреляет только своими патронами!\n\n"
            "<i>(Продолжение правил — базы, рейды, вертолёт и Зал славы — на странице 2 👇)</i>"
        )
    else:
        return (
            "📜 <b>ПРАВИЛА И РУКОВОДСТВО ОСТРОВА RUST (Часть 2/2):</b>\n\n"
            "🏰 <b>5. БАЗА, ТУРЕЛЬ И РЕЙДЫ:</b>\n"
            "• Твоя хата защищает сундук. Не забывай <b>заправлять шкаф</b> ресурсами в меню «Моя база», иначе стены сгниют!\n"
            "• Улучшай тир стен: Дерево ➔ Камень ➔ Металл ➔ МВК-бункер.\n"
            "• 🗺 <b>Разведка баз перед рейдом:</b> чужие базы больше не видны в списке рейдов по умолчанию! Чтобы нанести базу врага на карту, отправляйся на <b>⛏ Фарм ресурсов</b> (до 1 ч). Возможность обнаружить дом появляется сразу со старта (<b>10%</b>), а затем каждые 15 минут в поле: 15 мин. — <b>15%</b>, 30 мин. — <b>25%</b>, 45 мин. — <b>40%</b>, 60 мин. — <b>50%</b>. Можно наткнуться и на уже известную базу — тогда ты обновляешь разведданные!\n"
            "• Для рейда разведанных стен нужна взрывчатка (урон по ХП стен: Дерево 250 HP, Камень 500 HP, Металл 1000 HP, МВК 2000 HP). Каждая единица взрывчатки наносит фиксированный урон: С4 — 250 HP, Ракета — 135 HP, Сачель — 38 HP, Молотов — 84 HP (по дереву). Можно рейдить как одним типом взрывчатки, так и комбинировать разные виды!\n"
            "• 💥 <b>Рейды и онлайн-деф:</b> После закладки взрывчатки у хозяина есть 3 минуты на реакцию. Нажав «Выйти на защиту», защитник вступает в честную дуэль 50/50 у ворот (без бойниц и бонусов стен!). Если побеждает рейдер — база падает и выносится 50% склада (щит на 24ч). Если побеждает защитник — база спасена, а вся потраченная рейдером взрывчатка сгорает безвозвратно!\n"
            "• 🔫 <b>Автоматическая турель и электричество:</b> чтобы установить турель на базу, теперь необходим полный комплект электричества: сама <b>Турель</b> (дроп с Патрульного вертолёта 🚁), <b>Ветрогенератор</b> (500 МВК + 1000 скрапа на Т3) и <b>Большой аккумулятор</b> (500 МВК + 1000 скрапа на Т3). Турель заправляется до 300 патронами 5.56 (нужно от 50 шт.). При оффлайн-рейде имеет <b>шанс 50%</b> срезать рейдера на подходе (взрывчатка рейдера сгорает, база спасена). Внимание: после успешного отражения рейда турель <b>сгорает на 100%</b> от боевой перегрузки цепи! Если же рейдер успешно разбайтил турель (шанс 50%) — база взрывается, турель разрушается взрывной волной, а рейдер забирает 50% склада!\n"
            "• 🏭 <b>Большие печи (до 2 шт.):</b> печи для масштабной переплавки (партии по 500 и 1000 ед. руды!). Теперь на базе можно установить до <b>2-х Больших печей</b> одновременно! Каждая плавит независимо (15 мин. на 500 шт., 30 мин. на 1000 шт.) и выдаёт тонны металла, серы и угля. Скрафтить нельзя — добывается только как редкий трофей в Красной комнате Радтауна (по красной карте 🔴)!\n\n"
            "🚁 <b>6. ПАТРУЛЬНЫЙ ВЕРТОЛЁТ:</b>\n"
            "• Прилетает на остров каждые 6 часов. Прочность: <b>300 HP</b> (1 HP = 1 патрон 5.56).\n"
            "• Сбить вертолёт можно <b>ТОЛЬКО из АК-47</b> непрерывным зажимом со скоростью ~100 выстр./мин (5 патронов каждые 3 сек).\n"
            "• <b>Динамический таймер:</b> пока ведётся непрерывный огонь, 3-минутный таймер ухода вертолёта <b>заморожен</b>! Если огонь прекратился (кончились патроны или боец отступил) — таймер на 3 минуты запускается заново.\n"
            "• <b>Борьба за вертушку:</b> любой другой боец с АК-47 может <b>попытаться перехватить вертолёт на себя</b> (шанс 50%, при неудаче — КД 10 сек.). При успехе предыдущий стрелок получает оповещение в ЛС, а перехвативший продолжает расстрел с того же уровня HP!\n"
            "• Добивший вертолёт игрок забирает ценнейший лут (МВК, скрап, взрывчатку) и 50% шанс получить <b>Автоматическую турель</b> для базы!\n\n"
            "✈️ <b>7. АИРДРОП:</b>\n"
            "• Самолёт сбрасывает военный контейнер в чат. У игроков есть 3 минуты, чтобы нажать «Бежать на Аирдроп». Если претендентов несколько — происходит королевская битва за дроп!\n\n"
            "🏆 <b>8. ЗАЛ СЛАВЫ И ВАЙПЫ:</b>\n"
            "• Зарабатывай PTS (очки доминирования) за сбитые вертолёты (+300 PTS), победы в рейдах (+250 PTS), аирдропы (+150 PTS), фраги (+100 PTS), уровень базы и скрап в сундуке!\n"
            "• Каждый понедельник в 12:00 МСК — вайп острова. Топ-1 игрок навсегда заносится в Зал Славы чемпионов сервера и получает особый титул победителя!"
        )

def show_rules_menu(chat_id, message_id=None, is_edit=False, thread_id=None, page=1):
    """Отображение правил игры с постраничной навигацией"""
    text = build_rules_message(page=page)
    markup = types.InlineKeyboardMarkup(row_width=1)
    if page == 1:
        markup.add(
            types.InlineKeyboardButton("📖 Читать Часть 2 (База, Рейды, Вертолёт) ➔", callback_data="rules_page_2"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
    else:
        markup.add(
            types.InlineKeyboardButton("⬅️ Назад к Части 1 (Вылазки, Оружие)", callback_data="rules_page_1"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
    if is_edit and message_id:
        try:
            bot.edit_message_text(text, chat_id, message_id, reply_markup=markup)
            return
        except Exception:
            pass
    send_chat_msg(chat_id, text, reply_markup=markup, thread_id=thread_id)

@bot.message_handler(commands=['rules', 'guide', 'help_game'])
def cmd_rules(message):
    thread_id = getattr(message, 'message_thread_id', None)
    show_rules_menu(message.chat.id, thread_id=thread_id)

def spawn_airdrop(chat_id, thread_id=None):
    """Сбрасывает военный Аирдроп в чат на 3 минуты."""
    now = time.time()
    expires_at = now + 180  # 3 минуты
    
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO airdrops (chat_id, message_id, expires_at, is_looted) VALUES (?, 0, ?, 0)",
              (chat_id, expires_at))
    airdrop_id = c.lastrowid
    conn.commit()
    conn.close()
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🏃 Бежать на Аирдроп (0 чел.)", callback_data=f"loot_airdrop_{airdrop_id}"))
    
    text = (
        "✈️ <b>В НЕБЕ ЗАГУДЕЛ ГРУЗОВОЙ САМОЛЁТ!</b>\n\n"
        "В секторе острова на парашюте сброшен военный контейнер снабжения!\n"
        "⏳ До приземления груза: <b>3 минуты</b>.\n\n"
        "📦 <b>Содержимое контейнера:</b>\n"
        "• 150–300 скрапа\n"
        "• Пачки патронов (пистолетные и 5.56)\n"
        "• Военные стволы (СМГ / Полуавтомат)\n"
        "• Броня (дорожные знаки / МВК)\n"
        "• 20% шанс на готовую С4 или Ракету!\n\n"
        "<i>Жми кнопку ниже, чтобы побежать за контейнером. Если прибегут несколько игроков — завяжется битва!</i>"
    )
    sent_msg = send_game_photo(chat_id, "airdrop", text, reply_markup=markup, thread_id=thread_id)
    
    if sent_msg:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("UPDATE airdrops SET message_id = ? WHERE airdrop_id = ?", (sent_msg.message_id, airdrop_id))
        conn.commit()
        conn.close()
    return airdrop_id

@bot.message_handler(commands=['airdrop'])
def cmd_airdrop(message):
    thread_id = getattr(message, 'message_thread_id', None)
    if message.from_user.id not in config.ADMIN_IDS:
        safe_reply(message, "⛔ У тебя нет прав администратора для вызова Аирдропа.")
        return

    if message.chat.type != "private":
        # Команда вызвана прямо внутри группового чата
        if not is_chat_authorized(message.chat.id):
            safe_reply(message, "🔒 Чат не активирован. Введите /activate_game <пароль>")
            return
        spawn_airdrop(message.chat.id, thread_id=thread_id)
        schedule_next_airdrop()
        safe_reply(message, "✈️ <b>Военный самолёт вылетел по твоей команде! Контейнер уже падает на парашюте.</b>")
    else:
        # Команда вызвана в ЛИЧКЕ у бота (админский запуск во все общие группы)
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT chat_id, thread_id, title FROM authorized_chats WHERE chat_id < 0")
        groups = c.fetchall()
        conn.close()

        if not groups:
            bot.reply_to(message, "❌ Нет активных групп в белом списке! Сначала активируй бота в группе (/activate_game).")
            return

        spawned = []
        for grp in groups:
            try:
                g_chat = grp["chat_id"]
                g_thread = grp["thread_id"]
                spawn_airdrop(g_chat, thread_id=g_thread)
                spawned.append(grp["title"] or f"Группа {g_chat}")
            except Exception as e:
                pass

        if spawned:
            schedule_next_airdrop()
            bot.reply_to(
                message,
                f"✈️ <b>АИРДРОП УСПЕШНО ЗАПУЩЕН!</b>\n\n"
                f"Военный транспортный самолёт сбросил контейнер снабжения в общие группы:\n"
                + "\n".join([f"• <b>{g}</b>" for g in spawned]) +
                f"\n\n<i>Твои коллеги прямо сейчас видят сирену и кнопку «🏃 Бежать на Аирдроп» в чате!</i>"
            )
        else:
            bot.reply_to(message, "⚠️ Не удалось отправить Аирдроп в группы. Проверь права бота в чатах.")

def get_heli_hp_bar(hp, max_hp=300):
    filled = max(0, min(10, int(round((hp / max_hp) * 10))))
    bar = "█" * filled + "░" * (10 - filled)
    return f"[{bar}]"

def build_heli_text_and_markup(heli_id, hp, max_hp=300, shooter_name=None, is_shooting=False, expires_at=None, now=None):
    if now is None:
        now = time.time()
    hp_bar = get_heli_hp_bar(hp, max_hp)

    if is_shooting and shooter_name:
        status_text = (
            f"🎯 <b>Огонь ведёт:</b> <b>{shooter_name}</b> (поливает из АК-47! 🔥)\n"
            f"⏳ <b>Таймер ухода:</b> <b>ЗАМОРОЖЕН (идёт бой!)</b>\n\n"
            f"<i>Скорость стрельбы: ~100 выстр./мин (5 патронов каждые 3 сек).\n"
            f"Любой боец с АК-47 может попытаться перехватить вертолёт на себя (50% шанс, КД 10 сек. при неудаче)!</i>"
        )
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton(f"🎯 Перехватить вертолёт ({hp} HP, 50% шанс)", callback_data=f"heli_intercept_{heli_id}"),
            types.InlineKeyboardButton("🛑 Уйти в укрытие (прекратить огонь)", callback_data=f"heli_stop_{heli_id}")
        )
    else:
        left_sec = max(0, int((expires_at or (now + 180)) - now))
        status_text = (
            f"🎯 <b>Фокус огня:</b> <i>никто (патрулирует небо)</i>\n"
            f"⏳ <b>До ухода вертолёта:</b> <b>{left_sec} сек.</b>\n\n"
            f"<i>Нажми кнопку ниже, чтобы зажать очередь из АК-47! Таймер ухода вертолёта замораживается на время боя.</i>"
        )
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton(f"🔥 Зажать очередь из АК-47 ({hp}/{max_hp} HP)", callback_data=f"heli_shoot_{heli_id}")
        )

    text = (
        f"🚁 <b>ПАТРУЛЬНЫЙ ВЕРТОЛЁТ НАД ОСТРОВОМ!</b>\n\n"
        f"❤️ Прочность: <b>{hp} / {max_hp} HP</b> {hp_bar}\n"
        f"{status_text}\n\n"
        f"📦 <b>Трофеи при сбитии (забирает добивший боец):</b>\n"
        f"• ⚙️ Скрап (300-600) | 🔩 МВК (150-250)\n"
        f"• 📦 Патроны 5.56 (100-200) | 🧨 Ракета / C4\n"
        f"• 🔫 Шанс 50% на <b>Автоматическую турель</b> для базы!"
    )
    return text, markup

def spawn_patrol_heli(chat_id, thread_id=None):
    """Спавнит Патрульный вертолёт в чат на 3 минуты (180 сек)."""
    now = time.time()
    expires_at = now + 180
    
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("""
        INSERT INTO active_heli (chat_id, message_id, hp, max_hp, current_target_id, created_at, expires_at, is_downed, is_shooting, last_shot_time, last_msg_edit)
        VALUES (?, 0, 300, 300, NULL, ?, ?, 0, 0, 0, 0)
    """, (chat_id, now, expires_at))
    heli_id = c.lastrowid
    conn.commit()
    conn.close()
    
    text, markup = build_heli_text_and_markup(heli_id, 300, 300, shooter_name=None, is_shooting=False, expires_at=expires_at, now=now)
    
    sent_msg = send_game_photo(chat_id, "heli", text, reply_markup=markup, thread_id=thread_id)
    if sent_msg:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("UPDATE active_heli SET message_id = ? WHERE heli_id = ?", (sent_msg.message_id, heli_id))
        conn.commit()
        conn.close()
    return heli_id

@bot.message_handler(commands=['heli', 'spawn_heli'])
def cmd_heli(message):
    thread_id = getattr(message, 'message_thread_id', None)
    if message.from_user.id not in config.ADMIN_IDS:
        safe_reply(message, "⛔ У тебя нет прав администратора для вызова вертолёта.")
        return

    if message.chat.type != "private":
        if not is_chat_authorized(message.chat.id):
            safe_reply(message, "🔒 Чат не активирован. Введите /activate_game <пароль>")
            return
        spawn_patrol_heli(message.chat.id, thread_id=thread_id)
        schedule_next_heli()
        safe_reply(message, "🚁 <b>Патрульный вертолёт вылетел по твоей команде!</b>")
    else:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT chat_id, thread_id, title FROM authorized_chats WHERE chat_id < 0")
        groups = c.fetchall()
        conn.close()

        if not groups:
            bot.reply_to(message, "❌ Нет активных групп в белом списке! Сначала активируй бота в группе (/activate_game).")
            return

        spawned = []
        for grp in groups:
            try:
                g_chat = grp["chat_id"]
                g_thread = grp["thread_id"]
                spawn_patrol_heli(g_chat, thread_id=g_thread)
                spawned.append(grp["title"] or f"Группа {g_chat}")
            except Exception as e:
                pass

        if spawned:
            schedule_next_heli()
            bot.reply_to(
                message,
                f"🚁 <b>ПАТРУЛЬНЫЙ ВЕРТОЛЁТ ЗАПУЩЕН!</b>\n\n"
                f"Боевая вертушка вылетела патрулировать общие группы:\n"
                + "\n".join([f"• <b>{g}</b>" for g in spawned]) +
                f"\n\n<i>Игроки в чатах уже слышат рокот винтов и готовят свои АК-47!</i>"
            )
        else:
            bot.reply_to(message, "⚠️ Не удалось отправить вертолёт в группы. Проверь права бота в чатах.")

@bot.message_handler(commands=['wipe', 'wipe_bp'])
def cmd_wipe(message):
    thread_id = getattr(message, 'message_thread_id', None)
    if message.from_user.id not in config.ADMIN_IDS:
        safe_reply(message, "⛔ Доступно только главному администратору.")
        return
        
    safe_reply(message, "⏳ Запуск глобального вайпа: подведение итогов, награждение чемпиона и старт нового сезона...")
    import run_wipe
    ok = run_wipe.perform_wipe()
    if ok:
        safe_reply(message, "✅ Глобальный вайп успешно проведён! Итоги сезона подведены, чемпион награждён, новый сезон открыт.")
    else:
        safe_reply(message, "❌ Ошибка при проведении вайпа. Проверьте логи.")

@bot.message_handler(commands=['road'])
def cmd_road(message):
    thread_id = getattr(message, 'message_thread_id', None)
    handle_road_excursion(message.from_user.id, message.chat.id, message.from_user.username, message.from_user.first_name, thread_id=thread_id)

@bot.message_handler(commands=['water', 'ocean', 'dive'])
def cmd_water(message):
    thread_id = getattr(message, 'message_thread_id', None)
    handle_water_excursion(message.from_user.id, message.chat.id, message.from_user.username, message.from_user.first_name, thread_id=thread_id)

@bot.message_handler(commands=['rt', 'radtown'])
def cmd_radtown(message):
    thread_id = getattr(message, 'message_thread_id', None)
    p = get_or_create_player(message.from_user.id, message.from_user.username, message.from_user.first_name)
    card_used = p["pocket_keycard"]
    success, res = start_player_excursion(message.from_user.id, message.chat.id, "radtown", message.from_user.username, message.from_user.first_name)
    if not success:
        if res != "EMERGENCY":
            safe_reply(message, res)
    else:
        card_note = f"\n🗝 <b>Активирована {RES_NAMES.get(card_used, (card_used, ''))[0]}!</b> Ты открываешь секретную цветную комнату..." if card_used else ""
        send_game_photo(
            message.chat.id,
            "radtown",
            f"☢️ <b>{message.from_user.first_name} в Хазмате проник на территорию РТ!</b>\n\n"
            "Датчик радиации потрескивает, ты обыскиваешь военные ящики и лаборатории...\n"
            f"⏳ Время вылазки: <b>{res // 60} мин.</b>{card_note}\n\n"
            "<i>Будь начеку — в общий чат подан сигнал радиационной тревоги!</i>",
            thread_id=thread_id
        )
        broadcast_radtown_alert(message.from_user.id, card_used=card_used)

@bot.message_handler(commands=['inv', 'inventory'])
def cmd_inventory(message):
    if message.chat.type != "private":
        safe_reply(
            message,
            "👤 <b>Инвентарь и экипировка — это твоя личная тайна!</b>\n\n"
            "Смотреть инвентарь, менять броню и заряжать патроны нужно в личке с ботом:\n"
            "👉 @rustdlkgame_bot"
        )
        return
    thread_id = getattr(message, 'message_thread_id', None)
    show_inventory(message.from_user.id, message.chat.id, thread_id=thread_id)

@bot.message_handler(commands=['heal', 'bandage'])
def cmd_heal(message):
    if message.chat.type != "private":
        safe_reply(message, "🩹 Лечение доступно в личных сообщениях с ботом: @rustdlkgame_bot")
        return

    uid = message.from_user.id
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
    p = c.fetchone()
    if not p:
        conn.close()
        return

    if p["hp"] >= 100:
        conn.close()
        safe_reply(message, "❤️ У тебя уже <b>100 HP</b>, лечение не требуется!")
        return

    c.execute("SELECT excursion_type FROM excursions WHERE user_id = ?", (uid,))
    on_ex = c.fetchone()

    # На базе — бесплатное восстановление у костра
    if not on_ex:
        c.execute("UPDATE players SET hp = 100 WHERE user_id = ?", (uid,))
        conn.commit()
        conn.close()
        safe_reply(message, "❤️ <b>Ты находишься на базе!</b>\nОтдых у костра полностью восстановил твоё здоровье: <b>100 / 100 HP</b>.")
        return

    # На вылазке — используем шприц или бинт
    cur_syr = p["pocket_syringes"]
    cur_band = p["pocket_bandages"]
    if cur_syr > 0:
        new_hp = min(100, p["hp"] + 35)
        c.execute("UPDATE players SET hp = ?, pocket_syringes = pocket_syringes - 1 WHERE user_id = ?", (new_hp, uid))
        conn.commit()
        conn.close()
        safe_reply(message, f"💉 <b>Использован медшприц (+35 HP)!</b>\nТекущее здоровье: <b>{new_hp} / 100 HP</b>.")
    elif cur_band > 0:
        new_hp = min(100, p["hp"] + 15)
        c.execute("UPDATE players SET hp = ?, pocket_bandages = pocket_bandages - 1 WHERE user_id = ?", (new_hp, uid))
        conn.commit()
        conn.close()
        safe_reply(message, f"🩹 <b>Использован бинт (+15 HP)!</b>\nТекущее здоровье: <b>{new_hp} / 100 HP</b>.")
    else:
        conn.close()
        safe_reply(message, f"❌ <b>В карманах нет медицины!</b> У тебя <b>{p['hp']} / 100 HP</b>. Забери лут и вернись на базу или скрафти бинты.")

@bot.message_handler(commands=['craft'])
def cmd_craft(message):
    if message.chat.type != "private":
        safe_reply(message, "🔨 Крафт доступен только в личных сообщениях с ботом: @rustdlkgame_bot")
        return
        
    if is_player_on_excursion(message.from_user.id):
        safe_reply(message, "⛔ Верстаки для крафта находятся дома на базе! Ты сейчас на вылазке.")
        return

    p = get_or_create_player(message.from_user.id, message.from_user.username, message.from_user.first_name)
    wb_lvl = p["workbench_level"]
    text = (
        f"🔨 <b>МЕНЮ КРАФТА ПРЕДМЕТОВ</b>\n\n"
        f"🛠 Твой текущий верстак: <b>Уровень {wb_lvl}</b>\n\n"
        "Выбери категорию для изготовления или изучения чертежей:"
    )
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🛠 Верстаки базы", callback_data="menu_workbench"),
        types.InlineKeyboardButton("🔬 Изучение чертежей", callback_data="menu_research")
    )
    markup.add(
        types.InlineKeyboardButton("🔥 Печь для плавки", callback_data="menu_furnace"),
        types.InlineKeyboardButton("⚡ Электрика (Турель)", callback_data="craft_cat_electric")
    )
    markup.add(
        types.InlineKeyboardButton("🔫 Оружие", callback_data="craft_cat_weapons"),
        types.InlineKeyboardButton("🛡 Броня и сеты", callback_data="craft_cat_armor")
    )
    markup.add(
        types.InlineKeyboardButton("⛏ Инструменты (Кирка/Нож)", callback_data="craft_cat_tools"),
        types.InlineKeyboardButton("🧨 Патроны и Порох", callback_data="craft_cat_ammo")
    )
    markup.add(
        types.InlineKeyboardButton("🩹 Медицина", callback_data="craft_cat_meds"),
        types.InlineKeyboardButton("💣 Взрывчатка для рейдов", callback_data="craft_cat_explosives")
    )
    markup.add(
        types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
    )
    send_chat_msg(message.chat.id, text, reply_markup=markup)

@bot.message_handler(commands=['menu'])
def cmd_menu(message):
    if message.chat.type == "private":
        p = get_or_create_player(message.from_user.id, message.from_user.username, message.from_user.first_name)
        text = f"🏕 <b>Главное меню выживания, {p['first_name']}:</b>\n\nВыбери необходимое действие:"
        send_chat_msg(message.chat.id, text, reply_markup=get_main_menu_markup())
    else:
        text = (
            f"🔫 <b>{message.from_user.first_name}</b> на связи на сервере Rust!\n\n"
            "Выбирай вылазку или отправляйся на охоту прямо здесь:\n"
            "<i>(Личное управление базой, сундуком и инвентарём — строго в личке с ботом)</i>"
        )
        send_chat_msg(message.chat.id, text, reply_markup=get_group_menu_markup(), thread_id=getattr(message, 'message_thread_id', None))

@bot.message_handler(func=lambda msg: msg.text and any(k in msg.text.lower() for k in ["главное меню", "моя база", "база", "инвентарь", "крафт"]))
def handle_persistent_reply_buttons(message):
    txt = message.text.lower()
    if "главное меню" in txt:
        cmd_menu(message)
    elif "моя база" in txt or "база" in txt:
        cmd_base(message)
    elif "инвентарь" in txt:
        cmd_inventory(message)
    elif "крафт" in txt:
        cmd_craft(message)

def show_large_furnace_menu(uid, chat_id, message_id=None):
    now = time.time()
    p = get_or_create_player(uid, "", "")
    has_lf = p["has_large_furnace"] if "has_large_furnace" in p.keys() else 0
    markup = types.InlineKeyboardMarkup(row_width=1)

    if not has_lf:
        conn_lf = database.get_connection()
        st_lf = get_storage_item(uid, "large_furnace", conn=conn_lf)
        conn_lf.close()
        if st_lf > 0:
            text = (
                "🏭 <b>БОЛЬШАЯ ПЕЧЬ (ГОТОВА К УСТАНОВКЕ)</b>\n\n"
                f"У тебя в сундуке базы лежит: <b>{st_lf} шт.</b> Большой печи!\n\n"
                "• Вместимость: огромные партии по <b>500</b> и <b>1000</b> единиц руды.\n"
                "• Скорость плавки: 1.8 сек. на 1 руду (15 мин. на 500 шт., 30 мин. на 1000 шт.).\n"
                "• Позволяет одновременно плавить руду в Малой и Большой печи!\n"
                "• На базе можно установить до <b>2-х Больших печей</b> для параллельной плавки!\n\n"
                "Жми кнопку ниже, чтобы разместить Большую печь на своей базе:"
            )
            markup.add(types.InlineKeyboardButton("🏭 Установить Большую печь на базе", callback_data="install_large_furnace"))
        else:
            text = (
                "🏭 <b>БОЛЬШАЯ ПЕЧЬ НЕ НАЙДЕНА</b>\n\n"
                "Большую печь <b>НЕЛЬЗЯ скрафтить</b> на верстаке!\n"
                "Её можно добыть исключительно как редкий трофей в <b>Красной комнате Радтауна (по красной карте 🔴)</b>.\n"
                "На базе можно установить до <b>2-х Больших печей</b> одновременно!\n\n"
                "<i>Отправляйся на РТ в костюме Хазмат, активируй красную карту и выбей Большую печь для массовой переплавки!</i>"
            )
            markup.add(types.InlineKeyboardButton("⛏ Пойти на вылазку", callback_data="menu_excursions"))
        markup.add(
            types.InlineKeyboardButton("🔥 К Малой печи", callback_data="menu_furnace"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
        if message_id:
            try:
                return bot.edit_message_text(text, chat_id, message_id, reply_markup=markup)
            except Exception:
                pass
        return send_chat_msg(chat_id, text, reply_markup=markup)

    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM large_furnaces WHERE user_id = ? ORDER BY slot ASC", (uid,))
    rows = c.fetchall()
    conn.close()

    slots_data = {}
    for r in rows:
        slots_data[r["slot"]] = dict(r)

    # Статусы слотов
    slots_info = {}
    for s in range(1, has_lf + 1):
        s_data = slots_data.get(s, {"is_burning": 0, "ore_type": None, "ore_in": 0, "wood_in": 0, "start_time": 0, "duration_seconds": 0})
        if s_data["is_burning"]:
            finish = s_data["start_time"] + s_data["duration_seconds"]
            left_sec = max(0, int(finish - now))
            if left_sec > 0:
                slots_info[s] = {"status": "burning", "left": left_sec, "data": s_data}
            else:
                slots_info[s] = {"status": "ready", "left": 0, "data": s_data}
        else:
            slots_info[s] = {"status": "idle", "left": 0, "data": s_data}

    # Ресурсы на складе
    ore_m = get_storage_item(uid, "ore_metal")
    ore_s = get_storage_item(uid, "ore_sulfur")
    ore_h = get_storage_item(uid, "ore_hqm")
    wood_cnt = get_storage_item(uid, "wood")
    st_lf = get_storage_item(uid, "large_furnace")

    # Формируем текст и меню
    if has_lf == 1:
        s1 = slots_info[1]
        if s1["status"] == "burning":
            m_left = s1["left"] // 60
            s_left = s1["left"] % 60
            text = (
                "🏭 <b>БОЛЬШАЯ ПЕЧЬ: ИДЁТ МАССИВНАЯ ПЛАВКА!</b>\n\n"
                f"🔥 В топке: <b>{s1['data']['ore_type']} ({s1['data']['ore_in']} шт.)</b>\n"
                f"🪵 Дров в топке: <b>{s1['data']['wood_in']} ед.</b>\n"
                f"⏳ Осталось ждать: <b>{m_left} мин. {s_left} сек.</b>\n\n"
                "<i>(Большая печь работает в фоне в реальном времени. Можешь спокойно идти на фарм или выходить из игры!)</i>"
            )
            markup.add(types.InlineKeyboardButton("🔄 Обновить статус", callback_data="menu_large_furnace"))
        elif s1["status"] == "ready":
            text = (
                "🏭 <b>БОЛЬШАЯ ПЕЧЬ: ПЛАВКА ПОЛНОСТЬЮ ЗАВЕРШЕНА!</b>\n\n"
                f"Готова гигантская партия: <b>{s1['data']['ore_type']} ({s1['data']['ore_in']} шт.)</b> и тонны угля!\n"
                "Жми кнопку ниже, чтобы забрать ресурсы в сундук базы."
            )
            markup.add(types.InlineKeyboardButton("📥 Забрать готовую плавку в сундук", callback_data="collect_large_furnace_1"))
        else:
            text = (
                "🏭 <b>БОЛЬШАЯ ПЕЧЬ ДЛЯ МАССОВОЙ ПЛАВКИ</b>\n\n"
                "Вместимость: огромные партии по <b>500</b> и <b>1000</b> единиц руды!\n"
                "⏱ <i>Скорость плавки: 1.8 сек. на 1 руду (15 мин. на 500 шт., 30 мин. на 1000 шт.)</i>\n\n"
                f"📦 <b>Твои ресурсы на складе базы:</b>\n"
                f"• 🪵 Дерево: <b>{wood_cnt}</b>\n"
                f"• 🪨 Жел. руда: <b>{ore_m}</b> | Серная руда: <b>{ore_s}</b> | МВК руда: <b>{ore_h}</b>\n\n"
                "<b>Выбери загрузку Большой печи:</b>"
            )
            if ore_m >= 500 and wood_cnt >= 500:
                markup.add(types.InlineKeyboardButton("🔩 Металл: 500 шт. ➔ 15 мин. (-500 дерева)", callback_data="smelt_lf_1_metal_500"))
            if ore_m >= 1000 and wood_cnt >= 1000:
                markup.add(types.InlineKeyboardButton("🔩 Металл: 1000 шт. ➔ 30 мин. (-1000 дерева)", callback_data="smelt_lf_1_metal_1000"))
            if ore_m < 500 or wood_cnt < 500:
                markup.add(types.InlineKeyboardButton("🔩 Металл (нужно от 500 руды и 500 дерева)", callback_data="smelt_lf_none"))

            if ore_s >= 500 and wood_cnt >= 500:
                markup.add(types.InlineKeyboardButton("💥 Сера: 500 шт. ➔ 15 мин. (-500 дерева)", callback_data="smelt_lf_1_sulfur_500"))
            if ore_s >= 1000 and wood_cnt >= 1000:
                markup.add(types.InlineKeyboardButton("💥 Сера: 1000 шт. ➔ 30 мин. (-1000 дерева)", callback_data="smelt_lf_1_sulfur_1000"))
            if ore_s < 500 or wood_cnt < 500:
                markup.add(types.InlineKeyboardButton("💥 Сера (нужно от 500 руды и 500 дерева)", callback_data="smelt_lf_none"))

            if wood_cnt >= 500:
                markup.add(types.InlineKeyboardButton("🖤 Нажечь Угля: 500 дерева ➔ 15 мин.", callback_data="smelt_lf_1_coal_500"))
            if wood_cnt >= 1000:
                markup.add(types.InlineKeyboardButton("🖤 Нажечь Угля: 1000 дерева ➔ 30 мин.", callback_data="smelt_lf_1_coal_1000"))

            if ore_h >= 50 and wood_cnt >= 500:
                markup.add(types.InlineKeyboardButton("🦾 МВК: 50 шт. ➔ 15 мин. (-500 дерева)", callback_data="smelt_lf_1_hqm_50"))
            if ore_h >= 100 and wood_cnt >= 1000:
                markup.add(types.InlineKeyboardButton("🦾 МВК: 100 шт. ➔ 30 мин. (-1000 дерева)", callback_data="smelt_lf_1_hqm_100"))

        if st_lf > 0:
            markup.add(types.InlineKeyboardButton(f"🏭 Установить 2-ю Большую печь ({st_lf} в сундуке)", callback_data="install_large_furnace"))

    else:
        # has_lf == 2
        lines = ["🏭 <b>БОЛЬШИЕ ПЕЧИ БАЗЫ (2 шт.)</b>\n"]
        for s in (1, 2):
            s_info = slots_info[s]
            if s_info["status"] == "burning":
                m_left = s_info["left"] // 60
                s_left = s_info["left"] % 60
                lines.append(f"{'1️⃣' if s == 1 else '2️⃣'} <b>Печь №{s}:</b> 🔥 Плавится <b>{s_info['data']['ore_type']} ({s_info['data']['ore_in']} шт.)</b> — осталось {m_left} мин. {s_left} сек.")
            elif s_info["status"] == "ready":
                lines.append(f"{'1️⃣' if s == 1 else '2️⃣'} <b>Печь №{s}:</b> ✅ <b>ГОТОВА!</b> ({s_info['data']['ore_type']} {s_info['data']['ore_in']} шт. + Уголь)")
            else:
                lines.append(f"{'1️⃣' if s == 1 else '2️⃣'} <b>Печь №{s}:</b> 💤 Свободна (готова к загрузке)")
        lines.append("")

        ready_slots = [s for s in (1, 2) if slots_info[s]["status"] == "ready"]
        if len(ready_slots) == 2:
            markup.add(types.InlineKeyboardButton("📥 Забрать со ВСЕХ печей (в сундук)", callback_data="collect_large_furnace_all"))
        elif len(ready_slots) == 1:
            rs = ready_slots[0]
            markup.add(types.InlineKeyboardButton(f"📥 Забрать из Печи №{rs} ({slots_info[rs]['data']['ore_type']})", callback_data=f"collect_large_furnace_{rs}"))

        burning_slots = [s for s in (1, 2) if slots_info[s]["status"] == "burning"]
        if burning_slots:
            markup.add(types.InlineKeyboardButton("🔄 Обновить статус печей", callback_data="menu_large_furnace"))

        idle_slots = [s for s in (1, 2) if slots_info[s]["status"] == "idle"]
        if idle_slots:
            target_slot = idle_slots[0]
            lines.append(f"📦 <b>Склад базы:</b> 🪵 {wood_cnt} | 🪨 Жел: {ore_m} | Сер: {ore_s} | МВК: {ore_h}\n")
            lines.append(f"⚡ <b>Загрузить свободную Печь №{target_slot}:</b>")

            if ore_m >= 500 and wood_cnt >= 500:
                markup.add(types.InlineKeyboardButton(f"🔩 Металл: 500 шт. ➔ 15 мин. (в Печь №{target_slot})", callback_data=f"smelt_lf_{target_slot}_metal_500"))
            if ore_m >= 1000 and wood_cnt >= 1000:
                markup.add(types.InlineKeyboardButton(f"🔩 Металл: 1000 шт. ➔ 30 мин. (в Печь №{target_slot})", callback_data=f"smelt_lf_{target_slot}_metal_1000"))
            if ore_m < 500 or wood_cnt < 500:
                markup.add(types.InlineKeyboardButton("🔩 Металл (нужно от 500 руды и 500 дерева)", callback_data="smelt_lf_none"))

            if ore_s >= 500 and wood_cnt >= 500:
                markup.add(types.InlineKeyboardButton(f"💥 Сера: 500 шт. ➔ 15 мин. (в Печь №{target_slot})", callback_data=f"smelt_lf_{target_slot}_sulfur_500"))
            if ore_s >= 1000 and wood_cnt >= 1000:
                markup.add(types.InlineKeyboardButton(f"💥 Сера: 1000 шт. ➔ 30 мин. (в Печь №{target_slot})", callback_data=f"smelt_lf_{target_slot}_sulfur_1000"))
            if ore_s < 500 or wood_cnt < 500:
                markup.add(types.InlineKeyboardButton("💥 Сера (нужно от 500 руды и 500 дерева)", callback_data="smelt_lf_none"))

            if wood_cnt >= 500:
                markup.add(types.InlineKeyboardButton(f"🖤 Нажечь Угля: 500 дерева ➔ 15 мин. (№{target_slot})", callback_data=f"smelt_lf_{target_slot}_coal_500"))
            if wood_cnt >= 1000:
                markup.add(types.InlineKeyboardButton(f"🖤 Нажечь Угля: 1000 дерева ➔ 30 мин. (№{target_slot})", callback_data=f"smelt_lf_{target_slot}_coal_1000"))

            if ore_h >= 50 and wood_cnt >= 500:
                markup.add(types.InlineKeyboardButton(f"🦾 МВК: 50 шт. ➔ 15 мин. (№{target_slot})", callback_data=f"smelt_lf_{target_slot}_hqm_50"))
            if ore_h >= 100 and wood_cnt >= 1000:
                markup.add(types.InlineKeyboardButton(f"🦾 МВК: 100 шт. ➔ 30 мин. (№{target_slot})", callback_data=f"smelt_lf_{target_slot}_hqm_100"))
        else:
            if not ready_slots:
                lines.append("🔥 <i>Обе печи сейчас загружены и работают на полную мощность!</i>")

        text = "\n".join(lines)

    markup.add(
        types.InlineKeyboardButton("🔥 К Малой печи (до 200 ед.)", callback_data="menu_furnace"),
        types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
    )
    if message_id:
        try:
            return bot.edit_message_text(text, chat_id, message_id, reply_markup=markup)
        except Exception:
            pass
    return send_chat_msg(chat_id, text, reply_markup=markup)

def render_research_menu(uid, selected_tier=None):
    """Отображение стола исследований чертежей (Т1, Т2, Т3)"""
    p = get_or_create_player(uid, "", "")
    wb_lvl = p["workbench_level"]
    c_scrap = get_storage_item(uid, "scrap")
    user_bps = database.get_user_blueprints(uid)
    markup = types.InlineKeyboardMarkup(row_width=1)

    t1_bps = config.BLUEPRINT_TREE.get(1, [])
    t2_bps = config.BLUEPRINT_TREE.get(2, [])
    t3_bps = config.BLUEPRINT_TREE.get(3, [])

    t1_unlocked = sum(1 for b in t1_bps if b["id"] in user_bps)
    t2_unlocked = sum(1 for b in t2_bps if b["id"] in user_bps)
    t3_unlocked = sum(1 for b in t3_bps if b["id"] in user_bps)

    if selected_tier is None:
        text = (
            f"🔬 <b>СТОЛ ИССЛЕДОВАНИЙ ЧЕРТЕЖЕЙ</b>\n\n"
            f"🛠 Твой верстак: <b>{'Без верстака' if wb_lvl == 0 else f'Уровень {wb_lvl}'}</b>\n"
            f"⚙️ Скрапа в сундуке базы: <b>{c_scrap} шт.</b>\n\n"
            f"<i>Чертежи изучаются за скрап навсегда (до глобального вайпа острова). "
            f"Изучив чертёж, ты сможешь крафтить предмет в любом количестве!</i>\n\n"
            f"<b>Уровни исследований:</b>\n"
            f"• <b>Верстак 1 уровня:</b> изучено {t1_unlocked}/{len(t1_bps)}\n"
            f"• <b>Верстак 2 уровня:</b> изучено {t2_unlocked}/{len(t2_bps)} {'(🔒 Нужен Верстак Т2)' if wb_lvl < 2 else ''}\n"
            f"• <b>Верстак 3 уровня:</b> изучено {t3_unlocked}/{len(t3_bps)} {'(🔒 Нужен Верстак Т3)' if wb_lvl < 3 else ''}\n"
        )
        markup.add(types.InlineKeyboardButton(f"🔬 Чертежи Т1 ({t1_unlocked}/{len(t1_bps)})", callback_data="research_tier_1"))
        if wb_lvl >= 2:
            markup.add(types.InlineKeyboardButton(f"🔬 Чертежи Т2 ({t2_unlocked}/{len(t2_bps)})", callback_data="research_tier_2"))
        else:
            markup.add(types.InlineKeyboardButton("🔒 Чертежи Т2 (Нужен Верстак Т2)", callback_data="need_wb_2_alert"))

        if wb_lvl >= 3:
            markup.add(types.InlineKeyboardButton(f"🔬 Чертежи Т3 ({t3_unlocked}/{len(t3_bps)})", callback_data="research_tier_3"))
        else:
            markup.add(types.InlineKeyboardButton("🔒 Чертежи Т3 (Нужен Верстак Т3)", callback_data="need_wb_3_alert"))

        markup.add(types.InlineKeyboardButton("🛠 К Верстакам базы", callback_data="menu_workbench"))
        markup.add(types.InlineKeyboardButton("🔨 В меню крафта", callback_data="menu_craft"))
        markup.add(types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main"))
        return text, markup

    tier_items = config.BLUEPRINT_TREE.get(selected_tier, [])
    tier_unlocked = sum(1 for b in tier_items if b["id"] in user_bps)

    text = (
        f"🔬 <b>ИЗУЧЕНИЕ ЧЕРТЕЖЕЙ (ВЕРСТАК Т{selected_tier})</b>\n\n"
        f"🛠 Твой верстак: <b>{'Без верстака' if wb_lvl == 0 else f'Уровень {wb_lvl}'}</b>\n"
        f"⚙️ Скрапа в сундуке базы: <b>{c_scrap} шт.</b>\n"
        f"Прогресс ветки: <b>{tier_unlocked} / {len(tier_items)}</b>\n\n"
    )

    for item in tier_items:
        i_id = item["id"]
        i_name = item["name"]
        i_cost = item["cost"]
        i_desc = item.get("desc", "")
        is_learned = i_id in user_bps

        if is_learned:
            text += f"• ✅ <b>{i_name}</b> — <i>Изучено</i>\n"
            markup.add(types.InlineKeyboardButton(f"✅ {i_name} (Изучено)", callback_data=f"bp_info_{i_id}"))
        else:
            text += f"• 🔒 <b>{i_name}</b> — {i_cost} ⚙️ ({i_desc})\n"
            if wb_lvl < selected_tier:
                markup.add(types.InlineKeyboardButton(f"🔒 {i_name} (Нужен Верстак Т{selected_tier})", callback_data=f"need_wb_{selected_tier}_alert"))
            elif c_scrap >= i_cost:
                markup.add(types.InlineKeyboardButton(f"🔬 Изучить {i_name} ({i_cost} ⚙️)", callback_data=f"do_learn_bp_{i_id}"))
            else:
                markup.add(types.InlineKeyboardButton(f"❌ {i_name} ({c_scrap}/{i_cost} ⚙️)", callback_data=f"no_scrap_alert_{i_cost}"))

    markup.add(types.InlineKeyboardButton("🔙 К списку уровней", callback_data="menu_research"))
    markup.add(types.InlineKeyboardButton("🔨 В меню крафта", callback_data="menu_craft"))
    return text, markup

def render_craft_ammo_menu(uid):
    p = get_or_create_player(uid, "", "")
    wb_lvl = p["workbench_level"]
    user_bps = database.get_user_blueprints(uid)
    text = (
        f"🧨 <b>КРАФТ ПАТРОНОВ И ПОРОХА (Твой Верстак: Т{wb_lvl})</b>\n\n"
        "<i>Выбирай разовый крафт (+10 шт.) или жми «⚡ НА ВСЁ», чтобы изготовить максимум за один клик!</i>\n\n"
    )
    markup = types.InlineKeyboardMarkup(row_width=2)

    for am_key, am_info in config.AMMO_RECIPES.items():
        req_wb = am_info.get("tier", 0)
        bp_info = config.get_blueprint_info(am_key)
        is_learned = True if not bp_info else (am_key in user_bps)
        wb_ok = wb_lvl >= req_wb

        cost_parts = []
        batches_list = []
        for r_k, r_amt in am_info["craft_cost"].items():
            r_title = RES_NAMES.get(r_k, (r_k, ""))[0]
            avail = get_storage_item(uid, r_k)
            cost_parts.append(f"{r_title}: <b>{avail}/{r_amt}</b>")
            batches_list.append(avail // r_amt)

        max_batches = min(batches_list) if batches_list else 0
        max_units = max_batches * 10
        short_name = {
            "gunpowder": "🧨 Порох",
            "ammo_arrows": "🏹 Стрелы",
            "ammo_pistol": "🔫 9мм",
            "ammo_556": "🎯 5.56",
            "ammo_harpoon": "🔱 Стрелы для гарпуна"
        }.get(am_key, am_info.get("name", am_key).split(" — ")[0])

        if not is_learned:
            status_bp = f" (🔒 Нужен чертёж, {bp_info['cost']} ⚙️)"
        elif not wb_ok:
            status_bp = f" (🔒 Нужен Верстак Т{req_wb})"
        elif max_batches > 0:
            status_bp = f" <i>(макс: +{max_units})</i>"
        else:
            status_bp = ""

        text += f"• <b>{short_name}</b>{status_bp}:\n  Стоимость (+10 шт.): {', '.join(cost_parts)}\n\n"

        if not is_learned:
            markup.add(types.InlineKeyboardButton(f"🔒 {short_name} (Нужен чертёж {bp_info['cost']} ⚙️)", callback_data=f"no_bp_alert_{am_key}"))
        elif not wb_ok:
            markup.add(types.InlineKeyboardButton(f"🔒 {short_name} (Нужен Верстак Т{req_wb})", callback_data="menu_workbench"))
        elif max_batches >= 2:
            markup.row(
                types.InlineKeyboardButton(f"🔨 {short_name} (+10)", callback_data=f"do_craft_am_{am_key}"),
                types.InlineKeyboardButton(f"⚡ {short_name} НА ВСЁ (+{max_units})", callback_data=f"do_craft_amall_{am_key}")
            )
        elif max_batches == 1:
            markup.add(types.InlineKeyboardButton(f"🔨 {short_name} (+10 шт.)", callback_data=f"do_craft_am_{am_key}"))
        else:
            markup.add(types.InlineKeyboardButton(f"❌ {short_name} (Мало ресурсов)", callback_data="menu_chest"))

    markup.add(types.InlineKeyboardButton("🔙 Назад в меню крафта", callback_data="menu_craft"))
    return text, markup

# ОБРАБОТЧИК INLINE-КНОПОК
@bot.callback_query_handler(func=lambda call: True)
def on_callback_query(call):
    uid = call.from_user.id
    
    # Обработка кнопки проверки членства в группе DILDOKI
    if call.data == "check_membership":
        if is_user_community_member(uid):
            bot.answer_callback_query(call.id, "✅ Членство подтверждено! Добро пожаловать на остров!", show_alert=True)
            text = (
                f"🌲 <b>Добро пожаловать на остров Rust, {call.from_user.first_name}!</b>\n\n"
                "Твой доступ успешно активирован. Быстрые разделы закреплены под строкой сообщения 👇"
            )
            bot.send_message(call.message.chat.id, "🏕 <b>Остров Rust разблокирован!</b>", reply_markup=get_persistent_reply_keyboard())
            bot.send_message(call.message.chat.id, text, reply_markup=get_main_menu_markup())
            try:
                bot.delete_message(call.message.chat.id, call.message.message_id)
            except Exception:
                pass
        else:
            bot.answer_callback_query(call.id, "❌ Ты ещё не вступил в группу DILDOKI! Перейди по ссылке и нажми «Вступить».", show_alert=True)
        return

    p = get_or_create_player(uid, call.from_user.username, call.from_user.first_name)
    now = time.time()
    
    # Защита приватных данных: если кнопка инвентаря, сундука, базы или крафта нажата в группе
    private_prefixes = ("set_armor_", "set_weapon_", "set_keycard_", "set_pickaxe_", "set_knife_", "smelt_", "craft_cat_", "do_craft_", "ammo_take_", "ammo_drop_", "collect_large_", "do_learn_bp_", "research_tier_")
    private_callbacks = {
        "menu_inventory", "restock_ammo", "ammo_management_menu", "restock_meds", "quick_restock", "use_meds",
        "equip_armor_menu", "equip_weapon_menu", "equip_keycard_menu",
        "equip_tools_menu", "equip_pickaxe_menu", "equip_knife_menu",
        "menu_base", "cabinet_fill", "upgrade_base", "install_turret", "fill_turret_ammo",
        "menu_chest", "menu_furnace", "menu_large_furnace", "install_large_furnace", "collect_large_furnace", "menu_craft", "craft_cat_tools",
        "menu_workbench", "menu_research"
    }
    if call.message.chat.type != "private":
        if call.data in private_callbacks or call.data.startswith(private_prefixes):
            bot.answer_callback_query(
                call.id,
                "🔒 Инвентарь, склад и база доступны только в личке с ботом @rustdlkgame_bot, чтобы не раскрывать твой лут!",
                show_alert=True
            )
            return

    # Защита от действий на базе во время вылазок (смена брони/оружия, пополнение карманов, сундук, крафт)
    base_only_prefixes = (
        "set_armor_", "set_weapon_", "set_keycard_", "set_pickaxe_", "set_knife_",
        "ammo_take_", "ammo_drop_", "smelt_", "craft_cat_", "do_craft_", "collect_large_",
        "do_learn_bp_", "research_tier_"
    )
    base_only_callbacks = {
        "restock_ammo", "ammo_management_menu", "restock_meds", "quick_restock",
        "equip_armor_menu", "equip_weapon_menu", "equip_keycard_menu",
        "equip_tools_menu", "equip_pickaxe_menu", "equip_knife_menu",
        "menu_chest", "menu_furnace", "menu_large_furnace", "install_large_furnace", "collect_large_furnace",
        "menu_craft", "craft_cat_tools", "cabinet_fill", "upgrade_base", "install_turret", "fill_turret_ammo",
        "menu_workbench", "menu_research"
    }
    if is_player_on_excursion(uid):
        if call.data in base_only_callbacks or call.data.startswith(base_only_prefixes):
            try:
                bot.answer_callback_query(
                    call.id,
                    "⛔ Ты находишься на вылазке! Смена экипировки, крафт и доступ к сундуку базы возможны только дома.",
                    show_alert=True
                )
            except Exception:
                pass
            return

    # 0. Меню инвентаря
    if call.data == "menu_inventory":
        show_inventory(uid, call.message.chat.id, call.message.message_id, is_edit=True)
        return

    # Пополнение только патронов
    if call.data == "restock_ammo":
        conn = database.get_connection()
        try:
            c = conn.cursor()
            c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
            p = c.fetchone()
            
            ammo_msgs = []
            cur_arr = p["pocket_arrows"] if "pocket_arrows" in p.keys() else 0
            need_arr = max(0, 30 - cur_arr)
            avail_arr = get_storage_item(uid, "ammo_arrows", conn=conn)
            add_arr = min(need_arr, avail_arr)
            if add_arr > 0:
                add_storage_item(uid, "ammo_arrows", -add_arr, conn=conn)
                c.execute("UPDATE players SET pocket_arrows = pocket_arrows + ? WHERE user_id = ?", (add_arr, uid))
                ammo_msgs.append(f"стрелы (+{add_arr} шт.)")

            cur_p = p["pocket_pistol_ammo"]
            need_p = max(0, 60 - cur_p)
            avail_p = get_storage_item(uid, "ammo_pistol", conn=conn)
            add_p = min(need_p, avail_p)
            if add_p > 0:
                add_storage_item(uid, "ammo_pistol", -add_p, conn=conn)
                c.execute("UPDATE players SET pocket_pistol_ammo = pocket_pistol_ammo + ? WHERE user_id = ?", (add_p, uid))
                ammo_msgs.append(f"пистолетные (+{add_p} шт.)")
                
            cur_r = p["pocket_rifle_ammo"]
            need_r = max(0, 60 - cur_r)
            avail_r = get_storage_item(uid, "ammo_556", conn=conn)
            add_r = min(need_r, avail_r)
            if add_r > 0:
                add_storage_item(uid, "ammo_556", -add_r, conn=conn)
                c.execute("UPDATE players SET pocket_rifle_ammo = pocket_rifle_ammo + ? WHERE user_id = ?", (add_r, uid))
                ammo_msgs.append(f"5.56 мм (+{add_r} шт.)")
                
            conn.commit()
            
            # Проверяем, есть ли боезапас к текущему оружию
            warn_line = ""
            w_info = config.WEAPONS.get(p["equipped_weapon"])
            if w_info:
                req_t = w_info["ammo_type"]
                total_r = cur_r + add_r
                total_p = cur_p + add_p
                total_arr = cur_arr + add_arr
                if req_t == "5.56" and total_r == 0:
                    warn_line = "\n\n⚠️ ВНИМАНИЕ: Для твоего АК-47 нет патронов 5.56 мм на складе! Скрафти их в /craft, иначе в бою пойдёшь на кулаках!"
                elif req_t == "pistol" and total_p == 0:
                    warn_line = "\n\n⚠️ ВНИМАНИЕ: Для твоего оружия (ПЭшка/Револьвер/СМГ) нет 9мм патронов на складе! Скрафти их в /craft!"
                elif req_t == "arrows" and total_arr == 0:
                    warn_line = "\n\n⚠️ ВНИМАНИЕ: Для твоего лука нет стрел на складе! Скрафти их в /craft!"

            if ammo_msgs:
                bot.answer_callback_query(call.id, f"🎯 Взяты боеприпасы: {', '.join(ammo_msgs)}!{warn_line}", show_alert=True)
            else:
                w_info = config.WEAPONS.get(p["equipped_weapon"])
                req_t = w_info["ammo_type"] if w_info else None
                
                if req_t == "pistol":
                    if cur_p >= 60:
                        bot.answer_callback_query(call.id, f"🎯 Твои карманы уже под завязку забиты 9мм патронами ({cur_p} из 60 шт.)! Больше с собой унести нельзя.{warn_line}", show_alert=True)
                    else:
                        bot.answer_callback_query(call.id, f"❌ На складе базы закончились 9мм патроны! Скрафти их в /craft.{warn_line}", show_alert=True)
                elif req_t == "5.56":
                    if cur_r >= 60:
                        bot.answer_callback_query(call.id, f"🎯 Твои карманы уже под завязку забиты патронами 5.56 мм ({cur_r} из 60 шт.)! Больше с собой унести нельзя.{warn_line}", show_alert=True)
                    else:
                        bot.answer_callback_query(call.id, f"❌ На складе базы закончились патроны 5.56 мм! Скрафти их в /craft.{warn_line}", show_alert=True)
                elif req_t == "arrows":
                    if cur_arr >= 30:
                        bot.answer_callback_query(call.id, f"🎯 Колчан уже полон стрел ({cur_arr} из 30 шт.)! Больше с собой унести нельзя.{warn_line}", show_alert=True)
                    else:
                        bot.answer_callback_query(call.id, f"❌ На складе базы закончились стрелы! Скрафти их в /craft.{warn_line}", show_alert=True)
                else:
                    if cur_p >= 60 or cur_r >= 60 or cur_arr >= 30:
                        bot.answer_callback_query(call.id, f"🎯 Карманы уже полны боеприпасов!{warn_line}", show_alert=True)
                    else:
                        bot.answer_callback_query(call.id, f"❌ На складе базы нет подходящих патронов или стрел!{warn_line}", show_alert=True)
        finally:
            conn.close()
            
        show_inventory(uid, call.message.chat.id, call.message.message_id, is_edit=True)
        return

    # Меню управления боеприпасами (Взять / Скинуть патроны с лимитом до 300 шт.)
    if call.data == "ammo_management_menu":
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
        p = c.fetchone()
        
        st_arr = get_storage_item(uid, "ammo_arrows", conn=conn)
        st_h = get_storage_item(uid, "ammo_harpoon", conn=conn)
        st_p = get_storage_item(uid, "ammo_pistol", conn=conn)
        st_r = get_storage_item(uid, "ammo_556", conn=conn)
        conn.close()
        
        cur_arr = p["pocket_arrows"] if "pocket_arrows" in p.keys() else 0
        cur_h = p["pocket_harpoon"] if "pocket_harpoon" in p.keys() else 0
        cur_p = p["pocket_pistol_ammo"]
        cur_r = p["pocket_rifle_ammo"]
        
        w_info = config.WEAPONS.get(p["equipped_weapon"])
        w_line = f"🔫 В руках: <b>{w_info['name']}</b> (требуются: <b>{w_info['ammo_name']}</b>)" if w_info else "👊 В руках оружие не экипировано (голые кулаки)"
        
        text = (
            "🎯 <b>УПРАВЛЕНИЕ БОЕПРИПАСАМИ:</b>\n\n"
            f"{w_line}\n\n"
            f"<i>Вместимость карманов: до 300 шт. каждого калибра. Нажимай кнопки, чтобы переложить патроны между складом и карманами:</i>\n\n"
            f"🏹 <b>Стрелы (к Луку):</b>\n"
            f"• В кармане: <b>{cur_arr} / 300 шт.</b> | На складе: <b>{st_arr} шт.</b>\n\n"
            f"🔱 <b>Гарпунные стрелы (к Гарпуну):</b>\n"
            f"• В кармане: <b>{cur_h} / 300 шт.</b> | На складе: <b>{st_h} шт.</b>\n\n"
            f"🔫 <b>Пистолетные 9мм (к Револьверу / ПЭшке / СМГ):</b>\n"
            f"• В кармане: <b>{cur_p} / 300 шт.</b> | На складе: <b>{st_p} шт.</b>\n\n"
            f"🎯 <b>Патроны 5.56 мм (к АК-47 / по Вертолёту):</b>\n"
            f"• В кармане: <b>{cur_r} / 300 шт.</b> | На складе: <b>{st_r} шт.</b>\n\n"
            "⚠️ <i>Осторожно: если взять с собой неподходящие патроны или забыть их на базе — в перестрелке придётся драться на кулаках!</i>"
        )
        markup = types.InlineKeyboardMarkup(row_width=3)
        # Стрелы
        markup.row(
            types.InlineKeyboardButton("🏹 +50", callback_data="ammo_take_arrows_50"),
            types.InlineKeyboardButton("🏹 +100", callback_data="ammo_take_arrows_100"),
            types.InlineKeyboardButton("🏹 Взять всё", callback_data="ammo_take_arrows_all")
        )
        markup.row(
            types.InlineKeyboardButton("🏹 -50", callback_data="ammo_drop_arrows_50"),
            types.InlineKeyboardButton("🏹 Скинуть все стрелы", callback_data="ammo_drop_arrows_all")
        )
        # Гарпунные стрелы
        markup.row(
            types.InlineKeyboardButton("🔱 +10", callback_data="ammo_take_harpoon_10"),
            types.InlineKeyboardButton("🔱 +25", callback_data="ammo_take_harpoon_25"),
            types.InlineKeyboardButton("🔱 Взять всё", callback_data="ammo_take_harpoon_all")
        )
        markup.row(
            types.InlineKeyboardButton("🔱 -10", callback_data="ammo_drop_harpoon_10"),
            types.InlineKeyboardButton("🔱 Скинуть все гарпуны", callback_data="ammo_drop_harpoon_all")
        )
        # Пистолетные
        markup.row(
            types.InlineKeyboardButton("🔫 +50", callback_data="ammo_take_pistol_50"),
            types.InlineKeyboardButton("🔫 +100", callback_data="ammo_take_pistol_100"),
            types.InlineKeyboardButton("🔫 Взять всё", callback_data="ammo_take_pistol_all")
        )
        markup.row(
            types.InlineKeyboardButton("🔫 -50", callback_data="ammo_drop_pistol_50"),
            types.InlineKeyboardButton("🔫 Скинуть все 9мм", callback_data="ammo_drop_pistol_all")
        )
        # 5.56
        markup.row(
            types.InlineKeyboardButton("🎯 +50", callback_data="ammo_take_rifle_50"),
            types.InlineKeyboardButton("🎯 +100", callback_data="ammo_take_rifle_100"),
            types.InlineKeyboardButton("🎯 Взять всё", callback_data="ammo_take_rifle_all")
        )
        markup.row(
            types.InlineKeyboardButton("🎯 -50", callback_data="ammo_drop_rifle_50"),
            types.InlineKeyboardButton("🎯 Скинуть все 5.56", callback_data="ammo_drop_rifle_all")
        )
        markup.row(
            types.InlineKeyboardButton("🔙 Назад в инвентарь", callback_data="menu_inventory")
        )
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    # Обработка добавления / сброса патронов
    if call.data.startswith("ammo_take_") or call.data.startswith("ammo_drop_"):
        parts = call.data.split("_")
        act = parts[1] # take or drop
        a_type = parts[2] # arrows, pistol, rifle
        amt_str = parts[3] # 50, 100, all
        
        if a_type == "arrows":
            res_key = "ammo_arrows"
            pocket_col = "pocket_arrows"
        elif a_type == "harpoon":
            res_key = "ammo_harpoon"
            pocket_col = "pocket_harpoon"
        elif a_type == "pistol":
            res_key = "ammo_pistol"
            pocket_col = "pocket_pistol_ammo"
        else:
            res_key = "ammo_556"
            pocket_col = "pocket_rifle_ammo"
        
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
        p = c.fetchone()
        
        cur_pocket = p[pocket_col] if pocket_col in p.keys() else 0
        st_avail = get_storage_item(uid, res_key, conn=conn)
        
        if act == "take":
            max_can_take = max(0, 300 - cur_pocket)
            if max_can_take <= 0:
                conn.close()
                bot.answer_callback_query(call.id, "❌ Карман уже полон (максимум 300 шт.)!", show_alert=True)
                return
            if st_avail <= 0:
                conn.close()
                bot.answer_callback_query(call.id, f"❌ На складе базы нет этих патронов! Скрафти их в /craft.", show_alert=True)
                return
            req_amt = max_can_take if amt_str == "all" else min(int(amt_str), max_can_take)
            actual_take = min(req_amt, st_avail)
            if actual_take > 0:
                add_storage_item(uid, res_key, -actual_take, conn=conn)
                c.execute(f"UPDATE players SET {pocket_col} = {pocket_col} + ? WHERE user_id = ?", (actual_take, uid))
                conn.commit()
                bot.answer_callback_query(call.id, f"✅ Взято в карман: +{actual_take} шт.")
        else: # drop
            if cur_pocket <= 0:
                conn.close()
                bot.answer_callback_query(call.id, "❌ В кармане пусто, нечего скидывать!", show_alert=True)
                return
            actual_drop = cur_pocket if amt_str == "all" else min(int(amt_str), cur_pocket)
            if actual_drop > 0:
                add_storage_item(uid, res_key, actual_drop, conn=conn)
                c.execute(f"UPDATE players SET {pocket_col} = {pocket_col} - ? WHERE user_id = ?", (actual_drop, uid))
                conn.commit()
                bot.answer_callback_query(call.id, f"✅ Сброшено в сундук: -{actual_drop} шт.")
        conn.close()
        
        # Обновляем меню управления боеприпасами
        call.data = "ammo_management_menu"
        on_callback_query(call)
        return

    # Пополнение медицины
    if call.data == "restock_meds":
        conn = database.get_connection()
        try:
            c = conn.cursor()
            c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
            p = c.fetchone()
            
            cur_band = p["pocket_bandages"]
            need_band = max(0, 2 - cur_band)
            avail_band = get_storage_item(uid, "bandage", conn=conn)
            add_band = min(need_band, avail_band)
            if add_band > 0:
                add_storage_item(uid, "bandage", -add_band, conn=conn)
                c.execute("UPDATE players SET pocket_bandages = pocket_bandages + ? WHERE user_id = ?", (add_band, uid))
                
            cur_syr = p["pocket_syringes"]
            need_syr = max(0, 1 - cur_syr)
            avail_syr = get_storage_item(uid, "syringe", conn=conn)
            add_syr = min(need_syr, avail_syr)
            if add_syr > 0:
                add_storage_item(uid, "syringe", -add_syr, conn=conn)
                c.execute("UPDATE players SET pocket_syringes = pocket_syringes + ? WHERE user_id = ?", (add_syr, uid))
                
            conn.commit()
            if add_band > 0 or add_syr > 0:
                bot.answer_callback_query(call.id, f"🩹 Медицина добрана: бинты (+{add_band}), шприцы (+{add_syr})!", show_alert=True)
            else:
                bot.answer_callback_query(call.id, "🩹 Карманы уже забиты медициной (макс 2 бинта, 1 шприц)!", show_alert=True)
        finally:
            conn.close()
            
        show_inventory(uid, call.message.chat.id, call.message.message_id, is_edit=True)
        return

    # Быстрое пополнение всего кармана (патроны + медицина)
    if call.data == "quick_restock":
        conn = database.get_connection()
        try:
            c = conn.cursor()
            c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
            p = c.fetchone()
            
            cur_band = p["pocket_bandages"]
            need_band = max(0, 2 - cur_band)
            avail_band = get_storage_item(uid, "bandage", conn=conn)
            add_band = min(need_band, avail_band)
            if add_band > 0:
                add_storage_item(uid, "bandage", -add_band, conn=conn)
                c.execute("UPDATE players SET pocket_bandages = pocket_bandages + ? WHERE user_id = ?", (add_band, uid))
                
            cur_syr = p["pocket_syringes"]
            need_syr = max(0, 1 - cur_syr)
            avail_syr = get_storage_item(uid, "syringe", conn=conn)
            add_syr = min(need_syr, avail_syr)
            if add_syr > 0:
                add_storage_item(uid, "syringe", -add_syr, conn=conn)
                c.execute("UPDATE players SET pocket_syringes = pocket_syringes + ? WHERE user_id = ?", (add_syr, uid))
                
            ammo_msgs = []
            cur_arr = p["pocket_arrows"] if "pocket_arrows" in p.keys() else 0
            need_arr = max(0, 30 - cur_arr)
            avail_arr = get_storage_item(uid, "ammo_arrows", conn=conn)
            add_arr = min(need_arr, avail_arr)
            if add_arr > 0:
                add_storage_item(uid, "ammo_arrows", -add_arr, conn=conn)
                c.execute("UPDATE players SET pocket_arrows = pocket_arrows + ? WHERE user_id = ?", (add_arr, uid))
                ammo_msgs.append(f"стрелы (+{add_arr})")

            cur_p = p["pocket_pistol_ammo"]
            need_p = max(0, 60 - cur_p)
            avail_p = get_storage_item(uid, "ammo_pistol", conn=conn)
            add_p = min(need_p, avail_p)
            if add_p > 0:
                add_storage_item(uid, "ammo_pistol", -add_p, conn=conn)
                c.execute("UPDATE players SET pocket_pistol_ammo = pocket_pistol_ammo + ? WHERE user_id = ?", (add_p, uid))
                ammo_msgs.append(f"9мм (+{add_p})")
                
            cur_r = p["pocket_rifle_ammo"]
            need_r = max(0, 60 - cur_r)
            avail_r = get_storage_item(uid, "ammo_556", conn=conn)
            add_r = min(need_r, avail_r)
            if add_r > 0:
                add_storage_item(uid, "ammo_556", -add_r, conn=conn)
                c.execute("UPDATE players SET pocket_rifle_ammo = pocket_rifle_ammo + ? WHERE user_id = ?", (add_r, uid))
                ammo_msgs.append(f"5.56 (+{add_r})")

            cur_h = p["pocket_harpoon"] if "pocket_harpoon" in p.keys() else 0
            need_h = max(0, 30 - cur_h)
            avail_h = get_storage_item(uid, "ammo_harpoon", conn=conn)
            add_h = min(need_h, avail_h)
            if add_h > 0:
                add_storage_item(uid, "ammo_harpoon", -add_h, conn=conn)
                c.execute("UPDATE players SET pocket_harpoon = pocket_harpoon + ? WHERE user_id = ?", (add_h, uid))
                ammo_msgs.append(f"гарпуны (+{add_h})")
                
            conn.commit()
            
            warn_line = ""
            w_info = config.WEAPONS.get(p["equipped_weapon"])
            if w_info:
                req_t = w_info["ammo_type"]
                total_r = cur_r + add_r
                total_p = cur_p + add_p
                total_arr = cur_arr + add_arr
                total_h = cur_h + add_h
                if req_t == "5.56" and total_r == 0:
                    warn_line = "\n\n⚠️ ВНИМАНИЕ: Для твоего АК-47 нет патронов 5.56 мм! Скрафти их в /craft!"
                elif req_t == "pistol" and total_p == 0:
                    warn_line = "\n\n⚠️ ВНИМАНИЕ: Для твоего оружия (ПЭшка/Револьвер/СМГ) нет 9мм патронов! Скрафти их в /craft!"
                elif req_t == "arrows" and total_arr == 0:
                    warn_line = "\n\n⚠️ ВНИМАНИЕ: Для твоего лука нет стрел! Скрафти их в /craft!"
                elif req_t == "harpoon" and total_h == 0:
                    warn_line = "\n\n⚠️ ВНИМАНИЕ: Для твоего гарпуна нет гарпунных стрел! Скрафти их в /craft!"

            if add_band > 0 or add_syr > 0 or ammo_msgs:
                ammo_str = f", боеприпасы: {', '.join(ammo_msgs)}" if ammo_msgs else ""
                bot.answer_callback_query(call.id, f"✅ Снаряжение пополнено: бинты (+{add_band}), шприцы (+{add_syr}){ammo_str}!{warn_line}", show_alert=True)
            else:
                bot.answer_callback_query(call.id, f"🎯 Твои карманы уже под завязку полны патронов и медицины!{warn_line}", show_alert=True)
        finally:
            conn.close()
            
        show_inventory(uid, call.message.chat.id, call.message.message_id, is_edit=True)
        return

    # Использование медицины (бинт / шприц / отдых на базе)
    if call.data == "use_meds":
        conn = database.get_connection()
        try:
            c = conn.cursor()
            c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
            p = c.fetchone()
            if p["hp"] >= 100:
                bot.answer_callback_query(call.id, "❤️ Твоё здоровье уже 100%!", show_alert=True)
                show_inventory(uid, call.message.chat.id, call.message.message_id, is_edit=True)
                return

            c.execute("SELECT excursion_type FROM excursions WHERE user_id = ?", (uid,))
            on_ex = c.fetchone()

            # Если игрок находится на базе (не на вылазке) — уют дома и костёр лечат бесплатно до 100 HP
            if not on_ex:
                c.execute("UPDATE players SET hp = 100 WHERE user_id = ?", (uid,))
                conn.commit()
                bot.answer_callback_query(call.id, "❤️ Уют базы и костёр восстановили твоё здоровье до 100 HP!", show_alert=True)
                show_inventory(uid, call.message.chat.id, call.message.message_id, is_edit=True)
                return

            # Если на вылазке/фарме — тратим шприц или бинт из карманов
            cur_syr = p["pocket_syringes"]
            cur_band = p["pocket_bandages"]
            if cur_syr > 0:
                new_hp = min(100, p["hp"] + 35)
                c.execute("UPDATE players SET hp = ?, pocket_syringes = pocket_syringes - 1 WHERE user_id = ?", (new_hp, uid))
                conn.commit()
                bot.answer_callback_query(call.id, f"💉 Ты вколол медшприц (+35 HP)! Здоровье: {new_hp}/100 HP", show_alert=True)
            elif cur_band > 0:
                new_hp = min(100, p["hp"] + 15)
                c.execute("UPDATE players SET hp = ?, pocket_bandages = pocket_bandages - 1 WHERE user_id = ?", (new_hp, uid))
                conn.commit()
                bot.answer_callback_query(call.id, f"🩹 Ты наложил бинт (+15 HP)! Здоровье: {new_hp}/100 HP", show_alert=True)
            else:
                bot.answer_callback_query(call.id, f"❌ В карманах нет медицины! (HP: {p['hp']}/100). Вернись на базу или скрафти бинты.", show_alert=True)
                return
        finally:
            conn.close()

        show_inventory(uid, call.message.chat.id, call.message.message_id, is_edit=True)
        return

    # Выбор брони
    if call.data == "equip_armor_menu":
        markup = types.InlineKeyboardMarkup(row_width=1)
        for a_key, a_info in config.ARMOR_SETS.items():
            if a_key == "naked":
                markup.add(types.InlineKeyboardButton("👕 Голышом (снять броню)", callback_data="set_armor_naked"))
            else:
                has_cnt = get_storage_item(uid, a_key)
                is_equipped = (p["equipped_armor"] == a_key or (p["equipped_armor"] and f"armor_{p['equipped_armor']}" == a_key))
                if has_cnt > 0 or is_equipped:
                    active_label = " (Надето)" if is_equipped else f" ({has_cnt} в сундуке)"
                    markup.add(types.InlineKeyboardButton(f"🛡 {a_info['name']}{active_label}", callback_data=f"set_armor_{a_key}"))
        markup.add(types.InlineKeyboardButton("🔙 Назад в инвентарь", callback_data="menu_inventory"))
        safe_edit_message(call, "🛡 <b>Выбери комплект брони для экипировки:</b>", reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("set_armor_"):
        chosen_armor = call.data.replace("set_armor_", "")
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT equipped_armor FROM players WHERE user_id = ?", (uid,))
        p_row = c.fetchone()
        cur_a = p_row["equipped_armor"] if p_row else "naked"

        if cur_a == chosen_armor:
            conn.close()
            bot.answer_callback_query(call.id, "Этот комплект уже надет!")
            return

        # Если надеваем броню — проверяем наличие на складе и забираем 1 шт
        if chosen_armor != "naked":
            c.execute("SELECT count FROM storage WHERE user_id = ? AND item_id = ?", (uid, chosen_armor))
            st_row = c.fetchone()
            if not st_row or st_row["count"] <= 0:
                conn.close()
                bot.answer_callback_query(call.id, "❌ Этого комплекта больше нет в сундуке базы!", show_alert=True)
                return
            add_storage_item(uid, chosen_armor, -1, conn=conn)

        # Если на теле уже была надета броня — возвращаем её в сундук
        if cur_a and cur_a != "naked":
            add_storage_item(uid, cur_a, 1, conn=conn)

        c.execute("UPDATE players SET equipped_armor = ? WHERE user_id = ?", (chosen_armor, uid))
        conn.commit()
        conn.close()
        bot.answer_callback_query(call.id, f"✅ Экипирован комплект: {get_armor_info(chosen_armor).get('name', 'Голышом')}!")
        show_inventory(uid, call.message.chat.id, call.message.message_id, is_edit=True)
        return

    # Выбор оружия
    if call.data == "equip_weapon_menu":
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(types.InlineKeyboardButton("👊 Булыжник и кулаки (убрать оружие)", callback_data="set_weapon_none"))
        for w_key, w_info in config.WEAPONS.items():
            has_cnt = get_storage_item(uid, w_key)
            if has_cnt > 0 or p["equipped_weapon"] == w_key:
                active_label = " (В руках)" if p["equipped_weapon"] == w_key else f" ({has_cnt} в сундуке)"
                markup.add(types.InlineKeyboardButton(f"🔫 {w_info['name']}{active_label}", callback_data=f"set_weapon_{w_key}"))
        markup.add(types.InlineKeyboardButton("🔙 Назад в инвентарь", callback_data="menu_inventory"))
        safe_edit_message(call, "🔫 <b>Выбери активное оружие:</b>", reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("set_weapon_"):
        chosen_w = call.data.replace("set_weapon_", "")
        new_val = None if chosen_w == "none" else chosen_w
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT equipped_weapon FROM players WHERE user_id = ?", (uid,))
        p_row = c.fetchone()
        cur_w = p_row["equipped_weapon"] if p_row else None

        if cur_w == new_val:
            conn.close()
            bot.answer_callback_query(call.id, "Это оружие уже в руках!")
            return

        # Если берём новое оружие в руки — проверяем наличие в сундуке и забираем 1 шт
        if new_val:
            c.execute("SELECT count FROM storage WHERE user_id = ? AND item_id = ?", (uid, new_val))
            st_row = c.fetchone()
            if not st_row or st_row["count"] <= 0:
                conn.close()
                bot.answer_callback_query(call.id, "❌ Этого оружия больше нет в сундуке базы!", show_alert=True)
                return
            add_storage_item(uid, new_val, -1, conn=conn)

        # Если в руках уже было оружие — возвращаем его обратно в сундук
        if cur_w:
            add_storage_item(uid, cur_w, 1, conn=conn)

        c.execute("UPDATE players SET equipped_weapon = ? WHERE user_id = ?", (new_val, uid))
        conn.commit()
        conn.close()
        w_title = config.WEAPONS.get(new_val, {}).get("name") if new_val else "🪨 Булыжник и кулаки 👊"
        bot.answer_callback_query(call.id, f"✅ В руки взят: {w_title}!")
        show_inventory(uid, call.message.chat.id, call.message.message_id, is_edit=True)
        return

    # Выбор ключ-карты
    if call.data == "equip_keycard_menu":
        p = get_or_create_player(uid, "", "")
        markup = types.InlineKeyboardMarkup(row_width=1)
        
        cards = [
            ("keycard_green", "🟢 Зелёная карта", "Открывает зелёную комнату РТ (даёт Синюю карту)"),
            ("keycard_blue", "🔵 Синяя карта", "Открывает синюю комнату РТ (даёт Красную карту и бадики)"),
            ("keycard_red", "🔴 Красная карта", "Открывает красную комнату РТ (даёт Корпус АК, HQM, C4/ракеты)")
        ]
        
        cur_card = p["pocket_keycard"]
        
        for c_key, c_name, c_desc in cards:
            cnt = get_storage_item(uid, c_key)
            status = " (В кармане)" if cur_card == c_key else f" ({cnt} шт. в сундуке)"
            btn_text = f"{c_name}{status}"
            if cnt > 0 or cur_card == c_key:
                markup.add(types.InlineKeyboardButton(btn_text, callback_data=f"set_keycard_{c_key}"))
            else:
                markup.add(types.InlineKeyboardButton(f"🔒 {c_name} (0 шт в сундуке)", callback_data="no_card_alert"))
                
        if cur_card:
            markup.add(types.InlineKeyboardButton("❌ Выложить карту обратно в сундук", callback_data="set_keycard_none"))
            
        markup.add(types.InlineKeyboardButton("🔙 Назад в инвентарь", callback_data="menu_inventory"))
        
        cur_title = RES_NAMES.get(cur_card, ('Нет', ''))[0] if cur_card else 'Нет'
        text = (
            "💳 <b>ВЫБОР КЛЮЧ-КАРТЫ ДЛЯ РАДТАУНА:</b>\n\n"
            "В кармане можно носить <b>1 ключ-карту</b>. При походе на РТ в Хазмате карта активирует соответствующую цветную комнату с элитным лутом и расходуется.\n\n"
            f"Текущая карта в кармане: <b>{cur_title}</b>\n\n"
            "Выбери карту, чтобы взять её из сундука базы:"
        )
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    if call.data == "no_card_alert":
        bot.answer_callback_query(call.id, "❌ У тебя нет этой карты в сундуке! Найди её на Дороге или в предыдущей комнате РТ.", show_alert=True)
        return

    if call.data.startswith("set_keycard_"):
        target_card = call.data.replace("set_keycard_", "")
        conn = database.get_connection()
        try:
            c = conn.cursor()
            c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
            p = c.fetchone()
            cur_card = p["pocket_keycard"]
            
            if target_card == "none":
                if cur_card:
                    add_storage_item(uid, cur_card, 1, conn=conn)
                    c.execute("UPDATE players SET pocket_keycard = NULL WHERE user_id = ?", (uid,))
                    conn.commit()
                    bot.answer_callback_query(call.id, "📦 Ключ-карта возвращена в сундук базы!")
                else:
                    bot.answer_callback_query(call.id, "В кармане и так нет карты.")
            else:
                if cur_card == target_card:
                    bot.answer_callback_query(call.id, "Эта карта уже лежит у тебя в кармане.")
                else:
                    avail = get_storage_item(uid, target_card, conn=conn)
                    if avail <= 0:
                        bot.answer_callback_query(call.id, "❌ Этой карты нет на складе!", show_alert=True)
                        return
                    if cur_card:
                        add_storage_item(uid, cur_card, 1, conn=conn)
                    add_storage_item(uid, target_card, -1, conn=conn)
                    c.execute("UPDATE players SET pocket_keycard = ? WHERE user_id = ?", (target_card, uid))
                    conn.commit()
                    card_title = RES_NAMES.get(target_card, (target_card, ""))[0]
                    bot.answer_callback_query(call.id, f"✅ В карман положена: {card_title}!", show_alert=True)
        finally:
            conn.close()
            
        show_inventory(uid, call.message.chat.id, call.message.message_id, is_edit=True)
        return

    # Меню инструментов (Кирка и Нож)
    if call.data == "equip_tools_menu":
        p = get_or_create_player(uid, "", "")
        pick_k = p["equipped_pickaxe"] if "equipped_pickaxe" in p.keys() else None
        knife_k = p["equipped_knife"] if "equipped_knife" in p.keys() else None
        
        pick_name = config.TOOLS.get(pick_k, {}).get("name", "🪨 Булыжник (базовый)")
        knife_name = config.TOOLS.get(knife_k, {}).get("name", "👊 Руками / Камнем (базовый)")
        
        text = (
            "🛠 <b>УПРАВЛЕНИЕ ИНСТРУМЕНТАМИ:</b>\n\n"
            f"⛏ <b>Кирка для фарма:</b> {pick_name}\n"
            "<i>(Железная кирка удваивает добычу дерева, камня, металла и серы в 2 раза! Внимание: при гибели в поле кирка выпадает охотнику)</i>\n\n"
            f"🗡 <b>Нож для бочек:</b> {knife_name}\n"
            "<i>(Нож вскрывает бочки на Дороге с одного удара: +80% скрапа и ТНК, повышенный шанс компонентов и карт)</i>\n\n"
            "Выбери слот для смены экипировки:"
        )
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton(f"⛏ Сменить кирку ({pick_name})", callback_data="equip_pickaxe_menu"),
            types.InlineKeyboardButton(f"🗡 Сменить нож ({knife_name})", callback_data="equip_knife_menu"),
            types.InlineKeyboardButton("🔙 Назад в инвентарь", callback_data="menu_inventory")
        )
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    # Выбор кирки
    if call.data == "equip_pickaxe_menu":
        p = get_or_create_player(uid, "", "")
        cur_pick = p["equipped_pickaxe"] if "equipped_pickaxe" in p.keys() else None
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(types.InlineKeyboardButton("🪨 Булыжник (снять кирку)", callback_data="set_pickaxe_none"))
        
        for t_k, t_info in config.TOOLS.items():
            if t_info["type"] == "pickaxe":
                has_cnt = get_storage_item(uid, t_k)
                if has_cnt > 0 or cur_pick == t_k:
                    active_label = " (В руках)" if cur_pick == t_k else f" ({has_cnt} в сундуке)"
                    markup.add(types.InlineKeyboardButton(f"{t_info['name']}{active_label}", callback_data=f"set_pickaxe_{t_k}"))
        markup.add(
            types.InlineKeyboardButton("🔨 Скрафтить кирку в Верстаке", callback_data="craft_cat_tools"),
            types.InlineKeyboardButton("🔙 Назад к инструментам", callback_data="equip_tools_menu")
        )
        safe_edit_message(call, "⛏ <b>Выбери кирку для похода на фарм:</b>", reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("set_pickaxe_"):
        chosen_p = call.data.replace("set_pickaxe_", "")
        new_val = None if chosen_p == "none" else chosen_p
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT equipped_pickaxe FROM players WHERE user_id = ?", (uid,))
        p_row = c.fetchone()
        cur_p = p_row["equipped_pickaxe"] if (p_row and "equipped_pickaxe" in p_row.keys()) else None

        if cur_p == new_val:
            conn.close()
            bot.answer_callback_query(call.id, "Эта кирка уже в руках!")
            return

        # Если берём новую кирку — проверяем наличие на складе и забираем 1 шт
        if new_val:
            c.execute("SELECT count FROM storage WHERE user_id = ? AND item_id = ?", (uid, new_val))
            st_row = c.fetchone()
            if not st_row or st_row["count"] <= 0:
                conn.close()
                bot.answer_callback_query(call.id, "❌ Этой кирки больше нет в сундуке базы!", show_alert=True)
                return
            add_storage_item(uid, new_val, -1, conn=conn)

        # Если в руках уже была кирка — возвращаем её в сундук базы
        if cur_p:
            add_storage_item(uid, cur_p, 1, conn=conn)

        c.execute("UPDATE players SET equipped_pickaxe = ? WHERE user_id = ?", (new_val, uid))
        conn.commit()
        conn.close()
        p_title = config.TOOLS.get(new_val, {}).get("name") if new_val else "🪨 Булыжник"
        bot.answer_callback_query(call.id, f"✅ В руки взята: {p_title}!")
        show_inventory(uid, call.message.chat.id, call.message.message_id, is_edit=True)
        return

    # Выбор ножа
    if call.data == "equip_knife_menu":
        p = get_or_create_player(uid, "", "")
        cur_knife = p["equipped_knife"] if "equipped_knife" in p.keys() else None
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(types.InlineKeyboardButton("👊 Руками / Камнем (снять нож)", callback_data="set_knife_none"))
        
        for t_k, t_info in config.TOOLS.items():
            if t_info["type"] == "knife":
                has_cnt = get_storage_item(uid, t_k)
                if has_cnt > 0 or cur_knife == t_k:
                    active_label = " (В руках)" if cur_knife == t_k else f" ({has_cnt} в сундуке)"
                    markup.add(types.InlineKeyboardButton(f"{t_info['name']}{active_label}", callback_data=f"set_knife_{t_k}"))
        markup.add(
            types.InlineKeyboardButton("🔨 Скрафтить нож в Верстаке", callback_data="craft_cat_tools"),
            types.InlineKeyboardButton("🔙 Назад к инструментам", callback_data="equip_tools_menu")
        )
        safe_edit_message(call, "🗡 <b>Выбери нож для бочек на Дороге:</b>", reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("set_knife_"):
        chosen_k = call.data.replace("set_knife_", "")
        new_val = None if chosen_k == "none" else chosen_k
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT equipped_knife FROM players WHERE user_id = ?", (uid,))
        p_row = c.fetchone()
        cur_k = p_row["equipped_knife"] if (p_row and "equipped_knife" in p_row.keys()) else None

        if cur_k == new_val:
            conn.close()
            bot.answer_callback_query(call.id, "Этот нож уже выбран!")
            return

        # Если берём новый нож — проверяем наличие на складе и забираем 1 шт
        if new_val:
            c.execute("SELECT count FROM storage WHERE user_id = ? AND item_id = ?", (uid, new_val))
            st_row = c.fetchone()
            if not st_row or st_row["count"] <= 0:
                conn.close()
                bot.answer_callback_query(call.id, "❌ Этого ножа больше нет в сундуке базы!", show_alert=True)
                return
            add_storage_item(uid, new_val, -1, conn=conn)

        # Если в руках уже был нож — возвращаем его в сундук базы
        if cur_k:
            add_storage_item(uid, cur_k, 1, conn=conn)

        c.execute("UPDATE players SET equipped_knife = ? WHERE user_id = ?", (new_val, uid))
        conn.commit()
        conn.close()
        k_title = config.TOOLS.get(new_val, {}).get("name") if new_val else "👊 Руками"
        bot.answer_callback_query(call.id, f"✅ Для бочек выбран: {k_title}!")
        show_inventory(uid, call.message.chat.id, call.message.message_id, is_edit=True)
        return
    
    # 1. Возврат в главное меню
    if call.data == "menu_main":
        if call.message.chat.type != "private":
            safe_edit_message(
                call,
                f"🔫 <b>{p['first_name']}</b> на связи на сервере Rust!\n\n"
                "Выбирай вылазку или отправляйся на охоту прямо здесь.\n"
                "<i>(Управление базой, сундуком и инвентарём — строго в личке с ботом)</i>",
                reply_markup=get_group_menu_markup(),
                prefer_caption=False
            )
            return
        safe_edit_message(
            call,
            f"🏕 <b>Главное меню выживания, {p['first_name']}:</b>\n\nВыбери необходимое действие:",
            reply_markup=get_main_menu_markup(),
            prefer_caption=False
        )
        return

    # Зал Славы (Топ-1)
    if call.data == "menu_top":
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass
        thread_id = getattr(call.message, 'message_thread_id', None)
        show_top_menu(call.message.chat.id, user_id=uid, message_id=call.message.message_id, is_edit=True, thread_id=thread_id)
        return

    # Меню правил игры (постранично)
    if call.data in ("menu_rules", "rules_page_1"):
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass
        thread_id = getattr(call.message, 'message_thread_id', None)
        show_rules_menu(call.message.chat.id, message_id=call.message.message_id, is_edit=True, thread_id=thread_id, page=1)
        return

    if call.data == "rules_page_2":
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass
        thread_id = getattr(call.message, 'message_thread_id', None)
        show_rules_menu(call.message.chat.id, message_id=call.message.message_id, is_edit=True, thread_id=thread_id, page=2)
        return

    # Меню рейдов баз
    if call.data == "menu_raid":
        thread_id = getattr(call.message, 'message_thread_id', None)
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass
        show_raid_menu(uid, call.message.chat.id, call.message.message_id, is_edit=True, thread_id=thread_id)
        return

    # Карточка цели для рейда
    if call.data.startswith("raid_tgt_"):
        target_uid = int(call.data.split("_")[2])
        thread_id = getattr(call.message, 'message_thread_id', None)
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass
        show_raid_target_card(uid, target_uid, call.message.chat.id, call.message.message_id, is_edit=True, thread_id=thread_id)
        return

    # Старт штурма базы
    if call.data.startswith("do_raid_"):
        parts = call.data.split("_")
        target_uid = int(parts[2])
        raid_mode = parts[3] if len(parts) > 3 else "opt"
        thread_id = getattr(call.message, 'message_thread_id', None)
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass
        start_raid(uid, target_uid, call.message.chat.id, call.message.message_id, thread_id=thread_id, raid_mode=raid_mode)
        return

    # Защита базы от рейда (деф хозяина)
    if call.data.startswith("def_raid_"):
        raid_id = int(call.data.split("_")[2])
        handle_raid_defense(uid, raid_id, call)
        return

    # Снятие щита базы после рейда
    if call.data in ("repair_walls", "remove_shield"):
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT base_tier, shield_until FROM players WHERE user_id = ?", (uid,))
        p_row = c.fetchone()
        
        if not p_row or p_row["shield_until"] <= now:
            conn.close()
            bot.answer_callback_query(call.id, "Стены базы целы, щит уже не активен!", show_alert=True)
            render_base_menu(uid, call.message.chat.id, call=call, is_edit=True)
            return

        c.execute("UPDATE players SET shield_until = 0 WHERE user_id = ?", (uid,))
        conn.commit()
        conn.close()
        
        bot.answer_callback_query(call.id, "🛡 Защитный щит снят! База снова открыта для штурмов.", show_alert=True)
        render_base_menu(uid, call.message.chat.id, call=call, is_edit=True)
        return

    # Захват Аирдропа (бег к контейнеру)
    if call.data.startswith("loot_airdrop_"):
        airdrop_id = int(call.data.split("_")[2])
        now = time.time()
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM airdrops WHERE airdrop_id = ?", (airdrop_id,))
        ad = c.fetchone()
        if not ad or ad["is_looted"] or ad["expires_at"] <= now:
            conn.close()
            bot.answer_callback_query(call.id, "❌ Аирдроп уже приземлился или разграблен!", show_alert=True)
            return

        # Проверка, не на вылазке ли сам игрок
        c.execute("SELECT excursion_type FROM excursions WHERE user_id = ?", (uid,))
        if c.fetchone():
            conn.close()
            bot.answer_callback_query(call.id, "❌ Ты находишься на вылазке/фарме! Нельзя бежать на аирдроп, пока не вернёшься на базу.", show_alert=True)
            return

        # Записываем участника
        c.execute("""
        INSERT INTO airdrop_looters (airdrop_id, user_id, registered_at) VALUES (?, ?, ?)
        ON CONFLICT(airdrop_id, user_id) DO NOTHING
        """, (airdrop_id, uid, now))
        conn.commit()

        # Считаем сколько людей уже бежит
        c.execute("SELECT COUNT(*) as cnt FROM airdrop_looters WHERE airdrop_id = ?", (airdrop_id,))
        cnt = c.fetchone()["cnt"]
        conn.close()

        bot.answer_callback_query(call.id, "🏃 Ты побежал к месту сброса! Готовь ствол к перестрелке.", show_alert=True)

        try:
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton(f"🏃 Бежать на Аирдроп ({cnt} чел.)", callback_data=f"loot_airdrop_{airdrop_id}"))
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=markup)
        except Exception:
            pass
        return

    # Атака / Перехват Патрульного вертолёта (непрерывный зажим из АК-47)
    if call.data.startswith("heli_shoot_") or call.data.startswith("heli_intercept_") or call.data.startswith("heli_divert_"):
        parts = call.data.split("_")
        heli_id = int(parts[2])
        now = time.time()
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM active_heli WHERE heli_id = ?", (heli_id,))
        heli = c.fetchone()

        if not heli or heli["is_downed"] != 0:
            conn.close()
            bot.answer_callback_query(call.id, "❌ Вертолёт уже сбит или покинул остров!", show_alert=True)
            return

        c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
        p = c.fetchone()
        if not p:
            conn.close()
            return

        if p["equipped_weapon"] != "ak47":
            conn.close()
            bot.answer_callback_query(
                call.id, 
                "❌ Броня вертолёта слишком толстая! Сбить его можно ТОЛЬКО из АК-47 (автомат Калашникова). Экипируй АК-47 в инвентаре!", 
                show_alert=True
            )
            return

        pocket_rifle = p["pocket_rifle_ammo"]
        if pocket_rifle <= 0:
            conn.close()
            bot.answer_callback_query(
                call.id, 
                "❌ У тебя нет винтовочных патронов 5.56 в инвентаре! Возьми их из сундука базы («Инвентарь» ➔ «Боеприпасы»).", 
                show_alert=True
            )
            return

        target_id = heli["current_target_id"]
        is_shooting = heli["is_shooting"]
        u_name = p["first_name"] or p["username"] or f"Игрок {uid}"

        # Если этот игрок уже ведёт огонь
        if is_shooting == 1 and target_id == uid:
            conn.close()
            bot.answer_callback_query(call.id, "🔥 Ты уже ведёшь непрерывный огонь из АК-47 по вертолёту!", show_alert=False)
            return

        # Если огонь ведёт другой игрок — перехват (50% шанс, 10 сек. КД при неудаче)
        if is_shooting == 1 and target_id and target_id != uid:
            divert_cd = get_user_cooldown(uid, "heli_divert")
            if divert_cd > 0:
                conn.close()
                bot.answer_callback_query(
                    call.id,
                    f"⏳ Вертолёт проигнорировал твои выстрелы! Кулдаун до следующей попытки: ещё {divert_cd} сек.",
                    show_alert=True
                )
                return

            # Проверка шанса 50%
            if random.random() < 0.5:
                old_target_id = target_id

                c.execute("""
                    UPDATE active_heli 
                    SET current_target_id = ?, is_shooting = 1, last_shot_time = ?, last_msg_edit = ?
                    WHERE heli_id = ?
                """, (uid, now, now, heli_id))
                conn.commit()
                conn.close()

                bot.answer_callback_query(
                    call.id,
                    "🎯 УСПЕХ! ТЫ ПЕРЕХВАТИЛ ВЕРТОЛЁТ! Очередь из АК-47 пошла!",
                    show_alert=True
                )

                # Уведомляем предыдущего стрелка в ЛС
                try:
                    bot.send_message(
                        old_target_id,
                        f"⚠️ <b>{u_name}</b> своей длинной очередью из АК-47 отвлёк вертолёт на себя!\n"
                        f"Вертолёт развернулся и полетел в его сторону!",
                        parse_mode="HTML"
                    )
                except Exception:
                    pass

                # Обновляем сообщение вертолёта в чате
                text, markup = build_heli_text_and_markup(
                    heli_id, heli["hp"], 300, shooter_name=u_name, is_shooting=True, expires_at=None, now=now
                )
                try:
                    bot.edit_message_caption(text, heli["chat_id"], heli["message_id"], reply_markup=markup, parse_mode="HTML")
                except Exception:
                    try:
                        bot.edit_message_text(text, heli["chat_id"], heli["message_id"], reply_markup=markup, parse_mode="HTML")
                    except Exception:
                        pass
                return
            else:
                set_user_cooldown(uid, "heli_divert", 10, conn=conn)
                conn.commit()
                conn.close()
                bot.answer_callback_query(
                    call.id,
                    "❌ НЕУДАЧА! Вертолёт проигнорировал твои выстрелы и продолжает кружить над текущей целью!\n(Кулдаун: 10 сек.)",
                    show_alert=True
                )
                return

        # Если никто не стреляет (первый или повторный зажим)
        c.execute("""
            UPDATE active_heli 
            SET current_target_id = ?, is_shooting = 1, last_shot_time = ?, last_msg_edit = ?
            WHERE heli_id = ?
        """, (uid, now, now, heli_id))
        conn.commit()
        conn.close()

        bot.answer_callback_query(
            call.id,
            "🔥 Ты открыл непрерывный огонь из АК-47! Вертолёт сфокусировался на тебе!",
            show_alert=True
        )

        text, markup = build_heli_text_and_markup(
            heli_id, heli["hp"], 300, shooter_name=u_name, is_shooting=True, expires_at=None, now=now
        )
        try:
            bot.edit_message_caption(text, heli["chat_id"], heli["message_id"], reply_markup=markup, parse_mode="HTML")
        except Exception:
            try:
                bot.edit_message_text(text, heli["chat_id"], heli["message_id"], reply_markup=markup, parse_mode="HTML")
            except Exception:
                pass
        return

    # Прекращение огня / уход в укрытие
    if call.data.startswith("heli_stop_"):
        parts = call.data.split("_")
        heli_id = int(parts[2])
        now = time.time()
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM active_heli WHERE heli_id = ?", (heli_id,))
        heli = c.fetchone()

        if not heli or heli["is_downed"] != 0:
            conn.close()
            bot.answer_callback_query(call.id, "❌ Вертолёт уже сбит или покинул остров!", show_alert=True)
            return

        if heli["current_target_id"] != uid or heli["is_shooting"] != 1:
            conn.close()
            bot.answer_callback_query(call.id, "Ты сейчас не стреляешь по вертолёту.", show_alert=False)
            return

        new_expires = now + 180
        c.execute("""
            UPDATE active_heli 
            SET current_target_id = NULL, is_shooting = 0, expires_at = ?, last_msg_edit = ?
            WHERE heli_id = ?
        """, (new_expires, now, heli_id))
        conn.commit()
        conn.close()

        bot.answer_callback_query(
            call.id,
            "🛑 Ты прекратил огонь и ушёл в укрытие! Таймер вертолёта (3 минуты) включен заново.",
            show_alert=True
        )

        text, markup = build_heli_text_and_markup(
            heli_id, heli["hp"], 300, shooter_name=None, is_shooting=False, expires_at=new_expires, now=now
        )
        try:
            bot.edit_message_caption(text, heli["chat_id"], heli["message_id"], reply_markup=markup, parse_mode="HTML")
        except Exception:
            try:
                bot.edit_message_text(text, heli["chat_id"], heli["message_id"], reply_markup=markup, parse_mode="HTML")
            except Exception:
                pass
        return

    # Засада на РТ (Перехват)
    if call.data.startswith("ambush_rt_"):
        target_uid = int(call.data.split("_")[2])
        handle_excursion_ambush(uid, target_uid, "radtown", call)
        return

    # Засада на Дороге (Перехват) - ОТКЛЮЧЕНА (действует механика встречного боя)
    if call.data.startswith("ambush_road_") or call.data.startswith("intercept_"):
        bot.answer_callback_query(
            call.id,
            "❌ На дорогу нельзя напасть из засады! Чтобы сразиться за бочки — выходи на Дорогу сам, и вы столкнётесь нос к носу!",
            show_alert=True
        )
        return

    # 2. Меню вылазок
    if call.data == "menu_excursions":
        text = (
            "🗺 <b>ВЫЛАЗКИ И ФАРМ:</b>\n\n"
            "• <b>⛏ Фарм ресурсов (2 мин)</b> — дерево, камень, руда металла, серы и МВК\n"
            "• <b>🛣 Дорога (1 мин)</b> — бочки, скрап, ткань, ТНК, трубы, зелёные карты\n"
            "• <b>☢️ Радтаун (3 мин)</b> — элитные ящики, синие/красные карты, бадики оружия (нужен Хазмат!)"
        )
        safe_edit_message(
            call,
            text,
            reply_markup=get_excursions_markup(),
            prefer_caption=False
        )
        return

    # 3. Запуск вылазки ФАРМ
    if call.data == "go_farm":
        # Проверяем, не на вылазке ли уже
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT excursion_type, finish_time FROM excursions WHERE user_id = ?", (uid,))
        active_ex = c.fetchone()
        
        if active_ex:
            left = max(0, int(active_ex["finish_time"] - now))
            if active_ex["excursion_type"] == "farm":
                conn.close()
                call.data = "check_farm"
            else:
                bot.answer_callback_query(call.id, f"⏳ Вы уже на вылазке! Осталось {left} сек.", show_alert=True)
                conn.close()
                return
                
        if not active_ex:
            # Проверяем кулдаун
            c.execute("SELECT ready_at FROM cooldowns WHERE user_id = ? AND action_type = 'farm'", (uid,))
            cd_row = c.fetchone()
            if cd_row and cd_row["ready_at"] > now:
                left_cd = int(cd_row["ready_at"] - now)
                bot.answer_callback_query(call.id, f"⏳ Отдых после вылазки: подождите {left_cd} сек.", show_alert=True)
                conn.close()
                return
                
            # Запускаем вылазку (динамический фарм до 1 часа)
            duration = config.EXCURSIONS["farm"]["duration"]
            finish_time = now + duration
            c.execute("""
            INSERT OR REPLACE INTO excursions (user_id, excursion_type, card_used, start_time, finish_time, chat_id, message_id, backpack, last_scout_checkpoint)
            VALUES (?, 'farm', NULL, ?, ?, ?, ?, '{}', 0)
            """, (uid, now, finish_time, call.message.chat.id, call.message.message_id))
            conn.commit()

            # Мгновенная разведка на старте фарма (10% шанс)
            scout_note = ""
            scout_found = False
            if random.random() < 0.10:
                scout_res = roll_farm_base_scouting_event(uid, conn=conn)
                if scout_res and scout_res.get("found"):
                    scout_found = True
                    scout_note = f"\n\n🔔 <b>РАЗВЕДКА НА СТАРТЕ ФАРМА (10% шанс сработал!):</b>\n\n{scout_res['msg']}"

            conn.close()
            
            bot.answer_callback_query(call.id, "⛏ Вы вышли в поле на фарм ресурсов!")
            
            ex_text = (
                "⛏ <b>Ты скрытно отправился в поле фармить ресурсы!</b>\n\n"
                "🪓 Ты рубишь вековые деревья и долбишь жилы камня, металла и серы...\n"
                "⏳ Время фарма: <b>до 1 часа</b> (добыча капает в рюкзак каждую минуту!).\n\n"
                "🔭 <b>Онлайн-разведка баз:</b> на старте фарма (10%) и каждые 15 минут в поле (15 мин. — 15%, 30 мин. — 25%, 45 мин. — 40%, 60 мин. — 50%) есть шанс выследить чужую хату! Если наткнёшься на базу — уведомление мгновенно прилетит прямо сюда в ЛС.\n\n"
                "🤫 <b>Никаких оповещений в общий чат не отправлено.</b> Ты фармишь тихо, но если кто-то нажмёт кнопку <i>«🎯 Искать фармилу»</i> — он может случайно наткнуться на тебя в кустах!\n\n"
                "<i>Нажимай «Забрать лут» в любой момент, чтобы зафиксировать ресурсы и сбежать в хату.</i>"
                f"{scout_note}"
            )
            markup = types.InlineKeyboardMarkup(row_width=1)
            if scout_found:
                markup.add(types.InlineKeyboardButton("💣 Штаб рейдов (/raid)", callback_data="menu_raid"))
            markup.add(
                types.InlineKeyboardButton("🏃‍♂️ Забрать лут и вернуться на базу", callback_data="claim_farm"),
                types.InlineKeyboardButton("🎒 Проверить рюкзак фармилы", callback_data="check_farm")
            )
            
            if call.message.chat.type != "private":
                bot.answer_callback_query(call.id, "🤫 Ты скрытно ушёл на фарм! Подробности в личке с ботом.", show_alert=True)
                try:
                    send_game_photo(uid, "farm", ex_text, reply_markup=markup)
                    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=get_excursions_markup())
                except Exception:
                    pass
                return
            else:
                send_game_photo(call.message.chat.id, "farm", ex_text, reply_markup=markup, call=call)
                return

    # Проверка текущего рюкзака фармилы
    if call.data == "check_farm":
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT start_time FROM excursions WHERE user_id = ? AND excursion_type = 'farm'", (uid,))
        row = c.fetchone()
        conn.close()
        if not row:
            bot.answer_callback_query(call.id, "❌ Вы сейчас не находитесь на фарме!", show_alert=True)
            return
        
        p = get_or_create_player(uid, "", "")
        pick_k = p["equipped_pickaxe"] if "equipped_pickaxe" in p.keys() else None
        elapsed = int(now - row["start_time"])
        mins = elapsed // 60
        secs = elapsed % 60
        loot = game_logic.calculate_farm_loot(elapsed, pickaxe_key=pick_k) or {}
        if not loot:
            loot_str = "<i>Рюкзак пока пуст (фарм только начался, нужно хотя бы 10 сек)...</i>"
        else:
            loot_str = "\n".join([f"• {RES_NAMES.get(k, (k, ''))[0]}: <b>+{v}</b>" for k, v in loot.items()])
            
        pick_note = f"\n⛏ <b>Экипирована {config.TOOLS.get(pick_k, {}).get('name', 'кирка')}: добыча увеличена!</b>\n" if pick_k else ""
        if mins < 15:
            scout_status = f"🔭 <i>Онлайн-разведка баз: проверка на старте (10%) пройдена (1-й шанс <b>15%</b> сработает через {15 - mins} мин. прямо в личку!)</i>"
        elif mins < 30:
            scout_status = f"🔭 <i>Онлайн-разведка баз: 1/4 проверок пройдена (2-й шанс <b>25%</b> сработает через {30 - mins} мин.)</i>"
        elif mins < 45:
            scout_status = f"🔭 <i>Онлайн-разведка баз: 2/4 проверок пройдено (3-й шанс <b>40%</b> сработает через {45 - mins} мин.)</i>"
        elif mins < 60:
            scout_status = f"🔭 <i>Онлайн-разведка баз: 3/4 проверок пройдено (финальный шанс <b>50%</b> на 60-й минуте!)</i>"
        else:
            scout_status = "🔭 <i>Онлайн-разведка баз: все 4/4 онлайн-проверки пройдены!</i>"

        text = (
            f"🎒 <b>Твой походный рюкзак (в поле: {mins} мин. {secs} сек.):</b>{pick_note}\n\n"
            f"{loot_str}\n\n"
            f"{scout_status}\n\n"
            "⚠️ <i>Опасность растёт с каждой минутой! На тебя могут устроить засаду (экипированную кирку могут отобрать). Жми кнопку ниже, чтобы зафиксировать лут и сбежать в хату:</i>"
        )
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton("🏃‍♂️ Забрать лут и вернуться на базу", callback_data="claim_farm"),
            types.InlineKeyboardButton("🔄 Обновить рюкзак", callback_data="check_farm")
        )
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=True)
        return

    # Забрать лут и эвакуироваться с фарма
    if call.data == "claim_farm":
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT start_time FROM excursions WHERE user_id = ? AND excursion_type = 'farm'", (uid,))
        row = c.fetchone()
        if not row:
            conn.close()
            bot.answer_callback_query(call.id, "❌ Вы уже не на фарме или лут уже был забран!", show_alert=True)
            return
            
        p = get_or_create_player(uid, "", "")
        pick_k = p["equipped_pickaxe"] if "equipped_pickaxe" in p.keys() else None
        elapsed = int(now - row["start_time"])
        mins = elapsed // 60
        secs = elapsed % 60
        loot = game_logic.calculate_farm_loot(elapsed, pickaxe_key=pick_k) or {}
        
        # Удаляем активный фарм и восстанавливаем здоровье на базе
        c.execute("DELETE FROM excursions WHERE user_id = ?", (uid,))
        c.execute("UPDATE players SET hp = 100 WHERE user_id = ?", (uid,))
        
        # Кулдаун
        cd = config.EXCURSIONS["farm"]["cooldown"]
        c.execute("INSERT OR REPLACE INTO cooldowns (user_id, action_type, ready_at) VALUES (?, 'farm', ?)", (uid, now + cd))
        
        if not loot:
            conn.commit()
            conn.close()
            safe_edit_message(
                call,
                "🏃‍♂️ <b>Ты вернулся на базу слишком быстро!</b>\n\n"
                "Ты пробыл в поле меньше 10 секунд и не успел ничего накопать.\n\n"
                "❤️ Здоровье на базе восстановилось: <b>100 / 100 HP</b>.",
                reply_markup=get_excursions_markup(),
                prefer_caption=True
            )
            return
            
        loot_desc = []
        for item_id, count in loot.items():
            add_backpack_item(uid, item_id, count, conn=conn)
            info = RES_NAMES.get(item_id, (item_id, ""))
            loot_desc.append(f"• {info[0]}: <b>+{count}</b> {info[1]}")
            
        conn.commit()
        conn.close()
        
        bot.answer_callback_query(call.id, "✅ Добыча доставлена на базу, здоровье 100%!")
        pick_boost_msg = ""
        if pick_k == "pickaxe":
            pick_boost_msg = "⛏ <b>Благодаря Железной кирке ты вынес в 2 раза больше ресурсов (+100%)!</b>\n"
        elif pick_k == "pickaxe_stone":
            pick_boost_msg = "⛏ <b>Каменная кирка дала +50% к добыче ресурсов!</b>\n"

        if mins < 15:
            scout_report = "⏱ <i>Ты вернулся до первой 15-минутной отметки разведки — чужих баз на пути не встретилось. (Онлайн-проверки баз срабатывают каждые 15 минут в поле прямо в ЛС).</i>"
        else:
            passed_checks = min(4, mins // 15)
            scout_report = f"🔭 <i>За время вылазки прошло <b>{passed_checks} из 4</b> онлайн-проверок разведки баз (найденные базы уже нанесены на карту в /raid).</i>"

        text = (
            f"🎉 <b>ТЫ БЛАГОПОЛУЧНО ВЕРНУЛСЯ НА БАЗУ С ЛУТОМ!</b>\n\n"
            f"⏱ Время фарма в поле: <b>{mins} мин. {secs} сек.</b>\n"
            f"❤️ Здоровье полностью восстановилось: <b>100 / 100 HP</b> (в тепле у костра)!\n"
            f"{pick_boost_msg}\n"
            f"<b>Добавлено в постоянный рюкзак:</b>\n"
            + "\n".join(loot_desc) + "\n\n"
            f"{scout_report}\n\n"
            "<i>Ни один охотник не успел выследить тебя! Все ресурсы в безопасности в твоём сундуке.</i>"
        )
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(
            types.InlineKeyboardButton("⛏ Фармить ещё", callback_data="menu_excursions"),
            types.InlineKeyboardButton("📦 Открыть склад", callback_data="menu_chest"),
            types.InlineKeyboardButton("🏰 Моя база", callback_data="menu_base")
        )
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=True)
        return

    # Поиск фармилы (Охота)
    if call.data == "hunt_farmer":
        cooldown_left = get_user_cooldown(uid, "hunt")
        if cooldown_left > 0:
            bot.answer_callback_query(
                call.id,
                f"⏳ Одышка после боя! До следующей атаки: {cooldown_left} сек.",
                show_alert=True
            )
            return
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass
        thread_id = getattr(call.message, 'message_thread_id', None)
        execute_hunt(uid, call.message.chat.id, call.message.message_id, is_edit=True, thread_id=thread_id)
        return

    # 4. Запуск вылазки ДОРОГА
    if call.data == "go_road":
        thread_id = getattr(call.message, 'message_thread_id', None)
        handle_road_excursion(uid, call.message.chat.id, call.from_user.username, call.from_user.first_name, message_id=call.message.message_id, call=call, thread_id=thread_id)
        return

    # Запуск вылазки ПОДВОДНЫЙ МИР (ВОДА)
    if call.data == "go_water":
        thread_id = getattr(call.message, 'message_thread_id', None)
        handle_water_excursion(uid, call.message.chat.id, call.from_user.username, call.from_user.first_name, message_id=call.message.message_id, call=call, thread_id=thread_id)
        return

    # 5. Запуск вылазки РАДТАУН (РТ)
    if call.data == "go_radtown":
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT excursion_type, finish_time FROM excursions WHERE user_id = ?", (uid,))
        if c.fetchone():
            bot.answer_callback_query(call.id, "⏳ Вы уже на вылазке!", show_alert=True)
            conn.close()
            return

        c.execute("SELECT ready_at FROM cooldowns WHERE user_id = ? AND action_type = 'radtown'", (uid,))
        cd_row = c.fetchone()
        if cd_row and cd_row["ready_at"] > now:
            left_cd = int(cd_row["ready_at"] - now)
            bot.answer_callback_query(call.id, f"⏳ Зона РТ восстанавливается: подождите {left_cd} сек.", show_alert=True)
            conn.close()
            return

        if p["equipped_armor"] != "hazmat":
            conn.close()
            try:
                bot.answer_callback_query(call.id)
            except Exception:
                pass
            start_radtown_emergency(uid, call.message.chat.id, call.message.message_id, call=call)
            return
            
        card_used = p["pocket_keycard"]
        if card_used:
            c.execute("UPDATE players SET pocket_keycard = NULL WHERE user_id = ?", (uid,))
            
        c.execute("SELECT equipped_knife FROM players WHERE user_id = ?", (uid,))
        pk_row = c.fetchone()
        equipped_k = pk_row["equipped_knife"] if (pk_row and pk_row["equipped_knife"]) else None
        initial_loot = game_logic.roll_excursion_loot("radtown", card_used, has_knife=equipped_k)
        add_excursion_backpack_items(uid, initial_loot, conn=conn)

        duration = config.EXCURSIONS["radtown"]["duration"]
        finish_time = now + duration
        c.execute("""
        INSERT OR REPLACE INTO excursions (user_id, excursion_type, card_used, start_time, finish_time, chat_id, message_id, backpack)
        VALUES (?, 'radtown', ?, ?, ?, ?, ?, ?)
        """, (uid, card_used, now, finish_time, call.message.chat.id, call.message.message_id, bp_json))
        conn.commit()
        conn.close()
        
        card_note = f"\n🗝 <b>Активирована {RES_NAMES.get(card_used, (card_used, ''))[0]}!</b> Ты открываешь секретную цветную комнату..." if card_used else "\n<i>(Вылазка без ключ-карты: доступен стандартный военный ящик)</i>"
        bot.answer_callback_query(call.id, "☢️ Вы зашли в зону Радтауна!")
        ex_text = (
            f"☢️ <b>{p['first_name']} в Хазмате проник на территорию РТ!</b>\n\n"
            "Датчик радиации потрескивает, ты обыскиваешь военные ящики и лаборатории...\n"
            f"⏳ Время вылазки: <b>{duration // 60} мин.</b>{card_note}\n\n"
            "<i>Будь начеку — РТ привлекает самых опасных охотников! В общий чат подан сигнал радиационной тревоги.</i>"
        )
        send_game_photo(call.message.chat.id, "radtown", ex_text, call=call)
        broadcast_radtown_alert(uid, card_used=card_used)
        return

    # Экстренный возврат с РТ без хазмата
    if call.data == "radtown_emergency_return":
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM rad_emergencies WHERE user_id = ?", (uid,))
        em = c.fetchone()
        if not em:
            try:
                bot.answer_callback_query(call.id, "⚠️ Ты уже вне опасности или время вышло!", show_alert=True)
            except Exception:
                pass
            conn.close()
            return
            
        deadline = em["deadline"]
        card_lost = em["card_lost"]
        
        if now > deadline:
            try:
                bot.answer_callback_query(call.id, "☠️ Время вышло! Радиация оказалась смертельной...", show_alert=True)
            except Exception:
                pass
            conn.close()
            return
            
        # Успел спастись!
        c.execute("DELETE FROM rad_emergencies WHERE user_id = ?", (uid,))
        c.execute("DELETE FROM excursions WHERE user_id = ?", (uid,))
        if card_lost:
            c.execute("UPDATE players SET pocket_keycard = NULL WHERE user_id = ?", (uid,))
        c.execute("UPDATE players SET hp = 100 WHERE user_id = ?", (uid,))
        conn.commit()
        conn.close()
        
        try:
            bot.answer_callback_query(call.id, "🏃 Ты едва успел выбежать из зоны заражения!", show_alert=True)
        except Exception:
            pass
        
        card_msg = f"\n\n💳 <b>Потеря:</b> В паническом бегстве ты выронил и потерял <b>{RES_NAMES.get(card_lost, (card_lost, ''))[0]}</b>!" if card_lost else "\n\n<i>К счастью, ценных ключ-карт в кармане не было.</i>"
        safe_text = (
            f"🏃‍♂️ <b>ТЫ ЕДВА УСПЕЛ СПАСТИСЬ ОТ РАДИАЦИИ!</b>\n\n"
            f"Кашляя кровью и задыхаясь, ты на последних секундах выбежал из ядовитой зоны РТ обратно на базу.{card_msg}\n\n"
            f"❤️ У костра на базе ты отдышался и восстановил здоровье (100 HP).\n"
            f"💡 <i>В следующий раз обязательно надень костюм Хазмат перед походом на РТ!</i>"
        )
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(
            types.InlineKeyboardButton("🎒 Инвентарь", callback_data="menu_inventory"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
        try:
            bot.edit_message_caption(safe_text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="HTML")
        except Exception:
            try:
                bot.edit_message_text(safe_text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="HTML")
            except Exception:
                try:
                    bot.send_message(call.message.chat.id, safe_text, reply_markup=markup, parse_mode="HTML")
                except Exception:
                    pass
        return

    # 6. Меню склада
    if call.data == "menu_chest":
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT item_id, count FROM storage WHERE user_id = ? AND count > 0", (uid,))
        rows = c.fetchall()
        conn.close()
        
        text = f"📦 <b>Склад (Сундук) базы игрока {p['first_name']}:</b>\n\n"
        if not rows:
            text += "<i>Сундук абсолютно пуст... Пора отправиться на вылазку и нафармить ресурсов!</i>"
        else:
            for r in rows:
                info = RES_NAMES.get(r["item_id"], (r["item_id"], ""))
                text += f"• {info[0]}: <b>{r['count']}</b> {info[1]}\n"
                
        markup = types.InlineKeyboardMarkup(row_width=2)
        has_turret = p["has_turret"] if "has_turret" in p.keys() else 0
        st_turrets = get_storage_item(uid, "turret")
        st_wm = get_storage_item(uid, "windmill")
        st_bat = get_storage_item(uid, "battery")
        if not has_turret and (st_turrets > 0 or st_wm > 0 or st_bat > 0):
            if st_turrets > 0 and st_wm > 0 and st_bat > 0:
                markup.add(types.InlineKeyboardButton("⚡ Смонтировать авто-турель на базу", callback_data="install_turret"))
            else:
                markup.add(types.InlineKeyboardButton("⚡ Монтаж турели (Требуется ветряк + АКБ)", callback_data="install_turret"))

        has_lf = p["has_large_furnace"] if "has_large_furnace" in p.keys() else 0
        st_lf = get_storage_item(uid, "large_furnace")
        if has_lf < 2 and st_lf > 0:
            btn_txt = f"🏭 Установить 2-ю Большую печь ({st_lf} в сундуке)" if has_lf == 1 else f"🏭 Установить Большую печь ({st_lf} в сундуке)"
            markup.add(types.InlineKeyboardButton(btn_txt, callback_data="install_large_furnace"))

        markup.add(
            types.InlineKeyboardButton("⛏ Пойти фармить", callback_data="menu_excursions"),
            types.InlineKeyboardButton("🔥 Печь", callback_data="menu_furnace"),
            types.InlineKeyboardButton("🔨 Крафт", callback_data="menu_craft"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    # 7. Меню базы
    if call.data == "menu_base":
        render_base_menu(uid, call.message.chat.id, message_id=call.message.message_id, is_edit=True, call=call)
        return

    # 8. Заправка шкафа
    if call.data == "cabinet_fill":
        tier_info = config.BASE_TIERS.get(p["base_tier"], config.BASE_TIERS["wood"])
        res_name = tier_info["upkeep_res"]
        max_res = tier_info["max_cabinet_res"]
        
        # Сколько есть на складе
        available = get_storage_item(uid, res_name)
        if available <= 0:
            bot.answer_callback_query(call.id, f"❌ На складе нет ресурса {res_name} для заправки шкафа! Иди на фарм.", show_alert=True)
            return
            
        to_add = min(available, max_res)
        # Списываем со склада
        add_storage_item(uid, res_name, -to_add)
        
        # Начисляем время (макс 24ч для дерева/камня/железа, 48ч для МВК)
        hours_added = to_add / tier_info["upkeep_rate_per_hour"]
        new_paid_until = max(now, p["cabinet_paid_until"]) + (hours_added * 3600)
        
        # Ограничиваем потолком шкафа
        max_allowed = now + (tier_info["max_cabinet_hours"] * 3600)
        final_paid_until = min(max_allowed, new_paid_until)
        
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("UPDATE players SET cabinet_paid_until = ?, is_decaying = 0 WHERE user_id = ?",
                  (final_paid_until, uid))
        conn.commit()
        conn.close()
        
        bot.answer_callback_query(call.id, f"✅ Шкаф пополнен на {int(hours_added)} ч.! Списано {to_add} {res_name}.")
        return

    # 9. Улучшение стен базы
    if call.data == "upgrade_base":
        cur_tier = p["base_tier"]
        tier_order = ["wood", "stone", "metal", "hqm"]
        cur_idx = tier_order.index(cur_tier) if cur_tier in tier_order else 0
        if cur_idx >= len(tier_order) - 1:
            bot.answer_callback_query(call.id, "🛡 У тебя уже максимальный уровень базы — МВК-бункер!", show_alert=True)
            return
            
        next_tier = tier_order[cur_idx + 1]
        next_info = config.BASE_TIERS[next_tier]
        cost = next_info["upgrade_cost"]
        
        has_all = True
        cost_lines = []
        for res_k, res_amt in cost.items():
            avail = get_storage_item(uid, res_k)
            r_title = RES_NAMES.get(res_k, (res_k, ""))[0]
            status_icon = "✅" if avail >= res_amt else "❌"
            cost_lines.append(f"• {status_icon} {r_title}: <b>{avail} / {res_amt}</b>")
            if avail < res_amt:
                has_all = False
                
        text = (
            f"⬆️ <b>УЛУЧШЕНИЕ БАЗЫ: {config.BASE_TIERS[cur_tier]['name']} ➔ {next_info['name']}</b>\n\n"
            f"<b>Требуемые ресурсы в сундуке:</b>\n" + "\n".join(cost_lines) + "\n\n"
            f"<b>Преимущества {next_info['name']}:</b>\n"
            f"• Вместимость сундука: до <b>{next_info['chest_limits']['res']}</b> ед. ресурсов\n"
            f"• Вместимость шкафа: <b>{next_info['max_cabinet_hours']} ч.</b> ({next_info['max_cabinet_res']} {next_info['upkeep_res']})\n"
            f"• Стойкость к рейдам: вскрывается только через {next_info['raid_item']} ({next_info['raid_count']} шт.)"
        )
        markup = types.InlineKeyboardMarkup(row_width=1)
        if has_all:
            markup.add(types.InlineKeyboardButton(f"🚀 Улучшить стены до {next_info['name']}!", callback_data=f"do_upgrade_{next_tier}"))
        else:
            markup.add(types.InlineKeyboardButton("⛏ Пойти нафармить ресурсов", callback_data="menu_excursions"))
        markup.add(types.InlineKeyboardButton("🔙 Назад к базе", callback_data="menu_base"))
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("do_upgrade_"):
        target_tier = call.data.replace("do_upgrade_", "")
        target_info = config.BASE_TIERS.get(target_tier)
        if not target_info:
            return
        cost = target_info["upgrade_cost"]
        for res_k, res_amt in cost.items():
            if get_storage_item(uid, res_k) < res_amt:
                bot.answer_callback_query(call.id, f"❌ Недостаточно {res_k}!", show_alert=True)
                return
        for res_k, res_amt in cost.items():
            add_storage_item(uid, res_k, -res_amt)
            
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("UPDATE players SET base_tier = ?, is_decaying = 0, cabinet_paid_until = ? WHERE user_id = ?",
                  (target_tier, now + (target_info['max_cabinet_hours'] * 3600), uid))
        conn.commit()
        conn.close()
        
        bot.answer_callback_query(call.id, f"🎉 База успешно улучшена до {target_info['name']}!", show_alert=True)
        render_base_menu(uid, call.message.chat.id, message_id=call.message.message_id, is_edit=True, call=call)
        return

    # Установка турели на базу (требуется комплект: турель + ветряк + аккумулятор)
    if call.data == "install_turret":
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
        p = c.fetchone()
        has_turret = p["has_turret"] if "has_turret" in p.keys() else 0
        if has_turret:
            conn.close()
            try:
                bot.answer_callback_query(call.id, "❌ На базе уже установлена 1 авто-турель! Больше одной поставить нельзя.", show_alert=True)
            except Exception:
                pass
            return
            
        st_t = get_storage_item(uid, "turret", conn=conn)
        st_wm = get_storage_item(uid, "windmill", conn=conn)
        st_bat = get_storage_item(uid, "battery", conn=conn)
        
        missing = []
        if st_t <= 0:
            missing.append("• 🔫 Авто-турель: 0/1 (выбивается с Патрульного вертолёта 🚁)")
        if st_wm <= 0:
            missing.append("• 🌬 Ветрогенератор: 0/1 (крафтится на Т3 верстаке: 500 МВК + 1000 скрапа)")
        if st_bat <= 0:
            missing.append("• 🔋 Большой аккумулятор: 0/1 (крафтится на Т3 верстаке: 500 МВК + 1000 скрапа)")
            
        if missing:
            conn.close()
            missing_text = "\n".join(missing)
            try:
                bot.answer_callback_query(
                    call.id,
                    f"❌ Не хватает компонентов для питания турели!\n\nДля подключения требуются ВСЕ 3 компонента на складе:\n{missing_text}\n\nСкрафти электрику в меню «🔨 Крафт» ➔ «⚡ Электрика»!",
                    show_alert=True
                )
            except Exception:
                pass
            return
            
        add_storage_item(uid, "turret", -1, conn=conn)
        add_storage_item(uid, "windmill", -1, conn=conn)
        add_storage_item(uid, "battery", -1, conn=conn)
        c.execute("UPDATE players SET has_turret = 1, turret_ammo = 0 WHERE user_id = ?", (uid,))
        conn.commit()
        conn.close()
        
        try:
            bot.answer_callback_query(
                call.id,
                "🎉 Авто-турель подключена к ветряку и аккумулятору!\nСистема питания в строю. Не забудь зарядить её патронами 5.56 мм.",
                show_alert=True
            )
        except Exception:
            pass
        render_base_menu(uid, call.message.chat.id, message_id=call.message.message_id, is_edit=True, call=call)
        return

    # Заправка турели патронами (до 300 шт. 5.56 мм)
    if call.data == "fill_turret_ammo":
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM players WHERE user_id = ?", (uid,))
        p = c.fetchone()
        has_turret = p["has_turret"] if "has_turret" in p.keys() else 0
        if not has_turret:
            conn.close()
            try:
                bot.answer_callback_query(call.id, "❌ Сначала установи турель на базу!", show_alert=True)
            except Exception:
                pass
            return
            
        cur_t_ammo = p["turret_ammo"] if "turret_ammo" in p.keys() else 0
        need_ammo = max(0, 300 - cur_t_ammo)
        if need_ammo <= 0:
            conn.close()
            try:
                bot.answer_callback_query(call.id, "✅ Барабан турели полон под завязку (300 / 300 шт.)!", show_alert=True)
            except Exception:
                pass
            return
            
        avail_556 = get_storage_item(uid, "ammo_556", conn=conn) + get_storage_item(uid, "rifle_ammo", conn=conn)
        if avail_556 <= 0:
            conn.close()
            try:
                bot.answer_callback_query(call.id, "❌ На складе базы нет патронов 5.56 мм! Скрафти их в /craft.", show_alert=True)
            except Exception:
                pass
            return
            
        actual_add = min(need_ammo, avail_556)
        st_556 = get_storage_item(uid, "ammo_556", conn=conn)
        from_556 = min(actual_add, st_556)
        from_legacy = actual_add - from_556
        if from_556 > 0:
            add_storage_item(uid, "ammo_556", -from_556, conn=conn)
        if from_legacy > 0:
            add_storage_item(uid, "rifle_ammo", -from_legacy, conn=conn)
        c.execute("UPDATE players SET turret_ammo = turret_ammo + ? WHERE user_id = ?", (actual_add, uid))
        conn.commit()
        conn.close()
        
        try:
            bot.answer_callback_query(call.id, f"✅ В турель заряжено: +{actual_add} шт. (всего: {cur_t_ammo + actual_add} / 300)")
        except Exception:
            pass
        render_base_menu(uid, call.message.chat.id, message_id=call.message.message_id, is_edit=True, call=call)
        return

    # 10. Меню верстака
    if call.data == "menu_workbench":
        wb_lvl = p["workbench_level"]
        markup = types.InlineKeyboardMarkup(row_width=1)
        text = f"🛠 <b>ВЕРСТАКИ И ИССЛЕДОВАНИЯ</b>\n\nТекущий уровень верстака: <b>{wb_lvl}</b>\n\n"
        
        if wb_lvl == 0:
            c_scrap = get_storage_item(uid, "scrap")
            c_wood = get_storage_item(uid, "wood")
            c_metal = get_storage_item(uid, "metal")
            has_all = (c_scrap >= 50 and c_wood >= 300 and c_metal >= 100)
            
            text += (
                "<b>Верстак 1 уровня:</b>\n"
                "Открывает изучение: Револьвер, 9мм патроны, Коктейль Молотова, Хазмат.\n\n"
                "<b>Стоимость сборки:</b>\n"
                f"• {'✅' if c_scrap>=50 else '❌'} ⚙️ Скрап: <b>{c_scrap} / 50</b>\n"
                f"• {'✅' if c_wood>=300 else '❌'} 🪵 Дерево: <b>{c_wood} / 300</b>\n"
                f"• {'✅' if c_metal>=100 else '❌'} 🔩 Металл: <b>{c_metal} / 100</b>\n"
            )
            if has_all:
                markup.add(types.InlineKeyboardButton("🛠 Собрать Верстак 1 уровня", callback_data="craft_wb_1"))
            else:
                markup.add(types.InlineKeyboardButton("⛏ Пойти фармить ресурсы", callback_data="menu_excursions"))
        elif wb_lvl == 1:
            c_scrap = get_storage_item(uid, "scrap")
            c_metal = get_storage_item(uid, "metal")
            c_hqm = get_storage_item(uid, "hqm")
            has_all = (c_scrap >= 250 and c_metal >= 500 and c_hqm >= 15)
            
            text += (
                "<b>Верстак 2 уровня:</b>\n"
                "Открывает изучение: ПЭшка, СМГ, Гарпун и стрелы, Железная кирка, Боевой нож, Медшприц, Сачель.\n\n"
                "<b>Стоимость улучшения:</b>\n"
                f"• {'✅' if c_scrap>=250 else '❌'} ⚙️ Скрап: <b>{c_scrap} / 250</b>\n"
                f"• {'✅' if c_metal>=500 else '❌'} 🔩 Металл: <b>{c_metal} / 500</b>\n"
                f"• {'✅' if c_hqm>=15 else '❌'} 🦾 МВК: <b>{c_hqm} / 15</b>\n"
            )
            if has_all:
                markup.add(types.InlineKeyboardButton("🛠 Собрать Верстак 2 уровня", callback_data="craft_wb_2"))
            else:
                markup.add(types.InlineKeyboardButton("⛏ Пойти фармить ресурсы", callback_data="menu_excursions"))
        elif wb_lvl == 2:
            c_scrap = get_storage_item(uid, "scrap")
            c_metal = get_storage_item(uid, "metal")
            c_hqm = get_storage_item(uid, "hqm")
            has_all = (c_scrap >= 750 and c_metal >= 1000 and c_hqm >= 50)
            
            text += (
                "<b>Верстак 3 уровня (Элитный):</b>\n"
                "Открывает изучение: АК-47 (Калаш), Патроны 5.56, Сет Дорожных знаков, МВК-броню, Ракеты, Взрывчатку С4, Ветряк и АКБ.\n\n"
                "<b>Стоимость улучшения:</b>\n"
                f"• {'✅' if c_scrap>=750 else '❌'} ⚙️ Скрап: <b>{c_scrap} / 750</b>\n"
                f"• {'✅' if c_metal>=1000 else '❌'} 🔩 Металл: <b>{c_metal} / 1000</b>\n"
                f"• {'✅' if c_hqm>=50 else '❌'} 🦾 МВК: <b>{c_hqm} / 50</b>\n"
            )
            if has_all:
                markup.add(types.InlineKeyboardButton("🛠 Собрать Верстак 3 уровня", callback_data="craft_wb_3"))
            else:
                markup.add(types.InlineKeyboardButton("⛏ Пойти фармить ресурсы", callback_data="menu_excursions"))
        else:
            text += "👑 <b>У вас установлен максимальный Верстак 3 уровня!</b>\nОткрыт доступ ко всем технологиям острова."

        markup.add(types.InlineKeyboardButton("🔬 Изучение чертежей", callback_data="menu_research"))
        markup.add(types.InlineKeyboardButton("🔨 Меню крафта", callback_data="menu_craft"))
        markup.add(types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main"))
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("craft_wb_"):
        target_lvl = int(call.data.replace("craft_wb_", ""))
        reqs = {
            1: {"scrap": 50, "wood": 300, "metal": 100},
            2: {"scrap": 250, "metal": 500, "hqm": 15},
            3: {"scrap": 750, "metal": 1000, "hqm": 50}
        }[target_lvl]
        
        for k, v in reqs.items():
            if get_storage_item(uid, k) < v:
                bot.answer_callback_query(call.id, f"❌ Не хватает ресурса {k}!", show_alert=True)
                return
        for k, v in reqs.items():
            add_storage_item(uid, k, -v)
            
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("UPDATE players SET workbench_level = ? WHERE user_id = ?", (target_lvl, uid))
        conn.commit()
        conn.close()
        
        bot.answer_callback_query(call.id, f"🎉 Верстак {target_lvl} уровня успешно построен!", show_alert=True)
        # Обновляем меню
        p = get_or_create_player(uid, "", "")
        call.data = "menu_workbench"
        # Вызываем показ верстака
        wb_lvl = target_lvl
        text = f"🛠 <b>ВЕРСТАКИ И ИССЛЕДОВАНИЯ</b>\n\nТекущий уровень верстака: <b>{wb_lvl}</b>\n\n🎉 Верстак успешно улучшен!"
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(types.InlineKeyboardButton("🔬 Изучение чертежей", callback_data="menu_research"))
        markup.add(types.InlineKeyboardButton("🔨 Меню крафта", callback_data="menu_craft"))
        markup.add(types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main"))
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    # 11. Меню Печи
    if call.data == "menu_furnace":
        p = get_or_create_player(uid, "", "")
        markup = types.InlineKeyboardMarkup(row_width=1)
        
        if not p["has_furnace"]:
            c_stone = get_storage_item(uid, "stone")
            c_wood = get_storage_item(uid, "wood")
            c_fuel = get_storage_item(uid, "fuel")
            has_all = (c_stone >= 200 and c_wood >= 100 and c_fuel >= 50)
            
            text = (
                "🔥 <b>ПЕЧЬ ДЛЯ ПЛАВКИ РУДЫ И ОБЖИГА УГЛЯ</b>\n\n"
                "Печь необходима для переплавки железной, серной и МВК руды в чистые слитки металла, а также получения угля для пороха.\n\n"
                "<b>Стоимость постройки (1 раз на базу):</b>\n"
                f"• {'✅' if c_stone>=200 else '❌'} 🪨 Камень: <b>{c_stone} / 200</b>\n"
                f"• {'✅' if c_wood>=100 else '❌'} 🪵 Дерево: <b>{c_wood} / 100</b>\n"
                f"• {'✅' if c_fuel>=50 else '❌'} 🛢 Топливо (ТНК): <b>{c_fuel} / 50</b>\n"
            )
            if has_all:
                markup.add(types.InlineKeyboardButton("🔥 Построить печь", callback_data="build_furnace"))
            else:
                markup.add(types.InlineKeyboardButton("⛏ Пойти фармить ресурсы", callback_data="menu_excursions"))
        else:
            conn = database.get_connection()
            c = conn.cursor()
            c.execute("SELECT * FROM furnaces WHERE user_id = ?", (uid,))
            f_row = c.fetchone()
            conn.close()
            
            text = "🔥 <b>ПЕЧЬ ДЛЯ ПЛАВКИ РУДЫ И ОБЖИГА УГЛЯ</b>\n\n"
            
            if f_row and f_row["is_burning"]:
                finish_f = f_row["start_time"] + f_row["duration_seconds"]
                left_f = max(0, int(finish_f - now))
                if left_f > 0:
                    text += (
                        f"⏳ <b>Идёт активная плавка: {f_row['ore_type']}!</b>\n"
                        f"Осталось ждать: <b>{left_f // 60} мин. {left_f % 60} сек.</b>\n\n"
                        "<i>(Печь работает в фоне в реальном времени, ты можешь спокойно идти на вылазку)</i>"
                    )
                    markup.add(types.InlineKeyboardButton("🔄 Обновить статус печи", callback_data="menu_furnace"))
                else:
                    text += "✅ <b>Плавка завершена!</b> Чистый металл/сера и уголь готовы."
                    markup.add(types.InlineKeyboardButton("📥 Забрать готовую плавку в сундук", callback_data="collect_furnace"))
            else:
                ore_m = get_storage_item(uid, "ore_metal")
                ore_s = get_storage_item(uid, "ore_sulfur")
                ore_h = get_storage_item(uid, "ore_hqm")
                wood_cnt = get_storage_item(uid, "wood")

                def format_smelt_time(secs):
                    if secs < 60:
                        return f"{secs} сек."
                    m = secs // 60
                    s = secs % 60
                    return f"{m} мин. {s} сек." if s > 0 else f"{m} мин."

                # Расчёт доступных загрузок (максимум до 200 ед.)
                load_m = max(0, min(200, ore_m, wood_cnt))
                dur_m = int(round(load_m * 1.2)) if load_m > 0 else 0

                load_s = max(0, min(200, ore_s, wood_cnt))
                dur_s = int(round(load_s * 1.2)) if load_s > 0 else 0

                load_h = max(0, min(20, ore_h, wood_cnt // 10))
                dur_h = int(round(load_h * 12)) if load_h > 0 else 0

                load_c = max(0, min(200, wood_cnt))
                dur_c = int(round(load_c * 1.2)) if load_c > 0 else 0
                
                text += (
                    "Вместимость печи увеличена: <b>до 200 единиц</b> за одну загрузку!\n"
                    "⏱ <i>Скорость плавки: 1.2 сек. на 1 руду (1:1 с деревом). Например: 45 руды = 54 сек, 200 руды = 4 мин.</i>\n\n"
                    f"📦 <b>Твои запасы на складе:</b>\n"
                    f"• 🪵 Дерево: <b>{wood_cnt}</b>\n"
                    f"• 🪨 Жел. руда: <b>{ore_m}</b> | Серная руда: <b>{ore_s}</b> | МВК руда: <b>{ore_h}</b>\n\n"
                    "<b>Выбери загрузку печи:</b>"
                )
                markup = types.InlineKeyboardMarkup(row_width=1)
                
                # Металл
                if load_m > 0:
                    markup.add(types.InlineKeyboardButton(f"🔩 Плавить Металл ({load_m} шт. ➔ {format_smelt_time(dur_m)})", callback_data=f"smelt_metal_{load_m}"))
                    if load_m > 50:
                        markup.add(types.InlineKeyboardButton("🔩 Быстрая партия (50 шт. ➔ 1 мин.)", callback_data="smelt_metal_50"))
                else:
                    markup.add(types.InlineKeyboardButton("🔩 Плавить Металл (нет руды или дерева)", callback_data="smelt_none"))

                # Сера
                if load_s > 0:
                    markup.add(types.InlineKeyboardButton(f"💥 Плавить Серу ({load_s} шт. ➔ {format_smelt_time(dur_s)})", callback_data=f"smelt_sulfur_{load_s}"))
                    if load_s > 50:
                        markup.add(types.InlineKeyboardButton("💥 Быстрая партия (50 шт. ➔ 1 мин.)", callback_data="smelt_sulfur_50"))
                else:
                    markup.add(types.InlineKeyboardButton("💥 Плавить Серу (нет руды или дерева)", callback_data="smelt_none"))

                # МВК
                if load_h > 0:
                    markup.add(types.InlineKeyboardButton(f"🦾 Плавить МВК ({load_h} шт. ➔ {format_smelt_time(dur_h)})", callback_data=f"smelt_hqm_{load_h}"))
                else:
                    markup.add(types.InlineKeyboardButton("🦾 Плавить МВК (нужно 1 руда + 10 дерева)", callback_data="smelt_none"))

                # Уголь
                if load_c > 0:
                    markup.add(types.InlineKeyboardButton(f"🖤 Нажечь Угля ({load_c} дерева ➔ {format_smelt_time(dur_c)})", callback_data=f"smelt_coal_{load_c}"))
                else:
                    markup.add(types.InlineKeyboardButton("🖤 Нажечь Угля (нет дерева)", callback_data="smelt_none"))
                
            has_lf = p["has_large_furnace"] if "has_large_furnace" in p.keys() else 0
            if has_lf > 0:
                btn_txt = f"🏭 Перейти к БОЛЬШИМ ПЕЧАМ ({has_lf} шт.)" if has_lf > 1 else "🏭 Перейти к БОЛЬШОЙ ПЕЧИ (500/1000 шт.)"
                markup.add(types.InlineKeyboardButton(btn_txt, callback_data="menu_large_furnace"))
            if has_lf < 2:
                conn_lf = database.get_connection()
                st_lf = get_storage_item(uid, "large_furnace", conn=conn_lf)
                conn_lf.close()
                if st_lf > 0:
                    inst_txt = f"🏭 Установить 2-ю Большую печь ({st_lf} в сундуке)" if has_lf == 1 else f"🏭 Установить Большую печь ({st_lf} в сундуке)"
                    markup.add(types.InlineKeyboardButton(inst_txt, callback_data="install_large_furnace"))

        markup.add(types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main"))
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    # Постройка печи
    if call.data == "build_furnace":
        c_stone = get_storage_item(uid, "stone")
        c_wood = get_storage_item(uid, "wood")
        c_fuel = get_storage_item(uid, "fuel")
        if c_stone < 200 or c_wood < 100 or c_fuel < 50:
            bot.answer_callback_query(call.id, "❌ Не хватает ресурсов на постройку печи!", show_alert=True)
            return
        add_storage_item(uid, "stone", -200)
        add_storage_item(uid, "wood", -100)
        add_storage_item(uid, "fuel", -50)
        
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("UPDATE players SET has_furnace = 1 WHERE user_id = ?", (uid,))
        conn.commit()
        conn.close()
        
        bot.answer_callback_query(call.id, "🎉 Печь успешно построена на твоей базе!", show_alert=True)
        # Перерисовываем
        call.data = "menu_furnace"
        on_callback_query(call)
        return

    # Запуск плавки (до 200 единиц)
    if call.data == "smelt_none":
        bot.answer_callback_query(call.id, "❌ Недостаточно руды или дерева на складе базы!", show_alert=True)
        return

    if call.data.startswith("smelt_") and not call.data.startswith("smelt_lf"):
        parts = call.data.split("_")
        mode = parts[1] # metal, sulfur, hqm, coal
        target_amt = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 50

        wood_avail = get_storage_item(uid, "wood")
        if wood_avail <= 0:
            bot.answer_callback_query(call.id, "❌ На складе базы нет дерева для растопки!", show_alert=True)
            return

        if mode == "metal":
            ore_avail = get_storage_item(uid, "ore_metal")
            actual_load = min(200, target_amt, ore_avail, wood_avail)
            if actual_load <= 0:
                bot.answer_callback_query(call.id, "❌ Недостаточно железной руды или дерева!", show_alert=True)
                return
            wood_needed = actual_load
            ore_needed = actual_load
            ore_key = "ore_metal"
            ore_type_str = "Металл"
            duration = int(round(actual_load * 1.2))
        elif mode == "sulfur":
            ore_avail = get_storage_item(uid, "ore_sulfur")
            actual_load = min(200, target_amt, ore_avail, wood_avail)
            if actual_load <= 0:
                bot.answer_callback_query(call.id, "❌ Недостаточно серной руды или дерева!", show_alert=True)
                return
            wood_needed = actual_load
            ore_needed = actual_load
            ore_key = "ore_sulfur"
            ore_type_str = "Сера"
            duration = int(round(actual_load * 1.2))
        elif mode == "hqm":
            ore_avail = get_storage_item(uid, "ore_hqm")
            actual_load = min(20, target_amt, ore_avail, wood_avail // 10)
            if actual_load <= 0:
                bot.answer_callback_query(call.id, "❌ Для плавки 1 МВК нужно 1 руда и 10 дерева!", show_alert=True)
                return
            wood_needed = actual_load * 10
            ore_needed = actual_load
            ore_key = "ore_hqm"
            ore_type_str = "МВК"
            duration = int(round(actual_load * 12))
        elif mode == "coal":
            actual_load = min(200, target_amt, wood_avail)
            if actual_load <= 0:
                bot.answer_callback_query(call.id, "❌ Нет дерева для обжига угля!", show_alert=True)
                return
            wood_needed = actual_load
            ore_needed = 0
            ore_key = None
            ore_type_str = "Чистый уголь"
            duration = int(round(actual_load * 1.2))
        else:
            return

        # Списываем ресурсы со склада
        add_storage_item(uid, "wood", -wood_needed)
        if ore_key:
            add_storage_item(uid, ore_key, -ore_needed)

        # Записываем в БД
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("""
        INSERT OR REPLACE INTO furnaces (user_id, wood_in, ore_type, ore_in, start_time, duration_seconds, is_burning)
        VALUES (?, ?, ?, ?, ?, ?, 1)
        """, (uid, wood_needed, ore_type_str, ore_needed, now, duration))
        conn.commit()
        conn.close()

        def format_smelt_time(secs):
            if secs < 60:
                return f"{secs} сек."
            m = secs // 60
            s = secs % 60
            return f"{m} мин. {s} сек." if s > 0 else f"{m} мин."

        dur_text = format_smelt_time(duration)
        bot.answer_callback_query(call.id, f"🔥 Загружено {ore_needed or wood_needed} шт.! Плавка займёт {dur_text}.")
        
        text = (
            f"🔥 <b>ИДЁТ ПЛАВКА: {ore_type_str.upper()}!</b>\n\n"
            f"📦 Загружено: <b>{ore_needed or wood_needed} ед.</b> (дров в топке: {wood_needed})\n"
            f"⏳ Время плавки: <b>{dur_text}</b>\n\n"
            "Дрова трещат, металл плавится...\n"
            "<i>(Печь плавит в реальном времени, можешь спокойно идти на фарм или вылазку!)</i>"
        )
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(types.InlineKeyboardButton("🔄 Проверить готовность", callback_data="menu_furnace"))
        markup.add(types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main"))
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    # Забрать готовую плавку
    if call.data == "collect_furnace":
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM furnaces WHERE user_id = ?", (uid,))
        f_row = c.fetchone()
        
        if not f_row or not f_row["is_burning"]:
            bot.answer_callback_query(call.id, "Печь пуста!", show_alert=True)
            conn.close()
            return
            
        finish_f = f_row["start_time"] + f_row["duration_seconds"]
        if now < finish_f:
            left_f = int(finish_f - now)
            bot.answer_callback_query(call.id, f"⏳ Ещё плавится! Подожди {left_f} сек.", show_alert=True)
            conn.close()
            return
            
        # Выдаём результат пропорционально загрузке
        wood_burned = f_row["wood_in"]
        ore_melted = f_row["ore_in"]
        ore_str = f_row["ore_type"]

        charcoal_got = int(round(wood_burned * 0.8))
        add_storage_item(uid, "charcoal", charcoal_got)
        out_desc = [f"• 🖤 Уголь: <b>+{charcoal_got} ед.</b>"]
        
        if ore_str == "Металл":
            add_storage_item(uid, "metal", ore_melted)
            out_desc.append(f"• 🔩 Металл: <b>+{ore_melted} ед.</b>")
        elif ore_str == "Сера":
            add_storage_item(uid, "sulfur", ore_melted)
            out_desc.append(f"• 💥 Чистая сера: <b>+{ore_melted} ед.</b>")
        elif ore_str == "МВК":
            add_storage_item(uid, "hqm", ore_melted)
            out_desc.append(f"• 🦾 Слитки МВК: <b>+{ore_melted} ед.</b>")
            
        c.execute("UPDATE furnaces SET is_burning = 0, ore_type = NULL, ore_in = 0 WHERE user_id = ?", (uid,))
        conn.commit()
        conn.close()
        
        bot.answer_callback_query(call.id, "🎉 Плавка выгружена в твой сундук!")
        text = (
            "🎉 <b>ПЛАВКА УСПЕШНО ЗАВЕРШЕНА!</b>\n\n"
            "<b>Все ресурсы перенесены в сундук базы:</b>\n"
            + "\n".join(out_desc) + "\n\n"
            "<i>Теперь можно крафтить патроны, верстаки или улучшать стены!</i>"
        )
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(
            types.InlineKeyboardButton("🔥 Плавить ещё", callback_data="menu_furnace"),
            types.InlineKeyboardButton("📦 Открыть склад", callback_data="menu_chest"),
            types.InlineKeyboardButton("🔨 Меню крафта", callback_data="menu_craft"),
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    # Установка Большой печи
    if call.data == "install_large_furnace":
        p = get_or_create_player(uid, "", "")
        has_lf = p["has_large_furnace"] if "has_large_furnace" in p.keys() else 0
        if has_lf >= 2:
            bot.answer_callback_query(call.id, "❌ На твоей базе уже установлено максимальное количество Больших печей (2 шт.)!", show_alert=True)
            return

        st_lf = get_storage_item(uid, "large_furnace")
        if st_lf <= 0:
            bot.answer_callback_query(call.id, "❌ У тебя в сундуке нет Большой печи! Её можно выбить только в Красной комнате Радтауна.", show_alert=True)
            return

        add_storage_item(uid, "large_furnace", -1)
        new_cnt = has_lf + 1
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("UPDATE players SET has_large_furnace = ? WHERE user_id = ?", (new_cnt, uid))
        conn.commit()
        conn.close()

        bot.answer_callback_query(call.id, f"🎉 Большая печь №{new_cnt} успешно установлена на твоей базе!", show_alert=True)
        show_large_furnace_menu(uid, call.message.chat.id, call.message.message_id)
        return

    # Меню Большой печи
    if call.data == "menu_large_furnace":
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass
        show_large_furnace_menu(uid, call.message.chat.id, call.message.message_id)
        return

    # Запуск плавки в Большой печи
    if call.data == "smelt_lf_none":
        bot.answer_callback_query(call.id, "❌ Для Большой печи требуется минимум 500 руды и 500 дерева на складе!", show_alert=True)
        return

    if call.data.startswith("smelt_lf_"):
        parts = call.data.split("_")
        if len(parts) == 5:
            target_slot = int(parts[2])
            mode = parts[3]
            amt = int(parts[4])
        elif len(parts) == 4:
            mode = parts[2]
            amt = int(parts[3])
            target_slot = 1
        else:
            return

        p = get_or_create_player(uid, "", "")
        has_lf = p["has_large_furnace"] if "has_large_furnace" in p.keys() else 0
        if target_slot > has_lf:
            bot.answer_callback_query(call.id, f"❌ Большая печь №{target_slot} ещё не установлена на базе!", show_alert=True)
            return

        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM large_furnaces WHERE user_id = ? AND slot = ?", (uid, target_slot))
        lf_row = c.fetchone()
        conn.close()

        if lf_row and lf_row["is_burning"]:
            bot.answer_callback_query(call.id, f"❌ В Большой печи №{target_slot} уже идёт плавка!", show_alert=True)
            return

        wood_avail = get_storage_item(uid, "wood")
        if mode in ("metal", "sulfur", "coal"):
            wood_needed = amt
            if wood_avail < wood_needed:
                bot.answer_callback_query(call.id, f"❌ Недостаточно дерева! Нужно {wood_needed} ед. на складе.", show_alert=True)
                return
            duration = int(round(amt * 1.8))
            if mode == "metal":
                ore_needed = amt
                ore_key = "ore_metal"
                ore_type_str = "Металл"
            elif mode == "sulfur":
                ore_needed = amt
                ore_key = "ore_sulfur"
                ore_type_str = "Сера"
            elif mode == "coal":
                ore_needed = 0
                ore_key = None
                ore_type_str = "Чистый уголь"

            if ore_key and get_storage_item(uid, ore_key) < ore_needed:
                bot.answer_callback_query(call.id, f"❌ Недостаточно руды! Нужно {ore_needed} ед. на складе.", show_alert=True)
                return
        elif mode == "hqm":
            ore_needed = amt
            wood_needed = amt * 10
            ore_key = "ore_hqm"
            ore_type_str = "МВК"
            duration = int(round(amt * 18))
            if wood_avail < wood_needed or get_storage_item(uid, ore_key) < ore_needed:
                bot.answer_callback_query(call.id, f"❌ Для {amt} МВК нужно {ore_needed} руды МВК и {wood_needed} дерева!", show_alert=True)
                return
        else:
            return

        add_storage_item(uid, "wood", -wood_needed)
        if ore_key:
            add_storage_item(uid, ore_key, -ore_needed)

        conn = database.get_connection()
        c = conn.cursor()
        c.execute("""
        INSERT OR REPLACE INTO large_furnaces (user_id, slot, wood_in, ore_type, ore_in, start_time, duration_seconds, is_burning)
        VALUES (?, ?, ?, ?, ?, ?, ?, 1)
        """, (uid, target_slot, wood_needed, ore_type_str, ore_needed, now, duration))
        conn.commit()
        conn.close()

        dur_text = f"{duration // 60} мин."
        bot.answer_callback_query(call.id, f"🏭 Большая печь №{target_slot} запущена! {ore_needed or wood_needed} шт. (Плавка: {dur_text}).")
        show_large_furnace_menu(uid, call.message.chat.id, call.message.message_id)
        return

    # Забрать плавку из Большой печи
    if call.data.startswith("collect_large_furnace"):
        conn = database.get_connection()
        c = conn.cursor()
        if call.data == "collect_large_furnace_all":
            c.execute("SELECT * FROM large_furnaces WHERE user_id = ? AND is_burning = 1", (uid,))
            rows = c.fetchall()
        elif call.data.endswith("_1"):
            c.execute("SELECT * FROM large_furnaces WHERE user_id = ? AND slot = 1 AND is_burning = 1", (uid,))
            rows = c.fetchall()
        elif call.data.endswith("_2"):
            c.execute("SELECT * FROM large_furnaces WHERE user_id = ? AND slot = 2 AND is_burning = 1", (uid,))
            rows = c.fetchall()
        else:
            c.execute("SELECT * FROM large_furnaces WHERE user_id = ? AND is_burning = 1", (uid,))
            rows = c.fetchall()

        if not rows:
            conn.close()
            bot.answer_callback_query(call.id, "Большая печь пуста!", show_alert=True)
            return

        ready_rows = [r for r in rows if now >= r["start_time"] + r["duration_seconds"]]
        if not ready_rows:
            conn.close()
            first_row = rows[0]
            left_lf = int(first_row["start_time"] + first_row["duration_seconds"] - now)
            bot.answer_callback_query(call.id, f"⏳ Ещё плавится! Подожди {max(0, left_lf) // 60} мин. {max(0, left_lf) % 60} сек.", show_alert=True)
            return

        total_charcoal = 0
        total_metal = 0
        total_sulfur = 0
        total_hqm = 0

        for r in ready_rows:
            wood_burned = r["wood_in"]
            ore_melted = r["ore_in"]
            ore_str = r["ore_type"]
            s = r["slot"]

            charcoal_got = int(round(wood_burned * 0.8))
            total_charcoal += charcoal_got

            if ore_str == "Металл":
                total_metal += ore_melted
            elif ore_str == "Сера":
                total_sulfur += ore_melted
            elif ore_str == "МВК":
                total_hqm += ore_melted

            c.execute("UPDATE large_furnaces SET is_burning = 0, ore_type = NULL, ore_in = 0, wood_in = 0 WHERE user_id = ? AND slot = ?", (uid, s))

        conn.commit()
        conn.close()

        if total_charcoal > 0:
            add_storage_item(uid, "charcoal", total_charcoal)
        if total_metal > 0:
            add_storage_item(uid, "metal", total_metal)
        if total_sulfur > 0:
            add_storage_item(uid, "sulfur", total_sulfur)
        if total_hqm > 0:
            add_storage_item(uid, "hqm", total_hqm)

        bot.answer_callback_query(call.id, "🎉 Плавка выгружена в твой сундук!")
        show_large_furnace_menu(uid, call.message.chat.id, call.message.message_id)
        return
        return

    # 12. ГЛАВНОЕ МЕНЮ КРАФТА
    if call.data == "menu_craft":
        p = get_or_create_player(uid, "", "")
        wb_lvl = p["workbench_level"]
        
        text = (
            f"🔨 <b>МЕНЮ КРАФТА ПРЕДМЕТОВ</b>\n\n"
            f"🛠 Твой текущий верстак: <b>Уровень {wb_lvl}</b>\n\n"
            "Выбери категорию для изготовления или изучения чертежей:"
        )
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(
            types.InlineKeyboardButton("🛠 Верстаки базы", callback_data="menu_workbench"),
            types.InlineKeyboardButton("🔬 Изучение чертежей", callback_data="menu_research")
        )
        markup.add(
            types.InlineKeyboardButton("🔥 Печь для плавки", callback_data="menu_furnace"),
            types.InlineKeyboardButton("⚡ Электрика (Турель)", callback_data="craft_cat_electric")
        )
        markup.add(
            types.InlineKeyboardButton("🔫 Оружие", callback_data="craft_cat_weapons"),
            types.InlineKeyboardButton("🛡 Броня и сеты", callback_data="craft_cat_armor")
        )
        markup.add(
            types.InlineKeyboardButton("⛏ Инструменты (Кирка/Нож)", callback_data="craft_cat_tools"),
            types.InlineKeyboardButton("🧨 Патроны и Порох", callback_data="craft_cat_ammo")
        )
        markup.add(
            types.InlineKeyboardButton("🩹 Медицина", callback_data="craft_cat_meds"),
            types.InlineKeyboardButton("💣 Взрывчатка для рейдов", callback_data="craft_cat_explosives")
        )
        markup.add(
            types.InlineKeyboardButton("🔙 Главное меню", callback_data="menu_main")
        )
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    # КАТЕГОРИЯ: ИНСТРУМЕНТЫ (КИРКА И НОЖ)
    if call.data == "craft_cat_tools":
        p = get_or_create_player(uid, "", "")
        wb_lvl = p["workbench_level"]
        user_bps = database.get_user_blueprints(uid)
        
        text = f"⛏ <b>КРАФТ ИНСТРУМЕНТОВ (Твой Верстак: Т{wb_lvl})</b>\n\n"
        markup = types.InlineKeyboardMarkup(row_width=1)
        
        for t_key, t_info in config.TOOLS.items():
            req_wb = t_info["tier"]
            bp_info = config.get_blueprint_info(t_key)
            is_learned = True if not bp_info else (t_key in user_bps)
            cost_parts = []
            can_craft = True
            
            for r_k, r_amt in t_info["craft_cost"].items():
                r_title = RES_NAMES.get(r_k, (r_k, ""))[0]
                avail = get_storage_item(uid, r_k)
                cost_parts.append(f"{r_title}: {avail}/{r_amt}")
                if avail < r_amt:
                    can_craft = False
            
            wb_ok = wb_lvl >= req_wb
            if not is_learned:
                status_wb = f"🔒 Нужен чертёж ({bp_info['cost']} ⚙️)"
            elif req_wb == 0:
                status_wb = "Без верстака"
            else:
                status_wb = f"Т{req_wb}" if wb_ok else f"🔒 Нужен Верстак Т{req_wb}"
            
            text += f"• <b>{t_info['name']}</b> ({status_wb})\n  {t_info['desc']}\n  Рецепт: {', '.join(cost_parts)}\n\n"
            
            if not is_learned:
                markup.add(types.InlineKeyboardButton(f"🔒 {t_info['name']} (Нужен чертёж)", callback_data=f"no_bp_alert_{t_key}"))
            elif wb_ok and can_craft:
                markup.add(types.InlineKeyboardButton(f"🔨 Скрафтить {t_info['name']}", callback_data=f"do_craft_tool_{t_key}"))
            elif not wb_ok:
                markup.add(types.InlineKeyboardButton(f"🔒 {t_info['name']} (Нужен Верстак Т{req_wb})", callback_data="menu_workbench"))
            else:
                markup.add(types.InlineKeyboardButton(f"❌ {t_info['name']} (Не хватает ресурсов)", callback_data="menu_chest"))
                
        markup.add(types.InlineKeyboardButton("🔙 Назад в меню крафта", callback_data="menu_craft"))
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("do_craft_tool_"):
        t_key = call.data.replace("do_craft_tool_", "")
        t_info = config.TOOLS.get(t_key)
        if not t_info:
            return
            
        p = get_or_create_player(uid, "", "")
        bp_info = config.get_blueprint_info(t_key)
        if bp_info and not database.is_blueprint_unlocked(uid, t_key):
            bot.answer_callback_query(call.id, f"❌ Чертёж «{t_info['name']}» ещё не изучен! Изучи его за {bp_info['cost']} ⚙️ на Верстаке.", show_alert=True)
            return

        if p["workbench_level"] < t_info["tier"]:
            bot.answer_callback_query(call.id, f"❌ Для крафта {t_info['name']} нужен Верстак {t_info['tier']} уровня!", show_alert=True)
            return
            
        for r_k, r_amt in t_info["craft_cost"].items():
            if get_storage_item(uid, r_k) < r_amt:
                bot.answer_callback_query(call.id, "❌ Недостаточно ресурсов на складе базы!", show_alert=True)
                return
                
        for r_k, r_amt in t_info["craft_cost"].items():
            add_storage_item(uid, r_k, -r_amt)
            
        add_storage_item(uid, t_key, 1)
        
        # Автоматическая экипировка, если слот пуст
        slot_col = "equipped_pickaxe" if t_info["type"] == "pickaxe" else "equipped_knife"
        if not p[slot_col]:
            add_storage_item(uid, t_key, -1)
            conn = database.get_connection()
            c = conn.cursor()
            c.execute(f"UPDATE players SET {slot_col} = ? WHERE user_id = ?", (t_key, uid))
            conn.commit()
            conn.close()
            bot.answer_callback_query(call.id, f"🎉 {t_info['name']} скрафчен и сразу экипирован в руки!", show_alert=True)
        else:
            bot.answer_callback_query(call.id, f"🎉 {t_info['name']} успешно скрафчен и добавлен в сундук!", show_alert=True)
            
        # Обновляем экран категории инструментов
        call.data = "craft_cat_tools"
        on_callback_query(call)
        return

    # КАТЕГОРИЯ: ОРУЖИЕ
    if call.data == "craft_cat_weapons":
        p = get_or_create_player(uid, "", "")
        wb_lvl = p["workbench_level"]
        user_bps = database.get_user_blueprints(uid)
        
        text = f"🔫 <b>КРАФТ И ИЗУЧЕНИЕ ОРУЖИЯ (Твой Верстак: Т{wb_lvl})</b>\n\n"
        markup = types.InlineKeyboardMarkup(row_width=1)
        
        for w_key, w_info in config.WEAPONS.items():
            req_wb = w_info["tier"]
            bp_info = config.get_blueprint_info(w_key)
            is_learned = True if not bp_info else (w_key in user_bps)
            cost_parts = []
            can_craft = True
            
            for r_k, r_amt in w_info["craft_cost"].items():
                r_title = RES_NAMES.get(r_k, (r_k, ""))[0]
                avail = get_storage_item(uid, r_k)
                cost_parts.append(f"{r_title}: {avail}/{r_amt}")
                if avail < r_amt:
                    can_craft = False
                    
            wb_ok = wb_lvl >= req_wb
            if not is_learned:
                status_wb = f"🔒 Нужен чертёж ({bp_info['cost']} ⚙️)"
            elif req_wb == 0:
                status_wb = "Без верстака"
            else:
                status_wb = f"Т{req_wb}" if wb_ok else f"🔒 Нужен Верстак Т{req_wb}"
            
            text += f"• <b>{w_info['name']}</b> ({status_wb})\n"
            text += f"  Урон: {w_info['damage']} | Рецепт: {', '.join(cost_parts)}\n\n"
            
            if not is_learned:
                markup.add(types.InlineKeyboardButton(f"🔒 {w_info['name']} (Нужен чертёж)", callback_data=f"no_bp_alert_{w_key}"))
            elif wb_ok and can_craft:
                markup.add(types.InlineKeyboardButton(f"🔨 Скрафтить {w_info['name']}", callback_data=f"do_craft_w_{w_key}"))
            elif not wb_ok:
                markup.add(types.InlineKeyboardButton(f"🔒 {w_info['name']} (Нужен Верстак Т{req_wb})", callback_data="menu_workbench"))
            else:
                markup.add(types.InlineKeyboardButton(f"❌ {w_info['name']} (Не хватает ресурсов)", callback_data="menu_chest"))
                
        markup.add(types.InlineKeyboardButton("🗡 Ножи для бочек (в категории Инструменты)", callback_data="craft_cat_tools"))
        markup.add(types.InlineKeyboardButton("🔙 Назад в меню крафта", callback_data="menu_craft"))
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("do_craft_w_"):
        w_key = call.data.replace("do_craft_w_", "")
        w_info = config.WEAPONS.get(w_key)
        if not w_info:
            return
        p = get_or_create_player(uid, "", "")
        bp_info = config.get_blueprint_info(w_key)
        if bp_info and not database.is_blueprint_unlocked(uid, w_key):
            bot.answer_callback_query(call.id, f"❌ Чертёж «{w_info['name']}» ещё не изучен! Изучи его за {bp_info['cost']} ⚙️ на Верстаке.", show_alert=True)
            return

        if p["workbench_level"] < w_info["tier"]:
            bot.answer_callback_query(call.id, f"❌ Нужен Верстак {w_info['tier']} уровня!", show_alert=True)
            return
        for r_k, r_amt in w_info["craft_cost"].items():
            if get_storage_item(uid, r_k) < r_amt:
                bot.answer_callback_query(call.id, f"❌ Недостаточно {r_k}!", show_alert=True)
                return
        for r_k, r_amt in w_info["craft_cost"].items():
            add_storage_item(uid, r_k, -r_amt)
            
        add_storage_item(uid, w_key, 1)
        p_now = get_or_create_player(uid, "", "")
        if not p_now["equipped_weapon"]:
            add_storage_item(uid, w_key, -1)
            conn = database.get_connection()
            c = conn.cursor()
            c.execute("UPDATE players SET equipped_weapon = ? WHERE user_id = ?", (w_key, uid))
            conn.commit()
            conn.close()
            bot.answer_callback_query(call.id, f"🎉 {w_info['name']} скрафчен и сразу экипирован в руки!", show_alert=True)
        else:
            bot.answer_callback_query(call.id, f"🎉 {w_info['name']} успешно скрафчен и добавлен в твой сундук!", show_alert=True)
        call.data = "craft_cat_weapons"
        on_callback_query(call)
        return

    # КАТЕГОРИЯ: БРОНЯ
    if call.data == "craft_cat_armor":
        p = get_or_create_player(uid, "", "")
        wb_lvl = p["workbench_level"]
        user_bps = database.get_user_blueprints(uid)
        
        text = f"🛡 <b>КРАФТ БРОНИ И СЕТОВ (Твой Верстак: Т{wb_lvl})</b>\n\n"
        markup = types.InlineKeyboardMarkup(row_width=1)
        
        for a_key, a_info in config.ARMOR_SETS.items():
            if a_key == "naked":
                continue
            if not a_info.get("craft_cost"):
                text += f"• <b>{a_info['name']}</b> (Не крафтится)\n  {a_info.get('desc', 'Добывается в Синей комнате РТ 🔵!')}\n\n"
                continue
            req_wb = a_info.get("tier", 0)
            bp_info = config.get_blueprint_info(a_key)
            is_learned = True if not bp_info else (a_key in user_bps)
            cost_parts = []
            can_craft = True
            
            for r_k, r_amt in a_info["craft_cost"].items():
                r_title = RES_NAMES.get(r_k, (r_k, ""))[0]
                avail = get_storage_item(uid, r_k)
                cost_parts.append(f"{r_title}: {avail}/{r_amt}")
                if avail < r_amt:
                    can_craft = False
                    
            wb_ok = wb_lvl >= req_wb
            if not is_learned:
                status_wb = f"🔒 Нужен чертёж ({bp_info['cost']} ⚙️)"
            elif req_wb == 0:
                status_wb = "Без верстака"
            else:
                status_wb = f"Т{req_wb}" if wb_ok else f"🔒 Нужен Верстак Т{req_wb}"
            prot = int(a_info['protection'] * 100)
            
            text += f"• <b>{a_info['name']}</b> ({status_wb} | Защита: {prot}%)\n"
            text += f"  Рецепт: {', '.join(cost_parts)}\n\n"
            
            if not is_learned:
                markup.add(types.InlineKeyboardButton(f"🔒 {a_info['name']} (Нужен чертёж)", callback_data=f"no_bp_alert_{a_key}"))
            elif wb_ok and can_craft:
                markup.add(types.InlineKeyboardButton(f"🔨 Скрафтить {a_info['name']}", callback_data=f"do_craft_a_{a_key}"))
            elif not wb_ok:
                markup.add(types.InlineKeyboardButton(f"🔒 {a_info['name']} (Нужен Верстак Т{req_wb})", callback_data="menu_workbench"))
            else:
                markup.add(types.InlineKeyboardButton(f"❌ {a_info['name']} (Не хватает ресурсов)", callback_data="menu_chest"))
                
        markup.add(types.InlineKeyboardButton("🔙 Назад в меню крафта", callback_data="menu_craft"))
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("do_craft_a_"):
        a_key = call.data.replace("do_craft_a_", "")
        a_info = config.ARMOR_SETS.get(a_key)
        if not a_info:
            return
        p = get_or_create_player(uid, "", "")
        bp_info = config.get_blueprint_info(a_key)
        if bp_info and not database.is_blueprint_unlocked(uid, a_key):
            bot.answer_callback_query(call.id, f"❌ Чертёж «{a_info['name']}» ещё не изучен! Изучи его за {bp_info['cost']} ⚙️ на Верстаке.", show_alert=True)
            return

        if p["workbench_level"] < a_info.get("tier", 0):
            bot.answer_callback_query(call.id, f"❌ Нужен Верстак {a_info.get('tier', 0)} уровня!", show_alert=True)
            return
        for r_k, r_amt in a_info["craft_cost"].items():
            if get_storage_item(uid, r_k) < r_amt:
                bot.answer_callback_query(call.id, f"❌ Недостаточно {r_k}!", show_alert=True)
                return
        for r_k, r_amt in a_info["craft_cost"].items():
            add_storage_item(uid, r_k, -r_amt)
            
        add_storage_item(uid, a_key, 1)
        p_now = get_or_create_player(uid, "", "")
        if p_now["equipped_armor"] == "naked":
            add_storage_item(uid, a_key, -1)
            conn = database.get_connection()
            c = conn.cursor()
            c.execute("UPDATE players SET equipped_armor = ? WHERE user_id = ?", (a_key, uid))
            conn.commit()
            conn.close()
            bot.answer_callback_query(call.id, f"🎉 {a_info['name']} скрафчен и сразу надет на тело!", show_alert=True)
        else:
            bot.answer_callback_query(call.id, f"🎉 {a_info['name']} скрафчен и лежит в сундуке!", show_alert=True)
        return

    # КАТЕГОРИЯ: ПАТРОНЫ И ПОРОХ
    if call.data == "craft_cat_ammo":
        text, markup = render_craft_ammo_menu(uid)
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    # Крафт патронов/пороха НА ВСЁ доступное количество
    if call.data.startswith("do_craft_amall_"):
        am_key = call.data.replace("do_craft_amall_", "")
        am_info = config.AMMO_RECIPES.get(am_key)
        if not am_info:
            return

        p = get_or_create_player(uid, "", "")
        bp_info = config.get_blueprint_info(am_key)
        if bp_info and not database.is_blueprint_unlocked(uid, am_key):
            bot.answer_callback_query(call.id, f"❌ Чертёж патронов ещё не изучен! Изучи его за {bp_info['cost']} ⚙️ на Верстаке.", show_alert=True)
            return

        if p["workbench_level"] < am_info.get("tier", 0):
            bot.answer_callback_query(call.id, f"❌ Нужен Верстак {am_info.get('tier', 0)} уровня!", show_alert=True)
            return

        batches_list = []
        for r_k, r_amt in am_info["craft_cost"].items():
            avail = get_storage_item(uid, r_k)
            batches_list.append(avail // r_amt)

        max_batches = min(batches_list) if batches_list else 0
        if max_batches <= 0:
            bot.answer_callback_query(call.id, "❌ Недостаточно ресурсов для крафта!", show_alert=True)
            return

        total_units = max_batches * 10
        for r_k, r_amt in am_info["craft_cost"].items():
            add_storage_item(uid, r_k, -(r_amt * max_batches))

        add_storage_item(uid, am_key, total_units)

        short_name = {
            "gunpowder": "🧨 Порох",
            "ammo_arrows": "🏹 Стрелы",
            "ammo_pistol": "🔫 9мм патроны",
            "ammo_556": "🎯 5.56 патроны",
            "ammo_harpoon": "🔱 Стрелы для гарпуна"
        }.get(am_key, am_info.get("name", am_key).split(" — ")[0])

        bot.answer_callback_query(call.id, f"⚡ УСПЕХ! Скрафчено НА ВСЁ: {short_name} (+{total_units} шт.)!", show_alert=True)

        text, markup = render_craft_ammo_menu(uid)
        try:
            bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="HTML")
        except Exception:
            pass
        return

    # Разовый крафт патронов/пороха (+10 шт.)
    if call.data.startswith("do_craft_am_"):
        am_key = call.data.replace("do_craft_am_", "")
        am_info = config.AMMO_RECIPES.get(am_key)
        if not am_info:
            return

        p = get_or_create_player(uid, "", "")
        bp_info = config.get_blueprint_info(am_key)
        if bp_info and not database.is_blueprint_unlocked(uid, am_key):
            bot.answer_callback_query(call.id, f"❌ Чертёж патронов ещё не изучен! Изучи его за {bp_info['cost']} ⚙️ на Верстаке.", show_alert=True)
            return

        if p["workbench_level"] < am_info.get("tier", 0):
            bot.answer_callback_query(call.id, f"❌ Нужен Верстак {am_info.get('tier', 0)} уровня!", show_alert=True)
            return

        for r_k, r_amt in am_info["craft_cost"].items():
            if get_storage_item(uid, r_k) < r_amt:
                bot.answer_callback_query(call.id, "❌ Недостаточно ресурсов!", show_alert=True)
                return
        for r_k, r_amt in am_info["craft_cost"].items():
            add_storage_item(uid, r_k, -r_amt)

        add_storage_item(uid, am_key, 10)

        short_name = {
            "gunpowder": "🧨 Порох",
            "ammo_arrows": "🏹 Стрелы",
            "ammo_pistol": "🔫 9мм патроны",
            "ammo_556": "🎯 5.56 патроны",
            "ammo_harpoon": "🔱 Стрелы для гарпуна"
        }.get(am_key, am_info.get("name", am_key).split(" — ")[0])

        bot.answer_callback_query(call.id, f"✅ Скрафчено: {short_name} (+10 шт.)!")

        text, markup = render_craft_ammo_menu(uid)
        try:
            bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="HTML")
        except Exception:
            pass
        return

    # КАТЕГОРИЯ: МЕДИЦИНА
    if call.data == "craft_cat_meds":
        p = get_or_create_player(uid, "", "")
        wb_lvl = p["workbench_level"]
        user_bps = database.get_user_blueprints(uid)

        text = f"🩹 <b>КРАФТ МЕДИЦИНЫ (Твой Верстак: Т{wb_lvl})</b>\n\n"
        markup = types.InlineKeyboardMarkup(row_width=1)
        
        for m_key, m_info in config.MEDICINE.items():
            req_wb = m_info.get("tier", 0)
            bp_info = config.get_blueprint_info(m_key)
            is_learned = True if not bp_info else (m_key in user_bps)
            cost_parts = []
            can_craft = True
            for r_k, r_amt in m_info["craft_cost"].items():
                r_title = RES_NAMES.get(r_k, (r_k, ""))[0]
                avail = get_storage_item(uid, r_k)
                cost_parts.append(f"{r_title}: {avail}/{r_amt}")
                if avail < r_amt:
                    can_craft = False
            wb_ok = wb_lvl >= req_wb
            if not is_learned:
                status_wb = f"🔒 Нужен чертёж ({bp_info['cost']} ⚙️)"
            elif req_wb == 0:
                status_wb = "Без верстака"
            else:
                status_wb = f"Т{req_wb}" if wb_ok else f"🔒 Нужен Верстак Т{req_wb}"

            text += f"• <b>{m_info['name']}</b> ({status_wb} | Хил: +{m_info['heal']} HP)\n  Рецепт: {', '.join(cost_parts)}\n\n"
            if not is_learned:
                markup.add(types.InlineKeyboardButton(f"🔒 {m_info['name']} (Нужен чертёж)", callback_data=f"no_bp_alert_{m_key}"))
            elif wb_ok and can_craft:
                markup.add(types.InlineKeyboardButton(f"🔨 Скрафтить {m_info['name']}", callback_data=f"do_craft_med_{m_key}"))
            elif not wb_ok:
                markup.add(types.InlineKeyboardButton(f"🔒 {m_info['name']} (Нужен Верстак Т{req_wb})", callback_data="menu_workbench"))
            else:
                markup.add(types.InlineKeyboardButton(f"❌ {m_info['name']} (Не хватает ресов)", callback_data="menu_chest"))
                
        markup.add(types.InlineKeyboardButton("🔙 Назад в меню крафта", callback_data="menu_craft"))
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("do_craft_med_"):
        m_key = call.data.replace("do_craft_med_", "")
        m_info = config.MEDICINE.get(m_key)
        if not m_info:
            return
        p = get_or_create_player(uid, "", "")
        bp_info = config.get_blueprint_info(m_key)
        if bp_info and not database.is_blueprint_unlocked(uid, m_key):
            bot.answer_callback_query(call.id, f"❌ Чертёж «{m_info['name']}» ещё не изучен! Изучи его за {bp_info['cost']} ⚙️ на Верстаке.", show_alert=True)
            return

        if p["workbench_level"] < m_info.get("tier", 0):
            bot.answer_callback_query(call.id, f"❌ Нужен Верстак {m_info.get('tier', 0)} уровня!", show_alert=True)
            return
        for r_k, r_amt in m_info["craft_cost"].items():
            if get_storage_item(uid, r_k) < r_amt:
                bot.answer_callback_query(call.id, "❌ Недостаточно ресурсов!", show_alert=True)
                return
        for r_k, r_amt in m_info["craft_cost"].items():
            add_storage_item(uid, r_k, -r_amt)
            
        add_storage_item(uid, m_key, 1)
        bot.answer_callback_query(call.id, f"✅ Скрафчен {m_info['name']}!")
        call.data = "craft_cat_meds"
        on_callback_query(call)
        return

    # КАТЕГОРИЯ: ВЗРЫВЧАТКА
    if call.data == "craft_cat_explosives":
        p = get_or_create_player(uid, "", "")
        wb_lvl = p["workbench_level"]
        user_bps = database.get_user_blueprints(uid)

        text = f"💣 <b>КРАФТ ВЗРЫВЧАТКИ ДЛЯ РЕЙДОВ (Твой Верстак: Т{wb_lvl})</b>\n\n"
        markup = types.InlineKeyboardMarkup(row_width=1)
        for ex_key, ex_info in config.EXPLOSIVES.items():
            req_wb = ex_info.get("tier", 1)
            bp_info = config.get_blueprint_info(ex_key)
            is_learned = True if not bp_info else (ex_key in user_bps)
            cost_parts = []
            can_craft = True
            for r_k, r_amt in ex_info["craft_cost"].items():
                r_title = RES_NAMES.get(r_k, (r_k, ""))[0]
                avail = get_storage_item(uid, r_k)
                cost_parts.append(f"{r_title}: {avail}/{r_amt}")
                if avail < r_amt:
                    can_craft = False
            wb_ok = wb_lvl >= req_wb
            if not is_learned:
                status_wb = f"🔒 Нужен чертёж ({bp_info['cost']} ⚙️)"
            else:
                status_wb = f"Т{req_wb}" if wb_ok else f"🔒 Нужен Верстак Т{req_wb}"

            text += f"• <b>{ex_info['name']}</b> ({status_wb} | Пробивает: {ex_info['target_base']})\n  Рецепт: {', '.join(cost_parts)}\n\n"
            if not is_learned:
                markup.add(types.InlineKeyboardButton(f"🔒 {ex_info['name']} (Нужен чертёж)", callback_data=f"no_bp_alert_{ex_key}"))
            elif wb_ok and can_craft:
                markup.add(types.InlineKeyboardButton(f"💣 Скрафтить {ex_info['name']}", callback_data=f"do_craft_exp_{ex_key}"))
            elif not wb_ok:
                markup.add(types.InlineKeyboardButton(f"🔒 {ex_info['name']} (Нужен Верстак Т{req_wb})", callback_data="menu_workbench"))
            else:
                markup.add(types.InlineKeyboardButton(f"❌ {ex_info['name']} (Не хватает ресов)", callback_data="menu_chest"))
        markup.add(types.InlineKeyboardButton("🔙 Назад в меню крафта", callback_data="menu_craft"))
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("do_craft_exp_"):
        ex_key = call.data.replace("do_craft_exp_", "")
        ex_info = config.EXPLOSIVES.get(ex_key)
        if not ex_info:
            return
        p = get_or_create_player(uid, "", "")
        bp_info = config.get_blueprint_info(ex_key)
        if bp_info and not database.is_blueprint_unlocked(uid, ex_key):
            bot.answer_callback_query(call.id, f"❌ Чертёж «{ex_info['name']}» ещё не изучен! Изучи его за {bp_info['cost']} ⚙️ на Верстаке.", show_alert=True)
            return

        if p["workbench_level"] < ex_info.get("tier", 1):
            bot.answer_callback_query(call.id, f"❌ Нужен Верстак {ex_info['tier']} уровня!", show_alert=True)
            return
        for r_k, r_amt in ex_info["craft_cost"].items():
            if get_storage_item(uid, r_k) < r_amt:
                bot.answer_callback_query(call.id, "❌ Недостаточно ресурсов!", show_alert=True)
                return
        for r_k, r_amt in ex_info["craft_cost"].items():
            add_storage_item(uid, r_k, -r_amt)
            
        add_storage_item(uid, ex_key, 1)
        bot.answer_callback_query(call.id, f"💣 Скрафчен {ex_info['name']}!")
        call.data = "craft_cat_explosives"
        on_callback_query(call)
        return

    # КАТЕГОРИЯ: ЭЛЕКТРИКА И ПИТАНИЕ ТУРЕЛИ (ВЕТРЯК И АККУМУЛЯТОР)
    if call.data == "craft_cat_electric":
        p = get_or_create_player(uid, "", "")
        wb_lvl = p["workbench_level"]
        user_bps = database.get_user_blueprints(uid)
        
        text = (
            f"⚡ <b>ЭЛЕКТРИКА И ПИТАНИЕ ТУРЕЛИ (Твой Верстак: Т{wb_lvl})</b>\n\n"
            "Для подключения автоматической турели на базе требуется стабильная электросеть: <b>Ветрогенератор</b> и <b>Большой аккумулятор</b>.\n"
            "Оба компонента требуют изучения на <b>3-м Верстаке</b> (300 ⚙️) и крафтятся за МВК и скрап:\n\n"
        )
        markup = types.InlineKeyboardMarkup(row_width=1)
        for el_key, el_info in config.ELECTRIC_ITEMS.items():
            req_wb = el_info["tier"]
            bp_info = config.get_blueprint_info(el_key)
            is_learned = True if not bp_info else (el_key in user_bps)
            cost_parts = []
            can_craft = True
            for r_k, r_amt in el_info["craft_cost"].items():
                r_title = RES_NAMES.get(r_k, (r_k, ""))[0]
                avail = get_storage_item(uid, r_k)
                cost_parts.append(f"{r_title}: {avail}/{r_amt}")
                if avail < r_amt:
                    can_craft = False
            wb_ok = wb_lvl >= req_wb
            if not is_learned:
                status_wb = f"🔒 Нужен чертёж ({bp_info['cost']} ⚙️)"
            else:
                status_wb = f"Т{req_wb}" if wb_ok else f"🔒 Нужен Верстак Т{req_wb}"

            text += f"• <b>{el_info['name']}</b> ({status_wb})\n  <i>{el_info['desc']}</i>\n  Рецепт: {', '.join(cost_parts)}\n\n"
            if not is_learned:
                markup.add(types.InlineKeyboardButton(f"🔒 {el_info['name']} (Нужен чертёж)", callback_data=f"no_bp_alert_{el_key}"))
            elif wb_ok and can_craft:
                markup.add(types.InlineKeyboardButton(f"⚡ Скрафтить {el_info['name']}", callback_data=f"do_craft_elec_{el_key}"))
            elif not wb_ok:
                markup.add(types.InlineKeyboardButton(f"🔒 {el_info['name']} (Нужен Верстак Т{req_wb})", callback_data="menu_workbench"))
            else:
                markup.add(types.InlineKeyboardButton(f"❌ {el_info['name']} (Не хватает ресов)", callback_data="menu_chest"))
        markup.add(types.InlineKeyboardButton("🔙 Назад в меню крафта", callback_data="menu_craft"))
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("do_craft_elec_"):
        el_key = call.data.replace("do_craft_elec_", "")
        el_info = config.ELECTRIC_ITEMS.get(el_key)
        if not el_info:
            return
        p = get_or_create_player(uid, "", "")
        bp_info = config.get_blueprint_info(el_key)
        if bp_info and not database.is_blueprint_unlocked(uid, el_key):
            bot.answer_callback_query(call.id, f"❌ Чертёж «{el_info['name']}» ещё не изучен! Изучи его за {bp_info['cost']} ⚙️ на Верстаке.", show_alert=True)
            return

        if p["workbench_level"] < el_info.get("tier", 3):
            bot.answer_callback_query(call.id, f"❌ Нужен Верстак {el_info['tier']} уровня!", show_alert=True)
            return
        for r_k, r_amt in el_info["craft_cost"].items():
            if get_storage_item(uid, r_k) < r_amt:
                bot.answer_callback_query(call.id, "❌ Недостаточно ресурсов (требуется 500 МВК и 1000 скрапа)!", show_alert=True)
                return
        for r_k, r_amt in el_info["craft_cost"].items():
            add_storage_item(uid, r_k, -r_amt)
            
        add_storage_item(uid, el_key, 1)
        bot.answer_callback_query(call.id, f"⚡ Скрафчен {el_info['name']}! Отправлен на склад.", show_alert=True)
        call.data = "craft_cat_electric"
        on_callback_query(call)
        return

    # МЕНЮ ИЗУЧЕНИЯ ЧЕРТЕЖЕЙ
    if call.data == "menu_research":
        text, markup = render_research_menu(uid, selected_tier=None)
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("research_tier_"):
        tier = int(call.data.replace("research_tier_", ""))
        text, markup = render_research_menu(uid, selected_tier=tier)
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("do_learn_bp_"):
        item_id = call.data.replace("do_learn_bp_", "")
        bp_info = config.get_blueprint_info(item_id)
        if not bp_info:
            return
            
        req_tier = bp_info["tier"]
        cost = bp_info["cost"]
        
        p = get_or_create_player(uid, "", "")
        if p["workbench_level"] < req_tier:
            bot.answer_callback_query(call.id, f"❌ Для изучения требуется Верстак {req_tier} уровня!", show_alert=True)
            return
            
        if database.is_blueprint_unlocked(uid, item_id):
            bot.answer_callback_query(call.id, f"✅ Чертёж «{bp_info['name']}» уже изучен!", show_alert=True)
            return
            
        c_scrap = get_storage_item(uid, "scrap")
        if c_scrap < cost:
            bot.answer_callback_query(call.id, f"❌ Недостаточно скрапа! Нужно {cost} ⚙️, в сундуке {c_scrap} ⚙️.", show_alert=True)
            return
            
        add_storage_item(uid, "scrap", -cost)
        database.unlock_blueprint(uid, item_id)
        
        bot.answer_callback_query(call.id, f"🎉 Чертёж «{bp_info['name']}» успешно изучен за {cost} ⚙️! Теперь его можно крафтить на базе.", show_alert=True)
        
        text, markup = render_research_menu(uid, selected_tier=req_tier)
        safe_edit_message(call, text, reply_markup=markup, prefer_caption=False)
        return

    if call.data.startswith("no_bp_alert_"):
        item_id = call.data.replace("no_bp_alert_", "")
        bp_info = config.get_blueprint_info(item_id)
        if bp_info:
            bot.answer_callback_query(
                call.id,
                f"🔒 Чертёж «{bp_info['name']}» ещё не изучен!\nИзучи его за {bp_info['cost']} ⚙️ скрапа в меню: Верстаки базы ➔ 🔬 Изучение чертежей.",
                show_alert=True
            )
        else:
            bot.answer_callback_query(call.id, "🔒 Этот предмет требует изучения чертежа!", show_alert=True)
        return

    if call.data.startswith("need_wb_"):
        req_lvl = call.data.replace("need_wb_", "").replace("_alert", "")
        bot.answer_callback_query(call.id, f"❌ Сначала улучши Верстак до {req_lvl} уровня в меню «🛠 Верстаки базы»!", show_alert=True)
        return

    if call.data.startswith("no_scrap_alert_"):
        need_cost = call.data.replace("no_scrap_alert_", "")
        bot.answer_callback_query(call.id, f"❌ Не хватает скрапа (нужно {need_cost} ⚙️)! Фарми бочки на Дороге или ящики в Океане.", show_alert=True)
        return

    if call.data.startswith("bp_info_"):
        item_id = call.data.replace("bp_info_", "")
        bp_info = config.get_blueprint_info(item_id)
        name = bp_info["name"] if bp_info else "Предмет"
        bot.answer_callback_query(call.id, f"✅ Чертёж «{name}» изучен и готов к крафту на базе!", show_alert=True)
        return

AIRDROP_INTERVAL_SECONDS = 5 * 3600  # Каждые 5 часов (18 000 сек.)

def get_next_airdrop_time():
    """Получает время следующего Аирдропа из БД SQLite (персистентно между рестартами)."""
    val = database.get_setting("next_airdrop_time")
    if val:
        try:
            return float(val)
        except ValueError:
            pass
    t = time.time() + AIRDROP_INTERVAL_SECONDS
    database.set_setting("next_airdrop_time", t)
    return t

def schedule_next_airdrop(base_time=None):
    """Назначает время следующего Аирдропа через 5 часов и сохраняет в БД."""
    now = base_time or time.time()
    next_time = now + AIRDROP_INTERVAL_SECONDS
    database.set_setting("next_airdrop_time", next_time)
    return next_time

HELI_INTERVAL_SECONDS = 6 * 3600  # Каждые 6 часов (21 600 сек.)

def get_next_heli_time():
    """Получает время следующего Патрульного вертолёта из БД SQLite (персистентно)."""
    val = database.get_setting("next_heli_time")
    if val:
        try:
            return float(val)
        except ValueError:
            pass
    t = time.time() + HELI_INTERVAL_SECONDS
    database.set_setting("next_heli_time", t)
    return t

def schedule_next_heli(base_time=None):
    """Назначает время следующего Патрульного вертолёта через 6 часов и сохраняет в БД."""
    now = base_time or time.time()
    next_time = now + HELI_INTERVAL_SECONDS
    database.set_setting("next_heli_time", next_time)
    return next_time

# ФОНОВЫЙ ПОТОК: ПРОВЕРКА ВЫЛАЗОК И ГНИЕНИЯ
def background_ticker():
    while True:
        conn = None
        try:
            now = time.time()
            conn = database.get_connection()
            c = conn.cursor()
            
            # 0. Проверка радиационных тревог на РТ (не успел сбежать за 10 секунд без хазмата)
            c.execute("SELECT * FROM rad_emergencies WHERE deadline <= ?", (now,))
            dead_rad_players = c.fetchall()
            for drp in dead_rad_players:
                duid = drp["user_id"]
                dchat_id = drp["chat_id"]
                c.execute("DELETE FROM rad_emergencies WHERE user_id = ?", (duid,))
                c.execute("DELETE FROM excursions WHERE user_id = ?", (duid,))
                c.execute("SELECT first_name FROM players WHERE user_id = ?", (duid,))
                dp_row = c.fetchone()
                dp_name = dp_row["first_name"] if dp_row else f"Выживший {duid}"
                
                # Полная гибель от радиации: сброс экипировки и карманов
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
                    pocket_keycard = NULL
                WHERE user_id = ?
                """, (duid,))
                conn.commit()
                
                death_text = (
                    "☠️ <b>ТЫ ПОГИБ ОТ СМЕРТЕЛЬНОЙ РАДИАЦИИ!</b>\n\n"
                    "Ты зашёл в зону Радтауна без костюма Хазмат и не успел вернуться на базу за 10 секунд!\n"
                    "Смертельная доза радиации испепелила тебя. Все вещи из карманов и снаряжение уничтожены.\n\n"
                    "<i>Ты очнулся на базе голышом у тёплого костра с булыжником в руках.</i>"
                )
                try:
                    send_game_photo(duid, "death_radiation", death_text, reply_markup=get_main_menu_markup())
                except Exception:
                    try:
                        bot.send_message(duid, death_text, reply_markup=get_main_menu_markup(), parse_mode="HTML")
                    except Exception:
                        pass
                if dchat_id and dchat_id < 0:
                    try:
                        send_game_photo(dchat_id, "death_radiation", f"☠️ <b>{dp_name} погиб от смертельной радиации на РТ!</b> (Забыл надеть Хазмат и не успел сбежать)")
                    except Exception:
                        try:
                            bot.send_message(dchat_id, f"☠️ <b>{dp_name} погиб от смертельной радиации на РТ!</b> (Забыл надеть Хазмат и не успел сбежать)", parse_mode="HTML")
                        except Exception:
                            pass

            # 1. Проверка завершения вылазок
            c.execute("SELECT * FROM excursions WHERE finish_time <= ?", (now,))
            finished_excursions = c.fetchall()
            
            for ex in finished_excursions:
                if ex["excursion_type"] == "radtown_danger":
                    continue
                uid = ex["user_id"]
                ex_type = ex["excursion_type"]
                card_used = ex["card_used"]
                
                c.execute("SELECT equipped_knife FROM players WHERE user_id = ?", (uid,))
                p_knife_row = c.fetchone()
                equipped_k = p_knife_row["equipped_knife"] if (p_knife_row and p_knife_row["equipped_knife"]) else None
                has_knife = equipped_k if equipped_k else False

                # Достаем накопленный рюкзак вылазки (лут памятников + любые трофеи с убитых врагов)
                bp = get_excursion_backpack(uid, conn=conn)
                scout_note = ""
                scout_found = False
                if ex_type == "farm":
                    c.execute("SELECT equipped_pickaxe FROM players WHERE user_id = ?", (uid,))
                    p_pick_row = c.fetchone()
                    pick_k = p_pick_row["equipped_pickaxe"] if p_pick_row else None
                    elapsed = int(ex["finish_time"] - ex["start_time"])
                    farm_loot = game_logic.calculate_farm_loot(elapsed, pickaxe_key=pick_k) or {}
                    if not bp:
                        bp = {}
                    for fk, fv in farm_loot.items():
                        bp[fk] = bp.get(fk, 0) + fv
                        add_backpack_item(uid, fk, fv, conn=conn)
                    
                    # 4-й чекпоинт разведки (60 минут = 50% шанс)
                    f_cp = ex["last_scout_checkpoint"] if ("last_scout_checkpoint" in ex.keys() and ex["last_scout_checkpoint"] is not None) else 0
                    if f_cp < 4 and random.random() < 0.50:
                        scout_res = roll_farm_base_scouting_event(uid, conn=conn)
                        if scout_res and scout_res.get("found"):
                            scout_note = f"\n{scout_res['msg']}\n"
                            scout_found = True
                else:
                    if not bp:
                        bp = game_logic.roll_excursion_loot(ex_type, card_used, has_knife=has_knife)
                
                # Все найденные предметы уже находятся в постоянном рюкзаке.
                loot_desc = []
                for item_id, count in bp.items():
                    info = RES_NAMES.get(item_id, (item_id, ""))
                    loot_desc.append(f"• {info[0]}: <b>{count}</b> {info[1]}")
                    
                # Устанавливаем кулдаун
                cd_duration = config.EXCURSIONS[ex_type]["cooldown"]
                c.execute("""
                INSERT OR REPLACE INTO cooldowns (user_id, action_type, ready_at)
                VALUES (?, ?, ?)
                """, (uid, ex_type, now + cd_duration))
                
                # Удаляем активную вылазку и восстанавливаем здоровье на базе
                c.execute("DELETE FROM excursions WHERE user_id = ?", (uid,))
                c.execute("UPDATE players SET hp = 100 WHERE user_id = ?", (uid,))
                conn.commit()
                
                # Отправляем радостное сообщение игроку в личку
                ex_name = config.EXCURSIONS[ex_type]["name"]
                if ex_type == "road" and has_knife:
                    k_info = config.TOOLS.get(has_knife, {})
                    k_name = k_info.get("name", "Нож")
                    k_bonus = k_info.get("bonus_percent", 50 if has_knife == "knife_bone" else 80)
                    knife_note = f"🗡 <b>{k_name} дал повышенный лут (+{k_bonus}% скрапа и ТНК, шанс на карты и трубы)!</b>\n"
                elif ex_type == "water":
                    knife_note = "🌊 <b>Глубоководная экспедиция завершена! Затонувшие ящики успешно подняты на поверхность.</b>\n"
                else:
                    knife_note = ""
                report = (
                    f"🎉 <b>ТЫ УСПЕШНО ВЕРНУЛСЯ НА БАЗУ!</b>\n"
                    f"<i>Вылазка: {ex_name}</i>\n"
                    f"❤️ Здоровье полностью восстановилось: <b>100 / 100 HP</b> (в тепле у костра)!\n"
                    f"{knife_note}"
                    f"<b>Добыча находится в постоянном рюкзаке:</b>\n"
                    + "\n".join(loot_desc) + "\n"
                    f"{scout_note}\n"
                    "<i>Загляни в /chest, чтобы увидеть все запасы, или в /furnace для плавки руды!</i>"
                )
                markup = types.InlineKeyboardMarkup(row_width=2)
                if scout_found:
                    markup.add(types.InlineKeyboardButton("💣 Штаб рейдов (/raid)", callback_data="menu_raid"))
                markup.add(
                    types.InlineKeyboardButton("⛏ Фармить ещё", callback_data="menu_excursions"),
                    types.InlineKeyboardButton("📦 Открыть склад", callback_data="menu_chest"),
                    types.InlineKeyboardButton("🏰 Моя база", callback_data="menu_base")
                )
                try:
                    if ex_type == "water":
                        send_game_photo(uid, "water", report, reply_markup=markup)
                    else:
                        bot.send_message(uid, report, reply_markup=markup)
                except Exception:
                    pass

            # 1.1. Проверка онлайн-разведки баз во время активного фарма (каждые 15 минут в реальном времени)
            c.execute("SELECT * FROM excursions WHERE excursion_type = 'farm' AND finish_time > ?", (now,))
            active_farms = c.fetchall()
            for farm_ex in active_farms:
                f_uid = farm_ex["user_id"]
                f_start = farm_ex["start_time"]
                f_elapsed = int(now - f_start)
                f_cp = farm_ex["last_scout_checkpoint"] if ("last_scout_checkpoint" in farm_ex.keys() and farm_ex["last_scout_checkpoint"] is not None) else 0

                new_cp = None
                cp_chance = 0.0
                cp_label = ""

                if f_elapsed >= 2700 and f_cp < 3:
                    new_cp = 3
                    cp_chance = 0.40
                    cp_label = "45 минут"
                elif f_elapsed >= 1800 and f_cp < 2:
                    new_cp = 2
                    cp_chance = 0.25
                    cp_label = "30 минут"
                elif f_elapsed >= 900 and f_cp < 1:
                    new_cp = 1
                    cp_chance = 0.15
                    cp_label = "15 минут"

                if new_cp is not None:
                    c.execute("UPDATE excursions SET last_scout_checkpoint = ? WHERE user_id = ?", (new_cp, f_uid))
                    conn.commit()

                    if random.random() < cp_chance:
                        scout_res = roll_farm_base_scouting_event(f_uid, conn=conn)
                        if scout_res and scout_res.get("found"):
                            online_msg = (
                                f"🔔 <b>ОНЛАЙН-РАЗВЕДКА НА ФАРМЕ! ({cp_label} в поле)</b>\n\n"
                                f"{scout_res['msg']}\n\n"
                                f"⛏ <i>Ты продолжаешь фармить дальше! В любой момент можно зафиксировать добычу и вернуться домой:</i>"
                            )
                            online_markup = types.InlineKeyboardMarkup(row_width=1)
                            online_markup.add(
                                types.InlineKeyboardButton("🏃‍♂️ Забрать лут и вернуться на базу", callback_data="claim_farm"),
                                types.InlineKeyboardButton("🎒 Проверить рюкзак", callback_data="check_farm"),
                                types.InlineKeyboardButton("💣 Штаб рейдов (/raid)", callback_data="menu_raid")
                            )
                            try:
                                bot.send_message(f_uid, online_msg, reply_markup=online_markup, parse_mode="HTML")
                            except Exception:
                                pass
                    
            # 2. Проверка шкафов на гниение
            c.execute("""
            SELECT user_id, first_name, base_tier, is_decaying, decay_notified
            FROM players
            WHERE cabinet_paid_until < ? AND is_decaying = 0
            """, (now,))
            expired = c.fetchall()
            
            for row in expired:
                uid = row["user_id"]
                c.execute("UPDATE players SET is_decaying = 1, decay_notified = 1 WHERE user_id = ?", (uid,))
                conn.commit()
                try:
                    bot.send_message(
                        uid,
                        f"🚨 <b>ВНИМАНИЕ! Ваша база ({row['base_tier']}) начала гнить!</b>\n"
                        "Ресурсы в шкафу подошли к концу. Срочно заправьте шкаф через /base, иначе база рухнет!"
                    )
                except Exception:
                    pass

            # 3. Проверка истечения таймеров активных рейдов (ОФФЛАЙН-РЕЙД)
            c.execute("""
            SELECT * FROM active_raids 
            WHERE finish_time <= ? AND is_resolved = 0
            """, (now,))
            expired_raids = c.fetchall()

            for r in expired_raids:
                raid_id = r["raid_id"]
                att_id = r["attacker_id"]
                def_id = r["defender_id"]
                
                c.execute("SELECT * FROM players WHERE user_id = ?", (def_id,))
                def_row = c.fetchone()
                c.execute("SELECT first_name, username FROM players WHERE user_id = ?", (att_id,))
                att_row = c.fetchone()

                att_name = att_row["first_name"] if att_row else f"Рейдер {att_id}"
                def_name = def_row["first_name"] if def_row else f"Игрок {def_id}"
                t_name = config.BASE_TIERS.get(def_row["base_tier"] if def_row else "wood", {}).get("name", "База")

                # ПРОВЕРКА АВТО-ТУРЕЛИ НА БАЗЕ ЖЕРТВЫ!
                has_turret = def_row["has_turret"] if (def_row and "has_turret" in def_row.keys()) else 0
                turret_ammo = def_row["turret_ammo"] if (def_row and "turret_ammo" in def_row.keys()) else 0
                
                if has_turret and turret_ammo >= 50: # Турели нужно минимум 50 патронов для попытки защиты
                    # Шанс 50% на отражение атаки турелью vs 50% на байт турели рейдером
                    turret_defended = random.random() < 0.50
                    
                    if turret_defended:
                        spent_ammo = min(turret_ammo, 100) # Тратит от 50 до 100 патронов на бой
                        rem_ammo = turret_ammo - spent_ammo
                        
                        # Турель после успешного отражения рейда ломается со 100% вероятностью!
                        broken_note = "\n\n💥 <i>От непрерывной боевой стрельбы и пиковой перегрузки электросети механизмы турели полностью выгорели! База спасена, но для следующей защиты потребуется смонтировать новую турель с ветряком и аккумулятором.</i>"
                        
                        c.execute("""
                        UPDATE players SET has_turret = 0, turret_ammo = 0 WHERE user_id = ?
                        """, (def_id,))
                        c.execute("UPDATE active_raids SET is_resolved = 1, defender_defended = 1 WHERE raid_id = ?", (raid_id,))
                        c.execute("UPDATE players SET pvp_kills = pvp_kills + 1 WHERE user_id = ?", (def_id,))
                        conn.commit()
                        
                        turret_rep_msg = (
                            f"🛡 <b>АВТО-ТУРЕЛЬ ОТБИЛА ОФФЛАЙН-РЕЙД!</b>\n\n"
                            f"Рейдер <b>{att_name}</b> попытался взорвать стены базы <b>{def_name}</b> ({t_name}), пока хозяин спал.\n"
                            f"Но автоматическая турель зафиксировала движение датчиками и срезала рейдера шквальным огнём 5.56 мм!\n\n"
                            f"💀 Рейдер уничтожен на пороге базы, вся взрывчатка сгорела!\n"
                            f"Сундук и ресурсы базы в полной безопасности.{broken_note}"
                        )
                        if r["chat_id"] and r["chat_id"] < 0:
                            try:
                                send_game_photo(r["chat_id"], "raid_win", turret_rep_msg)
                            except Exception:
                                pass
                        try:
                            bot.send_message(att_id, f"💀 <b>РЕЙД ПРОВАЛЕН! ТЕБЯ РАССТРЕЛЯЛА АВТО-ТУРЕЛЬ!</b>\n\nТурель базы {def_name} зафиксировала тебя датчиками и уничтожила на пороге базы. Вся взрывчатка сгорела!")
                            bot.send_message(def_id, f"🎉 <b>ТВОЯ АВТО-ТУРЕЛЬ СПАСЛА БАЗУ!</b>\n\nПока тебя не было в сети, рейдер {att_name} штурмовал стены, но турель расстреляла его на подходе!\nИзрасходовано: {spent_ammo} патронов (осталось {rem_ammo}/300).{broken_note}")
                        except Exception:
                            pass
                        continue
                    else:
                        # 50% успех рейдера: разбайтил турель!
                        # Взрывная волна от подрыва стен разносит турель
                        c.execute("UPDATE players SET has_turret = 0, turret_ammo = 0 WHERE user_id = ?", (def_id,))
                        turret_bait_note = "\n\n🎯 <i>Рейдер перехитрил датчики авто-турели, разбайтил её в слепую зону и заложил заряд, а взрывной волной турель разнесло в щепки!</i>"
                else:
                    turret_bait_note = ""
                
                # СТЕНЫ ПАЛИ (рейдер разбайтил турель или её не было/была без патронов)!
                c.execute("UPDATE active_raids SET is_resolved = 1, defender_defended = 0 WHERE raid_id = ?", (raid_id,))
                c.execute("UPDATE players SET raids_won = raids_won + 1 WHERE user_id = ?", (att_id,))
                
                loot_str = transfer_half_storage(def_id, att_id, conn)
                c.execute("UPDATE players SET shield_until = ? WHERE user_id = ?", (now + 86400, def_id))
                conn.commit()

                offline_msg = (
                    f"💥 <b>ОФФЛАЙН-РЕЙД ЗАВЕРШЁН! СТЕНА ВЗОРВАНА!</b>\n\n"
                    f"База игрока <b>{def_name}</b> ({t_name}) пала!\n"
                    f"Хозяин спал и не вышел на защиту ворот. Рейдер <b>{att_name}</b> подорвал стены и вынес 50% сундука:{turret_bait_note}\n\n"
                    f"🏆 <b>Вынесенный лут:</b>\n{loot_str}\n\n"
                    f"🛡 <i>База переведена в режим защитного щита на 24 часа (до починки стен).</i>"
                )
                if r["chat_id"] and r["chat_id"] < 0:
                    try:
                        send_game_photo(r["chat_id"], "raid_win", offline_msg)
                    except Exception:
                        pass
                try:
                    send_game_photo(att_id, "raid_win", f"🏆 <b>ОФФЛАЙН-РЕЙД УСПЕШЕН!</b>\n\nСтена базы {def_name} рухнула! Добыча сгружена в твой сундук:\n{loot_str}")
                    bot.send_message(def_id, f"☠️ <b>ТВОЮ БАЗУ ЗАРЕЙДИЛИ ОФФЛАЙН!</b>\n\nПока тебя не было в сети, рейдер {att_name} взорвал стены и вынес 50% склада.\nБаза получила щит на 24 часа. Зайди в /base и почини стены!")
                except Exception:
                    pass

            # 4. Проверка приземления Аирдропов (по истечении 3 минут)
            c.execute("SELECT * FROM airdrops WHERE expires_at <= ? AND is_looted = 0", (now,))
            expired_airdrops = c.fetchall()
            for ad in expired_airdrops:
                ad_id = ad["airdrop_id"]
                chat_id = ad["chat_id"]
                c.execute("UPDATE airdrops SET is_looted = 1 WHERE airdrop_id = ?", (ad_id,))
                
                c.execute("""
                SELECT l.user_id, p.first_name, p.username 
                FROM airdrop_looters l
                JOIN players p ON l.user_id = p.user_id
                WHERE l.airdrop_id = ?
                """, (ad_id,))
                looters = c.fetchall()

                if not looters:
                    conn.commit()
                    text = (
                        "🪂 <b>АИРДРОП ПРИЗЕМЛИЛСЯ В ПУСТОТУ!</b>\n\n"
                        "Военный контейнер упал в радиоактивное болото и затонул... Никто из выживших не пришёл за хабаром!"
                    )
                    try:
                        send_chat_msg(chat_id, text)
                    except Exception:
                        pass
                    continue

                loot = game_logic.roll_airdrop_loot()
                loot_lines = []
                for k, v in loot.items():
                    if k == "weapon":
                        w_name = config.WEAPONS.get(v, {}).get("name", v)
                        loot_lines.append(f"• Оружие: <b>{w_name}</b>")
                    elif k == "armor":
                        a_name = get_armor_info(v).get("name", v)
                        loot_lines.append(f"• Броня: <b>{a_name}</b>")
                    elif k == "explosive":
                        e_name = config.EXPLOSIVES.get(v, {}).get("name", v)
                        loot_lines.append(f"• 🧨 Взрывчатка: <b>{e_name} (1 шт.)</b>")
                    else:
                        r_name = RES_NAMES.get(k, (k, ""))[0]
                        loot_lines.append(f"• {r_name}: <b>+{v}</b>")

                loot_str = "\n".join(loot_lines)

                def award_airdrop(winner_uid):
                    for k, v in loot.items():
                        item_key = v if k in ("weapon", "armor", "explosive") else k
                        cnt_item = 1 if k in ("weapon", "armor", "explosive") else v
                        c.execute("""
                        INSERT INTO storage (user_id, item_id, count) VALUES (?, ?, ?)
                        ON CONFLICT(user_id, item_id) DO UPDATE SET count = count + ?
                        """, (winner_uid, item_key, cnt_item, cnt_item))

                if len(looters) == 1:
                    winner = looters[0]
                    award_airdrop(winner["user_id"])
                    c.execute("UPDATE players SET airdrops_won = airdrops_won + 1 WHERE user_id = ?", (winner["user_id"],))
                    conn.commit()

                    w_name = winner["first_name"] or winner["username"] or f"Игрок {winner['user_id']}"
                    win_text = (
                        f"🪂 <b>АИРДРОП УСПЕШНО ЗАХВАЧЕН!</b>\n\n"
                        f"Выживший <b>{w_name}</b> прибежал к контейнеру первым и забрал весь военный груз без единого выстрела!\n\n"
                        f"📦 <b>Сгружено в сундук базы:</b>\n{loot_str}"
                    )
                    try:
                        send_chat_msg(chat_id, win_text)
                    except Exception:
                        pass
                else:
                    # Битва за Аирдроп между несколькими участниками
                    participants = list(looters)
                    current_champ = participants[0]
                    current_champ_uid = current_champ["user_id"]
                    battle_logs = []
                    all_trophies_items = []
                    all_trophies_desc = []

                    for challenger in participants[1:]:
                        challenger_uid = challenger["user_id"]
                        c.execute("SELECT * FROM players WHERE user_id = ?", (current_champ_uid,))
                        p1_row = c.fetchone()
                        c.execute("SELECT * FROM players WHERE user_id = ?", (challenger_uid,))
                        p2_row = c.fetchone()

                        p1_combat = {
                            "name": p1_row["first_name"] or p1_row["username"] or "Боец 1",
                            "backpack": get_backpack_items(current_champ_uid, conn=conn),
                            "hp": p1_row["hp"],
                            "weapon_key": p1_row["equipped_weapon"],
                            "armor_key": p1_row["equipped_armor"],
                            "ammo_arrows": p1_row["pocket_arrows"],
                            "ammo_pistol": p1_row["pocket_pistol_ammo"],
                            "ammo_rifle": p1_row["pocket_rifle_ammo"],
                            "bandages": p1_row["pocket_bandages"],
                            "syringes": p1_row["pocket_syringes"]
                        }
                        p2_combat = {
                            "name": p2_row["first_name"] or p2_row["username"] or "Боец 2",
                            "backpack": get_backpack_items(challenger_uid, conn=conn),
                            "hp": p2_row["hp"],
                            "weapon_key": p2_row["equipped_weapon"],
                            "armor_key": p2_row["equipped_armor"],
                            "ammo_arrows": p2_row["pocket_arrows"],
                            "ammo_pistol": p2_row["pocket_pistol_ammo"],
                            "ammo_rifle": p2_row["pocket_rifle_ammo"],
                            "bandages": p2_row["pocket_bandages"],
                            "syringes": p2_row["pocket_syringes"]
                        }
                        duel_res = game_logic.resolve_combat(p1_combat, p2_combat, is_raid_def=False)
                        
                        if duel_res["winner"] == "attacker":
                            winner_row = p1_row
                            loser_row = p2_row
                            winner_fin = duel_res["attacker_final"]
                            loser_fin = duel_res["defender_final"]
                            battle_logs.append(f"⚔️ <b>{p1_combat['name']}</b> ликвидировал <b>{p2_combat['name']}</b> у контейнера!")
                            c.execute("UPDATE players SET pvp_kills = pvp_kills + 1 WHERE user_id = ?", (p1_row["user_id"],))
                        else:
                            winner_row = p2_row
                            loser_row = p1_row
                            winner_fin = duel_res["defender_final"]
                            loser_fin = duel_res["attacker_final"]
                            battle_logs.append(f"⚔️ <b>{p2_combat['name']}</b> одолел <b>{p1_combat['name']}</b> и отбил ящик!")
                            c.execute("UPDATE players SET pvp_kills = pvp_kills + 1 WHERE user_id = ?", (challenger["user_id"],))
                            current_champ = challenger
                            current_champ_uid = challenger_uid

                        # Победителю дуэли сохраняем остаток HP и патронов на следующий раунд
                        c.execute("""
                        UPDATE players SET 
                            hp = ?, pocket_arrows = ?, pocket_pistol_ammo = ?, pocket_rifle_ammo = ?, pocket_bandages = ?, pocket_syringes = ?
                        WHERE user_id = ?
                        """, (
                            max(1, winner_fin["hp"]),
                            winner_fin.get("ammo_arrows", 0), winner_fin.get("ammo_pistol", 0), winner_fin.get("ammo_rifle", 0),
                            winner_fin.get("bandages", 0), winner_fin.get("syringes", 0),
                            winner_row["user_id"]
                        ))

                        # Проигравший ПОГИБАЕТ: раздеваем до голого и переносим снаряжение
                        loser_uid = loser_row["user_id"]
                        l_w = loser_row["equipped_weapon"]
                        if l_w:
                            all_trophies_items.append((l_w, 1))
                            w_title = config.WEAPONS.get(l_w, {}).get("name", "Оружие")
                            all_trophies_desc.append(f"• 🔫 {w_title} (снято с {loser_row['first_name'] or 'погибшего'})")
                        l_a = loser_row["equipped_armor"]
                        if l_a and l_a != "naked":
                            all_trophies_items.append((l_a, 1))
                            all_trophies_desc.append(f"• 🛡 {get_armor_info(l_a).get('name', 'Броня')}")
                        l_pick = loser_row["equipped_pickaxe"] if "equipped_pickaxe" in loser_row.keys() else None
                        if l_pick:
                            all_trophies_items.append((l_pick, 1))
                            all_trophies_desc.append(f"• ⛏ {config.TOOLS.get(l_pick, {}).get('name', 'Кирка')}")
                        l_knife = loser_row["equipped_knife"] if "equipped_knife" in loser_row.keys() else None
                        if l_knife:
                            all_trophies_items.append((l_knife, 1))
                            all_trophies_desc.append(f"• 🗡 {config.TOOLS.get(l_knife, {}).get('name', 'Нож')}")

                        rem_arr = loser_fin.get("ammo_arrows", 0)
                        if rem_arr > 0:
                            all_trophies_items.append(("ammo_arrows", rem_arr))
                        rem_p = loser_fin.get("ammo_pistol", 0)
                        if rem_p > 0:
                            all_trophies_items.append(("ammo_pistol", rem_p))
                        rem_r = loser_fin.get("ammo_rifle", 0)
                        if rem_r > 0:
                            all_trophies_items.append(("ammo_556", rem_r))
                        rem_band = loser_fin.get("bandages", 0)
                        if rem_band > 0:
                            all_trophies_items.append(("bandage", rem_band))
                        rem_syr = loser_fin.get("syringes", 0)
                        if rem_syr > 0:
                            all_trophies_items.append(("syringe", rem_syr))

                        # Раздеваем проигравшего до голого в БД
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
                            pocket_syringes = 0
                        WHERE user_id = ?
                        """, (loser_uid,))

                        # Личное уведомление погибшему в ЛС
                        try:
                            death_alert = (
                                f"☠️ <b>ТЫ ПОГИБ В БИТВЕ ЗА АИРДРОП!</b>\n\n"
                                f"Тебя ликвидировал боец <b>{winner_row['first_name'] or 'Враг'}</b> в перестрелке у военного ящика!\n\n"
                                f"💀 <b>Потери:</b> Всё твоё экипированное оружие, броня и припасы сняты с тела!\n"
                                f"Ты очнулся на базе голым у костра (100 HP)."
                            )
                            send_game_photo(loser_uid, "death", death_alert)
                        except Exception:
                            pass

                    winner = current_champ
                    winner_uid = current_champ_uid
                    award_airdrop(winner_uid)
                    
                    # Переносим все собранные трофеи со всех погибших на склад победителя
                    for item_id, count in all_trophies_items:
                        add_backpack_item(winner_uid, item_id, count, conn=conn)

                    # Восстанавливаем победителю здоровье до 100 на базе
                    c.execute("UPDATE players SET hp = 100, airdrops_won = airdrops_won + 1 WHERE user_id = ?", (winner_uid,))
                    conn.commit()

                    w_name = winner["first_name"] or winner["username"] or f"Игрок {winner['user_id']}"
                    fight_summary = "\n".join(battle_logs)
                    trophies_str = "\n".join(all_trophies_desc) if all_trophies_desc else "<i>(Противники нападали голыми)</i>"
                    win_text = (
                        f"💥 <b>КРОВАВАЯ БИТВА ЗА АИРДРОП ЗАВЕРШЕНА!</b>\n\n"
                        f"У контейнера снабжения разгорелась яростная перестрелка:\n"
                        f"{fight_summary}\n\n"
                        f"🏆 <b>ПОБЕДИТЕЛЬ:</b> <b>{w_name}</b> перебил всех конкурентов и забрал военный контейнер!\n\n"
                        f"📦 <b>Сгружено в сундук базы победителя (Военный груз):</b>\n{loot_str}\n\n"
                        f"💀 <b>ТРОФЕИ С ТРУПОВ ПОВЕРЖЕННЫХ ВРАГОВ:</b>\n{trophies_str}"
                    )
                    try:
                        send_chat_msg(chat_id, win_text)
                    except Exception:
                        pass

            # 5. Автоматический сброс Аирдропа в группы раз в 5 часов
            next_drop_time = get_next_airdrop_time()
            if now >= next_drop_time:
                schedule_next_airdrop(now)
                c.execute("SELECT chat_id, thread_id FROM authorized_chats WHERE chat_id < 0")
                auth_groups = c.fetchall()
                for grp in auth_groups:
                    try:
                        spawn_airdrop(grp["chat_id"], thread_id=grp["thread_id"])
                    except Exception as e:
                        print(f"[Auto-airdrop error in {grp['chat_id']}]: {e}")

            # 6. Обработка Патрульных вертолётов (непрерывный зажим и таймер ухода)
            c.execute("SELECT * FROM active_heli WHERE is_downed = 0")
            helis = c.fetchall()
            for h in helis:
                h_id = h["heli_id"]
                chat_id = h["chat_id"]
                msg_id = h["message_id"]
                hp = h["hp"]
                target_id = h["current_target_id"]
                is_shooting = h["is_shooting"]
                last_shot = h["last_shot_time"] or 0
                last_edit = h["last_msg_edit"] or 0
                expires_at = h["expires_at"]

                if is_shooting == 1 and target_id:
                    dt = now - last_shot
                    if dt >= 3.0:
                        steps = int(dt // 3.0)
                        bullets_to_spend = steps * 5

                        c.execute("SELECT first_name, username, pocket_rifle_ammo, equipped_weapon FROM players WHERE user_id = ?", (target_id,))
                        p = c.fetchone()

                        # Если стрелок снял АК-47 или патроны кончились
                        if not p or p["equipped_weapon"] != "ak47" or p["pocket_rifle_ammo"] <= 0:
                            new_expires = now + 180
                            c.execute("""
                                UPDATE active_heli 
                                SET is_shooting = 0, current_target_id = NULL, expires_at = ?, last_msg_edit = ?
                                WHERE heli_id = ?
                            """, (new_expires, now, h_id))
                            conn.commit()

                            try:
                                bot.send_message(
                                    target_id,
                                    "❌ <b>Огонь по вертолёту прекращён!</b>\n"
                                    "У тебя закончились патроны 5.56 или ты убрал АК-47.\n"
                                    "Вертолёт снова патрулирует небо (таймер на 3 минуты включен заново).",
                                    parse_mode="HTML"
                                )
                            except Exception:
                                pass

                            text, markup = build_heli_text_and_markup(h_id, hp, 300, shooter_name=None, is_shooting=False, expires_at=new_expires, now=now)
                            try:
                                bot.edit_message_caption(text, chat_id, msg_id, reply_markup=markup, parse_mode="HTML")
                            except Exception:
                                try:
                                    bot.edit_message_text(text, chat_id, msg_id, reply_markup=markup, parse_mode="HTML")
                                except Exception:
                                    pass
                            continue

                        actual_shots = min(bullets_to_spend, p["pocket_rifle_ammo"], hp)
                        new_pocket = p["pocket_rifle_ammo"] - actual_shots
                        new_hp = hp - actual_shots
                        new_last_shot = last_shot + (steps * 3.0)

                        c.execute("UPDATE players SET pocket_rifle_ammo = ? WHERE user_id = ?", (new_pocket, target_id))

                        if new_hp <= 0:
                            # ВЕРТОЛЁТ СБИТ!
                            c.execute("""
                                UPDATE active_heli 
                                SET hp = 0, is_downed = 1, is_shooting = 0, current_target_id = ?
                                WHERE heli_id = ?
                            """, (target_id, h_id))

                            scrap_loot = random.randint(300, 600)
                            hqm_loot = random.randint(150, 250)
                            ammo_loot = random.randint(100, 200)
                            exp_loot = "rocket" if random.random() < 0.5 else "c4"
                            has_turret_drop = random.random() < 0.5

                            c.execute("""
                                INSERT INTO storage (user_id, item_id, count) VALUES (?, 'scrap', ?)
                                ON CONFLICT(user_id, item_id) DO UPDATE SET count = count + ?
                            """, (target_id, scrap_loot, scrap_loot))
                            c.execute("""
                                INSERT INTO storage (user_id, item_id, count) VALUES (?, 'hqm', ?)
                                ON CONFLICT(user_id, item_id) DO UPDATE SET count = count + ?
                            """, (target_id, hqm_loot, hqm_loot))
                            c.execute("""
                                INSERT INTO storage (user_id, item_id, count) VALUES (?, 'ammo_556', ?)
                                ON CONFLICT(user_id, item_id) DO UPDATE SET count = count + ?
                            """, (target_id, ammo_loot, ammo_loot))
                            c.execute("""
                                INSERT INTO storage (user_id, item_id, count) VALUES (?, ?, 1)
                                ON CONFLICT(user_id, item_id) DO UPDATE SET count = count + 1
                            """, (target_id, exp_loot))

                            turret_text = ""
                            if has_turret_drop:
                                c.execute("""
                                    INSERT INTO storage (user_id, item_id, count) VALUES (?, 'turret', 1)
                                    ON CONFLICT(user_id, item_id) DO UPDATE SET count = count + 1
                                """, (target_id,))
                                turret_text = "\n• 🔫 <b>АВТОМАТИЧЕСКАЯ ТУРЕЛЬ (1 шт.)!</b> (Установи на базе для защиты от оффлайн-рейдов!)"

                            c.execute("UPDATE players SET pvp_kills = pvp_kills + 1, helis_downed = helis_downed + 1 WHERE user_id = ?", (target_id,))
                            conn.commit()

                            w_name = p["first_name"] or p["username"] or f"Игрок {target_id}"
                            exp_name = config.EXPLOSIVES.get(exp_loot, {}).get("name", exp_loot)
                            win_msg = (
                                f"💥 <b>ПАТРУЛЬНЫЙ ВЕРТОЛЁТ СБИТ!</b>\n\n"
                                f"Выживший <b>{w_name}</b> непрерывным метким зажимом из АК-47 срезал винты вертолёта! "
                                f"Объятая пламенем вертушка рухнула на землю!\n\n"
                                f"📦 <b>Трофеи с места крушения (сгружены в сундук базы {w_name}):</b>\n"
                                f"• ⚙️ Скрап: <b>+{scrap_loot}</b>\n"
                                f"• 🔩 МВК: <b>+{hqm_loot}</b>\n"
                                f"• 📦 Патроны 5.56: <b>+{ammo_loot} шт.</b>\n"
                                f"• 🧨 Взрывчатка: <b>{exp_name} (1 шт.)</b>"
                                f"{turret_text}"
                            )
                            try:
                                bot.edit_message_reply_markup(chat_id, msg_id, reply_markup=None)
                            except Exception:
                                pass
                            try:
                                send_chat_msg(chat_id, win_msg)
                            except Exception:
                                pass
                            continue

                        # Если вертолёт не сбит, но кончились патроны
                        if new_pocket <= 0:
                            new_expires = now + 180
                            c.execute("""
                                UPDATE active_heli 
                                SET hp = ?, is_shooting = 0, current_target_id = NULL, expires_at = ?, last_shot_time = ?, last_msg_edit = ?
                                WHERE heli_id = ?
                            """, (new_hp, new_expires, new_last_shot, now, h_id))
                            conn.commit()

                            try:
                                bot.send_message(
                                    target_id,
                                    f"❌ <b>У тебя закончились патроны 5.56 в кармане!</b>\n"
                                    f"У вертолёта осталось <b>{new_hp}/300 HP</b>. "
                                    f"Таймер ухода вертолёта (3 минуты) включен заново!",
                                    parse_mode="HTML"
                                )
                            except Exception:
                                pass

                            text, markup = build_heli_text_and_markup(h_id, new_hp, 300, shooter_name=None, is_shooting=False, expires_at=new_expires, now=now)
                            try:
                                bot.edit_message_caption(text, chat_id, msg_id, reply_markup=markup, parse_mode="HTML")
                            except Exception:
                                try:
                                    bot.edit_message_text(text, chat_id, msg_id, reply_markup=markup, parse_mode="HTML")
                                except Exception:
                                    pass
                            continue

                        # Стрельба продолжается: обновляем базу и сообщение
                        c.execute("""
                            UPDATE active_heli 
                            SET hp = ?, last_shot_time = ?, last_msg_edit = ?
                            WHERE heli_id = ?
                        """, (new_hp, new_last_shot, now, h_id))
                        conn.commit()

                        s_name = p["first_name"] or p["username"] or f"Игрок {target_id}"
                        text, markup = build_heli_text_and_markup(h_id, new_hp, 300, shooter_name=s_name, is_shooting=True, expires_at=None, now=now)
                        try:
                            bot.edit_message_caption(text, chat_id, msg_id, reply_markup=markup, parse_mode="HTML")
                        except Exception:
                            try:
                                bot.edit_message_text(text, chat_id, msg_id, reply_markup=markup, parse_mode="HTML")
                            except Exception:
                                pass

                elif is_shooting == 0:
                    # Проверка ухода Патрульного вертолёта (если никто не стрелял 3 минуты)
                    if expires_at and now >= expires_at:
                        c.execute("UPDATE active_heli SET is_downed = 2 WHERE heli_id = ?", (h_id,))
                        conn.commit()

                        try:
                            bot.edit_message_reply_markup(chat_id, msg_id, reply_markup=None)
                        except Exception:
                            pass

                        depart_text = (
                            "🚁 <b>ПАТРУЛЬНЫЙ ВЕРТОЛЁТ ПОКИНУЛ ОСТРОВ!</b>\n\n"
                            "Боевой патруль отстрелял тепловые ловушки и скрылся за горизонтом. "
                            "В этот раз никому из выживших не удалось сбить вертушку!"
                        )
                        try:
                            send_chat_msg(chat_id, depart_text)
                        except Exception:
                            pass

            # 7. Автоматический спавн Патрульного вертолёта раз в 6 часов
            next_heli_time = get_next_heli_time()
            if now >= next_heli_time:
                schedule_next_heli(now)
                c.execute("SELECT chat_id, thread_id FROM authorized_chats WHERE chat_id < 0")
                auth_groups = c.fetchall()
                for grp in auth_groups:
                    try:
                        spawn_patrol_heli(grp["chat_id"], thread_id=grp["thread_id"])
                    except Exception as e:
                        print(f"[Auto-heli error in {grp['chat_id']}]: {e}")
        except Exception as e:
            pass
        finally:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass
        time.sleep(2)

# Запускаем фоновый поток при старте
ticker_thread = threading.Thread(target=background_ticker, daemon=True)
ticker_thread.start()

if __name__ == "__main__":
    print("Rust Game Bot running on @rustdlkgame_bot...")
    bot.infinity_polling(timeout=60, long_polling_timeout=20, skip_pending=True)
