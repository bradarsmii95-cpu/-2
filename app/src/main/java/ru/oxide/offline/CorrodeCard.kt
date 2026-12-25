package ru.oxide.offline

import android.content.Context
import android.graphics.drawable.Drawable
import android.view.Gravity
import android.widget.LinearLayout

/**
 * Shared CORRODE card shell.
 *
 * The screen still chooses each role's geometry and content; this class only
 * centralizes the common container setup so role-specific layouts stay flexible.
 */
internal class CorrodeCard(
    context: Context,
    surface: Drawable,
    horizontalPadding: Int,
    topPadding: Int,
    bottomPadding: Int = topPadding
) : LinearLayout(context) {
    init {
        orientation = VERTICAL
        gravity = Gravity.CENTER
        setPadding(horizontalPadding, topPadding, horizontalPadding, bottomPadding)
        background = surface
    }
}
