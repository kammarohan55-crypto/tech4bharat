import { useEffect, useMemo, useRef, useState } from "react";
import type { Lang, StringKey } from "../i18n/strings";
import type { T } from "../i18n/useLang";
import { StorageCase } from "./StorageCase";
import { WarehouseRates } from "./WarehouseRates";
import { MarketOutlook } from "./MarketOutlook";
import { StorageSources, type GrainStocks, type PolicyEvent } from "./StorageSources";
import { KnownHint, useKnown } from "./KnownHint";
import { StorageHelp } from "./Phones";

// F17 Store or sell: every number comes from /api/storage/* (published weekly release + deterministic
// decision code). Slices that did not pass the pre-registered gates are shown as research only.

type Window = { h: number; window_start: string; window_end: string; days_to_window: number; p10: number; p25: number; p50: number; p75: number; p90: number };
type Analog = { year: number; distance: number; change_pct: Record<string, number> };
type Driver = { family: string; text: string; source: string; direction: "up" | "down"; values?: Record<string, number | null>; weights_source?: string | null };
type Outlook = {
  crop: string; kn: string; issued_at: string; base_week: string; base_price: number; windows: Window[]; families?: string[];
  slices: Record<string, string>; history: { week: string; price: number }[]; msp?: { crop_year: string; price: number } | null;
  evidence?: {
    drivers?: Driver[];
    explanation?: { kn: string[]; en: string[] } | null;
    analogs?: { analogs: Analog[]; reason?: string | null };
    base_rates?: Record<string, { years: number; years_up: number; median_change_pct: number; first_year: number; last_year: number }>;
  };
  guards?: string[];
  policy_events?: PolicyEvent[];
  central_pool?: GrainStocks | null;
  accuracy?: {
    by_h?: Record<string, { n: number; typical_error_pct: number; range_held_of_10: number; first_year: number; last_year: number }>;
    past_h?: number;
    past?: { date: string; forecast: number; low: number; high: number; actual: number }[];
  };
};
type Crop = { key: string; kn: string; available: boolean; stale_since?: string | null };
type Advice = {
  state: string; ref_price: number; ref_source: string; missing_costs: string[];
  chosen: (Window & { gain_p10: number | null; gain_p50: number | null }) | null;
  windows: (Window & { gain_p10: number | null; gain_p50: number | null; gain_p10_total?: number; gain_p50_total?: number; break_even_rent_p10: number | null; break_even_rent_p50: number | null; blocked: string[] })[];
};

const inr = (v: number) => `${v < 0 ? "−" : ""}₹${Math.abs(Math.round(v)).toLocaleString("en-IN")}`;
const pct = (v: number, signed = true, digits = 0) => `${signed && v > 0 ? "+" : ""}${v.toFixed(digits)}%`;
const DAY = 86_400_000;
const locale = (lang: Lang) => (lang === "kn" ? "kn-IN" : "en-IN");
// A sale window spans four weeks across a month boundary: name it by the month of its middle.
const monthOf = (startIso: string, lang: Lang) =>
  new Intl.DateTimeFormat(locale(lang), { month: "long", year: "numeric" }).format(new Date(new Date(startIso).getTime() + 14 * DAY));
const dayOf = (iso: string, lang: Lang) => new Intl.DateTimeFormat(locale(lang), { day: "numeric", month: "short", year: "numeric" }).format(new Date(iso));
const shortMonth = (ms: number, lang: Lang) => new Intl.DateTimeFormat(locale(lang), { month: "short", year: "2-digit" }).format(new Date(ms));
const cropName = (c: { key: string; kn: string }, lang: Lang) =>
  lang === "kn" ? c.kn : c.key.replaceAll("_", " ").replace(/^./, (s) => s.toUpperCase());
const months = (h: number | string, t: T) => `+${h} ${Number(h) === 1 ? t("perMonthShort") : t("monthsShort")}`;

