package ru.oxide.offline

import android.animation.Animator
import android.animation.AnimatorListenerAdapter
import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import android.view.View
import android.view.animation.LinearInterpolator
import kotlin.math.min
import kotlin.math.sin

/**
 * Full-body combatant sprite renderer.
 *
 * The source PNGs are transparent side-view cutouts. We keep each source intact
 * and animate the complete silhouette with pivoted transforms; no body parts
 * are fabricated or stretched independently.
 */
class HazmatRigView(
    context: Context,
    private val skin: String,
    private val mirrored: Boolean
) : View(context) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val sprite: Bitmap? = run {
        val name = if (skin == "blue") "combatant_01_side" else "combatant_02_side"
        val id = resources.getIdentifier(name, "drawable", context.packageName)
        if (id == 0) null else BitmapFactory.decodeResource(resources, id)
    }
    private val destination = RectF()
    private var idle: ValueAnimator? = null
    private var action: ValueAnimator? = null
    private var bob = 0f
    private var lean = 0f
    private var lunge = 0f
    private var recoil = 0f
    private var scalePulse = 1f
    private var defeat = 0f
    private var healPulse = 0f

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val bitmap = sprite ?: return
        if (width <= 0 || height <= 0 || bitmap.width <= 0 || bitmap.height <= 0) return

        val fit = min(width.toFloat() / bitmap.width, height.toFloat() / bitmap.height)
        val drawW = bitmap.width * fit
        val drawH = bitmap.height * fit
        val left = (width - drawW) * 0.5f
        val top = height - drawH
        destination.set(left, top, left + drawW, top + drawH)

        val save = canvas.save()
        if (mirrored) {
            canvas.scale(-1f, 1f, width * 0.5f, height.toFloat())
        }
        // Both characters face the arena center in their local coordinate system.
        canvas.translate(lunge + recoil, bob)
        val pivotX = width * 0.5f
        val pivotY = height.toFloat()
        canvas.rotate(lean + defeat * 72f, pivotX, pivotY)
        canvas.scale(scalePulse, 1f - defeat * 0.16f, pivotX, pivotY)
        val alpha = (255f * (1f - healPulse * 0.12f)).toInt().coerceIn(0, 255)
        paint.alpha = alpha
        canvas.drawBitmap(bitmap, null, destination, paint)
        paint.alpha = 255
        canvas.restoreToCount(save)
    }

    fun startIdle() {
        action?.cancel()
        idle?.cancel()
        resetPose()
        idle = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 1500L
            repeatCount = ValueAnimator.INFINITE
            repeatMode = ValueAnimator.REVERSE
            interpolator = LinearInterpolator()
            addUpdateListener {
                val p = it.animatedValue as Float
                bob = -2.2f * p
                lean = 0.8f * sin(p * Math.PI).toFloat()
                scalePulse = 1f + 0.004f * p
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
        resetPose()
    }

    private fun resetPose() {
        bob = 0f
        lean = 0f
        lunge = 0f
        recoil = 0f
        scalePulse = 1f
        defeat = 0f
        healPulse = 0f
        invalidate()
    }

    fun playPunch(target: HazmatRigView, miss: Boolean, critical: Boolean) {
        idle?.cancel()
        target.idle?.cancel()
        action?.cancel()
        target.action?.cancel()
        resetPose()
        target.resetPose()

        val reach = if (miss) 9f else if (critical) 20f else 15f
        action = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = if (critical) 980L else 850L
            interpolator = LinearInterpolator()
            addUpdateListener {
                val t = it.animatedValue as Float
                val wind = ease(t / 0.24f)
                val strike = ease((t - 0.24f) / 0.18f)
                val recover = ease((t - 0.58f) / 0.42f)
                lunge = -5f * wind + reach * strike - (reach - 5f) * recover
                lean = 5f * wind - (if (critical) 12f else 8f) * strike + 3f * recover
                bob = -2f * strike
                scalePulse = 1f + (if (critical) 0.035f else 0.02f) * strike
                target.applyReaction(t, miss, critical)
                invalidate()
            }
            addListener(object : AnimatorListenerAdapter() {
                override fun onAnimationEnd(animation: Animator) {
                    resetPose()
                    target.resetPose()
                    startIdle()
                    target.startIdle()
                }
            })
            start()
        }
    }

    private fun applyReaction(t: Float, miss: Boolean, critical: Boolean) {
        val impact = ease((t - 0.39f) / 0.08f) * (1f - ease((t - 0.66f) / 0.24f))
        val strength = when {
            miss -> 0.18f
            critical -> 1.45f
            else -> 1f
        }
        recoil = -if (miss) 1.5f else 7f * impact * strength
        lean = if (miss) 0f else 9f * impact * strength
        bob = if (miss) 0f else 2f * impact
        scalePulse = 1f - 0.025f * impact * strength
        invalidate()
    }

    fun playHeal() {
        idle?.cancel()
        action?.cancel()
        action = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 620L
            addUpdateListener {
                val p = it.animatedValue as Float
                val pulse = sin(p * Math.PI).toFloat()
                bob = -5f * pulse
                lean = -2f * pulse
                scalePulse = 1f + 0.025f * pulse
                healPulse = pulse
                invalidate()
            }
            addListener(object : AnimatorListenerAdapter() {
                override fun onAnimationEnd(animation: Animator) {
                    resetPose()
                    startIdle()
                }
            })
            start()
        }
    }

    fun playDefeat() {
        idle?.cancel()
        action?.cancel()
        action = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 720L
            addUpdateListener {
                val p = it.animatedValue as Float
                defeat = ease(p)
                bob = 3f * p
                invalidate()
            }
            start()
        }
    }

    private fun ease(value: Float): Float {
        val x = value.coerceIn(0f, 1f)
        return x * x * (3f - 2f * x)
    }
}
