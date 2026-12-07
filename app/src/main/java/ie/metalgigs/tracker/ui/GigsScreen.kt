package ie.metalgigs.tracker.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.DateRange
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.Button
import androidx.compose.material3.ElevatedCard
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.UriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ie.metalgigs.tracker.UiState
import ie.metalgigs.tracker.data.Gig
import java.time.LocalDate
import java.time.YearMonth
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.util.Locale

private val dayFmt = DateTimeFormatter.ofPattern("EEE d MMM yyyy", Locale.UK)
private val monthFmt = DateTimeFormatter.ofPattern("MMMM yyyy", Locale.UK)

fun formatDay(d: LocalDate): String = dayFmt.format(d)

private fun euro(v: Double) = String.format(Locale.UK, "€%.2f", v)

/** True when [isoDate] is within the last week. */
private fun isRecent(isoDate: String?, today: LocalDate): Boolean {
    val d = isoDate?.let { runCatching { LocalDate.parse(it) }.getOrNull() } ?: return false
    return ChronoUnit.DAYS.between(d, today) in 0..6
}

private fun daysLabel(days: Long): String = when {
    days == -1L -> "Yesterday"
    days < 0 -> "${-days} days ago"
    days == 0L -> "Tonight"
    days == 1L -> "Tomorrow"
    else -> "In $days days"
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalFoundationApi::class)
@Composable
fun GigsScreen(
    state: UiState,
    today: LocalDate,
    onRefresh: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var city by rememberSaveable { mutableStateOf<String?>(null) }
    var genre by rememberSaveable { mutableStateOf<String?>(null) }
    var showPast by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }

    val gigs = state.data.gigs
    val cities = remember(gigs) {
        gigs.groupingBy { it.city }.eachCount().entries.sortedByDescending { it.value }.map { it.key }
    }
    val genres = remember(gigs) { gigs.mapNotNull { it.genre }.distinct().sorted() }

    val filtered = remember(gigs, city, genre, showPast, query, today) {
        val q = query.trim()
        gigs.asSequence()
            .filter { showPast || !it.localDate.isBefore(today) }
            .filter { city == null || it.city == city }
            .filter { genre == null || it.genre == genre }
            .filter {
                q.isEmpty() ||
                    it.headliner.contains(q, ignoreCase = true) ||
                    (it.support?.contains(q, ignoreCase = true) == true) ||
                    it.venue.contains(q, ignoreCase = true)
            }
            .sortedBy { it.date }
            .toList()
    }
    val byMonth = remember(filtered) { filtered.groupBy { YearMonth.from(it.localDate) } }
    val uri = LocalUriHandler.current

    PullToRefreshBox(isRefreshing = state.refreshing, onRefresh = onRefresh, modifier = modifier) {
        LazyColumn(contentPadding = PaddingValues(bottom = 32.dp)) {
            item {
                Column(Modifier.padding(top = 10.dp)) {
                    OutlinedTextField(
                        value = query,
                        onValueChange = { query = it },
                        placeholder = { Text("Search band or venue") },
                        leadingIcon = { Icon(Icons.Filled.Search, contentDescription = null) },
                        trailingIcon = {
                            if (query.isNotEmpty()) {
                                IconButton(onClick = { query = "" }) {
                                    Icon(Icons.Filled.Close, contentDescription = "Clear search")
                                }
                            }
                        },
                        singleLine = true,
                        shape = RoundedCornerShape(28.dp),
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp),
                    )
                    Spacer(Modifier.height(8.dp))
                    ChipRow(
                        options = cities,
                        selected = city,
                        onSelect = { city = it },
                        allLabel = "All cities",
                        trailing = {
                            FilterChip(selected = showPast, onClick = { showPast = !showPast }, label = { Text("Show past") })
                        },
                    )
                    ChipRow(options = genres, selected = genre, onSelect = { genre = it }, allLabel = "All genres")
                }
            }

            if (filtered.isEmpty()) {
                item {
                    Text(
                        "No gigs match these filters.",
                        modifier = Modifier.fillMaxWidth().padding(32.dp),
                        textAlign = TextAlign.Center,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            byMonth.forEach { (month, monthGigs) ->
                stickyHeader(key = "header-$month") {
                    Text(
                        monthFmt.format(month).uppercase(Locale.UK),
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.Bold,
                        letterSpacing = 1.5.sp,
                        color = MaterialTheme.colorScheme.primary,
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(MaterialTheme.colorScheme.background)
                            .padding(horizontal = 16.dp, vertical = 8.dp),
                    )
                }
                items(monthGigs) { gig ->
                    GigCard(gig = gig, today = today, uri = uri)
                }
            }
        }
    }
}

@Composable
private fun ChipRow(
    options: List<String>,
    selected: String?,
    onSelect: (String?) -> Unit,
    allLabel: String,
    trailing: (@Composable () -> Unit)? = null,
) {
    LazyRow(
        contentPadding = PaddingValues(horizontal = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        item {
            FilterChip(selected = selected == null, onClick = { onSelect(null) }, label = { Text(allLabel) })
        }
        items(options) { opt ->
            FilterChip(
                selected = selected == opt,
                onClick = { onSelect(if (selected == opt) null else opt) },
                label = { Text(opt) },
            )
        }
        if (trailing != null) item { trailing() }
    }
}

@OptIn(ExperimentalLayoutApi::class, ExperimentalMaterial3Api::class)
@Composable
private fun GigCard(gig: Gig, today: LocalDate, uri: UriHandler) {
    var expanded by rememberSaveable(gig.id) { mutableStateOf(false) }
    val context = LocalContext.current
    val days = ChronoUnit.DAYS.between(today, gig.localDate)
    val soon = days in 0..7

    ElevatedCard(
        onClick = { expanded = !expanded },
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 5.dp)
            .alpha(if (days < 0) 0.55f else 1f),
    ) {
        Column(Modifier.padding(12.dp)) {
            Row(verticalAlignment = Alignment.Top) {
                DateBadge(gig.localDate)
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f)) {
                    Text(gig.headliner, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                    gig.support?.let {
                        Text(
                            "with $it",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    Text("${gig.venue} · ${gig.city}", style = MaterialTheme.typography.bodyMedium)
                }
                Spacer(Modifier.width(8.dp))
                Column(horizontalAlignment = Alignment.End) {
                    Text(
                        daysLabel(days),
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = if (soon) FontWeight.Bold else FontWeight.Normal,
                        color = if (soon) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    gig.priceFrom?.let {
                        Text("from ${euro(it)}", style = MaterialTheme.typography.labelMedium)
                    }
                }
            }

            Spacer(Modifier.height(8.dp))
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                if (isRecent(gig.added, today)) {
                    Pill("NEW", PillColors(MaterialTheme.colorScheme.primary, MaterialTheme.colorScheme.onPrimary))
                }
                if (gig.status == "On sale" && isRecent(gig.statusChanged, today)) {
                    Pill("NOW ON SALE", PillColors(Color(0xFF2E7D32), Color.White))
                }
                // Only show a status that's actually known.
                gig.status?.takeIf { it.isNotBlank() && !it.equals("Unknown", ignoreCase = true) }
                    ?.let { Pill(it, statusColors(it)) }
                gig.genre?.let { Pill(it, genreColors(it)) }
                gig.venueSize?.let { Pill(it, PillColors(MaterialTheme.colorScheme.surfaceVariant, MaterialTheme.colorScheme.onSurfaceVariant)) }
            }

            AnimatedVisibility(visible = expanded) {
                Column(Modifier.padding(top = 10.dp)) {
                    gig.notes?.let {
                        Text(it, style = MaterialTheme.typography.bodyMedium)
                        Spacer(Modifier.height(6.dp))
                    }
                    gig.ticketsReleased?.let { released ->
                        val label = runCatching { formatDay(LocalDate.parse(released)) }.getOrDefault(released)
                        Text(
                            "Tickets released $label",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        Spacer(Modifier.height(6.dp))
                    }
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        gig.tickets?.let { link ->
                            Button(onClick = { runCatching { uri.openUri(link.url) } }) { Text(link.label) }
                        }
                        gig.setlist?.let { link ->
                            OutlinedButton(onClick = { runCatching { uri.openUri(link.url) } }) { Text(link.label) }
                        }
                    }
                    Row {
                        TextButton(onClick = { addToCalendar(context, gig) }) {
                            Icon(Icons.Filled.DateRange, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(6.dp))
                            Text("Add to calendar")
                        }
                        TextButton(onClick = { shareGig(context, gig) }) {
                            Icon(Icons.Filled.Share, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(6.dp))
                            Text("Share")
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun DateBadge(date: LocalDate) {
    Surface(color = MaterialTheme.colorScheme.primaryContainer, shape = RoundedCornerShape(10.dp)) {
        Column(
            Modifier.width(52.dp).padding(vertical = 6.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text(
                DateTimeFormatter.ofPattern("EEE", Locale.UK).format(date).uppercase(Locale.UK),
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onPrimaryContainer,
            )
            Text(
                date.dayOfMonth.toString(),
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.Black,
                color = MaterialTheme.colorScheme.onPrimaryContainer,
            )
            Text(
                DateTimeFormatter.ofPattern("MMM", Locale.UK).format(date).uppercase(Locale.UK),
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onPrimaryContainer,
            )
        }
    }
}

@Composable
private fun Pill(text: String, colors: PillColors) {
    Surface(color = colors.bg, shape = RoundedCornerShape(50)) {
        Text(
            text,
            color = colors.fg,
            style = MaterialTheme.typography.labelSmall,
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
        )
    }
}
