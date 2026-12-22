import os

# Автозагрузка .env
_env_path = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(_env_path):
    with open(_env_path, "r", encoding="utf-8") as _f:
        for _line in _f:
            if _line.strip() and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.strip().split("=", 1)
                os.environ.setdefault(_k, _v)



# Тайминги вылазок (в секундах для тестов можно уменьшать, в боевом режиме по диздоку)
EXCURSIONS = {
    "road": {
        "name": "🛣 Дорога (бочки)",
        "duration": 60,      # 1 минута
        "cooldown": 300,     # 5 минут
        "req_hazmat": False,
        "desc": "Сбор скрапа, ткани, ТНК, труб и шанс выбить 🟢 Зелёную карту (20%)"
    },
    "farm": {
        "name": "⛏ Фарм ресурсов",
        "duration": 3600,    # 1 час (динамический фарм)
        "cooldown": 600,     # 10 минут отдыха
        "req_hazmat": False,
        "desc": "Динамический фарм до 1 часа. Можно прервать в любой момент и забрать добычу. Внимание: во время фарма на вас могут напасть охотники!"
    },
    "radtown": {
        "name": "☢️ Радтаун (РТ)",
        "duration": 180,     # 3 минуты
        "cooldown": 900,     # 15 минут
        "req_hazmat": True,
        "desc": "Элитные ящики, головоломки с цветными карточками (Зелёная/Синяя/Красная)"
    },
    "water": {
        "name": "🌊 Подводный мир (затонувшие ящики)",
        "duration": 180,     # 3 минуты
        "cooldown": 300,     # 5 минут (как на дороге)
        "req_diving": True,
        "desc": "Сбор затонувших ящиков на дне океана (лут как на Дороге, топлива от 100 до 150 ед.). Требуется Подводный сет. Опасность: акулы (20%) и подводный бой на гарпунах при встрече других водолазов (50%)."
    }
}

# Характеристики оружия
WEAPONS = {
    "bow": {
        "name": "🏹 Охотничий лук",
        "tier": 0,
        "ammo_type": "arrows",
        "ammo_name": "стрелы",
        "damage": 25,
        "shots_per_round": 1,
        "accuracy": 0.65,
        "craft_time": 15,
        "research_cost": 0,
        "craft_cost": {"wood": 150, "cloth": 30}
    },
    "revolver": {
        "name": "Револьвер",
        "tier": 1,
        "ammo_type": "pistol",
        "ammo_name": "9мм пистолетные",
        "damage": 28,
        "shots_per_round": 2,
        "accuracy": 0.70,
        "craft_time": 60,
        "research_cost": 75,
        "craft_cost": {"pipe": 1, "cloth": 25, "metal": 125, "scrap": 15}
    },
    "semi_rifle": {
        "name": "ПЭшка (Semi-Rifle)",
        "tier": 2,
        "ammo_type": "pistol",
        "ammo_name": "пистолетные 9мм",
        "damage": 38,
        "shots_per_round": 2,
        "accuracy": 0.75,
        "craft_time": 120,
        "research_cost": 175,
        "craft_cost": {"body_semi": 1, "pipe": 1, "metal": 350, "scrap": 25}
    },
    "smg": {
        "name": "СМГ (Custom SMG)",
        "tier": 2,
        "ammo_type": "pistol",
        "ammo_name": "9мм пистолетные",
        "damage": 30,
        "shots_per_round": 4,
        "accuracy": 0.60,
        "craft_time": 120,
        "research_cost": 250,
        "craft_cost": {"body_smg": 1, "pipe": 2, "metal": 300, "hqm": 10, "scrap": 30}
    },
    "harpoon": {
        "name": "🔱 Подводный гарпун",
        "tier": 2,
        "ammo_type": "harpoon",
        "ammo_name": "гарпунные стрелы",
        "damage": 35,
        "shots_per_round": 1,
        "accuracy": 0.70,
        "craft_time": 30,
        "research_cost": 150,
        "craft_cost": {"pipe": 1, "metal": 100, "cloth": 20}
    },
    "ak47": {
        "name": "АК-47 (Калаш)",
        "tier": 3,
        "ammo_type": "5.56",
        "ammo_name": "5.56 мм",
        "damage": 50,
        "shots_per_round": 3,
        "accuracy": 0.70,
        "craft_time": 180,
        "research_cost": 750,
        "craft_cost": {"body_rifle": 1, "pipe": 2, "wood": 200, "hqm": 50, "scrap": 50}
    }
}

