import os, json

_EMOJI_FILE = os.path.join(os.path.dirname(__file__), "custom_emojis.json")
CUSTOM_EMOJIS = {}

if os.path.exists(_EMOJI_FILE):
    try:
        with open(_EMOJI_FILE, "r", encoding="utf-8") as f:
            CUSTOM_EMOJIS = json.load(f)
    except Exception as e:
        print(f"[emojis] Error loading custom_emojis.json: {e}")

# Дополнительные алиасы под игровые ключи
ALIASES = {
    # Ресурсы
    "metal_frags": "metal",
    "metal": "metal",
    "ore_metal": "ore_metal",
    "ore_sulfur": "ore_sulfur",
    "ore_hqm": "hqm",
    "hqm": "hqm",
    "sulfur": "sulfur",
    "wood": "wood",
    "stone": "stone",
    "charcoal": "charcoal",
    "gunpowder": "gunpowder",
    "cloth": "cloth",
    "fuel": "fuel",
    "scrap": "scrap",
    # Медицина
    "medsyringe": "syringe",
    "syringe": "syringe",
    "medkit": "medkit",
    "bandage": "bandage",
    # Оружие
    "smg": "custom_smg",
    "custom_smg": "custom_smg",
    "thompson": "thompson",
    "mp5": "mp5",
    "semirifle": "semi_rifle",
    "semi_rifle": "semi_rifle",
    "sar": "semi_rifle",
    "bolty": "boltaction",
    "boltaction": "boltaction",
    "l96": "l96",
    "lr300": "lr300",
    "m39": "m39",
    "ak47": "ak47",
    "revolver": "revolver",
    "waterpipe": "waterpipe",
    "double_barrel": "double_barrel",
    "bow": "bow",
    "knife": "knife",
    "eoka": "eoka",
    "flamethrower": "flamethrower",
    "rocket_launcher": "rocket_launcher",
    # Патроны и взрывчатка
    "ammo_pistol": "ammo_556",
    "ammo_556": "ammo_556",
    "ammo_arrows": "ammo_arrows",
    "c4": "c4",
    "satchel": "satchel",
    "molotov": "molotov",
    "rocket": "rocket",
    # Компоненты
    "body_smg": "body_smg",
    "body_semi": "body_semi",
    "roadsign": "roadsign",
    "pipe": "pipe",
    "rope": "rope",
    "tech_trash": "tech_trash",
    # Карты и броня
    "keycard_green": "keycard_green",
    "keycard_blue": "keycard_blue",
    "keycard_red": "keycard_red",
    "hazmat": "hazmat",
    "hazmat_blue": "hazmat_blue",
    "armor_metal": "armor_metal",
    "armor_roadsign": "armor_roadsign",
    "armor_wood": "wood",
    "armor_cloth": "cloth",
    "coffeecan_helmet": "coffeecan_helmet",
    # Инструменты и постройки
    "pickaxe_stone": "pickaxe",
    "pickaxe": "pickaxe",
    "hatchet": "hatchet",
    "furnace": "furnace",
    "large_furnace": "large_furnace",
    "workbench_1": "workbench_1",
    "workbench_2": "workbench_2",
    "workbench_3": "workbench_3",
    "repair_bench": "repair_bench",
    "turret": "turret",
    "heater": "heater",
    "windmill": "windmill",
    "large_box": "large_box",
    "small_box": "small_box",
    "backpack": "backpack",
    "small_backpack": "small_backpack",
    "diving_suit": "diving_suit",
    "harpoon": "harpoon",
    "ammo_harpoon": "ammo_harpoon",
    "shark": "shark",
    "water": "water"
}

def em(key, fallback=""):
    """
    Возвращает кликабельный кастомный эмодзи для Telegram в формате HTML <tg-emoji>.
    Если эмодзи нет в паке, возвращает fallback юникод-символ.
    """
    target_key = ALIASES.get(key, key)
    cid = CUSTOM_EMOJIS.get(target_key)
    if cid:
        fb = fallback or "🔹"
        return f'<tg-emoji emoji-id="{cid}">{fb}</tg-emoji>'
    return fallback
