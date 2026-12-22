package ru.oxide.offline

import android.content.Context
import android.util.Log
import ru.rustore.sdk.pushclient.RuStorePushClient

/**
 * Stores the RuStore device token locally while the server-side RuStore API
 * integration is being prepared. The token is never written to logs.
 */
object CorrodeRuStorePushRegistration {
    private const val TAG = "CorrodeRuStore"
    private const val PREFS = "corrode_push"
    private const val KEY_REGISTERED_TOKEN = "registered_rustore_token"
    const val KEY_NOTIFICATIONS_ENABLED = "push_notifications_enabled"

    fun setEnabled(context: Context, enabled: Boolean) {
        val appContext = context.applicationContext
        val prefs = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        prefs.edit().putBoolean(KEY_NOTIFICATIONS_ENABLED, enabled).apply()

        if (enabled) {
            sync(appContext)
            return
        }

        if (BuildConfig.RUSTORE_PUSH_PROJECT_ID.isBlank()) return

        RuStorePushClient.deleteToken()
            .addOnSuccessListener {
                prefs.edit().remove(KEY_REGISTERED_TOKEN).apply()
                Log.i(TAG, "RuStore push token deleted")
            }
            .addOnFailureListener { error ->
                Log.w(TAG, "Unable to delete RuStore push token", error)
            }
    }

    fun sync(context: Context) {
        val appContext = context.applicationContext
        val prefs = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

        if (BuildConfig.RUSTORE_PUSH_PROJECT_ID.isBlank()) return
        if (!prefs.getBoolean(KEY_NOTIFICATIONS_ENABLED, false)) return

        RuStorePushClient.getToken()
            .addOnSuccessListener { token ->
                saveToken(appContext, token)
            }
            .addOnFailureListener { error ->
                Log.w(TAG, "Unable to obtain RuStore push token", error)
            }
    }

    fun saveToken(context: Context, token: String) {
        if (token.isBlank()) return
        context.applicationContext
            .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_REGISTERED_TOKEN, token)
            .apply()
        Log.i(TAG, "RuStore push token saved locally")
    }
}
