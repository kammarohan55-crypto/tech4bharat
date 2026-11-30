import { useEffect, useState } from "react";
import type { Lang } from "../i18n/strings";
import type { T } from "../i18n/useLang";

// What is officially known about one cost (GET /costs/known, D83): a cited value with its source and date, or
// "no official figure". The farmer's own number always wins; "Use" only copies the cited value into the field.

export type Hint = {
  value: number | null; unit: string; status: string; old?: boolean; source: string | null;
  source_name: { en: string; kn: string } | null; dated?: string | null; on_time_value?: number;
  lookup?: string | null; farmer_rebate_pct?: number | null; farmer_rebate_dated?: string | null;
};

export type Hire = { per_km_low: number; per_km_high: number; base_low: number; base_high: number; sources: { operator: string; url: string; checked: string }[] };

export function useKnown(flow: "sell" | "store", crop?: string): Record<string, Hint> & { mini_truck_hire?: Hire } {
  const [k, setK] = useState<Record<string, Hint> & { mini_truck_hire?: Hire }>({});
  useEffect(() => {
    const q = new URLSearchParams({ flow, ...(crop ? { crop } : {}) });
    let live = true;
    fetch(`/api/costs/known?${q}`).then((r) => (r.ok ? r.json() : null)).then((d) => { if (live && d) setK({ ...(d.fields ?? {}), ...(d.mini_truck_hire ? { mini_truck_hire: d.mini_truck_hire } : {}) }); }).catch(() => undefined);
    return () => { live = false; };
  }, [flow, crop]);
  return k;
}

const fmt = (v: number, unit: string, t: T) =>
  unit.startsWith("pct") ? `${v}%${unit === "pct_per_month" ? ` ${t("knownPerMonth")}` : unit === "pct_per_year" ? ` ${t("knownPerYear")}` : ""}`
    : unit === "inr_per_crate" ? `₹${v}${t("perCrate")}` : `₹${v}`;

export function KnownHint({ h, lang, t, onUse, none = "knownNone" }: { h?: Hint; lang: Lang; t: T; onUse?: (v: number) => void; none?: "knownNone" | "knownNoneLoan" }) {
  if (!h) return null;
  const src = h.source_name ? (lang === "kn" ? h.source_name.kn : h.source_name.en) : null;
  const cite = h.source && src ? (
    <a href={h.source} target="_blank" rel="noreferrer" className="underline">{src}{h.dated ? ` (${h.dated})` : ""}</a>
  ) : null;
  const use = (v: number) => onUse && (
    <button type="button" onClick={() => onUse(v)} className="ml-1 min-h-9 rounded-lg bg-white px-2.5 text-[11px] font-semibold text-leaf-900 ring-1 ring-leaf-700">
      {t("useThis")} {fmt(v, h.unit, t)}
    </button>
  );
  if (h.value == null) {
    return <p className="col-span-2 -mt-1 text-[11px] text-stone-600">{t(none)}</p>;
  }
  return (
    <div className="col-span-2 -mt-1 rounded-lg bg-leaf-50 px-2.5 py-1.5 text-[11px] text-stone-700">
      <span>{t("knownFrom")}: <b>{fmt(h.value, h.unit, t)}</b>{h.on_time_value != null && <> · {fmt(h.on_time_value, h.unit, t)} {t("knownOnTime")}</>} · {cite}</span>
      {h.old && <span className="ml-1 rounded bg-turmeric-100 px-1 font-semibold text-amber-900">{t("knownOld")}</span>}
      <span className="mt-1 flex flex-wrap gap-1">{use(h.value)}{h.on_time_value != null && use(h.on_time_value)}</span>
    </div>
  );
}
