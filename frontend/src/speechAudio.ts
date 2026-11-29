import type { Lang } from "./i18n/strings";

// Each mounted component keeps only its most recent readback in memory. Replay and
// simultaneous clicks share the same synthesis request, including during autoplay blocking.
export function createSpeechAudio() {
  let last: { text: string; lang: Lang; source: Promise<string> } | undefined;
  return async (text: string, lang: Lang, consent: boolean) => {
    if (!consent) throw new Error("Consent required");
    if (last?.text === text && last.lang === lang) return last.source;
    const source = fetch("/api/speech/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, lang, consent }),
    }).then(async (response) => {
      if (!response.ok) throw new Error("Speech unavailable");
      const { audio_wav_b64 } = await response.json();
      if (!audio_wav_b64) throw new Error("Missing audio");
      return "data:audio/wav;base64," + audio_wav_b64;
    });
    last = { text, lang, source };
    try {
      return await source;
    } catch (error) {
      if (last?.source === source) last = undefined;
      throw error;
    }
  };
}
