import { useEffect, useMemo, useState } from "react";
import type { Lang, StringKey } from "../i18n/strings";
import type { T } from "../i18n/useLang";

// F17 Store or sell: every number comes from /api/storage/* (published weekly release + deterministic
// decision code). Slices that did not pass the pre-registered gates are shown as research only.

type Window = { h: number; window_start: string; window_end: string; days_to_window: number; p10: number; p25: number; p50: number; p75: number; p90: number };
type Analog = { year: number; distance: number; change_pct: Record<string, number> };
type Outlook = {
  crop: string; kn: string; issued_at: string; base_week: string; base_price: number; windows: Window[];
  slices: Record<string, string>; history: { week: string; price: number }[]; msp?: { crop_year: string; price: number } | null;
  evidence?: {
    drivers?: { family: string; text: string; source: string; direction: "up" | "down"; values?: Record<string, number | null>; weights_source?: string | null }[];
    analogs?: { analogs: Analog[]; reason?: string | null };
    base_rates?: Record<string, { years: number; years_up: number; median_change_pct: number; first_year: number; last_year: number }>;
  };
  guards?: string[];
};
type Crop = { key: string; kn: string; available: boolean; stale_since?: string | null };
type Advice = {
  state: string; ref_price: number; ref_source: string; missing_costs: string[];
  chosen: (Window & { gain_p10: number | null; gain_p50: number | null }) | null;
  windows: (Window & { gain_p10: number | null; gain_p50: number | null; gain_p10_total?: number; gain_p50_total?: number; break_even_rent_p10: number | null; break_even_rent_p50: number | null; blocked: string[] })[];
};

const inr = (v: number) => `${v < 0 ? "−" : ""}₹${Math.abs(Math.round(v)).toLocaleString("en-IN")}`;
const pct = (v: number, signed = true) => `${signed && v > 0 ? "+" : ""}${v.toFixed(0)}%`;
const SRC: Record<string, StringKey> = { price: "srcPrice", season: "srcSeason", rain: "srcRain", water: "srcWater", msp: "srcMsp", arrivals: "srcArrivals" };
const DRV: Record<string, [StringKey, string | null]> = {
  water: ["drvWater", "storage_pct"], rain: ["drvRain", "sw_dep_pct"], msp: ["drvMsp", "vs_msp_pct"],
  price: ["drvPrice", "vs_52w_pct"], arrivals: ["drvArrivals", "arrivals_4w_pct"], season: ["drvSeason", null],
};

// Driver card from API values + kn/en templates (no LLM text, no English-only sentence for Kannada readers).
function driverText(d: { family: string; direction: "up" | "down"; values?: Record<string, number | null> }, t: T): string {
  const [label, key] = DRV[d.family] ?? ["drvSeason", null];
  const v = key ? d.values?.[key] : null;
  const parts = [t(label) + (v != null ? `: ${pct(v, d.family !== "water")}` : "")];
  const a = d.values?.anomaly_pts;
  if (d.family === "water" && a != null) parts.push(`${a > 0 ? "+" : ""}${a.toFixed(0)} ${t("drvWaterAnom")}`);
  parts.push(t(d.direction === "up" ? "drvUp" : "drvDown"));
  return parts.join(" · ");
}

