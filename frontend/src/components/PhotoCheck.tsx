import { useRef, useState } from "react";
import type { Lang, StringKey } from "../i18n/strings";
import type { T } from "../i18n/useLang";
import { createSpeechAudio } from "../speechAudio";

// One photo check for every crop (D84): POST /quality/check. With consent, Gemini reads what is VISIBLE (crop,
// ripeness, defects) and names the evidence it saw; the advice comes from fixed rules on the server. Tomato also
// gets the on-server colour stage and days until fully red (measured table). Without consent the photo never
// leaves our server and only the tomato check runs. How long a crop keeps and how reliable the check is come
// from sourced files, never from the AI. The photo is not stored.

type Days = { low: number; mid: number; high: number; temp_c: number; labels: string[] };
type Tomato = {
  stage: string | null; stage_kn?: string; band_probability?: number;
  validated?: { test_accuracy: number; dataset: string; note: string };
  days_to_red?: Days | null; days_note?: string; hold?: string; say?: { kn: string; en: string };
};
type Inspection = {
  photo_ok: boolean; is_produce: boolean; produce: string | null; ripeness: string; defects: string[];
  share_affected: string; confidence: string; evidence_en: string[]; evidence_kn: string[];
};
type Keeping = {
  crop: string; storage_form: string | null; max_hold_months: number | null; max_hold_source: string | null;
  safe_months: number[] | null; off_season_max_hold_months: number | null;
  loss_pct_per_month: number | null; loss_source: string | null;
};
type Acc = { answered: number; of: number; accuracy_when_answered: number | null };
type Reliability = {
  level: "measured" | "spot_checked" | "not_measured"; tomato_ai: Acc; tomato_on_server: Acc;
  spot_check: { n: number; advice_ok: number; produce_ok: number };
};
type Out = {
  consent: boolean; inspection: Inspection | null; advice: { code: string } | null; ai_error: string | null;
  produce: string | null; tomato: Tomato | null; keeping: Keeping | null; reliability: Reliability | null;
};
type Village = { village_id: string; name: string; name_kn: string | null; kind?: string };

const ADVICE: Record<string, StringKey> = {
  retake: "advRetake", sort_and_sell_now: "advSortSellNow", sell_soon_do_not_store: "advSellSoonNoStore",
  sort_and_sell_soon: "advSortSellSoon", good_can_store: "advGoodStore", good: "advGood",
};
const KN: Record<string, string> = {
  tomato: "ಟೊಮೆಟೊ", onion: "ಈರುಳ್ಳಿ", potato: "ಆಲೂಗಡ್ಡೆ", beans: "ಬೀನ್ಸ್", chilli: "ಮೆಣಸಿನಕಾಯಿ", brinjal: "ಬದನೆಕಾಯಿ",
  cabbage: "ಎಲೆಕೋಸು", cauliflower: "ಹೂಕೋಸು", carrot: "ಗಜ್ಜರಿ", okra: "ಬೆಂಡೆಕಾಯಿ", capsicum: "ದಪ್ಪ ಮೆಣಸಿನಕಾಯಿ",
  cucumber: "ಸೌತೆಕಾಯಿ", banana: "ಬಾಳೆಹಣ್ಣು", mango: "ಮಾವು", other: "ಇತರ",
  rot: "ಕೊಳೆತ", mould: "ಬೂಸ್ಟ್", sprouting: "ಮೊಳಕೆ", greening: "ಹಸಿರು ಕಲೆ", bruising: "ಗಾಯ", cracks: "ಬಿರುಕು",
  shrivelling: "ಸುಕ್ಕು", insect_damage: "ಕೀಟ ಹಾನಿ", soft_spots: "ಮೆತ್ತಗಾದ ಭಾಗ", discolouration: "ಬಣ್ಣ ಬದಲಾವಣೆ",
  unripe: "ಕಾಯಿ", partly_ripe: "ಅರೆ ಹಣ್ಣು", ripe: "ಹಣ್ಣು", overripe: "ಅತಿ ಹಣ್ಣು",
  under_5_percent: "ಸ್ವಲ್ಪ", "5_to_20_percent": "ಕೆಲವು", over_20_percent: "ಹೆಚ್ಚು",
};
const CONF: Record<string, StringKey> = { high: "confHigh", medium: "confMedium", low: "confLow" };
const FORM: Record<string, StringKey> = { ventilated_shed: "formShed", cold_store: "formCold", warehouse: "formWarehouse" };
const pct = (a: Acc) => (a.accuracy_when_answered == null ? "–" : `${Math.round(a.accuracy_when_answered * 100)}%`);
class Shown extends Error {}