const SRC: Record<string, StringKey> = { price: "srcPrice", season: "srcSeason", rain: "srcRain", water: "srcWater", msp: "srcMsp", arrivals: "srcArrivals" };
const FAM: Record<string, StringKey> = { price: "famPrice", season: "famSeason", msp: "famMsp", rain: "famRain", water: "famWater", arrivals: "famArrivals" };
// family -> [label, value key] in order of preference; season has no number by design
const DRV: Record<string, [StringKey, string][]> = {
  water: [["drvWater", "storage_pct"]], rain: [["drvRain", "sw_dep_pct"]], msp: [["drvMsp", "vs_msp_pct"]],
  price: [["drvPrice", "vs_52w_pct"], ["drvPrice13", "vs_13w_pct"]], arrivals: [["drvArrivals", "arrivals_4w_pct"]],
};
const COST_FIELD: Record<string, "commission" | "rent" | "loss" | "interest" | "store_place" | "move_cost"> = { commission: "commission", rent: "rent", loss: "loss", interest: "interest", store_place: "store_place", store_transport: "move_cost" };
const COST_NAME: Record<string, StringKey> = { commission: "costCommission", rent: "costRent", loss: "costLoss", interest: "costInterest", store_place: "costStorePlace", store_transport: "costStoreTransport" };

// Driver card from API values + kn/en templates (no LLM text). Returns null when a family that should carry a
// number has none, so a card never states a direction without the evidence behind it.
function driverText(d: Driver, t: T): string | null {
  const opts = DRV[d.family];
  let head = t("drvSeason");
  if (opts) {
    const hit = opts.find(([, k]) => d.values?.[k] != null);
    if (!hit) return null;
    head = `${t(hit[0])}: ${pct(d.values![hit[1]] as number, d.family !== "water")}`;
  }
  const parts = [head];
  const a = d.values?.anomaly_pts;
  if (d.family === "water" && a != null) parts.push(`${a > 0 ? "+" : ""}${a.toFixed(0)} ${t("drvWaterAnom")}`);
  parts.push(t(d.direction === "up" ? "drvUp" : "drvDown"));
  return parts.join(" · ");
}