function FanChart({ o, label }: { o: Outlook; label: string }) {
  const W = 340, H = 180, P = 28;
  const hist = o.history.slice(-104);
  const pts = [...hist.map((d) => ({ x: new Date(d.week).getTime(), lo: d.price, hi: d.price })),
    ...o.windows.map((w) => ({ x: new Date(w.window_start).getTime(), lo: w.p10, hi: w.p90 }))];
  const xs = pts.map((p) => p.x), ys = pts.flatMap((p) => [p.lo, p.hi]).concat(o.msp ? [o.msp.price] : []);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys) * 0.95, Math.max(...ys) * 1.05];
  const X = (x: number) => P + ((x - x0) / (x1 - x0 || 1)) * (W - P - 6);
  const Y = (y: number) => H - P + -((y - y0) / (y1 - y0 || 1)) * (H - P - 8);
  const line = hist.map((d, i) => `${i ? "L" : "M"}${X(new Date(d.week).getTime())},${Y(d.price)}`).join(" ");
  const last = hist[hist.length - 1];
  const band = (lo: keyof Window, hi: keyof Window) => {
    const top = o.windows.map((w) => `${X(new Date(w.window_start).getTime())},${Y(w[hi] as number)}`);
    const bot = [...o.windows].reverse().map((w) => `${X(new Date(w.window_start).getTime())},${Y(w[lo] as number)}`);
    const start = last ? `${X(new Date(last.week).getTime())},${Y(last.price)}` : "";
    return `M${start} L${top.join(" L")} L${bot.join(" L")} Z`;
  };
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={label}>
      <path d={band("p10", "p90")} className="fill-leaf-100" />
      <path d={band("p25", "p75")} className="fill-leaf-200" />
      <path d={line} className="fill-none stroke-stone-700" strokeWidth={1.5} />
      <path d={`M${last ? X(new Date(last.week).getTime()) : 0},${last ? Y(last.price) : 0} ${o.windows.map((w) => `L${X(new Date(w.window_start).getTime())},${Y(w.p50)}`).join(" ")}`}
        className="fill-none stroke-leaf-700" strokeWidth={2} strokeDasharray="4 3" />
      {o.msp && <line x1={P} x2={W - 6} y1={Y(o.msp.price)} y2={Y(o.msp.price)} className="stroke-amber-600" strokeDasharray="2 3" />}
      <text x={P} y={12} className="fill-stone-600 text-[10px]">{inr(y1)}</text>
      <text x={P} y={H - P + 12} className="fill-stone-600 text-[10px]">{inr(y0)}</text>
    </svg>
  );
}

