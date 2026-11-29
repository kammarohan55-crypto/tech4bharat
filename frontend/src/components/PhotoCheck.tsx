import { useRef, useState } from "react";
import type { Lang } from "../i18n/strings";
import type { T } from "../i18n/useLang";
import { createSpeechAudio } from "../speechAudio";

// Tomato photo check (F15): POST /quality/photo -> validated MobileNetV2 ripeness band + USDA colour stage,
// and days until fully red at the village's forecast temperature (measured table, Sun et al. 2022).
// Every number shown comes from the API; the photo is not stored.

type Days = { low: number; mid: number; high: number; temp_c: number; labels: string[] };
type Out = {
  stage: string | null;
  stage_kn?: string;
  band?: string;
  band_probability?: number;
  validated?: { test_accuracy: number; dataset: string; note: string };
  days_to_red?: Days | null;
  days_note?: string;
  hold?: string;
  say?: { kn: string; en: string };
};
type Village = { village_id: string; name: string; name_kn: string | null; kind?: string };

// An error message already in the farmer's language (anything else, e.g. a network error, gets a generic one).
class Shown extends Error {}

export function PhotoCheck({ t, lang }: { t: T; lang: Lang }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Village[]>([]);
  const [village, setVillage] = useState<Village | null>(null);
  const [out, setOut] = useState<Out | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);

  const search = (v: string) => {
    setQ(v);
    setVillage(null);
    if (v.trim().length < 2) return setHits([]);
    fetch(`/api/map/villages?q=${encodeURIComponent(v)}`)
      .then((r) => r.json())
      .then((d) => setHits(d.villages ?? []))
      .catch(() => setHits([]));
  };

  const send = async (f: File) => {
    setBusy(true);
    setErr(null);
    setOut(null);
    const fd = new FormData();
    fd.append("file", f);
    if (village) fd.append("village_id", village.village_id);
    try {
      const r = await fetch("/api/quality/photo", { method: "POST", body: fd });
      if (r.status === 413) throw new Shown(t("photoTooBig"));
      if (r.status === 400) throw new Shown(t("photoNotImage"));
      if (!r.ok) throw new Shown(t("photoFailed"));
      setOut(await r.json());
    } catch (e) {
      setErr(e instanceof Shown ? e.message : t("photoFailed"));
    } finally {
      setBusy(false);
    }
  };

  const d = out?.days_to_red;
  const sentence = out?.say ? out.say[lang] : "";
  const [speechAudio] = useState(createSpeechAudio);

  const listen = async () => {
    setErr(null);
    try {
      // The button explicitly asks to send this result to Sarvam for read-aloud.
      await new Audio(await speechAudio(sentence, lang, true)).play();
    } catch {
      setErr(t("playbackUnavailable"));
    }
  };

  const share = async () => {
    if (navigator.share) {
      await navigator.share({ text: sentence }).catch(() => undefined);
    } else {
      window.open(`https://wa.me/?text=${encodeURIComponent(sentence)}`, "_blank", "noopener");
    }
  };
  const stageName = out?.stage ? (lang === "kn" ? out.stage_kn : out.stage.replace("_", " ")) : "";

  return (
    <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
      <h2 className="text-lg font-semibold text-leaf-900">{t("photoTitle")}</h2>
      <p className="mt-1 text-sm text-stone-600">{t("photoSub")}</p>

      <label className="mt-4 block text-sm font-medium text-stone-700">
        {t("photoVillage")}
        <input
          value={village ? village.name : q}
          onChange={(e) => search(e.target.value)}
          className="mt-1 block min-h-11 w-full rounded-xl border border-stone-300 px-3"
        />
      </label>
      {!village && hits.length > 0 && (
        <ul className="mt-1 max-h-40 overflow-auto rounded-xl ring-1 ring-stone-200">
          {hits.map((v) => (
            <li key={v.village_id}>
              <button
                onClick={() => {
                  setVillage(v);
                  setHits([]);
                }}
                className="min-h-11 w-full scroll-mb-24 px-3 text-left text-sm hover:bg-leaf-50"
              >
                {v.name}
                {v.name_kn ? ` · ${v.name_kn}` : ""}
                {v.kind && v.kind !== "village" ? ` (${v.kind})` : ""}
              </button>
            </li>
          ))}
        </ul>
      )}

      <input
        ref={file}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) send(f);
          e.target.value = "";
        }}
      />
      <button
        disabled={busy}
        onClick={() => file.current?.click()}
        className="mt-4 min-h-12 w-full scroll-mb-24 rounded-2xl bg-leaf-900 px-4 font-semibold text-white disabled:opacity-60"
      >
        {busy ? "…" : t("photoTake")}
      </button>
      <p className="mt-2 text-[11px] text-stone-600">{t("photoPrivacy")}</p>

      {err && <p className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-800">{err}</p>}
      {out && out.stage === null && (
        <p className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t("photoRetake")}</p>
      )}
      {out && out.stage && (
        <div className="mt-4 space-y-3">
          <div className="rounded-2xl bg-leaf-50 p-4">
            <p className="text-xs text-stone-600">{t("photoStage")}</p>
            <p className="text-xl font-bold text-leaf-900">{stageName}</p>
            {out.band_probability != null && (
              <p className="text-xs text-stone-600">{Math.round(out.band_probability * 100)}%</p>
            )}
          </div>
          {d ? (
            <div className="rounded-2xl bg-stone-50 p-4">
              <p className="text-xs text-stone-600">{t("photoDays")}</p>
              <p className="text-xl font-bold text-stone-900">
                {d.low}–{d.high} {t("photoDaysUnit")}
              </p>
              <p className="text-xs text-stone-600">
                {t("photoTemp")}: {d.temp_c} °C
              </p>
              <p
                className={`mt-2 rounded-lg px-2 py-1 text-sm font-semibold ${
                  out.hold === "sell_today" ? "bg-red-100 text-red-900" : "bg-leaf-100 text-leaf-900"
                }`}
              >
                {t(out.hold === "sell_today" ? "photoSellToday" : "photoCanWait")}
              </p>
              <ul className="mt-2 list-disc pl-4 text-[11px] text-stone-600">
                {d.labels.map((l) => (
                  <li key={l}>{l}</li>
                ))}
              </ul>
            </div>
          ) : (
            out.days_note && <p className="text-sm text-stone-600">{out.days_note}</p>
          )}
          {sentence && (
            <div className="grid grid-cols-2 gap-2">
              <button onClick={listen} className="min-h-11 rounded-xl bg-leaf-100 font-semibold text-leaf-900">
                {t("photoListen")}
              </button>
              <button onClick={share} className="min-h-11 rounded-xl ring-1 ring-stone-300 font-semibold text-stone-800">
                {t("photoShare")}
              </button>
            </div>
          )}
          {out.validated && (
            <p className="text-[11px] text-stone-600">
              {t("photoValidated")}: {Math.round(out.validated.test_accuracy * 100)}% · {out.validated.dataset} ·{" "}
              {out.validated.note}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
