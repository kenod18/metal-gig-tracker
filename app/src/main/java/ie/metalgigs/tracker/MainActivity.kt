package ie.metalgigs.tracker

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import ie.metalgigs.tracker.notify.GigCheckWorker
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import ie.metalgigs.tracker.ui.GigsScreen
import ie.metalgigs.tracker.ui.MetalTheme
import ie.metalgigs.tracker.ui.SourcesScreen
import ie.metalgigs.tracker.ui.formatDay
import java.time.LocalDate
import java.time.temporal.ChronoUnit

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        GigCheckWorker.schedule(this)
        // Only on a fresh launch, not when the screen rotates.
        if (savedInstanceState == null) askForNotificationPermission()
        setContent {
            MetalTheme { GigApp() }
        }
    }

    // Android 13+ needs permission to post the new-gig notifications.
    // Android stops showing the prompt by itself once it has been turned down twice.
    private fun askForNotificationPermission() {
        if (Build.VERSION.SDK_INT < 33) return
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) ==
            PackageManager.PERMISSION_GRANTED
        ) return
        registerForActivityResult(ActivityResultContracts.RequestPermission()) {}
            .launch(Manifest.permission.POST_NOTIFICATIONS)
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun GigApp(vm: GigViewModel = viewModel()) {
    val state by vm.state.collectAsStateWithLifecycle()
    var tab by rememberSaveable { mutableIntStateOf(0) }

    // Every time the app comes to the foreground, pull the latest list.
    LifecycleEventEffect(Lifecycle.Event.ON_START) { vm.refresh() }

    val today = LocalDate.now()
    val upcoming = state.data.gigs.count { !it.localDate.isBefore(today) }

    Scaffold(
        topBar = {
            Column {
                TopAppBar(
                    title = {
                        Column {
                            Text("Irish Metal Gigs", fontWeight = FontWeight.Black)
                            val updatedDate = state.data.updated
                                ?.let { runCatching { LocalDate.parse(it) }.getOrNull() }
                            val ageDays = updatedDate?.let { ChronoUnit.DAYS.between(it, today) }
                            // The list syncs several times a day, so more than 3 days old means the sync has stopped.
                            val stale = ageDays != null && ageDays > 3
                            Text(
                                buildString {
                                    append("$upcoming upcoming")
                                    when {
                                        stale -> append(" · list is $ageDays days old")
                                        updatedDate != null -> append(" · updated ${formatDay(updatedDate)}")
                                    }
                                },
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = if (stale) FontWeight.Bold else FontWeight.Normal,
                                color = if (stale) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    },
                    actions = {
                        if (state.refreshing) {
                            CircularProgressIndicator(
                                modifier = Modifier.padding(end = 16.dp).size(22.dp),
                                strokeWidth = 2.dp,
                            )
                        } else {
                            IconButton(onClick = vm::refresh) {
                                Icon(Icons.Filled.Refresh, contentDescription = "Refresh")
                            }
                        }
                    },
                )
                state.error?.let { msg ->
                    Surface(color = MaterialTheme.colorScheme.primaryContainer, modifier = Modifier.fillMaxWidth()) {
                        Row(Modifier.padding(horizontal = 16.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text(msg, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onPrimaryContainer)
                            Spacer(Modifier.width(4.dp))
                        }
                    }
                }
                TabRow(selectedTabIndex = tab) {
                    Tab(selected = tab == 0, onClick = { tab = 0 }, text = { Text("Gigs") })
                    Tab(selected = tab == 1, onClick = { tab = 1 }, text = { Text("Where to check") })
                }
            }
        },
    ) { padding ->
        val modifier = Modifier.fillMaxSize().padding(padding)
        when (tab) {
            0 -> GigsScreen(state = state, today = today, onRefresh = vm::refresh, modifier = modifier)
            else -> SourcesScreen(sources = state.data.sources, modifier = modifier)
        }
    }
}