# Сеты брони
ARMOR_SETS = {
    "naked": {"name": "Голышом", "protection": 0.0, "rad_protection": False},
    "armor_cloth": {
        "name": "Тканевая одежда",
        "protection": 0.15,
        "rad_protection": False,
        "tier": 0,
        "craft_time": 30,
        "research_cost": 0,
        "craft_cost": {"cloth": 50}
    },
    "armor_wood": {
        "name": "Деревянная броня",
        "protection": 0.25,
        "rad_protection": False,
        "tier": 0,
        "craft_time": 60,
        "research_cost": 0,
        "craft_cost": {"wood": 250, "cloth": 30}
    },
    "hazmat": {
        "name": "Хазмат (Антирадин)",
        "protection": 0.30,
        "rad_protection": True,
        "tier": 1,
        "craft_time": 60,
        "research_cost": 75,
        "craft_cost": {"cloth": 40, "fuel": 15, "metal": 50, "scrap": 10}
    },
    "armor_roadsign": {
        "name": "Сет Дорожных знаков",
        "protection": 0.40,
        "rad_protection": False,
        "tier": 3,
        "craft_time": 120,
        "research_cost": 350,
        "craft_cost": {"roadsign": 3, "cloth": 40, "metal": 150}
    },
    "armor_metal": {
        "name": "МВК-броня (Тяжёлая)",
        "protection": 0.55,
        "rad_protection": False,
        "tier": 3,
        "craft_time": 180,
        "research_cost": 750,
        "craft_cost": {"hqm": 40, "cloth": 50, "scrap": 30}
    },
    "diving_suit": {
        "name": "🤿 Подводный сет (Акваланг)",
        "protection": 0.25,
        "rad_protection": False,
        "water_protection": True,
        "tier": 1,
        "craft_time": 0,
        "research_cost": 0,
        "desc": "Гидрокостюм с баллоном сжатого воздуха для глубоководных погружений. Добывается только в Синей комнате РТ 🔵!"
    }
}

# Инструменты выжившего (добыча ресурсов и бочек)
TOOLS = {
    "pickaxe_stone": {
        "name": "⛏ Каменная кирка",
        "type": "pickaxe",
        "tier": 0,
        "craft_time": 20,
        "research_cost": 0,
        "craft_cost": {"wood": 150, "stone": 100},
        "bonus_multiplier": 1.5,
        "bonus_percent": 50,
        "desc": "Базовая кирка выжившего (+50% к добыче ресурсов в поле). При гибели в поле теряется!"
    },
    "pickaxe": {
        "name": "⛏ Железная кирка",
        "type": "pickaxe",
        "tier": 2,
        "craft_time": 45,
        "research_cost": 125,
        "craft_cost": {"wood": 100, "metal": 125},
        "bonus_multiplier": 2.0,
        "bonus_percent": 100,
        "desc": "Удваивает добычу ресурсов в поле (+100%, х2)! Внимание: при гибели в поле охотник отберёт кирку."
    },
    "knife_bone": {
        "name": "🗡 Костяной нож",
        "type": "knife",
        "tier": 0,
        "craft_time": 20,
        "research_cost": 0,
        "craft_cost": {"wood": 100, "stone": 50, "cloth": 15},
        "bonus_multiplier": 1.5,
        "bonus_percent": 50,
        "desc": "Базовый нож выжившего (+50% скрапа и ТНК с бочек). Крафтится прямо на руках без верстака!"
    },
    "knife": {
        "name": "🗡 Боевой нож",
        "type": "knife",
        "tier": 2,
        "craft_time": 30,
        "research_cost": 125,
        "craft_cost": {"cloth": 20, "metal": 100},
        "bonus_multiplier": 1.8,
        "bonus_percent": 80,
        "desc": "Быстро вскрывает бочки на Дороге (+80% скрапа и ТНК, повышенный шанс компонентов и зелёных карт). При гибели в засаде нож теряется!"
    }
}

