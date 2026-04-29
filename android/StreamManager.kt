package com.eve.cinema.player

import android.util.Log
import com.eve.cinema.Config
import com.eve.cinema.player.extractors.ExtractionState
import com.eve.cinema.player.extractors.StreamResult
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * StreamManager v5.0 — يستدعي Eve Stream Server
 * السيرفر هو من يتعامل مع Cloudflare وJavaScript
 */
class StreamManager {

    private val TAG = "StreamManager"
    private var job: Job? = null
    private val scope = CoroutineScope(Dispatchers.IO + SupervisorJob())

    private val _state = MutableStateFlow<ExtractionState>(ExtractionState.Loading("..."))
    val state: StateFlow<ExtractionState> = _state

    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()

    fun extract(
        tmdbId: String,
        type: String,
        season: Int = 1,
        episode: Int = 1,
        title: String = "",
        arabicTitle: String = "",
        isAnime: Boolean = false,
        onResult: (List<StreamResult>) -> Unit,
        onError: (String) -> Unit,
        onProgress: (String, Int, Int) -> Unit
    ) {
        cancel()

        job = scope.launch {
            _state.value = ExtractionState.Loading("جارٍ الاتصال بالسيرفر...")
            withContext(Dispatchers.Main) { onProgress("Eve Server", 0, 1) }

            try {
                val mediaType = if (isAnime) "anime" else type
                val url = "${Config.API_STREAM}?tmdb=$tmdbId&type=$mediaType&season=$season&episode=$episode"

                Log.d(TAG, "Calling: $url")

                val request = Request.Builder()
                    .url(url)
                    .header("User-Agent", "EveStreamApp/5.0")
                    .header("Accept", "application/json")
                    .build()

                val responseBody = withTimeout(30_000L) {
                    client.newCall(request).execute().use { resp ->
                        if (!resp.isSuccessful) throw Exception("HTTP ${resp.code}")
                        resp.body?.string() ?: ""
                    }
                }

                if (responseBody.isEmpty()) {
                    withContext(Dispatchers.Main) { onError("السيرفر لم يرجع بيانات") }
                    return@launch
                }

                val json = JSONObject(responseBody)
                val success = json.optBoolean("success", false)

                if (!success) {
                    val error = json.optString("error", "لم يتم العثور على مصادر")
                    withContext(Dispatchers.Main) { onError(error) }
                    _state.value = ExtractionState.Error(error)
                    return@launch
                }

                val streamsArray = json.optJSONArray("streams") ?: run {
                    withContext(Dispatchers.Main) { onError("لا توجد مصادر") }
                    return@launch
                }

                val results = mutableListOf<StreamResult>()
                for (i in 0 until streamsArray.length()) {
                    val s = streamsArray.getJSONObject(i)
                    val streamUrl = s.optString("url", "")
                    if (streamUrl.isEmpty()) continue

                    results.add(StreamResult(
                        url = streamUrl,
                        sourceName = s.optString("source_name", "سيرفر ${i + 1}"),
                        quality = s.optString("quality", "Auto"),
                        priority = s.optInt("priority", i + 1),
                        referer = s.optString("referer", ""),
                    ))
                }

                withContext(Dispatchers.Main) {
                    onProgress("Eve Server", 1, 1)
                    if (results.isEmpty()) {
                        onError("لم يتم العثور على مصادر بث")
                        _state.value = ExtractionState.Error("لا توجد مصادر")
                    } else {
                        Log.d(TAG, "Got ${results.size} streams ✅")
                        onResult(results)
                        _state.value = ExtractionState.Success(results)
                    }
                }

            } catch (e: TimeoutCancellationException) {
                withContext(Dispatchers.Main) { onError("انتهى وقت الاتصال — تحقق من الإنترنت") }
                _state.value = ExtractionState.Error("Timeout")
            } catch (e: Exception) {
                Log.e(TAG, "Error: ${e.message}")
                withContext(Dispatchers.Main) {
                    onError("خطأ في الاتصال: ${e.message?.take(50) ?: "unknown"}")
                }
                _state.value = ExtractionState.Error(e.message ?: "")
            }
        }
    }

    fun cancel() { job?.cancel(); job = null }
    fun destroy() { scope.cancel() }
}
