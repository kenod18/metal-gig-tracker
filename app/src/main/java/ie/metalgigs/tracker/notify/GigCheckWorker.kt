package ie.metalgigs.tracker.notify

import android.content.Context
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import ie.metalgigs.tracker.data.GigRepository
import java.util.concurrent.TimeUnit

/**
 * Background check for new gigs. The list syncs at 05:30 and 10:30 UTC, so checking
 * every 3 hours catches each sync within a few hours. Android picks the exact time
 * to save battery.
 */
class GigCheckWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val data = runCatching { GigRepository(applicationContext).fetchRemote() }
            .getOrElse { return Result.retry() }
        NewGigNotifier.notify(applicationContext, NewGigNotifier.takeNewGigs(applicationContext, data))
        return Result.success()
    }

    companion object {
        private const val WORK_NAME = "new-gig-check"

        fun schedule(context: Context) {
            val request = PeriodicWorkRequestBuilder<GigCheckWorker>(3, TimeUnit.HOURS)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .build()
            WorkManager.getInstance(context)
                .enqueueUniquePeriodicWork(WORK_NAME, ExistingPeriodicWorkPolicy.KEEP, request)
        }
    }
}
