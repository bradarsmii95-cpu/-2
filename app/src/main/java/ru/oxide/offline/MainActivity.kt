package ru.oxide.offline

import ru.oxide.offline.platform.updater.CorrodeUpdater
import ru.oxide.offline.platform.audio.CorrodeAudioController

import android.app.Activity
import android.app.AlertDialog
import android.app.PendingIntent
import android.content.Intent
import android.content.Context
import android.net.Uri
import android.media.MediaPlayer
import android.os.Build
import android.os.CountDownTimer
import android.provider.Settings
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import android.os.Bundle
import android.graphics.Typeface
import android.graphics.BitmapFactory
import android.graphics.Bitmap
import android.graphics.Rect
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Color
import android.view.animation.DecelerateInterpolator
import android.widget.FrameLayout
import android.graphics.drawable.BitmapDrawable
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.View
import android.view.MotionEvent
import android.view.ViewConfiguration
import android.os.Handler
import android.os.Looper
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ImageView
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.TextView
import kotlin.math.roundToInt

// Startup intro video is bundled as res/raw/corrode_intro.mp4.
class MainActivity : Activity() {
    private val databaseExportRequest = 7402
    private val databaseImportRequest = 7403
    private lateinit var store: GameStore
    private lateinit var content: LinearLayout
    // CORRODE typography: primary UI, readable descriptions, and technical battle logs.
    private val primaryUiTypeface: Typeface by lazy { Typeface.createFromAsset(assets, "fonts/ussr_stencil.ttf") }
    private val descriptionTypeface: Typeface by lazy { Typeface.createFromAsset(assets, "fonts/sofia_sans_extra_condensed.ttf") }
    private val technicalTypeface: Typeface by lazy { Typeface.createFromAsset(assets, "fonts/luculent.ttf") }
    private var page = "island"
    private var cardTone = 0
    private var updateStatus: TextView? = null
    private val updater by lazy { CorrodeUpdater(this, ::setUpdateStatus) }
    private var screenOverlay: FrameLayout? = null
    private val pendingScreenEffects = mutableListOf<() -> Unit>()
    private var dropNotice: FrameLayout? = null
    private var dropNoticeTimer: TextView? = null
    private var heliNotice: FrameLayout? = null
    private var heliNoticeTimer: TextView? = null
    private var messageNotice: TextView? = null
    private var pushNotificationsCheckbox: android.widget.CheckBox? = null
    private val pushNotificationPermissionRequest = 7401
    private val audio by lazy { CorrodeAudioController(this) }
    private var introVideoView: android.widget.VideoView? = null
    private var introDialog: android.app.Dialog? = null
    private var introPrepared = false
    private var storageCategory: String? = null
    private var storageSide: String = "inventory"
    private var expandedStorageTransferItem: String? = null
    private var mainScrollView: ScrollView? = null
    private var farmActionDialog: AlertDialog? = null
    private var storageTransferAmount: Int = 1
    private var storageTransferSliderPopup: android.widget.PopupWindow? = null
    private var baseSection: String? = null
    private var craftSection: Int? = null
    private var expandedEquipmentSide: String? = null
    private var radiationDialogOpen = false
    private val timerHandler = Handler(Looper.getMainLooper())
    private val liveTimers = mutableListOf<Pair<TextView, () -> String>>()
    private var timerScheduled = false
    private var lastTimerRefreshKey: String? = null
    private val timerTick = object : Runnable {
        override fun run() {
            liveTimers.removeAll { !it.first.isAttachedToWindow }
            if (::store.isInitialized && page == "island") {
                val now = System.currentTimeMillis() / 1000L
                val farmStarted = store.farmStartedAt()
                if (farmStarted > 0L) store.processFarmScoutingTick()
                val roadStarted = store.roadStartedAt()
                val radtownStarted = store.radtownStartedAt()
                val underwaterStarted = store.underwaterStartedAt()
                val farmSearchAt = store.farmSearchReadyAt()
                val roadReadyAt = store.roadReadyAt()
                val radtownReadyAt = store.radtownReadyAt()
                val refreshKey = when {
                    farmStarted > 0L && now - farmStarted >= 10L -> "farm:$farmStarted"
                    roadStarted > 0L && now - roadStarted >= 60L -> "road:$roadStarted"
                    radtownStarted > 0L && now - radtownStarted >= 180L -> "radtown:$radtownStarted"
                    underwaterStarted > 0L && now - underwaterStarted >= 60L -> "underwater:$underwaterStarted"
                    farmSearchAt > 0L && farmSearchAt <= now -> "farm-search:$farmSearchAt"
                    roadReadyAt > 0L && roadReadyAt <= now -> "road-rest:$roadReadyAt"
                    radtownReadyAt > 0L && radtownReadyAt <= now -> "radtown-rest:$radtownReadyAt"
                    else -> null
                }
                if (refreshKey != null && refreshKey != lastTimerRefreshKey) {
                    lastTimerRefreshKey = refreshKey
                    render()
                    return
                }
                if (refreshKey == null) lastTimerRefreshKey = null
            }
            if (::store.isInitialized && page == "base") {
                val furnace = store.furnaceSnapshot()
                val largeFurnace = store.furnaceSnapshot(true)
                val furnaceKey = when {
                    furnace.ready -> "furnace:${furnace.startedAt}"
                    largeFurnace.ready -> "large-furnace:${largeFurnace.startedAt}"
                    else -> null
                }
                if (furnaceKey != null && furnaceKey != lastTimerRefreshKey) {
                    lastTimerRefreshKey = furnaceKey
                    render()
                    return
                }
                if (furnaceKey == null && lastTimerRefreshKey?.startsWith("furnace:") == true) lastTimerRefreshKey = null
            }
            if (::store.isInitialized && page == "island") {
                val event = store.eventsSnapshot()
                store.takePendingEventLoot().forEach { (eventKey, loot) ->
                    // Награда уже лежит в рюкзаке; показываем её общей боковой лентой.
                    showLootFeed(loot)
                }
                val now = System.currentTimeMillis() / 1000L
                val dropActive = event.airdropActiveUntil > now
                val heliActive = event.heliActiveUntil > now
                if (dropActive != (dropNotice?.isAttachedToWindow == true) ||
                    heliActive != (heliNotice?.isAttachedToWindow == true)) {
                    timerScheduled = false
                    render()
                    return
                }
                dropNoticeTimer?.text = if (event.airdropJoined)
                    "ЗАРЕГИСТРИРОВАН · " + formatEventTime(event.airdropActiveUntil - now)
                else "РЕГИСТРАЦИЯ · " + formatEventTime(event.airdropActiveUntil - now)
                heliNoticeTimer?.text = if (event.heliShooting)
                    "АТАКА · " + event.heliHp + "/300 HP · " + formatEventTime(event.heliActiveUntil - now)
                else "В НЕБЕ · " + formatEventTime(event.heliActiveUntil - now)
            }
            liveTimers.toList().forEach { (view, textProvider) ->
                if (view.isAttachedToWindow) view.text = textProvider()
            }
            if (page == "island" || liveTimers.isNotEmpty() || dropNotice?.isAttachedToWindow == true || heliNotice?.isAttachedToWindow == true || (::store.isInitialized && page == "base" && (store.furnaceSnapshot().burning || store.furnaceSnapshot(true).burning))) {
                timerHandler.postDelayed(this, 1000L)
            } else {
                timerScheduled = false
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        try {
            hideSystemBars()
            store = GameStore(this)
            loadBattleMessages()
            render()
            showIntroVideo()
            CorrodeRuStorePushRegistration.sync(this)
            checkForUpdates(silent = true)
        } catch (error: Throwable) {
            android.util.Log.e("OxideOffline", "Startup crash", error)
            val writer = java.io.StringWriter()
            error.printStackTrace(java.io.PrintWriter(writer))
            val details = writer.toString()
            val message = TextView(this).apply {
                text = "ОШИБКА ЗАПУСКА\n\n${error.javaClass.name}: ${error.message}\n\n$details"
                textSize = CorrodeTypography.Size.REPORT
                setTextColor(0xFFFFFFFF.toInt())
                setPadding(32, 32, 32, 32)
            }
            val scroll = ScrollView(this).apply {
                setBackgroundColor(0xFF20272B.toInt())
                addView(message)
            }
            setContentView(scroll)
        }
    }

    private fun showIntroVideo() {
        // Use Android's native VideoView in a separate fullscreen window.
        // The separate window is important: render() replaces the Activity content view.
        val video = android.widget.VideoView(this)
        introVideoView = video
        introPrepared = false

        // Center-crop the video to cover the complete display without stretching it.
        val videoFrame = FullscreenVideoFrame(this).apply {
            addView(video, FrameLayout.LayoutParams(-1, -1, Gravity.CENTER))
        }

        val dialog = android.app.Dialog(this, android.R.style.Theme_Black_NoTitleBar_Fullscreen)
        introDialog = dialog
        dialog.setContentView(videoFrame)
        dialog.setCancelable(false)
        dialog.setCanceledOnTouchOutside(false)
        dialog.window?.apply {
            setBackgroundDrawableResource(android.R.color.black)
            setDimAmount(0f)
            setLayout(
                android.view.WindowManager.LayoutParams.MATCH_PARENT,
                android.view.WindowManager.LayoutParams.MATCH_PARENT
            )
            decorView.systemUiVisibility = (
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    or View.SYSTEM_UI_FLAG_FULLSCREEN
                    or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    or View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                )
        }

        video.setOnPreparedListener { player ->
            introPrepared = true
            videoFrame.setVideoSize(player.videoWidth, player.videoHeight)
            player.isLooping = false
            player.setVolume(1f, 1f)
            android.util.Log.i(
                "CorrodeIntro",
                "VideoView prepared: ${player.videoWidth}x${player.videoHeight}, duration=${player.duration}ms"
            )
            if (introDialog?.isShowing == true && !isFinishing && !isDestroyed) {
                video.start()
                android.util.Log.i("CorrodeIntro", "VideoView playback started")
            }
        }
        video.setOnCompletionListener {
            android.util.Log.i("CorrodeIntro", "Intro playback completed")
            finishIntroVideo()
        }
        video.setOnErrorListener { _, what, extra ->
            android.util.Log.e("CorrodeIntro", "VideoView playback failed: what=$what extra=$extra")
            showIntroPlaybackError(what, extra)
            true
        }

        // Show the window before preparing the video so its SurfaceView is attached.
        dialog.show()
        dialog.window?.setLayout(
            android.view.WindowManager.LayoutParams.MATCH_PARENT,
            android.view.WindowManager.LayoutParams.MATCH_PARENT
        )
        video.setVideoURI(Uri.parse("android.resource://$packageName/${R.raw.corrode_intro}"))
        video.requestFocus()
    }

    private fun showIntroPlaybackError(what: Int, extra: Int) {
        introPrepared = false
        val errorScreen = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(dp(28), dp(28), dp(28), dp(28))
            setBackgroundColor(Color.BLACK)
            addView(TextView(this@MainActivity).apply {
                text = "НЕ УДАЛОСЬ ВОСПРОИЗВЕСТИ ЗАСТАВКУ\\n\\nКод ошибки: $what / $extra"
                setTextColor(Color.WHITE)
                textSize = CorrodeTypography.Size.TITLE
                gravity = Gravity.CENTER
            }, LinearLayout.LayoutParams(-1, -2))
            addView(Button(this@MainActivity).apply {
                text = "ПРОДОЛЖИТЬ В ИГРУ"
                setOnClickListener { finishIntroVideo() }
            }, LinearLayout.LayoutParams(-1, -2).apply {
                topMargin = dp(24)
            })
        }
        try {
            introDialog?.setContentView(errorScreen)
        } catch (error: Exception) {
            android.util.Log.e("CorrodeIntro", "Could not show intro error screen", error)
            finishIntroVideo()
        }
    }

    private fun startIntroVideoIfReady() {
        val video = introVideoView ?: return
        if (!introPrepared || introDialog?.isShowing != true || isFinishing || isDestroyed) return
        try {
            if (!video.isPlaying) video.start()
        } catch (error: Exception) {
            android.util.Log.e("CorrodeIntro", "Intro resume failed", error)
            showIntroPlaybackError(-1, -1)
        }
    }

    private fun finishIntroVideo(startMusic: Boolean = true) {
        val video = introVideoView
        introVideoView = null
        introPrepared = false
        try {
            video?.stopPlayback()
        } catch (_: Exception) {}
        val dialog = introDialog
        introDialog = null
        try { dialog?.dismiss() } catch (_: Exception) {}
        if (startMusic && !isFinishing && !isDestroyed) audio.startBackgroundMusic()
    }

    @Deprecated("Deprecated in Android API; retained for compatibility with the current Activity flow")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (resultCode != RESULT_OK) return
        val uri = data?.data ?: run {
            toast("Файл не выбран")
            return
        }
        when (requestCode) {
            databaseExportRequest -> {
                val error = GameDatabaseBackup(this, store).exportTo(uri)
                toast(error ?: "Резервная копия CORRODE сохранена")
            }
            databaseImportRequest -> {
                val error = GameDatabaseBackup(this, store).restoreFrom(uri)
                if (error == null) {
                    render()
                    toast("Сохранение восстановлено")
                } else {
                    toast(error)
                }
            }
        }
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == pushNotificationPermissionRequest) {
            val granted = grantResults.firstOrNull() == android.content.pm.PackageManager.PERMISSION_GRANTED
            pushNotificationsCheckbox?.isChecked = granted
            CorrodeRuStorePushRegistration.setEnabled(this, granted)
            if (!granted) toast("Разрешение на push-уведомления не выдано")
        }
    }

    override fun onResume() {
        super.onResume()
        hideSystemBars()
        if (introDialog?.isShowing == true) startIntroVideoIfReady() else audio.startBackgroundMusic()
        if (::store.isInitialized) startLiveTimers()
        if (::store.isInitialized && store.radDeadline() > 0L) {
            if (store.radDeadline() <= System.currentTimeMillis() / 1000L) {
                store.failRadiation()
                render()
                toast("☠️ Время вышло. Персонаж погиб от радиации.")
            } else {
                showRadiationAlert()
            }
        }
    }

    override fun onPause() {
        timerHandler.removeCallbacks(timerTick)
        timerScheduled = false
        if (introPrepared) {
            try { introVideoView?.pause() } catch (_: Exception) {}
        }
        audio.pauseBackgroundMusic()
        super.onPause()
    }

    private fun playUiSound(resourceId: Int) {
        audio.playUiSound(resourceId)
    }

    private fun playActionClickSound() {
        val inWarehouse = page == "base" && baseSection == "storage" && storageSide == "storage"
        audio.playActionClickSound(inWarehouse)
    }

    private fun setCardClickListener(view: View, action: () -> Unit) {
        view.setOnClickListener {
            playActionClickSound()
            action()
        }
    }

    private fun updateBackgroundMusicVolume(progress: Int) {
        audio.updateBackgroundMusicVolume(progress)
    }

    override fun onDestroy() {
        finishIntroVideo(startMusic = false)
        audio.release()
        super.onDestroy()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) hideSystemBars()
    }

    @Suppress("DEPRECATION")
    private fun hideSystemBars() {
        // WindowInsetsController can be null before DecorView is attached.
        // Legacy immersive flags are safe here and work across supported Android versions.
        window.decorView.systemUiVisibility = (
            View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                or View.SYSTEM_UI_FLAG_FULLSCREEN
                or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                or View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
            )
    }

    private fun loadBackground(resourceId: Int, alphaValue: Int): BitmapDrawable? {
        return try {
            val options = BitmapFactory.Options().apply {
                inSampleSize = 4
                inPreferredConfig = android.graphics.Bitmap.Config.RGB_565
            }
            val bitmap = BitmapFactory.decodeResource(resources, resourceId, options) ?: return null
            BitmapDrawable(resources, bitmap).apply {
                gravity = Gravity.FILL
                alpha = alphaValue
            }
        } catch (_: OutOfMemoryError) {
            null
        } catch (_: Exception) {
            null
        }
    }

    private fun tierHudBackground(): android.graphics.drawable.Drawable? {
        val resourceName = when (store.baseLevel()) {
            "straw" -> "home_straw"
            "wood" -> "home_wood"
            "stone" -> "home_stone"
            "metal" -> "home_iron"
            "hqm" -> "home_mwk"
            else -> "home_straw"
        }
        val resourceId = resources.getIdentifier(resourceName, "drawable", packageName)
        if (resourceId == 0) return null
        return loadBackground(resourceId, 150)
    }

    private fun corrodeNavBackground(selected: Boolean): android.graphics.drawable.Drawable {
        val shape = GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            cornerRadius = dp(11).toFloat()
            setColor(if (selected) 0x663B2B20 else 0x66434B50)
            setStroke(dp(if (selected) 2 else 1), if (selected) 0x99FF8738.toInt() else 0x5577868B)
        }
        val source = corrodeTileTexture(selected) ?: return shape
        // Текстура нижней панели обрезается по скруглённой форме кнопки,
        // чтобы оранжевое выбранное состояние не имело острых углов.
        val overlay = tileTextureDrawable(source, if (selected) 220 else 205)
        val outline = GradientDrawable().apply {
            setShape(GradientDrawable.RECTANGLE)
            cornerRadius = dp(11).toFloat()
            setColor(Color.TRANSPARENT)
            setStroke(dp(1).coerceAtLeast(1), 0xCC000000.toInt())
        }
        return android.graphics.drawable.LayerDrawable(arrayOf(shape, overlay, outline))
    }

    private fun cropBrandAsset(resourceId: Int, x: Int, y: Int, width: Int, height: Int): Bitmap {
        val source = BitmapFactory.decodeResource(resources, resourceId)
        val safeX = x.coerceIn(0, source.width - 1)
        val safeY = y.coerceIn(0, source.height - 1)
        val safeW = width.coerceAtMost(source.width - safeX)
        val safeH = height.coerceAtMost(source.height - safeY)
        return Bitmap.createBitmap(source, safeX, safeY, safeW, safeH)
    }

    // Единый источник текстур: старая серая/оранжевая текстура больше не используется.
    // Новые изображения проходят через прежний tileTextureDrawable с подгонкой по bounds.
    private var corrodeGrayTileBitmap: Bitmap? = null
    private var corrodeOrangeTileBitmap: Bitmap? = null
    private var corrodeLightButtonBitmap: Bitmap? = null
    private var corrodeDarkCardBitmap: Bitmap? = null

    // Карточки используют отдельную тёмную фактуру; она не зависит от текущей вкладки.
    private fun corrodeCardTexture(): Bitmap? {
        corrodeDarkCardBitmap?.let { return it }
        val options = BitmapFactory.Options().apply {
            inPreferredConfig = android.graphics.Bitmap.Config.RGB_565
        }
        return BitmapFactory.decodeResource(resources, R.drawable.corrode_gray_texture, options)?.also {
            corrodeDarkCardBitmap = it
        }
    }

    private fun corrodeTileTexture(selected: Boolean): Bitmap? {
        if (selected) {
            corrodeOrangeTileBitmap?.let { return it }
            val options = BitmapFactory.Options().apply {
                inPreferredConfig = android.graphics.Bitmap.Config.RGB_565
            }
            return BitmapFactory.decodeResource(resources, R.drawable.corrode_oxidised_iron_2k_orange, options)?.also {
                corrodeOrangeTileBitmap = it
            }
        }
        // Все кнопки и интерактивные плитки используют светлую фактуру,
        // включая главный экран. Тёмная фактура зарезервирована для карточек.
        corrodeLightButtonBitmap?.let { return it }
        val options = BitmapFactory.Options().apply {
            inPreferredConfig = android.graphics.Bitmap.Config.RGB_565
        }
        return BitmapFactory.decodeResource(resources, R.drawable.corrode_oxidised_iron_buttons, options)?.also {
            corrodeLightButtonBitmap = it
        }
    }

    // Масштабируем большую квадратную 2K-текстуру до точных bounds элемента — как в примере Pygame.
    private fun tileTextureDrawable(bitmap: Bitmap, opacity: Int): android.graphics.drawable.Drawable =
        object : android.graphics.drawable.Drawable() {
            private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG).apply {
                alpha = opacity
            }

            override fun draw(canvas: Canvas) {
                val rect = getBounds()
                if (rect.width() <= 0 || rect.height() <= 0 || bitmap.isRecycled) return
                // Исходник 2048×2048 уменьшается до размера поверхности при отрисовке.
                // Для квадратных иконок пропорции сохраняются, отдельные копии под размеры не нужны.
                val destination = android.graphics.RectF(rect)
                val clip = android.graphics.Path().apply {
                    addRoundRect(
                        android.graphics.RectF(rect),
                        dp(13).toFloat(),
                        dp(13).toFloat(),
                        android.graphics.Path.Direction.CW
                    )
                }
                val save = canvas.save()
                canvas.clipPath(clip)
                canvas.drawBitmap(bitmap, null, destination, paint)
                canvas.restoreToCount(save)
            }

            override fun setAlpha(alpha: Int) { paint.alpha = alpha; invalidateSelf() }
            override fun setColorFilter(colorFilter: android.graphics.ColorFilter?) { paint.colorFilter = colorFilter; invalidateSelf() }
            @Deprecated("Deprecated in Java")
            override fun getOpacity(): Int = android.graphics.PixelFormat.TRANSLUCENT
        }

    // Все обычные плитки используют тёмную/оранжевую текстуру.
    // tileTextureDrawable сам подгоняет исходное изображение под реальные bounds
    // каждой плитки, сохраняя пропорции; квадратность окна на выбор текстуры не влияет.
    // Фармовые карточки и верхний хаб используют отдельные функции и не затрагиваются.
    private fun corrodeTileBackground(idleOpacity: Int = 175, selectedOpacity: Int = 190): android.graphics.drawable.Drawable {
        val adaptiveTexture = object : android.graphics.drawable.Drawable() {
            private var selected = false

            override fun draw(canvas: Canvas) {
                val rect = getBounds()
                if (rect.width() <= 0 || rect.height() <= 0) return
                val bitmap = corrodeTileTexture(selected)
                if (bitmap != null) {
                    val layer = tileTextureDrawable(bitmap, if (selected) selectedOpacity else idleOpacity)
                    layer.bounds = rect
                    layer.draw(canvas)
                }
            }

            override fun onStateChange(state: IntArray): Boolean {
                val next = state.contains(android.R.attr.state_pressed) ||
                    state.contains(android.R.attr.state_focused) ||
                    state.contains(android.R.attr.state_selected)
                if (next == selected) return false
                selected = next
                invalidateSelf()
                return true
            }

            override fun isStateful(): Boolean = true
            override fun setAlpha(alpha: Int) {}
            override fun setColorFilter(colorFilter: android.graphics.ColorFilter?) {}
            @Deprecated("Deprecated in Java")
            override fun getOpacity(): Int = android.graphics.PixelFormat.TRANSLUCENT
        }
        val base = GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            cornerRadius = dp(13).toFloat()
            setColor(0xFF30383D.toInt())
        }
        // Тонкая чёрная окантовка поверх текстуры, не меняет обработку нажатий.
        val outline = GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            cornerRadius = dp(13).toFloat()
            setColor(Color.TRANSPARENT)
            setStroke(dp(1).coerceAtLeast(1), 0xCC000000.toInt())
        }
        // Небольшой внутренний отступ отделяет контур кнопки от рамки родительской карточки.
        // Отступ применяется ко всем слоям, чтобы текстура тоже не упиралась в край карточки.
        return android.graphics.drawable.LayerDrawable(arrayOf(base, adaptiveTexture, outline)).apply {
            val inset = dp(2)
            for (index in 0..2) setLayerInset(index, inset, inset, inset, inset)
        }
    }

    // Фармовые карточки сохраняют прежнюю текстуру, но получают стандартные скруглённые углы.
    private fun corrodeRectTileBackground(): android.graphics.drawable.Drawable {
        val roundedBase = GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            cornerRadius = dp(13).toFloat()
            setColor(0xFF30383D.toInt())
        }
        val texture = resources.getDrawable(R.drawable.tile_texture, theme).mutate()
        return android.graphics.drawable.LayerDrawable(arrayOf(roundedBase, texture))
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun panel(color: Int = 0xFF343B40.toInt()): LinearLayout {
        val base = GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            cornerRadius = dp(13).toFloat()
            setColor(color)
        }
        val texture = corrodeTileTexture(false)
        val surface = if (texture != null) {
            android.graphics.drawable.LayerDrawable(arrayOf(base, tileTextureDrawable(texture, 175)))
        } else base
        return CorrodeCard(this, surface, dp(14), dp(10))
    }

    private fun label(text: String, size: Float = CorrodeTypography.Size.EMPHASIS, bold: Boolean = false, color: Int = 0xFFEAF0F2.toInt()): TextView =
        TextView(this).apply {
            this.text = cleanDisplayText(text)
            textSize = CorrodeTypography.Size.normalize(size)
            setTextColor(color)
            typeface = if (bold) primaryUiTypeface else descriptionTypeface
            if (bold) setTypeface(primaryUiTypeface, Typeface.BOLD)
            setPadding(dp(2), dp(5), dp(2), dp(5))
        }

    private fun descriptionLabel(text: String, size: Float = CorrodeTypography.Size.BODY, bold: Boolean = false, color: Int = 0xFFB8C6CB.toInt()): TextView =
        label(text, size, bold, color).apply {
            setTypeface(descriptionTypeface, if (bold) Typeface.BOLD else Typeface.NORMAL)
        }

    private fun technicalLabel(text: String, size: Float = CorrodeTypography.Size.REPORT, bold: Boolean = false, color: Int = 0xFFD1DADD.toInt()): TextView =
        label(text, size, bold, color).apply {
            setTypeface(technicalTypeface, if (bold) Typeface.BOLD else Typeface.NORMAL)
        }

    private fun cleanDisplayText(value: String): String =
        value.replace(Regex("[\\p{So}\\uFE0F\\u200D]"), "").replace(Regex("\\s{2,}"), " ").trim()

    private fun button(text: String, selected: Boolean = false, transparent: Boolean = false, action: () -> Unit): Button =
        Button(this).apply {
            this.text = cleanDisplayText(text)
            isAllCaps = false
            textSize = CorrodeTypography.Size.REPORT
            setTextColor(0xFFFFFFFF.toInt())
            typeface = primaryUiTypeface
            // Кнопки используют ту же 2K-текстуру, но плотнее, чем обычные плитки.
            background = corrodeTileBackground(idleOpacity = 205, selectedOpacity = 220)
            setCardClickListener(this) { action() }
        }

    private fun texturedIconDrawable(resourceId: Int, selected: Boolean = false): android.graphics.drawable.Drawable {
        return resources.getDrawable(resourceId, theme).mutate()
    }

    private fun render() {
        storageTransferSliderPopup?.dismiss()
        storageTransferSliderPopup = null
        farmActionDialog?.dismiss()
        farmActionDialog = null
        timerHandler.removeCallbacks(timerTick)
        timerScheduled = false
        liveTimers.clear()
        cardTone = 0
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            // Сильно приглушаем основной фон, чтобы он не спорил с отдельным HUD сверху.
            background = loadBackground(R.drawable.main_screen, 58)
                ?: GradientDrawable().apply { setColor(0xFF171D21.toInt()) }
            setPadding(dp(14), dp(12), dp(14), dp(8))
        }

        val header = panel(0xFF303A40.toInt())
        tierHudBackground()?.let { header.background = it }
        // Единый радиус CORRODE для верхнего HUD на всех вкладках.
        header.outlineProvider = object : android.view.ViewOutlineProvider() {
            override fun getOutline(view: View, outline: android.graphics.Outline) {
                outline.setRoundRect(0, 0, view.width, view.height, dp(13).toFloat())
            }
        }
        header.clipToOutline = true
        if (page == "island") {
            val titleRow = FrameLayout(this)
            val eventsButton = TextView(this).apply {
                text = "📡"
                textSize = CorrodeTypography.Size.DISPLAY
                gravity = Gravity.CENTER
                setTextColor(0xFFFFFFFF.toInt())
                contentDescription = "События острова"
                background = corrodeTileBackground(idleOpacity = 205, selectedOpacity = 220)
                setCardClickListener(this) { showEventsDialog() }
            }
            titleRow.addView(eventsButton, FrameLayout.LayoutParams(dp(44), dp(40), Gravity.END or Gravity.CENTER_VERTICAL).apply {
                rightMargin = dp(49)
            })
            val settingsButton = TextView(this).apply {
                text = "⚙"
                textSize = CorrodeTypography.Size.DISPLAY
                gravity = Gravity.CENTER
                setTextColor(0xFFFFFFFF.toInt())
                contentDescription = "Настройки"
                background = corrodeTileBackground(idleOpacity = 205, selectedOpacity = 220)
                setCardClickListener(this) { showSettingsDialog() }
            }
            titleRow.addView(settingsButton, FrameLayout.LayoutParams(dp(44), dp(40), Gravity.END or Gravity.CENTER_VERTICAL))
            header.addView(titleRow, LinearLayout.LayoutParams(-1, dp(44)))
        }
        // Здоровье и параметры базы отображаются только в HUD вкладки «База».
        if (page == "base") {
            val statsColumn = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER_VERTICAL or Gravity.START
                setPadding(dp(6), 0, 0, 0)
            }
            fun baseStatRow(value: String, iconName: String? = null, iconDescription: String = ""): LinearLayout =
                LinearLayout(this).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL or Gravity.START
                    if (iconName != null) {
                        val iconId = resources.getIdentifier(iconName, "drawable", packageName)
                        if (iconId != 0) {
                            addView(ImageView(this@MainActivity).apply {
                                setImageResource(iconId)
                                scaleType = ImageView.ScaleType.FIT_CENTER
                                contentDescription = iconDescription
                            }, LinearLayout.LayoutParams(dp(22), dp(22)).apply {
                                rightMargin = dp(6)
                            })
                        }
                    }
                    addView(label(value, CorrodeTypography.Size.TITLE, true, 0xFFB8D5D0.toInt()).apply {
                        gravity = Gravity.CENTER_VERTICAL or Gravity.START
                        maxLines = 1
                        isSingleLine = true
                        ellipsize = android.text.TextUtils.TruncateAt.END
                        setPadding(0, 0, 0, 0)
                    }, LinearLayout.LayoutParams(0, -1, 1f))
                }
            val benchLevel = store.workbenchLevel()
            statsColumn.addView(baseStatRow("Здоровье ${store.hp()}/100"), LinearLayout.LayoutParams(-1, dp(28)))
            statsColumn.addView(baseStatRow(
                if (benchLevel == 0) "Верстак —" else "Верстак Т$benchLevel"
            ), LinearLayout.LayoutParams(-1, dp(28)))
            statsColumn.addView(baseStatRow(
                "Хата в ${if (store.baseLevel() == "hqm") "МВК" else baseName(store.baseLevel())}",
                "icon_door_double_hinged_toptier",
                "Дверь МВК"
            ), LinearLayout.LayoutParams(-1, dp(28)))
            header.addView(statsColumn, LinearLayout.LayoutParams(-1, dp(84)))
        }
        updateStatus = label("", CorrodeTypography.Size.COMPACT, false, 0xFFB8D5D0.toInt()).apply {
            visibility = View.GONE
            setPadding(0, dp(3), 0, dp(1))
            maxLines = 3
        }
        val updateRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.END or Gravity.CENTER_VERTICAL
        }
        val updateButton = button("↻ Обновить", transparent = true) { checkForUpdates() }.apply {
            textSize = CorrodeTypography.Size.BODY
            minWidth = 0
            minimumWidth = 0
            minHeight = 0
            minimumHeight = 0
            setPadding(dp(8), 0, dp(8), 0)
            isSingleLine = true
            alpha = 0.8f
        }
        updateRow.addView(updateButton, LinearLayout.LayoutParams(dp(124), dp(36)))
        if (page == "island") {
            // Main-screen HUD: 44dp title row + 40dp update row = 84dp content height.
            header.addView(updateRow, LinearLayout.LayoutParams(-1, dp(40)))
        } else if (page == "craft") {
            // Workbench tiers are listed vertically, matching the Base HUD text scale.
            val craftHub = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER_VERTICAL or Gravity.START
                setPadding(dp(6), 0, dp(6), 0)
            }
            val bench = store.workbenchLevel()
            (1..3).forEach { tier ->
                craftHub.addView(label("Верстак Т$tier — ${if (bench >= tier) "Открыт" else "Закрыт"}", CorrodeTypography.Size.TITLE, true, 0xFFB8D5D0.toInt()).apply {
                    gravity = Gravity.CENTER_VERTICAL or Gravity.START
                    maxLines = 1
                    isSingleLine = true
                    setPadding(0, 0, 0, 0)
                }, LinearLayout.LayoutParams(-1, dp(28)))
            }
            header.addView(craftHub, LinearLayout.LayoutParams(-1, dp(84)))
        }
        // Верхний хаб: единая внешняя высота 104dp на всех вкладках и уровнях убежища.
        root.addView(header, LinearLayout.LayoutParams(-1, dp(104)))
        if (page == "island") {
            root.addView(updateStatus, LinearLayout.LayoutParams(-1, -2))
        }

        val nav = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(dp(4), dp(3), dp(4), dp(3))
            setBackgroundColor(Color.TRANSPARENT)
        }
        listOf("Остров" to "island", "Крафт" to "craft", "База" to "base").forEach { (title, key) ->
            val navButton = Button(this).apply {
                text = title
                isAllCaps = false
                textSize = CorrodeTypography.Size.TITLE
                setTextColor(0xFFFFFFFF.toInt())
                typeface = primaryUiTypeface
                gravity = Gravity.CENTER
                includeFontPadding = false
                isSingleLine = true
                minWidth = 0
                minimumWidth = 0
                minHeight = 0
                minimumHeight = 0
                setPadding(0, 0, 0, 0)
                background = corrodeNavBackground(page == key)
                setCardClickListener(this) {
                    mainScrollView?.scrollTo(0, 0)
                    page = key
                    if (key == "base") { baseSection = null; storageCategory = null; expandedEquipmentSide = null }
                    if (key == "craft") craftSection = null
                    render()
                }
            }
            nav.addView(navButton,
                LinearLayout.LayoutParams(0, dp(56), 1f).apply { setMargins(dp(2), 0, dp(2), 0) })
        }
        val previousScrollY = mainScrollView?.scrollY ?: 0
        val scroll = ScrollView(this)
        mainScrollView = scroll
        content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, 0, 0, dp(18))
        }
        scroll.addView(content)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        if (page == "island") {
            val backpackShortcutRow = tileRow().apply { gravity = Gravity.END }
            backpackShortcutRow.addView(View(this), LinearLayout.LayoutParams(0, dp(104), 2f))
            addCompactBagTile(backpackShortcutRow, "Рюкзак", "largebackpack", "", titleSize = 15f) {
                page = "base"
                baseSection = "inventory"
                storageSide = "inventory"
                storageCategory = "all"
                render()
            }
            addAdminMenuTile(backpackShortcutRow)
            root.addView(backpackShortcutRow, LinearLayout.LayoutParams(-1, dp(110)).apply {
                topMargin = dp(2)
                bottomMargin = dp(2)
            })
        }
        root.addView(nav, LinearLayout.LayoutParams(-1, dp(62)))
        val screen = SwipeFrameLayout(this) { direction -> switchPageBySwipe(direction) }
        screen.addView(root, FrameLayout.LayoutParams(-1, -1))
        screen.addView(SnowOverlay(this), FrameLayout.LayoutParams(-1, -1))
        messageNotice = null
        if (page == "island") {
            messageNotice = label("✉", CorrodeTypography.Size.DISPLAY, true, Color.WHITE).apply {
                gravity = Gravity.CENTER
                includeFontPadding = false
                background = GradientDrawable().apply {
                    setColor(0xE620292D.toInt())
                    cornerRadius = dp(9).toFloat()
                    setStroke(dp(1), 0xCC77868B.toInt())
                }
                isClickable = true
                isFocusable = true
                setCardClickListener(this) { showBattleMessages() }
            }
            updateBattleMessageNotice()
            // Компактная кнопка сообщений в левом верхнем углу хаба.
            screen.addView(messageNotice, FrameLayout.LayoutParams(dp(44), dp(44), Gravity.TOP or Gravity.LEFT).apply {
                leftMargin = dp(16)
                topMargin = dp(14)
            })
        }
        dropNotice = null
        dropNoticeTimer = null
        heliNotice = null
        heliNoticeTimer = null
        val eventStateForNotice = store.eventsSnapshot()
        val eventNow = System.currentTimeMillis() / 1000L
        fun eventNotice(imageRes: Int, title: String, timerText: String, accent: Int, action: () -> Unit): Pair<FrameLayout, TextView> {
            val timer = label(timerText, CorrodeTypography.Size.COMPACT, true, 0xFFFFD18B.toInt())
            val notice = FrameLayout(this).apply {
                background = GradientDrawable().apply {
                    setColor(0xED20292D.toInt())
                    cornerRadius = dp(9).toFloat()
                    setStroke(dp(1), accent)
                }
                isClickable = true
                isFocusable = true
                setCardClickListener(this) { action() }
                setPadding(dp(4), dp(4), dp(8), dp(4))
            }
            notice.addView(ImageView(this).apply {
                setImageResource(imageRes)
                scaleType = ImageView.ScaleType.CENTER_CROP
                contentDescription = title
            }, FrameLayout.LayoutParams(dp(42), dp(42), Gravity.START or Gravity.CENTER_VERTICAL))
            val textBox = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(50), 0, 0, 0)
                addView(label(title, CorrodeTypography.Size.COMPACT, true, Color.WHITE))
                addView(timer)
            }
            notice.addView(textBox, FrameLayout.LayoutParams(-1, -1))
            return notice to timer
        }
        if (page == "island" && eventStateForNotice.airdropActiveUntil > eventNow) {
            val remaining = eventStateForNotice.airdropActiveUntil - eventNow
            val pair = eventNotice(R.drawable.corrode_airdrop_event, "АИРДРОП",
                if (eventStateForNotice.airdropJoined) "ЗАРЕГИСТРИРОВАН · " + formatEventTime(remaining) else "РЕГИСТРАЦИЯ · " + formatEventTime(remaining),
                0xFFFF8738.toInt()) { showAirdropDetails() }
            dropNotice = pair.first
            dropNoticeTimer = pair.second
            screen.addView(pair.first, FrameLayout.LayoutParams(dp(176), dp(50), Gravity.TOP or Gravity.END).apply {
                topMargin = dp(10); rightMargin = dp(10)
            })
        }
        if (page == "island" && eventStateForNotice.heliActiveUntil > eventNow) {
            val remaining = eventStateForNotice.heliActiveUntil - eventNow
            val pair = eventNotice(R.drawable.corrode_heli_event, "БОЕВОЙ ВЕРТОЛЁТ",
                if (eventStateForNotice.heliShooting) "АТАКА · " + eventStateForNotice.heliHp + "/300 HP · " + formatEventTime(remaining) else "В НЕБЕ · " + formatEventTime(remaining),
                0xFF75A9C8.toInt()) { showHeliDetails() }
            heliNotice = pair.first
            heliNoticeTimer = pair.second
            screen.addView(pair.first, FrameLayout.LayoutParams(dp(176), dp(50), Gravity.TOP or Gravity.END).apply {
                topMargin = dp(66); rightMargin = dp(10)
            })
        }
        screenOverlay = screen
        if (dropNotice != null && !timerScheduled) {
            timerScheduled = true
            timerHandler.postDelayed(timerTick, 1000L)
        }
        setContentView(screen)
        scroll.post { scroll.scrollTo(0, previousScrollY.coerceAtMost(content.height - scroll.height).coerceAtLeast(0)) }

        when (page) {
            "bag" -> showBag()
            "craft" -> showCraft()
            "base" -> showBase()
            else -> showIsland()
        }
        startLiveTimers()
        if (pendingScreenEffects.isNotEmpty()) {
            val effects = pendingScreenEffects.toList()
            pendingScreenEffects.clear()
            screen.post {
                if (screen.isAttachedToWindow) effects.forEach { it() }
                else pendingScreenEffects.addAll(0, effects)
            }
        }
    }


    private fun addLiveTimer(
        target: LinearLayout,
        size: Float = 12f,
        bold: Boolean = true,
        color: Int = 0xFFEAF0F2.toInt(),
        textProvider: () -> String
    ) {
        val view = label(textProvider(), size, bold, color)
        target.addView(view)
        liveTimers.add(view to textProvider)
        if (!timerScheduled) { timerScheduled = true; timerHandler.postDelayed(timerTick, 250L) }
    }

    private fun startLiveTimers() {
        val furnaceActive = ::store.isInitialized && page == "base" && (store.furnaceSnapshot().burning || store.furnaceSnapshot(true).burning)
        if ((page == "island" || liveTimers.isNotEmpty() || dropNotice?.isAttachedToWindow == true || heliNotice?.isAttachedToWindow == true || furnaceActive) && !timerScheduled) {
            timerScheduled = true
            timerHandler.post(timerTick)
        }
    }

    private fun switchPageBySwipe(direction: Int) {
        val pages = listOf("island", "craft", "base")
        val current = pages.indexOf(page).takeIf { it >= 0 } ?: 0
        val next = (current + direction).coerceIn(0, pages.lastIndex)
        if (next == current) return
        page = pages[next]
        if (page == "base") {
            baseSection = null
            storageCategory = null
            expandedEquipmentSide = null
        }
        if (page == "craft") craftSection = null
        render()
    }

    private fun card(title: String, subtitle: String? = null, textured: Boolean = false, body: LinearLayout.() -> Unit) {
        val tones = intArrayOf(0xFF353D43.toInt(), 0xFF39413F.toInt(), 0xFF414044.toInt(), 0xFF45413D.toInt(), 0xFF3B4148.toInt())
        // Сохраняем прежнюю поверхность секции и переносим её в общий card shell.
        val sectionSurface = panel(tones[cardTone++ % tones.size]).background
        val box = CorrodeCard(this, sectionSurface, dp(14), dp(10)).apply {
            gravity = Gravity.TOP or Gravity.START
        }
        if (textured) {
            // Карточки всегда тёмные. Светлая текстура остаётся только на кнопках;
            // иконки и содержимое карточки не затрагиваются.
            corrodeCardTexture()?.let { bitmap ->
                box.background = android.graphics.drawable.LayerDrawable(arrayOf(
                    resources.getDrawable(R.drawable.panel_texture, theme),
                    tileTextureDrawable(bitmap, 190)
                ))
            }
        }
        box.addView(label(title, CorrodeTypography.Size.EMPHASIS, true))
        if (subtitle != null) box.addView(descriptionLabel(subtitle, CorrodeTypography.Size.COMPACT, false, 0xFF9FB2B8.toInt()))
        box.body()
        content.addView(box, LinearLayout.LayoutParams(-1, -2).apply {
            setMargins(0, dp(5), 0, dp(7))
        })
    }

    private fun addFarmTile(target: LinearLayout, title: String, resourceId: Int, onInfo: (() -> Unit)? = null, onTileClick: (() -> Unit)? = null, body: LinearLayout.() -> Unit) {
        // На главном экране плитка остаётся чисто визуальной: изображение и меню из трёх точек.
        val square = CorrodeCardFrame(this, corrodeRectTileBackground(), square = true).apply {
            clipToOutline = true
            isClickable = true
            isFocusable = true
            setCardClickListener(this) { if (onTileClick != null) onTileClick.invoke() else showFarmActions(title, body) }
        }
        square.addView(ImageView(this).apply {
            setImageResource(resourceId)
            scaleType = ImageView.ScaleType.CENTER_CROP
            setColorFilter(0x55000000, PorterDuff.Mode.SRC_ATOP)
            contentDescription = title
        }, FrameLayout.LayoutParams(-1, -1))
        val caption = TextView(this).apply {
            text = title
            textSize = CorrodeTypography.Size.EMPHASIS
            setTypeface(primaryUiTypeface, Typeface.BOLD)
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            maxLines = 2
            setPadding(dp(5), dp(7), dp(5), dp(7))
            background = GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                intArrayOf(0x0010181C, 0xDD10181C.toInt())
            )
        }
        square.addView(caption, FrameLayout.LayoutParams(-1, dp(38), Gravity.BOTTOM))
        // Таймер активной вылазки отображается прямо на плитке фарма.
        if (title == "Фарм") {
            val startedAt = store.farmStartedAt()
            if (startedAt > 0L) {
                val elapsedTimer = TextView(this).apply {
                    text = formatFarmElapsedTime(startedAt)
                    textSize = CorrodeTypography.Size.BODY
                    setTypeface(technicalTypeface, Typeface.BOLD)
                    setTextColor(Color.WHITE)
                    gravity = Gravity.CENTER
                    setPadding(dp(7), dp(4), dp(7), dp(4))
                    background = GradientDrawable().apply {
                        setColor(0xD910181C.toInt())
                        cornerRadius = dp(7).toFloat()
                        setStroke(dp(1), 0x667F969C)
                    }
                    contentDescription = "Время текущей вылазки"
                }
                square.addView(elapsedTimer, FrameLayout.LayoutParams(-2, -2, Gravity.TOP or Gravity.START).apply {
                    setMargins(dp(6), dp(6), 0, 0)
                })
                val timerText = { formatFarmElapsedTime(startedAt) }
                liveTimers.add(elapsedTimer to timerText)
                if (!timerScheduled) {
                    timerScheduled = true
                    timerHandler.postDelayed(timerTick, 250L)
                }
            }
        }
        if (farmTileClaimReady(title)) {
            square.addView(claimButton { claimFarmTile(title) }, FrameLayout.LayoutParams(-1, dp(30), Gravity.BOTTOM).apply {
                setMargins(dp(7), 0, dp(7), dp(44))
            })
        }
        if (onInfo != null) {
            val more = TextView(this).apply {
                text = "⋮"
                textSize = CorrodeTypography.Size.DISPLAY
                gravity = Gravity.CENTER
                setTextColor(0xFFF0F3F4.toInt())
                background = GradientDrawable().apply {
                    setColor(0xCC11191D.toInt())
                    cornerRadius = dp(9).toFloat()
                    setStroke(dp(1), 0x667F969C)
                }
                contentDescription = "Информация и требования"
                setCardClickListener(this) { onInfo() }
            }
            square.addView(more, FrameLayout.LayoutParams(dp(34), dp(34), Gravity.TOP or Gravity.END).apply {
                setMargins(0, dp(6), dp(6), 0)
            })
        }
        target.addView(square, LinearLayout.LayoutParams(0, -2, 1f).apply {
            setMargins(dp(3), dp(4), dp(3), dp(4))
        })
    }

    private fun farmTileClaimReady(title: String): Boolean {
        val now = System.currentTimeMillis() / 1000L
        return when (title) {
            "Фарм" -> store.farmStartedAt() > 0L && now - store.farmStartedAt() >= 10L
            "Фарм дороги" -> store.roadStartedAt() > 0L && now - store.roadStartedAt() >= 60L
            "Поход на РТ" -> store.radtownStartedAt() > 0L && now - store.radtownStartedAt() >= 180L
            "Водный фарм" -> store.underwaterStartedAt() > 0L && now - store.underwaterStartedAt() >= 60L
            else -> false
        }
    }

    private fun claimFarmTile(title: String) {
        when (title) {
            "Фарм" -> {
                // Перед возвратом обработать все уже наступившие точки разведки,
                // даже если приложение было закрыто в момент их наступления.
                while (store.processFarmScoutingTick() != null) { /* обработать пропущенные контрольные точки */ }
                val scouting = store.farmScoutingReport()
                val loot = store.claimFarm()
                render()
                if (store.farmStartedAt() == 0L) {
                    val reportLines = buildList {
                        add("Контрольных точек разведки пройдено: ${scouting.checkpoints}/4.")
                        val target = scouting.target
                        if (target == null) {
                            add("Маршрут прошёл без визуального контакта с чужими постройками.")
                            add("Разведданных для штаба пока нет. В следующий выход стоит сменить маршрут.")
                        } else {
                            add("Объект наблюдения: ${target.nickname}.")
                            add("Повторных визуальных контактов: ${target.sightings}.")
                            add(if (target.baseTier != null) "Материал стен определён: ${baseName(target.baseTier)}." else "Материал стен пока скрыт — требуется повторное наблюдение.")
                            add(if (target.isAlive) "По последним данным, база ещё активна." else "По последним данным, объект больше не активен.")
                        }
                    }
                    addBattleMessage("РАЗВЕДСВОДКА · ВОЗВРАЩЕНИЕ С ФАРМА", reportLines)
                    toast("🏠 Комфорт базы: здоровье восстановлено до 100%")
                    if (loot.isNotEmpty()) showLootFeed(loot)
                } else toast("Вылазка ещё не завершена")
            }
            "Фарм дороги" -> {
                val result = store.claimRoad()
                render()
                if (!result.attempted) toast(result.message)
                else {
                    toast("🏠 Возвращение на базу: комфорт восстановил здоровье до 100%")
                    if (result.battleStarted) showBattleReport(result.message, result.log, result.lootGained, result.lootLost) else showLootFeed(result.loot)
                }
            }
            "Поход на РТ" -> {
                val loot = store.claimRadtown()
                if (loot.isNotEmpty()) {
                    // render() пересоздаёт overlay, поэтому ставим анимацию в очередь экрана.
                    pendingScreenEffects += { showLootFeed(loot) }
                }
                render()
                if (loot.isEmpty()) toast("Не удалось получить добычу")
            }
            "Водный фарм" -> {
                val result = store.claimUnderwater()
                render()
                if (result == null) toast("Вылазка ещё не завершена")
                else { showLootFeed(result.first); if (result.second) showSharkEncounter(result.third) }
            }
        }
    }
    private fun showFarmPopup(title: String, body: LinearLayout): AlertDialog {
        val shell = CorrodeCard(this, GradientDrawable().apply {
            setColor(0xFF20292E.toInt())
            cornerRadius = dp(18).toFloat()
            setStroke(dp(1), 0x997D9299.toInt())
        }, dp(16), dp(14)).apply {
            gravity = Gravity.TOP or Gravity.START
        }
        val header = FrameLayout(this)
        val heading = TextView(this).apply {
            text = title
            textSize = CorrodeTypography.Size.EMPHASIS
            setTextColor(0xFFF2F5F5.toInt())
            setTypeface(null, Typeface.BOLD)
            maxLines = 2
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, 0, dp(38), dp(8))
        }
        header.addView(heading, FrameLayout.LayoutParams(-1, -2, Gravity.START or Gravity.CENTER_VERTICAL))
        val closeIcon = TextView(this).apply {
            text = "×"
            textSize = CorrodeTypography.Size.DISPLAY
            gravity = Gravity.CENTER
            setTextColor(0xFFDCE5E8.toInt())
            background = GradientDrawable().apply {
                setColor(0xFF354147.toInt())
                cornerRadius = dp(10).toFloat()
                setStroke(dp(1), 0x667F969C)
            }
        }
        header.addView(closeIcon, FrameLayout.LayoutParams(dp(34), dp(34), Gravity.END or Gravity.TOP))
        shell.addView(header, LinearLayout.LayoutParams(-1, -2))
        val separator = View(this).apply { setBackgroundColor(0x557F969C) }
        shell.addView(separator, LinearLayout.LayoutParams(-1, dp(1)).apply {
            topMargin = dp(4)
            bottomMargin = dp(8)
        })
        val scroll = ScrollView(this).apply {
            isFillViewport = false
            overScrollMode = View.OVER_SCROLL_IF_CONTENT_SCROLLS
            addView(body)
        }
        shell.addView(scroll, LinearLayout.LayoutParams(-1, -2).apply {
            weight = 1f
        })
        val dialog = AlertDialog.Builder(this).setView(shell).create()
        closeIcon.setOnClickListener { dialog.dismiss() }
        dialog.setOnShowListener {
            dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
            val available = resources.displayMetrics.widthPixels - dp(36)
            dialog.window?.setLayout(minOf(dp(360), available), -2)
        }
        dialog.show()
        return dialog
    }

    private fun showFarmActions(title: String, body: LinearLayout.() -> Unit) {
        val details = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(8), dp(4), dp(8), dp(4))
            body()
        }
        farmActionDialog = showFarmPopup(title, details)
    }

    private fun showFarmInfo(title: String, lines: List<String>) {
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(10), dp(4), dp(10), dp(4))
        }
        lines.forEach { body.addView(label(it, CorrodeTypography.Size.REPORT, false, 0xFFE1E9EC.toInt())) }
        farmActionDialog = showFarmPopup(title, body)
    }

    private fun showSharkEncounter(defended: Boolean) {
        val body = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(10), dp(8), dp(10), dp(6)) }
        val arena = FrameLayout(this).apply { background = GradientDrawable().apply { setColor(0xFF101A20.toInt()); cornerRadius = dp(9).toFloat(); setStroke(dp(1), 0x665F747B) } }
        body.addView(arena, LinearLayout.LayoutParams(-1, dp(174)).apply { bottomMargin = dp(10) })
        body.addView(label(if (defended) "Гарпун сработал! Акулу удалось отогнать. Дополнительное топливо получено." else "Опасная встреча под водой. Гарпуна не оказалось — дополнительная добыча не получена.", CorrodeTypography.Size.REPORT, true))
        android.app.AlertDialog.Builder(this).setTitle("ВСТРЕЧА ПОД ВОДОЙ").setView(body).setPositiveButton("Продолжить", null).show()
    }


    private fun tileRow(): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        setPadding(0, dp(1), 0, dp(1))
    }

    private fun workbenchIconDrawable(level: Int): Int {
        if (level <= 0) return 0
        val candidates = listOf(
            "workbench_t$level", "workbench_$level", "workbench$level",
            "workbench_tier_$level", "workbench_tier$level",
            "workbench_level_$level", "workbench_level$level",
            "workbench_t${level}_icon"
        )
        return candidates.asSequence()
            .map { resources.getIdentifier("icon_" + it, "drawable", packageName) }
            .firstOrNull { it != 0 } ?: 0
    }

    private fun baseDoorIconDrawable(): Int {
        val doorName = when (store.baseLevel()) {
            "twig", "wood" -> "door_double_hinged_wood"
            "stone", "metal" -> "door_double_hinged_metal"
            "hqm" -> "door_double_hinged_toptier"
            else -> "door_double_hinged_wood"
        }
        return resources.getIdentifier("icon_" + doorName, "drawable", packageName)
    }

    private fun addWorkbenchMenuTile(target: LinearLayout, tier: Int, title: String, detail: String, action: () -> Unit) {
        val tile = CorrodeCard(this, corrodeTileBackground(), dp(8), dp(7)).apply {
            isClickable = true
            isFocusable = true
            setCardClickListener(this) { action() }
        }
        val iconId = workbenchIconDrawable(tier)
        if (iconId != 0) {
            tile.addView(ImageView(this).apply {
                setImageResource(iconId)
                scaleType = ImageView.ScaleType.FIT_CENTER
                contentDescription = title
            }, LinearLayout.LayoutParams(-1, dp(80)))
        } else {
            tile.addView(ImageView(this).apply {
                setImageResource(R.drawable.ic_item_placeholder)
                scaleType = ImageView.ScaleType.FIT_CENTER
                contentDescription = title
            }, LinearLayout.LayoutParams(-1, dp(80)))
        }
        tile.addView(label(title, CorrodeTypography.Size.EMPHASIS, true).apply { gravity = Gravity.CENTER; maxLines = 2 })
        if (detail.isNotBlank()) tile.addView(descriptionLabel(detail, CorrodeTypography.Size.COMPACT, false, 0xFF9FB2B8.toInt()).apply { gravity = Gravity.CENTER; maxLines = 2 })
        target.addView(tile, LinearLayout.LayoutParams(0, dp(142), 1f).apply {
            setMargins(dp(4), dp(4), dp(4), dp(6))
        })
    }

    // Компактные плитки рюкзака используют общую пятиколоночную сетку.
    private fun addMenuTile(target: LinearLayout, title: String, iconName: String, detail: String, action: () -> Unit) {
        val tile = CorrodeCard(this, corrodeTileBackground(), dp(8), dp(8)).apply {
            isClickable = true; isFocusable = true; setCardClickListener(this) { action() }
        }
        val menuIcon = itemIconDrawable(iconName)
        tile.addView(ImageView(this).apply {
            setImageResource(if (menuIcon != 0) menuIcon else R.drawable.ic_item_placeholder)
            scaleType = ImageView.ScaleType.FIT_CENTER
            contentDescription = title
        }, LinearLayout.LayoutParams(-1, dp(76)))
        tile.addView(label(title, CorrodeTypography.Size.EMPHASIS, true).apply { gravity = Gravity.CENTER; maxLines = 2 })
        if (detail.isNotBlank()) tile.addView(descriptionLabel(detail, CorrodeTypography.Size.COMPACT, false, 0xFF9FB2B8.toInt()).apply { gravity = Gravity.CENTER; maxLines = 2 })
        target.addView(tile, LinearLayout.LayoutParams(0, dp(142), 1f).apply { setMargins(dp(4), dp(4), dp(4), dp(6)) })
    }

    private fun addImageMenuTile(target: LinearLayout, title: String, imageRes: Int, detail: String, action: () -> Unit) {
        val tile = CorrodeCard(this, corrodeTileBackground(), dp(8), dp(8)).apply {
            isClickable = true
            isFocusable = true
            setCardClickListener(this) { action() }
        }
        tile.addView(ImageView(this).apply {
            setImageResource(imageRes)
            scaleType = ImageView.ScaleType.FIT_CENTER
            contentDescription = title
        }, LinearLayout.LayoutParams(-1, dp(80)))
        tile.addView(label(title, CorrodeTypography.Size.EMPHASIS, true).apply { gravity = Gravity.CENTER; maxLines = 2 })
        if (detail.isNotBlank()) tile.addView(descriptionLabel(detail, CorrodeTypography.Size.COMPACT, false, 0xFF9FB2B8.toInt()).apply { gravity = Gravity.CENTER; maxLines = 2 })
        target.addView(tile, LinearLayout.LayoutParams(0, dp(142), 1f).apply {
            setMargins(dp(4), dp(4), dp(4), dp(6))
        })
    }

    private fun addAdminMenuTile(target: LinearLayout) {
        val outline = GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            cornerRadius = dp(13).toFloat()
            setColor(Color.TRANSPARENT)
            setStroke(dp(1), 0xDD000000.toInt())
        }
        val tile = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(dp(5), dp(5), dp(5), dp(5))
            background = android.graphics.drawable.LayerDrawable(arrayOf(corrodeTileBackground(), outline))
            isClickable = true
            isFocusable = true
            contentDescription = "Админ-меню"
            setCardClickListener(this) { showAdminMenu() }
        }
        tile.addView(TextView(this).apply {
            text = "⚙"
            textSize = CorrodeTypography.Size.HERO
            gravity = Gravity.CENTER
            setTextColor(0xFFFF8738.toInt())
        }, LinearLayout.LayoutParams(-1, dp(54)))
        tile.addView(label("АДМИН", CorrodeTypography.Size.COMPACT, true).apply { gravity = Gravity.CENTER })
        target.addView(tile, LinearLayout.LayoutParams(0, dp(104), 1f).apply {
            setMargins(dp(2), dp(2), dp(2), dp(3))
        })
    }

    private fun showAdminMenu() {
        lateinit var dialog: AlertDialog
        val actions = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(8), dp(12), dp(4))
        }
        fun addAdminAction(title: String, action: () -> Unit) {
            actions.addView(button(title) { dialog.dismiss(); action() }.apply {
                textSize = CorrodeTypography.Size.BODY
                minHeight = dp(48)
            }, LinearLayout.LayoutParams(-1, dp(50)).apply {
                bottomMargin = dp(8)
            })
        }
        addAdminAction("ВЫЗВАТЬ ДРОП") {
            val loot = store.adminAirdrop()
            render()
            showLootFeed(loot)
        }
        addAdminAction("ВЫЗВАТЬ ВЕРТОЛЁТ") {
            val loot = store.adminHelicopter()
            render()
            showLootFeed(loot)
        }
        addAdminAction("ВЫДАТЬ БОЛЬШУЮ ПЕЧЬ") {
            store.add("large_furnace", 1)
            render()
            toast("Большая печь добавлена в рюкзак")
        }
        val cardRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }
        listOf(
            Triple("keycard_green", "ЗЕЛЁНАЯ", 0xFF63B86A.toInt()),
            Triple("keycard_blue", "СИНЯЯ", 0xFF4D9BD8.toInt()),
            Triple("keycard_red", "КРАСНАЯ", 0xFFD95B55.toInt())
        ).forEach { (key, title, tint) ->
            val cardTile = CorrodeCard(this, corrodeTileBackground(), dp(5), dp(6), dp(6)).apply {
                gravity = Gravity.CENTER
                isClickable = true
                isFocusable = true
                contentDescription = "Выдать $title карту"
                setCardClickListener(this) {
                    store.add(key, 1)
                    render()
                    toast("$title карта добавлена в рюкзак")
                }
            }
            val iconId = itemIconDrawable(key)
            cardTile.addView(ImageView(this).apply {
                setImageResource(if (iconId != 0) iconId else R.drawable.ic_item_placeholder)
                scaleType = ImageView.ScaleType.FIT_CENTER
                contentDescription = "$title карта"
            }, LinearLayout.LayoutParams(-1, dp(54)))
            cardTile.addView(label(title, CorrodeTypography.Size.MICRO, true, tint).apply { gravity = Gravity.CENTER })
            cardRow.addView(cardTile, LinearLayout.LayoutParams(0, dp(88), 1f).apply {
                setMargins(dp(3), 0, dp(3), dp(8))
            })
        }
        actions.addView(cardRow, LinearLayout.LayoutParams(-1, dp(96)))
        addAdminAction("ПОХОД НА РТ БЕЗ КУЛДАУНА") {
            showAdminRadtownPicker()
        }
        addAdminAction("ПРОВЕРИТЬ АНИМАЦИЮ БОЯ") {
            val demoLog = listOf(
                "• Ты первым заметил противника и начал бой.",
                "Ты из АК-47: дал 2 хита (-31 HP). У Противника осталось 69 HP.",
                "Промах — хуй пойми куда целился! У тебя осталось 100 HP.",
                "Ты из охотничьего лука: дал голову! (-38 HP). У Противника осталось 31 HP.",
                "Противник: ударил кулаком. (-16 HP). У тебя осталось 84 HP.",
                "Медшприц: Ты восстановил 16 HP (теперь 100).",
                "Противник: дал голову кулаком! (-31 HP). У тебя осталось 0 HP.",
                "Ты проиграл. Осталось 0 HP."
            )
            showBattleReport("ТЕСТ АНИМАЦИИ БОЯ", demoLog)
        }
        addAdminAction("ПРОСТО БОЙ") {
            val result = store.adminPracticeFight()
            render()
            showBattleReport("ПРОСТО БОЙ", result.log, result.lootGained, result.lootLost)
        }
        addAdminAction("СКОПИРОВАТЬ PUSH-ТОКЕН") {
            val token = getSharedPreferences("corrode_push", MODE_PRIVATE)
                .getString("registered_rustore_token", null)
            if (token.isNullOrBlank()) {
                toast("Push-токен пока не получен. Проверь включение push-уведомлений и открой игру ещё раз.")
            } else {
                val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                clipboard.setPrimaryClip(android.content.ClipData.newPlainText("CORRODE RuStore Push token", token))
                toast("Push-токен скопирован")
            }
        }
        val adminScroll = ScrollView(this).apply {
            isFillViewport = true
            addView(actions)
        }
        dialog = AlertDialog.Builder(this)
            .setTitle("АДМИН-МЕНЮ")
            .setView(adminScroll)
            .setNegativeButton("ЗАКРЫТЬ", null)
            .create()
        dialog.show()
    }

    private fun showAdminRadtownPicker() {
        val cards = listOf(
            "keycard_green" to "🟩 Зелёная карта",
            "keycard_blue" to "🟦 Синяя карта",
            "keycard_red" to "🟥 Красная карта"
        )
        AlertDialog.Builder(this)
            .setTitle("ПОХОД НА РТ БЕЗ КУЛДАУНА")
            .setItems(cards.map { it.second }.toTypedArray()) { _, which ->
                val card = cards[which].first
                when (store.startRadtown(card, ignoreCooldown = true)) {
                    "started" -> { toast("☢️ Вход на РТ без ожидания кулдауна."); render() }
                    "danger" -> { render(); showRadiationAlert() }
                    "no_card" -> toast("Сначала выдай себе выбранную карту в админ-меню")
                    "busy" -> toast("Сначала заверши другую вылазку")
                    else -> toast("Не удалось начать поход на РТ")
                }
            }
            .setNegativeButton("ОТМЕНА", null)
            .show()
    }

    private fun addCompactBagTile(target: LinearLayout, title: String, iconName: String, detail: String, titleSize: Float = 11f, action: (() -> Unit)? = null) {
        val tile = CorrodeCard(this, corrodeTileBackground(), dp(4), dp(4)).apply {
            if (action != null) {
                isClickable = true
                isFocusable = true
                setCardClickListener(this) { action() }
            }
        }
        val iconId = itemIconDrawable(iconName.removePrefix("icon_"))
        tile.addView(ImageView(this).apply {
            setImageResource(if (iconId != 0) iconId else R.drawable.ic_item_placeholder)
            scaleType = ImageView.ScaleType.FIT_CENTER
            background = ColorDrawable(Color.TRANSPARENT)
            contentDescription = title
        }, LinearLayout.LayoutParams(-1, dp(52)))
        tile.addView(label(title, titleSize, true).apply {
            gravity = Gravity.CENTER
            maxLines = 2
            setPadding(0, dp(1), 0, 0)
        })
        if (detail.isNotBlank()) {
            tile.addView(descriptionLabel(detail, CorrodeTypography.Size.COMPACT, false, 0xFF9FB2B8.toInt()).apply {
                gravity = Gravity.CENTER
                maxLines = 1
                setPadding(0, 0, 0, 0)
            })
        }
        target.addView(tile, LinearLayout.LayoutParams(0, dp(104), 1f).apply {
            setMargins(dp(2), dp(2), dp(2), dp(3))
        })
    }

    private fun addBagGrid(target: LinearLayout, entries: List<Triple<String, String, String>>) {
        entries.chunked(5).forEach { group ->
            val row = tileRow()
            group.forEach { (title, icon, detail) -> addCompactBagTile(row, title, icon, detail) }
            repeat(5 - group.size) {
                row.addView(View(this), LinearLayout.LayoutParams(0, dp(104), 1f).apply {
                    setMargins(dp(2), dp(2), dp(2), dp(3))
                })
            }
            target.addView(row, LinearLayout.LayoutParams(-1, -2))
        }
    }

    private fun claimButton(action: () -> Unit): TextView =
        TextView(this).apply {
            text = "ЗАБРАТЬ"
            textSize = CorrodeTypography.Size.COMPACT
            setTypeface(primaryUiTypeface, Typeface.BOLD)
            setTextColor(0xFFFFC184.toInt())
            gravity = Gravity.CENTER
            isAllCaps = false
            isClickable = true
            isFocusable = true
            background = if (page == "craft" || page == "base") {
                corrodeTileBackground(idleOpacity = 220, selectedOpacity = 235)
            } else GradientDrawable().apply {
                setColor(Color.TRANSPARENT)
                cornerRadius = dp(7).toFloat()
                setStroke(dp(1).coerceAtLeast(1), 0xCC000000.toInt())
            }
            setPadding(dp(5), 0, dp(5), 0)
            setCardClickListener(this) { action() }
        }

    private fun addCompactButton(target: LinearLayout, text: String, iconName: String? = null, action: () -> Unit) {
        target.addView(button(text) { action() }.apply {
            val iconId = iconName?.let { itemIconDrawable(it) } ?: 0
            if (iconId != 0) {
                val icon = texturedIconDrawable(iconId)
                icon.setBounds(0, 0, dp(18), dp(18))
                setCompoundDrawablesRelative(icon, null, null, null)
                compoundDrawablePadding = dp(6)
            }
            textSize = CorrodeTypography.Size.BODY
            minWidth = 0
            minimumWidth = 0
            minHeight = dp(30)
            minimumHeight = dp(30)
            setPadding(dp(5), 0, dp(5), 0)
        }, LinearLayout.LayoutParams(-1, dp(32)).apply { setMargins(0, dp(3), 0, dp(2)) })
    }

    private fun addInfoTile(target: LinearLayout, title: String, iconName: String, detail: String) {
        val tile = CorrodeCard(this, corrodeTileBackground(), dp(4), dp(4))
        val iconId = itemIconDrawable(iconName)
        tile.addView(ImageView(this).apply {
            setImageResource(if (iconId != 0) iconId else R.drawable.ic_item_placeholder)
            scaleType = ImageView.ScaleType.FIT_CENTER
            background = ColorDrawable(Color.TRANSPARENT)
            contentDescription = title
        }, LinearLayout.LayoutParams(-1, dp(52)))
        tile.addView(label(title, CorrodeTypography.Size.COMPACT, true).apply { gravity = Gravity.CENTER; maxLines = 2 })
        tile.addView(descriptionLabel(detail, CorrodeTypography.Size.MICRO, false, 0xFF9FB2B8.toInt()).apply { gravity = Gravity.CENTER; maxLines = 2 })
        target.addView(tile, LinearLayout.LayoutParams(0, dp(104), 1f).apply {
            setMargins(dp(2), dp(2), dp(2), dp(3))
        })
    }

    private fun addActionTile(
        target: LinearLayout,
        title: String,
        iconName: String,
        detail: String,
        actionText: String,
        fullWidth: Boolean = false,
        detailSize: Float = CorrodeTypography.Size.MICRO,
        action: () -> Unit
    ) {
        // Высота карточки увеличена отдельно от инвентаря: кнопке действия нужно место под текстом.
        val tile = CorrodeCard(this, corrodeTileBackground(), dp(4), dp(3), dp(4))
        val iconId = itemIconDrawable(iconName)
        tile.addView(ImageView(this).apply {
            setImageResource(if (iconId != 0) iconId else R.drawable.ic_item_placeholder)
            scaleType = ImageView.ScaleType.FIT_CENTER
            background = ColorDrawable(Color.TRANSPARENT)
            contentDescription = title
        }, LinearLayout.LayoutParams(-1, dp(54)))
        tile.addView(label(title, CorrodeTypography.Size.COMPACT, true).apply {
            gravity = Gravity.CENTER
            maxLines = 2
            setPadding(0, 0, 0, 0)
        })
        tile.addView(descriptionLabel(detail, detailSize, false, 0xFF9FB2B8.toInt()).apply {
            gravity = Gravity.CENTER
            maxLines = 2
            setPadding(0, 0, 0, 0)
        })
        tile.addView(button(actionText) { action() }.apply {
            if (iconId != 0) {
                val actionIcon = resources.getDrawable(iconId, theme).mutate()
                actionIcon.setBounds(0, 0, dp(14), dp(14))
                setCompoundDrawablesRelative(actionIcon, null, null, null)
                compoundDrawablePadding = dp(4)
            }
            textSize = CorrodeTypography.Size.COMPACT
            minWidth = 0
            minimumWidth = 0
            minHeight = dp(28)
            minimumHeight = dp(28)
            setPadding(dp(2), 0, dp(2), 0)
        }, LinearLayout.LayoutParams(-1, dp(30)).apply { setMargins(0, dp(3), 0, 0) })
        val tileParams = if (fullWidth) {
            LinearLayout.LayoutParams(-1, dp(132))
        } else {
            LinearLayout.LayoutParams(0, dp(132), 1f)
        }
        target.addView(tile, tileParams.apply {
            setMargins(dp(2), dp(2), dp(2), dp(3))
        })
    }

    private fun addGridRow(target: LinearLayout, vararg cells: (LinearLayout) -> Unit) {
        val row = tileRow()
        cells.forEach { it(row) }
        repeat((5 - cells.size).coerceAtLeast(0)) {
            row.addView(View(this), LinearLayout.LayoutParams(0, dp(132), 1f).apply {
                setMargins(dp(2), dp(2), dp(2), dp(3))
            })
        }
        target.addView(row, LinearLayout.LayoutParams(-1, -2))
    }

    private fun note(text: String) {
        content.addView(label(text, CorrodeTypography.Size.REPORT, false, 0xFFCFDADD.toInt()))
    }

    private fun addIconLine(target: LinearLayout, iconName: String, title: String, amount: Int) {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(4), dp(3), dp(4), dp(3))
        }
        val image = ImageView(this).apply {
            background = null
            setPadding(0, 0, 0, 0)
            setBackgroundColor(Color.TRANSPARENT)
        }
        val resourceId = itemIconDrawable(iconName)
        image.setImageResource(if (resourceId != 0) resourceId else R.drawable.ic_item_placeholder)
        image.scaleType = ImageView.ScaleType.FIT_CENTER
        row.addView(image, LinearLayout.LayoutParams(dp(48), dp(48)).apply {
            setMargins(0, 0, dp(8), 0)
        })
        row.addView(label("$title: $amount", CorrodeTypography.Size.REPORT, true), LinearLayout.LayoutParams(0, -2, 1f))
        target.addView(row, LinearLayout.LayoutParams(0, -2, 1f))
    }

    private fun action(text: String, iconName: String? = null, callback: () -> Unit) {
        content.addView(button(text) { callback() }.apply {
            val iconId = iconName?.let { itemIconDrawable(it) } ?: 0
            if (iconId != 0) {
                val icon = resources.getDrawable(iconId, theme).mutate()
                icon.setBounds(0, 0, dp(20), dp(20))
                setCompoundDrawablesRelative(icon, null, null, null)
                compoundDrawablePadding = dp(8)
            }
        }, LinearLayout.LayoutParams(-1, dp(50)).apply {
            setMargins(0, dp(5), 0, dp(5))
        })
    }

    private fun showIsland() {
        content.addView(TextView(this).apply {
            text = "Ты на острове. Здесь начинается твоя история.\nСобирай материалы, развивай убежище и готовься к вылазкам."
            textSize = CorrodeTypography.Size.REPORT
            setTextColor(0xFFD0D8DA.toInt())
            typeface = Typeface.create("serif", Typeface.NORMAL)
            gravity = Gravity.CENTER
            letterSpacing = 0.035f
            setLineSpacing(dp(2).toFloat(), 1.05f)
            setPadding(dp(12), dp(3), dp(12), dp(9))
        }, LinearLayout.LayoutParams(-1, -2).apply {
            setMargins(0, dp(1), 0, dp(3))
        })

        val farmRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(0, dp(2), 0, dp(2))
        }
        addFarmTile(farmRow, "Фарм", R.drawable.corrode_farm_tile, onInfo = { showFarmInfo("ФАРМ · ДОБЫЧА В МИНУТУ", listOf("Дерево: 110–140", "Камень: 80–110", "Металлическая руда: 35–55", "Серная руда: 60–95", "Ткань: 12–20", "МВК-руда: примерно 0,29 за минуту (1 за 3,5 мин.)")) }) {
            addView(label("Добыча материалов", CorrodeTypography.Size.BODY, false, 0xFF9FB2B8.toInt()))
            val started = store.farmStartedAt()
            if (started == 0L) {
                if (store.roadStartedAt() > 0L || store.radtownStartedAt() > 0L || store.radDeadline() > 0L) {
                    addView(label("Сначала вернись с текущей вылазки", CorrodeTypography.Size.BODY, true, 0xFFD8B58A.toInt()))
                } else {
                    addCompactButton(this, "Начать сбор", "pickaxe") {
                        if (!store.startFarm()) toast("Сначала заверши текущую вылазку")
                        render()
                    }
                    val searchReady = store.farmSearchReadyAt()
                    if (searchReady > System.currentTimeMillis() / 1000L) {
                        addLiveTimer(this, 12f, true) { "⏳ Искать фармилу через ${(searchReady - System.currentTimeMillis() / 1000L).coerceAtLeast(0L)} сек." }
                        this.getChildAt(childCount - 1).isEnabled = false
                    } else {
                        addCompactButton(this, "Искать фармилу", "targeting_computer") {
                            val result = store.searchFarmer()
                            render()
                            if (result.battleStarted) {
                                showBattleReport(result.message, result.log, result.lootGained, result.lootLost)
                            } else toast(result.message)
                        }
                    }
                    addView(label("Выбери вылазку: сбор ресурсов или поиск фармилы.", CorrodeTypography.Size.COMPACT, false, 0xFF9FB2B8.toInt()))
                }
            } else {
                val elapsed = ((System.currentTimeMillis() / 1000L) - started).coerceIn(0L, 3600L)
                val nowSeconds = System.currentTimeMillis() / 1000L
                val searchReady = store.farmSearchReadyAt()
                addLiveTimer(this, 12f, true) {
                    val seconds = ((System.currentTimeMillis() / 1000L) - started).coerceIn(0L, 3600L)
                    "Сбор: ${seconds / 60} мин. ${seconds % 60} сек."
                }
                addCompactButton(this, "Поиск недоступен во время фарма") { }
                this.getChildAt(childCount - 1).isEnabled = false
            }
        }
        addFarmTile(farmRow, "Фарм дороги", R.drawable.corrode_road_tile, onInfo = { showFarmInfo("ДОРОГА · СРЕДНЯЯ ДОБЫЧА ЗА ВЫЛАЗКУ", listOf("Скрап: 15–30", "Ткань: 10–25", "Топливо: 5–15", "Шанс зелёной карты: 15%", "Шанс противогаза: 10%", "Шанс акваланга: 10%")) }) {
            addView(label("Вылазка на дорогу", CorrodeTypography.Size.BODY, false, 0xFF9FB2B8.toInt()))
            val now = System.currentTimeMillis() / 1000L
            val started = store.roadStartedAt()
            val readyAt = store.roadReadyAt()
            if (started > 0L) {
                val elapsed = (now - started).coerceAtLeast(0L)
                val remaining = (60L - elapsed).coerceAtLeast(0L)
                if (remaining > 0L) {
                    addLiveTimer(this, 12f, true) { "До возврата: ${(60L - (System.currentTimeMillis() / 1000L - started)).coerceAtLeast(0L)} сек." }
                    addView(label("Бочки ещё собираются", CorrodeTypography.Size.COMPACT, false, 0xFF9FB2B8.toInt()))
                } else {
                    addView(label("Вылазка завершена", CorrodeTypography.Size.BODY, true))
                }
            } else if (store.farmStartedAt() > 0L || store.radtownStartedAt() > 0L || store.radDeadline() > 0L) {
                addView(label("Сначала вернись с текущей вылазки", CorrodeTypography.Size.BODY, true, 0xFFD8B58A.toInt()))
            } else if (readyAt > now) {
                addLiveTimer(this, 12f, true) { "Отдых: ${(readyAt - System.currentTimeMillis() / 1000L).coerceAtLeast(0L)} сек." }
            } else {
                addCompactButton(this, "🚙 В путь · 1 мин.") {
                    if (!store.startRoad()) toast("Сначала заверши текущую вылазку или дождись окончания отдыха")
                    render()
                }
                addView(label("Скрап, ткань, топливо и редкие находки", CorrodeTypography.Size.COMPACT, false, 0xFF9FB2B8.toInt()))
            }
        }
        addFarmTile(farmRow, "Поход на РТ", R.drawable.corrode_radtown_tile, onInfo = { showFarmInfo("РТ · ШАНСЫ РЕДКОГО ЛУТА", listOf("ЗЕЛЁНАЯ: синяя карта — гарантированно; дорожные знаки — 1–2.", "СИНЯЯ: красная карта — гарантированно; корпус ПЭ/СМГ — по 50% (хотя бы один гарантирован); акваланг — 25%.", "КРАСНАЯ: корпус винтовки — 40%; С4 — 10%; ракета — 15% при невыпадении С4; большая печь — 25%.")) }) {
            addView(label("Цветные комнаты и военные ящики", CorrodeTypography.Size.BODY, false, 0xFF9FB2B8.toInt()))
            val now = System.currentTimeMillis() / 1000L
            val dangerUntil = store.radDeadline()
            val started = store.radtownStartedAt()
            val readyAt = store.radtownReadyAt()
            if (dangerUntil > 0L) {
                val left = (dangerUntil - now).coerceAtLeast(0L)
                addLiveTimer(this, 12f, true, 0xFFFF7777.toInt()) { "☢️ Радиация! Осталось: ${(dangerUntil - System.currentTimeMillis() / 1000L).coerceAtLeast(0L)} сек." }
                addCompactButton(this, "Срочно вернуться на базу", "door_double_hinged_wood") {
                    if (store.escapeRadiation()) toast("Успел! Но в панике потерял карту.")
                    else { store.failRadiation(); toast("☠️ Время вышло. Персонаж погиб от радиации.") }
                    render()
                }
            } else if (started > 0L) {
                val elapsed = (now - started).coerceAtLeast(0L)
                val remaining = (180L - elapsed).coerceAtLeast(0L)
                addLiveTimer(this, 12f, true) {
                    val leftNow = (180L - (System.currentTimeMillis() / 1000L - started)).coerceAtLeast(0L)
                    if (leftNow > 0L) "До возвращения: $leftNow сек." else "Вылазка завершена"
                }
            } else if (readyAt > now) {
                addLiveTimer(this, 12f, true) { "РТ восстанавливается: ${(readyAt - System.currentTimeMillis() / 1000L).coerceAtLeast(0L)} сек." }
            } else {
                addView(label(if (store.amount("hazmat") > 0) "☣️ Противогаз найден — можно входить" else "⚠️ Противогаза нет. Вход запустит 10-секундную тревогу!", CorrodeTypography.Size.COMPACT, true,
                    if (store.amount("hazmat") > 0) 0xFF9FB2B8.toInt() else 0xFFFFB45C.toInt()))
                val cards = listOf(
                    "keycard_green" to "🟩 Войти с зелёной картой",
                    "keycard_blue" to "🟦 Войти с синей картой",
                    "keycard_red" to "🟥 Войти с красной картой"
                )
                var hasCard = false
                cards.forEach { (key, title) ->
                    if (store.amount(key) > 0) {
                        hasCard = true
                        addCompactButton(this, title, key) { enterRadtown(key) }
                    }
                }
                if (!hasCard) addView(label("Нужна зелёная, синяя или красная карта.", CorrodeTypography.Size.COMPACT, false, 0xFF9FB2B8.toInt()))
            }
        }
        val underwaterRow = tileRow()
        addFarmTile(underwaterRow, "Водный фарм", R.drawable.corrode_underwater_tile, onInfo = {
            showFarmInfo("ПОДВОДНЫЙ ФАРМ · ЗА ВЫЛАЗКУ", listOf("Скрап: 30–60", "Ткань: 20–50", "Топливо: 15–45"))
        }) {
            addView(label("Вылазка на 1 минуту · нужен акваланг", CorrodeTypography.Size.BODY, false, 0xFF9FB2B8.toInt()))
            val now = System.currentTimeMillis() / 1000L
            val started = store.underwaterStartedAt()
            val ready = store.underwaterReadyAt()
            if (started > 0L) {
                addLiveTimer(this, 12f, true) { "До возвращения: " + (60L - (System.currentTimeMillis() / 1000L - started)).coerceAtLeast(0L) + " сек." }
            } else if (ready > now) {
                addLiveTimer(this, 12f, true) { "Отдых: " + (store.underwaterReadyAt() - System.currentTimeMillis() / 1000L).coerceAtLeast(0L) + " сек." }
            } else if (store.amount("diving_tank") <= 0) {
                addView(label("Для входа нужен акваланг.", CorrodeTypography.Size.COMPACT, true, 0xFFFFB45C.toInt()))
            } else {
                addCompactButton(this, "🤿 Начать подводный фарм") {
                    when (store.startUnderwater()) {
                        "started" -> toast("Водная вылазка началась")
                        "no_tank" -> toast("Нужен акваланг")
                        "cooldown" -> toast("Водный фарм ещё восстанавливается")
                        else -> toast("Сначала заверши текущую вылазку")
                    }
                    render()
                }
            }
        }
        // RAID занимает третью ячейку этой строки: размер совпадает с плитками активностей.
        // Список открывается сразу по нажатию и содержит только сохранённые результаты разведки.
        addFarmTile(underwaterRow, "РЕЙД", R.drawable.raid_card, onTileClick = {
            showRaidHeadquarters()
        }) { }
        repeat(1) { underwaterRow.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f).apply { setMargins(dp(3), 0, dp(3), 0) }) }
        content.addView(farmRow, LinearLayout.LayoutParams(-1, -2).apply {
            setMargins(0, dp(3), 0, dp(5))
        })
        content.addView(underwaterRow, LinearLayout.LayoutParams(-1, -2).apply { setMargins(0, dp(3), 0, dp(5)) })

    }

    private fun showRaidHeadquarters() {
        val targets = store.raidTargets()
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(8), dp(12), dp(8))
        }
        if (targets.isEmpty()) {
            body.addView(label("Ты пока никого не видел.", CorrodeTypography.Size.EMPHASIS, true, 0xFFE1E9EC.toInt()))
            body.addView(label("Во время фарма ещё не удалось обнаружить ни одной чужой базы. Когда разведка найдёт цель, она появится здесь автоматически.", CorrodeTypography.Size.BODY, false, 0xFF9FB2B8.toInt()))
        } else {
            body.addView(label("Обнаруженные во время фарма базы: ${targets.size}", CorrodeTypography.Size.BODY, true, 0xFFB8D5D0.toInt()))
            targets.forEach { target ->
                val material = when (target.baseTier) {
                    "twig" -> "Соломенная"
                    "wood" -> "Деревянная"
                    "stone" -> "Каменная"
                    "metal" -> "Железная"
                    "hqm" -> "МВК"
                    else -> "Материал стен пока неизвестен"
                }
                val entry = CorrodeCard(this, GradientDrawable().apply {
                    setColor(0x553C494F)
                    cornerRadius = dp(10).toFloat()
                    setStroke(dp(1), 0x557F9298)
                }, dp(10), dp(8)).apply {
                    gravity = Gravity.TOP or Gravity.START
                }
                entry.addView(label(target.nickname, CorrodeTypography.Size.EMPHASIS, true, 0xFFF2F5F5.toInt()))
                entry.addView(label(material, CorrodeTypography.Size.BODY, false, 0xFFB8C7CB.toInt()))
                entry.addView(label("Повторных обнаружений: ${target.sightings}", CorrodeTypography.Size.COMPACT, false, 0xFF9FB2B8.toInt()))
                entry.addView(label(if (target.isAlive) "Цель активна" else "База уже разграблена",
                    CorrodeTypography.Size.COMPACT, true, if (target.isAlive) 0xFF9CC7A5.toInt() else 0xFFD49A8F.toInt()))
                if (target.baseTier != null && target.isAlive) {
                    addCompactButton(entry, "💥 РЕЙД") {
                        val result = store.performRaid(target.npcId)
                        farmActionDialog?.dismiss()
                        render()
                        showRaidResult(result)
                    }
                } else if (!target.isAlive) {
                    entry.addView(label("Повторный штурм недоступен", CorrodeTypography.Size.COMPACT, false, 0xFF9FB2B8.toInt()))
                } else {
                    entry.addView(label("Повторно просканируй базу, чтобы открыть рейд.", CorrodeTypography.Size.COMPACT, false, 0xFFE0B47A.toInt()))
                }
                body.addView(entry, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(7) })
            }
        }
        farmActionDialog = showFarmPopup("RAID · РАЗВЕДАННЫЕ БАЗЫ", body)
    }

    private fun showRaidResult(result: GameStore.RaidResult) {
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(8), dp(12), dp(8))
        }
        body.addView(label(when { result.success -> "💥 РЕЙД УСПЕШЕН"; result.defended -> "🛡 АТАКА ОТБИТА"; else -> "⚠️ РЕЙД НЕВОЗМОЖЕН" },
            CorrodeTypography.Size.EMPHASIS, true, if (result.success) 0xFF9BD2AC.toInt() else 0xFFE0B47A.toInt()))
        body.addView(label(result.message, CorrodeTypography.Size.REPORT, false, 0xFFE1E9EC.toInt()))
        if (result.loot.isNotEmpty()) {
            body.addView(label("ДОБЫЧА", CorrodeTypography.Size.BODY, true, 0xFFB8D5D0.toInt()).apply {
                setPadding(0, dp(10), 0, dp(5))
            })
            result.loot.forEach { (item, count) ->
                val row = LinearLayout(this).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    setPadding(dp(6), dp(5), dp(6), dp(5))
                }
                val icon = itemIconDrawable(item)
                row.addView(ImageView(this).apply {
                    setImageResource(if (icon != 0) icon else R.drawable.ic_item_placeholder)
                    scaleType = ImageView.ScaleType.FIT_CENTER
                    contentDescription = resourceName(item)
                }, LinearLayout.LayoutParams(dp(34), dp(34)))
                row.addView(label("${resourceName(item)}  ×$count", CorrodeTypography.Size.REPORT, true, 0xFF9BD2AC.toInt()).apply {
                    setPadding(dp(8), 0, 0, 0)
                })
                body.addView(row, LinearLayout.LayoutParams(-1, -2))
            }
        }
        farmActionDialog = showFarmPopup("РЕЗУЛЬТАТ РЕЙДА", body)
    }

    private fun enterRadtown(card: String) {
        when (store.startRadtown(card)) {
            "started" -> { toast("☢️ Вход на РТ. Противогаз проверен, карта использована."); render() }
            "danger" -> { render(); showRadiationAlert() }
            "no_card" -> toast("Этой карты нет в рюкзаке")
            "cooldown" -> toast("РТ ещё восстанавливается")
            "busy" -> toast("Сначала заверши другую вылазку")
            else -> toast("Не удалось начать вылазку")
        }
    }

    private fun showRadiationAlert() {
        val deadline = store.radDeadline()
        if (deadline <= 0L || radiationDialogOpen) return
        radiationDialogOpen = true
        val tickerHandlers = mutableListOf<Handler>()
        val dialog = android.app.AlertDialog.Builder(this)
            .setTitle("☢️ РАДИАЦИОННАЯ ТРЕВОГА")
            .setMessage("Ты вломился на РТ без противогаза. У тебя 10 секунд, чтобы свалить обратно на базу. Иначе персонаж погибнет от радиации, а рюкзак будет потерян.")
            .setCancelable(false)
            .setPositiveButton("🏃 БЫСТРО НА БАЗУ", null)
            .create()
        dialog.setOnShowListener {
            dialog.getButton(android.app.AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                if (store.escapeRadiation()) {
                    dialog.dismiss()
                    toast("Успел! Карту выронил в панике.")
                    render()
                } else {
                    store.failRadiation()
                    dialog.dismiss()
                    toast("☠️ Время вышло. Персонаж погиб от радиации.")
                    render()
                }
            }
        }
        dialog.show()
        val timer = object : CountDownTimer(((deadline - System.currentTimeMillis() / 1000L).coerceAtLeast(0L)) * 1000L, 250L) {
            override fun onTick(millisUntilFinished: Long) {
                if (dialog.isShowing) dialog.setMessage("Ты вломился на РТ без противогаза. Осталось ${(millisUntilFinished + 999L) / 1000L} сек. Беги на базу, пока не поздно!")
            }
            override fun onFinish() {
                if (dialog.isShowing) {
                    store.failRadiation()
                    dialog.dismiss()
                    toast("☠️ Время вышло. Персонаж погиб от радиации.")
                    render()
                }
            }
        }
        dialog.setOnDismissListener {
            timer.cancel()
            radiationDialogOpen = false
        }
        timer.start()
    }

    private fun showBag() {
        if (storageCategory != null) { showStorageCategory(); return }
        addStoragePanel("inventory", "Рюкзак", "Предметов: ${store.inventory().values.sum()}") 
        card("Склад базы", "Открой вкладку «База», чтобы увидеть склад.") {
            addCompactButton(this, "Открыть склад базы", "largebackpack") { page = "base"; render() }
        }
    }

    private fun addCraftCardRow(
        target: LinearLayout,
        recipes: List<CraftRecipe>,
        actionFor: (CraftRecipe) -> String,
        onAction: (CraftRecipe, Int) -> Unit
    ) {
        recipes.chunked(4).forEach { group ->
            val row = tileRow()
            group.forEach { recipe ->
                val tile = CorrodeCard(this, corrodeTileBackground(), dp(2), dp(3), dp(3)).apply {
                    gravity = Gravity.TOP
                }
                val icon = itemIconDrawable(recipe.id).takeIf { it != 0 } ?: R.drawable.ic_item_placeholder
                tile.addView(ImageView(this).apply {
                    setImageResource(icon)
                    scaleType = ImageView.ScaleType.FIT_CENTER
                    adjustViewBounds = true
                    contentDescription = recipe.name
                }, LinearLayout.LayoutParams(-1, dp(36)))
                tile.addView(label(recipe.name, CorrodeTypography.Size.MICRO, true).apply {
                    gravity = Gravity.CENTER
                    maxLines = 2
                    minLines = 1
                }, LinearLayout.LayoutParams(-1, dp(20)))
                val cost = recipe.cost.entries.joinToString(" · ") { "${it.value} ${resourceName(it.key)}" }
                tile.addView(label(cost, CorrodeTypography.Size.MICRO, false, 0xFF9FB2B8.toInt()).apply {
                    gravity = Gravity.CENTER
                    maxLines = 2
                    setPadding(dp(2), 0, dp(2), 0)
                }, LinearLayout.LayoutParams(-1, dp(28)))
                tile.addView(View(this), LinearLayout.LayoutParams(-1, 0, 1f))
                if (actionFor(recipe) == "ИЗУЧИТЬ" || actionFor(recipe) == "ЗАКРЫТО") {
                    tile.addView(button(actionFor(recipe)) { onAction(recipe, 1) }.apply {
                        textSize = CorrodeTypography.Size.MICRO
                        minWidth = 0
                        minimumWidth = 0
                        minHeight = dp(26)
                        minimumHeight = dp(26)
                        setPadding(dp(1), 0, dp(1), 0)
                    }, LinearLayout.LayoutParams(-1, dp(28)))
                } else {
                    tile.addView(label("КОЛИЧЕСТВО", CorrodeTypography.Size.MICRO, true, 0xFF9FB2B8.toInt()).apply {
                        gravity = Gravity.CENTER
                    }, LinearLayout.LayoutParams(-1, dp(12)))
                    val quantities = LinearLayout(this).apply {
                        orientation = LinearLayout.HORIZONTAL
                        gravity = Gravity.CENTER
                    }
                    listOf(1, 10, 100).forEach { amount ->
                        quantities.addView(button("×$amount") { onAction(recipe, amount) }.apply {
                            textSize = CorrodeTypography.Size.MICRO
                            minWidth = 0
                            minimumWidth = 0
                            minHeight = dp(27)
                            minimumHeight = dp(27)
                            setPadding(0, 0, 0, 0)
                        }, LinearLayout.LayoutParams(0, dp(28), 1f).apply {
                            setMargins(dp(1), 0, dp(1), 0)
                        })
                    }
                    tile.addView(quantities, LinearLayout.LayoutParams(-1, dp(27)))
                }
                row.addView(tile, LinearLayout.LayoutParams(0, dp(132), 1f).apply {
                    setMargins(dp(1), dp(2), dp(1), dp(3))
                })
            }
            repeat(4 - group.size) { row.addView(View(this), LinearLayout.LayoutParams(0, dp(132), 1f)) }
            target.addView(row, LinearLayout.LayoutParams(-1, -2))
        }
    }

    private fun addCraftActionTile(
        target: LinearLayout,
        title: String,
        iconName: String,
        detail: String,
        onCraft: (Int) -> Unit
    ) {
        val tile = CorrodeCard(this, corrodeTileBackground(), dp(4), dp(3), dp(4)).apply {
            gravity = Gravity.CENTER
        }
        val iconId = itemIconDrawable(iconName)
        tile.addView(ImageView(this).apply {
            setImageResource(if (iconId != 0) iconId else R.drawable.ic_item_placeholder)
            scaleType = ImageView.ScaleType.FIT_CENTER
            contentDescription = title
        }, LinearLayout.LayoutParams(-1, dp(54)))
        tile.addView(label(title, CorrodeTypography.Size.COMPACT, true).apply { gravity = Gravity.CENTER; maxLines = 2 })
        tile.addView(descriptionLabel(detail, CorrodeTypography.Size.MICRO, false, 0xFF9FB2B8.toInt()).apply {
            gravity = Gravity.CENTER
            maxLines = 2
        })
        tile.addView(View(this), LinearLayout.LayoutParams(-1, 0, 1f))
        tile.addView(label("КОЛИЧЕСТВО", CorrodeTypography.Size.MICRO, true, 0xFF9FB2B8.toInt()).apply { gravity = Gravity.CENTER })
        val quantities = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }
        listOf(1, 10, 100).forEach { amount ->
            quantities.addView(button("×$amount") { onCraft(amount) }.apply {
                textSize = CorrodeTypography.Size.MICRO
                minWidth = 0
                minimumWidth = 0
                minHeight = dp(28)
                minimumHeight = dp(28)
                setPadding(0, 0, 0, 0)
            }, LinearLayout.LayoutParams(0, dp(29), 1f).apply {
                setMargins(dp(1), 0, dp(1), 0)
            })
        }
        tile.addView(quantities, LinearLayout.LayoutParams(-1, dp(30)))
        target.addView(tile, LinearLayout.LayoutParams(0, dp(148), 1f).apply {
            setMargins(dp(2), dp(2), dp(2), dp(3))
        })
    }

    private fun showCraft() {
        val bench = store.workbenchLevel()
        val selected = craftSection
        if (selected == null) {
            listOf(0, 1, 2, 3).chunked(2).forEach { group ->
                val row = tileRow()
                group.forEach { tier ->
                    val title = if (tier == 0) "Базовый крафт" else "Верстак Т$tier"
                    val detail = ""
                    if (tier == 0) {
                        addMenuTile(row, title, "workbench1", detail) { craftSection = tier; render() }
                    } else {
                        addWorkbenchMenuTile(row, tier, title, detail) { craftSection = tier; render() }
                    }
                }
                content.addView(row, LinearLayout.LayoutParams(-1, -2))
            }
            return
        }
        card("← Крафт · ${if (selected == 0) "Базовый" else "Верстак Т$selected"}", "Текущий верстак: ${if (bench == 0) "не установлен" else "Т$bench"}") {
            addCompactButton(this, "← Все разделы крафта") { craftSection = null; render() }
        }
        if (selected == 0) {
            card("🧰 Рецепты без верстака", "Базовые рецепты") {
                val recipes = craftRecipes.filter { it.tier == 0 }
                addCraftCardRow(this, recipes, { "СОЗДАТЬ" }, { recipe, batches ->
                    if (!craftFromBaseStorage(recipe.id, 0, recipe.cost, recipe.amount, batches)) {
                        toast("Не хватает ресурсов на складе базы")
                    }
                    render()
                })
            }
            card("⛏️ Инструменты и оружие", "Кирка, лук и стрелы") {
                addGridRow(this,
                    { r -> addCraftActionTile(r, "Каменная кирка", "pickaxe_stone", "150 дерева · 100 камня") { batches ->
                        if (!craftFromBaseStorage("pickaxe_stone", 0, mapOf("wood" to 150, "stone" to 100), batches = batches)) toast("Не хватает ресурсов на складе базы")
                        render()
                    } },
                    { r -> addActionTile(r, "Автовыбор кирки", "pickaxe_stone", "+50% к добыче", "🪓 Из рюкзака") { val tool = store.selectedTool("pickaxe"); toast(if (tool == null) "В рюкзаке нет кирки" else if (tool == "pickaxe") "Автоматически выбрана железная кирка" else "Автоматически выбрана каменная кирка") } }
                )
                addGridRow(this,
                    { r -> addCraftActionTile(r, "Лук", "bow", "150 дерева · 30 ткани") { batches ->
                        if (!craftFromBaseStorage("bow", 0, mapOf("wood" to 150, "cloth" to 30), batches = batches)) toast("Не хватает ресурсов на складе базы")
                        render()
                    } },
                    { r -> addCraftActionTile(r, "Стрелы ×10", "arrow", "30 дерева · 10 камня") { batches ->
                        if (!craftFromBaseStorage("arrow", 0, mapOf("wood" to 30, "stone" to 10), 10, batches)) toast("Не хватает ресурсов на складе базы")
                        render()
                    } }
                )
            }
            card("❤️ Медицина", "Создание и использование лечения") {
                addGridRow(this,
                    { r -> addCraftActionTile(r, "Бинт", "bandage", "Стоимость: 10 ткани") { batches ->
                        if (!craftFromBaseStorage("bandage", 0, mapOf("cloth" to 10), batches = batches)) toast("Не хватает ткани на складе базы")
                        render()
                    } },
                    { r -> addActionTile(r, "Лечение", "bandage", "+15 здоровья", "❤️ Использовать") { if(store.healWithBandage()) toast("Здоровье восстановлено") else toast("Нет бинтов"); render() } }
                )
            }
            return
        }
        card("🔧 Верстак Т$selected", "Рецепты и развитие оборудования") {
            if (bench < selected && bench == selected - 1) {
                val cost = when(selected) { 1 -> "50 скрапа · 300 дерева · 100 металла"; 2 -> "250 скрапа · 500 металла · 15 МВК"; else -> "750 скрапа · 1000 металла · 50 МВК" }
                addView(label("Для создания/улучшения до Т$selected нужно: $cost.", CorrodeTypography.Size.BODY))
                addCompactButton(this, if(selected==1) "Собрать верстак Т1" else "Улучшить до Т$selected", "workbench$selected") {
                    if(store.upgradeWorkbench()) toast("Верстак улучшен до Т$selected") else toast("Не хватает ресурсов на складе базы"); render()
                }
            } else if (bench < selected) addView(label("🔒 Сначала открой верстак Т${selected-1}.",CorrodeTypography.Size.BODY,true,0xFFFFB45C.toInt()))
            else {
                addView(label("Верстак Т$selected установлен.",CorrodeTypography.Size.BODY,true,0xFFB8D5D0.toInt()))
                if(selected<3 && bench==selected) addCompactButton(this,"Перейти к улучшению Т${selected+1}","workbench${selected+1}") { craftSection=selected+1; render() }
            }
        }
        card("📋 Рецепты Т$selected","Изучи чертёж, затем создавай предметы") {
            val recipes=craftRecipes.filter { it.tier==selected }
            if(recipes.isEmpty()) addView(label("Для этого уровня рецепты пока не добавлены.",CorrodeTypography.Size.BODY))
            addCraftCardRow(this, recipes, { recipe ->
                if (bench < selected) "ЗАКРЫТО" else if (!store.isBlueprintUnlocked(recipe.id)) "ИЗУЧИТЬ" else "СОЗДАТЬ"
            }, { recipe, batches ->
                if (bench < selected) toast("Нужен верстак Т$selected")
                else if (!store.isBlueprintUnlocked(recipe.id)) {
                    if (store.learnBlueprint(recipe.id, selected, recipe.researchCost)) toast("Чертёж «${recipe.name}» изучен") else toast("Не хватает скрапа на складе базы")
                } else {
                    if (!craftFromBaseStorage(recipe.id, selected, recipe.cost, recipe.amount, batches)) {
                        toast("Не хватает ресурсов на складе базы")
                    }
                }
                render()
            })
        }
        if(selected==2 && store.amount("pickaxe")>0) card("🪓 Инструменты") {
            addCompactButton(this,"Железная кирка — автовыбор","pickaxe") { toast(if (store.selectedTool("pickaxe") == "pickaxe") "Железная кирка автоматически выбрана из рюкзака" else "Железная кирка не выбрана: проверь содержимое рюкзака") }
        }
    }

    private fun formatFurnaceTime(seconds: Long): String {
        val safe = seconds.coerceAtLeast(0L)
        val minutes = safe / 60L
        val rest = safe % 60L
        return if (minutes > 0L) "${minutes} мин. ${rest} сек." else "${rest} сек."
    }

    private fun showFurnace(large: Boolean = false) {
        val state = store.furnaceSnapshot(large)
        val capacity = if (large) 1000 else 200
        card(if (large) "БИГ ПЕЧЬ" else "ПЕЧЬ") {
            addCompactButton(this, "← Назад к разделам базы") { baseSection = null; render() }
            if (!state.built) {
                if (large) addView(label("Биг печь ещё не установлена. Найди её в луте и поставь со склада базы.", CorrodeTypography.Size.REPORT, true))
                else {
                    val stone = store.storageAmount("stone")
                    val wood = store.storageAmount("wood")
                    val fuel = store.storageAmount("fuel")
                    addView(label("Для постройки печи требуется:", CorrodeTypography.Size.REPORT, true))
                    addView(label("Камень: $stone / 200\nДерево: $wood / 100\nТопливо: $fuel / 50", CorrodeTypography.Size.REPORT))
                    if (stone >= 200 && wood >= 100 && fuel >= 50) {
                        addCompactButton(this, "Построить печь") {
                            toast(if (store.buildFurnace()) "Печь построена" else "Не удалось построить печь")
                            render()
                        }
                    } else addView(label("Не хватает ресурсов на складе базы.", CorrodeTypography.Size.BODY, false, 0xFFFFC46B.toInt()))
                }
                return@card
            }
            if (state.burning) {
                addView(label("Загружено: ${state.oreIn} ед. · ${state.woodIn} дерева", CorrodeTypography.Size.REPORT, true))
                if (state.ready) {
                    addView(label("Плавка завершена. Результат готов к выгрузке на склад.", CorrodeTypography.Size.REPORT, true, 0xFFB8D5D0.toInt()))
                    addView(claimButton {
                        val result = store.collectFurnace(large)
                        toast(if (result.isEmpty()) "Плавка ещё не готова" else "Ресурсы выгружены на склад")
                        render()
                    }, LinearLayout.LayoutParams(-1, dp(30)).apply { topMargin = dp(3) })
                } else {
                    addView(label("Сейчас плавится: ${state.oreType ?: "—"}", CorrodeTypography.Size.REPORT, true))
                    addLiveTimer(this, 14f, true, 0xFFFFD27A.toInt()) { "Осталось: ${formatFurnaceTime(state.secondsLeft)}" }
                    addCompactButton(this, "ОБНОВИТЬ СТАТУС") { render() }
                }
                return@card
            }
            val metalLoad = minOf(capacity, store.storageAmount("ore_metal"), store.storageAmount("wood"))
            val sulfurLoad = minOf(capacity, store.storageAmount("ore_sulfur"), store.storageAmount("wood"))
            val hqmLoad = minOf(if (large) 100 else 20, store.storageAmount("ore_hqm"), store.storageAmount("wood") / 10)
            val coalLoad = minOf(capacity, store.storageAmount("wood"))
            if (large) {
                addView(label("Партии: 500 или 1000 ед. · 1,8 сек. на единицу · одновременно с обычной печью", CorrodeTypography.Size.COMPACT, false, 0xFFB8D5D0.toInt()))
                val furnaceGrid = LinearLayout(this@MainActivity).apply { orientation = LinearLayout.VERTICAL }
                fun largeFurnaceTile(title: String, iconKey: String, options: List<Triple<String, String, Int>>): View {
                    val tile = CorrodeCard(this@MainActivity, corrodeTileBackground(), dp(4), dp(5), dp(5)).apply {
                        gravity = Gravity.CENTER
                    }
                    val iconId = itemIconDrawable(iconKey).takeIf { it != 0 } ?: R.drawable.ic_item_placeholder
                    tile.addView(ImageView(this@MainActivity).apply { setImageResource(iconId); scaleType = ImageView.ScaleType.FIT_CENTER }, LinearLayout.LayoutParams(-1, dp(36)))
                    tile.addView(label(title, CorrodeTypography.Size.COMPACT, true).apply { gravity = Gravity.CENTER; maxLines = 1 })
                    options.forEach { (buttonText, mode, amount) ->
                        tile.addView(button(buttonText) {
                            if (amount <= 0) { toast("Недостаточно ресурсов на складе базы"); return@button }
                            val started = store.startFurnaceSmelt(mode, amount, true)
                            toast(if (started > 0) "Биг печь загружена: $started" else "Не удалось загрузить Биг печь")
                            render()
                        }.apply {
                            textSize = CorrodeTypography.Size.MICRO; minWidth = 0; minimumWidth = 0
                            minHeight = dp(29); minimumHeight = dp(29)
                            setPadding(dp(2), 0, dp(2), 0)
                        }, LinearLayout.LayoutParams(-1, dp(30)).apply { topMargin = dp(3) })
                    }
                    return tile
                }
                fun largeRow(left: View, right: View) {
                    val row = LinearLayout(this@MainActivity).apply { orientation = LinearLayout.HORIZONTAL }
                    row.addView(left, LinearLayout.LayoutParams(0, dp(142), 1f).apply { setMargins(dp(2), dp(3), dp(2), dp(3)) })
                    row.addView(right, LinearLayout.LayoutParams(0, dp(142), 1f).apply { setMargins(dp(2), dp(3), dp(2), dp(3)) })
                    furnaceGrid.addView(row, LinearLayout.LayoutParams(-1, -2))
                }
                largeRow(
                    largeFurnaceTile("МЕТАЛЛ", "metal_ore", listOf(
                        Triple("500 · 15 МИН.", "metal", if (metalLoad >= 500) 500 else 0),
                        Triple("1000 · 30 МИН.", "metal", if (metalLoad >= 1000) 1000 else 0)
                    )),
                    largeFurnaceTile("СЕРА", "sulfur_ore", listOf(
                        Triple("500 · 15 МИН.", "sulfur", if (sulfurLoad >= 500) 500 else 0),
                        Triple("1000 · 30 МИН.", "sulfur", if (sulfurLoad >= 1000) 1000 else 0)
                    ))
                )
                largeRow(
                    largeFurnaceTile("МВК", "hq_metal_ore", listOf(
                        Triple("50 · 15 МИН.", "hqm", if (hqmLoad >= 50) 50 else 0),
                        Triple("100 · 30 МИН.", "hqm", if (hqmLoad >= 100) 100 else 0)
                    )),
                    largeFurnaceTile("УГОЛЬ", "charcoal", listOf(
                        Triple("500 ДЕРЕВА", "coal", if (coalLoad >= 500) 500 else 0),
                        Triple("1000 ДЕРЕВА", "coal", if (coalLoad >= 1000) 1000 else 0)
                    ))
                )
                addView(furnaceGrid, LinearLayout.LayoutParams(-1, -2))
            } else {
                val tiles = LinearLayout(this@MainActivity).apply { orientation = LinearLayout.HORIZONTAL }
                fun furnaceTile(title: String, iconKey: String, topText: String, topMode: String, topAmount: Int, bottomText: String, bottomMode: String, bottomAmount: Int) {
                    val tile = CorrodeCard(this@MainActivity, corrodeTileBackground(), dp(3), dp(5), dp(5)).apply {
                        gravity = Gravity.CENTER
                    }
                    val iconId = itemIconDrawable(iconKey).takeIf { it != 0 } ?: R.drawable.ic_item_placeholder
                    tile.addView(ImageView(this@MainActivity).apply { setImageResource(iconId); scaleType = ImageView.ScaleType.FIT_CENTER }, LinearLayout.LayoutParams(-1, dp(40)))
                    tile.addView(label(title, CorrodeTypography.Size.COMPACT, true).apply { gravity = Gravity.CENTER; maxLines = 1 })
                    fun actionButton(text: String, mode: String, amount: Int) {
                        tile.addView(button(text) {
                            if (amount <= 0) { toast("Недостаточно ресурсов на складе базы"); return@button }
                            val started = store.startFurnaceSmelt(mode, amount, false)
                            toast(if (started > 0) "Печь загружена: $started" else "Не удалось загрузить печь")
                            render()
                        }.apply {
                            textSize = CorrodeTypography.Size.MICRO; minWidth = 0; minimumWidth = 0
                            minHeight = dp(30); minimumHeight = dp(30)
                            setPadding(dp(2), 0, dp(2), 0)
                        }, LinearLayout.LayoutParams(-1, dp(32)).apply { topMargin = dp(3) })
                    }
                    actionButton(topText, topMode, topAmount)
                    actionButton(bottomText, bottomMode, bottomAmount)
                    tiles.addView(tile, LinearLayout.LayoutParams(0, dp(140), 1f).apply { setMargins(dp(2), dp(3), dp(2), dp(3)) })
                }
                furnaceTile("МЕТАЛЛ", "metal_ore", "ОБЫЧНАЯ", "metal", metalLoad, "БЫСТРАЯ · 50", "metal", minOf(50, metalLoad))
                furnaceTile("СЕРА", "sulfur_ore", "ОБЫЧНАЯ", "sulfur", sulfurLoad, "БЫСТРАЯ · 50", "sulfur", minOf(50, sulfurLoad))
                furnaceTile("МВК / УГОЛЬ", "hq_metal_ore", "МВК · ОБЫЧНАЯ", "hqm", hqmLoad, "ОБЖИГ УГЛЯ", "coal", coalLoad)
                addView(tiles, LinearLayout.LayoutParams(-1, -2))
            }
        }
    }

    private fun showBase() {
        if(storageCategory!=null) { showStorageCategory(); return }
        // Короткое описание раздела размещается под верхним HUD, без отдельной карточки.
        content.addView(label("БАЗА", CorrodeTypography.Size.EMPHASIS, true, 0xFFEAF0F2.toInt()).apply {
            setPadding(dp(2), dp(7), dp(2), 0)
        })
        content.addView(descriptionLabel("Управление убежищем, складом и производством. Уровень: ${baseName(store.baseLevel())}.", CorrodeTypography.Size.COMPACT, false, 0xFFB8C6CB.toInt()).apply {
            setPadding(dp(2), 0, dp(2), dp(9))
            maxLines = 2
        })
        when(store.baseLevel()) {
            "twig" -> addActionTile(content,"Деревянное убежище","wood","Стоимость: 1000 дерева","🪵 Улучшить",fullWidth=true) { if(!store.upgradeBase("wood", mapOf("wood" to 1000))) toast("Нужно 1000 дерева"); render() }
            "wood" -> addActionTile(content,"Каменное убежище","stones","2500 камня · 500 дерева","🪨 Улучшить",fullWidth=true) { if(!store.upgradeBase("stone", mapOf("stone" to 2500,"wood" to 500))) toast("Не хватает материалов"); render() }
            "stone" -> addActionTile(content,"Металлическое убежище","metal_fragments","2500 металла · 500 камня","⚙️ Улучшить",fullWidth=true) { if(!store.upgradeBase("metal", mapOf("metal" to 2500,"stone" to 500))) toast("Не хватает материалов"); render() }
            "metal" -> addActionTile(content,"МВК-убежище","hq_metal_ore","1000 МВК · 500 металла","🛡️ Улучшить",fullWidth=true) { if(!store.upgradeBase("hqm", mapOf("hqm" to 1000,"metal" to 500))) toast("Не хватает материалов"); render() }
            "hqm" -> content.addView(label("Максимальный уровень постройки уже достигнут.", CorrodeTypography.Size.BODY, false, 0xFFB8C6CB.toInt()))
        }
        val selected=baseSection
        if(selected==null) {
            val row=tileRow()
            addMenuTile(row,"Склад","box_wooden_large","") { playUiSound(R.raw.crate_ammunition_open); baseSection="storage"; storageSide="storage"; storageCategory="all"; expandedEquipmentSide=null; render() }
            addImageMenuTile(row,"Инвентарь",R.drawable.icon_largebackpack,"") { baseSection="inventory"; storageSide="inventory"; storageCategory="all"; expandedEquipmentSide=null; render() }
            // Две компактные прямоугольные плитки печей занимают общую ширину одной обычной плитки.
            val furnacePair = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER
            }
            fun addFurnaceMiniTile(title: String, icon: Int, detail: String, enabled: Boolean, action: () -> Unit) {
                val tile = CorrodeCard(this, corrodeTileBackground(), dp(3), dp(6), dp(6)).apply {
                    gravity = Gravity.CENTER
                    alpha = if (enabled) 1f else 0.42f
                    isEnabled = enabled
                    isClickable = enabled
                    isFocusable = enabled
                    if (enabled) setCardClickListener(this) { action() }
                }
                tile.addView(ImageView(this).apply {
                    setImageResource(icon)
                    scaleType = ImageView.ScaleType.FIT_CENTER
                    contentDescription = title
                }, LinearLayout.LayoutParams(-1, dp(48)))
                tile.addView(label(title, CorrodeTypography.Size.COMPACT, true).apply { gravity = Gravity.CENTER; maxLines = 2 })
                val furnaceReady = if (title == "Печь") store.furnaceSnapshot().ready else store.furnaceSnapshot(true).ready
                if (furnaceReady) {
                    tile.addView(claimButton {
                        val result = store.collectFurnace(title == "Биг печь")
                        toast(if (result.isEmpty()) "Плавка ещё не готова" else "Ресурсы выгружены на склад")
                        render()
                    }, LinearLayout.LayoutParams(-1, dp(30)).apply { topMargin = dp(4) })
                }
                furnacePair.addView(tile, LinearLayout.LayoutParams(0, dp(142), 1f).apply {
                    setMargins(dp(2), dp(4), dp(2), dp(6))
                })
            }
            val furnaceIcon = itemIconDrawable("furnace").takeIf { it != 0 } ?: R.drawable.ic_item_placeholder
            val largeFurnaceIcon = itemIconDrawable("large_furnace").takeIf { it != 0 } ?: R.drawable.ic_item_placeholder
            addFurnaceMiniTile("Печь", furnaceIcon, "Плавка руды", true) {
                baseSection = "furnace"
                render()
            }
            val largeFurnaceBuilt = store.furnaceSnapshot(true).built
            addFurnaceMiniTile("Биг печь", largeFurnaceIcon, if (largeFurnaceBuilt) "Плавка руды" else "Не установлена", largeFurnaceBuilt) {
                baseSection = "large_furnace"
                render()
            }
            row.addView(furnacePair, LinearLayout.LayoutParams(0, -2, 1f))
            content.addView(row,LinearLayout.LayoutParams(-1,-2))
            return
        }
        if (selected=="furnace") { showFurnace(false); return }
        if (selected=="large_furnace") { showFurnace(true); return }
        val storage=selected=="storage"
        val side=if(storage) "storage" else "inventory"
        val entries=if(storage) store.storageInventory() else store.inventory()
        addStoragePanel(side,if(storage) "📦 Склад базы" else "🎒 Инвентарь","Предметов: ${entries.values.sum()}") {
            addCompactButton(this,"← Назад к разделам базы") { baseSection=null; storageCategory=null; expandedEquipmentSide=null; render() }
            if(!storage) {
                if(store.isOnOuting()) addView(label("🔒 Во время вылазки инвентарь доступен только для просмотра.",CorrodeTypography.Size.BODY,true,0xFFFFC46B.toInt()))
                else addCompactButton(this,"Скинуть всё на склад","largebackpack") { val moved=store.depositAll(); toast(if(moved==0) "Рюкзак уже пуст" else "Выложено видов предметов: $moved"); render() }
            }
        }
    }

    private fun addStoragePanel(side: String, title: String, subtitle: String, extra: LinearLayout.() -> Unit = {}) {
        card(title, subtitle) {
            extra(this)
            addStorageGroupButtons(this, side)
            if (expandedEquipmentSide == side) addEquipmentSubcategoryButtons(this, side)
        }
    }

        private data class CraftRecipe(
        val id: String, val name: String, val tier: Int, val researchCost: Int,
        val cost: Map<String, Int>, val amount: Int = 1
    )

    private val craftRecipes = listOf(
        CraftRecipe("armor_cloth", "Тканевая одежда", 0, 0, mapOf("cloth" to 50)),
        CraftRecipe("armor_wood", "Деревянная броня", 0, 0, mapOf("wood" to 250, "cloth" to 30)),
        CraftRecipe("knife_bone", "Костяной нож", 0, 0, mapOf("wood" to 100, "stone" to 50, "cloth" to 15)),
        CraftRecipe("gunpowder", "Порох", 0, 0, mapOf("sulfur" to 20, "charcoal" to 30), 10),
        CraftRecipe("revolver", "Револьвер", 1, 75, mapOf("pipe" to 1, "cloth" to 25, "metal" to 125, "scrap" to 15)),
        CraftRecipe("ammo_pistol", "Патроны 9мм ×10", 1, 50, mapOf("metal" to 20, "gunpowder" to 10), 10),
        CraftRecipe("molotov", "Коктейль Молотова", 1, 50, mapOf("cloth" to 10, "fuel" to 50)),
        CraftRecipe("semi_rifle", "ПЭшка", 2, 175, mapOf("semi_body" to 1, "pipe" to 1, "metal" to 350, "scrap" to 25)),
        CraftRecipe("smg", "СМГ", 2, 250, mapOf("smg_body" to 1, "pipe" to 2, "metal" to 300, "hqm" to 10, "scrap" to 30)),
        CraftRecipe("harpoon", "Подводный гарпун", 2, 150, mapOf("pipe" to 1, "metal" to 100, "cloth" to 20)),
        CraftRecipe("ammo_harpoon", "Гарпунные стрелы ×10", 2, 75, mapOf("metal" to 25, "wood" to 20), 10),
        CraftRecipe("pickaxe", "Железная кирка", 2, 125, mapOf("wood" to 100, "metal" to 125)),
        CraftRecipe("knife", "Боевой нож", 2, 125, mapOf("cloth" to 20, "metal" to 100)),
        CraftRecipe("syringe", "Медшприц", 2, 125, mapOf("cloth" to 15, "metal" to 10, "fuel" to 10)),
        CraftRecipe("satchel", "Сачель", 2, 150, mapOf("gunpowder" to 240, "metal" to 80, "cloth" to 10)),
        CraftRecipe("hazmat", "Противогаз", 2, 75, mapOf("cloth" to 40, "fuel" to 15, "metal" to 50, "scrap" to 10)),
        CraftRecipe("ak47", "АК-47", 3, 750, mapOf("rifle_body" to 1, "pipe" to 2, "wood" to 200, "hqm" to 50, "scrap" to 50)),
        CraftRecipe("ammo_556", "Патроны 5.56 ×10", 3, 250, mapOf("metal" to 30, "gunpowder" to 20), 10),
        CraftRecipe("armor_roadsign", "Сет дорожных знаков", 3, 350, mapOf("roadsign" to 3, "cloth" to 40, "metal" to 150)),
        CraftRecipe("armor_metal", "МВК-броня", 3, 750, mapOf("hqm" to 40, "cloth" to 50, "scrap" to 30)),
        CraftRecipe("rocket", "Ракета", 3, 500, mapOf("gunpowder" to 650, "pipe" to 2, "metal" to 100, "fuel" to 30)),
        CraftRecipe("c4", "Взрывчатка С4", 3, 500, mapOf("gunpowder" to 1000, "metal" to 200, "fuel" to 60, "cloth" to 20)),
        CraftRecipe("windmill", "Ветрогенератор", 3, 300, mapOf("hqm" to 500, "scrap" to 1000)),
        CraftRecipe("battery", "Большой аккумулятор", 3, 300, mapOf("hqm" to 500, "scrap" to 1000))
    )

    private val storageCategories = listOf(
        Triple("resources","Ресурсы","wood"), Triple("tools","Инструменты","pickaxe"), Triple("weapons","Оружие","bow"),
        Triple("ammo","Патроны","gunpowder"), Triple("armor","Броня","roadsigns"), Triple("medicine","Медицина","bandage"), Triple("equipment","Экипировка","largebackpack")
    )
    private val categoryItems = mapOf(
        "resources" to listOf("wood","stone","cloth","scrap","metal","hqm","fuel","food","sulfur","charcoal","ore_metal","ore_sulfur","ore_hqm","metal_fragments","metal_ore","hq_metal_ore","lowgradefuel","gears","metal_blade","metal_spring","propanetank","rifle_body","smg_body","semi_body","sewing_kit","sheet_metal","rope","tarp","tech_parts","basic_blueprint_fragment","advanced_blueprint_fragment","pipe","roadsign","large_furnace","gunpowder","molotov","satchel","rocket","c4","windmill","battery"),
        "tools" to listOf("pickaxe_stone","pickaxe","knife_bone","knife","harpoon"), "weapons" to listOf("bow","revolver","semi_rifle","smg","ak47"), "ammo" to listOf("arrow","ammo_pistol","ammo_harpoon","ammo_556"),
        "armor" to listOf("hazmat","armor_cloth","armor_wood","armor_roadsign","armor_metal","wood_armor","roadsign_armor","metal_armor"), "medicine" to listOf("bandage","medkit","syringe"),
        "equipment" to listOf("diving_tank","keycard_green","keycard_blue","keycard_red","bed","sleepingbag","stash_small","dropbox")
    )
    private val itemNames = mapOf(
        "wood" to "Дерево","stone" to "Камень","cloth" to "Ткань","scrap" to "Скрап","metal" to "Металл","hqm" to "МВК","fuel" to "Топливо","food" to "Еда",
        "ore_metal" to "Металлическая руда","ore_sulfur" to "Серная руда","ore_hqm" to "МВК-руда","metal_fragments" to "Фрагменты металла","metal_ore" to "Металлическая руда","hq_metal_ore" to "МВК-руда","lowgradefuel" to "Топливо",
        "bandage" to "Бинт","medkit" to "Аптечка","syringe" to "Шприц","pickaxe_stone" to "Каменная кирка","pickaxe" to "Металлическая кирка","knife" to "Нож","harpoon" to "Гарпун",
        "bow" to "Охотничий лук","arrow" to "Стрелы","wood_armor" to "Деревянная броня","roadsign_armor" to "Броня из дорожных знаков","metal_armor" to "Металлическая броня",
        "keycard_green" to "Зелёная карта","keycard_blue" to "Синяя карта","keycard_red" to "Красная карта","hazmat" to "Противогаз","pipe" to "Труба","roadsign" to "Дорожный знак","gears" to "Шестерни","metal_blade" to "Металлическое лезвие","metal_spring" to "Пружина","propanetank" to "Баллон пропана",
        "diving_suit" to "Акваланг","diving_tank" to "Акваланг","large_furnace" to "Большая печь","armor_cloth" to "Тканевая одежда","armor_wood" to "Деревянная броня","armor_roadsign" to "Сет дорожных знаков","armor_metal" to "МВК-броня",
        "revolver" to "Револьвер","ammo_pistol" to "Патроны 9мм","molotov" to "Коктейль Молотова","semi_rifle" to "ПЭшка","smg" to "СМГ","harpoon" to "Подводный гарпун","ammo_harpoon" to "Гарпунные стрелы","pickaxe" to "Железная кирка","knife_bone" to "Костяной нож","satchel" to "Сачель","ak47" to "АК-47","ammo_556" to "Патроны 5.56","rocket" to "Ракета","c4" to "Взрывчатка С4","windmill" to "Ветрогенератор","battery" to "Большой аккумулятор","gunpowder" to "Порох",
        "sulfur" to "Сера","charcoal" to "Древесный уголь","rifle_body" to "Корпус винтовки","smg_body" to "Корпус ПП","semi_body" to "Полуавтоматический корпус","sewing_kit" to "Швейный набор","sheet_metal" to "Листовой металл","rope" to "Верёвка","tarp" to "Брезент","tech_parts" to "Технические детали",
        "basic_blueprint_fragment" to "Фрагмент чертежа","advanced_blueprint_fragment" to "Продвинутый фрагмент чертежа","bed" to "Кровать","sleepingbag" to "Спальник","stash_small" to "Малый тайник","dropbox" to "Ящик для сброса"
    )
    private val itemIcons = mapOf(
        "wood" to "wood", "stone" to "stones", "cloth" to "cloth", "scrap" to "scrap",
        "metal" to "metal_fragments", "metal_fragments" to "metal_fragments",
        "hqm" to "metal_refined", "hq_metal_ore" to "hq_metal_ore",
        "fuel" to "lowgradefuel", "lowgradefuel" to "lowgradefuel",
        "food" to "fat_animal", "fat_animal" to "fat_animal",
        "ore_metal" to "metal_ore", "ore_sulfur" to "sulfur_ore", "sulfur" to "sulfur", "charcoal" to "charcoal", "metal_ore" to "metal_ore",
        "ore_hqm" to "hq_metal_ore",
        "bandage" to "bandage", "pickaxe_stone" to "stone_pickaxe", "pickaxe" to "pickaxe",
        "bow" to "bow_hunting", "arrow" to "arrow", "harpoon" to "harpoon", "ammo_harpoon" to "ammo_harpoon", "keycard_green" to "keycard_green", "keycard_blue" to "keycard_blue", "keycard_red" to "keycard_red", "hazmat" to "hazmatsuit",
        "pipe" to "metalpipe", "roadsign" to "roadsigns", "gears" to "gears",
        "metal_blade" to "metalblade", "metal_spring" to "metalspring",
        "propanetank" to "propanetank", "rifle_body" to "riflebody",
        "smg_body" to "smgbody", "semi_body" to "semibody",
        "sewing_kit" to "sewingkit", "sheet_metal" to "sheetmetal",
        "rope" to "rope", "tarp" to "tarp", "tech_parts" to "techparts",
        "basic_blueprint_fragment" to "basicblueprintfragment",
        "advanced_blueprint_fragment" to "advancedblueprintfragment",
        "large_furnace" to "furnace_large", "rocket" to "ammo_rocket_basic", "revolver" to "pistol_revolver", "semi_rifle" to "pistol_semiauto",
        "arrow" to "arrow", "ammo_pistol" to "ammo_pistol", "ammo_556" to "ammo_rifle",
        "c4" to "explosive_timed", "satchel" to "explosive_satchel",
        "molotov" to "grenade_molotov", "ak47" to "rifle_ak",
        "smg" to "smg", "medkit" to "largemedkit",
        "syringe" to "syringe_medical", "knife" to "knife_combat", "diving_tank" to "diving_suit", "windmill" to "generator_wind_scrap"
    )
    private fun amountForSide(item: String, side: String): Int = if (side == "storage") store.storageAmount(item) else store.amount(item)
    private fun addStorageGroupButtons(target: LinearLayout, side: String) {
        val resourceTotal = (categoryItems["resources"] ?: emptyList()).sumOf { amountForSide(it, side) }
        val equipmentKeys = listOf("tools", "weapons", "ammo", "armor", "medicine", "equipment")
        val equipmentTotal = equipmentKeys.flatMap { categoryItems[it] ?: emptyList() }.distinct().sumOf { amountForSide(it, side) }
        addCompactButton(target, "Ресурсы · $resourceTotal", "wood") {
            storageSide = side
            expandedEquipmentSide = null
            storageCategory = "resources"
            render()
        }
        addCompactButton(target, "Снаряжение · $equipmentTotal", "largebackpack") {
            storageSide = side
            storageCategory = null
            expandedEquipmentSide = if (expandedEquipmentSide == side) null else side
            render()
        }
    }

    private fun addEquipmentSubcategoryButtons(target: LinearLayout, side: String) {
        listOf(
            "tools" to "Инструменты",
            "weapons" to "Оружие",
            "ammo" to "Патроны",
            "armor" to "Броня",
            "medicine" to "Медицина",
            "equipment" to "Прочее"
        ).forEach { (key, title) ->
            val total = (categoryItems[key] ?: emptyList()).sumOf { amountForSide(it, side) }
            val icon = when (key) {
                "tools" -> "pickaxe"
                "weapons" -> "bow"
                "medicine" -> "bandage"
                "ammo" -> "gunpowder"
                "armor" -> "roadsigns"
                "equipment" -> "largebackpack"
                else -> null
            }
            addCompactButton(target, "$title · $total", icon) {
                storageSide = side
                storageCategory = key
                render()
            }
        }
    }

    private fun showStorageCategory() {
        val category = storageCategory ?: return
        val title = when (category) {
            "all" -> "Все предметы"
            "resources" -> "Ресурсы"
            "tools" -> "Инструменты"
            "weapons" -> "Оружие"
            "ammo" -> "Патроны"
            "armor" -> "Броня"
            "medicine" -> "Медицина"
            "equipment" -> "Прочее снаряжение"
            else -> "Предметы"
        }
        val sideTitle = if (storageSide == "storage") "Склад базы" else "Рюкзак"
        card("$sideTitle · $title", "Выбери предмет для перемещения") {
            addCompactButton(this, if (category == "all") "← Назад к разделам базы" else "← Назад") {
                storageCategory = null
                if (category == "all") { baseSection = null; expandedEquipmentSide = null }
                else expandedEquipmentSide = if (title == "Ресурсы") null else storageSide
                render()
            }
            if (category == "all" && storageSide == "inventory") {
                if (store.isOnOuting()) addView(label("🔒 Во время вылазки перемещение предметов недоступно.", CorrodeTypography.Size.COMPACT, true, 0xFFFFC46B.toInt()))
                else addCompactButton(this, "Скинуть всё на склад", "largebackpack") {
                    val moved = store.depositAll()
                    toast(if (moved == 0) "Рюкзак уже пуст" else "Выложено видов предметов: $moved")
                    render()
                }
            }
        }
        val sourceItems = if (category == "all") categoryItems.values.flatten().distinct() else (categoryItems[category] ?: emptyList()).distinct()
        val items = sourceItems.map { it to amountForSide(it, storageSide) }.filter { it.second > 0 }
        if (items.isEmpty()) { card("Пока пусто") { addView(label("В этой категории пока нет предметов.")) }; return }
        // Единая сетка для всех окон склада и инвентаря: пять карточек в каждом ряду.
        items.chunked(5).forEach { group ->
            val row = tileRow()
            group.forEach { (id,count) ->
                val name = itemNames[id] ?: id
                val icon = itemIcons[id] ?: id
                val outing = store.isOnOuting()
                val actionText = when {
                    outing -> "🔒 Недоступно"
                    storageSide == "storage" -> "⬇ Забрать"
                    else -> "⬆ Скинуть"
                }
                if (storageSide == "storage") {
                    addStorageTransferTile(row, id, name, icon, count, category == "resources", outing)
                } else {
                    addActionTile(row,name,icon,"×$count",actionText, detailSize = CorrodeTypography.Size.COMPACT) {
                        if (outing) {
                            toast("Во время вылазки склад недоступен")
                        } else if (store.moveItem(id, count, true)) {
                            toast("Скинуто на склад: $name ×$count")
                            render()
                            screenOverlay?.post {
                                showStorageMoveAnimation(mapOf(id to count), fromStorage = false)
                            }
                        } else {
                            toast("Не удалось переместить предмет")
                            render()
                        }
                    }
                }
            }
            repeat(5-group.size) {
                row.addView(View(this), LinearLayout.LayoutParams(0, dp(132), 1f).apply {
                    setMargins(dp(2), dp(2), dp(2), dp(3))
                })
            }
            content.addView(row,LinearLayout.LayoutParams(-1,-2))
        }
    }

    private fun addStorageTransferTile(
        target: LinearLayout,
        id: String,
        name: String,
        iconName: String,
        available: Int,
        isResource: Boolean,
        outing: Boolean
    ) {
        val tile = CorrodeCardFrame(this, corrodeTileBackground()).apply {
            setPadding(dp(4), dp(3), dp(4), dp(4))
        }
        val tileContent = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
        }
        tile.addView(tileContent, FrameLayout.LayoutParams(-1, -1))
        val iconId = itemIconDrawable(iconName)
        tileContent.addView(ImageView(this).apply {
            setImageResource(if (iconId != 0) iconId else R.drawable.ic_item_placeholder)
            scaleType = ImageView.ScaleType.FIT_CENTER
            contentDescription = name
        }, LinearLayout.LayoutParams(-1, dp(42)))
        tileContent.addView(label(name, CorrodeTypography.Size.COMPACT, true).apply {
            gravity = Gravity.CENTER
            maxLines = 2
        })
        tileContent.addView(label("×$available", CorrodeTypography.Size.MICRO, false, 0xFF9FB2B8.toInt()).apply {
            gravity = Gravity.CENTER
        })
        if (id == "large_furnace") {
            val placeButton = button("ПОСТАВИТЬ") {
                if (outing) toast("Во время вылазки склад недоступен")
                else if (store.placeLargeFurnace()) {
                    toast("Большая печь установлена на базе")
                    storageCategory = null
                    baseSection = "large_furnace"
                    render()
                } else toast("Не удалось поставить печь")
            }.apply {
                textSize = CorrodeTypography.Size.COMPACT
                minWidth = 0; minimumWidth = 0
                minHeight = dp(30); minimumHeight = dp(30)
                setPadding(dp(2), 0, dp(2), 0)
                isEnabled = !outing && !store.furnaceSnapshot(true).built
            }
            tileContent.addView(placeButton, LinearLayout.LayoutParams(-1, dp(30)).apply { topMargin = dp(3) })
        } else {
            val takeButton = button("⬇ ВЗЯТЬ") {
                if (outing) toast("Во время вылазки склад недоступен")
                else showStorageTransferPanel(id, name, available, false)
            }.apply {
                textSize = CorrodeTypography.Size.COMPACT
                minWidth = 0; minimumWidth = 0
                minHeight = dp(30); minimumHeight = dp(30)
                setPadding(dp(2), 0, dp(2), 0)
                isEnabled = !outing
            }
            tileContent.addView(takeButton, LinearLayout.LayoutParams(-1, dp(30)).apply { topMargin = dp(3) })
        }
        target.addView(tile, LinearLayout.LayoutParams(0, dp(132), 1f).apply {
            setMargins(dp(2), dp(2), dp(2), dp(3))
        })
    }

    private fun showStorageTransferPanel(item: String, name: String, available: Int, toStorage: Boolean) {
        if (available <= 0) return
        var amount = 1
        val panel = CorrodeCard(this, GradientDrawable().apply {
            setColor(0xFF20292D.toInt())
            cornerRadius = dp(16).toFloat()
            setStroke(dp(1), 0xFFB77B3C.toInt())
        }, dp(18), dp(16)).apply {
            gravity = Gravity.CENTER
        }
        val title = label(if (toStorage) "ПОЛОЖИТЬ НА СКЛАД" else "ЗАБРАТЬ СО СКЛАДА", CorrodeTypography.Size.EMPHASIS, true, 0xFFFFC477.toInt())
        title.gravity = Gravity.CENTER
        panel.addView(title, LinearLayout.LayoutParams(-1, dp(34)))
        panel.addView(label(name, CorrodeTypography.Size.REPORT, true, Color.WHITE).apply { gravity = Gravity.CENTER },
            LinearLayout.LayoutParams(-1, dp(28)))
        val amountLabel = label("1 / $available", CorrodeTypography.Size.TITLE, true, Color.WHITE).apply { gravity = Gravity.CENTER }
        panel.addView(amountLabel, LinearLayout.LayoutParams(-1, dp(42)))
        fun refreshAmount() { amountLabel.text = "$amount / $available" }
        val stepper = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }
        fun smallAction(caption: String, action: () -> Unit): TextView =
            TextView(this).apply {
                text = caption
                textSize = CorrodeTypography.Size.TITLE
                gravity = Gravity.CENTER
                setTextColor(Color.WHITE)
                background = GradientDrawable().apply {
                    setColor(0xFF354349.toInt())
                    cornerRadius = dp(9).toFloat()
                    setStroke(dp(1), 0xFF8A9695.toInt())
                }
                setOnClickListener { action() }
            }
        stepper.addView(smallAction("−") { amount = (amount - 1).coerceAtLeast(1); refreshAmount() },
            LinearLayout.LayoutParams(dp(54), dp(42)).apply { rightMargin = dp(12) })
        stepper.addView(smallAction("+") { amount = (amount + 1).coerceAtMost(available); refreshAmount() },
            LinearLayout.LayoutParams(dp(54), dp(42)))
        panel.addView(stepper, LinearLayout.LayoutParams(-1, dp(48)))
        val quick = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }
        fun quickButton(caption: String, value: Int) {
            quick.addView(smallAction(caption) {
                amount = value.coerceIn(1, available)
                refreshAmount()
            }, LinearLayout.LayoutParams(0, dp(38), 1f).apply {
                setMargins(dp(3), dp(7), dp(3), dp(5))
            })
        }
        quickButton("×1", 1)
        quickButton("×10", 10)
        quickButton("ВСЁ", available)
        panel.addView(quick, LinearLayout.LayoutParams(-1, dp(48)))
        val dialog = AlertDialog.Builder(this).setView(panel).create()
        val confirm = button(if (toStorage) "ПОЛОЖИТЬ" else "ВЗЯТЬ") {
            if (store.moveItem(item, amount, toStorage)) {
                dialog.dismiss()
                render()
                screenOverlay?.post {
                    showStorageMoveAnimation(mapOf(item to amount), fromStorage = !toStorage)
                }
            } else {
                dialog.dismiss()
                render()
            }
        }.apply {
            textSize = CorrodeTypography.Size.REPORT
            minHeight = dp(46); minimumHeight = dp(46)
        }
        panel.addView(confirm, LinearLayout.LayoutParams(-1, dp(48)).apply { topMargin = dp(8) })
        dialog.setOnDismissListener { storageTransferSliderPopup = null }
        dialog.setCanceledOnTouchOutside(true)
        dialog.show()
        dialog.window?.apply {
            setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
            setLayout((resources.displayMetrics.widthPixels - dp(40)).coerceAtMost(dp(360)), -2)
        }
    }

    private fun showStorageMoveAnimation(items: Map<String, Int>, fromStorage: Boolean) {
        val host = screenOverlay ?: return
        // Both player-initiated transfer directions use the same positive green accent.
        val accent = 0xFF72D58A.toInt()
        val textColor = 0xFFD8FFE0.toInt()

        val feed = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(dp(7), dp(4), dp(7), dp(4))
            alpha = 1f
        }

        items.filterValues { it > 0 }.entries.forEachIndexed { index, (id, count) ->
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(7), dp(4), dp(9), dp(4))
                background = GradientDrawable().apply {
                    setColor(0xDD20292D.toInt())
                    cornerRadius = dp(10).toFloat()
                    setStroke(dp(2), accent)
                }
                alpha = 0f
                translationY = -dp(110).toFloat()
            }
            val iconId = itemIconDrawable(id)
            row.addView(ImageView(this).apply {
                setImageResource(if (iconId != 0) iconId else R.drawable.ic_item_placeholder)
                scaleType = ImageView.ScaleType.FIT_CENTER
                contentDescription = itemNames[id] ?: id
            }, LinearLayout.LayoutParams(dp(16), dp(16)).apply { rightMargin = dp(5) })
            row.addView(label("${itemNames[id] ?: id}  ×$count", CorrodeTypography.Size.COMPACT, true, textColor).apply {
                maxLines = 1
            })
            feed.addView(row, LinearLayout.LayoutParams(-2, -2).apply {
                setMargins(0, dp(2), 0, dp(2))
            })
        }

        // The destination sits below the falling resource, so the resource visually
        // arrives at the backpack/storage instead of passing through it.
        val destinationIcon = if (fromStorage) {
            R.drawable.icon_largebackpack
        } else {
            itemIconDrawable("box_wooden_large")
        }
        if (destinationIcon != 0) {
            feed.addView(ImageView(this).apply {
                setImageResource(destinationIcon)
                scaleType = ImageView.ScaleType.FIT_CENTER
                contentDescription = if (fromStorage) "Рюкзак" else "Склад"
            }, LinearLayout.LayoutParams(dp(64), dp(64)).apply {
                topMargin = dp(10)
            })
        }

        val gravity = if (fromStorage) Gravity.END or Gravity.CENTER_VERTICAL
            else Gravity.START or Gravity.CENTER_VERTICAL
        host.addView(feed, FrameLayout.LayoutParams(-2, -2, gravity).apply {
            setMargins(dp(10), 0, dp(10), 0)
        })
        // Slightly lower the complete animation while keeping its side alignment.
        feed.translationY = dp(78).toFloat()

        // Each compact resource card falls toward the destination icon and fades on arrival.
        feed.post {
            val itemCount = items.count { it.value > 0 }
            for (index in 0 until itemCount) {
                val row = feed.getChildAt(index)
                row.animate()
                    .alpha(1f)
                    .translationY(0f)
                    .setStartDelay(index * 190L)
                    .setDuration(760L)
                    .setInterpolator(DecelerateInterpolator(1.35f))
                    .withEndAction {
                        row.animate().alpha(0f).setDuration(180L).start()
                    }
                    .start()
            }
        }
        feed.postDelayed({
            feed.animate().alpha(0f).setDuration(420L)
                .withEndAction { host.removeView(feed) }.start()
        }, 2500L + items.size * 190L)
    }
    private fun setUpdateStatus(message: String) {
        runOnUiThread {
            updateStatus?.text = message
            updateStatus?.visibility = if (message.isBlank()) View.GONE else View.VISIBLE
        }
    }

    private fun checkForUpdates(silent: Boolean = false) {
        updater.checkForUpdates(silent)
    }

    private fun itemIconDrawable(id: String): Int {
        val candidates = listOfNotNull(itemIcons[id], id).distinct()
        return candidates.asSequence()
            .map { resources.getIdentifier("icon_" + it, "drawable", packageName) }
            .firstOrNull { it != 0 } ?: 0
    }

    private val battleMessages = mutableListOf<Pair<String, List<String>>>()
    private var unreadBattleMessages = 0

    private fun loadBattleMessages() {
        try {
            val prefs = getSharedPreferences("corrode_battle_messages", MODE_PRIVATE)
            val saved = prefs.getString("reports", "[]") ?: "[]"
            val array = org.json.JSONArray(saved)
            for (i in 0 until array.length()) {
                val item = array.getJSONObject(i)
                val linesJson = item.getJSONArray("lines")
                val lines = (0 until linesJson.length()).map { linesJson.getString(it) }
                battleMessages += item.optString("title", "БОЕВОЙ ОТЧЁТ") to lines
            }
            while (battleMessages.size > 10) battleMessages.removeAt(battleMessages.lastIndex)
            unreadBattleMessages = prefs.getInt("unread", 0).coerceIn(0, battleMessages.size)
            saveBattleMessages()
        } catch (error: Exception) {
            android.util.Log.e("OxideOffline", "Could not load battle messages", error)
            battleMessages.clear()
            unreadBattleMessages = 0
        }
    }

    private fun saveBattleMessages() {
        val array = org.json.JSONArray()
        battleMessages.forEach { (title, lines) ->
            val linesJson = org.json.JSONArray()
            lines.forEach { linesJson.put(it) }
            array.put(org.json.JSONObject().put("title", title).put("lines", linesJson))
        }
        getSharedPreferences("corrode_battle_messages", MODE_PRIVATE)
            .edit()
            .putString("reports", array.toString())
            .putInt("unread", unreadBattleMessages)
            .apply()
    }

    private fun addBattleMessage(title: String, lines: List<String>) {
        battleMessages.add(0, title to lines.toList())
        while (battleMessages.size > 10) battleMessages.removeAt(battleMessages.lastIndex)
        unreadBattleMessages = (unreadBattleMessages + 1).coerceAtMost(battleMessages.size)
        saveBattleMessages()
        updateBattleMessageNotice()
    }

    private fun updateBattleMessageNotice() {
        val notice = messageNotice ?: return
        notice.text = "✉"
        if (unreadBattleMessages > 0) {
            notice.setTextColor(0xFFFF7777.toInt())
            notice.setShadowLayer(dp(9).toFloat(), 0f, 0f, 0xFFFF3030.toInt())
        } else {
            notice.setTextColor(Color.WHITE)
            notice.setShadowLayer(0f, 0f, 0f, Color.TRANSPARENT)
        }
    }

    private fun showBattleMessages() {
        unreadBattleMessages = 0
        saveBattleMessages()
        updateBattleMessageNotice()
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(8), dp(14), dp(8))
        }
        if (battleMessages.isEmpty()) {
            body.addView(technicalLabel("Оперативных сообщений пока нет.", CorrodeTypography.Size.REPORT, false, 0xFFB8C3C7.toInt()))
        } else {
            battleMessages.forEachIndexed { index, entry ->
                val (title, lines) = entry
                val surface = GradientDrawable().apply {
                    setColor(0xFF20292D.toInt())
                    cornerRadius = dp(10).toFloat()
                    setStroke(dp(1), 0x5577868B)
                }
                val card = CorrodeCard(this, surface, dp(10), dp(9))
                card.addView(technicalLabel(title, CorrodeTypography.Size.EMPHASIS, true, Color.WHITE))
                val reportText = android.text.SpannableStringBuilder()
                lines.forEachIndexed { lineIndex, line ->
                    if (lineIndex > 0) reportText.append("\n")
                    val start = reportText.length
                    reportText.append(line)
                    val isAction = listOf(" из ", " ударил ", " дал ", "Промах —", " восстановил ", "переключился", "закончился боезапас").any { line.contains(it) }
                    if (isAction) {
                        val playerAction = line.startsWith("Ты ") || line.startsWith("Ты:") ||
                            line.startsWith("Медшприц: Ты") || line.startsWith("Бинт: Ты")
                        reportText.setSpan(
                            android.text.style.ForegroundColorSpan(if (playerAction) 0xFF91B98D.toInt() else 0xFFCC8585.toInt()),
                            start, reportText.length,
                            android.text.Spannable.SPAN_EXCLUSIVE_EXCLUSIVE
                        )
                    }
                }
                card.addView(TextView(this).apply {
                    text = reportText
                    textSize = CorrodeTypography.Size.REPORT
                    setTextColor(0xFFD1DADD.toInt())
                    typeface = technicalTypeface
                    setPadding(dp(2), dp(5), dp(2), dp(5))
                })
                body.addView(card, LinearLayout.LayoutParams(-1, -2).apply {
                    bottomMargin = dp(8)
                })
            }
        }
        val scroll = ScrollView(this).apply {
            addView(body)
            isFillViewport = true
        }
        val dialog = AlertDialog.Builder(this)
            .setCustomTitle(technicalLabel("СООБЩЕНИЯ · ОПЕРАТИВНЫЕ СВОДКИ", CorrodeTypography.Size.REPORT, true, Color.WHITE))
            .setView(scroll)
            .setPositiveButton("ЗАКРЫТЬ", null)
            .create()
        dialog.show()
        dialog.getButton(AlertDialog.BUTTON_POSITIVE)?.typeface = primaryUiTypeface
        dialog.window?.setBackgroundDrawable(GradientDrawable().apply {
            setColor(0xFF20292D.toInt())
            cornerRadius = dp(18).toFloat()
            setStroke(dp(1), 0x6677868B)
        })
    }

    private fun showBattleReport(
        title: String,
        battleLog: List<String>,
        lootGained: Map<String, Int> = emptyMap(),
        lootLost: Map<String, Int> = emptyMap()
    ) {
        // Полный боевой журнал сохраняется в карточке сообщений; на экране боя остаётся только видео.
        addBattleMessage(title, battleLog)

        val videoFrame = FrameLayout(this).apply {
            background = GradientDrawable().apply {
                setColor(Color.BLACK)
                cornerRadius = dp(12).toFloat()
                setStroke(dp(1), 0x6677868B)
            }
            clipToOutline = true
            minimumHeight = dp(112)
            minimumWidth = dp(280)
        }
        val texture = android.view.TextureView(this)
        videoFrame.addView(texture, FrameLayout.LayoutParams(-1, -1))
        val player = MediaPlayer()
        var surfaceReady = false
        var prepared = false
        fun startVideoIfReady() {
            if (surfaceReady && prepared) {
                try { player.start() } catch (error: Exception) {
                    android.util.Log.e("OxideOffline", "Battle video start failed", error)
                }
            }
        }
        texture.surfaceTextureListener = object : android.view.TextureView.SurfaceTextureListener {
            override fun onSurfaceTextureAvailable(surface: android.graphics.SurfaceTexture, width: Int, height: Int) {
                surfaceReady = true
                try {
                    player.setSurface(android.view.Surface(surface))
                    startVideoIfReady()
                } catch (error: Exception) {
                    android.util.Log.e("OxideOffline", "Battle video surface failed", error)
                }
            }
            override fun onSurfaceTextureSizeChanged(surface: android.graphics.SurfaceTexture, width: Int, height: Int) = Unit
            override fun onSurfaceTextureDestroyed(surface: android.graphics.SurfaceTexture): Boolean {
                surfaceReady = false
                return true
            }
            override fun onSurfaceTextureUpdated(surface: android.graphics.SurfaceTexture) = Unit
        }
        player.setOnPreparedListener { mp ->
            prepared = true
            mp.isLooping = false
            val videoWidth = mp.videoWidth.toFloat().coerceAtLeast(1f)
            val videoHeight = mp.videoHeight.toFloat().coerceAtLeast(1f)
            texture.post {
                val viewWidth = texture.width.toFloat().coerceAtLeast(1f)
                val viewHeight = texture.height.toFloat().coerceAtLeast(1f)
                val scale = maxOf(viewWidth / videoWidth, viewHeight / videoHeight)
                val scaledWidth = videoWidth * scale
                val scaledHeight = videoHeight * scale
                val matrix = android.graphics.Matrix()
                matrix.setScale(scaledWidth / viewWidth, scaledHeight / viewHeight, viewWidth / 2f, viewHeight / 2f)
                texture.setTransform(matrix)
                startVideoIfReady()
            }
        }
        player.setOnErrorListener { _, what, extra ->
            android.util.Log.e("OxideOffline", "Battle video error: $what/$extra")
            true
        }
        try {
            player.setDataSource(this, Uri.parse("android.resource://$packageName/${R.raw.battle_video}"))
            player.setAudioStreamType(android.media.AudioManager.STREAM_MUSIC)
            player.prepareAsync()
        } catch (error: Exception) {
            android.util.Log.e("OxideOffline", "Battle video load failed", error)
        }

        val dialog = AlertDialog.Builder(this)
            .setTitle(title)
            .setView(videoFrame)
            .setPositiveButton("ЗАКРЫТЬ", null)
            .create()
        dialog.window?.setBackgroundDrawableResource(android.R.color.transparent)
        dialog.setOnDismissListener {
            try { if (player.isPlaying) player.stop() } catch (_: Exception) {}
            player.release()
            // Карточка нужна только для потерь. Полученная добыча идёт в боковую ленту.
            if (lootLost.isNotEmpty()) showBattleLootCard(emptyMap(), lootLost)
            if (lootGained.isNotEmpty()) showLootFeed(lootGained)
        }
        dialog.setOnShowListener {
            val windowWidth = (resources.displayMetrics.widthPixels - dp(20)).coerceAtLeast(dp(280))
            val addedHeight = windowWidth / 2
            val expandedHeight = (dp(112) + dp(74) + addedHeight)
                .coerceAtMost(resources.displayMetrics.heightPixels - dp(120))
            dialog.window?.setLayout(windowWidth, expandedHeight)
        }
        dialog.show()
    }

    private fun showBattleLootCard(
        lootGained: Map<String, Int>,
        lootLost: Map<String, Int>,
        dialogTitle: String = if (lootLost.isNotEmpty()) "ПРОЁБАННЫЙ ЛУТ" else "ЗАЛУТАЛ",
        gainedLabel: String = "ВЫБИЛ"
    ) {
        val entries = lootGained.map { Triple(it.key, it.value, true) } +
            lootLost.map { Triple(it.key, it.value, false) }
        if (entries.isEmpty()) return

        val grid = android.widget.GridLayout(this).apply {
            columnCount = 6
            setPadding(dp(6), dp(6), dp(6), dp(6))
        }
        entries.forEachIndexed { index, entry ->
            val (itemId, count, gained) = entry
            val surface = GradientDrawable().apply {
                setColor(0xFF20292D.toInt())
                cornerRadius = dp(7).toFloat()
                setStroke(dp(1), if (gained) 0xFF658F79.toInt() else 0xFF9A625B.toInt())
            }
            val card = CorrodeCard(this, surface, dp(2), dp(4)).apply {
                gravity = Gravity.CENTER
            }
            val iconId = itemIconDrawable(itemId)
            card.addView(ImageView(this).apply {
                setImageResource(if (iconId != 0) iconId else R.drawable.ic_item_placeholder)
                scaleType = ImageView.ScaleType.FIT_CENTER
                contentDescription = resourceName(itemId)
            }, LinearLayout.LayoutParams(dp(28), dp(28)))
            card.addView(label(resourceName(itemId), CorrodeTypography.Size.MICRO, true, Color.WHITE).apply {
                gravity = Gravity.CENTER
                textAlignment = View.TEXT_ALIGNMENT_CENTER
                maxLines = 2
            }, LinearLayout.LayoutParams(-1, dp(25)))
            card.addView(label(if (gained) "$gainedLabel ×$count" else "ПРОЕБАЛ ×$count",
                CorrodeTypography.Size.MICRO, true, if (gained) 0xFF9BD2AC.toInt() else 0xFFFF9A8D.toInt()).apply {
                gravity = Gravity.CENTER
                textAlignment = View.TEXT_ALIGNMENT_CENTER
                maxLines = 1
            }, LinearLayout.LayoutParams(-1, dp(15)))
            grid.addView(card, android.widget.GridLayout.LayoutParams(
                android.widget.GridLayout.spec(index / 6),
                android.widget.GridLayout.spec(index % 6, 1f)
            ).apply {
                width = 0
                height = dp(78)
                setMargins(dp(2), dp(2), dp(2), dp(2))
            })
        }
        val scroll = android.widget.ScrollView(this).apply {
            addView(grid)
            isFillViewport = true
        }
        android.app.AlertDialog.Builder(this)
            .setTitle(dialogTitle)
            .setView(scroll)
            .setPositiveButton("Закрыть", null)
            .show()
    }

    private fun showCraftResourceFeed(cost: Map<String, Int>) {
        val host = screenOverlay ?: return
        val feed = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.START
            setPadding(dp(8), dp(4), dp(8), dp(4))
        }
        cost.filterValues { it > 0 }.entries.forEachIndexed { index, (id, count) ->
            val haze = FrameLayout(this).apply {
                background = GradientDrawable().apply {
                    setColor(0x337F2925)
                    cornerRadius = dp(13).toFloat()
                }
                alpha = 0f
                translationX = -dp(150).toFloat()
            }
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(9), dp(6), dp(12), dp(6))
                background = GradientDrawable().apply {
                    setColor(0xDD302321.toInt())
                    cornerRadius = dp(10).toFloat()
                    setStroke(dp(1), 0x99C66D62.toInt())
                }
            }
            val iconId = itemIconDrawable(id)
            row.addView(ImageView(this).apply {
                setImageResource(if (iconId != 0) iconId else R.drawable.ic_item_placeholder)
                scaleType = ImageView.ScaleType.FIT_CENTER
                contentDescription = resourceName(id)
            }, LinearLayout.LayoutParams(dp(28), dp(28)).apply { rightMargin = dp(8) })
            row.addView(label("${resourceName(id)}  −$count", CorrodeTypography.Size.REPORT, true, 0xFFFFB0A5.toInt()).apply {
                maxLines = 1
            })
            haze.addView(row)
            feed.addView(haze, LinearLayout.LayoutParams(-2, -2).apply {
                setMargins(0, dp(3), 0, dp(3))
            })
            haze.animate().alpha(1f).translationX(0f)
                .setStartDelay(index * 280L)
                .setDuration(320)
                .setInterpolator(DecelerateInterpolator()).start()
        }
        val params = FrameLayout.LayoutParams(-2, -2, Gravity.START or Gravity.CENTER_VERTICAL)
            .apply { setMargins(dp(6), 0, dp(6), dp(8)) }
        host.addView(feed, params)
        feed.postDelayed({
            feed.animate().alpha(0f).translationX(-dp(100).toFloat())
                .setDuration(300).withEndAction { host.removeView(feed) }.start()
        }, 2200L + cost.size * 280L)
    }

    private fun craftFromBaseStorage(
        item: String,
        tier: Int,
        cost: Map<String, Int>,
        count: Int = 1,
        batches: Int = 1
    ): Boolean {
        // GameStore.craftItem atomically consumes resources from base_storage and adds output to inventory.
        val crafted = store.craftItem(item, tier, cost, count, batches)
        if (crafted) {
            val output = mapOf(item to (count * batches))
            val consumed = cost.mapValues { (_, amount) -> amount * batches }
            pendingScreenEffects += {
                showLootFeed(output)
                showCraftResourceFeed(consumed)
            }
        }
        return crafted
    }

    private fun showLootFeed(loot: Map<String, Int>) {
        val host = screenOverlay ?: return
        val feed = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.END
            setPadding(dp(8), dp(4), dp(8), dp(4))
        }
        loot.entries.forEach { (id, count) ->
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(9), dp(6), dp(12), dp(6))
                background = GradientDrawable().apply {
                    setColor(0xDD20292D.toInt())
                    cornerRadius = dp(10).toFloat()
                    setStroke(dp(1), 0x667F969C)
                }
                alpha = 0f
                translationX = dp(150).toFloat()
            }
            val iconId = itemIconDrawable(id)
            if (iconId != 0) {
                row.addView(ImageView(this).apply {
                    setImageResource(iconId)
                    scaleType = ImageView.ScaleType.FIT_CENTER
                    contentDescription = itemNames[id] ?: id
                }, LinearLayout.LayoutParams(dp(28), dp(28)).apply { rightMargin = dp(8) })
            } else {
                row.addView(ImageView(this).apply {
                    setImageResource(R.drawable.ic_item_placeholder)
                    scaleType = ImageView.ScaleType.FIT_CENTER
                    contentDescription = itemNames[id] ?: id
                }, LinearLayout.LayoutParams(dp(28), dp(28)).apply { rightMargin = dp(8) })
            }
            row.addView(label("${itemNames[id] ?: id}  +$count", CorrodeTypography.Size.REPORT, true, Color.WHITE).apply {
                maxLines = 1
            })
            feed.addView(row, LinearLayout.LayoutParams(-2, -2).apply {
                setMargins(0, dp(3), 0, dp(3))
            })
            row.animate().alpha(1f).translationX(0f)
                .setStartDelay((feed.childCount - 1) * 280L)
                .setDuration(320)
                .setInterpolator(DecelerateInterpolator()).start()
        }
        val params = FrameLayout.LayoutParams(-2, -2, Gravity.END or Gravity.CENTER_VERTICAL)
            .apply { setMargins(dp(6), 0, dp(6), dp(8)) }
        host.addView(feed, params)
        feed.postDelayed({
            feed.animate().alpha(0f).translationX(dp(100).toFloat())
                .setDuration(300).withEndAction { host.removeView(feed) }.start()
        }, 2200L + loot.size * 280L)
    }

    private fun resourceName(id: String) = when (id) {
        "wood" -> "Дерево"
        "stone" -> "Камень"
        "cloth" -> "Ткань"
        "scrap" -> "Скрап"
        "fuel", "lowgradefuel" -> "Топливо"
        "food", "fat_animal" -> "Жир животного"
        "metal", "metal_fragments" -> "Фрагменты металла"
        "hqm" -> "МВК"
        "hq_metal_ore", "ore_hqm" -> "МВК-руда"
        "ore_metal", "metal_ore" -> "Металлическая руда"
        "ore_sulfur" -> "Серная руда"
        "pipe" -> "Труба"
        "keycard_green" -> "Зелёная карта"
        "keycard_blue" -> "Синяя карта"
        "keycard_red" -> "Красная карта"
        "hazmat" -> "Противогаз"
        "roadsign" -> "Дорожный знак"
        "gears" -> "Шестерни"
        "metal_blade" -> "Металлическое лезвие"
        "metal_spring" -> "Пружина"
        "propanetank" -> "Баллон пропана"
        "bandage" -> "Бинт"
        "bow" -> "Охотничий лук"
        "arrow" -> "Стрелы"
        else -> itemNames[id] ?: id
    }

    private fun formatFarmElapsedTime(startedAt: Long): String {
        val elapsed = (System.currentTimeMillis() / 1000L - startedAt).coerceAtLeast(0L)
        val hours = elapsed / 3600L
        val minutes = (elapsed % 3600L) / 60L
        val seconds = elapsed % 60L
        return String.format("%02d:%02d:%02d", hours, minutes, seconds)
    }

    private fun formatEventTime(seconds: Long): String {
        val safe = seconds.coerceAtLeast(0L)
        val hours = safe / 3600L
        val minutes = (safe % 3600L) / 60L
        val secs = safe % 60L
        return if (hours > 0) String.format("%02d:%02d:%02d", hours, minutes, secs) else String.format("%02d:%02d", minutes, secs)
    }

    private fun showEventsDialog() {
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(8), dp(14), dp(8))
        }
        fun eventCard(imageRes: Int, title: String, timer: TextView, action: () -> Unit): FrameLayout {
            val card = CorrodeCardFrame(this, corrodeTileBackground()).apply {
                clipToOutline = true
                isClickable = true
                isFocusable = true
                setCardClickListener(this) { action() }
            }
            card.addView(ImageView(this).apply {
                setImageResource(imageRes)
                scaleType = ImageView.ScaleType.CENTER_CROP
                setColorFilter(0x66000000, PorterDuff.Mode.SRC_ATOP)
                contentDescription = title
            }, FrameLayout.LayoutParams(-1, -1))
            val shade = View(this).apply {
                background = GradientDrawable(
                    GradientDrawable.Orientation.TOP_BOTTOM,
                    intArrayOf(0x0010181C, 0xE610181C.toInt())
                )
            }
            card.addView(shade, FrameLayout.LayoutParams(-1, -1))
            val texts = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.BOTTOM
                setPadding(dp(13), dp(9), dp(13), dp(10))
            }
            texts.addView(label(title, CorrodeTypography.Size.EMPHASIS, true, Color.WHITE))
            texts.addView(timer)
            card.addView(texts, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM))
            return card
        }
        val airdropTimer = label("Загрузка таймера…", CorrodeTypography.Size.REPORT, true, 0xFFFFD18B.toInt())
        val airdropCard = eventCard(R.drawable.corrode_airdrop_event, "АИРДРОП", airdropTimer) { showAirdropDetails() }
        body.addView(airdropCard, LinearLayout.LayoutParams(-1, dp(112)).apply { bottomMargin = dp(10) })
        val heliTimer = label("Загрузка таймера…", CorrodeTypography.Size.REPORT, true, 0xFFFFD18B.toInt())
        val heliCard = eventCard(R.drawable.corrode_heli_event, "БОЕВОЙ ВЕРТОЛЁТ", heliTimer) { showHeliDetails() }
        body.addView(heliCard, LinearLayout.LayoutParams(-1, dp(112)))
        val dialog = AlertDialog.Builder(this).setView(body).create().apply {
            window?.setBackgroundDrawableResource(android.R.color.transparent)
        }
        val handler = Handler(Looper.getMainLooper())
        var previousAirdropJoined = false
        var previousHeliShooting = false
        val tick = object : Runnable {
            override fun run() {
                if (!dialog.isShowing) return
                val state = store.eventsSnapshot()
                val now = System.currentTimeMillis() / 1000L
                if (previousAirdropJoined && !state.airdropJoined && state.airdropActiveUntil == 0L) {
                    toast("✈️ Аирдроп захвачен. Военный груз отправлен на склад базы.")
                }
                if (previousHeliShooting && !state.heliShooting && state.heliHp == 0) {
                    toast("🚁 Вертолёт сбит! Трофеи отправлены на склад базы.")
                }
                previousAirdropJoined = state.airdropJoined
                previousHeliShooting = state.heliShooting
                airdropTimer.text = when {
                    state.airdropActiveUntil > now && state.airdropJoined -> "Ты зарегистрирован · до завершения: ${formatEventTime(state.airdropActiveUntil - now)}"
                    state.airdropActiveUntil > now -> "Контейнер в пути · ${formatEventTime(state.airdropActiveUntil - now)}"
                    else -> "До следующего сброса: ${formatEventTime(state.airdropNextAt - now)}"
                }
                heliTimer.text = when {
                    state.heliActiveUntil > now && state.heliShooting -> "Идёт атака · ${state.heliHp}/300 HP"
                    state.heliActiveUntil > now -> "В небе · ${formatEventTime(state.heliActiveUntil - now)}"
                    else -> "До патруля: ${formatEventTime(state.heliNextAt - now)}"
                }
                handler.postDelayed(this, 1000L)
            }
        }
        dialog.setOnDismissListener { handler.removeCallbacksAndMessages(null) }
        dialog.show()
        tick.run()
    }

    private fun showAirdropDetails() {
        val state = store.eventsSnapshot(); val now = System.currentTimeMillis() / 1000L; val active = state.airdropActiveUntil > now
        val message = "Военный контейнер появляется каждые 5 часов. Регистрация открыта 5 минут (300 секунд). Если зарегистрироваться до завершения таймера, награда автоматически поступит на склад базы.\n\n" +
            "ГАРАНТИРОВАНО:\n• Скрап: 150–300\n• Пистолетные патроны: 20–40\n• Патроны 5.56: 20–40\n\n" +
            "СЛУЧАЙНЫЙ ДРОП:\n• СМГ — 50% / ПЭшка — 50%\n• Броня дорожных знаков — 70% / МВК-броня — 30%\n• Взрывчатка — 20%; внутри этого шанса С4 и ракета — по 50% (по 10% от общего броска)."
        val dialog = AlertDialog.Builder(this).setTitle("✈️ АИРДРОП").setMessage(message).setNegativeButton("Назад", null).setPositiveButton(if (state.airdropJoined) "Уже зарегистрирован" else "Бежать к контейнеру", null).create()
        dialog.setOnShowListener { dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            if (!active) {
                toast("Аирдроп сейчас не активен")
            } else {
                when (store.joinAirdrop()) {
                    "joined" -> { toast("🏃 Ты зарегистрировался на аирдроп. Награда поступит после завершения события."); dialog.dismiss(); render() }
                    "busy" -> toast("Сначала вернись с текущей вылазки")
                    else -> toast("Не удалось присоединиться к событию")
                }
            }
            if (dialog.isShowing) dialog.dismiss()
        } }
        dialog.show()
    }

    private fun showHeliDetails() {
        val state = store.eventsSnapshot(); val now = System.currentTimeMillis() / 1000L; val active = state.heliActiveUntil > now
        val message = "Боевой вертолёт появляется каждые 6 часов и остаётся в небе 10 минут (600 секунд). Прочность — 300 HP.\n\n" +
            "ДЛЯ АТАКИ:\n• АК-47 должен находиться в рюкзаке\n• Нужны патроны 5.56 в рюкзаке\n• Автоматический огонь: 5 патронов каждые 3 секунды, каждый патрон снимает 1 HP\n• Во время атаки вертолёт не улетает. При прекращении огня таймер ухода запускается заново на 3 минуты.\n\n" +
            "НАГРАДА ЗА СБИТИЕ:\n• Скрап: 300–600\n• МВК: 150–250\n• Патроны 5.56: 100–200\n• Ракета или С4: 50/50\n• Автоматическая турель: 50%\n\nНаграда поступает на склад базы."
        val actionLabel = when { !active -> "Закрыть"; state.heliShooting -> "Прекратить огонь"; store.amount("ak47") <= 0 -> "Нужен АК-47"; state.heliAmmo <= 0 -> "Нет патронов"; else -> "Открыть огонь" }
        val dialog = AlertDialog.Builder(this).setTitle("🚁 БОЕВОЙ ВЕРТОЛЁТ").setMessage(message).setNegativeButton("Назад", null).setPositiveButton(actionLabel, null).create()
        dialog.setOnShowListener { dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            when { !active -> toast("Вертолёт сейчас не активен"); state.heliShooting -> { store.stopHeliAttack(); toast("Огонь прекращён. Вертолёт останется ещё на 3 минуты.") }; store.amount("ak47") <= 0 -> toast("АК-47 должен находиться в рюкзаке"); state.heliAmmo <= 0 -> toast("Нужны патроны 5.56 в рюкзаке"); else -> when (store.startHeliAttack()) { "started" -> toast("🔥 Огонь открыт!"); "no_ak" -> toast("Положи АК-47 в рюкзак"); "no_ammo" -> toast("Нет патронов 5.56"); else -> toast("Атака уже идёт или событие завершено") } }
            dialog.dismiss(); render()
        } }
        dialog.show()
    }
    private fun showSettingsDialog() {
        val prefs = getSharedPreferences("mini_rust_settings", MODE_PRIVATE)
        val musicValue = prefs.getInt("background_music_volume", 70).coerceIn(0, 100)
        val effectsValue = prefs.getInt("action_sounds_volume", 80).coerceIn(0, 100)
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(22), dp(8), dp(22), dp(4))
        }

        val savedPushEnabled = getSharedPreferences("corrode_push", MODE_PRIVATE)
            .getBoolean(CorrodeRuStorePushRegistration.KEY_NOTIFICATIONS_ENABLED, false)
        val notificationPermissionGranted = Build.VERSION.SDK_INT < 33 ||
            checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) ==
            android.content.pm.PackageManager.PERMISSION_GRANTED
        val pushCheckbox = android.widget.CheckBox(this).apply {
            text = "Push-уведомления"
            setTextColor(0xFFEAF0F2.toInt())
            isChecked = savedPushEnabled && notificationPermissionGranted
            contentDescription = "Включить игровые push-уведомления CORRODE"
        }
        pushNotificationsCheckbox = pushCheckbox
        if (savedPushEnabled && !notificationPermissionGranted) {
            CorrodeRuStorePushRegistration.setEnabled(this, false)
        }
        pushCheckbox.setOnCheckedChangeListener { _, checked ->
            if (
                checked &&
                Build.VERSION.SDK_INT >= 33 &&
                checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) !=
                android.content.pm.PackageManager.PERMISSION_GRANTED
            ) {
                requestPermissions(
                    arrayOf(android.Manifest.permission.POST_NOTIFICATIONS),
                    pushNotificationPermissionRequest
                )
            } else {
                CorrodeRuStorePushRegistration.setEnabled(this, checked)
            }
        }
        layout.addView(pushCheckbox, LinearLayout.LayoutParams(-1, dp(44)))
        layout.addView(
            label("Оповещения о рейдах, событиях мира и важных сообщениях.", CorrodeTypography.Size.REPORT, false, 0xFFB8C2C8.toInt()),
            LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(12) }
        )

        fun addVolumeControl(title: String, key: String, initialValue: Int) {
            val valueLabel = label("$title: $initialValue%", CorrodeTypography.Size.REPORT, true, 0xFFEAF0F2.toInt())
            layout.addView(valueLabel, LinearLayout.LayoutParams(-1, -2))
            val seekBar = SeekBar(this).apply {
                max = 100
                progress = initialValue
                contentDescription = title
            }
            seekBar.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(seekBar: SeekBar?, progress: Int, fromUser: Boolean) {
                    valueLabel.text = "$title: $progress%"
                    if (fromUser) {
                        prefs.edit().putInt(key, progress).apply()
                        if (key == "background_music_volume") updateBackgroundMusicVolume(progress)
                    }
                }
                override fun onStartTrackingTouch(seekBar: SeekBar?) {}
                override fun onStopTrackingTouch(seekBar: SeekBar?) {}
            })
            layout.addView(seekBar, LinearLayout.LayoutParams(-1, dp(44)).apply {
                bottomMargin = dp(12)
            })
        }

        layout.addView(
            label("Резервная копия сохраняет локальный прогресс в отдельный файл. Храни файл вне телефона.", CorrodeTypography.Size.REPORT, false, 0xFFB8C2C8.toInt()),
            LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(8) }
        )
        val exportButton = Button(this).apply {
            text = "Экспортировать сохранение"
            setOnClickListener {
                val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "application/octet-stream"
                    putExtra(Intent.EXTRA_TITLE, "CORRODE-save-${System.currentTimeMillis()}.db")
                }
                startActivityForResult(intent, databaseExportRequest)
            }
        }
        layout.addView(exportButton, LinearLayout.LayoutParams(-1, dp(48)).apply {
            bottomMargin = dp(6)
        })

        val importButton = Button(this).apply {
            text = "Восстановить сохранение"
            setOnClickListener {
                AlertDialog.Builder(this@MainActivity)
                    .setTitle("Восстановление сохранения")
                    .setMessage("Текущий прогресс будет заменён выбранным файлом. Перед продолжением рекомендуется экспортировать текущую копию.")
                    .setNegativeButton("Отмена", null)
                    .setPositiveButton("Выбрать файл") { _, _ ->
                        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                            addCategory(Intent.CATEGORY_OPENABLE)
                            type = "*/*"
                            putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("application/octet-stream", "application/x-sqlite3", "application/vnd.sqlite3"))
                        }
                        startActivityForResult(intent, databaseImportRequest)
                    }
                    .show()
            }
        }
        layout.addView(importButton, LinearLayout.LayoutParams(-1, dp(48)).apply {
            bottomMargin = dp(14)
        })

        addVolumeControl("Фоновая музыка", "background_music_volume", musicValue)
        addVolumeControl("Звуки действий", "action_sounds_volume", effectsValue)
        AlertDialog.Builder(this)
            .setTitle("Настройки")
            .setView(ScrollView(this).apply { addView(layout) })
            .setPositiveButton("Готово", null)
            .show()
    }

    private fun baseName(level: String) = when (level) {
        "twig" -> "Солома"
        "wood" -> "Дерево"
        "stone" -> "Камень"
        "metal" -> "Металл"
        "hqm" -> "МВК"
        else -> level
    }

    private fun toast(message: String) =
        android.widget.Toast.makeText(this, message, android.widget.Toast.LENGTH_SHORT).show()
}


