package ru.oxide.offline

import android.animation.Animator
import android.animation.AnimatorListenerAdapter
import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Paint
import android.view.View
import android.view.animation.LinearInterpolator
import kotlin.math.sin

/**
 * Character artwork extracted from the uploaded turnaround sheets.
 * The current pass preserves the complete profile silhouette and animates
 * breathing, weight shift and non-contact reactions without deforming the art.
 */
class HazmatRigView(context: Context, private val skin: String, private val mirrored: Boolean) : View(context) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private var character: Bitmap? = null
    private var idle: ValueAnimator? = null
    private var action: ValueAnimator? = null
    private var bob = 0f
    private var lean = 0f
    private var breath = 1f

    init {
        val id = resources.getIdentifier("hazmat_${skin}_full", "drawable", context.packageName)
        if (id != 0) character = BitmapFactory.decodeResource(resources, id)
        if (character == null) {
            val fallback = resources.getIdentifier(
                if (skin == "blue") "icon_hazmatsuit_scientist" else "icon_hazmatsuit_scientist_arctic",
                "drawable", context.packageName
            )
            if (fallback != 0) character = BitmapFactory.decodeResource(resources, fallback)
        }
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val bitmap = character ?: return
        val scale = minOf(width / 1080f, height / 1080f)
        val save = canvas.save()
        canvas.translate((width - 1080f * scale) / 2f, (height - 1080f * scale) / 2f)
        canvas.scale(scale, scale)
        if (mirrored) {
            canvas.translate(1080f, 0f)
            canvas.scale(-1f, 1f)
        }
        canvas.translate(540f, 540f + bob)
        canvas.rotate(lean)
        canvas.scale(breath, 1f)
        canvas.translate(-540f, -540f)
        canvas.drawBitmap(bitmap, 0f, 0f, paint)
        canvas.restoreToCount(save)
    }

    fun startIdle() {
        action?.cancel()
        idle?.cancel()
        idle = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 1800L
            repeatCount = ValueAnimator.INFINITE
            repeatMode = ValueAnimator.REVERSE
            interpolator = LinearInterpolator()
            addUpdateListener {
                val p = it.animatedValue as Float
                val wave = sin(p * Math.PI).toFloat()
                bob = -2.5f * wave
                lean = -0.8f * wave
                breath = 1f + 0.006f * wave
                invalidate()
            }
            start()
        }
    }

    fun stopAnimations() {
        idle?.cancel()
        action?.cancel()
        idle = null
        action = null
        reset()
    }

    private fun reset() {
        bob = 0f
        lean = 0f
        breath = 1f
        invalidate()
    }

    // Existing arena callbacks route through this method. Keep the character
    // animation non-contact: both figures return to their neutral idle pose.
    fun playPunch(target: HazmatRigView, miss: Boolean, critical: Boolean) {
        startIdle()
        target.startIdle()
    }

    fun playHeal() {
        idle?.cancel()
        action?.cancel()
        action = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 520L
            addUpdateListener {
                val p = it.animatedValue as Float
                val wave = sin(p * Math.PI).toFloat()
                lean = -3f * wave
                bob = -2f * wave
                invalidate()
            }
            addListener(object : AnimatorListenerAdapter() {
                override fun onAnimationEnd(animation: Animator) = startIdle()
            })
            start()
        }
    }

    fun playDefeat() {
        idle?.cancel()
        action?.cancel()
        action = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 520L
            addUpdateListener {
                val p = it.animatedValue as Float
                lean = 4f * p
                bob = 5f * p
                breath = 1f - 0.008f * p
                invalidate()
            }
            start()
        }
    }
}
