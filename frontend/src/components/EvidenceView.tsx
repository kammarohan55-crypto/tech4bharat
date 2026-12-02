import { useEffect, useState } from "react";
import type { StringKey } from "../i18n/strings";
import type { T } from "../i18n/useLang";

// Reads GET /evidence/summary (which reads only reports/). Every number is printed as the API returns it.

type Gain = { median: number; mean: number; mean_ci95: [number, number]; share_worse_than_downside: number };
type Sc = {
  transport_multiplier: number;
  MM_vs_B0: Gain;
  MM_vs_B1: Gain;
  B1_vs_B0: Gain;
  mm_failed_trips: number;
  b1_failed_trips: number;
};
type Ev = {
  status: string;
  headline: { period: [string, string] | null; scenarios: Sc[] };
  forecast: { metrics: Record<string, { mae_p50: number; mae_persistence: number; picp_p10_p90: number }> | null };
  glut: { auc: number; brier: number; brier_climatology: number } | null;
  data: { clean_price_rows: number; date_range: [string, string] };
  lockbox: string;
  limitations: string[];
};

// The backend's fixed research notes (api/main.py evidence_summary) -> the farmer's language; unknown text as is.
const LIMIT: Record<string, StringKey> = {
  "modal prices, not prices received": "evLim1",
  "before hamali and transit loss": "evLim2",
  "2015-16 transport rates x multiplier": "evLim3",
  "commission assumed equal at all mandis": "evLim4",
  "tomato only for rupee results": "evLim5",
  "1-day forecast is not better than persistence": "evLim6",
  "glut warning calibrated but no sharper than the base rate (levels only, not shown to farmers yet)": "evLim7",
};
const LOCKBOX_EN = "Dec 2025 – May 2026, not opened";

const inr = (n: number) => "₹" + Math.round(n).toLocaleString("en-IN");
const pct = (x: number) => (x * 100).toFixed(1) + "%";
const box = "rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100";

export function EvidenceView({ t }: { t: T }) {
  const [ev, setEv] = useState<Ev | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => {
    fetch("/api/evidence/summary")
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(setEv)
      .catch(() => setErr(true));
  }, []);
  if (err) return <p className="rounded-2xl bg-turmeric-100 px-4 py-3 text-sm text-stone-800">{t("statusOfflineHint")}</p>;
  if (!ev) return <p className="px-2 text-sm text-stone-600">{t("loading")}</p>;
  return (
    <div className="space-y-4">
      <section className={box}>
        <span className="rounded-full bg-turmeric-100 px-2 py-0.5 text-[11px] font-medium">
          {ev.status === "citable" ? t("evCitable") : t("evDraft")}
        </span>
        <h2 className="mt-2 text-xl font-bold text-leaf-900">{t("evidenceHeadline")}</h2>
        <p className="mt-1 text-sm text-stone-600">{t("evidencePurpose")}</p>
        <p className="text-xs text-stone-600">
          {ev.headline.period?.join(" → ")} · {ev.lockbox === LOCKBOX_EN ? t("evLockbox") : ev.lockbox}
        </p>
        <div className="mt-3 overflow-x-auto" tabIndex={0} role="region" aria-label={t("evidenceHeadline")}>
          <table className="w-full min-w-[320px] text-left text-xs">
            <thead className="text-stone-600">
              <tr>
                <th className="py-1">{t("evTransportX")}</th>
                <th>{t("evMmVsHome")} (95% CI)</th>
                <th>{t("evBadOutcomes")}</th>
                <th>{t("evMmVsBoard")}</th>
                <th>{t("evFailedTrips")}</th>
              </tr>
            </thead>
            <tbody>
              {ev.headline.scenarios.map((s) => (
                <tr key={s.transport_multiplier} className="border-t border-stone-100">
                  <td className="py-1.5">{s.transport_multiplier}</td>
                  <td>
                    {inr(s.MM_vs_B0.mean)} [{inr(s.MM_vs_B0.mean_ci95[0])}, {inr(s.MM_vs_B0.mean_ci95[1])}]
                  </td>
                  <td>
                    {pct(s.B1_vs_B0.share_worse_than_downside)} / {pct(s.MM_vs_B0.share_worse_than_downside)}
                  </td>
                  <td>
                    {inr(s.MM_vs_B1.mean)} [{inr(s.MM_vs_B1.mean_ci95[0])}, {inr(s.MM_vs_B1.mean_ci95[1])}]
                  </td>
                  <td>
                    {s.mm_failed_trips} / {s.b1_failed_trips}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-[11px] text-stone-600">{t("evidenceCompare")}</p>
      </section>

      <section className={box}>
        <table className="w-full text-left text-xs">
          <thead className="text-stone-600">
            <tr>
              <th className="py-1">{t("evDaysAhead")}</th>
              <th>{t("evForecastError")}</th>
              <th>{t("evPersistence")}</th>
              <th>{t("evRangeCoverage")}</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(ev.forecast.metrics ?? {}).map(([h, m]) => (
              <tr key={h} className="border-t border-stone-100">
                <td className="py-1.5">{h}</td>
                <td>{m.mae_p50}</td>
                <td>{m.mae_persistence}</td>
                <td>{pct(m.picp_p10_p90)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {ev.glut && (
          <p className="mt-2 text-xs">
            {t("evGlut")} AUC {ev.glut.auc} · Brier {ev.glut.brier} ({t("evBaseRate")} {ev.glut.brier_climatology})
          </p>
        )}
        <p className="mt-2 text-xs text-stone-600">
          {ev.data.clean_price_rows?.toLocaleString("en-IN")} · {ev.data.date_range.join(" → ")}
        </p>
      </section>

      <section className={box}>
        <ul className="list-disc space-y-1 pl-4 text-xs text-stone-600">
          {ev.limitations.map((l) => (
            <li key={l}>{LIMIT[l] ? t(LIMIT[l]) : l}</li>
          ))}
        </ul>
      </section>
    </div>
  );
}