private class FullscreenVideoFrame(context: android.content.Context) : FrameLayout(context) {
    private var videoAspectRatio = 0f

    fun setVideoSize(videoWidth: Int, videoHeight: Int) {
        if (videoWidth > 0 && videoHeight > 0) {
            videoAspectRatio = videoWidth.toFloat() / videoHeight.toFloat()
            requestLayout()
        }
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val width = MeasureSpec.getSize(widthMeasureSpec)
        val height = MeasureSpec.getSize(heightMeasureSpec)
        setMeasuredDimension(width, height)

        if (childCount == 0) return
        val aspect = videoAspectRatio
        val childWidth: Int
        val childHeight: Int
        if (aspect > 0f && width > 0 && height > 0) {
            // Scale until the whole screen is covered; excess is cropped symmetrically.
            val scale = maxOf(width.toFloat() / (width / aspect).coerceAtLeast(1f), height.toFloat() / height)
            childWidth = maxOf(width, (height * aspect).toInt())
            childHeight = maxOf(height, (width / aspect).toInt())
        } else {
            childWidth = width
            childHeight = height
        }
        getChildAt(0).measure(
            MeasureSpec.makeMeasureSpec(childWidth, MeasureSpec.EXACTLY),
            MeasureSpec.makeMeasureSpec(childHeight, MeasureSpec.EXACTLY)
        )
    }

