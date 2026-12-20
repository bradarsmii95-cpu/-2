package ru.oxide.offline

import android.animation.ValueAnimator
import android.animation.Animator
import android.animation.AnimatorListenerAdapter
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Paint
import android.view.View
import android.view.animation.LinearInterpolator
import kotlin.math.min
import kotlin.math.sin

class HazmatRigView(context: Context, private val skin: String, private val mirrored: Boolean) : View(context) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val parts = mutableMapOf<String, Bitmap>()
    private var idle: ValueAnimator? = null
    private var action: ValueAnimator? = null
    private var torso = 0f; private var head = 0f
    private var armR = 0f; private var foreR = 0f
    private var armL = 0f; private var foreL = 0f
    private var legL = 0f; private var legR = 0f
    private var bob = 0f

    init {
        val names = listOf("head","torso","arm_l_upper","arm_l_forearm","arm_r_upper","arm_r_forearm","leg_l_upper","leg_l_lower","leg_r_upper","leg_r_lower")
        names.forEach { n ->
            val id = resources.getIdentifier("hazmat_${skin}_${n}", "drawable", context.packageName)
            if (id != 0) BitmapFactory.decodeResource(resources,id)?.let { parts[n]=it }
        }
        if (parts.size != names.size) {
            val id=resources.getIdentifier(if(skin=="blue") "icon_hazmatsuit_scientist" else "icon_hazmatsuit_scientist_arctic","drawable",context.packageName)
            if(id!=0) BitmapFactory.decodeResource(resources,id)?.let { parts["fallback"]=it }
        }
    }
    override fun onDraw(c: Canvas) {
        super.onDraw(c)
        val s=min(width/1080f,height/1080f)
        val save=c.save()
        c.translate((width-1080f*s)/2f,(height-1080f*s)/2f); c.scale(s,s)
        if(mirrored){c.translate(1080f,0f);c.scale(-1f,1f)}
        c.translate(0f,bob)
        val fallback=parts["fallback"]
        if(fallback!=null) c.drawBitmap(fallback,0f,0f,paint) else {
            draw(c,"leg_l_upper",legL,475f,600f); draw(c,"leg_l_lower",-legL*.4f,455f,825f)
            draw(c,"leg_r_upper",legR,590f,600f); draw(c,"leg_r_lower",-legR*.4f,625f,825f)

            // Upper arms sit behind the torso; forearms are drawn later with the
            // same parent transform so the elbow follows the shoulder naturally.
            drawArmUpper(c,"arm_l_upper",armL,420f,285f)
            drawArmUpper(c,"arm_r_upper",armR,650f,285f)
            draw(c,"torso",torso,540f,500f)
            drawArmForearm(c,"arm_l_forearm",armL,foreL,420f,285f,315f,485f)
            drawArmForearm(c,"arm_r_forearm",armR,foreR,650f,285f,785f,475f)
            draw(c,"head",head,540f,215f)
        }
        c.restoreToCount(save)
    }
    private fun draw(c:Canvas,n:String,a:Float,x:Float,y:Float){
        val b=parts[n]?:return; val s=c.save(); c.rotate(a,x,y); c.drawBitmap(b,0f,0f,paint); c.restoreToCount(s)
    }
    private fun drawArmUpper(c:Canvas,n:String,angle:Float,sx:Float,sy:Float){
        val s=c.save()
        c.rotate(angle,sx,sy)
        draw(c,n,0f,sx,sy)
        c.restoreToCount(s)
    }
    private fun drawArmForearm(c:Canvas,n:String,upperAngle:Float,forearmAngle:Float,sx:Float,sy:Float,ex:Float,ey:Float){
        val s=c.save()
        // The elbow is transformed by the shoulder rotation first. The forearm
        // then rotates around that transformed elbow instead of a fixed screen point.
        c.rotate(upperAngle,sx,sy)
        c.rotate(forearmAngle,ex,ey)
        draw(c,n,0f,ex,ey)
        c.restoreToCount(s)
    }
    fun startIdle(){
        action?.cancel(); idle?.cancel()
        idle=ValueAnimator.ofFloat(0f,1f).apply {
            duration=1450; repeatCount=ValueAnimator.INFINITE; repeatMode=ValueAnimator.REVERSE; interpolator=LinearInterpolator()
            addUpdateListener { val p=it.animatedValue as Float; bob=-3f*p; torso=1.5f*p; head=-1f*p; armL=-3f*p; foreL=2f*p; invalidate() }; start()
        }
    }
    fun stopAnimations(){idle?.cancel();action?.cancel();idle=null;action=null;reset()}
    private fun reset(){torso=0f;head=0f;armR=0f;foreR=0f;armL=0f;foreL=0f;legL=0f;legR=0f;bob=0f;invalidate()}
    fun playPunch(target:HazmatRigView,miss:Boolean,critical:Boolean){
        idle?.cancel();target.idle?.cancel();action?.cancel();target.action?.cancel();reset();target.reset()
        val reach=if(miss)-44f else if(critical)-66f else -56f
        action=ValueAnimator.ofFloat(0f,1f).apply{
            duration=if(critical)930L else 830L;interpolator=LinearInterpolator()
            addUpdateListener{
                val t=it.animatedValue as Float
                val wind=ease(t/.22f);val strike=ease((t-.22f)/.20f);val back=ease((t-.55f)/.45f)
                armR=24f*wind+reach*strike-(reach+24f)*back
                // Relative elbow bend: the forearm inherits the shoulder rotation.
                foreR=18f*wind-14f*strike-4f*back
                armL=-8f*strike;foreL=5f*strike
                torso=5f*strike-5f*back;head=-3f*strike+3f*back;bob=-5f*strike+5f*back
                target.reaction(t,miss,critical);invalidate()
            }
            addListener(object:AnimatorListenerAdapter(){override fun onAnimationEnd(animation:Animator){reset();target.reset();startIdle();target.startIdle()}})
            start()
        }
    }
    private fun reaction(t:Float,miss:Boolean,critical:Boolean){
        val impact=ease((t-.38f)/.10f)*(1f-ease((t-.66f)/.24f))
        val k=if(miss).25f else if(critical)1.35f else 1f
        torso=8f*impact*k;head=9f*impact*k;legL=-4f*impact;legR=4f*impact;bob=5f*impact*k;invalidate()
    }
    fun playHeal(){
        idle?.cancel();action?.cancel()
        action=ValueAnimator.ofFloat(0f,1f).apply{duration=420
            addUpdateListener{val p=it.animatedValue as Float;torso=-5f*sin(p*Math.PI).toFloat();head=-3f*sin(p*Math.PI).toFloat();armL=-8f*sin(p*Math.PI).toFloat();invalidate()}
            addListener(object:AnimatorListenerAdapter(){override fun onAnimationEnd(animation:Animator){startIdle()}});start()
        }
    }
    fun playDefeat(){
        idle?.cancel();action?.cancel()
        action=ValueAnimator.ofFloat(0f,1f).apply{duration=480
            addUpdateListener{val p=it.animatedValue as Float;torso=18f*p;head=12f*p;bob=12f*p;invalidate()};start()
        }
    }
    private fun ease(v:Float):Float{val x=v.coerceIn(0f,1f);return x*x*(3f-2f*x)}
}