function FanChart({ o, t, lang }: { o: Outlook; t: T; lang: Lang }) {
  const W = 340, H = 196, P = 30, TOP = 16;
  const hist = o.history.slice(-104);
  const pts = [...hist.map((d) => ({ x: new Date(d.week).getTime(), lo: d.price, hi: d.price })),
    ...o.windows.map((w) => ({ x: new Date(w.window_start).getTime(), lo: w.p10, hi: w.p90 }))];
  const xs = pts.map((p) => p.x), ys = pts.flatMap((p) => [p.lo, p.hi]).concat(o.msp ? [o.msp.price] : []);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys) * 0.95, Math.max(...ys) * 1.05];
  const X = (x: number) => P + ((x - x0) / (x1 - x0 || 1)) * (W - P - 8);
  const Y = (y: number) => H - P - ((y - y0) / (y1 - y0 || 1)) * (H - P - TOP);
  // Weeks with no Karnataka index are left as gaps: the line never bridges missing data.
  const line = hist.map((d, i) => {
    const x = new Date(d.week).getTime();
    const gap = i === 0 || x - new Date(hist[i - 1].week).getTime() > 14 * DAY;
    return `${gap ? "M" : "L"}${X(x)},${Y(d.price)}`;
  }).join(" ");
  const last = hist[hist.length - 1];
  const lastX = last ? X(new Date(last.week).getTime()) : P;
  const band = (lo: keyof Window, hi: keyof Window) => {
    const top = o.windows.map((w) => `${X(new Date(w.window_start).getTime())},${Y(w[hi] as number)}`);
    const bot = [...o.windows].reverse().map((w) => `${X(new Date(w.window_start).getTime())},${Y(w[lo] as number)}`);
    const start = last ? `${lastX},${Y(last.price)}` : "";
    return `M${start} L${top.join(" L")} L${bot.join(" L")} Z`;
  };
  return (
    <figure className="mt-2">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full [&_text]:[paint-order:stroke] [&_text]:stroke-white [&_text]:[stroke-width:3px] [&_text]:[stroke-linejoin:round]" role="img" aria-label={t("chartLabel")}>
        <path d={band("p10", "p90")} className="fill-leaf-100" />
        <path d={band("p25", "p75")} className="fill-leaf-200" />
        <path d={line} className="fill-none stroke-stone-700" strokeWidth={1.5} />
        <path d={`M${lastX},${last ? Y(last.price) : 0} ${o.windows.map((w) => `L${X(new Date(w.window_start).getTime())},${Y(w.p50)}`).join(" ")}`}
          className="fill-none stroke-leaf-700" strokeWidth={2} strokeDasharray="4 3" />
        {o.msp && (
          <>
            <line x1={P} x2={W - 8} y1={Y(o.msp.price)} y2={Y(o.msp.price)} className="stroke-amber-600" strokeDasharray="2 3" />
            <text x={W - 8} y={Y(o.msp.price) - 4} textAnchor="end" className="fill-amber-800 text-[11px]">{t("chartMsp")} {inr(o.msp.price)}</text>
          </>
        )}
        <line x1={lastX} x2={lastX} y1={TOP - 4} y2={H - P} className="stroke-stone-400" strokeDasharray="1 3" />
        <text x={lastX} y={TOP - 6} textAnchor="middle" className="fill-stone-700 text-[11px]">{t("chartToday")}</text>
        <text x={2} y={TOP + 8} className="fill-stone-600 text-[11px]">{inr(y1)}</text>
        <text x={2} y={H - P} className="fill-stone-600 text-[11px]">{inr(y0)}</text>
        <text x={P} y={H - 8} className="fill-stone-600 text-[11px]">{shortMonth(x0, lang)}</text>
        <text x={W - 8} y={H - 8} textAnchor="end" className="fill-stone-600 text-[11px]">{shortMonth(x1, lang)}</text>
      </svg>
      <figcaption className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-stone-700">
        <span className="inline-flex items-center gap-1"><span className="inline-block h-0.5 w-4 bg-stone-700" />{t("chartHistory")}</span>
        <span className="inline-flex items-center gap-1"><span className="inline-block w-4 border-t-2 border-dashed border-leaf-700" />{t("chartMiddle")}</span>
        <span className="inline-flex items-center gap-1"><span className="inline-block h-2.5 w-4 rounded-sm bg-leaf-100 ring-1 ring-leaf-200" />{t("chartRange")}</span>
        {o.msp && <span className="inline-flex items-center gap-1"><span className="inline-block w-4 border-t-2 border-dotted border-amber-600" />{t("chartMsp")}</span>}
      </figcaption>
    </figure>
  );
}

// Past forecasts vs what happened (walk-forward, development period): same visual language as FanChart.
function PastChart({ past, t, lang }: { past: { date: string; forecast: number; low: number; high: number; actual: number }[]; t: T; lang: Lang }) {
  const W = 340, H = 170, P = 30, TOP = 12;
  const xs = past.map((d) => new Date(d.date).getTime());
  const ys = past.flatMap((d) => [d.low, d.high, d.actual]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys) * 0.97, Math.max(...ys) * 1.03];
  const X = (x: number) => P + ((x - x0) / (x1 - x0 || 1)) * (W - P - 8);
  const Y = (y: number) => H - P - ((y - y0) / (y1 - y0 || 1)) * (H - P - TOP);
  const band = `M${past.map((d) => `${X(new Date(d.date).getTime())},${Y(d.high)}`).join(" L")} L${[...past].reverse().map((d) => `${X(new Date(d.date).getTime())},${Y(d.low)}`).join(" L")} Z`;
  const line = (k: "forecast" | "actual") => past.map((d, i) => `${i ? "L" : "M"}${X(new Date(d.date).getTime())},${Y(d[k])}`).join(" ");
  return (
    <figure className="mt-2">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full [&_text]:[paint-order:stroke] [&_text]:stroke-white [&_text]:[stroke-width:3px]" role="img" aria-label={t("accChartLabel")}>
        <path d={band} className="fill-leaf-100" />
        <path d={line("forecast")} className="fill-none stroke-leaf-700" strokeWidth={2} strokeDasharray="4 3" />
        <path d={line("actual")} className="fill-none stroke-stone-800" strokeWidth={1.75} />
        <text x={2} y={TOP + 8} className="fill-stone-600 text-[11px]">{inr(y1)}</text>
        <text x={2} y={H - P} className="fill-stone-600 text-[11px]">{inr(y0)}</text>
        <text x={P} y={H - 8} className="fill-stone-600 text-[11px]">{shortMonth(x0, lang)}</text>
        <text x={W - 8} y={H - 8} textAnchor="end" className="fill-stone-600 text-[11px]">{shortMonth(x1, lang)}</text>
      </svg>
      <figcaption className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-stone-700">
        <span className="inline-flex items-center gap-1"><span className="inline-block h-0.5 w-4 bg-stone-800" />{t("accActual")}</span>
        <span className="inline-flex items-center gap-1"><span className="inline-block w-4 border-t-2 border-dashed border-leaf-700" />{t("accForecast")}</span>
        <span className="inline-flex items-center gap-1"><span className="inline-block h-2.5 w-4 rounded-sm bg-leaf-100 ring-1 ring-leaf-200" />{t("chartRange")}</span>
      </figcaption>
    </figure>
  );
}

