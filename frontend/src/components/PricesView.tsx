import { useCallback, useEffect, useMemo, useState } from "react";
import type { Lang } from "../i18n/strings";
import type { T } from "../i18n/useLang";
import { Helplines, MandiCall } from "./Phones";

// Every number on this screen comes from the API (GET /prices/live), which reads raw data.gov.in
// responses saved on disk. Nothing here is computed except display formatting and bar widths.

type Row = {
  market: string;
  grade: string;
  district: string;
  variety: string;
  date: string;
  days_old: number;
  partial_day: boolean;
  source: "S3" | "S3b";
  min_price: number;
  max_price: number;
  modal_price: number;
  modal_per_kg: number;
};
type Side = { modal_price: number; markets: string[] };
type Summary = {
  compare_date: string;
  partial_day: boolean;
  variety: string | null;
  grade: string | null;
  markets_compared: number;
  markets_total: number;
  highest: Side;
  lowest: Side;
  spread_modal: number;
} | null;
type Board = {
  commodity: string;
  rows: Row[];
  summary: Summary;
  fetched_at: string;
  districts: string[];
  refresh_complete: boolean;
};
type Crop = { name: string; kn: string };
type Commodity = { commodity: string; markets: number; latest_date: string };

const inr = (n: number) => "₹" + n.toLocaleString("en-IN", { maximumFractionDigits: 0 });

