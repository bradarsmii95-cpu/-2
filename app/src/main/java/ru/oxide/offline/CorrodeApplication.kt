package ru.oxide.offline

import android.app.Application
import android.util.Log
import ru.rustore.sdk.pushclient.RuStorePushClient

class CorrodeApplication : Application() {
    override fun onCreate() {
        super.onCreate()

        val projectId = BuildConfig.RUSTORE_PUSH_PROJECT_ID
        if (projectId.isBlank()) {
            Log.i(TAG, "RuStore Push is not configured yet; project ID is missing")
            return
        }

        RuStorePushClient.init(
            application = this,
            projectId = projectId
        )
        Log.i(TAG, "RuStore Push SDK initialization requested")
    }

    companion object {
        private const val TAG = "CorrodeRuStore"
    }
}