export function StorageAdvisor({ t, lang }: { t: T; lang: Lang }) {
  const [crops, setCrops] = useState<Crop[]>([]);
  const [crop, setCrop] = useState("");
  const [o, setO] = useState<Outlook | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [stale, setStale] = useState(0);
  const [form, setForm] = useState({
    offer: "", offer_unit: "quintal", quantity: "", quantity_unit: "quintal", bag_kg: "", cash: "", commission: "",
    rent: "", rent_unit: "quintal", rent_period: "month", rent_months: "", loss: "", loss_basis: "per_month",
    loss_months: "", interest: "", interest_basis: "per_year",
  });
  const [adv, setAdv] = useState<Advice | null>(null);

  useEffect(() => {
    fetch("/api/storage/crops").then((r) => r.json()).then((d) => {
      const list = (d.crops ?? []).filter((c: Crop) => c.available);
      setStale((d.crops ?? []).filter((c: Crop) => c.stale_since).length);
      setCrops(list);
      if (list.length) setCrop(list[0].key);
    }).catch(() => setErr(t("storeNoRelease")));
  }, [t]);

  useEffect(() => {
    if (!crop) return;
    setAdv(null);
    fetch(`/api/storage/outlook?crop=${encodeURIComponent(crop)}`).then(async (r) => {
      if (!r.ok) throw new Error((await r.json()).detail);
      setO(await r.json());
    }).catch((e) => setErr(String(e.message)));
  }, [crop]);

  const ask = async () => {
    const num = (s: string) => (s.trim() === "" ? null : Number(s));
    const body = {
      crop, offer: num(form.offer), offer_unit: form.offer_unit, quantity: num(form.quantity), quantity_unit: form.quantity_unit,
      bag_kg: num(form.bag_kg), cash_need_days: num(form.cash), commission_pct: num(form.commission),
      rent: num(form.rent), rent_unit: form.rent_unit, rent_period: form.rent_period, rent_months: num(form.rent_months),
      loss_pct: num(form.loss), loss_basis: form.loss_basis, loss_months: num(form.loss_months),
      interest_pct: num(form.interest), interest_basis: form.interest_basis,
    };
    setErr(null);
    const r = await fetch("/api/storage/advice", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (r.ok) setAdv(await r.json()); else { const d = (await r.json()).detail; setErr(t("storeInputError") + (lang === "en" && typeof d === "string" ? ` (${d})` : "")); }
  };

  const stateKey = useMemo(() => ({ HOLD: "storeHold", SELL_NOW: "storeSellNow", UNCERTAIN: "storeUncertain", NEEDS_COSTS: "storeNeedsCosts", RESEARCH_ONLY: "storeResearchOnly", WITHHELD: "storeWithheld" } as Record<string, StringKey>), []);
  const field = (k: keyof typeof form, label: string) => (
    <label className="block text-xs text-stone-700">
      {label}
      <input inputMode="decimal" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })}
        className="mt-1 block min-h-11 w-full rounded-xl border border-stone-300 px-3 text-sm" />
    </label>
  );
  const pick = (k: keyof typeof form, opts: [string, StringKey][], label: StringKey) => (
    <label className="block text-xs text-stone-700">
      {t(label)}
      <select value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })}
        className="mt-1 block min-h-11 w-full rounded-xl border border-stone-300 px-2 text-sm">
        {opts.map(([v, key]) => (<option key={v} value={v}>{t(key)}</option>))}
      </select>
    </label>
  );
  const UNITS: [string, StringKey][] = [["quintal", "unitQuintal"], ["kg", "unitKg"], ["tonne", "unitTonne"], ["bag", "unitBag"]];
  const usesBag = [form.offer_unit, form.quantity_unit, form.rent_unit].includes("bag");

  return (
    <div className="space-y-4">
      <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
        <h2 className="text-lg font-semibold text-leaf-900">{t("storeTitle")}</h2>
        <p className="mt-1 text-sm text-stone-600">{t("storeSub")}</p>
        {err && <p className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{err}</p>}
        <label className="mt-3 block text-sm font-medium text-stone-700">
          {t("storeCrop")}
          <select value={crop} onChange={(e) => setCrop(e.target.value)} className="mt-1 block min-h-11 w-full rounded-xl border border-stone-300 px-3">
            {crops.map((c) => (<option key={c.key} value={c.key}>{lang === "kn" ? c.kn : c.key.replace("_", " ")}</option>))}
          </select>
        </label>
        {stale > 0 && <p className="mt-2 text-[11px] text-stone-600">{t("storeStaleNote")}</p>}
      </section>

      {o && (
        <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
          <p className="text-xs text-stone-600">{t("storeIndexNow")} · {o.base_week}</p>
          <p className="text-2xl font-bold text-stone-900">{inr(o.base_price)}<span className="text-sm font-normal text-stone-600"> {t("perQuintalShort")}</span></p>
          <FanChart o={o} label={t("chartLabel")} />
          <ul className="mt-2 divide-y divide-stone-100">
            {o.windows.map((w) => (
              <li key={w.h} className="flex items-center justify-between py-2 text-sm">
                <span>{w.window_start} – {w.window_end}</span>
                <span className="font-semibold">{inr(w.p10)} – {inr(w.p90)}</span>
                <span className={`rounded px-1.5 py-0.5 text-[11px] font-semibold ${o.slices[String(w.h)] === "enabled" ? "bg-leaf-100 text-leaf-900" : "bg-stone-100 text-stone-700"}`}>
                  {t(o.slices[String(w.h)] === "enabled" ? "storeEnabled" : "storeResearch")}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[11px] text-stone-600">{t("storeIndexNote")}</p>
        </section>
      )}

      {o?.evidence && (
        <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
          <h3 className="font-semibold text-leaf-900">{t("storeWhy")}</h3>
          <ul className="mt-2 space-y-2 text-sm">
            {(o.evidence.drivers ?? []).map((d) => (<li key={d.family} className="rounded-xl bg-stone-50 p-3">{driverText(d, t)}<span className="block text-[11px] text-stone-600">{t(SRC[d.family] ?? "srcPrice")}{d.weights_source ? ` · ${t("srcWeightsNote")}` : ""}</span></li>))}
          </ul>
          {o.evidence.base_rates && (
            <div className="mt-3">
              <p className="text-sm font-medium text-stone-800">{t("storePastYears")}</p>
              <ul className="mt-1 text-sm text-stone-700">
                {Object.entries(o.evidence.base_rates).map(([h, b]) => (
                  <li key={h}>+{h} {t("perMonthShort")} · {b.years_up}/{b.years} {t("brYearsUp")} ({b.first_year}–{b.last_year}) · {t("brTypical")} {b.median_change_pct > 0 ? "+" : ""}{b.median_change_pct.toFixed(1)}%</li>
                ))}
              </ul>
            </div>
          )}
          {o.evidence.analogs && o.evidence.analogs.analogs.length > 0 && (
            <div className="mt-3">
              <p className="text-sm font-medium text-stone-800">{t("storeAnalogs")}</p>
              <ul className="mt-1 text-sm text-stone-700">
                {o.evidence.analogs.analogs.map((a) => (
                  <li key={a.year}>{a.year}: {Object.entries(a.change_pct).map(([h, v]) => `+${h} ${v.toFixed(1)}%`).join(" · ")}</li>
                ))}
              </ul>
            </div>
          )}
          <p className="mt-2 text-[11px] text-stone-600">{t("storeAssociation")}</p>
        </section>
      )}

      {o && (
        <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
          <h3 className="font-semibold text-leaf-900">{t("storeAskTitle")}</h3>
          <p className="mt-1 text-xs text-stone-600">{t("storeCostsHelp")}</p>
          <div className="mt-2 grid grid-cols-2 gap-2">
            {field("offer", t("storeOffer"))}
            {pick("offer_unit", UNITS, "storePerUnit")}
            {field("quantity", t("storeQuantity"))}
            {pick("quantity_unit", UNITS, "storeUnit")}
            {usesBag && field("bag_kg", t("storeBagKg"))}
            {usesBag && <span />}
            {field("rent", t("storeRent"))}
            {pick("rent_unit", UNITS, "storePerUnit")}
            {pick("rent_period", [["month", "perMonth"], ["year", "perYear"], ["one_time", "oneTime"]], "storeRentPeriod")}
            {form.rent_period === "one_time" ? field("rent_months", t("storeMonthsStored")) : <span />}
            {field("loss", t("storeLoss"))}
            {pick("loss_basis", [["per_month", "perMonth"], ["total", "lossTotal"]], "storeLossBasis")}
            {form.loss_basis === "total" && field("loss_months", t("storeMonthsStored"))}
            {form.loss_basis === "total" && <span />}
            {field("interest", t("storeInterest"))}
            {pick("interest_basis", [["per_year", "perYear"], ["per_month", "perMonth"]], "storeInterestBasis")}
            {field("commission", t("storeCommission"))}
            {field("cash", t("storeCashDays"))}
          </div>
          <button onClick={ask} className="mt-3 min-h-12 w-full rounded-2xl bg-leaf-900 font-semibold text-white">{t("storeAsk")}</button>
          {adv && (
            <div className="mt-3 space-y-2">
              <p className="rounded-2xl bg-leaf-50 p-4 text-base font-semibold text-leaf-900">{t(stateKey[adv.state] ?? "storeUncertain")}</p>
              <ul className="text-sm text-stone-700">
                {adv.windows.map((w) => (
                  <li key={w.h} className="py-1">
                    <b>{w.window_start} – {w.window_end}</b>: {w.gain_p10 == null || w.gain_p50 == null ? t("storeNoGain") : <>{t("storeGainBad")} {inr(w.gain_p10)} · {t("storeGainTypical")} {inr(w.gain_p50)} {t("perQuintalShort")}</>}
                    {w.gain_p50_total != null && <> · {t("storeTotal")} {inr(w.gain_p10_total ?? 0)} … {inr(w.gain_p50_total)}</>}
                    {w.break_even_rent_p10 != null && <span className="block text-[11px] text-stone-600">{w.break_even_rent_p10 <= 0 ? t("storeNeverPays") : <>{t("storeBreakEven")} {inr(w.break_even_rent_p10)} {t("perQuintalShort")} /{t("perMonthShort")}</>}</span>}
                    {w.blocked.includes("beyond_paid_storage") && <span className="block text-[11px] text-amber-800">{t("storeBeyondPaid")}</span>}
                  </li>
                ))}
              </ul>
              <p className="text-[11px] text-stone-600">{t("storePrototype")}</p>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