# Медицина
MEDICINE = {
    "bandage": {
        "name": "Бинт",
        "heal": 15,
        "pocket_limit": 2,
        "tier": 0,
        "research_cost": 0,
        "craft_time": 10,
        "craft_cost": {"cloth": 10}
    },
    "syringe": {
        "name": "Медшприц",
        "heal": 35,
        "pocket_limit": 1,
        "tier": 2,
        "research_cost": 125,
        "craft_time": 20,
        "craft_cost": {"cloth": 15, "metal": 10, "fuel": 10}
    }
}

# Боеприпасы (пачками по 10 шт.)
AMMO_RECIPES = {
    "ammo_arrows": {
        "name": "🏹 Стрелы (для Лука) — 10 шт.",
        "tier": 0,
        "research_cost": 0,
        "craft_time": 10,
        "craft_cost": {"wood": 30, "stone": 10}
    },
    "gunpowder": {
        "name": "Порох (для патронов и взрывчатки) — 10 шт.",
        "tier": 0,
        "research_cost": 0,
        "craft_time": 15,
        "craft_cost": {"sulfur": 20, "charcoal": 30}
    },
    "ammo_pistol": {
        "name": "🔫 Пистолетные патроны 9мм — 10 шт.",
        "tier": 1,
        "research_cost": 50,
        "craft_time": 15,
        "craft_cost": {"metal": 20, "gunpowder": 10}
    },
    "ammo_harpoon": {
        "name": "🔱 Гарпунные стрелы (для Гарпуна) — 10 шт.",
        "tier": 2,
        "research_cost": 75,
        "craft_time": 10,
        "craft_cost": {"metal": 25, "wood": 20}
    },
    "ammo_556": {
        "name": "🎯 Патроны 5.56 мм (для АК-47) — 10 шт.",
        "tier": 3,
        "research_cost": 250,
        "craft_time": 15,
        "craft_cost": {"metal": 30, "gunpowder": 20}
    }
}

# Взрывчатка
EXPLOSIVES = {
    "molotov": {
        "name": "Коктейль Молотова",
        "tier": 1,
        "target_base": "wood",
        "needed_count": 4,
        "research_cost": 50,
        "craft_time": 30,
        "craft_cost": {"cloth": 10, "fuel": 50}
    },
    "satchel": {
        "name": "Сачель (Сумка с зарядом)",
        "tier": 2,
        "target_base": "stone",
        "needed_count": 10,
        "research_cost": 150,
        "craft_time": 60,
        "craft_cost": {"gunpowder": 240, "metal": 80, "cloth": 10}
    },
    "rocket": {
        "name": "Ракета",
        "tier": 3,
        "target_base": "metal",
        "needed_count": 8,
        "research_cost": 500,
        "craft_time": 90,
        "craft_cost": {"gunpowder": 650, "pipe": 2, "metal": 100, "fuel": 30}
    },
    "c4": {
        "name": "Взрывчатка С4",
        "tier": 3,
        "target_base": "hqm",
        "needed_count": 8,
        "research_cost": 500,
        "craft_time": 120,
        "craft_cost": {"gunpowder": 1000, "metal": 200, "fuel": 60, "cloth": 20}
    }
}

# Электрооборудование для базы и авто-турелей
ELECTRIC_ITEMS = {
    "windmill": {
        "name": "Ветрогенератор (Ветряк)",
        "tier": 3,
        "research_cost": 300,
        "craft_time": 60,
        "craft_cost": {"hqm": 500, "scrap": 1000},
        "desc": "Вырабатывает экологичную электроэнергию для питания турели на базе."
    },
    "battery": {
        "name": "Большой аккумулятор",
        "tier": 3,
        "research_cost": 300,
        "craft_time": 60,
        "craft_cost": {"hqm": 500, "scrap": 1000},
        "desc": "Накапливает и стабилизирует заряд энергии для работы авто-турели."
    }
}

