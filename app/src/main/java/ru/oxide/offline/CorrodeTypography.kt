package ru.oxide.offline

/**
 * One shared scale for every CORRODE text element.
 *
 * Existing layouts keep their hierarchy; old one-off sizes are mapped to
 * the nearest supported step while call sites are migrated to named sizes.
 */
internal object CorrodeTypography {
    object Size {
        const val MICRO = 8f
        const val COMPACT = 10f
        const val BODY = 12f
        const val REPORT = 13f
        const val EMPHASIS = 15f
        const val TITLE = 18f
        const val DISPLAY = 24f
        const val HERO = 32f

        private val scale = floatArrayOf(
            MICRO, COMPACT, BODY, REPORT, EMPHASIS, TITLE, DISPLAY, HERO
        )

        fun normalize(value: Float): Float =
            scale.minByOrNull { kotlin.math.abs(it - value) } ?: BODY
    }
}
