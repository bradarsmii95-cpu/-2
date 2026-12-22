"""
Игровая механика и боевой движок для Rust Text Game Telegram Bot
"""
import random
import time
from config import WEAPONS, ARMOR_SETS, MEDICINE, BASE_TIERS

def resolve_combat(attacker_data, defender_data, is_raid_def=False, combat_context=None):
    """
    Пошаговая дуэль между двумя игроками.
    attacker_data / defender_data: dict со структурой:
    {
        "name": str,
        "hp": int,
        "weapon_key": str or None,
        "armor_key": str,
        "ammo_pistol": int,
        "ammo_rifle": int,
        "ammo_arrows": int,
        "ammo_harpoon": int,
        "bandages": int,
        "syringes": int
    }
    is_raid_def: True если бой на рейде (хозяин дефает базу).
    combat_context: 'water' (бой водолазов на гарпунах 50/50), 'road' (встречный бой 50/50) или None.
    Возвращает dict с логом боя и результатом:
    {
        "winner": "attacker" or "defender",
        "log": list of str,
        "attacker_final": dict,
        "defender_final": dict
    }
    """
    log = []
    
    # 1. Определение инициативы первого выстрела
    if is_raid_def:
        # При защите базы идёт честный бой у ворот базы (50/50 инициатива первого выстрела)
        first_attacker = "attacker" if random.random() < 0.50 else "defender"
        if first_attacker == "attacker":
            log.append(f"💥 <b>{attacker_data['name']}</b> пошёл на штурм базы и открыл огонь первым!")
        else:
            log.append(f"🛡 <b>{defender_data['name']}</b> вышел на защиту базы навстречу рейдеру и выстрелил первым на опережение!")
    elif combat_context == "water":
        first_attacker = "attacker" if random.random() < 0.50 else "defender"
        if first_attacker == "attacker":
            log.append(f"🌊 <b>{attacker_data['name']}</b> первым заметил водолаза в мутной воде и прицелился из гарпуна!")
        else:
            log.append(f"🌊 <b>{defender_data['name']}</b> первым заметил движение сквозь толщу воды и выстрелил из гарпуна на опережение!")
    elif combat_context == "road":
        first_attacker = "attacker" if random.random() < 0.50 else "defender"
        if first_attacker == "attacker":
            log.append(f"🛣 <b>{attacker_data['name']}</b> первым вскинул оружие на обочине дороги!")
        else:
            log.append(f"🛣 <b>{defender_data['name']}</b> среагировал мгновенно и атаковал первым на опережение!")
    else:
        # На вылазке (перехват): 75% шанс нападающего, 25% контратака
        ambush_success = random.random() < 0.75
        if ambush_success:
            first_attacker = "attacker"
            log.append(f"🎯 <b>{attacker_data['name']}</b> бесшумно вышел из кустов за спину противника и напал первым!")
        else:
            first_attacker = "defender"
            log.append(f"⚠️ Под ногой <b>{attacker_data['name']}</b> предательски хрустнула ветка! <b>{defender_data['name']}</b> услышал шум, развернулся и атаковал первым на опережение!")

    # Клонируем данные для боя. Если передан backpack, он является
    # единственным источником оружия, брони, патронов и медицины.
    p1 = dict(attacker_data)
    p2 = dict(defender_data)

    def ammo_key_for_weapon(w_key):
        w = WEAPONS.get(w_key, {})
        ammo_type = w.get("ammo_type")
        return {
            "pistol": "ammo_pistol",
            "arrows": "ammo_arrows",
            "harpoon": "ammo_harpoon",
            "5.56": "ammo_556",
        }.get(ammo_type, "ammo_556")

    def normalize_backpack_fighter(p):
        if "backpack" not in p:
            p.setdefault("ammo_556", p.get("ammo_rifle", 0))
            return
        bp = dict(p.get("backpack") or {})
        p["backpack"] = bp
        p["ammo_pistol"] = max(0, int(bp.get("ammo_pistol", 0)))
        p["ammo_556"] = max(0, int(bp.get("ammo_556", bp.get("ammo_rifle", 0))))
        p["ammo_rifle"] = p["ammo_556"]
        p["ammo_arrows"] = max(0, int(bp.get("ammo_arrows", 0)))
        p["ammo_harpoon"] = max(0, int(bp.get("ammo_harpoon", 0)))
        p["bandages"] = max(0, int(bp.get("bandage", 0)))
        p["syringes"] = max(0, int(bp.get("syringe", 0)))

        # Выбираем лучшую доступную броню автоматически.
        armor_candidates = []
        for key, count in bp.items():
            if count > 0:
                armor_key = key if key in ARMOR_SETS else (f"armor_{key}" if f"armor_{key}" in ARMOR_SETS else None)
                if armor_key and armor_key != "naked":
                    armor_candidates.append((ARMOR_SETS[armor_key].get("protection", 0), armor_key))
        if p.get("combat_context") == "water":
            p["armor_key"] = "diving_suit" if bp.get("diving_suit", 0) > 0 else "naked"
        elif p.get("require_hazmat"):
            p["armor_key"] = "hazmat" if bp.get("hazmat", 0) > 0 else "naked"
        else:
            p["armor_key"] = max(armor_candidates, default=(0, "naked"))[1]

        p["weapon_key"] = choose_available_weapon(p)

    def choose_available_weapon(p, exclude=None):
        bp = p.get("backpack")
        if bp is None:
            return p.get("weapon_key")
        candidates = []
        for key, count in bp.items():
            if count <= 0 or key == exclude or key not in WEAPONS:
                continue
            if p.get("combat_context") == "water" and key != "harpoon":
                continue
            ammo_key = ammo_key_for_weapon(key)
            if int(bp.get(ammo_key, 0)) <= 0:
                continue
            w = WEAPONS[key]
            candidates.append((w.get("damage", 0), w.get("accuracy", 0), w.get("shots_per_round", 1), key))
        return max(candidates)[3] if candidates else None

    for fighter in (p1, p2):
        fighter["combat_context"] = combat_context
        normalize_backpack_fighter(fighter)

    # Защита стен убрана: при онлайн-дефе идёт честный бой без бонуса брони.
    p2_armor_bonus = 0.0

    def get_weapon_obj(w_key):
        return WEAPONS.get(w_key)

    def get_armor_protection(a_key, extra_bonus=0.0):
        if a_key and a_key in ("cloth", "wood", "roadsign", "metal"):
            a_key = f"armor_{a_key}"
        base_prot = ARMOR_SETS.get(a_key, {}).get("protection", 0.0)
        return min(0.85, base_prot + extra_bonus)

    def set_ammo(p, ammo_key, value):
        p[ammo_key] = max(0, int(value))
        if "backpack" in p:
            item_key = "ammo_556" if ammo_key == "ammo_rifle" else ammo_key
            if p[ammo_key] > 0:
                p["backpack"][item_key] = p[ammo_key]
            else:
                p["backpack"].pop(item_key, None)

    def try_heal(p):
        healed_log = []
        if p["hp"] < 60:
            if p["syringes"] > 0:
                p["syringes"] -= 1
                if "backpack" in p:
                    if p["syringes"] > 0:
                        p["backpack"]["syringe"] = p["syringes"]
                    else:
                        p["backpack"].pop("syringe", None)
                p["hp"] = min(100, p["hp"] + MEDICINE["syringe"]["heal"])
                healed_log.append(f"💉 {p['name']} вколол медшприц (+35 HP, стало {p['hp']})!")
            elif p["bandages"] > 0:
                p["bandages"] -= 1
                if "backpack" in p:
                    if p["bandages"] > 0:
                        p["backpack"]["bandage"] = p["bandages"]
                    else:
                        p["backpack"].pop("bandage", None)
                p["hp"] = min(100, p["hp"] + MEDICINE["bandage"]["heal"])
                healed_log.append(f"🩹 {p['name']} замотал бинт (+15 HP, стало {p['hp']})!")
        return healed_log

    def melee_turn(shooter, target, target_armor_bonus=0.0):
        """Рукопашный бой / драка на кулаках и булыжниках"""
        # Шанс попадания в рукопашке 75%
        if random.random() > 0.75:
            miss_templates = [
                f"💨 <b>{target['name']}</b> вовремя пригнулся, и кулак <b>{shooter['name']}</b> рассёк воздух!",
                f"💨 <b>{shooter['name']}</b> замахнулся камнем, но <b>{target['name']}</b> ловко отпрыгнул назад!",
                f"💨 <b>{shooter['name']}</b> попытался пробить с ноги с поворота, но потерял равновесие и промазал!",
                f"💨 <b>{target['name']}</b> нырнул под руку <b>{shooter['name']}</b> и ушёл от удара булыжником!"
            ]
            return [random.choice(miss_templates)]

        target_prot = get_armor_protection(target["armor_key"], target_armor_bonus)
        base_dmg = random.randint(12, 18)
        is_crit = random.random() < 0.20

        if is_crit:
            total_dmg = int(round(base_dmg * 1.5 * (1.0 - target_prot)))
            total_dmg = max(1, total_dmg)
            target["hp"] = max(0, target["hp"] - total_dmg)

            crit_templates = [
                f"💥 <b>{shooter['name']}</b> всадил сокрушительный апперкот точно в подбородок <b>{target['name']}</b>! (КРИТ! -{total_dmg} HP)",
                f"🪨 <b>{shooter['name']}</b> со всего размаху огрел булыжником <b>{target['name']}</b> прямо по кумполу! (КРИТ В ГОЛОВУ! -{total_dmg} HP)",
                f"👁 <b>{shooter['name']}</b> зарядил с размаху прямой прямо в глаз <b>{target['name']}</b>! (КРИТ! -{total_dmg} HP)",
                f"🥋 <b>{shooter['name']}</b> выбросил сокрушительную вертушку ногой в челюсть <b>{target['name']}</b>! (КРИТ! -{total_dmg} HP)"
            ]
            res_text = random.choice(crit_templates) + f" У {target['name']} осталось <b>{target['hp']} HP</b>."
        else:
            total_dmg = int(round(base_dmg * (1.0 - target_prot)))
            total_dmg = max(1, total_dmg)
            target["hp"] = max(0, target["hp"] - total_dmg)

            hit_templates = [
                f"👊 <b>{shooter['name']}</b> зарядил с правой прямо в глаз <b>{target['name']}</b>! (-{total_dmg} HP)",
                f"🥋 <b>{shooter['name']}</b> с поворота резко пробил ногой по рёбрам <b>{target['name']}</b>! (-{total_dmg} HP)",
                f"🪨 <b>{shooter['name']}</b> замахнулся верным булыжником и врезал <b>{target['name']}</b> по плечу! (-{total_dmg} HP)",
                f"💥 <b>{shooter['name']}</b> ворвался в клинч и засадил хук с левой в челюсть <b>{target['name']}</b>! (-{total_dmg} HP)",
                f"👊 <b>{shooter['name']}</b> врезал с пыра ногой по голени <b>{target['name']}</b>! (-{total_dmg} HP)",
                f"🪨 <b>{shooter['name']}</b> налетел с камнем и от души приложил <b>{target['name']}</b> по корпусу! (-{total_dmg} HP)"
            ]
            res_text = random.choice(hit_templates) + f" У {target['name']} осталось <b>{target['hp']} HP</b>."

        action_log = [res_text]
        if target["hp"] > 0:
            heal_msgs = try_heal(target)
            action_log.extend(heal_msgs)
        return action_log

    def fire_turn(shooter, target, target_armor_bonus=0.0):
        w_key = shooter.get("weapon_key")
        w = get_weapon_obj(w_key)
        if "backpack" in shooter:
            if not w or shooter["backpack"].get(w_key, 0) <= 0 or shooter["backpack"].get(ammo_key_for_weapon(w_key), 0) <= 0:
                next_weapon = choose_available_weapon(shooter, exclude=w_key)
                if next_weapon:
                    shooter["weapon_key"] = next_weapon
                    nw = WEAPONS[next_weapon]
                    return [f"🔄 <b>{shooter['name']}</b> переключается на {nw['name']} — смена оружия заняла ход!"]
                shooter["weapon_key"] = None
                return melee_turn(shooter, target, target_armor_bonus)
            ammo_pool_key = ammo_key_for_weapon(w_key)
        else:
            if not w:
                return melee_turn(shooter, target, target_armor_bonus)
            ammo_pool_key = {
                "pistol": "ammo_pistol", "arrows": "ammo_arrows",
                "harpoon": "ammo_harpoon", "5.56": "ammo_rifle"
            }.get(w["ammo_type"], "ammo_rifle")

        available_ammo = shooter.get(ammo_pool_key, 0)
        shots = min(w["shots_per_round"], available_ammo)
        if shots <= 0:
            if "backpack" in shooter:
                next_weapon = choose_available_weapon(shooter, exclude=w_key)
                if next_weapon:
                    shooter["weapon_key"] = next_weapon
                    return [f"🔄 <b>{shooter['name']}</b> переключается на {WEAPONS[next_weapon]['name']} — смена оружия заняла ход!"]
            shooter["weapon_key"] = None
            return [f"⚠️ У <b>{shooter['name']}</b> закончились боеприпасы! Он переходит в рукопашную."] + melee_turn(shooter, target, target_armor_bonus)

        set_ammo(shooter, ammo_pool_key, available_ammo - shots)
        target_prot = get_armor_protection(target["armor_key"], target_armor_bonus)
        damage_per_bullet = w["damage"] * (1.0 - target_prot)
        hits = 0
        headshots = 0
        total_dmg = 0
        for _ in range(shots):
            if random.random() < w["accuracy"]:
                if random.random() < 0.15:
                    headshots += 1
                    total_dmg += damage_per_bullet * 1.5
                else:
                    hits += 1
                    total_dmg += damage_per_bullet
        total_dmg = int(round(total_dmg))
        target["hp"] = max(0, target["hp"] - total_dmg)
        weapon_icon = "🔱" if w["ammo_type"] == "harpoon" else ("🏹" if w["ammo_type"] == "arrows" else "🔫")
        res_text = f"{weapon_icon} <b>{shooter['name']}</b> ({w['name']}): "
        if hits == 0 and headshots == 0:
            res_text += "все выстрелы прошли мимо!"
        else:
            hit_desc = []
            if hits > 0: hit_desc.append(f"{hits} попад.")
            if headshots > 0: hit_desc.append(f"💥 {headshots} попаданий в голову")
            res_text += f"{', '.join(hit_desc)} (-{total_dmg} HP). У {target['name']} осталось <b>{target['hp']} HP</b>."
        action_log = [res_text]
        if target["hp"] > 0:
            action_log.extend(try_heal(target))
        return action_log

    # Цикл боя: макс 16 ходов
    turn_num = 1
    current_turn = first_attacker
    
    while p1["hp"] > 0 and p2["hp"] > 0 and turn_num <= 16:
        if current_turn == "attacker":
            lines = fire_turn(p1, p2, p2_armor_bonus)
            log.extend(lines)
            current_turn = "defender"
        else:
            lines = fire_turn(p2, p1, 0.0)
            log.extend(lines)
            current_turn = "attacker"
        turn_num += 1

    if p1["hp"] > 0 and p2["hp"] <= 0:
        winner = "attacker"
    elif p2["hp"] > 0 and p1["hp"] <= 0:
        winner = "defender"
    else:
        # Если оба выжили после 16 ходов, побеждает тот, у кого больше HP
        winner = "attacker" if p1["hp"] >= p2["hp"] else "defender"
        log.append(f"⏱ <b>Бойцы выдохлись в затяжной схватке!</b> По очкам здоровья победил <b>{p1['name'] if winner == 'attacker' else p2['name']}</b>!")

    return {
        "winner": winner,
        "log": log,
        "attacker_final": p1,
        "defender_final": p2
    }

