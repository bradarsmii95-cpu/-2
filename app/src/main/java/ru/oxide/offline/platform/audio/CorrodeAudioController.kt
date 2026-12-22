package ru.oxide.offline.platform.audio
import android.app.Activity
import android.content.Context
import android.media.AudioManager
import android.media.MediaPlayer
import android.view.SoundEffectConstants
import ru.oxide.offline.R

/** Owns background music and short UI/action sounds for the Activity lifecycle. */
internal class CorrodeAudioController(private val activity: Activity) {
    private var backgroundMusic: MediaPlayer? = null
    private var uiSoundPlayer: MediaPlayer? = null

    fun startBackgroundMusic() {
        if (activity.isFinishing || activity.isDestroyed) return
        val player = backgroundMusic ?: try {
            MediaPlayer.create(activity, R.raw.music)?.apply {
                isLooping = true
                val volume = activity.getSharedPreferences("mini_rust_settings", Context.MODE_PRIVATE)
                    .getInt("background_music_volume", 70).coerceIn(0, 100) / 100f
                setVolume(volume, volume)
                setOnErrorListener { mp, _, _ ->
                    if (backgroundMusic === mp) backgroundMusic = null
                    mp.release()
                    true
                }
                backgroundMusic = this
            }
        } catch (error: Exception) {
            android.util.Log.e("OxideOffline", "Background music init failed", error)
            null
        } ?: return
        try {
            if (!player.isPlaying) player.start()
        } catch (error: Exception) {
            android.util.Log.e("OxideOffline", "Background music start failed", error)
        }
    }

    fun pauseBackgroundMusic() {
        backgroundMusic?.pause()
    }

    fun playUiSound(resourceId: Int) {
        try {
            uiSoundPlayer?.let { previous ->
                try { if (previous.isPlaying) previous.stop() } catch (_: Exception) {}
                previous.release()
            }
            uiSoundPlayer = MediaPlayer.create(activity, resourceId)?.apply {
                setOnCompletionListener { player ->
                    if (uiSoundPlayer === player) uiSoundPlayer = null
                    player.release()
                }
                setOnErrorListener { player, _, _ ->
                    if (uiSoundPlayer === player) uiSoundPlayer = null
                    player.release()
                    true
                }
                start()
            }
        } catch (error: Exception) {
            android.util.Log.e("OxideOffline", "UI sound playback failed", error)
            uiSoundPlayer?.release()
            uiSoundPlayer = null
        }
    }

    fun playActionClickSound(inWarehouse: Boolean) {
        if (inWarehouse) return
        val volume = activity.getSharedPreferences("mini_rust_settings", Context.MODE_PRIVATE)
            .getInt("action_sounds_volume", 80).coerceIn(0, 100) / 100f
        if (volume > 0f) {
            (activity.getSystemService(Context.AUDIO_SERVICE) as AudioManager)
                .playSoundEffect(SoundEffectConstants.CLICK, volume)
        }
    }

    fun updateBackgroundMusicVolume(progress: Int) {
        val volume = progress.coerceIn(0, 100) / 100f
        backgroundMusic?.setVolume(volume, volume)
    }

    fun release() {
        backgroundMusic?.let { player ->
            try { if (player.isPlaying) player.stop() } catch (_: Exception) {}
            player.release()
        }
        backgroundMusic = null
        uiSoundPlayer?.release()
        uiSoundPlayer = null
    }
}
