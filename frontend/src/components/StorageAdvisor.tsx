import { useEffect, useRef, useState } from "react";
import type { Lang, StringKey } from "../i18n/strings";
import type { T } from "../i18n/useLang";
import { MarketOutlook } from "./MarketOutlook";
import { StorageSources, type GrainStocks, type PolicyEvent } from "./StorageSources";
import { CallLink, StorageHelp, useContacts } from "./Phones";

// Store or sell (D88), two plain steps:
//  1. "Will the price go up?"  GET /storage/plain: a headline and three points built by code from the weekly
//     release (season, what is different now, so what we expect), the measured accuracy, and "guide only" when the
//     forecast has not passed its pre-registered test, with the price chart under the headline. The month table,
//     past accuracy, policy news and markets sit in Details.
//  2. "Is storing worth it for me?"  POST /storage/plan: four answers (how much, where, whose money, when cash is
//     needed). Rent and interest come from sourced figures; a cost we cannot source is named, never guessed.
// Every number on screen comes from the API.

type Window = { h: number; window_start: string; window_end: string; days_to_window: number; p10: number; p25: number; p50: number; p75: number; p90: number };
type Outlook = {
  crop: string; kn: string; issued_at: string; base_week: string; base_price: number; windows: Window[];
  slices: Record<string, string>; history: { week: string; price: number }[]; msp?: { crop_year: string; price: number } | null;
  evidence?: { base_rates?: Record<string, { years: number; years_up: number; median_change_pct: number; first_year: number; last_year: number }> };
  policy_events?: PolicyEvent[];
  central_pool?: GrainStocks | null;
  accuracy?: {
    by_h?: Record<string, { n: number; typical_error_pct: number; range_held_of_10: number; first_year: number; last_year: number }>;
    past_h?: number;
    past?: { date: string; forecast: number; low: number; high: number; actual: number }[];
  };
};
type Money = "own" | "kcc_on_time" | "kcc" | "nwr";
type Place = "home" | "cwc" | "private";
type Cash = "month" | "three" | "six";
type Plain = {
  crop: string; h: number; month: string; headline: string; points: string[]; trust: string | null; research_note: string | null;
  guard_notes: string[]; base_week: string; base_price: number; cwc_commodity: string | null;
  money: Record<Money, { pct_per_year: number | null; source: string | null; year: string | null; max_months: number | null }>;
};
type PlanMonth = {
  h: number; month_en: string; month_kn: string; blocked: string[]; research: boolean; withheld: boolean;
  stored_total_typical: number; stored_total_bad: number; gain_total_typical: number; gain_total_bad: number;
  break_even_rent: number; interest_total: number;
};
type Plan = {
  crop: string; quantity_q: number; price_per_q: number; price_source: "offer" | "karnataka_index"; base_week: string;
  sell_now_total: number; months: PlanMonth[]; main_h: number | null;
  verdict: "pays_even_bad" | "pays_typical" | "does_not_pay" | "withheld" | "cash_sooner" | "cannot_store";
  excluded: string[];
  used: {
    rent?: { inr_per_quintal_month: number; warehouse?: string; source: string | null; valid_through?: string };
    interest: { pct_per_year: number; source: string | null; choice: Money };
    loss?: { pct_per_month: number; source: string | null };
  };
  interest_pct_per_year: number;
};
type Rate = { warehouse: string; inr_per_quintal_month: number; inr_per_bag_month: number; source: string; valid_through: string };
type Crop = { key: string; kn: string; available: boolean };
type Answers = {
  qty: string; unit: "quintal" | "kg" | "bag"; bagKg: string; place: Place | ""; warehouse: string; rent: string;
  rentUnit: "quintal" | "bag"; trip: string; money: Money | ""; cash: Cash | ""; loss: string; offer: string;
};
type Saved = { saved_at: string; crop: string; answers: Answers; sell_now_total: number; month_en: string | null; month_kn: string | null; typical: number | null; bad: number | null };

const EMPTY: Answers = { qty: "", unit: "quintal", bagKg: "", place: "", warehouse: "", rent: "", rentUnit: "quintal", trip: "", money: "", cash: "", loss: "", offer: "" };
const MAIN = ["paddy", "ragi", "maize", "tur", "groundnut", "onion", "potato"];
const MONEY: [Money, StringKey][] = [["own", "moneyOwn"], ["kcc_on_time", "moneyKccOnTime"], ["kcc", "moneyKcc"], ["nwr", "moneyNwr"]];
const CASH: [Cash, StringKey, number][] = [["month", "cashMonth", 1], ["three", "cashThree", 3], ["six", "cashSix", 6]];
const PLACES: [Place, StringKey, StringKey][] = [["home", "placeHome", "placeHomeSub"], ["cwc", "placeCwc", "placeCwcSub"], ["private", "placePrivate", "placePrivateSub"]];
const VERDICT: Record<Plan["verdict"], StringKey> = {
  pays_even_bad: "verdictPaysEvenBad", pays_typical: "verdictPaysTypical", does_not_pay: "verdictNoPay",
  withheld: "verdictWithheld", cash_sooner: "verdictCash", cannot_store: "verdictCannot",
};
const EXCL: Record<string, StringKey> = { trip: "exclTrip", loss: "exclLoss", sale_costs: "exclSale" };
const CWC_KN: Record<string, string> = { Tumkur: "ತುಮಕೂರು", Davangere: "ದಾವಣಗೆರೆ", Hubli: "ಹುಬ್ಬಳ್ಳಿ", Belgaum: "ಬೆಳಗಾವಿ", "BNG-I/APMC/Yeshwanthpur": "ಬೆಂಗಳೂರು (ಯಶವಂತಪುರ)" };
const SAVE_KEY = "maaru.storePlan";

