package ru.oxide.offline

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.util.Log
import androidx.core.app.NotificationCompat
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage

/**
 * Receives CORRODE push messages.
 *
 * The current stage stores refreshed FCM tokens locally. They will be sent to
 * the authenticated CORRODE backend after player identity/API configuration
 * is implemented; never log or expose the token.
 */
class CorrodeMessagingService : FirebaseMessagingService() {

    override fun onNewToken(token: String) {
        super.onNewToken(token)
        getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_FCM_TOKEN, token)
            .putLong(KEY_TOKEN_UPDATED_AT, System.currentTimeMillis())
            .apply()
        Log.i(TAG, "FCM registration token refreshed")
        CorrodePushRegistration.sync(this)
    }

    override fun onMessageReceived(message: RemoteMessage) {
        super.onMessageReceived(message)

        val title = message.data["title"]
            ?: message.notification?.title
            ?: "CORRODE"
        val body = message.data["body"]
            ?: message.notification?.body
            ?: return

        showNotification(title, body, message.data)
    }

    override fun onDeletedMessages() {
        super.onDeletedMessages()
        Log.w(TAG, "FCM reported deleted pending messages; a server sync will be required")
    }

    private fun showNotification(title: String, body: String, data: Map<String, String>) {
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        ensureNotificationChannel(manager)

        val launchIntent = packageManager.getLaunchIntentForPackage(packageName)
            ?: Intent(this, MainActivity::class.java)
        launchIntent.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        data["eventId"]?.let { launchIntent.putExtra(EXTRA_EVENT_ID, it) }
        data["destination"]?.let { launchIntent.putExtra(EXTRA_DESTINATION, it) }

        val pendingIntent = PendingIntent.getActivity(
            this,
            NOTIFICATION_REQUEST_CODE,
            launchIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or
                (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) PendingIntent.FLAG_IMMUTABLE else 0)
        )

        val notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(applicationInfo.icon)
            .setContentTitle(title)
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setContentIntent(pendingIntent)
            .setAutoCancel(true)
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .build()

        manager.notify((System.currentTimeMillis() % Int.MAX_VALUE).toInt(), notification)
    }

    private fun ensureNotificationChannel(manager: NotificationManager) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Уведомления CORRODE",
                NotificationManager.IMPORTANCE_DEFAULT
            ).apply {
                description = "Игровые события и важные сообщения"
            }
            manager.createNotificationChannel(channel)
        }
    }

    companion object {
        const val PREFERENCES = "corrode_push"
        const val KEY_FCM_TOKEN = "fcm_token"
        const val KEY_TOKEN_UPDATED_AT = "fcm_token_updated_at"
        const val EXTRA_EVENT_ID = "corrode_event_id"
        const val EXTRA_DESTINATION = "corrode_destination"

        private const val TAG = "CorrodeFCM"
        private const val CHANNEL_ID = "corrode_events"
        private const val NOTIFICATION_REQUEST_CODE = 4107
    }
}
