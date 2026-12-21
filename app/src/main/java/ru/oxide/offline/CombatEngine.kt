package ru.oxide.offline

import kotlin.math.roundToInt
import kotlin.random.Random

data class Combatant(
    val name: String,
    var hp: Int,
    var weapon: String? = null,
    var arrows: Int = 0,
    var bandages: Int = 0,
    var syringes: Int = 0,
    val armorKey: String = "naked",
    var firearmAmmo: Int = 0
)

data class CombatResult(
    val winner: String,
    val log: List<String>,
    val playerFinal: Combatant,
    val opponentFinal: Combatant
)

data class FarmerSearchResult(
    val attempted: Boolean,
    val message: String,
    val log: List<String>,
    val loot: Map<String, Int>,
    val battleStarted: Boolean,
    val lootGained: Map<String, Int> = emptyMap(),
    val lootLost: Map<String, Int> = emptyMap()
)

object CombatEngine {
    private val weaponDamage = mapOf(
        "bow" to 25,
        "revolver" to 29,
        "smg" to 31,
        "ak47" to 38,
        "semi_rifle" to 42
    )

    private fun ammoKey(weapon: String): String = when (weapon) {
        "bow" -> "arrow"
        "revolver" -> "ammo_pistol"
        else -> "ammo_556"
    }

    fun selectBestWeapon(inventory: Map<String, Int>): String? =
        weaponDamage.keys
            .filter { (inventory[it] ?: 0) > 0 && (inventory[ammoKey(it)] ?: 0) > 0 }
            .maxByOrNull { weaponDamage[it] ?: 0 }

    fun resolve(playerInput: Combatant, opponentInput: Combatant, context: String): CombatResult {
        val player = playerInput.copy()
        val opponent = opponentInput.copy()
        val log = mutableListOf<String>()
        val initiativeChance = if (context == "Дорога") 0.50 else 0.75
        val first = if (Random.nextDouble() < initiativeChance) "player" else "opponent"
        log += if (first == "player") "🎯 Ты первым заметил противника и начал бой."
            else "⚠️ Противник заметил тебя первым и перехватил инициативу."

        fun protection(key: String): Double = when (key) {
            "armor_cloth" -> 0.15
            "armor_wood" -> 0.25
            "armor_roadsign" -> 0.40
            "armor_metal" -> 0.55
            "hazmat" -> 0.30
            "diving_suit" -> 0.25
            else -> 0.0
        }.coerceAtMost(0.85)

        fun heal(target: Combatant) {
            if (target.hp >= 60) return
            if (target.syringes > 0) {
                target.syringes--
                val before = target.hp
                target.hp = (target.hp + 35).coerceAtMost(100)
                log += "💉 ${target.name} использовал медшприц: +${target.hp - before} HP (теперь ${target.hp})."
            } else if (target.bandages > 0) {
                target.bandages--
                val before = target.hp
                target.hp = (target.hp + 15).coerceAtMost(100)
                log += "🩹 ${target.name} использовал бинт: +${target.hp - before} HP (теперь ${target.hp})."
            }
        }

        fun targetAddress(target: Combatant): String = if (target.name == "Ты") "тебя" else target.name

        fun melee(attacker: Combatant, target: Combatant) {
            if (Random.nextDouble() > 0.75) {
                log += "💨 ${attacker.name} промахнулся кулаком. У ${targetAddress(target)} осталось ${target.hp} HP."
                return
            }
            val base = Random.nextInt(12, 19)
            val critical = Random.nextDouble() < 0.20
            val raw = if (critical) base * 1.5 else base.toDouble()
            val damage = (raw * (1.0 - protection(target.armorKey))).roundToInt().coerceAtLeast(1)
            target.hp = (target.hp - damage).coerceAtLeast(0)
            log += if (critical) "💥 ${attacker.name} нанёс критический удар кулаком: -$damage HP. У ${targetAddress(target)} осталось ${target.hp} HP."
                else "👊 ${attacker.name} попал кулаком: -$damage HP. У ${targetAddress(target)} осталось ${target.hp} HP."
            if (target.hp > 0) heal(target)
        }

        fun attack(attacker: Combatant, target: Combatant) {
            val weapon = attacker.weapon
            if (weapon == null) {
                melee(attacker, target)
                return
            }
            if (weapon == "bow") {
                if (attacker.arrows <= 0) {
                    attacker.weapon = null
                    log += "⚠️ У ${attacker.name} закончились стрелы. Дальше он сражается кулаками."
                    melee(attacker, target)
                    return
                }
                attacker.arrows--
            } else {
                if (attacker.firearmAmmo <= 0) {
                    attacker.weapon = null
                    log += "⚠️ У ${attacker.name} закончились патроны. Дальше он сражается кулаками."
                    melee(attacker, target)
                    return
                }
                attacker.firearmAmmo--
            }
            val accuracy = when (weapon) {
                "bow" -> 0.65
                "revolver" -> 0.62
                "smg" -> 0.70
                "ak47" -> 0.74
                "semi_rifle" -> 0.72
                else -> 0.55
            }
            val weaponName = when (weapon) {
                "bow" -> "из охотничьего лука"
                "revolver" -> "из револьвера"
                "smg" -> "из СМГ"
                "ak47" -> "из АК-47"
                "semi_rifle" -> "из ПЭшки"
                else -> "из оружия"
            }
            if (Random.nextDouble() >= accuracy) {
                log += "💨 ${attacker.name} выстрелил $weaponName, но промахнулся. У ${targetAddress(target)} осталось ${target.hp} HP."
                return
            }
            val headshot = Random.nextDouble() < (if (weapon == "bow") 0.15 else 0.10)
            val baseDamage = weaponDamage[weapon] ?: 15
            val damage = (baseDamage.toDouble() * (if (headshot) 1.5 else 1.0) *
                (1.0 - protection(target.armorKey))).roundToInt().coerceAtLeast(1)
            target.hp = (target.hp - damage).coerceAtLeast(0)
            log += if (weapon == "bow") {
                if (headshot) "🏹 ${attacker.name} попал из лука в голову: -$damage HP. У ${targetAddress(target)} осталось ${target.hp} HP."
                else "🏹 ${attacker.name} попал из лука: -$damage HP. У ${targetAddress(target)} осталось ${target.hp} HP."
            } else if (headshot) {
                "🎯 ${attacker.name} попал $weaponName в голову: -$damage HP. У ${targetAddress(target)} осталось ${target.hp} HP."
            } else {
                "🔫 ${attacker.name} попал $weaponName: -$damage HP. У ${targetAddress(target)} осталось ${target.hp} HP."
            }
            if (target.hp > 0) heal(target)
        }

        var turn = first
        for (number in 1..16) {
            if (player.hp <= 0 || opponent.hp <= 0) break
            log += "— Ход $number —"
            if (turn == "player") {
                attack(player, opponent)
                turn = "opponent"
            } else {
                attack(opponent, player)
                turn = "player"
            }
        }
        val winner = when {
            player.hp > 0 && opponent.hp <= 0 -> "player"
            opponent.hp > 0 && player.hp <= 0 -> "opponent"
            player.hp >= opponent.hp -> "player"
            else -> "opponent"
        }
        if (player.hp > 0 && opponent.hp > 0) log += "⏱ После 16 ходов победитель определён по оставшемуся здоровью."
        log += if (winner == "player") "🏆 Победил игрок. Осталось ${player.hp} HP."
            else "☠️ Победил противник. У тебя осталось ${player.hp} HP."
        return CombatResult(winner, log, player, opponent)
    }
}
