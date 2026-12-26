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
        val id = CorrodeDrawableRegistry.id(name)
        if (id == 0) null else synchronized(spriteCache) {
            spriteCache[id] ?: BitmapFactory.decodeResource(resources, id)?.also { spriteCache[id] = it }
        }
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
        // The arm is a separate, rounded game-sprite layer, drawn over the body plate.
        if (punchProgress > 0.015f) {
            drawNearArm(canvas, destination.left, destination.top,
                destination.width(), destination.height(), punchProgress)
        }
        canvas.restoreToCount(save)
    }

    /**
     * Articulated near arm. Joint coordinates are normalized to the source
     * character plate, so both combatants share the same rig and scale.
     */
    /**
     * Rounded, stylized sleeve-and-glove layer for the 2D combat animation.
     * Coordinates are relative to the fitted character plate so it scales cleanly
     * on different phone sizes. The limb is deliberately drawn as broad capsules,
     * not thin bone lines.
     */
    private fun drawNearArm(
        canvas: Canvas, left: Float, top: Float, w: Float, h: Float, progress: Float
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

        val windElbowX = left + w * 0.635f
        val windElbowY = top + h * 0.425f
        val windWristX = left + w * 0.575f
        val windWristY = top + h * 0.455f

        val hitElbowX = left + w * 0.735f
        val hitElbowY = top + h * 0.405f
        val hitWristX = left + w * 0.915f
        val hitWristY = top + h * 0.405f

        val elbowX = lerp(lerp(idleElbowX, windElbowX, wind), hitElbowX, strike)
        val elbowY = lerp(lerp(idleElbowY, windElbowY, wind), hitElbowY, strike)
        val wristX = lerp(lerp(idleWristX, windWristX, wind), hitWristX, strike)
        val wristY = lerp(lerp(idleWristY, windWristY, wind), hitWristY, strike)
        val ex = lerp(elbowX, idleElbowX, recover)
        val ey = lerp(elbowY, idleElbowY, recover)
        val wx = lerp(wristX, idleWristX, recover)
        val wy = lerp(wristY, idleWristY, recover)

        val upperWidth = (w * 0.145f).coerceAtLeast(11f)
        val foreWidth = (w * 0.122f).coerceAtLeast(9f)
        val edgeWidth = (w * 0.026f).coerceAtLeast(2.2f)

        // Broad dark sleeve with a second inset stroke gives the arm volume.
        limbPaint.color = 0xFF20231F.toInt()
        limbPaint.strokeWidth = upperWidth
        canvas.drawLine(shoulderX, shoulderY, ex, ey, limbPaint)
        limbPaint.strokeWidth = foreWidth
        canvas.drawLine(ex, ey, wx, wy, limbPaint)

        limbPaint.color = 0xFF454940.toInt()
        limbPaint.strokeWidth = upperWidth * 0.48f
        canvas.drawLine(shoulderX + 1f, shoulderY - 1f, ex + 1f, ey - 1f, limbPaint)
        limbPaint.strokeWidth = foreWidth * 0.42f
        canvas.drawLine(ex + 1f, ey - 1f, wx + 1f, wy - 1f, limbPaint)

        // Reinforced elbow and glove cuff.
        fistPaint.color = 0xFF292C27.toInt()
        canvas.drawCircle(ex, ey, upperWidth * 0.48f, fistPaint)
        val cuffW = foreWidth * 1.18f
        val cuff = RectF(wx - cuffW * 0.48f, wy - foreWidth * 0.58f,
            wx + cuffW * 0.48f, wy + foreWidth * 0.58f)
        canvas.drawRoundRect(cuff, foreWidth * 0.28f, foreWidth * 0.28f, fistPaint)

        val fistW = (w * 0.235f).coerceAtLeast(19f)
        val fistH = (w * 0.178f).coerceAtLeast(14f)
        val fist = RectF(wx - fistW * 0.20f, wy - fistH * 0.52f,
            wx + fistW * 0.80f, wy + fistH * 0.52f)
        fistPaint.color = 0xFF20231F.toInt()
        canvas.drawRoundRect(fist, fistH * 0.42f, fistH * 0.42f, fistPaint)

        highlightPaint.color = 0xFF777B6E.toInt()
        highlightPaint.strokeWidth = edgeWidth
        canvas.drawLine(fist.left + fistW * 0.22f, fist.top + fistH * 0.28f,
            fist.left + fistW * 0.60f, fist.top + fistH * 0.28f, highlightPaint)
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
        invalidate()
    }

    fun playPunch(target: HazmatRigView, miss: Boolean, critical: Boolean) {
        idle?.cancel()
        target.idle?.cancel()
        action?.cancel()
        target.action?.cancel()
        resetPose()
        target.resetPose()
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

    companion object {
        // The two combatant plates are decoded once and reused by every battle view.
        private val spriteCache = mutableMapOf<Int, Bitmap>()
    }

    private fun lerp(a: Float, b: Float, t: Float): Float = a + (b - a) * t

    private fun ease(value: Float): Float {
        val x = value.coerceIn(0f, 1f)
        return x * x * (3f - 2f * x)
    }
}
