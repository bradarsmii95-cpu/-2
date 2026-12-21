package ru.oxide.offline

import android.content.Context
import android.util.Log
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.functions.FirebaseFunctions
import com.google.firebase.messaging.FirebaseMessaging

/**
 * Links this installation to an anonymous Firebase player identity and
 * registers its current FCM token with the trusted callable backend.
 */
object CorrodePushRegistration {
    private const val TAG = "CorrodePush"
    private const val PREFS = "corrode_push"
    private const val KEY_REGISTERED_TOKEN = "registered_fcm_token"

    fun sync(context: Context) {
        val appContext = context.applicationContext
        FirebaseMessaging.getInstance().token
            .addOnSuccessListener { token ->
                appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                    .edit()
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

        FirebaseFunctions.getInstance()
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
