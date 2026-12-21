package ru.oxide.offline

import android.content.Context
import android.util.Log
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.functions.FirebaseFunctions
import com.google.firebase.messaging.FirebaseMessaging

/**
 * Keeps the existing FCM path available during migration.
 * RuStore token registration is handled independently by CorrodeRuStorePushRegistration.
 */
object CorrodePushRegistration {
    private const val TAG = "CorrodePush"
    private const val PREFS = "corrode_push"
    private const val KEY_REGISTERED_TOKEN = "registered_fcm_token"
    const val KEY_NOTIFICATIONS_ENABLED = "push_notifications_enabled"

    fun setEnabled(context: Context, enabled: Boolean) {
        val appContext = context.applicationContext
        val prefs = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        prefs.edit().putBoolean(KEY_NOTIFICATIONS_ENABLED, enabled).apply()
        CorrodeRuStorePushRegistration.setEnabled(appContext, enabled)

        if (enabled) {
            sync(appContext)
            return
        }

        val token = prefs.getString(CorrodeMessagingService.KEY_FCM_TOKEN, null) ?: return
        if (FirebaseAuth.getInstance().currentUser == null) return

        FirebaseFunctions.getInstance("europe-west1")
            .getHttpsCallable("unregisterDevice")
            .call(hashMapOf("token" to token))
            .addOnSuccessListener {
                prefs.edit().remove(KEY_REGISTERED_TOKEN).apply()
                Log.i(TAG, "Device unregistered from CORRODE backend")
            }
            .addOnFailureListener { error ->
                Log.w(TAG, "Backend device unregistration failed", error)
            }
    }

    fun sync(context: Context) {
        val appContext = context.applicationContext
        val prefs = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        if (!prefs.getBoolean(KEY_NOTIFICATIONS_ENABLED, false)) return

        CorrodeRuStorePushRegistration.sync(appContext)

        FirebaseMessaging.getInstance().token
            .addOnSuccessListener { token ->
                prefs.edit()
                    .putString(CorrodeMessagingService.KEY_FCM_TOKEN, token)
                    .apply()
                val auth = FirebaseAuth.getInstance()
                val currentUser = auth.currentUser
                if (currentUser != null) {
                    registerToken(appContext, token)
                } else {
                    auth.signInAnonymously()
                        .addOnSuccessListener { registerToken(appContext, token) }
                        .addOnFailureListener { error ->
                            Log.w(TAG, "Firebase anonymous sign-in failed", error)
                        }
                }
            }
            .addOnFailureListener { error ->
                Log.w(TAG, "Unable to retrieve FCM token", error)
            }
    }

    private fun registerToken(context: Context, token: String) {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        if (prefs.getString(KEY_REGISTERED_TOKEN, null) == token) return

        FirebaseFunctions.getInstance("europe-west1")
            .getHttpsCallable("registerDevice")
            .call(hashMapOf("token" to token))
            .addOnSuccessListener {
                prefs.edit().putString(KEY_REGISTERED_TOKEN, token).apply()
                Log.i(TAG, "Device registered with CORRODE backend")
            }
            .addOnFailureListener { error ->
                Log.w(TAG, "Backend device registration failed; it will retry next launch", error)
            }
    }
}
