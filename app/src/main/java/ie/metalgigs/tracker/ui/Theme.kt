package ie.metalgigs.tracker.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val Ink = Color(0xFF0E0E0F)

private val MetalColors = darkColorScheme(
    primary = Color(0xFFE53935),
    onPrimary = Color.White,
    primaryContainer = Color(0xFF3B0D0C),
    onPrimaryContainer = Color(0xFFFFDAD5),
    secondary = Color(0xFFB0AAAA),
    background = Ink,
    onBackground = Color(0xFFECE7E6),
    surface = Ink,
    onSurface = Color(0xFFECE7E6),
    surfaceVariant = Color(0xFF2A2A2D),
    onSurfaceVariant = Color(0xFFB8B3B3),
    surfaceContainerLowest = Color(0xFF0A0A0B),
    surfaceContainerLow = Color(0xFF18181A),
    surfaceContainer = Color(0xFF1C1C1F),
    surfaceContainerHigh = Color(0xFF242427),
    surfaceContainerHighest = Color(0xFF2E2E32),
    outline = Color(0xFF4A4A4F),
    outlineVariant = Color(0xFF333337),
)

@Composable
fun MetalTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = MetalColors, content = content)
}

/** Pill colours mirror the dropdown colours in the Sheet. Pair = background to text. */
data class PillColors(val bg: Color, val fg: Color)

fun statusColors(status: String): PillColors = when (status) {
    "On sale" -> PillColors(Color(0xFF173D1E), Color(0xFF9BE3A6))
    "Few left" -> PillColors(Color(0xFF4A2A08), Color(0xFFFFC27A))
    "Sold out" -> PillColors(Color(0xFF4D1414), Color(0xFFFF9C97))
    "Not on sale yet" -> PillColors(Color(0xFF12304D), Color(0xFF9CCBFF))
    "Cancelled" -> PillColors(Color(0xFF6B1010), Color(0xFFFFFFFF))
    "Postponed" -> PillColors(Color(0xFF4A2A08), Color(0xFFFFC27A))
    else -> PillColors(Color(0xFF2A2A2D), Color(0xFFB8B3B3))
}

fun genreColors(genre: String): PillColors = when (genre) {
    "Heavy metal" -> PillColors(Color(0xFF3A1416), Color(0xFFFFB3AE))
    "Thrash" -> PillColors(Color(0xFF3A2412), Color(0xFFFFC99A))
    "Death/Black/Grind" -> PillColors(Color(0xFF26262A), Color(0xFFD5D2D2))
    "Metalcore/Deathcore" -> PillColors(Color(0xFF3A1430), Color(0xFFFFADE6))
    "Prog" -> PillColors(Color(0xFF29183F), Color(0xFFD7BAFF))
    "Doom/Stoner" -> PillColors(Color(0xFF16301C), Color(0xFFAEE3B6))
    "Folk/Power" -> PillColors(Color(0xFF38330F), Color(0xFFF2E08A))
    "Alt/Nu/Industrial" -> PillColors(Color(0xFF0F3332), Color(0xFF8EE0DA))
    "Hard rock" -> PillColors(Color(0xFF132A44), Color(0xFFA8CCFF))
    else -> PillColors(Color(0xFF2A2A2D), Color(0xFFB8B3B3))
}