# Дерево изучения чертежей по верстакам (Т1, Т2, Т3)
BLUEPRINT_TREE = {
    1: [
        {"id": "revolver", "name": "🔫 Револьвер", "cost": 75, "cat": "weapons", "desc": "Пистолет 1 уровня"},
        {"id": "ammo_pistol", "name": "🔫 9мм патроны", "cost": 50, "cat": "ammo", "desc": "Патроны для пистолетов"},
        {"id": "molotov", "name": "🍾 Коктейль Молотова", "cost": 50, "cat": "explosives", "desc": "Рейд деревянных баз"},
        {"id": "hazmat", "name": "☣️ Хазмат (Антирадин)", "cost": 75, "cat": "armor", "desc": "Защита от радиации на РТ"},
    ],
    2: [
        {"id": "semi_rifle", "name": "🔫 ПЭшка (Semi-Rifle)", "cost": 175, "cat": "weapons", "desc": "Полуавтоматическая винтовка"},
        {"id": "smg", "name": "🔫 СМГ (Custom SMG)", "cost": 250, "cat": "weapons", "desc": "Скорострельный пистолет-пулемёт"},
        {"id": "harpoon", "name": "🔱 Подводный гарпун", "cost": 150, "cat": "weapons", "desc": "Оружие для глубоководных боёв"},
        {"id": "ammo_harpoon", "name": "🔱 Гарпунные стрелы", "cost": 75, "cat": "ammo", "desc": "Стрелы для гарпуна"},
        {"id": "pickaxe", "name": "⛏ Железная кирка (+100%)", "cost": 125, "cat": "tools", "desc": "Удваивает добычу на ферме"},
        {"id": "knife", "name": "🗡 Боевой нож (+80%)", "cost": 125, "cat": "tools", "desc": "Быстрое вскрытие бочек на дороге"},
        {"id": "syringe", "name": "💉 Медшприц (+35 HP)", "cost": 125, "cat": "meds", "desc": "Мгновенное боевое лечение"},
        {"id": "satchel", "name": "💣 Сачель (Сумка с зарядом)", "cost": 150, "cat": "explosives", "desc": "Рейд каменных баз"},
    ],
    3: [
        {"id": "ak47", "name": "🔫 АК-47 (Калаш)", "cost": 750, "cat": "weapons", "desc": "Штурмовая винтовка высшего класса"},
        {"id": "ammo_556", "name": "🎯 Патроны 5.56 мм", "cost": 250, "cat": "ammo", "desc": "Боеприпасы для АК-47 и вертолёта"},
        {"id": "armor_roadsign", "name": "🛡 Сет Дорожных знаков", "cost": 350, "cat": "armor", "desc": "Железная броня (40% защиты)"},
        {"id": "armor_metal", "name": "🦾 МВК-броня (Тяжёлая)", "cost": 750, "cat": "armor", "desc": "Элитная броня (55% защиты)"},
        {"id": "rocket", "name": "🚀 Ракета", "cost": 500, "cat": "explosives", "desc": "Рейд металлических баз"},
        {"id": "c4", "name": "💥 Взрывчатка С4", "cost": 500, "cat": "explosives", "desc": "Рейд МВК-бункеров"},
        {"id": "windmill", "name": "⚡ Ветрогенератор (Ветряк)", "cost": 300, "cat": "electric", "desc": "Питание турели на базе"},
        {"id": "battery", "name": "🔋 Большой аккумулятор", "cost": 300, "cat": "electric", "desc": "Накопитель энергии турели"},
    ]
}

def get_blueprint_info(item_id):
    """Возвращает информацию о чертеже предмета (или None, если крафтится бесплатно/не изучается)"""
    for tier, items in BLUEPRINT_TREE.items():
        for item in items:
            if item["id"] == item_id:
                return {**item, "tier": tier}
    return None