function ageLabel(r: Row, t: T) {
  if (r.days_old === 0) return r.partial_day ? t("todayPartial") : t("today");
  if (r.days_old === 1) return t("yesterday");
  return `${r.days_old} ${t("daysAgo")}`;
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
    Promise.all([fetch(`/api/prices/live?${q}`), fetch("/api/prices/commodities")])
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
    fetch("/api/prices/refresh", { method: "POST" })
      .then((r) => r.json())
      .then((d) => {
        if (!d.refreshed) setNotice(t("refreshedRecently"));
        load();
      })
      .catch(() => setState("offline"))
      .finally(() => setRefreshing(false));
  };

  const scale = useMemo(() => {
    const rows = board?.rows ?? [];
    if (!rows.length) return { lo: 0, hi: 1 };
    return { lo: Math.min(...rows.map((r) => r.min_price)), hi: Math.max(...rows.map((r) => r.max_price)) };
  }, [board]);
  const pos = (v: number) => ((v - scale.lo) / Math.max(1, scale.hi - scale.lo)) * 100;
  const cropLabel = (c: Crop) => (lang === "kn" ? c.kn : c.name);
  const fetched = board?.fetched_at ? new Date(board.fetched_at).toLocaleString(lang === "kn" ? "kn-IN" : "en-IN") : "";

  // Fresh first (today, yesterday, two days), then older prices: a week-old high price never tops the board.
  const sorted = [...(board?.rows ?? [])].sort((a, b) => Number(a.days_old > 2) - Number(b.days_old > 2) || b.modal_price - a.modal_price);

  return (
    <div className="space-y-4">
      <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold text-leaf-900">{t("pricesTitle")}</h2>
            <p className="text-xs text-stone-600">{t("pricesSub")}</p>
          </div>
          <button
            onClick={refresh}
            disabled={refreshing}
            className="min-h-11 shrink-0 rounded-full bg-leaf-900 px-4 text-sm font-semibold text-white transition active:scale-95 disabled:opacity-60"
          >
            {refreshing ? t("refreshing") : t("refresh")}
          </button>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          {crops.map((c) => (
            <button
              key={c.name}
              onClick={() => {
                setCrop(c.name);
                setDistrict("");
              }}
              className={`min-h-11 rounded-full px-4 text-sm font-medium ring-1 transition ${
                crop === c.name ? "bg-tomato-500 text-white ring-tomato-500" : "bg-white text-stone-700 ring-stone-200"
              }`}
            >
              {cropLabel(c)}
            </button>
          ))}
        </div>

        <div className="mt-3 grid grid-cols-2 gap-2">
          <select
            value={crops.some((c) => c.name === crop) ? "" : crop}
            onChange={(e) => {
              if (e.target.value) {
                setCrop(e.target.value);
                setDistrict("");
              }
            }}
            className="min-h-11 rounded-xl border border-stone-200 bg-cream px-3 text-sm"
            aria-label={t("moreCrops")}
          >
            <option value="">{t("moreCrops")}</option>
            {all.map((c) => (
              <option key={c.commodity} value={c.commodity}>
                {c.commodity} · {c.markets}
              </option>
            ))}
          </select>
          <select
            value={district}
            onChange={(e) => setDistrict(e.target.value)}
            className="min-h-11 rounded-xl border border-stone-200 bg-cream px-3 text-sm"
            aria-label={t("allDistricts")}
          >
            <option value="">{t("allDistricts")}</option>
            {(board?.districts ?? []).map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </div>
        {fetched && (
          <p className="mt-3 text-xs text-stone-600">
            {t("fetched")}: {fetched}
            {notice && <span className="ml-2 rounded-full bg-turmeric-100 px-2 py-0.5">{notice}</span>}
          </p>
        )}
      </section>

      {state === "loading" && <p className="px-2 text-sm text-stone-600">{t("loading")}</p>}
      {state === "ok" && board && !board.refresh_complete && (
        <p className="rounded-2xl bg-tomato-100 px-4 py-3 text-sm text-tomato-600">{t("refreshIncomplete")}</p>
      )}
      {state === "empty" && (
        <p className="rounded-2xl bg-turmeric-100 px-4 py-3 text-sm text-stone-700">{t("noPrices")}</p>
      )}
      {state === "offline" && (
        <p className="rounded-2xl bg-turmeric-100 px-4 py-3 font-mono text-xs text-stone-700">{t("statusOfflineHint")}</p>
      )}

      {state === "ok" && board?.summary && (
        <section className="rounded-3xl bg-gradient-to-br from-leaf-900 to-leaf-700 p-5 text-white shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wide text-leaf-200">
            {t("sameDay")} · {board.summary.compare_date} · {board.summary.markets_compared} {t("mandis")}
          </p>
          <p className="mt-0.5 text-[11px] text-leaf-100">
            {[board.summary.variety, board.summary.grade].filter(Boolean).join(" · ")}
          </p>
          {board.summary.spread_modal === 0 ? (
            <div className="mt-3 text-center">
              <p className="text-lg font-bold">{inr(board.summary.highest.modal_price)}</p>
              <p className="text-[11px] text-leaf-100">{t("samePriceAll")}: {board.summary.highest.markets.join(", ")}</p>
            </div>
          ) : (
          <div className="mt-3 grid grid-cols-3 gap-2 text-center">
            <div>
              <p className="text-[11px] text-leaf-200">{t("highest")}</p>
              <p className="text-lg font-bold">{inr(board.summary.highest.modal_price)}</p>
              <p className="text-[11px] leading-tight text-leaf-100">{board.summary.highest.markets.join(", ")}</p>
            </div>
            <div>
              <p className="text-[11px] text-leaf-200">{t("lowest")}</p>
              <p className="text-lg font-bold">{inr(board.summary.lowest.modal_price)}</p>
              <p className="text-[11px] leading-tight text-leaf-100">{board.summary.lowest.markets.join(", ")}</p>
            </div>
            <div>
              <p className="text-[11px] text-leaf-200">{t("difference")}</p>
              <p className="text-lg font-bold text-turmeric-400">{inr(board.summary.spread_modal)}</p>
              <p className="text-[11px] text-leaf-100">{t("perQuintal")}</p>
            </div>
          </div>
          )}
          {board.summary.partial_day && (
            <p className="mt-3 rounded-lg bg-white/10 px-2 py-1 text-[11px] text-turmeric-400">{t("partialWarning")}</p>
          )}
          <p className="mt-2 text-[11px] leading-snug text-leaf-100/90">{t("beforeCosts")}</p>
        </section>
      )}

      {state === "ok" && (
        <ul className="space-y-2.5">
          {sorted.map((r, i) => (
            <li key={`${r.market}|${r.variety}|${r.grade}`} className={`rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-100 ${r.days_old > 2 ? "opacity-80" : ""}`}>
              {r.days_old > 2 && (i === 0 || sorted[i - 1].days_old <= 2) && <p className="-mt-1 mb-2 text-xs font-semibold text-amber-800">{t("oldPricesHead")}</p>}
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate font-semibold text-leaf-900">{r.market}</p>
                  <p className="truncate text-xs text-stone-600">
                    {r.district} · {r.variety}
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-lg font-bold leading-tight text-ink">
                    {inr(r.modal_price)}
                    <span className="text-xs font-normal text-stone-600">{t("perQuintal")}</span>
                  </p>
                  <p className="text-xs text-stone-600">
                    ₹{r.modal_per_kg.toLocaleString("en-IN")}
                    {t("perKg")}
                  </p>
                </div>
              </div>
              <div className="relative mt-3 h-1.5 rounded-full bg-stone-100" title={t("minMax")}>
                <div
                  className="absolute h-1.5 rounded-full bg-leaf-200"
                  style={{ left: `${pos(r.min_price)}%`, width: `${Math.max(2, pos(r.max_price) - pos(r.min_price))}%` }}
                />
                <div
                  className="absolute -top-0.5 h-2.5 w-2.5 -translate-x-1/2 rounded-full bg-tomato-500 ring-2 ring-white"
                  style={{ left: `${pos(r.modal_price)}%` }}
                />
              </div>
              <div className="mt-2 flex items-center justify-between text-[11px] text-stone-600">
                <span>
                  {t("minMax")} {inr(r.min_price)}–{inr(r.max_price)}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 font-medium ${
                    r.days_old === 0 ? "bg-leaf-100 text-leaf-800" : r.days_old <= 2 ? "bg-stone-100" : "bg-turmeric-100"
                  }`}
                >
                  {ageLabel(r, t)} · {r.source === "S3" ? t("liveToday") : t("dailyReport")}
                </span>
              </div>
              <MandiCall market={r.market} lang={lang} t={t} />
            </li>
          ))}
        </ul>
      )}
      <Helplines lang={lang} t={t} />
    </div>
  );
}
