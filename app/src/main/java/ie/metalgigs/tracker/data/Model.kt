package ie.metalgigs.tracker.data

import kotlinx.serialization.Serializable
import java.time.LocalDate

@Serializable
data class Link(val label: String, val url: String)

@Serializable
data class Gig(
    val date: String,
    val headliner: String,
    val venue: String,
    val city: String,
    val priceFrom: Double? = null,
    /** Blank when the ticket status isn't known. */
    val status: String? = null,
    val ticketsReleased: String? = null,
    val tickets: Link? = null,
    val setlist: Link? = null,
    val support: String? = null,
    val genre: String? = null,
    val venueSize: String? = null,
    val notes: String? = null,
    /** Date a sync (or a hand edit) first added this gig. */
    val added: String? = null,
    /** Date the ticket status last changed. */
    val statusChanged: String? = null,
) {
    // A malformed date sorts to the far past instead of crashing the app.
    val localDate: LocalDate
        get() = runCatching { LocalDate.parse(date) }.getOrDefault(LocalDate.of(1970, 1, 1))
    val id: String get() = "$date|$headliner|$venue|$city"
}

@Serializable
data class Source(val name: String, val url: String, val description: String? = null)

@Serializable
data class GigData(
    val updated: String? = null,
    val gigs: List<Gig> = emptyList(),
    val sources: List<Source> = emptyList(),
)