# Характеристики баз
BASE_TIERS = {
    "twig": {
        "name": "Соломенная хата",
        "hp": 125,
        "upgrade_cost": {"wood": 500},
        "upkeep_res": "wood",
        "upkeep_rate_per_hour": 5,
        "max_cabinet_hours": 12,
        "max_cabinet_res": 60,
        "chest_limits": {"res": 1500, "weapons": 2, "armor": 2},
        "decay_time_seconds": 1 * 3600,
        "raid_item": "molotov",
        "raid_count": 2
    },
    "wood": {
        "name": "Деревянная хата",
        "hp": 250,
        "upgrade_cost": {"wood": 1000},
        "upkeep_res": "wood",
        "upkeep_rate_per_hour": 10,
        "max_cabinet_hours": 24,
        "max_cabinet_res": 240,
        "chest_limits": {"res": 3000, "weapons": 3, "armor": 3},
        "decay_time_seconds": 2 * 3600,  # 2 часа
        "raid_item": "molotov",
        "raid_count": 3
    },
    "stone": {
        "name": "Каменная база",
        "hp": 500,
        "upgrade_cost": {"stone": 2500, "wood": 500},
        "upkeep_res": "stone",
        "upkeep_rate_per_hour": 20,
        "max_cabinet_hours": 24,
        "max_cabinet_res": 480,
        "chest_limits": {"res": 10000, "weapons": 6, "armor": 6},
        "decay_time_seconds": 3 * 3600,  # 3 часа
        "raid_item": "satchel",
        "raid_count": 14
    },
    "metal": {
        "name": "Железная база",
        "hp": 1000,
        "upgrade_cost": {"metal": 2000, "stone": 500},
        "upkeep_res": "metal",
        "upkeep_rate_per_hour": 15,
        "max_cabinet_hours": 24,
        "max_cabinet_res": 360,
        "chest_limits": {"res": 25000, "weapons": 12, "armor": 12},
        "decay_time_seconds": 6 * 3600,  # 6 часов
        "raid_item": "rocket",
        "raid_count": 8
    },
    "hqm": {
        "name": "МВК-бункер",
        "hp": 2000,
        "upgrade_cost": {"hqm": 150, "metal": 1000},
        "upkeep_res": "hqm",
        "upkeep_rate_per_hour": 1,
        "max_cabinet_hours": 48,
        "max_cabinet_res": 48,
        "chest_limits": {"res": 50000, "weapons": 24, "armor": 24},
        "decay_time_seconds": 18 * 3600, # 18 часов (в диапазоне 12-24)
        "raid_item": "c4",
        "raid_count": 8
    }
}

# Урон взрывчатки по ХП стен баз
EXPLOSIVE_DAMAGE = {
    "c4": 250,        # 1 С4 = 250 HP (8 шт на МВК, 4 на Металл, 2 на Камень, 1 на Дерево)
    "rocket": 135,    # 1 Ракета = 135 HP (15 шт на МВК, 8 на Металл, 4 на Камень, 2 на Дерево)
    "satchel": 38,    # 1 Сачель = 38 HP (53 шт на МВК, 27 на Металл, 14 на Камень, 7 на Дерево)
    "molotov": 84,    # 1 Молотов = 84 HP (только по Дереву: 3 шт = 252 HP)
}


# Единая классификация переносимых предметов. Класс определяется по ID
# и хранится рядом с количеством в таблице backpack.
def get_item_class(item_id):
    if item_id in WEAPONS:
        return "weapon"
    if item_id in ARMOR_SETS and item_id != "naked":
        return "armor"
    if item_id in TOOLS:
        return "tool"
    if item_id in MEDICINE:
        return "medicine"
    if item_id.startswith("ammo_"):
        return "ammo"
    if item_id in EXPLOSIVES:
        return "explosive"
    if item_id.startswith("keycard_"):
        return "keycard"
    if item_id in ELECTRIC_ITEMS or item_id in ("turret", "large_furnace"):
        return "base_component"
    return "resource"
