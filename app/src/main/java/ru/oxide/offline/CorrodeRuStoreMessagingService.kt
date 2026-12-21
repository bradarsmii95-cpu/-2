package ru.oxide.offline

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.util.Log
import androidx.core.app.NotificationCompat
import ru.rustore.sdk.pushclient.messaging.exception.RuStorePushClientException
import ru.rustore.sdk.pushclient.messaging.model.RemoteMessage
import ru.rustore.sdk.pushclient.messaging.service.RuStoreMessagingService

class CorrodeRuStoreMessagingService : RuStoreMessagingService() {

    override fun onNewToken(token: String) {
        super.onNewToken(token)
        CorrodeRuStorePushRegistration.saveToken(this, token)
    }

    override fun onMessageReceived(message: RemoteMessage) {
        super.onMessageReceived(message)

        // RuStore SDK displays messages containing a notification payload itself.
        // Data-only messages are rendered here using CORRODE's notification style.
        if (message.notification != null) return

        val title = message.data["title"] ?: "CORRODE"
        val body = message.data["body"] ?: message.data["message"] ?: return
        showNotification(title, body, message.data)
    }

    override fun onDeletedMessages() {
        super.onDeletedMessages()
        Log.w(TAG, "RuStore reported deleted pending messages")
    }

    override fun onError(errors: List<RuStorePushClientException>) {
        super.onError(errors)
        errors.forEach { error ->
            Log.w(TAG, "RuStore Push SDK error: ${error.javaClass.simpleName}")
        }
    }

    private fun showNotification(title: String, body: String, data: Map<String, String>) {
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        ensureNotificationChannel(manager)

        val launchIntent = packageManager.getLaunchIntentForPackage(packageName)
            ?: Intent(this, MainActivity::class.java)
        launchIntent.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        data["eventId"]?.let { launchIntent.putExtra(CorrodeMessagingService.EXTRA_EVENT_ID, it) }
        data["destination"]?.let { launchIntent.putExtra(CorrodeMessagingService.EXTRA_DESTINATION, it) }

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
        private const val TAG = "CorrodeRuStore"
        private const val CHANNEL_ID = "corrode_events"
        private const val NOTIFICATION_REQUEST_CODE = 4108
    }
}
