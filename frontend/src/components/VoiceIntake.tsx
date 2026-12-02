import { useRef, useState } from "react";
import type { Lang, StringKey } from "../i18n/strings";
import type { T } from "../i18n/useLang";
import { createSpeechAudio } from "../speechAudio";
import { MicIcon } from "./Icons";

// Voice intake (F8): record -> WAV -> POST /intake/audio (Sarvam STT -> Gemini slots -> template read-back)
// -> play the read-back with Sarvam TTS. Typing works as a fallback (POST /intake/text).

export type Slots = { crop: string | null; quantity: number | null; unit: string | null; kg_per_bag?: number | null; village: string | null; owes_trader: boolean | null; need_cash_within_days: number | null; confidence: string };
type Out = { transcript?: string; text: string; slots: Slots; readback: string };

async function toWav(blob: Blob): Promise<Blob> {
  // Decode whatever the browser recorded and re-encode as 16 kHz mono 16-bit PCM WAV (a format Sarvam accepts).
  const ctx = new AudioContext();
  const buf = await ctx.decodeAudioData(await blob.arrayBuffer());
  const rate = 16000;
  const off = new OfflineAudioContext(1, Math.ceil(buf.duration * rate), rate);
  const src = off.createBufferSource();
  src.buffer = buf;
  src.connect(off.destination);
  src.start();
  const pcm = (await off.startRendering()).getChannelData(0);
  const view = new DataView(new ArrayBuffer(44 + pcm.length * 2));
  const w = (o: number, s: string) => [...s].forEach((c, i) => view.setUint8(o + i, c.charCodeAt(0)));
  w(0, "RIFF"); view.setUint32(4, 36 + pcm.length * 2, true); w(8, "WAVE"); w(12, "fmt ");
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  w(36, "data"); view.setUint32(40, pcm.length * 2, true);
  pcm.forEach((v, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, v)) * 0x7fff, true));
  await ctx.close();
  return new Blob([view], { type: "audio/wav" });
}

const CROP_KEY: Record<string, StringKey> = { Tomato: "cropTomato", Onion: "cropOnion", Potato: "cropPotato", Beans: "cropBeans" };
const UNIT_KEY: Record<string, StringKey> = { crates: "unitCrates", boxes: "unitCrates", bags: "unitBags", quintals: "unitQuintal", kg: "unitKg" };

// An error message already in the farmer's language (anything else, e.g. a network error, gets a generic one).
class Shown extends Error {}

