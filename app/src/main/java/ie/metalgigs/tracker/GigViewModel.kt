package ie.metalgigs.tracker

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import ie.metalgigs.tracker.data.GigData
import ie.metalgigs.tracker.data.GigRepository
import ie.metalgigs.tracker.notify.NewGigNotifier
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class UiState(
    val data: GigData,
    val refreshing: Boolean = false,
    val error: String? = null,
)

class GigViewModel(app: Application) : AndroidViewModel(app) {

    private val repo = GigRepository(app)
    private val _state = MutableStateFlow(UiState(data = repo.loadLocal()))
    val state: StateFlow<UiState> = _state.asStateFlow()

    fun refresh() {
        if (_state.value.refreshing) return
        _state.update { it.copy(refreshing = true) }
        viewModelScope.launch {
            val result = runCatching { repo.fetchRemote() }
            // Anything new is on screen with a NEW badge, so the background check needn't announce it.
            result.getOrNull()?.let { NewGigNotifier.markSeen(getApplication(), it) }
            _state.update { s ->
                result.fold(
                    onSuccess = { s.copy(data = it, refreshing = false, error = null) },
                    onFailure = { s.copy(refreshing = false, error = "Couldn't refresh – showing saved list") },
                )
            }
        }
    }
}
