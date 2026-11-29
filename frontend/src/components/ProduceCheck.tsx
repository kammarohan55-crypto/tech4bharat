import { useRef, useState } from "react";
import type { Lang, StringKey } from "../i18n/strings";
import type { T } from "../i18n/useLang";

// Any-produce photo check (F16): POST /quality/inspect (consent required: the photo goes to a prebuilt vision
// model). The model only reports what is visible; the advice code comes from deterministic rules on the server.

type Inspection = {
  photo_ok: boolean;
  is_produce: boolean;
  produce: string | null;
  ripeness: string;
  defects: string[];
  share_affected: string;
  confidence: string;
};
type Out = {
  inspection: Inspection;
  advice: { code: string; why: string };
  reliability: { tomato: { accuracy_when_answered: number | null; answered: number; of: number }; spot_check: { n: number; advice_ok: number } } | null;
};

const ADVICE_KEY: Record<string, StringKey> = {
  retake: "advRetake",
  sort_and_sell_now: "advSortSellNow",
  sell_soon_do_not_store: "advSellSoonNoStore",
  sort_and_sell_soon: "advSortSellSoon",
  good_can_store: "advGoodStore",
  good: "advGood",
};

const KN: Record<string, string> = {
  tomato: "ಟೊಮೆಟೊ", onion: "ಈರುಳ್ಳಿ", potato: "ಆಲೂಗಡ್ಡೆ", beans: "ಬೀನ್ಸ್", chilli: "ಮೆಣಸಿನಕಾಯಿ", brinjal: "ಬದನೆಕಾಯಿ",
  cabbage: "ಎಲೆಕೋಸು", cauliflower: "ಹೂಕೋಸು", carrot: "ಗಜ್ಜರಿ", okra: "ಬೆಂಡೆಕಾಯಿ", capsicum: "ದಪ್ಪ ಮೆಣಸಿನಕಾಯಿ",
  cucumber: "ಸೌತೆಕಾಯಿ", banana: "ಬಾಳೆಹಣ್ಣು", mango: "ಮಾವು", other: "ಇತರ",
  rot: "ಕೊಳೆತ", mould: "ಬೂಸ್ಟ್", sprouting: "ಮೊಳಕೆ", greening: "ಹಸಿರು ಕಲೆ", bruising: "ಗಾಯ", cracks: "ಬಿರುಕು",
  shrivelling: "ಸುಕ್ಕು", insect_damage: "ಕೀಟ ಹಾನಿ", soft_spots: "ಮೆತ್ತಗಾದ ಭಾಗ", discolouration: "ಬಣ್ಣ ಬದಲಾವಣೆ",
  under_5_percent: "ಸ್ವಲ್ಪ", "5_to_20_percent": "ಕೆಲವು", over_20_percent: "ಹೆಚ್ಚು",
};

export function ProduceCheck({ t, lang }: { t: T; lang: Lang }) {
  const name = (s: string) => (lang === "kn" ? (KN[s] ?? s) : s.replace(/_/g, " "));
  const [consent, setConsent] = useState(false);
  const [out, setOut] = useState<Out | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);

  const send = async (f: File) => {
    setBusy(true);
    setErr(null);
    setOut(null);
    const fd = new FormData();
    fd.append("file", f);
    fd.append("consent", String(consent));
    try {
      const r = await fetch("/api/quality/inspect", { method: "POST", body: fd });
      if (r.status === 503) throw new Error(t("inspectUnavailable"));
      if (!r.ok) throw new Error((await r.json()).detail ?? r.statusText);
      setOut(await r.json());
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  };

  const bad = out && ["sort_and_sell_now", "sell_soon_do_not_store", "sort_and_sell_soon"].includes(out.advice.code);
  const rel = out?.reliability;

  return (
    <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
      <h2 className="text-lg font-semibold text-leaf-900">{t("inspectTitle")}</h2>
      <p className="mt-1 text-sm text-stone-600">{t("inspectSub")}</p>
      <label className="mt-3 flex min-h-11 cursor-pointer items-start gap-3 py-1 text-sm text-stone-700">
        <input type="checkbox" className="mt-0.5 h-6 w-6 shrink-0" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        {t("inspectConsent")}
      </label>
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
        disabled={busy || !consent}
        onClick={() => file.current?.click()}
        className="mt-3 min-h-12 w-full scroll-mb-24 rounded-2xl bg-leaf-900 px-4 font-semibold text-white disabled:opacity-50"
      >
        {busy ? "…" : t("photoTake")}
      </button>
      {err && <p className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-800">{err}</p>}
      {out && (
        <div className="mt-4 space-y-3">
          <p className={`rounded-2xl p-4 text-base font-semibold ${bad ? "bg-red-50 text-red-900" : out.advice.code === "retake" ? "bg-amber-50 text-amber-900" : "bg-leaf-50 text-leaf-900"}`}>
            {t(ADVICE_KEY[out.advice.code] ?? "advRetake")}
          </p>
          {out.inspection.is_produce && (
            <p className="text-sm text-stone-700">
              {t("inspectSeen")}: <b>{name(out.inspection.produce ?? "other")}</b>
              {out.inspection.defects.length > 0 && <> · {out.inspection.defects.map(name).join(", ")}</>}
              {out.inspection.share_affected !== "none" && <> · {name(out.inspection.share_affected)}</>}
            </p>
          )}
          {rel && (
            <p className="text-[11px] text-stone-600">
              {t("inspectReliability")}: {t("relTomato")} {rel.tomato.accuracy_when_answered != null ? Math.round(rel.tomato.accuracy_when_answered * 100) : "–"}% ({rel.tomato.answered}/{rel.tomato.of}) · {t("relSpot")} {rel.spot_check.advice_ok}/{rel.spot_check.n}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
