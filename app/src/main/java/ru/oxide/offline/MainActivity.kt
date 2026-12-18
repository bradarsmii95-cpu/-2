package ru.oxide.offline

import android.app.Activity
import android.os.Bundle
import android.graphics.Typeface
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

class MainActivity : Activity() {
    private lateinit var store: GameStore
    private lateinit var content: LinearLayout
    private lateinit var status: TextView
    private var page = "island"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = GameStore(this)
        render()
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun label(text: String, size: Float = 16f, bold: Boolean = false): TextView =
        TextView(this).apply {
            this.text = text; textSize = size; setTextColor(0xFFECEFF1.toInt())
            if (bold) setTypeface(null, Typeface.BOLD)
            setPadding(dp(4), dp(8), dp(4), dp(8))
        }

    private fun button(text: String, action: () -> Unit): Button =
        Button(this).apply {
            this.text = text; isAllCaps = false
            setOnClickListener { action() }
        }

    private fun render() {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(0xFF182127.toInt())
            setPadding(dp(14), dp(12), dp(14), dp(12))
        }
        root.addView(label("ОСТРОВ: ВЫЖИВАНИЕ", 23f, true))
        root.addView(label("Офлайн-версия · 0.1.0", 12f))
        status = label("", 14f, true)
        root.addView(status)
        val nav = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        nav.addView(button("Остров") { page = "island"; render() }, LinearLayout.LayoutParams(0, -2, 1f))
        nav.addView(button("Рюкзак") { page = "bag"; render() }, LinearLayout.LayoutParams(0, -2, 1f))
        nav.addView(button("Крафт") { page = "craft"; render() }, LinearLayout.LayoutParams(0, -2, 1f))
        nav.addView(button("База") { page = "base"; render() }, LinearLayout.LayoutParams(0, -2, 1f))
        root.addView(nav)
        val scroll = ScrollView(this)
        content = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        scroll.addView(content)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        setContentView(root)
        refreshStatus()
        when (page) {
            "bag" -> showBag()
            "craft" -> showCraft()
            "base" -> showBase()
            else -> showIsland()
        }
    }

    private fun refreshStatus() {
        status.text = "❤ ${store.hp()} / 100     🏠 ${baseName(store.baseLevel())}"
    }

    private fun heading(text: String) { content.addView(label(text, 20f, true)) }
    private fun note(text: String) { content.addView(label(text, 14f)) }
    private fun action(text: String, callback: () -> Unit) { content.addView(button(text, callback)) }

    private fun showIsland() {
        heading("Берег")
        note("Ты начинаешь один на незнакомом острове. Собирай ресурсы, готовь снаряжение и укрепляй убежище. Прогресс хранится на устройстве.")
        heading("Добыча ресурсов")
        val started = store.farmStartedAt()
        if (started == 0L) {
            action("⛏ Начать фарм") {
                store.startFarm()
                render()
            }
            note("Фарм идёт по реальному времени. Через 10 секунд можно забрать первую добычу, максимум — за 60 минут.")
        } else {
            val elapsed = ((System.currentTimeMillis() / 1000L) - started).coerceIn(0L, 3600L)
            note("Фарм продолжается: ${elapsed / 60} мин. ${elapsed % 60} сек.")
            action("🎒 Завершить фарм и забрать добычу") {
                val loot = store.claimFarm()
                if (loot.isEmpty()) toast("Нужно провести на фарме хотя бы 10 секунд")
                else toast("Добыча получена: " + loot.entries.joinToString { "${it.key}: ${it.value}" })
                render()
            }
        }
        action("🎒 Открыть рюкзак") { page = "bag"; render() }
        note("Это базовый игровой каркас. Следом подключим настоящие таблицы предметов, рецепты и графику из архивов проекта.")
    }

    private fun showBag() {
        heading("Рюкзак")
        val names = mapOf("wood" to "Дерево", "stone" to "Камень", "cloth" to "Ткань", "scrap" to "Скрап", "sulfur" to "Сера", "metal" to "Металл", "hqm" to "МВК", "fuel" to "Топливо", "food" to "Еда", "bandage" to "Бинты", "pickaxe_stone" to "Каменная кирка", "ore_metal" to "Металлическая руда", "ore_sulfur" to "Серная руда", "ore_hqm" to "МВК-руда")
        store.inventory().forEach { (id, count) -> note("${names[id] ?: id}: $count") }
        if (store.inventory().isEmpty()) note("Рюкзак пуст.")
    }

    private fun showCraft() {
        heading("Верстак · Крафт")
        note("Рецепты первой версии")
        action("🏹 Каменная кирка — 150 дерева, 100 камня") {
            if (store.spend(mapOf("wood" to 150, "stone" to 100))) store.add("pickaxe_stone", 1)
            else toast("Не хватает ресурсов")
            render()
        }
        action("Экипировать каменную кирку (+50% к фарму)") {
            if (!store.equipStonePickaxe()) toast("Сначала изготовь каменную кирку")
            else toast("Кирка экипирована")
            render()
        }
        heading("Плавка ресурсов")
        action("🔥 Переплавить металлическую руду в металл (1:1)") {
            val count = store.smelt("ore_metal", "metal")
            if (count == 0) toast("Нет металлической руды")
            else toast("Получено металла: $count")
            render()
        }
        action("♨ Переплавить серную руду в серу (1:1)") {
            val count = store.smelt("ore_sulfur", "sulfur")
            if (count == 0) toast("Нет серной руды")
            else toast("Получено серы: $count")
            render()
        }
        action("⚙ Переплавить МВК-руду (2:1)") {
            val count = store.smelt("ore_hqm", "hqm", 2)
            if (count == 0) toast("Нужно минимум 2 МВК-руды")
            else toast("Получено МВК: $count")
            render()
        }
        action("🩹 Бинт — 10 ткани") {
            if (store.spend(mapOf("cloth" to 10))) store.add("bandage", 1)
            else toast("Не хватает ткани")
            render()
        }
        action("Использовать бинт (+15 HP)") {
            if (store.spend(mapOf("bandage" to 1))) store.heal(15) else toast("Нет бинтов")
            render()
        }
    }

    private fun showBase() {
        heading("Убежище")
        val level = store.baseLevel()
        note("Текущий уровень: ${baseName(level)}")
        when (level) {
            "wood" -> action("Улучшить до каменной базы — 1000 дерева") {
                if (store.spend(mapOf("wood" to 1000))) store.upgradeBase("stone")
                else toast("Не хватает ресурсов: нужно 1000 дерева")
                render()
            }
            "stone" -> action("Улучшить до металлической базы — 2500 камня и 500 дерева") {
                if (store.spend(mapOf("stone" to 2500, "wood" to 500))) store.upgradeBase("metal")
                else toast("Не хватает ресурсов: нужно 2500 камня и 500 дерева")
                render()
            }
            "metal" -> action("Улучшить до МВК-бункера — 2000 металла и 500 камня") {
                if (store.spend(mapOf("metal" to 2000, "stone" to 500))) store.upgradeBase("hqm")
                else toast("Не хватает ресурсов: нужно 2000 металла и 500 камня")
                render()
            }
            "hqm" -> note("Это максимальный уровень базы.")
        }
        note("Уровни и стоимость улучшений перенесены из конфигурации оригинальной игры.")
    }

    private fun baseName(level: String) = when(level) {
        "wood" -> "Деревянная"; "stone" -> "Каменная"; "metal" -> "Железная"; "hqm" -> "МВК"; else -> level
    }

    private fun toast(message: String) = android.widget.Toast.makeText(this, message, android.widget.Toast.LENGTH_SHORT).show()
}
