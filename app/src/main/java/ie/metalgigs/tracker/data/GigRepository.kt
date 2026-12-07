package ie.metalgigs.tracker.data

import android.content.Context
import ie.metalgigs.tracker.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/**
 * Read-only gig list. The remote gigs.json is the source of truth; the last good copy
 * is cached on the phone, and the copy bundled in the APK covers the very first launch.
 */
class GigRepository(private val context: Context) {

    private val json = Json {
        ignoreUnknownKeys = true
        coerceInputValues = true
    }

    private val cacheFile = File(context.filesDir, "gigs.json")

    fun loadLocal(): GigData {
        if (cacheFile.exists()) {
            runCatching { return parse(cacheFile.readText()) }
        }
        return runCatching {
            parse(context.assets.open("gigs.json").bufferedReader().use { it.readText() })
        }.getOrDefault(GigData())
    }

    suspend fun fetchRemote(): GigData = withContext(Dispatchers.IO) {
        val base = BuildConfig.GIGS_URL
        if (base.isBlank()) throw IOException("No data URL configured")
        // The timestamp sidesteps GitHub's short CDN cache so a fresh push shows up quickly.
        val sep = if (base.contains('?')) '&' else '?'
        val conn = URL("$base${sep}t=${System.currentTimeMillis()}").openConnection() as HttpURLConnection
        try {
            conn.connectTimeout = 10_000
            conn.readTimeout = 15_000
            conn.setRequestProperty("Cache-Control", "no-cache")
            if (conn.responseCode != HttpURLConnection.HTTP_OK) {
                throw IOException("Server returned ${conn.responseCode}")
            }
            val text = conn.inputStream.bufferedReader().use { it.readText() }
            val data = parse(text) // only cache what parses
            // The app and the background check can both save at once: write a temp file and
            // swap it in, so the cache is never left half-written.
            val tmp = File.createTempFile("gigs", ".json", context.filesDir)
            tmp.writeText(text)
            if (!tmp.renameTo(cacheFile)) {
                cacheFile.writeText(text)
                tmp.delete()
            }
            data
        } finally {
            conn.disconnect()
        }
    }

    private fun parse(text: String): GigData = json.decodeFromString(GigData.serializer(), text)
}
