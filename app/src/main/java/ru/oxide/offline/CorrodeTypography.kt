package ru.oxide.offline

import android.graphics.Typeface
import android.widget.TextView
import androidx.core.widget.TextViewCompat

/**
 * Central typography rules for CORRODE.
 *
 * Legacy size arguments remain supported by MainActivity's existing helper API.
 * New code should choose a semantic role and let this class own its font family,
 * default size, color and optional geometry-aware size fitting.
 */
internal object CorrodeTypography {

    /** Shared CORRODE text scale. Keep geometry-specific roles, not arbitrary one-off sizes. */
    object Size {
        const val MICRO = 8f
        const val COMPACT = 10f
        const val BODY = 12f
        const val REPORT = 13f
        const val EMPHASIS = 15f
        const val TITLE = 18f
        const val DISPLAY = 24f
        const val HERO = 32f

        private val scale = floatArrayOf(MICRO, COMPACT, BODY, REPORT, EMPHASIS, TITLE, DISPLAY, HERO)

        fun normalize(value: Float): Float = scale.minByOrNull { kotlin.math.abs(it - value) } ?: BODY
    }

    enum class Role {
        PRIMARY,
        DESCRIPTION,
        TECHNICAL,
        BUTTON
    }

    data class Style(
        val typeface: Typeface,
        val sizeSp: Float,
        val minSizeSp: Float,
        val maxSizeSp: Float,
        val color: Int,
        val bold: Boolean = false
    )

    private data class Rule(
        val sizeSp: Float,
        val minSizeSp: Float,
        val maxSizeSp: Float,
        val color: Int,
        val family: Family
    )

    private enum class Family { PRIMARY, DESCRIPTION, TECHNICAL }

    private val PRIMARY_COLOR = 0xFFEAF0F2.toInt()
    private val DESCRIPTION_COLOR = 0xFFB8C6CB.toInt()
    private val TECHNICAL_COLOR = 0xFFD1DADD.toInt()
    private val BUTTON_COLOR = 0xFFFFFFFF.toInt()

    // Semantic defaults are centralized here. Explicit legacy sizes can still
    // be supplied during gradual migration and are not silently discarded.
    private val rules = mapOf(
        Role.PRIMARY to Rule(15f, 10f, 24f, PRIMARY_COLOR, Family.PRIMARY),
        Role.DESCRIPTION to Rule(12f, 8f, 18f, DESCRIPTION_COLOR, Family.DESCRIPTION),
        Role.TECHNICAL to Rule(13f, 9f, 18f, TECHNICAL_COLOR, Family.TECHNICAL),
        Role.BUTTON to Rule(13f, 10f, 18f, BUTTON_COLOR, Family.PRIMARY)
    )

    fun style(
        role: Role,
        primary: Typeface,
        description: Typeface,
        technical: Typeface,
        sizeOverrideSp: Float? = null,
        colorOverride: Int? = null,
        bold: Boolean = false
    ): Style {
        val rule = rules.getValue(role)
        val family = when (rule.family) {
            Family.PRIMARY -> primary
            Family.DESCRIPTION -> description
            Family.TECHNICAL -> technical
        }
        return Style(
            typeface = Typeface.create(family, if (bold) Typeface.BOLD else Typeface.NORMAL),
            sizeSp = Size.normalize(sizeOverrideSp ?: rule.sizeSp),
            minSizeSp = rule.minSizeSp,
            maxSizeSp = rule.maxSizeSp,
            color = colorOverride ?: rule.color,
            bold = bold
        )
    }

    fun apply(
        view: TextView,
        style: Style,
        fitAvailableGeometry: Boolean = false
    ) {
        view.setTextColor(style.color)
        view.typeface = style.typeface
        view.setTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, style.sizeSp)

        if (fitAvailableGeometry) {
            // AndroidX supports autosizing below API 26, including CORRODE's
            // minSdk 23. The view's measured bounds determine the final size.
            TextViewCompat.setAutoSizeTextTypeUniformWithConfiguration(
                view,
                style.minSizeSp.toInt(),
                style.maxSizeSp.toInt(),
                1,
                android.util.TypedValue.COMPLEX_UNIT_SP
            )
        } else {
            TextViewCompat.setAutoSizeTextTypeWithDefaults(
                view,
                TextViewCompat.AUTO_SIZE_TEXT_TYPE_NONE
            )
        }
    }
}
