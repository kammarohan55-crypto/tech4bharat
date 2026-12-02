import { useCallback, useEffect, useState } from "react";
import type { Lang } from "../i18n/strings";
import type { T } from "../i18n/useLang";
import { Helplines, MandiCall } from "./Phones";

// Every number on this screen comes from the API (GET /prices/compare, D89): the newest report per mandi from
// two official sources, data.gov.in (Agmarknet) and Krishi Marata Vahini (Karnataka's APMC board), each with its
// own date and cited. When both report the same price on the same day it is shown once, marked "same in both".

type Side = {
  market: string; district: string; variety: string; grade: string; date: string; days_old: number; partial_day: boolean;
  min_price: number; max_price: number; modal_price: number; modal_per_kg: number; arrivals_q: number | null; source: string;
};
type Row = { mandi: string; mandi_kn: string | null; district: string; govt: Side | null; kmv: Side | null; freshest_days: number };
type Summary = {
  compare_date: string; partial_day: boolean; variety: string | null; grade: string | null; markets_compared: number;
  highest: { modal_price: number; markets: string[] }; lowest: { modal_price: number; markets: string[] }; spread_modal: number;
} | null;
type SourceInfo = { en: string; kn: string; url: string };
type Board = {
  commodity: string; rows: Row[]; summary: Summary; kmv_summary: Summary; fetched_at: string; districts: string[]; refresh_complete: boolean;
  kmv: { mapped: boolean; fetched_at: string | null; error: string | null };
  sources: { govt: SourceInfo; kmv: SourceInfo };
};
type Crop = { name: string; kn: string };
type Commodity = { commodity: string; markets: number; latest_date: string };

const inr = (n: number) => "₹" + n.toLocaleString("en-IN", { maximumFractionDigits: 0 });
const fill = (s: string, v: Record<string, string>) => s.replace(/\{(\w+)\}/g, (_, k) => v[k] ?? "");
const newest = (r: Row) => (r.kmv && (!r.govt || r.kmv.days_old <= r.govt.days_old) ? r.kmv : r.govt)!;
const same = (r: Row) => Boolean(r.govt && r.kmv && r.govt.date === r.kmv.date && r.govt.modal_price === r.kmv.modal_price);

function age(s: Side, t: T) {
  if (s.days_old === 0) return s.partial_day ? t("todayPartial") : t("today");
  if (s.days_old === 1) return t("yesterday");
  return `${s.days_old} ${t("daysAgo")}`;
}

function SourceCol({ s, label, t }: { s: Side | null; label: string; t: T }) {
  return (
    <div className="min-w-0 rounded-xl bg-stone-50 p-2.5">
      <p className="break-words text-[11px] font-semibold leading-snug text-stone-700">{label}</p>
      {s ? (
        <>
          <p className="text-base font-bold text-ink">{inr(s.modal_price)}<span className="text-[11px] font-normal text-stone-600">{t("perQuintal")}</span></p>
          <p className="text-[11px] text-stone-600">{age(s, t)}</p>
          {s.arrivals_q != null && <p className="text-[11px] text-stone-600">{fill(t("arrivedQ"), { q: s.arrivals_q.toLocaleString("en-IN") })}</p>}
        </>
      ) : (
        <p className="mt-1 text-[11px] text-stone-600">{t("notReported")}</p>
      )}
    </div>
  );
}

