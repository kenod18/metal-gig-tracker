package ie.metalgigs.tracker.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import ie.metalgigs.tracker.data.Source

@Composable
fun SourcesScreen(sources: List<Source>, modifier: Modifier = Modifier) {
    val uri = LocalUriHandler.current
    LazyColumn(modifier) {
        items(sources) { source ->
            ListItem(
                headlineContent = { Text(source.name) },
                supportingContent = source.description?.let { { Text(it) } },
                trailingContent = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null) },
                colors = ListItemDefaults.colors(),
                modifier = Modifier.clickable { runCatching { uri.openUri(source.url) } },
            )
            HorizontalDivider()
        }
    }
}
