package ru.oxide.offline.platform.updater

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.widget.Toast

class UpdateInstallReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)
        val message = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)
        when (status) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                val confirmIntent = intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)
                confirmIntent?.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                if (confirmIntent != null) context.startActivity(confirmIntent)
            }
            PackageInstaller.STATUS_SUCCESS ->
                Toast.makeText(context, "Обновление установлено", Toast.LENGTH_LONG).show()
            else -> {
                val detail = message?.takeIf { it.isNotBlank() } ?: "без описания от Android"
                Toast.makeText(context, "Android отклонил установку (код $status): $detail", Toast.LENGTH_LONG).show()
            }
        }
    }
}
