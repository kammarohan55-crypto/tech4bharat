import { useState } from "react";
import type { T } from "../i18n/useLang";

type Rate = { warehouse: string; bag_kg: number; inr_per_quintal_month: number; source: string; valid_through: string };

export function WarehouseRates({ crop, t, onUse }: { crop: string; t: T; onUse?: (inrPerQuintalMonth: number) => void }) {
  const [kg, setKg] = useState("");
  const [rates, setRates] = useState<Rate[]>([]);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  if (!["paddy", "maize", "wheat"].includes(crop)) return null;

  async function lookup() {
    setBusy(true);
    setFailed(false);
    setRates([]);
    try {
      const query = new URLSearchParams({ crop: crop === "paddy" ? "paddy_non_basmati" : crop, bag_kg: kg });
      const res = await fetch(`/api/storage/tariffs?${query}`);
      if (!res.ok) throw new Error(String(res.status));
      setRates(await res.json());
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }
  return <details className="mt-4 rounded-xl bg-leaf-50 p-3 text-sm">
    <summary className="min-h-11 cursor-pointer font-semibold">{t("cwcRent")}</summary>
    {crop === "paddy" && <p>{t("cwcPaddy")}</p>}
    <label className="mt-2 block">{t("storeBagKg")}
      <input type="number" inputMode="decimal" step="any" disabled={busy} value={kg}
        onChange={e => { setKg(e.target.value); setRates([]); setFailed(false); }}
        className="mt-1 block min-h-11 w-full rounded-xl border border-stone-300 px-3" />
    </label>
    <button type="button" disabled={busy || !(Number(kg) > 0)} onClick={lookup}
      className="mt-2 min-h-11 rounded-xl bg-white px-4 ring-1 ring-leaf-700 disabled:opacity-50">
      {t("cwcLookUp")}
    </button>
    {failed && <p role="alert">{t("cwcUnavailable")}</p>}
    {rates.length > 0 && <div className="mt-3" aria-live="polite">
      <p>{t("cwcBasis")}</p>
      <ul>{rates.map(r => <li key={r.warehouse} className="flex min-h-11 items-center justify-between gap-2">
        <span>{r.warehouse} · ₹{r.inr_per_quintal_month.toFixed(2)}</span>
        {onUse && <button type="button" onClick={() => onUse(r.inr_per_quintal_month)}
          className="min-h-9 rounded-lg bg-white px-2.5 text-[11px] font-semibold text-leaf-900 ring-1 ring-leaf-700">{t("useThis")}</button>}
      </li>)}</ul>
      <a className="underline" href={rates[0].source} target="_blank" rel="noreferrer">{t("cwcSchedule")} · {rates[0].valid_through}</a>
    </div>}
  </details>;
}