export function StorageAdvisor({ t, lang }: { t: T; lang: Lang }) {
  const [crops, setCrops] = useState<Crop[]>([]);
  const [crop, setCrop] = useState("");
  const [o, setO] = useState<Outlook | null>(null);
  const [loadErr, setLoadErr] = useState<StringKey | null>(null);
  const [loading, setLoading] = useState(false);
  const [stale, setStale] = useState(0);
  const [form, setForm] = useState({
    offer: "", offer_unit: "quintal", quantity: "", quantity_unit: "quintal", bag_kg: "", cash: "", commission: "",
    rent: "", rent_unit: "quintal", rent_period: "month", rent_months: "", loss: "", loss_basis: "per_month",
    loss_months: "", interest: "", interest_basis: "per_year", store_place: "", move_cost: "", move_unit: "quintal",
  });
  const [adv, setAdv] = useState<Advice | null>(null);
  const known = useKnown("store", crop || undefined); // D83: cited figures shown beside each field, never auto-filled
  const [askErr, setAskErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const resultRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/storage/crops", { signal: controller.signal }).then((r) => {
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    }).then((d) => {
      if (controller.signal.aborted) return;
      const list = (d.crops ?? []).filter((c: Crop) => c.available);
      setStale((d.crops ?? []).filter((c: Crop) => c.stale_since).length);
      setCrops(list);
      if (list.length) setCrop(list[0].key);
      else setLoadErr("storeNoRelease");
    }).catch(() => { if (!controller.signal.aborted) setLoadErr("storeLoadError"); });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!crop) return;
    const controller = new AbortController();
    setAdv(null);
    setAskErr(null);
    setLoadErr(null);
    setLoading(true);
    fetch(`/api/storage/outlook?crop=${encodeURIComponent(crop)}`, { signal: controller.signal }).then(async (r) => {
      if (!r.ok) throw new Error(String(r.status));
      const outlook = await r.json();
      if (!controller.signal.aborted) setO(outlook);
    }).catch(() => {
      if (!controller.signal.aborted) { setO(null); setLoadErr("storeLoadError"); }
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [crop]);

  const inputs = () => {
    const num = (s: string) => (s.trim() === "" ? null : Number(s));
    return {
      offer: num(form.offer), offer_unit: form.offer_unit, quantity: num(form.quantity), quantity_unit: form.quantity_unit,
      bag_kg: num(form.bag_kg), cash_need_days: num(form.cash), commission_pct: num(form.commission),
      rent: num(form.rent), rent_unit: form.rent_unit, rent_period: form.rent_period, rent_months: num(form.rent_months),
      loss_pct: num(form.loss), loss_basis: form.loss_basis, loss_months: num(form.loss_months),
      interest_pct: num(form.interest), interest_basis: form.interest_basis,
      store_place: form.store_place || null, move_cost: form.store_place === "warehouse" ? num(form.move_cost) : null,
      move_unit: form.move_unit,
    };
  };
  const ask = async () => {
    const body = { crop, ...inputs() };
    setAskErr(null);
    setAdv(null); // never leave an earlier answer on screen for new numbers
    setBusy(true);
    try {
      const r = await fetch("/api/storage/advice", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (r.ok) {
        setAdv(await r.json());
        requestAnimationFrame(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
      } else {
        const d = (await r.json().catch(() => ({}))).detail;
        setAskErr(t("storeInputError") + (lang === "en" && typeof d === "string" ? ` (${d})` : ""));
      }
    } catch {
      setAskErr(t("storeLoadError"));
    } finally {
      setBusy(false);
    }
  };

  const missing = new Set((adv?.missing_costs ?? []).map((m) => COST_FIELD[m]).filter(Boolean));
  const stateKey = useMemo(() => ({ HOLD: "storeHold", SELL_NOW: "storeSellNow", UNCERTAIN: "storeUncertain", NEEDS_COSTS: "storeNeedsCosts", RESEARCH_ONLY: "storeResearchOnly", WITHHELD: "storeWithheld" } as Record<string, StringKey>), []);
  const field = (k: keyof typeof form, label: string) => (
    <label className="block text-xs text-stone-700">
      {label}
      <input inputMode="decimal" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })}
        aria-invalid={missing.has(k as never) || undefined}
        className={`mt-1 block min-h-11 w-full rounded-xl border px-3 text-sm ${missing.has(k as never) ? "border-amber-600 ring-2 ring-turmeric-100" : "border-stone-300"}`} />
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
  const statuses = o ? o.windows.map((w) => o.slices[String(w.h)] === "enabled") : [];
  const mixed = statuses.some(Boolean) && statuses.some((s) => !s);
  const drivers = (o?.evidence?.drivers ?? []).map((d) => ({ d, text: driverText(d, t) })).filter((x) => x.text);
  const rates = Object.entries(o?.evidence?.base_rates ?? {}).filter(([, b]) => b.years > 0);

  return (
    <div className="space-y-4">
      <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
        <h2 className="text-lg font-semibold text-leaf-900">{t("storeTitle")}</h2>
        <p className="mt-1 text-sm text-stone-600">{t("storeSub")}</p>
        <label className="mt-3 block text-sm font-medium text-stone-700">
          {t("storeCrop")}
          <select value={crop} onChange={(e) => setCrop(e.target.value)} className="mt-1 block min-h-11 w-full rounded-xl border border-stone-300 px-3">
            {crops.map((c) => (<option key={c.key} value={c.key}>{cropName(c, lang)}</option>))}
          </select>
        </label>
        {stale > 0 && <p className="mt-2 text-[11px] text-stone-600">{t("storeStaleNote")}</p>}
        {loadErr && <p role="alert" className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t(loadErr)}</p>}
        {loading && <p className="mt-3 text-sm text-stone-600" aria-live="polite">{t("storeLoading")}</p>}
      </section>

      {o && !loading && (
        <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
          <p className="text-xs text-stone-600">{t("storeIndexNow")} · {dayOf(o.base_week, lang)}</p>
          <p className="text-2xl font-bold text-stone-900">{inr(o.base_price)}<span className="text-sm font-normal text-stone-600"> {t("perQuintalShort")}</span></p>
          {o.families && o.families.length > 0 && (
            <p className="mt-1 text-xs text-stone-600">{t("storeUses")}: {o.families.map((f) => t(FAM[f] ?? "famPrice")).join(" · ")}</p>
          )}
          <FanChart o={o} t={t} lang={lang} />
          {!mixed && statuses.length > 0 && (
            <p className={`mt-3 rounded-xl p-3 text-xs font-medium ${statuses[0] ? "bg-leaf-100 text-leaf-900" : "bg-stone-100 text-stone-800"}`}>
              {t(statuses[0] ? "storeAllEnabled" : "storeAllResearch")}
            </p>
          )}
          <div className="mt-3 grid grid-cols-[1fr_auto] gap-x-3 border-b border-stone-100 pb-1 text-[11px] font-medium text-stone-600">
            <span>{t("storeWindowHead")}</span><span className="text-right">{t("storeRangeHead")}</span>
          </div>
          <ul className="divide-y divide-stone-100">
            {o.windows.map((w) => (
              <li key={w.h} className="grid grid-cols-[1fr_auto] items-center gap-x-3 py-2 text-sm">
                <span>
                  <span className="block font-medium text-stone-900">{monthOf(w.window_start, lang)}</span>
                  <span className="block text-[11px] text-stone-600">{months(w.h, t)} {t("later")}</span>
                </span>
                <span className="text-right">
                  <span className="block font-semibold text-stone-900">{inr(w.p50)}</span>
                  <span className="block text-[11px] text-stone-600">{inr(w.p10)} – {inr(w.p90)}</span>
                  {mixed && (
                    <span className={`mt-0.5 inline-block rounded px-1.5 py-0.5 text-[11px] font-semibold ${o.slices[String(w.h)] === "enabled" ? "bg-leaf-100 text-leaf-900" : "bg-stone-100 text-stone-700"}`}>
                      {t(o.slices[String(w.h)] === "enabled" ? "storeEnabled" : "storeResearch")}
                    </span>
                  )}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[11px] text-stone-600">{t("storeIndexNote")}</p>
          <MarketOutlook key={crop} crop={crop} t={t} />
          <StorageSources events={o.policy_events ?? []} stocks={o.central_pool} lang={lang} t={t} />
        </section>
      )}

      {o && !loading && (
        <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
          <h3 className="font-semibold text-leaf-900">{t("storeAskTitle")}</h3>
          <p className="mt-1 text-xs text-stone-600">{t("storeCostsHelp")}</p>
          <div className="mt-2 grid grid-cols-2 items-end gap-2">
            {field("offer", t("storeOffer"))}
            {pick("offer_unit", UNITS, "storePerUnit")}
            <div className="col-span-2 -mt-1 rounded-lg bg-leaf-50 px-2.5 py-1.5 text-[11px] text-stone-700">
              {t("knownOffer")} {dayOf(o.base_week, lang)}: <b>{inr(o.base_price)} {t("perQuintalShort")}</b> · {t("knownOfferSrc")}
              <span className="mt-1 flex">
                <button type="button" onClick={() => setForm((f) => ({ ...f, offer: String(Math.round(o.base_price)), offer_unit: "quintal" }))}
                  className="min-h-9 rounded-lg bg-white px-2.5 text-[11px] font-semibold text-leaf-900 ring-1 ring-leaf-700">
                  {t("useThis")} {inr(o.base_price)}
                </button>
              </span>
            </div>
            {field("quantity", t("storeQuantity"))}
            {pick("quantity_unit", UNITS, "storeUnit")}
            {usesBag && field("bag_kg", t("storeBagKg"))}
            {usesBag && <span />}
            {field("rent", t("storeRent"))}
            {pick("rent_unit", UNITS, "storePerUnit")}
            {pick("rent_period", [["month", "perMonth"], ["year", "perYear"], ["one_time", "oneTime"]], "storeRentPeriod")}
            {form.rent_period === "one_time" ? field("rent_months", t("storeMonthsStored")) : <span />}
            <div className="col-span-2 -mt-1 text-[11px] text-stone-600">
              <p>{t(known.rent?.lookup === "cwc" ? "knownRentCwc" : "knownRentNone")}</p>
              {known.rent?.farmer_rebate_pct != null && (
                <p>{t("knownRebate")} {known.rent.farmer_rebate_pct}% ({known.rent.farmer_rebate_dated}).</p>
              )}
              <WarehouseRates key={`tariffs-${crop}`} crop={crop} t={t}
                onUse={(v) => setForm((f) => ({ ...f, rent: v.toFixed(2), rent_unit: "quintal", rent_period: "month" }))} />
            </div>
            {field("loss", t("storeLoss"))}
            {pick("loss_basis", [["per_month", "perMonth"], ["total", "lossTotal"]], "storeLossBasis")}
            {form.loss_basis === "total" && field("loss_months", t("storeMonthsStored"))}
            {form.loss_basis === "total" && <span />}
            <KnownHint h={known.loss} lang={lang} t={t} onUse={(v) => setForm((f) => ({ ...f, loss: String(v), loss_basis: "per_month" }))} />
            {field("interest", t("storeInterest"))}
            {pick("interest_basis", [["per_year", "perYear"], ["per_month", "perMonth"]], "storeInterestBasis")}
            <KnownHint h={known.interest} lang={lang} t={t} onUse={(v) => setForm((f) => ({ ...f, interest: String(v), interest_basis: "per_year" }))} />
            <p className="col-span-2 -mt-1 text-[11px] text-stone-600">{t("knownNoneLoan")}</p>
            {pick("store_place", [["", "storePlaceAsk"], ["home", "storePlaceHome"], ["warehouse", "storePlaceWarehouse"]], "storePlace")}
            {form.store_place === "warehouse" ? field("move_cost", t("storeMoveCost")) : <span />}
            {form.store_place === "warehouse" && pick("move_unit", UNITS, "storePerUnit")}
            {form.store_place === "warehouse" && <span />}
            {field("commission", t("storeCommission"))}
            {field("cash", t("storeCashDays"))}
            <KnownHint h={known.commission} lang={lang} t={t} />
          </div>
          <button onClick={ask} disabled={busy} className="mt-3 min-h-12 w-full rounded-2xl bg-leaf-900 font-semibold text-white disabled:opacity-70">
            {busy ? t("storeWorking") : t("storeAsk")}
          </button>
          {askErr && <p role="alert" className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{askErr}</p>}
          <StorageCase key={crop} crop={crop} t={t} lang={lang} inputs={inputs} />
          {adv && (
            <div ref={resultRef} className="mt-3 space-y-2 scroll-mt-4" aria-live="polite">
              <p className="rounded-2xl bg-leaf-50 p-4 text-base font-semibold text-leaf-900">{t(stateKey[adv.state] ?? "storeUncertain")}</p>
              {adv.missing_costs.length > 0 && (
                <p className="rounded-xl bg-turmeric-100 p-3 text-sm text-stone-900">
                  {t("storeMissing")}: {adv.missing_costs.map((m) => t(COST_NAME[m] ?? "costRent")).join(", ")}
                </p>
              )}
              <ul className="text-sm text-stone-700">
                {adv.windows.map((w) => (
                  <li key={w.h} className="py-1">
                    <b>{monthOf(w.window_start, lang)}</b>: {w.gain_p10 == null || w.gain_p50 == null ? t("storeNoGain") : <>{t("storeGainBad")} {inr(w.gain_p10)} · {t("storeGainTypical")} {inr(w.gain_p50)} {t("perQuintalShort")}</>}
                    {w.gain_p50_total != null && <> · {t("storeTotal")} {inr(w.gain_p10_total ?? 0)} … {inr(w.gain_p50_total)}</>}
                    {w.break_even_rent_p10 != null && <span className="block text-[11px] text-stone-600">{w.break_even_rent_p10 <= 0 ? t("storeNeverPays") : <>{t("storeBreakEven")} {inr(w.break_even_rent_p10)} {t("perQuintalShort")} /{t("perMonthShort")}</>}</span>}
                    {w.blocked.includes("beyond_paid_storage") && <span className="block text-[11px] text-amber-800">{t("storeBeyondPaid")}</span>}
                  </li>
                ))}
              </ul>
              <p className="text-[11px] text-stone-600">{t("storeExcludedSell")}</p>
              <p className="text-[11px] text-stone-600">{t("storePrototype")}</p>
            </div>
          )}
        </section>
      )}

      {o?.accuracy?.by_h && !loading && (
        <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
          <h3 className="font-semibold text-leaf-900">{t("accTitle")}</h3>
          <p className="mt-1 text-xs text-stone-600">{t("accNote")}</p>
          <div className="mt-2 grid grid-cols-3 gap-x-3 border-b border-stone-100 pb-1 text-[11px] font-medium text-stone-600">
            <span>{t("brPeriod")}</span><span>{t("accTypical")}</span><span className="text-right">{t("accRangeHeld")}</span>
          </div>
          <ul className="divide-y divide-stone-100 text-sm text-stone-800">
            {Object.entries(o.accuracy.by_h).map(([h, a]) => (
              <li key={h} className="grid grid-cols-3 gap-x-3 py-1.5">
                <span>{months(h, t)}</span>
                <span>±{a.typical_error_pct.toFixed(1)}%</span>
                <span className="text-right">{a.range_held_of_10}/10</span>
              </li>
            ))}
          </ul>
          {o.accuracy.past && o.accuracy.past.length > 2 && (
            <>
              <p className="mt-3 text-sm font-medium text-stone-800">{t("accPastTitle")} ({months(o.accuracy.past_h ?? 3, t)})</p>
              <PastChart past={o.accuracy.past} t={t} lang={lang} />
            </>
          )}
        </section>
      )}

      {o?.evidence && !loading && (
        <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
          <h3 className="font-semibold text-leaf-900">{t("storeWhy")}</h3>
          {o.evidence.explanation && (o.evidence.explanation[lang] ?? []).length > 0 && (
            <div className="mt-2 rounded-xl bg-leaf-50 p-3 text-sm text-stone-900">
              {(o.evidence.explanation[lang] ?? []).map((sentence, i) => (<p key={i} className={i ? "mt-1" : ""}>{sentence}</p>))}
              <p className="mt-1 text-[11px] text-stone-600">{t("explainLabel")}</p>
            </div>
          )}
          <ul className="mt-2 space-y-2 text-sm">
            {drivers.map(({ d, text }) => (
              <li key={d.family} className="rounded-xl bg-stone-50 p-3">{text}<span className="block text-[11px] text-stone-600">{t(SRC[d.family] ?? "srcPrice")}{d.weights_source ? ` · ${t("srcWeightsNote")}` : ""}</span></li>
            ))}
          </ul>
          {rates.length > 0 && (
            <div className="mt-3">
              <p className="text-sm font-medium text-stone-800">{t("storePastYears")}</p>
              <div className="mt-1 grid grid-cols-3 gap-x-3 border-b border-stone-100 pb-1 text-[11px] font-medium text-stone-600">
                <span>{t("brPeriod")}</span><span>{t("brHigher")}</span><span className="text-right">{t("brTypical")}</span>
              </div>
              <ul className="divide-y divide-stone-100 text-sm text-stone-800">
                {rates.map(([h, b]) => (
                  <li key={h} className="grid grid-cols-3 gap-x-3 py-1.5">
                    <span>{months(h, t)}</span>
                    <span>{b.years_up}/{b.years}</span>
                    <span className="text-right">{pct(b.median_change_pct, true, 1)}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-1 text-[11px] text-stone-600">
                {Math.min(...rates.map(([, b]) => b.first_year))}–{Math.max(...rates.map(([, b]) => b.last_year))}
              </p>
            </div>
          )}
          {o.evidence.analogs && (
            <div className="mt-3">
              <p className="text-sm font-medium text-stone-800">{t("storeAnalogs")}</p>
              {o.evidence.analogs.analogs.length > 0 ? (
                <ul className="mt-1 text-sm text-stone-700">
                  {o.evidence.analogs.analogs.map((a) => (
                    <li key={a.year}>{a.year}: {Object.entries(a.change_pct).map(([h, v]) => `${months(h, t)} ${pct(v, true, 1)}`).join(" · ")}</li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-sm text-stone-600">{t("storeNoAnalog")}</p>
              )}
            </div>
          )}
          <p className="mt-2 text-[11px] text-stone-600">{t("storeAssociation")}</p>
        </section>
      )}
      <StorageHelp t={t} lang={lang} />
    </div>
  );
}
