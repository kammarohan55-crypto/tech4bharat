
package org.tech4bharat.maaru_mitra

import android.content.Intent
import android.net.Uri
import android.speech.tts.TextToSpeech
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.util.Locale

class MainActivity : FlutterActivity() {
    private var speaker: TextToSpeech? = null
    private var ready = false
    private var pending: (() -> Unit)? = null
    private var queuedResult: MethodChannel.Result? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val prefs = getSharedPreferences("maaru", MODE_PRIVATE)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "in.tech4bharat.maarumitra/phone")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "read" -> result.success(prefs.getString(call.arguments as String, null))
                    "save" -> {
                        prefs.edit().putString(call.argument<String>("key"), call.argument<String>("value")).apply()
                        result.success(null)
                    }
                    "open" -> {
                        val uri = Uri.parse(call.arguments as String)
                        if (uri.scheme !in setOf("https", "http") || uri.host.isNullOrBlank() || uri.userInfo != null) {
                            result.error("link", "Invalid web address", null)
                        } else {
                            try {
                                startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
                                result.success(null)
                            } catch (_: android.content.ActivityNotFoundException) {
                                result.error("link", "No browser available", null)
                            }
                        }
                    }
                    "stop" -> { stopSpeech(); result.success(null) }
                    "speak" -> speak(call.argument<String>("lang")!!, call.argument<String>("text")!!, result)
                    else -> result.notImplemented()
                }
            }
    }

    private fun speak(lang: String, text: String, result: MethodChannel.Result) {
        stopSpeech()
        val play = {
            val engine = speaker
            val locale = Locale.forLanguageTag(if (lang == "kn") "kn-IN" else "en-IN")
            if (!ready || engine == null || engine.setLanguage(locale) < TextToSpeech.LANG_AVAILABLE) {
                result.error("voice", "Requested language unavailable", null)
            } else {
                // Stay inside Android's utterance limit even for a long public bulletin.
                val parts = text.chunked(TextToSpeech.getMaxSpeechInputLength() - 1)
                val ok = parts.withIndex().all { (i, part) ->
                    engine.speak(part, if (i == 0) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD,
                        null, "brief-" + i) == TextToSpeech.SUCCESS
                }
                if (ok) result.success(null) else result.error("voice", "Speech failed", null)
            }
        }
        if (ready) { play(); return }
        queuedResult = result
        pending = play
        if (speaker == null) {
            speaker = TextToSpeech(this) { status -> runOnUiThread {
                ready = status == TextToSpeech.SUCCESS
                pending?.invoke()
                pending = null
                queuedResult = null
                if (!ready) { speaker?.shutdown(); speaker = null }
            } }
        }
    }

    private fun stopSpeech() {
        pending = null
        queuedResult?.success(null)
        queuedResult = null
        speaker?.stop()
    }

    override fun onDestroy() {
        stopSpeech()
        speaker?.shutdown()
        speaker = null
        super.onDestroy()
    }
}
