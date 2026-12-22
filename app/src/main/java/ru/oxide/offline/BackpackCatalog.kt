package ru.oxide.offline

/**
 * Единственный реестр переносимых предметов Android-игры.
 * Экипировка и расходники вычисляются непосредственно из содержимого рюкзака.
 */
internal object BackpackCatalog {
    data class Weapon(
        val ammo: String,
        val damage: Int,
        val accuracy: Double,
        val shotsPerRound: Int = 1
    )
    data class Armor(val protection: Double, val radiation: Boolean = false, val water: Boolean = false)
    data class Tool(val type: String, val multiplier: Double, val tier: Int)

    val weapons = mapOf(
        "bow" to Weapon("arrow", 25, .65),
        "revolver" to Weapon("ammo_pistol", 28, .70, 2),
        "semi_rifle" to Weapon("ammo_pistol", 38, .75, 2),
        "smg" to Weapon("ammo_pistol", 30, .60, 4),
        "ak47" to Weapon("ammo_556", 50, .70, 3),
        "harpoon" to Weapon("ammo_harpoon", 35, .70)
    )
    val armor = mapOf(
        "armor_cloth" to Armor(.15),
        "armor_wood" to Armor(.25),
        "hazmat" to Armor(.30, radiation = true),
        "armor_roadsign" to Armor(.40),
        "armor_metal" to Armor(.55),
        "diving_tank" to Armor(.25, water = true),
        "diving_suit" to Armor(.25, water = true)
    )
    val tools = mapOf(
        "pickaxe_stone" to Tool("pickaxe", 1.5, 0),
        "pickaxe" to Tool("pickaxe", 2.0, 2),
        "knife_bone" to Tool("knife", 1.5, 0),
        "knife" to Tool("knife", 1.8, 2)
    )

    fun itemClass(id: String): String = when {
        id in weapons -> "weapon"
        id in armor -> "armor"
        id in tools -> "tool"
        id == "bandage" || id == "syringe" -> "medicine"
        id.startsWith("ammo_") || id == "arrow" -> "ammo"
        id in setOf("molotov", "satchel", "rocket", "c4") -> "explosive"
        id.startsWith("keycard_") -> "keycard"
        id in setOf("windmill", "battery", "turret", "large_furnace") -> "base_component"
        else -> "resource"
    }

    fun bestWeapon(items: Map<String, Int>, waterOnly: Boolean = false, exclude: String? = null): String? =
        weapons.entries.asSequence()
            .filter { (id, w) -> id != exclude && (items[id] ?: 0) > 0 && (items[w.ammo] ?: 0) > 0 }
            .filter { !waterOnly || it.key == "harpoon" }
            .maxWithOrNull(compareBy<Map.Entry<String, Weapon>> { it.value.damage }
                .thenBy { it.value.accuracy }.thenBy { it.value.shotsPerRound })?.key

    fun bestArmor(items: Map<String, Int>, radiation: Boolean = false, water: Boolean = false): String {
        if (radiation) return if ((items["hazmat"] ?: 0) > 0) "hazmat" else "naked"
        if (water) return when {
            (items["diving_tank"] ?: 0) > 0 -> "diving_tank"
            (items["diving_suit"] ?: 0) > 0 -> "diving_suit"
            else -> "naked"
        }
        return armor.keys.filter { (items[it] ?: 0) > 0 }
            .maxByOrNull { armor[it]?.protection ?: 0.0 } ?: "naked"
    }

    fun bestTool(items: Map<String, Int>, type: String): String? =
        tools.entries.filter { it.value.type == type && (items[it.key] ?: 0) > 0 }
            .maxWithOrNull(compareBy<Map.Entry<String, Tool>> { it.value.multiplier }.thenBy { it.value.tier })?.key
}