def calculate_farm_loot(seconds_elapsed, pickaxe_key=None):
    """
    Расчёт добычи динамического фарма в зависимости от проведённого времени (до 3600 сек).
    pickaxe_key:
      - 'pickaxe' (Железная кирка): удваивает добычу (+100%, mult=2.0)
      - 'pickaxe_stone' (Каменная кирка): увеличивает добычу на +50% (mult=1.5)
      - None (булыжник): базовая добыча (mult=1.0)
    """
    secs = max(0, min(3600, int(seconds_elapsed)))
    if secs < 10:
        return {}
    
    mult = 1.0
    if pickaxe_key == "pickaxe":
        mult = 2.0
    elif pickaxe_key == "pickaxe_stone":
        mult = 1.5

    mins = secs / 60.0
    loot = {
        "wood": int(round(mins * random.randint(110, 140) * mult)),
        "stone": int(round(mins * random.randint(80, 110) * mult)),
        "ore_metal": int(round(mins * random.randint(35, 55) * mult)),
        "ore_sulfur": int(round(mins * random.randint(60, 95) * mult)),
    }
    # МВК руда: с железной киркой каждые 2 мин, с каменной каждые 2.5 мин, голым раз в 3.5 мин
    hqm_interval = 2 if mult >= 2.0 else (2.5 if mult > 1.0 else 3.5)
    hqm = int(mins // hqm_interval)
    if hqm > 0:
        loot["ore_hqm"] = hqm
    return {k: v for k, v in loot.items() if v > 0}

def roll_excursion_loot(excursion_type, card_used=None, has_knife=False):
    """
    Генерация лута по диздоку v1.0
    has_knife: наличие Ножа для бочек на Дороге повышает лут с бочек (Костяной +50%, Боевой +80%) и шанс компонентов/карт.
    """
    loot = {}
    if excursion_type == "road":
        if has_knife:
            is_bone = (has_knife == "knife_bone")
            if is_bone:
                loot["scrap"] = random.randint(22, 42)
                loot["cloth"] = random.randint(15, 35)
                loot["fuel"] = random.randint(8, 20)
                if random.random() < 0.45:
                    loot["pipe"] = 1
                if random.random() < 0.28:
                    loot["keycard_green"] = 1
                if random.random() < 0.20:
                    loot["roadsign"] = 1
            else:
                # Боевой нож (или True)
                loot["scrap"] = random.randint(30, 55)
                loot["cloth"] = random.randint(20, 45)
                loot["fuel"] = random.randint(12, 28)
                if random.random() < 0.60:
                    loot["pipe"] = random.randint(1, 2)
                if random.random() < 0.35:
                    loot["keycard_green"] = 1
                if random.random() < 0.30:
                    loot["roadsign"] = 1
        else:
            loot["scrap"] = random.randint(15, 30)
            loot["cloth"] = random.randint(10, 25)
            loot["fuel"] = random.randint(5, 15)
            if random.random() < 0.35:
                loot["pipe"] = 1
            if random.random() < 0.20:
                loot["keycard_green"] = 1
            if random.random() < 0.15:
                loot["roadsign"] = 1
            
    elif excursion_type == "farm":
        return calculate_farm_loot(3600)
        
    elif excursion_type == "radtown":
        loot["scrap"] = random.randint(60, 120)
        loot["pipe"] = random.randint(1, 3)
        loot["hqm"] = random.randint(5, 15)
        
        # Если использована карточка:
        if card_used == "keycard_green":
            loot["scrap"] += random.randint(30, 50)
            loot["pipe"] = loot.get("pipe", 0) + 1
            loot["roadsign"] = random.randint(1, 2)
            loot["keycard_blue"] = 1  # Гарантированная синяя карта
            
        elif card_used == "keycard_blue":
            loot["scrap"] += random.randint(60, 100)
            loot["keycard_red"] = 1   # Гарантированная красная карта
            # Дроп среднего оружия
            if random.random() < 0.50:
                loot["body_semi"] = 1
            if random.random() < 0.50:
                loot["body_smg"] = 1
            if "body_semi" not in loot and "body_smg" not in loot:
                loot["body_semi"] = 1
            # Редкий уникальный дроп: Подводный сет (акваланг) в Синей комнате
            if random.random() < 0.25:
                loot["diving_suit"] = 1

        elif card_used == "keycard_red":
            loot["scrap"] += random.randint(100, 180)
            loot["hqm"] += random.randint(15, 30)
            # Эксклюзивный топ-дроп: Корпус винтовки АК-47
            if random.random() < 0.40:
                loot["body_rifle"] = 1
            # Шанс на топ взрывчатку
            if random.random() < 0.10:
                loot["c4"] = 1
            elif random.random() < 0.15:
                loot["rocket"] = 1
            # Редкий уникальный дроп: Большая печь (только на красной карте)
            if random.random() < 0.25:
                loot["large_furnace"] = 1

    elif excursion_type == "water":
        # Добыча со дна океана: лут как на Дороге, но топлива от 100 до 150 ед.!
        loot = roll_excursion_loot("road", None, has_knife=has_knife)
        if has_knife:
            is_bone = (has_knife == "knife_bone")
            if is_bone:
                loot["fuel"] = random.randint(100, 135)
            else:
                loot["fuel"] = random.randint(115, 150)
        else:
            loot["fuel"] = random.randint(100, 130)
                
    return loot

def roll_airdrop_loot():
    """
    Генерация лута Аирдропа
    """
    loot = {
        "scrap": random.randint(150, 300),
        "ammo_pistol": random.randint(20, 40),
        "ammo_556": random.randint(20, 40)
    }
    
    # Оружие (СМГ или Полуавтомат)
    loot["weapon"] = "smg" if random.random() < 0.50 else "semi_rifle"
    
    # Броня (Знаки или МВК)
    loot["armor"] = "armor_roadsign" if random.random() < 0.70 else "armor_metal"
    
    # 20% шанс на элитную взрывчатку
    if random.random() < 0.20:
        loot["explosive"] = "c4" if random.random() < 0.50 else "rocket"
        
    return loot

BASE_TIER_POINTS = {
    "wood": 50,
    "stone": 150,
    "metal": 350,
    "hqm": 750
}

WORKBENCH_POINTS = {
    0: 0,
    1: 100,
    2: 250,
    3: 500
}

def calculate_player_score(p, scrap_count=0):
    """
    Расчёт суммарного рейтинга доминирования (PTS) на острове Rust:
    • PvP Убийства: +100 PTS за фраг
    • Успешные рейды баз: +250 PTS за рейд
    • Сбитый патрульный вертолёт (🚁): +300 PTS за сбитие
    • Захваченные Аирдропы: +150 PTS за ящик
    • Тир базы: Дерево (+50), Камень (+150), Металл (+350), МВК (+750)
    • Верстак: Т0 (0), Т1 (+100), Т2 (+250), Т3 (+500)
    • Скрап в сундуке: +1 PTS за каждые 2 скрапа
    """
    if hasattr(p, "keys"):
        p_dict = dict(p)
    else:
        p_dict = p or {}
        
    score = 0
    pvp_kills = p_dict.get("pvp_kills", 0) or 0
    raids_won = p_dict.get("raids_won", 0) or 0
    helis_downed = p_dict.get("helis_downed", 0) or 0
    airdrops_won = p_dict.get("airdrops_won", 0) or 0
    base_tier = p_dict.get("base_tier", "wood")
    wb_lvl = p_dict.get("workbench_level", 0) or 0
    
    score += pvp_kills * 100
    score += raids_won * 250
    score += helis_downed * 300
    score += airdrops_won * 150
    score += BASE_TIER_POINTS.get(base_tier, 50)
    score += WORKBENCH_POINTS.get(wb_lvl, 0)
    score += (scrap_count // 2)
    return score


