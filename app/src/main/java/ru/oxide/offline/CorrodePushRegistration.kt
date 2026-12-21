package ru.oxide.offline

import android.content.Context
import android.util.Log
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.functions.FirebaseFunctions
import com.google.firebase.messaging.FirebaseMessaging

/**
 * Links this installation to an anonymous Firebase player identity and
 * registers its current FCM token with the trusted callable backend.
 *
 * Anonymous identity is a bootstrap identity for the offline-first client;
 * it can later be linked to a permanent account without changing the device
 * registration contract.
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
                registerToken(appContext, token)
            }
            .addOnFailureListener { error ->
                Log.w(TAG, "Unable to retrieve FCM token", error)
            }
    }

    private fun registerToken(context: Context, token: String) {
        val auth = FirebaseAuth.getInstance()
        val userTask = auth.currentUser?.let {
            com.google.android.gms.tasks.Tasks.forResult(it)
        } ?: auth.signInAnonymously()

        userTask
            .addOnSuccessListener {
                val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                if (prefs.getString(KEY_REGISTERED_TOKEN, null) == token) return@addOnSuccessListener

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
            .addOnFailureListener { error ->
                Log.w(TAG, "Firebase anonymous sign-in failed", error)
            }
    }
}
