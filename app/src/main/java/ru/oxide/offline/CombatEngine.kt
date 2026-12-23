package ru.oxide.offline

import kotlin.math.roundToInt
import kotlin.random.Random

/**
 * Боевой участник владеет только рюкзаком. Оружие, броня, боезапас и медицина
 * не дублируются в отдельных полях и выбираются из backpack перед действием.
 */
data class Combatant(
    val name: String,
    var hp: Int,
    val backpack: MutableMap<String, Int>,
    var context: String = "",
    var activeWeapon: String? = null
) {
    fun snapshot(): Combatant = copy(backpack = backpack.toMutableMap())
}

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
    /**
     * Форма участника после предлога «у» для всех строк боевого отчёта.
     * Для известных игровых имён задаём точные формы, остальные простые
     * имена склоняем по типовым окончаниям русского родительного падежа.
     */
    private fun nameAfterU(name: String): String {
        val exact = mapOf(
            "Ты" to "тебя",
            "Боец" to "бойца",
            "Игрок" to "игрока",
            "Противник" to "противника",
            "Бот" to "бота",
            "Фармила с луком" to "фармилы с луком",
            "Фармила без оружия" to "фармилы без оружия",
            "Путник с луком" to "путника с луком",
            "Путник без оружия" to "путника без оружия"
        )
        exact[name]?.let { return it }

        val lower = name.lowercase()
        val declined = when {
            lower.endsWith("а") -> lower.dropLast(1) + "ы"
            lower.endsWith("я") -> lower.dropLast(1) + "и"
            lower.endsWith("ь") -> lower.dropLast(1) + "я"
            lower.endsWith("о") -> lower.dropLast(1) + "а"
            lower.endsWith("е") -> lower.dropLast(1) + "я"
            else -> lower + "а"
        }
        return if (name.firstOrNull()?.isUpperCase() == true) {
            declined.replaceFirstChar { it.uppercase() }
        } else declined
    }

    private fun amount(fighter: Combatant, item: String): Int =
        (fighter.backpack[item] ?: 0).coerceAtLeast(0)

    private fun spend(fighter: Combatant, item: String, count: Int = 1) {
        val left = (amount(fighter, item) - count).coerceAtLeast(0)
        if (left == 0) fighter.backpack.remove(item) else fighter.backpack[item] = left
    }

    private fun armorKey(fighter: Combatant): String = BackpackCatalog.bestArmor(
        fighter.backpack,
        radiation = fighter.context == "radtown",
        water = fighter.context == "water"
    )

    fun selectBestWeapon(inventory: Map<String, Int>, waterOnly: Boolean = false): String? =
        BackpackCatalog.bestWeapon(inventory, waterOnly)

    fun resolve(playerInput: Combatant, opponentInput: Combatant, context: String): CombatResult {
        val player = playerInput.snapshot()
        val opponent = opponentInput.snapshot()
        val combatContext = when {
            context.contains("подвод", ignoreCase = true) || context.contains("water", ignoreCase = true) -> "water"
            context.contains("РТ", ignoreCase = true) || context.contains("radtown", ignoreCase = true) -> "radtown"
            else -> ""
        }
        player.context = combatContext
        opponent.context = combatContext
        val log = mutableListOf<String>()
        val initiativeChance = if (context == "Дорога") 0.50 else 0.75
        var turn = if (Random.nextDouble() < initiativeChance) "player" else "opponent"
        log += if (turn == "player") "• Ты первым заметил противника и начал бой."
            else "• Противник заметил тебя первым и начал бой."

        fun protection(target: Combatant): Double =
            (BackpackCatalog.armor[armorKey(target)]?.protection ?: 0.0).coerceAtMost(.85)

        fun heal(target: Combatant) {
            if (target.hp >= 60) return
            val medicine = when {
                amount(target, "syringe") > 0 -> "syringe"
                amount(target, "bandage") > 0 -> "bandage"
                else -> null
            } ?: return
            spend(target, medicine)
            val restore = if (medicine == "syringe") 35 else 15
            val before = target.hp
            target.hp = (target.hp + restore).coerceAtMost(100)
            val label = if (medicine == "syringe") "Медшприц" else "Бинт"
            log += "$label: ${target.name} восстановил ${target.hp - before} HP (теперь ${target.hp})."
        }

        fun melee(attacker: Combatant, target: Combatant) {
            if (Random.nextDouble() > .75) {
                log += "Промах — хуй пойми куда целился! У ${nameAfterU(target.name)} осталось ${target.hp} HP."
                return
            }
            val base = Random.nextInt(12, 19)
            val critical = Random.nextDouble() < .20
            val raw = if (critical) base * 1.5 else base.toDouble()
            val damage = (raw * (1.0 - protection(target))).roundToInt().coerceAtLeast(1)
            target.hp = (target.hp - damage).coerceAtLeast(0)
            log += if (critical) "${attacker.name}: дал голову кулаком! (-$damage HP). У ${nameAfterU(target.name)} осталось ${target.hp} HP."
                else "${attacker.name}: ударил кулаком. (-$damage HP). У ${nameAfterU(target.name)} осталось ${target.hp} HP."
            if (target.hp > 0) heal(target)
        }

        fun attack(attacker: Combatant, target: Combatant) {
            var weapon = attacker.activeWeapon
            if (weapon == null) {
                weapon = BackpackCatalog.bestWeapon(
                    attacker.backpack,
                    waterOnly = attacker.context == "water"
                )
                attacker.activeWeapon = weapon
            }
            if (weapon != null) {
                val currentSpec = BackpackCatalog.weapons[weapon]
                if (currentSpec == null || amount(attacker, weapon) <= 0 || amount(attacker, currentSpec.ammo) <= 0) {
                    val nextWeapon = BackpackCatalog.bestWeapon(
                        attacker.backpack,
                        waterOnly = attacker.context == "water",
                        exclude = weapon
                    )
                    if (nextWeapon != null) {
                        attacker.activeWeapon = nextWeapon
                        log += "${attacker.name}: переключился на $nextWeapon. Смена оружия заняла ход."
                        return
                    }
                    attacker.activeWeapon = null
                    log += "У ${attacker.name} закончился боезапас. Дальше — кулаки."
                    melee(attacker, target)
                    return
                }
            }
            if (weapon == null) {
                melee(attacker, target)
                return
            }
            val spec = BackpackCatalog.weapons.getValue(weapon)
            val shots = minOf(spec.shotsPerRound, amount(attacker, spec.ammo))
            if (shots <= 0) {
                attacker.activeWeapon = null
                melee(attacker, target)
                return
            }
            spend(attacker, spec.ammo, shots)
            val weaponName = when (weapon) {
                "bow" -> "из охотничьего лука"
                "revolver" -> "из револьвера"
                "semi_rifle" -> "из ПЭшки"
                "smg" -> "из СМГ"
                "ak47" -> "из АК-47"
                "harpoon" -> "из гарпуна"
                else -> "из оружия"
            }
            var hits = 0
            var headshots = 0
            var damageTotal = 0
            repeat(shots) {
                if (Random.nextDouble() < spec.accuracy) {
                    val headshot = Random.nextDouble() < if (weapon == "bow" || weapon == "harpoon") .15 else .10
                    val raw = spec.damage * if (headshot) 1.5 else 1.0
                    damageTotal += (raw * (1.0 - protection(target))).roundToInt().coerceAtLeast(1)
                    if (headshot) headshots++ else hits++
                }
            }
            target.hp = (target.hp - damageTotal).coerceAtLeast(0)
            log += if (hits == 0 && headshots == 0) {
                "Промах — хуй пойми куда целился! У ${nameAfterU(target.name)} осталось ${target.hp} HP."
            } else {
                val hitText = buildList {
                    if (hits > 0) add("дал $hits ${if (hits == 1) "хит" else "хита"}")
                    if (headshots > 0) add("дал голову ${if (headshots > 1) "($headshots раза)" else ""}".trim())
                }.joinToString(" и ")
                "${attacker.name} $weaponName: $hitText (-$damageTotal HP). У ${nameAfterU(target.name)} осталось ${target.hp} HP."
            }
            if (target.hp > 0) heal(target)
        }

        for (number in 1..16) {
            if (player.hp <= 0 || opponent.hp <= 0) break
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
        if (player.hp > 0 && opponent.hp > 0) log += "Бой затянулся. Победитель определён по оставшемуся здоровью."
        log += if (winner == "player") "Ты победил. Осталось ${player.hp} HP."
            else "Ты проиграл. Осталось ${player.hp} HP."
        return CombatResult(winner, log, player, opponent)
    }
}
