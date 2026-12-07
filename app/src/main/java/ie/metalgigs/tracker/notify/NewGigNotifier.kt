package ie.metalgigs.tracker.notify

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import ie.metalgigs.tracker.MainActivity
import ie.metalgigs.tracker.R
import ie.metalgigs.tracker.data.Gig
import ie.metalgigs.tracker.data.GigData
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.util.Locale

/**
 * Remembers which gigs the phone has already seen and posts one grouped notification
 * when new ones turn up. The very first check only records the current list, so
 * installing the update doesn't announce every gig at once.
 */
object NewGigNotifier {

    private const val PREFS = "new_gigs"
    private const val KEY_SEEN = "seen_ids"
    private const val KEY_SEEDED = "seeded"
    private const val CHANNEL_ID = "new_gigs"
    private const val NOTIFICATION_ID = 1

    /** A gig only counts as new if the sync added it in the last week. This stops a
     *  hand edit to an old gig's name or venue from looking like a new gig. */
    private const val MAX_ADDED_AGE_DAYS = 7L

    /** Works out which gigs are new, remembers the whole list as seen, and returns the new ones. */
    fun takeNewGigs(context: Context, data: GigData, today: LocalDate = LocalDate.now()): List<Gig> {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val seen = prefs.getStringSet(KEY_SEEN, emptySet()).orEmpty()
        val seeded = prefs.getBoolean(KEY_SEEDED, false)

        val upcoming = data.gigs.filter { !it.localDate.isBefore(today) }
        val fresh = if (!seeded) emptyList() else upcoming.filter { gig ->
            gig.id !in seen && isRecentlyAdded(gig, today)
        }
        prefs.edit()
            .putStringSet(KEY_SEEN, upcoming.map { it.id }.toSet())
            .putBoolean(KEY_SEEDED, true)
            .apply()
        return fresh.sortedBy { it.localDate }
    }

    /** The app is open, so the NEW badges already show these gigs: record them without notifying. */
    fun markSeen(context: Context, data: GigData) {
        takeNewGigs(context, data)
        NotificationManagerCompat.from(context).cancel(NOTIFICATION_ID)
    }

    fun notify(context: Context, gigs: List<Gig>) {
        if (gigs.isEmpty()) return
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) return
        ensureChannel(context)

        val title = if (gigs.size == 1) "New gig: ${gigs[0].headliner}" else "${gigs.size} new gigs"
        val lines = gigs.map(::describe)
        val style = NotificationCompat.InboxStyle().setBigContentTitle(title)
        lines.take(6).forEach { style.addLine(it) }
        if (lines.size > 6) style.setSummaryText("+${lines.size - 6} more")

        val open = PendingIntent.getActivity(
            context, 0,
            Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val notification = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(title)
            .setContentText(if (gigs.size == 1) lines[0] else lines.joinToString(" · ") { it.substringBefore(" – ") })
            .setStyle(style)
            .setNumber(gigs.size)
            .setContentIntent(open)
            .setAutoCancel(true)
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .build()
        NotificationManagerCompat.from(context).notify(NOTIFICATION_ID, notification)
    }

    private fun ensureChannel(context: Context) {
        val manager = context.getSystemService(NotificationManager::class.java)
        if (manager.getNotificationChannel(CHANNEL_ID) == null) {
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "New gigs", NotificationManager.IMPORTANCE_DEFAULT).apply {
                    description = "When a new gig is added to the list"
                },
            )
        }
    }

    private fun isRecentlyAdded(gig: Gig, today: LocalDate): Boolean {
        val added = gig.added?.let { runCatching { LocalDate.parse(it) }.getOrNull() } ?: return true
        return ChronoUnit.DAYS.between(added, today) <= MAX_ADDED_AGE_DAYS
    }

    private val dayFormat = DateTimeFormatter.ofPattern("EEE d MMM", Locale.UK)

    private fun describe(gig: Gig): String =
        "${gig.headliner} – ${gig.venue}, ${gig.city}, ${gig.localDate.format(dayFormat)}"
}