const inr = (v: number) => `${v < 0 ? "−" : ""}₹${Math.abs(Math.round(v)).toLocaleString("en-IN")}`;
const inr2 = (v: number) => `₹${v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const pct = (v: number, signed = true, digits = 0) => `${signed && v > 0 ? "+" : ""}${v.toFixed(digits)}%`;
const fill = (s: string, v: Record<string, string>) => s.replace(/\{(\w+)\}/g, (_, k) => v[k] ?? "");
const num = (s: string) => (s.trim() === "" || !Number.isFinite(Number(s)) ? null : Number(s));
const DAY = 86_400_000;
const locale = (lang: Lang) => (lang === "kn" ? "kn-IN" : "en-IN");
// A sale window spans four weeks across a month boundary: name it by the month of its middle.
const monthOf = (startIso: string, lang: Lang) =>
  new Intl.DateTimeFormat(locale(lang), { month: "long", year: "numeric" }).format(new Date(new Date(startIso).getTime() + 14 * DAY));
const dayOf = (iso: string, lang: Lang) => new Intl.DateTimeFormat(locale(lang), { day: "numeric", month: lang === "kn" ? "long" : "short" }).format(new Date(iso));
const shortMonth = (ms: number, lang: Lang) => new Intl.DateTimeFormat(locale(lang), { month: "short", year: "numeric" }).format(new Date(ms));
const cropName = (c: { key: string; kn: string }, lang: Lang) =>
  lang === "kn" ? c.kn : c.key.replaceAll("_", " ").replace(/^./, (s) => s.toUpperCase());
const months = (h: number | string, t: T) => `+${h} ${Number(h) === 1 ? t("perMonthShort") : t("monthsShort")}`;
// A plan saved on this phone, only if it has every field the card shows (an old or damaged entry is ignored).
const readSaved = (): Saved | null => {
  try {
    const s = JSON.parse(localStorage.getItem(SAVE_KEY) ?? "null");
    const ok = s && typeof s === "object" && typeof s.crop === "string" && typeof s.saved_at === "string"
      && Number.isFinite(s.sell_now_total) && s.answers && typeof s.answers === "object";
    return ok ? (s as Saved) : null;
  } catch {
    return null;
  }
};
const chip = (on: boolean) =>
  `min-h-11 rounded-full px-4 py-2 text-sm font-medium leading-snug ring-1 ${on ? "bg-leaf-900 text-white ring-leaf-900" : "bg-white text-stone-800 ring-stone-300"}`;
const choice = (on: boolean) =>
  `flex min-h-12 w-full flex-col items-start justify-center rounded-2xl px-4 py-2 text-left ring-1 disabled:opacity-50 ${on ? "bg-leaf-50 ring-2 ring-leaf-700" : "bg-white ring-stone-300"}`;
const field = "mt-1 block min-h-12 w-full rounded-xl border border-stone-300 bg-cream px-3 text-base";

// Price history, today and the forecast range (Karnataka index, ₹/quintal). Axis labels sit in their own
// margins and the support price is named in the legend, so no label ever lies on a line.
function axis(lo: number, hi: number) {
  const step = Math.max(100, Math.round((hi - lo) / 3 / 100) * 100);
  const ticks: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) ticks.push(v);
  return ticks;
}

function FanChart({ o, t, lang }: { o: Outlook; t: T; lang: Lang }) {
  const W = 340, H = 210, PL = 50, PR = 10, PB = 26, TOP = 22;
  const hist = o.history.slice(-104);
  const pts = [...hist.map((d) => ({ x: new Date(d.week).getTime(), lo: d.price, hi: d.price })),
    ...o.windows.map((w) => ({ x: new Date(w.window_start).getTime(), lo: w.p10, hi: w.p90 }))];
  const xs = pts.map((p) => p.x), ys = pts.flatMap((p) => [p.lo, p.hi]).concat(o.msp ? [o.msp.price] : []);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys) * 0.95, Math.max(...ys) * 1.03];
  const X = (x: number) => PL + ((x - x0) / (x1 - x0 || 1)) * (W - PL - PR);
  const Y = (y: number) => H - PB - ((y - y0) / (y1 - y0 || 1)) * (H - PB - TOP);
  // Weeks with no Karnataka index are left as gaps: the line never bridges missing data.
  const line = hist.map((d, i) => {
    const x = new Date(d.week).getTime();
    const gap = i === 0 || x - new Date(hist[i - 1].week).getTime() > 14 * DAY;
    return `${gap ? "M" : "L"}${X(x)},${Y(d.price)}`;
  }).join(" ");
  const last = hist[hist.length - 1];
  const lastX = last ? X(new Date(last.week).getTime()) : PL;
  const band = (lo: keyof Window, hi: keyof Window) => {
    const top = o.windows.map((w) => `${X(new Date(w.window_start).getTime())},${Y(w[hi] as number)}`);
    const bot = [...o.windows].reverse().map((w) => `${X(new Date(w.window_start).getTime())},${Y(w[lo] as number)}`);
    const start = last ? `${lastX},${Y(last.price)}` : "";
    return `M${start} L${top.join(" L")} L${bot.join(" L")} Z`;
  };
  const label = "fill-stone-600 text-[13px]";
  return (
    <figure className="mt-3">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={t("chartLabel")}>
        {axis(y0, y1).map((v) => (
          <g key={v}>
            <line x1={PL} x2={W - PR} y1={Y(v)} y2={Y(v)} className="stroke-stone-200" />
            <text x={PL - 6} y={Y(v) + 4} textAnchor="end" className={label}>{inr(v)}</text>
          </g>
        ))}
        <path d={band("p10", "p90")} className="fill-leaf-100" />
        <path d={band("p25", "p75")} className="fill-leaf-200" />
        {o.msp && <line x1={PL} x2={W - PR} y1={Y(o.msp.price)} y2={Y(o.msp.price)} className="stroke-amber-600" strokeWidth={1.5} strokeDasharray="2 3" />}
        <path d={line} className="fill-none stroke-stone-700" strokeWidth={1.75} />
        <path d={`M${lastX},${last ? Y(last.price) : 0} ${o.windows.map((w) => `L${X(new Date(w.window_start).getTime())},${Y(w.p50)}`).join(" ")}`}
          className="fill-none stroke-leaf-700" strokeWidth={2.25} strokeDasharray="5 3" />
        <line x1={lastX} x2={lastX} y1={TOP - 2} y2={H - PB} className="stroke-stone-400" strokeDasharray="1 3" />
        <text x={lastX} y={TOP - 7} textAnchor="middle" className="fill-stone-800 text-[13px] font-semibold">{t("chartToday")}</text>
        <text x={PL} y={H - 6} className={label}>{shortMonth(x0, lang)}</text>
        <text x={W - PR} y={H - 6} textAnchor="end" className={label}>{shortMonth(x1, lang)}</text>
      </svg>
      <figcaption className="mt-1 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-stone-700">
        <span className="inline-flex items-center gap-1.5"><span className="inline-block h-0.5 w-5 bg-stone-700" />{t("chartHistory")}</span>
        <span className="inline-flex items-center gap-1.5"><span className="inline-block w-5 border-t-2 border-dashed border-leaf-700" />{t("chartMiddle")}</span>
        <span className="inline-flex items-center gap-1.5"><span className="inline-block h-3 w-5 rounded-sm bg-leaf-100 ring-1 ring-leaf-200" />{t("chartRange")}</span>
        {o.msp && <span className="inline-flex items-center gap-1.5"><span className="inline-block w-5 border-t-2 border-dotted border-amber-600" />{t("chartMsp")} {inr(o.msp.price)}</span>}
      </figcaption>
    </figure>
  );
}

// Past forecasts vs what happened (walk-forward, development period): same visual language as FanChart.
function PastChart({ past, t, lang }: { past: { date: string; forecast: number; low: number; high: number; actual: number }[]; t: T; lang: Lang }) {
  const W = 340, H = 180, PL = 50, PR = 10, PB = 26, TOP = 10;
  const xs = past.map((d) => new Date(d.date).getTime());
  const ys = past.flatMap((d) => [d.low, d.high, d.actual]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys) * 0.97, Math.max(...ys) * 1.03];
  const X = (x: number) => PL + ((x - x0) / (x1 - x0 || 1)) * (W - PL - PR);
  const Y = (y: number) => H - PB - ((y - y0) / (y1 - y0 || 1)) * (H - PB - TOP);
  const band = `M${past.map((d) => `${X(new Date(d.date).getTime())},${Y(d.high)}`).join(" L")} L${[...past].reverse().map((d) => `${X(new Date(d.date).getTime())},${Y(d.low)}`).join(" L")} Z`;
  const line = (k: "forecast" | "actual") => past.map((d, i) => `${i ? "L" : "M"}${X(new Date(d.date).getTime())},${Y(d[k])}`).join(" ");
  const label = "fill-stone-600 text-[13px]";
  return (
    <figure className="mt-2">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={t("accChartLabel")}>
        {axis(y0, y1).map((v) => (
          <g key={v}>
            <line x1={PL} x2={W - PR} y1={Y(v)} y2={Y(v)} className="stroke-stone-200" />
            <text x={PL - 6} y={Y(v) + 4} textAnchor="end" className={label}>{inr(v)}</text>
          </g>
        ))}
        <path d={band} className="fill-leaf-100" />
        <path d={line("forecast")} className="fill-none stroke-leaf-700" strokeWidth={2} strokeDasharray="5 3" />
        <path d={line("actual")} className="fill-none stroke-stone-800" strokeWidth={1.75} />
        <text x={PL} y={H - 6} className={label}>{shortMonth(x0, lang)}</text>
        <text x={W - PR} y={H - 6} textAnchor="end" className={label}>{shortMonth(x1, lang)}</text>
      </svg>
      <figcaption className="mt-1 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-stone-700">
        <span className="inline-flex items-center gap-1.5"><span className="inline-block h-0.5 w-5 bg-stone-800" />{t("accActual")}</span>
        <span className="inline-flex items-center gap-1.5"><span className="inline-block w-5 border-t-2 border-dashed border-leaf-700" />{t("accForecast")}</span>
        <span className="inline-flex items-center gap-1.5"><span className="inline-block h-3 w-5 rounded-sm bg-leaf-100 ring-1 ring-leaf-200" />{t("chartRange")}</span>
      </figcaption>
    </figure>
  );
}

// Behind "Details": the month-by-month range, past accuracy, past years, other markets and government news.
function StoreDetails({ o, crop, t, lang }: { o: Outlook; crop: string; t: T; lang: Lang }) {
  const rates = Object.entries(o.evidence?.base_rates ?? {}).filter(([, b]) => b.years > 0);
  return (
    <div className="mt-2 space-y-4">
      <div>
        <div className="grid grid-cols-[1fr_auto] gap-x-3 border-b border-stone-100 pb-1 text-[11px] font-medium text-stone-600">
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
              </span>
            </li>
          ))}
        </ul>
        <p className="mt-1 text-[11px] text-stone-600">{t("storeIndexNote")}</p>
      </div>
      {o.accuracy?.by_h && (
        <div>
          <p className="text-sm font-medium text-stone-800">{t("accTitle")}</p>
          <p className="text-[11px] text-stone-600">{t("accNote")}</p>
          <div className="mt-1 grid grid-cols-3 gap-x-3 border-b border-stone-100 pb-1 text-[11px] font-medium text-stone-600">
            <span>{t("brPeriod")}</span><span>{t("accTypical")}</span><span className="text-right">{t("accRangeHeld")}</span>
          </div>
          <ul className="divide-y divide-stone-100 text-sm text-stone-800">
            {Object.entries(o.accuracy.by_h).map(([h, a]) => (
              <li key={h} className="grid grid-cols-3 gap-x-3 py-1.5">
                <span>{months(h, t)}</span><span>±{a.typical_error_pct.toFixed(1)}%</span><span className="text-right">{a.range_held_of_10}/10</span>
              </li>
            ))}
          </ul>
          {o.accuracy.past && o.accuracy.past.length > 2 && (
            <>
              <p className="mt-2 text-sm font-medium text-stone-800">{t("accPastTitle")} ({months(o.accuracy.past_h ?? 3, t)})</p>
              <PastChart past={o.accuracy.past} t={t} lang={lang} />
            </>
          )}
        </div>
      )}
      {rates.length > 0 && (
        <div>
          <p className="text-sm font-medium text-stone-800">{t("storePastYears")}</p>
          <div className="mt-1 grid grid-cols-3 gap-x-3 border-b border-stone-100 pb-1 text-[11px] font-medium text-stone-600">
            <span>{t("brPeriod")}</span><span>{t("brHigher")}</span><span className="text-right">{t("brTypical")}</span>
          </div>
          <ul className="divide-y divide-stone-100 text-sm text-stone-800">
            {rates.map(([h, b]) => (
              <li key={h} className="grid grid-cols-3 gap-x-3 py-1.5">
                <span>{months(h, t)}</span><span>{b.years_up}/{b.years}</span><span className="text-right">{pct(b.median_change_pct, true, 1)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-1 text-[11px] text-stone-600">
            {Math.min(...rates.map(([, b]) => b.first_year))}–{Math.max(...rates.map(([, b]) => b.last_year))} · {t("storeAssociation")}
          </p>
        </div>
      )}
      <MarketOutlook key={crop} crop={crop} t={t} />
      <StorageSources events={o.policy_events ?? []} stocks={o.central_pool} lang={lang} t={t} />
    </div>
  );
}

function Amount({ value, word, lang }: { value: number; word: string; lang: Lang }) {
  const w = <span className="text-sm font-normal text-stone-600">{word}</span>;
  return <p className="text-2xl font-bold text-ink">{lang === "kn" ? <>{w} {inr(value)}</> : <>{inr(value)} {w}</>}</p>;
}

function Step({ n, title }: { n: string; title: string }) {
  return (
    <h2 className="flex items-center gap-2 text-lg font-semibold text-leaf-900">
      <span aria-hidden className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-leaf-900 text-sm text-white">{n}</span>
      {title}
    </h2>
  );
}

export function StorageAdvisor({ t, lang }: { t: T; lang: Lang }) {
  const [crops, setCrops] = useState<Crop[]>([]);
  const [crop, setCrop] = useState("");
  const [plain, setPlain] = useState<Plain | null>(null);
  const [o, setO] = useState<Outlook | null>(null);
  const [loadErr, setLoadErr] = useState<StringKey | null>(null);
  const [loading, setLoading] = useState(false);
  const [a, setA] = useState<Answers>(EMPTY);
  const [rates, setRates] = useState<Rate[] | null>(null);
  const [ratesErr, setRatesErr] = useState(false);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [saved, setSaved] = useState<Saved | null>(readSaved);
  const [justSaved, setJustSaved] = useState(false);
  const [reopened, setReopened] = useState(false);
  const resultRef = useRef<HTMLDivElement>(null);
  const step2 = useRef<HTMLElement>(null);
  const contacts = useContacts();
  const kcc = contacts?.helplines.find((h) => h.id === "kisan_call_centre");

  const set = (patch: Partial<Answers>) => {
    setA((prev) => ({ ...prev, ...patch }));
    setPlan(null); // never leave an earlier answer on screen for new inputs
    setErr(null);
    setJustSaved(false);
  };

  useEffect(() => {
    const req = new AbortController();
    fetch("/api/storage/crops", { signal: req.signal }).then((r) => {
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    }).then((d) => {
      if (req.signal.aborted) return;
      const list: Crop[] = (d.crops ?? []).filter((c: Crop) => c.available);
      setCrops(list);
      if (list.length) setCrop((cur) => cur || (list.find((c) => c.key === MAIN[0]) ?? list[0]).key);
      else setLoadErr("storeNoRelease");
    }).catch(() => { if (!req.signal.aborted) setLoadErr("storeLoadError"); });
    return () => req.abort();
  }, []);

  useEffect(() => { // the plain reasoning is phrased per language; the full outlook (Details) only per crop
    if (!crop) return;
    const req = new AbortController();
    setLoading(true);
    setLoadErr(null);
    fetch(`/api/storage/plain?${new URLSearchParams({ crop, lang })}`, { signal: req.signal }).then(async (r) => {
      if (!r.ok) throw new Error(String(r.status));
      const p = await r.json();
      if (!req.signal.aborted) setPlain(p);
    }).catch(() => {
      if (!req.signal.aborted) { setPlain(null); setLoadErr("storeLoadError"); }
    }).finally(() => { if (!req.signal.aborted) setLoading(false); });
    return () => req.abort();
  }, [crop, lang]);

  useEffect(() => {
    if (!crop) return;
    const req = new AbortController();
    setO(null);
    fetch(`/api/storage/outlook?crop=${encodeURIComponent(crop)}`, { signal: req.signal })
      .then((r) => (r.ok ? r.json() : null)).then((d) => { if (!req.signal.aborted) setO(d); }).catch(() => undefined);
    return () => req.abort();
  }, [crop]);

  // Government warehouse: published CWC rent for this crop and bag weight, for each Karnataka warehouse
  const cwc = plain?.cwc_commodity ?? null;
  const bagKg = num(a.bagKg);
  useEffect(() => {
    setRates(null);
    setRatesErr(false);
    if (a.place !== "cwc" || !cwc || !bagKg || bagKg <= 0) return;
    const req = new AbortController();
    const timer = setTimeout(() => {
      fetch(`/api/storage/tariffs?${new URLSearchParams({ crop: cwc, bag_kg: String(bagKg) })}`, { signal: req.signal })
        .then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
        .then((d: Rate[]) => { if (!req.signal.aborted) setRates(d); })
        .catch(() => { if (!req.signal.aborted) setRatesErr(true); });
    }, 350);
    return () => { clearTimeout(timer); req.abort(); };
  }, [a.place, cwc, bagKg]);

  const pickCrop = (k: string) => {
    if (k === crop) return;
    setCrop(k);
    set({ warehouse: "", place: a.place === "cwc" ? "" : a.place });
  };

  const qty = num(a.qty);
  const needsBag = a.unit === "bag" || a.place === "cwc" || (a.place === "private" && a.rentUnit === "bag");
  const missing: StringKey | null =
    !qty || qty <= 0 ? "storeNeedQty"
    : needsBag && (!bagKg || bagKg <= 0) ? "storeNeedBag"
    : !a.place ? "storeNeedPlace"
    : a.place === "cwc" && !a.warehouse ? "storeNeedWarehouse"
    : a.place === "private" && (num(a.rent) == null || num(a.rent)! < 0) ? "storeNeedRent"
    : !a.money ? "storeNeedMoney"
    : !a.cash ? "storeNeedCash"
    : null;

  const run = async () => {
    if (missing || !a.place || !a.money || !a.cash) return;
    const body = {
      crop, quantity: qty, unit: a.unit, bag_kg: needsBag ? bagKg : null, place: a.place,
      warehouse: a.place === "cwc" ? a.warehouse : null, rent: a.place === "private" ? num(a.rent) : null, rent_unit: a.rentUnit,
      trip: a.place === "home" ? null : num(a.trip), money: a.money, cash: a.cash, loss_pct: num(a.loss), offer: num(a.offer),
    };
    setBusy(true);
    setErr(null);
    setPlan(null);
    setReopened(false);
    try {
      const r = await fetch("/api/storage/plan", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (r.ok) {
        setPlan(await r.json());
        requestAnimationFrame(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
      } else {
        const d = (await r.json().catch(() => ({}))).detail;
        setErr(t("storeInputError") + (lang === "en" && typeof d === "string" ? ` (${d})` : ""));
      }
    } catch {
      setErr(t("storeLoadError"));
    } finally {
      setBusy(false);
    }
  };

  const main = plan?.months.find((m) => m.h === plan.main_h) ?? null;
  const monthName = (m: PlanMonth) => (lang === "kn" ? m.month_kn : m.month_en);
  const STORAGE_LIMIT = ["not_storable_now", "beyond_safe_storage"];
  const limited = plan?.months.some((m) => m.blocked.some((b) => STORAGE_LIMIT.includes(b)));
  const safeUntil = limited
    ? [...(plan?.months ?? [])].filter((m) => !m.blocked.some((b) => STORAGE_LIMIT.includes(b))).sort((x, y) => y.h - x.h)[0] ?? null
    : null;
  const save = () => {
    if (!plan) return;
    const s: Saved = {
      saved_at: new Date().toISOString().slice(0, 10), crop, answers: a, sell_now_total: plan.sell_now_total,
      month_en: main?.month_en ?? null, month_kn: main?.month_kn ?? null, typical: main?.stored_total_typical ?? null, bad: main?.stored_total_bad ?? null,
    };
    localStorage.setItem(SAVE_KEY, JSON.stringify(s));
    setSaved(s);
    setJustSaved(true);
  };
  const openSaved = () => {
    if (!saved) return;
    setCrop(saved.crop);
    setA({ ...EMPTY, ...saved.answers });
    setPlan(null);
    setReopened(true);
    requestAnimationFrame(() => step2.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
  };
  const savedCrop = saved && crops.find((c) => c.key === saved.crop);
  const moneyRate = (m: Money) => plain?.money[m]?.pct_per_year;
  const more = crops.filter((c) => !MAIN.includes(c.key));
  const mainCrops = MAIN.map((k) => crops.find((c) => c.key === k)).filter((c): c is Crop => Boolean(c));

  return (
    <div className="space-y-4">
      {saved && (
        <section className="rounded-3xl bg-turmeric-100/60 p-4 ring-1 ring-turmeric-100">
          <p className="text-sm font-semibold text-stone-900">{t("savedPlan")} · {dayOf(saved.saved_at, lang)}</p>
          <p className="mt-1 text-sm text-stone-800">
            {savedCrop ? cropName(savedCrop, lang) : saved.crop} · {t("ansSellNow")} {inr(saved.sell_now_total)}
            {saved.typical != null && <> · {fill(t("ansStoreUntil"), { month: (lang === "kn" ? saved.month_kn : saved.month_en) ?? "" })} {inr(saved.typical)} ({t("ansBadShort")} {inr(saved.bad ?? 0)})</>}
          </p>
          <div className="mt-2 flex gap-2">
            <button type="button" onClick={openSaved} className="min-h-11 rounded-xl bg-white px-4 text-sm font-semibold text-leaf-900 ring-1 ring-leaf-700">{t("savedOpen")}</button>
            <button type="button" onClick={() => { localStorage.removeItem(SAVE_KEY); setSaved(null); }} className="min-h-11 rounded-xl px-4 text-sm text-stone-700 ring-1 ring-stone-300">{t("savedRemove")}</button>
          </div>
        </section>
      )}

      <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
        <Step n="1" title={t("storeStep1")} />
        <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label={t("storeCrop")}>
          {mainCrops.map((c) => (
            <button key={c.key} type="button" onClick={() => pickCrop(c.key)} aria-pressed={crop === c.key} className={chip(crop === c.key)}>
              {cropName(c, lang)}
            </button>
          ))}
        </div>
        {more.length > 0 && (
          <label className="mt-2 block text-sm text-stone-700">
            {t("moreCrops")}
            <select value={MAIN.includes(crop) ? "" : crop} onChange={(e) => e.target.value && pickCrop(e.target.value)}
              className={`mt-1 block min-h-12 w-full rounded-xl border px-3 text-base ${MAIN.includes(crop) ? "border-stone-300 bg-cream" : "border-leaf-700 bg-white font-semibold"}`}>
              <option value="">{t("moreCropsPick")}</option>
              {more.map((c) => <option key={c.key} value={c.key}>{cropName(c, lang)}</option>)}
            </select>
          </label>
        )}
        {loadErr && <p role="alert" className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t(loadErr)}</p>}
        {loading && !plain && <p className="mt-3 text-sm text-stone-600" aria-live="polite">{t("storeLoading")}</p>}
        {plain && (
          <div className={`mt-4 ${loading ? "opacity-60" : ""}`} aria-live="polite">
            <p className="text-lg font-semibold leading-snug text-ink">{plain.headline}</p>
            {o && o.crop === crop && <FanChart o={o} t={t} lang={lang} />}
            {plain.guard_notes.map((g) => <p key={g} className="mt-2 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{g}</p>)}
            <p className="mt-3 text-sm font-semibold text-leaf-900">{t("storeWhyTitle")}</p>
            <ol className="mt-1 space-y-2">
              {plain.points.map((p, i) => (
                <li key={i} className={`flex gap-2 rounded-xl p-3 text-sm ${i === plain.points.length - 1 ? "bg-leaf-50 font-medium text-leaf-900" : "bg-stone-50 text-stone-900"}`}>
                  <span aria-hidden className="font-semibold text-leaf-700">{i + 1}.</span><span>{p}</span>
                </li>
              ))}
            </ol>
            {plain.trust && <p className="mt-2 text-xs text-stone-700">{plain.trust}</p>}
            {plain.research_note && (
              <p className="mt-2 rounded-xl bg-stone-100 p-3 text-xs text-stone-800">
                <span className="mr-1 rounded bg-white px-1.5 py-0.5 font-semibold">{t("storeGuideOnly")}</span>{plain.research_note}
              </p>
            )}
            {o && (
              <details className="mt-3 rounded-xl ring-1 ring-stone-200">
                <summary className="flex min-h-11 cursor-pointer items-center px-3 py-2 leading-snug text-sm font-semibold text-leaf-900">{t("storeDetails")}</summary>
                <div className="px-3 pb-3"><StoreDetails o={o} crop={crop} t={t} lang={lang} /></div>
              </details>
            )}
          </div>
        )}
      </section>

      {plain && (
        <section ref={step2} className="scroll-mt-4 rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
          <Step n="2" title={t("storeStep2")} />
          <p className="mt-1 text-sm text-stone-600">{t("storeStep2Sub")}</p>

          <p className="mt-4 text-sm font-semibold text-stone-900">{t("storeQ1")}</p>
          <div className="grid grid-cols-[1fr_auto] items-end gap-2">
            <input inputMode="decimal" value={a.qty} onChange={(e) => set({ qty: e.target.value })} aria-label={t("storeQ1")} className={field} />
            <select value={a.unit} onChange={(e) => set({ unit: e.target.value as Answers["unit"] })} aria-label={t("storeUnit")}
              className="min-h-12 rounded-xl border border-stone-300 bg-cream px-2 text-base">
              <option value="quintal">{t("unitQuintal")}</option><option value="bag">{t("unitBag")}</option><option value="kg">{t("unitKg")}</option>
            </select>
          </div>
          {needsBag && (
            <label className="mt-2 block text-sm text-stone-700">
              {t("storeBagKg")}
              <input inputMode="decimal" value={a.bagKg} onChange={(e) => set({ bagKg: e.target.value })} className={field} />
            </label>
          )}

          <p className="mt-4 text-sm font-semibold text-stone-900">{t("storeQ2")}</p>
          <div className="mt-1 space-y-2" role="group" aria-label={t("storeQ2")}>
            {PLACES.filter(([p]) => p !== "cwc" || cwc).map(([p, label, sub]) => (
              <button key={p} type="button" aria-pressed={a.place === p} className={choice(a.place === p)}
                onClick={() => set({ place: p, money: p === "home" && a.money === "nwr" ? "" : a.money })}>
                <span className="text-base font-semibold text-stone-900">{t(label)}</span>
                <span className="text-xs text-stone-600">{t(sub)}</span>
              </button>
            ))}
          </div>
          {!cwc && <p className="mt-1 text-[11px] text-stone-600">{t("placeNoCwc")}</p>}
          {a.place === "cwc" && cwc && (
            <div className="mt-2 rounded-xl bg-leaf-50 p-3 text-sm">
              {crop === "paddy" && <p className="text-xs text-stone-700">{t("cwcPaddy")}</p>}
              {!bagKg ? <p className="text-xs text-stone-700">{t("cwcNeedBag")}</p> : null}
              {ratesErr && <p role="alert" className="text-xs text-amber-900">{t("cwcUnavailable")}</p>}
              {rates && (
                <>
                  <p className="text-xs font-semibold text-stone-800">{t("cwcPickWarehouse")} ({t("cwcRentLine")})</p>
                  <div className="mt-1 space-y-1.5" role="group" aria-label={t("cwcPickWarehouse")}>
                    {rates.map((r) => (
                      <button key={r.warehouse} type="button" aria-pressed={a.warehouse === r.warehouse} onClick={() => set({ warehouse: r.warehouse })}
                        className={`flex min-h-11 w-full items-center justify-between gap-3 rounded-xl px-3 py-2 text-left ring-1 ${a.warehouse === r.warehouse ? "bg-white ring-2 ring-leaf-700" : "bg-white ring-stone-300"}`}>
                        <span className="min-w-0 font-medium leading-snug">{lang === "kn" ? CWC_KN[r.warehouse] ?? r.warehouse : r.warehouse}</span>
                        <span className="shrink-0 text-sm font-semibold text-stone-900">{inr2(r.inr_per_quintal_month)}</span>
                      </button>
                    ))}
                  </div>
                  <p className="mt-1 text-[11px] text-stone-600">
                    {t("cwcBasis")} <a className="underline" href={rates[0].source} target="_blank" rel="noreferrer">{t("phoneSource")}</a> · {t("cwcSchedule")} {rates[0].valid_through}
                  </p>
                </>
              )}
            </div>
          )}
          {a.place === "private" && (
            <div className="mt-2 grid grid-cols-[1fr_auto] items-end gap-2">
              <label className="block text-sm text-stone-700">
                {t("privateRent")}
                <input inputMode="decimal" value={a.rent} onChange={(e) => set({ rent: e.target.value })} className={field} />
              </label>
              <select value={a.rentUnit} onChange={(e) => set({ rentUnit: e.target.value as Answers["rentUnit"] })} aria-label={t("storePerUnit")}
                className="min-h-12 rounded-xl border border-stone-300 bg-cream px-2 text-base">
                <option value="quintal">{t("perQuintalShort")}</option><option value="bag">{t("rentPerBag")}</option>
              </select>
            </div>
          )}
          {(a.place === "cwc" || a.place === "private") && (
            <label className="mt-2 block text-sm text-stone-700">
              {t("storeTripOpt")}
              <input inputMode="decimal" value={a.trip} onChange={(e) => set({ trip: e.target.value })} className={field} />
            </label>
          )}

          <p className="mt-4 text-sm font-semibold text-stone-900">{t("storeQ3")}</p>
          <div className="mt-1 space-y-2" role="group" aria-label={t("storeQ3")}>
            {MONEY.map(([m, label]) => {
              const rate = moneyRate(m);
              const off = m === "nwr" && a.place === "home";
              return (
                <button key={m} type="button" aria-pressed={a.money === m} disabled={off || rate == null} onClick={() => set({ money: m })} className={choice(a.money === m)}>
                  <span className="text-base font-semibold text-stone-900">{t(label)}</span>
                  <span className="text-xs text-stone-600">
                    {off ? t("moneyNwrHome") : rate ? fill(t("moneyPerYear"), { pct: `${rate}%` }) : t("moneyNoInterest")}
                  </span>
                </button>
              );
            })}
          </div>
          {a.money === "nwr" && plain.money.nwr.max_months != null && (
            <p className="mt-1 text-[11px] text-stone-600">
              {fill(t("moneyNwrNote"), { n: String(plain.money.nwr.max_months) })}{" "}
              {plain.money.nwr.source && <a className="underline" href={plain.money.nwr.source} target="_blank" rel="noreferrer">{t("phoneSource")}</a>}
            </p>
          )}
          {(a.money === "kcc" || a.money === "kcc_on_time") && plain.money.kcc.source && (
            <p className="mt-1 text-[11px] text-stone-600">
              <a className="underline" href={plain.money.kcc.source} target="_blank" rel="noreferrer">{t("phoneSource")}</a> · {plain.money.kcc.year}
            </p>
          )}

          <p className="mt-4 text-sm font-semibold text-stone-900">{t("storeQ4")}</p>
          <div className="mt-1 flex flex-wrap gap-2" role="group" aria-label={t("storeQ4")}>
            {CASH.map(([c, label, n]) => (
              <button key={c} type="button" aria-pressed={a.cash === c} onClick={() => set({ cash: c })} className={chip(a.cash === c)}>
                {fill(t(label), { n: String(n) })}
              </button>
            ))}
          </div>

          <details className="mt-4 rounded-xl ring-1 ring-stone-200">
            <summary className="flex min-h-11 cursor-pointer items-center px-3 py-2 leading-snug text-sm text-stone-800">{t("storeMoreOpt")}</summary>
            <div className="space-y-2 px-3 pb-3">
              <label className="block text-sm text-stone-700">
                {t("storeOwnPrice")}
                <input inputMode="decimal" value={a.offer} onChange={(e) => set({ offer: e.target.value })} className={field} />
                <span className="mt-0.5 block text-[11px] text-stone-600">{t("storeOwnPriceHelp")}</span>
              </label>
              <label className="block text-sm text-stone-700">
                {t("storeOwnLoss")}
                <input inputMode="decimal" value={a.loss} onChange={(e) => set({ loss: e.target.value })} className={field} />
              </label>
            </div>
          </details>

          <button type="button" disabled={busy || missing !== null} onClick={run}
            className="mt-4 min-h-12 w-full rounded-2xl bg-leaf-900 px-4 text-base font-semibold text-white disabled:opacity-50">
            {busy ? t("storeWorking") : t("storeAsk")}
          </button>
          {missing && !busy && <p className="mt-1 text-center text-xs text-stone-600">{t(missing)}</p>}
          {err && <p role="alert" className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{err}</p>}

          {plan && (
            <div ref={resultRef} className="mt-4 scroll-mt-4 space-y-2.5" aria-live="polite">
              <div className="rounded-2xl bg-white p-4 ring-1 ring-stone-300">
                <p className="text-sm font-semibold text-stone-800">{t("ansSellNow")}</p>
                <Amount value={plan.sell_now_total} word={t("ansInHand")} lang={lang} />
                <p className="text-xs text-stone-600">
                  {fill(t("ansSellNowLine"), { qty: plan.quantity_q.toLocaleString("en-IN", { maximumFractionDigits: 2 }), price: inr(plan.price_per_q) })} ·{" "}
                  {plan.price_source === "offer" ? t("ansPriceOffer") : fill(t("ansPriceIndex"), { week: dayOf(plan.base_week, lang) })}
                </p>
              </div>
              {main && plan.verdict !== "withheld" && (
                <div className={`rounded-2xl p-4 ring-1 ${main.gain_total_typical > 0 ? "bg-leaf-50 ring-leaf-700" : "bg-white ring-stone-300"}`}>
                  <p className="text-sm font-semibold text-stone-800">{fill(t("ansStoreUntil"), { month: monthName(main) })}</p>
                  <Amount value={main.stored_total_typical} word={t("ansLikely")} lang={lang} />
                  <p className="text-xs text-stone-600">{fill(t("ansAfterCosts"), { bad: inr(main.stored_total_bad) })}</p>
                </div>
              )}
              <p className={`rounded-xl p-3 text-sm font-semibold ${plan.verdict === "pays_even_bad" ? "bg-leaf-100 text-leaf-900" : "bg-stone-100 text-stone-900"}`}>
                {plan.verdict === "withheld" && plain.guard_notes.length ? plain.guard_notes[0] : fill(t(VERDICT[plan.verdict]), {
                  gain: inr(Math.abs(main?.gain_total_typical ?? 0)), loss: inr(Math.abs(main ? (plan.verdict === "pays_typical" ? main.gain_total_bad : main.gain_total_typical) : 0)),
                })}
                {plan.verdict === "does_not_pay" && main && a.place !== "home" && (
                  <span className="mt-1 block text-xs font-normal">
                    {main.break_even_rent > 0 ? fill(t("verdictBreakEven"), { rent: inr2(main.break_even_rent) }) : t("storeNeverPays")}
                  </span>
                )}
              </p>
              {main && main.research && plan.verdict !== "withheld" && plain.research_note && (
                <p className="rounded-xl bg-stone-100 p-3 text-xs text-stone-800">
                  <span className="mr-1 rounded bg-white px-1.5 py-0.5 font-semibold">{t("storeGuideOnly")}</span>{plain.research_note}
                </p>
              )}
              {safeUntil && <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{fill(t("storeSafeUntil"), { month: monthName(safeUntil) })}</p>}
              <ul className="space-y-1 text-xs text-stone-700">
                {main && plan.interest_pct_per_year > 0 && (
                  <li>
                    {fill(t("ansLoanLine"), {
                      loan: t(MONEY.find(([m]) => m === plan.used.interest.choice)?.[1] ?? "moneyKcc"), amount: inr(plan.sell_now_total),
                      months: String(main.h), cost: inr(main.interest_total), rate: `${plan.interest_pct_per_year}%`,
                    })}
                    {plan.used.interest.source && <> <a className="underline" href={plan.used.interest.source} target="_blank" rel="noreferrer">{t("phoneSource")}</a></>}
                  </li>
                )}
                {plan.used.rent && (
                  <li>
                    {plan.used.rent.warehouse
                      ? fill(t("ansRentCwc"), { warehouse: lang === "kn" ? CWC_KN[plan.used.rent.warehouse] ?? plan.used.rent.warehouse : plan.used.rent.warehouse, rent: inr2(plan.used.rent.inr_per_quintal_month) })
                      : fill(t("ansRentYours"), { rent: inr2(plan.used.rent.inr_per_quintal_month) })}
                    {plan.used.rent.source && <> <a className="underline" href={plan.used.rent.source} target="_blank" rel="noreferrer">{t("phoneSource")}</a></>}
                  </li>
                )}
                {plan.used.loss && (
                  <li>
                    {fill(t(plan.used.loss.source ? "ansLossSourced" : "ansLossYours"), { pct: `${plan.used.loss.pct_per_month}%` })}
                    {plan.used.loss.source && <> <a className="underline" href={plan.used.loss.source} target="_blank" rel="noreferrer">{t("phoneSource")}</a></>}
                  </li>
                )}
                {plan.excluded.length > 0 && (
                  <li>
                    <b>{t("ansNotIncluded")}:</b> {plan.excluded.map((x) => t(EXCL[x] ?? "exclSale")).join("; ")}
                  </li>
                )}
              </ul>
              {plan.months.length > 1 && plan.verdict !== "withheld" && (
                <details className="rounded-xl ring-1 ring-stone-200">
                  <summary className="flex min-h-11 cursor-pointer items-center px-3 py-2 leading-snug text-sm text-stone-800">{t("ansOtherMonths")}</summary>
                  <div className="px-3 pb-3">
                    <div className="grid grid-cols-3 gap-x-3 border-b border-stone-100 pb-1 text-[11px] font-medium text-stone-600">
                      <span>{t("ansMonthHead")}</span><span className="text-right">{t("ansLikelyHead")}</span><span className="text-right">{t("ansBadHead")}</span>
                    </div>
                    <ul className="divide-y divide-stone-100 text-sm">
                      {plan.months.map((m) => (
                        <li key={m.h} className={`grid grid-cols-3 gap-x-3 py-1.5 ${m.h === plan.main_h ? "font-semibold" : ""}`}>
                          <span>{monthName(m)}</span>
                          {m.blocked.length ? (
                            <span className="col-span-2 text-right text-xs text-amber-900">{t(m.blocked.includes("cash_needed_sooner") && m.blocked.length === 1 ? "ansBlockedCash" : "ansBlockedStore")}</span>
                          ) : (
                            <><span className="text-right">{inr(m.stored_total_typical)}</span><span className="text-right text-stone-700">{inr(m.stored_total_bad)}</span></>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                </details>
              )}
              <p className="text-[11px] text-stone-600">{t("storeYouDecide")}</p>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={save} className="min-h-11 rounded-xl bg-white px-4 text-sm font-semibold text-leaf-900 ring-1 ring-leaf-700">{t("savePlan")}</button>
              </div>
              {justSaved && <p className="text-xs text-leaf-900" aria-live="polite">{t("savedDone")}</p>}
              {kcc && <CallLink c={kcc} lang={lang} t={t} />}
            </div>
          )}
          {reopened && !plan && <p className="mt-2 text-center text-xs text-leaf-900">{t("savedReopen")}</p>}
        </section>
      )}
      <StorageHelp t={t} lang={lang} />
    </div>
  );
}