export function PricesView({ t, lang }: { t: T; lang: Lang }) {
  const [crops, setCrops] = useState<Crop[]>([]);
  const [all, setAll] = useState<Commodity[]>([]);
  const [crop, setCrop] = useState("Tomato");
  const [district, setDistrict] = useState("");
  const [board, setBoard] = useState<Board | null>(null);
  const [state, setState] = useState<"loading" | "ok" | "empty" | "offline">("loading");
  const [refreshing, setRefreshing] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    fetch("/api/crops")
      .then((r) => r.json())
      .then((d) => setCrops(d.advisory_crops ?? []))
      .catch(() => undefined);
  }, []);

  const load = useCallback(() => {
    setState("loading");
    const q = new URLSearchParams({ commodity: crop, ...(district ? { district } : {}) });
    Promise.all([fetch(`/api/prices/compare?${q}`), fetch("/api/prices/commodities")])
      .then(async ([b, c]) => {
        if (b.status === 404) return setState("empty");
        if (!b.ok) throw new Error(String(b.status));
        setBoard(await b.json());
        if (c.ok) setAll((await c.json()).commodities);
        setState("ok");
      })
      .catch(() => setState("offline"));
  }, [crop, district]);

  useEffect(load, [load]);

  const refresh = () => {
    setRefreshing(true);
    setNotice("");
    // A failed refresh (data.gov.in down) keeps the last prices on screen, with their date, and says so.
    fetch("/api/prices/refresh", { method: "POST" })
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((d) => {
        if (!d.refreshed) setNotice(t("refreshedRecently"));
        load();
      })
      .catch(() => setNotice(t("refreshFailed")))
      .finally(() => setRefreshing(false));
  };

  const cropLabel = (c: Crop) => (lang === "kn" ? c.kn : c.name);
  const when = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleString(lang === "kn" ? "kn-IN" : "en-IN") : "");
  const src = (k: "govt" | "kmv") => (board ? (lang === "kn" ? board.sources[k].kn : board.sources[k].en) : "");
  // The same-day highest-vs-lowest card: whichever source has the newer complete comparison.
  const sum = board && (board.kmv_summary && (!board.summary || board.kmv_summary.compare_date > board.summary.compare_date) ? { s: board.kmv_summary, k: "kmv" as const } : board.summary ? { s: board.summary, k: "govt" as const } : null);
  // Fresh first (today, yesterday, two days), then older: a week-old high price never tops the board.
  const sorted = [...(board?.rows ?? [])].sort((a, b) => Number(a.freshest_days > 2) - Number(b.freshest_days > 2) || newest(b).modal_price - newest(a).modal_price);

  return (
    <div className="space-y-4">
      <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold text-leaf-900">{t("pricesTitle")}</h2>
            <p className="text-xs text-stone-600">{t("pricesSub")}</p>
          </div>
          <button onClick={refresh} disabled={refreshing}
            className="min-h-11 shrink-0 rounded-full bg-leaf-900 px-4 text-sm font-semibold text-white transition active:scale-95 disabled:opacity-60">
            {refreshing ? t("refreshing") : t("refresh")}
          </button>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          {crops.map((c) => (
            <button key={c.name} onClick={() => { setCrop(c.name); setDistrict(""); }} aria-pressed={crop === c.name}
              className={`min-h-11 rounded-full px-4 text-sm font-medium ring-1 transition ${crop === c.name ? "bg-tomato-500 text-white ring-tomato-500" : "bg-white text-stone-700 ring-stone-200"}`}>
              {cropLabel(c)}
            </button>
          ))}
        </div>

        <div className="mt-3 grid grid-cols-2 gap-2">
          <select value={crops.some((c) => c.name === crop) ? "" : crop}
            onChange={(e) => { if (e.target.value) { setCrop(e.target.value); setDistrict(""); } }}
            className="min-h-11 rounded-xl border border-stone-200 bg-cream px-3 text-sm" aria-label={t("moreCrops")}>
            <option value="">{t("moreCrops")}</option>
            {all.map((c) => <option key={c.commodity} value={c.commodity}>{c.commodity} · {c.markets}</option>)}
          </select>
          <select value={district} onChange={(e) => setDistrict(e.target.value)}
            className="min-h-11 rounded-xl border border-stone-200 bg-cream px-3 text-sm" aria-label={t("allDistricts")}>
            <option value="">{t("allDistricts")}</option>
            {(board?.districts ?? []).map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </div>
        {board && (
          <p className="mt-3 text-xs text-stone-600">
            {t("fetched")}: {when(board.fetched_at)}
            {notice && <span className="ml-2 rounded-full bg-turmeric-100 px-2 py-0.5">{notice}</span>}
          </p>
        )}
      </section>

      {state === "loading" && <p className="px-2 text-sm text-stone-600">{t("loading")}</p>}
      {state === "ok" && board && !board.refresh_complete && (
        <p className="rounded-2xl bg-tomato-100 px-4 py-3 text-sm text-tomato-600">{t("refreshIncomplete")}</p>
      )}
      {state === "ok" && board?.kmv.mapped && board.kmv.error && (
        <p className="rounded-2xl bg-turmeric-100 px-4 py-3 text-sm text-stone-800">{t("kmvDown")}</p>
      )}
      {state === "ok" && board && !board.kmv.mapped && (
        <p className="rounded-2xl bg-stone-100 px-4 py-3 text-xs text-stone-700">{t("kmvNotMapped")}</p>
      )}
      {state === "empty" && <p className="rounded-2xl bg-turmeric-100 px-4 py-3 text-sm text-stone-700">{t("noPrices")}</p>}
      {state === "offline" && <p className="rounded-2xl bg-turmeric-100 px-4 py-3 text-sm text-stone-800">{t("statusOfflineHint")}</p>}

      {state === "ok" && sum && (
        <section className="rounded-3xl bg-gradient-to-br from-leaf-900 to-leaf-700 p-5 text-white shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wide text-leaf-200">
            {t("sameDay")} · {sum.s.compare_date} · {sum.s.markets_compared} {t("mandis")}
          </p>
          <p className="mt-0.5 text-[11px] text-leaf-100">{[sum.s.variety, sum.s.grade].filter(Boolean).join(" · ")} · {src(sum.k)}</p>
          {sum.s.spread_modal === 0 ? (
            <div className="mt-3 text-center">
              <p className="text-lg font-bold">{inr(sum.s.highest.modal_price)}</p>
              <p className="text-[11px] text-leaf-100">{t("samePriceAll")}: {sum.s.highest.markets.join(", ")}</p>
            </div>
          ) : (
            <div className="mt-3 grid grid-cols-3 gap-2 text-center">
              <div>
                <p className="text-[11px] text-leaf-200">{t("highest")}</p>
                <p className="text-lg font-bold">{inr(sum.s.highest.modal_price)}</p>
                <p className="text-[11px] leading-tight text-leaf-100">{sum.s.highest.markets.join(", ")}</p>
              </div>
              <div>
                <p className="text-[11px] text-leaf-200">{t("lowest")}</p>
                <p className="text-lg font-bold">{inr(sum.s.lowest.modal_price)}</p>
                <p className="text-[11px] leading-tight text-leaf-100">{sum.s.lowest.markets.join(", ")}</p>
              </div>
              <div>
                <p className="text-[11px] text-leaf-200">{t("difference")}</p>
                <p className="text-lg font-bold text-turmeric-400">{inr(sum.s.spread_modal)}</p>
                <p className="text-[11px] text-leaf-100">{t("perQuintal")}</p>
              </div>
            </div>
          )}
          {sum.s.partial_day && <p className="mt-3 rounded-lg bg-white/10 px-2 py-1 text-[11px] text-turmeric-400">{t("partialWarning")}</p>}
          <p className="mt-2 text-[11px] leading-snug text-leaf-100/90">{t("beforeCosts")}</p>
        </section>
      )}

      {state === "ok" && board && (
        <ul className="space-y-2.5">
          {sorted.map((r, i) => {
            const n = newest(r);
            return (
              <li key={`${r.mandi}|${r.district}`} className={`rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-100 ${r.freshest_days > 2 ? "opacity-80" : ""}`}>
                {r.freshest_days > 2 && (i === 0 || sorted[i - 1].freshest_days <= 2) && <p className="-mt-1 mb-2 text-xs font-semibold text-amber-800">{t("oldPricesHead")}</p>}
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="break-words font-semibold leading-snug text-leaf-900">{lang === "kn" && r.mandi_kn ? r.mandi_kn : r.mandi}</p>
                    <p className="break-words text-xs text-stone-600">{r.district} · {n.variety}</p>
                  </div>
                  {same(r) && (
                    <div className="shrink-0 text-right">
                      <p className="text-lg font-bold leading-tight text-ink">{inr(n.modal_price)}<span className="text-xs font-normal text-stone-600">{t("perQuintal")}</span></p>
                      <p className="text-xs text-stone-600">₹{n.modal_per_kg.toLocaleString("en-IN")}{t("perKg")}</p>
                    </div>
                  )}
                </div>
                {same(r) ? (
                  <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-stone-600">
                    <span className={`rounded-full px-2 py-0.5 font-medium ${n.days_old === 0 ? "bg-leaf-100 text-leaf-800" : n.days_old <= 2 ? "bg-stone-100" : "bg-turmeric-100"}`}>{age(n, t)}</span>
                    <span>{t("srcBothAgree")}</span>
                    {r.kmv?.arrivals_q != null && <span>{fill(t("arrivedQ"), { q: r.kmv.arrivals_q.toLocaleString("en-IN") })}</span>}
                  </div>
                ) : (
                  <div className="mt-2 grid grid-cols-2 gap-2">
                    <SourceCol s={r.govt} label={t("srcGovtShort")} t={t} />
                    <SourceCol s={r.kmv} label={t("srcKmvShort")} t={t} />
                  </div>
                )}
                <p className="mt-1 text-[11px] text-stone-600">{t("minMax")} {inr(n.min_price)}–{inr(n.max_price)}</p>
                <MandiCall market={r.govt?.market ?? r.mandi} lang={lang} t={t} />
              </li>
            );
          })}
        </ul>
      )}

      {state === "ok" && board && (
        <section className="rounded-2xl bg-white p-4 text-[11px] text-stone-700 ring-1 ring-stone-100">
          <p className="text-xs font-semibold text-stone-900">{t("pricesSources")}</p>
          <p className="mt-1">
            <a href={board.sources.govt.url} target="_blank" rel="noreferrer" className="underline">{src("govt")}</a> · {t("fetched")} {when(board.fetched_at)}
          </p>
          <p>
            <a href={board.sources.kmv.url} target="_blank" rel="noreferrer" className="underline">{src("kmv")}</a>
            {board.kmv.fetched_at && <> · {t("fetched")} {when(board.kmv.fetched_at)}</>}
          </p>
          <p className="mt-1">{t("pricesSourcesNote")}</p>
        </section>
      )}
      <Helplines lang={lang} t={t} />
    </div>
  );
}