export function PhotoCheck({ t, lang }: { t: T; lang: Lang }) {
  const name = (s: string) => (lang === "kn" ? (KN[s] ?? s) : s.replace(/_/g, " "));
  const [consent, setConsent] = useState(false);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Village[]>([]);
  const [village, setVillage] = useState<Village | null>(null);
  const [out, setOut] = useState<Out | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const [speechAudio] = useState(createSpeechAudio);

  const search = (v: string) => {
    setQ(v);
    setVillage(null);
    if (v.trim().length < 2) return setHits([]);
    fetch(`/api/map/villages?q=${encodeURIComponent(v)}`).then((r) => r.json()).then((d) => setHits(d.villages ?? [])).catch(() => setHits([]));
  };

  const send = async (f: File) => {
    setBusy(true);
    setErr(null);
    setOut(null);
    const fd = new FormData();
    fd.append("file", f);
    fd.append("consent", String(consent));
    if (village) fd.append("village_id", village.village_id);
    try {
      const r = await fetch("/api/quality/check", { method: "POST", body: fd });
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

  const tom = out?.tomato;
  const d = tom?.days_to_red;
  const sentence = tom?.say ? tom.say[lang] : "";
  const listen = async () => {
    setErr(null);
    try {
      await new Audio(await speechAudio(sentence, lang, true)).play(); // the button asks to send this text to Sarvam
    } catch {
      setErr(t("playbackUnavailable"));
    }
  };
  const share = async () => {
    if (navigator.share) await navigator.share({ text: sentence }).catch(() => undefined);
    else window.open(`https://wa.me/?text=${encodeURIComponent(sentence)}`, "_blank", "noopener");
  };
  const ins = out?.inspection;
  const bad = out?.advice && ["sort_and_sell_now", "sell_soon_do_not_store", "sort_and_sell_soon"].includes(out.advice.code);
  const evidence = ins ? (lang === "kn" ? ins.evidence_kn : ins.evidence_en) : [];
  const k = out?.keeping;
  const rel = out?.reliability;

  return (
    <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
      <h2 className="text-lg font-semibold text-leaf-900">{t("checkTitle")}</h2>
      <p className="mt-1 text-sm text-stone-600">{t("checkSub")}</p>
      <label className="mt-3 flex min-h-11 cursor-pointer items-start gap-3 py-1 text-sm text-stone-700">
        <input type="checkbox" className="mt-0.5 h-6 w-6 shrink-0" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        {t("checkConsent")}
      </label>
      <label className="mt-2 block text-sm text-stone-700">
        {t("photoVillage")}
        <input value={village ? village.name : q} onChange={(e) => search(e.target.value)} className="mt-1 block min-h-11 w-full rounded-xl border border-stone-300 px-3" />
      </label>
      {!village && hits.length > 0 && (
        <ul className="mt-1 max-h-40 overflow-auto rounded-xl ring-1 ring-stone-200">
          {hits.map((v) => (
            <li key={v.village_id}>
              <button onClick={() => { setVillage(v); setHits([]); }} className="min-h-11 w-full px-3 text-left text-sm hover:bg-leaf-50">
                {v.name}{v.name_kn ? ` · ${v.name_kn}` : ""}{v.kind && v.kind !== "village" ? ` (${v.kind})` : ""}
              </button>
            </li>
          ))}
        </ul>
      )}
      <input ref={file} type="file" accept="image/*" capture="environment" className="hidden"
        onChange={(e) => { const f = e.target.files?.[0]; if (f) send(f); e.target.value = ""; }} />
      <button disabled={busy} onClick={() => file.current?.click()}
        className="mt-3 min-h-12 w-full rounded-2xl bg-leaf-900 px-4 font-semibold text-white disabled:opacity-60">
        {busy ? "…" : t(consent ? "checkButtonAny" : "checkButtonTomato")}
      </button>
      <p className="mt-2 text-[11px] text-stone-600">{t("photoPrivacy")}</p>

      {err && <p role="alert" className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-800">{err}</p>}
      {out?.ai_error && <p role="alert" className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t("checkAiDown")}</p>}

      {out && (
        <div className="mt-4 space-y-3" aria-live="polite">
          {out.advice && (
            <p className={`rounded-2xl p-4 text-base font-semibold ${bad ? "bg-red-50 text-red-900" : out.advice.code === "retake" ? "bg-amber-50 text-amber-900" : "bg-leaf-50 text-leaf-900"}`}>
              {t(ADVICE[out.advice.code] ?? "advRetake")}
            </p>
          )}

          {ins?.is_produce && (
            <div className="rounded-2xl bg-stone-50 p-4 text-sm text-stone-800">
              <p className="text-xs font-semibold text-stone-600">{t("checkSaw")}</p>
              <p className="mt-1">
                <b>{name(ins.produce ?? "other")}</b>
                {ins.ripeness !== "not_applicable" && <> · {name(ins.ripeness)}</>}
                {ins.defects.length > 0 && <> · {ins.defects.map(name).join(", ")}</>}
                {ins.share_affected !== "none" && <> · {name(ins.share_affected)}</>}
              </p>
              {evidence.length > 0 && (
                <>
                  <p className="mt-2 text-xs font-semibold text-stone-600">{t("checkEvidence")}</p>
                  <ul className="list-disc pl-4 text-sm">{evidence.map((e) => <li key={e}>{e}</li>)}</ul>
                </>
              )}
              <p className="mt-2 text-[11px] text-stone-600">{t("checkConfidence")}: {t(CONF[ins.confidence] ?? "confLow")}</p>
            </div>
          )}

          {!out.consent && <p className="text-[11px] text-stone-600">{t("checkTomatoOnly")}</p>}
          {tom && tom.stage === null && <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t("photoRetake")}</p>}
          {tom?.stage && (
            <div className="rounded-2xl bg-leaf-50 p-4">
              <p className="text-xs text-stone-600">{t("photoStage")}</p>
              <p className="text-xl font-bold text-leaf-900">{lang === "kn" ? tom.stage_kn : tom.stage.replace("_", " ")}</p>
              {d ? (
                <>
                  <p className="mt-2 text-xs text-stone-600">{t("photoDays")}</p>
                  <p className="text-xl font-bold text-stone-900">{d.low}–{d.high} {t("photoDaysUnit")}</p>
                  <p className="text-xs text-stone-600">{t("photoTemp")}: {d.temp_c} °C</p>
                  <p className={`mt-2 rounded-lg px-2 py-1 text-sm font-semibold ${tom.hold === "sell_today" ? "bg-red-100 text-red-900" : "bg-leaf-100 text-leaf-900"}`}>
                    {t(tom.hold === "sell_today" ? "photoSellToday" : "photoCanWait")}
                  </p>
                  <ul className="mt-2 list-disc pl-4 text-[11px] text-stone-600">{d.labels.map((l) => <li key={l}>{l}</li>)}</ul>
                </>
              ) : (
                <p className="mt-2 text-xs text-stone-600">{t("checkPickVillage")}</p>
              )}
              {sentence && (
                <div className="mt-3 grid grid-cols-2 gap-2">
                  <button onClick={listen} className="min-h-11 rounded-xl bg-white font-semibold text-leaf-900 ring-1 ring-leaf-200">{t("photoListen")}</button>
                  <button onClick={share} className="min-h-11 rounded-xl bg-white font-semibold text-stone-800 ring-1 ring-stone-300">{t("photoShare")}</button>
                </div>
              )}
            </div>
          )}

          {(ins?.is_produce || tom?.stage) && (
            <div className="rounded-2xl bg-stone-50 p-4 text-sm text-stone-800">
              <p className="text-xs font-semibold text-stone-600">{t("keepTitle")}</p>
              {bad ? (
                <p className="mt-1 text-xs text-stone-700">{t("keepNotNow")}</p>
              ) : k ? (
                <>
                  <p className="mt-1">
                    {t("keepUpTo")} <b>{k.max_hold_months} {t("monthsShort")}</b>{k.storage_form && FORM[k.storage_form] ? <> · {t(FORM[k.storage_form])}</> : null}
                    {k.max_hold_source && <> · <a className="underline" href={k.max_hold_source} target="_blank" rel="noreferrer">{t("phoneSource")}</a></>}
                  </p>
                  {k.safe_months && k.off_season_max_hold_months != null && (
                    <p className="mt-1 text-xs text-stone-700">{t("keepOnionSeason")} {k.off_season_max_hold_months} {t("perMonthShort")}.</p>
                  )}
                  {k.loss_pct_per_month != null && (
                    <p className="mt-1 text-xs text-stone-700">
                      {t("keepLoss")} {k.loss_pct_per_month}% {t("knownPerMonth")}
                      {k.loss_source && <> · <a className="underline" href={k.loss_source} target="_blank" rel="noreferrer">{t("phoneSource")}</a></>}
                    </p>
                  )}
                </>
              ) : (
                <p className="mt-1 text-xs text-stone-700">{t(tom?.stage ? "keepTomato" : "keepNone")}</p>
              )}
            </div>
          )}

          {rel && (ins?.is_produce || tom?.stage) && (
            <div className="rounded-2xl bg-stone-50 p-4 text-xs text-stone-700">
              <p className="font-semibold text-stone-600">{t("sureTitle")}</p>
              {(out.produce === "tomato" || !out.consent) && (
                <p className="mt-1">{t(out.consent ? "sureTomatoAi" : "sureTomatoServer")}: <b>{pct(out.consent ? rel.tomato_ai : rel.tomato_on_server)}</b> ({(out.consent ? rel.tomato_ai : rel.tomato_on_server).answered} {t("surePhotos")})</p>
              )}
              {rel.level === "spot_checked" && <p className="mt-1">{t("sureSpot")}: <b>{rel.spot_check.advice_ok}/{rel.spot_check.n}</b></p>}
              {rel.level === "not_measured" && out.consent && <p className="mt-1">{t("sureNone")}</p>}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
