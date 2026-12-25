package ru.oxide.offline

import android.content.Context
import android.graphics.drawable.Drawable
import android.widget.FrameLayout

/**
 * Shared CORRODE frame-based card shell for artwork and overlay compositions.
 * Square sizing is optional and remains a profile decision.
 */
internal class CorrodeCardFrame(
    context: Context,
    surface: Drawable,
    private val square: Boolean = false
) : FrameLayout(context) {
    init {
        background = surface
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        if (square) {
            val width = MeasureSpec.getSize(widthMeasureSpec)
            super.onMeasure(widthMeasureSpec, MeasureSpec.makeMeasureSpec(width, MeasureSpec.EXACTLY))
        } else {
            super.onMeasure(widthMeasureSpec, heightMeasureSpec)
        }
    }
}
