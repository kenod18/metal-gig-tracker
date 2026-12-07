package ie.metalgigs.tracker.ui

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.provider.CalendarContract
import android.widget.Toast
import ie.metalgigs.tracker.data.Gig
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZoneOffset

private val IRELAND = ZoneId.of("Europe/Dublin") // Belfast keeps the same clock
private val DOORS = Regex("""\bDoors\s+(\d{1,2}):(\d\d)\b""", RegexOption.IGNORE_CASE)
private const val GIG_HOURS = 4L

/**
 * Opens the phone's calendar app with the gig filled in, ready to save. If the notes give
 * a door time (e.g. "Doors 19:00") it becomes a timed event; otherwise an all-day one.
 */
fun addToCalendar(context: Context, gig: Gig) {
    val intent = Intent(Intent.ACTION_INSERT, CalendarContract.Events.CONTENT_URI)
        .putExtra(CalendarContract.Events.TITLE, gig.headliner)
        .putExtra(CalendarContract.Events.EVENT_LOCATION, "${gig.venue}, ${gig.city}")
        .putExtra(CalendarContract.Events.DESCRIPTION, details(gig))

    val doors = gig.notes?.let { DOORS.find(it) }?.let { m ->
        runCatching { LocalTime.of(m.groupValues[1].toInt(), m.groupValues[2].toInt()) }.getOrNull()
    }
    if (doors != null) {
        val start = gig.localDate.atTime(doors).atZone(IRELAND)
        intent.putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, start.toInstant().toEpochMilli())
            .putExtra(CalendarContract.EXTRA_EVENT_END_TIME, start.plusHours(GIG_HOURS).toInstant().toEpochMilli())
    } else {
        // Calendars store all-day events as UTC midnight to midnight.
        val start = gig.localDate.atStartOfDay(ZoneOffset.UTC)
        intent.putExtra(CalendarContract.EXTRA_EVENT_ALL_DAY, true)
            .putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, start.toInstant().toEpochMilli())
            .putExtra(CalendarContract.EXTRA_EVENT_END_TIME, start.plusDays(1).toInstant().toEpochMilli())
    }
    try {
        context.startActivity(intent)
    } catch (e: ActivityNotFoundException) {
        Toast.makeText(context, "No calendar app found", Toast.LENGTH_SHORT).show()
    }
}

/** Opens Android's share sheet with the gig's details and ticket link. */
fun shareGig(context: Context, gig: Gig) {
    val text = buildString {
        append(gig.headliner)
        gig.support?.let { append(" + $it") }
        append("\n${gig.venue}, ${gig.city} – ${formatDay(gig.localDate)}")
        gig.priceFrom?.let { append("\nFrom ${String.format(java.util.Locale.UK, "€%.2f", it)}") }
        gig.tickets?.let { append("\nTickets: ${it.url}") }
    }
    val send = Intent(Intent.ACTION_SEND)
        .setType("text/plain")
        .putExtra(Intent.EXTRA_SUBJECT, "${gig.headliner} – ${formatDay(gig.localDate)}")
        .putExtra(Intent.EXTRA_TEXT, text)
    context.startActivity(Intent.createChooser(send, "Share gig"))
}

private fun details(gig: Gig): String = listOfNotNull(
    gig.support?.let { "With $it" },
    gig.notes,
    gig.tickets?.let { "Tickets: ${it.url}" },
).joinToString("\n")
