import { useEffect, useRef, useState } from "react";
import { offerStrings } from "../i18n/offerStrings";
import type { Lang } from "../i18n/strings";
import type { T } from "../i18n/useLang";
import { toWav } from "../recordedAudio";
import { MicIcon } from "./Icons";

export type OfferSlots = {
  crop: string | null;
  quantity: number | null;
  unit: string | null;
  kg_per_bag: number | null;
  trader_price: number | null;
  price_unit: string | null;
  trader_deductions: number | null;
  mandi_cost: number | null;
  trader_payment: string | null;
};

export function OfferVoice({ t, lang, consent, onConsent, onSlots }: {
  t: T;
  lang: Lang;
  consent: boolean;
  onConsent: (checked: boolean) => void;
  onSlots: (slots: OfferSlots) => void;
}) {
  const s = offerStrings(lang);
  const [typed, setTyped] = useState("");
  const [state, setState] = useState<"idle" | "starting" | "recording" | "working">("idle");
  const [message, setMessage] = useState("");
  const active = useRef(true);
  const stream = useRef<MediaStream | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const limit = useRef<number | undefined>(undefined);
  const pending = useRef<AbortController | null>(null);

  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      window.clearTimeout(limit.current);
      pending.current?.abort();
      if (recorder.current) recorder.current.onstop = null;
      stream.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  const submit = async (kind: "audio" | "text", body: BodyInit) => {
    if (!active.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setState("working");
    setMessage("");
    try {
      const response = await fetch(`/api/offers/intake/${kind}`, {
        method: "POST",
        headers: kind === "text" ? { "Content-Type": "application/json" } : undefined,
        body,
        signal: controller.signal,
      });
      if (!response.ok) {
        setMessage(response.status === 503 ? s("voiceUnavailable") : response.status === 413 ? t("intakeTooLong") : t("intakeFailed"));
        return;
      }
      const { slots }: { slots: OfferSlots } = await response.json();
      if (!active.current) return;
      setTyped("");
      onSlots(slots);
    } catch {
      if (active.current) setMessage(t("intakeFailed"));
    } finally {
      if (active.current) setState("idle");
    }
  };

  const record = async () => {
    if (recorder.current?.state === "recording") {
      recorder.current.stop();
      return;
    }
    if (!consent || state !== "idle") return;
    setState("starting");
    setMessage("");
    try {
      const media = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!active.current) {
        media.getTracks().forEach((track) => track.stop());
        return;
      }
      stream.current = media;
      const chunks: Blob[] = [];
      const input = new MediaRecorder(media);
      recorder.current = input;
      input.ondataavailable = (event) => chunks.push(event.data);
      input.onstop = async () => {
        window.clearTimeout(limit.current);
        media.getTracks().forEach((track) => track.stop());
        stream.current = null;
        setState("working");
        try {
          const file = await toWav(new Blob(chunks, { type: input.mimeType }));
          const data = new FormData();
          data.append("file", file, "offer.wav");
          data.append("lang", lang);
          data.append("consent", "true");
          await submit("audio", data);
        } catch {
          if (active.current) {
            setMessage(t("intakeFailed"));
            setState("idle");
          }
        }
      };
      input.start();
      setState("recording");
      limit.current = window.setTimeout(() => {
        if (input.state === "recording") input.stop();
      }, 25000); // Finish within the same Sarvam limit as the main intake.
    } catch {
      stream.current?.getTracks().forEach((track) => track.stop());
      if (active.current) {
        setState("idle");
        setMessage(t("micDenied"));
      }
    }
  };

  return (
    <div className="space-y-2 text-sm">
      <p className="text-stone-700">{s("voiceHelp")}</p>
      <label className="flex items-start gap-2 rounded-lg bg-leaf-50 p-2 text-stone-700">
        <input type="checkbox" checked={consent} disabled={state !== "idle"} onChange={(event) => onConsent(event.target.checked)} className="h-6 w-6 shrink-0" />
        {s("consent")}
      </label>
      <button type="button" onClick={record} disabled={!consent || state === "working" || state === "starting"}
        className="flex min-h-11 w-full items-center justify-center gap-2 rounded-xl bg-leaf-800 px-3 text-sm font-semibold text-white disabled:opacity-50">
        <MicIcon className="h-5 w-5 shrink-0" />
        {state === "recording" ? t("tapToStop") : state === "working" || state === "starting" ? t("listening") : t("micLabel")}
      </button>
      <form onSubmit={(event) => {
        event.preventDefault();
        if (consent && typed.trim() && state === "idle") void submit("text", JSON.stringify({ text: typed.trim(), lang, consent: true }));
      }} className="flex gap-2">
        <input aria-label={s("typed")} placeholder={s("typed")} value={typed} onChange={(event) => setTyped(event.target.value)} maxLength={2000}
          className="min-h-11 min-w-0 flex-1 rounded-xl border border-stone-300 bg-white px-3 text-base" />
        <button type="submit" disabled={!consent || !typed.trim() || state !== "idle"}
          className="min-h-11 rounded-xl border border-leaf-700 px-3 font-semibold text-leaf-900 disabled:opacity-50">{t("send")}</button>
      </form>
      {message && <p role="alert" className="text-tomato-800">{message}</p>}
    </div>
  );
}