    override fun onLayout(changed: Boolean, left: Int, top: Int, right: Int, bottom: Int) {
        if (childCount == 0) return
        val child = getChildAt(0)
        val childLeft = (width - child.measuredWidth) / 2
        val childTop = (height - child.measuredHeight) / 2
        child.layout(childLeft, childTop, childLeft + child.measuredWidth, childTop + child.measuredHeight)
    }
}

private class SwipeFrameLayout(
    context: android.content.Context,
    private val onSwipe: (Int) -> Unit
) : FrameLayout(context) {
    private val touchSlop = ViewConfiguration.get(context).scaledTouchSlop
    private var downX = 0f
    private var downY = 0f
    private var horizontalSwipe = false

    init {
        // Also receive gestures that start on empty parts of the screen.
        isClickable = true
    }

    override fun onInterceptTouchEvent(event: MotionEvent): Boolean {
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                downX = event.x
                downY = event.y
                horizontalSwipe = false
            }
            MotionEvent.ACTION_MOVE -> {
                val dx = event.x - downX
                val dy = event.y - downY
                if (kotlin.math.abs(dx) > touchSlop &&
                    kotlin.math.abs(dx) > kotlin.math.abs(dy) * 1.2f) {
                    horizontalSwipe = true
                    return true
                }
            }
        }
        return super.onInterceptTouchEvent(event)
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                downX = event.x
                downY = event.y
                horizontalSwipe = false
                return true
            }
            MotionEvent.ACTION_MOVE -> {
                val dx = event.x - downX
                val dy = event.y - downY
                if (kotlin.math.abs(dx) > touchSlop &&
                    kotlin.math.abs(dx) > kotlin.math.abs(dy) * 1.2f) {
                    horizontalSwipe = true
                }
                return true
            }
            MotionEvent.ACTION_UP -> {
                val dx = event.x - downX
                if (horizontalSwipe && kotlin.math.abs(dx) > 48f * resources.displayMetrics.density) {
                    onSwipe(if (dx < 0f) 1 else -1)
                }
                horizontalSwipe = false
                return true
            }
            MotionEvent.ACTION_CANCEL -> {
                horizontalSwipe = false
                return true
            }
        }
        return true
    }
}