export function VoiceIntake({ t, lang, onUse }: { t: T; lang: Lang; onUse?: (s: Slots, run: boolean) => void }) {
  const [state, setState] = useState<"idle" | "recording" | "working">("idle");
  const [out, setOut] = useState<Out | null>(null);
  const [err, setErr] = useState("");
  const [typed, setTyped] = useState("");
  const [consent, setConsent] = useState(false);
  const rec = useRef<MediaRecorder | null>(null);

  const [speechAudio] = useState(createSpeechAudio);
  const speak = async (text: string) => {
    setErr("");
    try {
      await new Audio(await speechAudio(text, lang, consent)).play();
    } catch {
      setErr(t("playbackUnavailable"));
    }
  };

  const handle = (p: Promise<Response>) => {
    setState("working");
    setOut(null);
    setErr("");
    p.then(async (r) => {
      if (r.status === 503) throw new Shown(t("intakeUnavailable"));
      if (r.status === 413) throw new Shown(t("intakeTooLong"));
      if (!r.ok) throw new Shown(t("intakeFailed"));
      return r.json();
    })
      .then((d: Out) => {
        setOut(d);
        speak(d.readback);
      })
      .catch((e) => setErr(e instanceof Shown ? e.message : t("intakeFailed")))
      .finally(() => setState("idle"));
  };

  const toggle = async () => {
    if (state === "recording") return rec.current?.stop();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks: Blob[] = [];
      const mr = new MediaRecorder(stream);
      mr.ondataavailable = (e) => chunks.push(e.data);
      mr.onstop = async () => {
        stream.getTracks().forEach((tr) => tr.stop());
        const wav = await toWav(new Blob(chunks, { type: mr.mimeType }));
        const fd = new FormData();
        fd.append("file", wav, "speech.wav");
        fd.append("lang", lang);
        fd.append("consent", "true");
        handle(fetch("/api/intake/audio", { method: "POST", body: fd }));
      };
      rec.current = mr;
      mr.start();
      setState("recording");
      setTimeout(() => mr.state === "recording" && mr.stop(), 25000); // Sarvam REST limit is 30 s
    } catch {
      setErr(t("micDenied"));
    }
  };

  return (
    <section className="rounded-3xl bg-white p-6 text-center shadow-sm ring-1 ring-leaf-100">
      <div className={`relative mx-auto grid h-24 w-24 place-items-center rounded-full ${state === "recording" ? "mic-ring" : ""}`}>
        <button
          onClick={toggle}
          disabled={state === "working" || !consent}
          aria-label={t("micLabel")}
          className={`relative grid h-24 w-24 place-items-center rounded-full text-white shadow-lg transition active:scale-95 disabled:opacity-60 ${
            state === "recording" ? "bg-leaf-700 shadow-leaf-700/30" : "bg-gradient-to-br from-tomato-500 to-tomato-600 shadow-tomato-500/30"
          }`}
        >
          <MicIcon className="h-10 w-10" />
        </button>
      </div>
      <p className="mt-4 text-lg font-semibold text-leaf-900">
        {state === "recording" ? t("tapToStop") : state === "working" ? t("listening") : t("micLabel")}
      </p>
      <p className="mt-1 text-sm text-stone-600">{t("askExample")}</p>
      <label className={`mt-3 flex cursor-pointer items-start gap-3 rounded-xl p-2 text-left text-xs text-stone-700 ${consent ? "" : "bg-turmeric-100"}`}>
        <input type="checkbox" className="mt-0.5 h-6 w-6 shrink-0" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        {t("voiceConsent")}
      </label>
      <div className="mt-3 flex gap-2">
        <input
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          placeholder={t("orType")}
          className="min-h-12 min-w-0 flex-1 rounded-xl border border-stone-200 bg-cream px-3 text-base"
        />
        <button
          disabled={!typed.trim() || state !== "idle" || !consent}
          onClick={() => handle(fetch("/api/intake/text", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: typed, lang, consent: true }) }))}
          className="min-h-12 rounded-xl bg-leaf-900 px-4 text-sm font-semibold text-white disabled:opacity-50"
        >
          {t("send")}
        </button>
      </div>
      {err && <p className="mt-3 rounded-xl bg-tomato-100 px-3 py-2 text-sm text-tomato-800">{err}</p>}
      {out && (
        <div className="mt-4 space-y-2 rounded-2xl bg-leaf-50 p-3 text-left text-sm">
          {out.transcript && <p className="text-stone-600">“{out.transcript}”</p>}
          <p className="font-semibold text-leaf-900">{out.readback}</p>
          <p className="text-xs text-stone-600">
            {[out.slots.crop && (CROP_KEY[out.slots.crop] ? t(CROP_KEY[out.slots.crop]) : out.slots.crop),
              out.slots.quantity && `${out.slots.quantity} ${out.slots.unit && UNIT_KEY[out.slots.unit] ? t(UNIT_KEY[out.slots.unit]) : out.slots.unit ?? ""}`,
              out.slots.village].filter(Boolean).join(" · ")}
          </p>
          <button onClick={() => speak(out.readback)} className="min-h-11 text-sm font-semibold text-leaf-700 underline">
            {t("playAgain")}
          </button>
          {onUse && (
            <div className="grid grid-cols-2 gap-2 pt-1">
              <button onClick={() => onUse(out.slots, true)} className="min-h-12 rounded-xl bg-leaf-900 px-3 text-sm font-semibold text-white">{t("voiceYes")}</button>
              <button onClick={() => onUse(out.slots, false)} className="min-h-12 rounded-xl bg-white px-3 text-sm font-semibold text-leaf-900 ring-1 ring-leaf-700">{t("voiceFix")}</button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
