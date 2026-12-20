package ru.oxide.offline

import android.animation.Animator
import android.animation.AnimatorListenerAdapter
import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.view.View
import android.view.animation.LinearInterpolator
import kotlin.math.min
import kotlin.math.sin

/**
 * Lightweight 2D paper-doll rig for the side-view combatants.
 *
 * The supplied character art is a single photographic plate, not a set of
 * transparent body-part cutouts. The plate remains the body/back arm layer;
 * the near arm is driven by a small shoulder -> elbow -> wrist -> fist bone
 * chain drawn as a separate articulated layer. This gives the punch a visible
 * arm extension instead of translating the whole character as a single sprite.
 */
class HazmatRigView(
    context: Context,
    private val skin: String,
    private val mirrored: Boolean
) : View(context) {
    private val sprite: Bitmap? = run {
        val name = if (skin == "blue") "combatant_01_side" else "combatant_02_side"
        val id = resources.getIdentifier(name, "drawable", context.packageName)
        if (id == 0) null else BitmapFactory.decodeResource(resources, id)
    }
    private val bitmapPaint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val limbPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
    }
    private val fistPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = 0xFF252724.toInt()
    }
    private val highlightPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
        color = 0xFF77766A.toInt()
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
    private var punchProgress = 0f
    private var armVisible = false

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
        if (mirrored) canvas.scale(-1f, 1f, width * 0.5f, height.toFloat())
        canvas.translate(lunge + recoil, bob)
        val pivotX = width * 0.5f
        val pivotY = height.toFloat()
        canvas.rotate(lean + defeat * 72f, pivotX, pivotY)
        canvas.scale(scalePulse, 1f - defeat * 0.16f, pivotX, pivotY)

        bitmapPaint.alpha = (255f * (1f - healPulse * 0.12f)).toInt().coerceIn(0, 255)
        canvas.drawBitmap(bitmap, null, destination, bitmapPaint)
        bitmapPaint.alpha = 255
        // Punch is animated through the character's own silhouette; no detached stick limb.
        canvas.restoreToCount(save)
    }

    /**
     * Articulated near arm. Joint coordinates are normalized to the source
     * character plate, so both combatants share the same rig and scale.
     */
    private fun drawNearArm(
        canvas: Canvas, left: Float, top: Float, w: Float, h: Float,
        fit: Float, progress: Float
    ) {
        val shoulderX = left + w * 0.565f
        val shoulderY = top + h * 0.405f
        val wind = ease(progress / 0.24f)
        val strike = ease((progress - 0.24f) / 0.18f)
        val recover = ease((progress - 0.58f) / 0.42f)

        val idleElbowX = left + w * 0.665f
        val idleElbowY = top + h * 0.475f
        val idleWristX = left + w * 0.675f
        val idleWristY = top + h * 0.555f

        val windElbowX = left + w * 0.665f
        val windElbowY = top + h * 0.435f
        val windWristX = left + w * 0.585f
        val windWristY = top + h * 0.465f

        val hitElbowX = left + w * 0.735f
        val hitElbowY = top + h * 0.405f
        val hitWristX = left + w * 0.915f
        val hitWristY = top + h * 0.405f

        val elbowX = lerp(lerp(idleElbowX, windElbowX, wind), hitElbowX, strike)
        val elbowY = lerp(lerp(idleElbowY, windElbowY, wind), hitElbowY, strike)
        val wristX = lerp(lerp(idleWristX, windWristX, wind), hitWristX, strike)
        val wristY = lerp(lerp(idleWristY, windWristY, wind), hitWristY, strike)
        val finalElbowX = lerp(elbowX, idleElbowX, recover)
        val finalElbowY = lerp(elbowY, idleElbowY, recover)
        val finalWristX = lerp(wristX, idleWristX, recover)
        val finalWristY = lerp(wristY, idleWristY, recover)

        val upperWidth = 13f * fit
        val foreWidth = 10.5f * fit
        // Dark sleeve silhouette, then a restrained fabric highlight.
        limbPaint.color = 0xFF343630.toInt()
        limbPaint.strokeWidth = upperWidth
        canvas.drawLine(shoulderX, shoulderY, finalElbowX, finalElbowY, limbPaint)
        limbPaint.strokeWidth = foreWidth
        canvas.drawLine(finalElbowX, finalElbowY, finalWristX, finalWristY, limbPaint)
        highlightPaint.strokeWidth = 2.0f * fit
        canvas.drawLine(shoulderX, shoulderY - 2f * fit, finalElbowX, finalElbowY - 2f * fit, highlightPaint)
        canvas.drawLine(finalElbowX, finalElbowY - 1.5f * fit, finalWristX, finalWristY - 1.5f * fit, highlightPaint)

        // Joint and closed glove/fist are independent end effectors.
        fistPaint.color = 0xFF252724.toInt()
        val jointR = 5.2f * fit
        canvas.drawCircle(finalElbowX, finalElbowY, jointR, fistPaint)
        val fistW = 17f * fit
        val fistH = 12f * fit
        val fist = RectF(finalWristX - fistW * 0.28f, finalWristY - fistH * 0.5f,
            finalWristX + fistW * 0.72f, finalWristY + fistH * 0.5f)
        canvas.drawRoundRect(fist, fistH * 0.45f, fistH * 0.45f, fistPaint)
        highlightPaint.strokeWidth = 1.5f * fit
        canvas.drawLine(fist.left + 3f * fit, fist.top + 3f * fit,
            fist.left + 9f * fit, fist.top + 3f * fit, highlightPaint)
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
        punchProgress = 0f
        armVisible = false
        invalidate()
    }

    fun playPunch(target: HazmatRigView, miss: Boolean, critical: Boolean) {
        idle?.cancel()
        target.idle?.cancel()
        action?.cancel()
        target.action?.cancel()
        resetPose()
        target.resetPose()
        armVisible = false
        punchProgress = 0f

        val reach = if (miss) 10f else if (critical) 31f else 25f
        action = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = if (critical) 900L else 790L
            interpolator = LinearInterpolator()
            addUpdateListener {
                val t = it.animatedValue as Float
                punchProgress = t
                val wind = ease(t / 0.24f)
                val strike = ease((t - 0.24f) / 0.18f)
                val recover = ease((t - 0.58f) / 0.42f)
                lunge = -3f * wind + reach * strike - (reach - 3f) * recover
                lean = 2.5f * wind - (if (critical) 5f else 3.5f) * strike + 1.5f * recover
                bob = -1.5f * strike
                scalePulse = 1f + (if (critical) 0.022f else 0.012f) * strike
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
            miss -> 0.12f
            critical -> 1.35f
            else -> 1f
        }
        recoil = -if (miss) 1f else 6f * impact * strength
        lean = if (miss) 0f else 7f * impact * strength
        bob = if (miss) 0f else 2f * impact
        scalePulse = 1f - 0.02f * impact * strength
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
                // Fall away from the attacker: opposite visual rotation for mirrored fighters.
                lean = if (mirrored) 76f * defeat else -76f * defeat
                bob = 0f
                scalePulse = 1f - 0.12f * defeat
                invalidate()
            }
            start()
        }
    }

    private fun lerp(a: Float, b: Float, t: Float): Float = a + (b - a) * t

    private fun ease(value: Float): Float {
        val x = value.coerceIn(0f, 1f)
        return x * x * (3f - 2f * x)
    }
}