private class SnowOverlay(context: android.content.Context) : View(context) {
    private data class Flake(var x: Float, var y: Float, val radius: Float, val speed: Float, val drift: Float)
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE }
    private val density = resources.displayMetrics.density
    private val flakes = ArrayList<Flake>()
    private var lastFrame = 0L
    init {
        isClickable = false; isFocusable = false
        val random = java.util.Random(27L)
        repeat(34) { flakes.add(Flake(random.nextFloat(), random.nextFloat(), (1f + random.nextFloat() * 1.5f) * density, (14f + random.nextFloat() * 24f) * density, (random.nextFloat() - 0.5f) * 13f * density)) }
    }
    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val now = System.nanoTime()
        val dt = if (lastFrame == 0L) 0f else ((now - lastFrame) / 1_000_000_000f).coerceAtMost(0.05f)
        lastFrame = now; paint.alpha = 145
        val w = width.toFloat().coerceAtLeast(1f); val h = height.toFloat().coerceAtLeast(1f)
        flakes.forEach { flake ->
            flake.y += flake.speed * dt / h; flake.x += flake.drift * dt / w
            if (flake.y > 1.03f) { flake.y = -0.03f; flake.x = (flake.x + 0.31f) % 1f }
            if (flake.x < -0.03f) flake.x = 1.03f
            if (flake.x > 1.03f) flake.x = -0.03f
            canvas.drawCircle(flake.x * w, flake.y * h, flake.radius, paint)
        }
        postInvalidateDelayed(33L)
    }
}