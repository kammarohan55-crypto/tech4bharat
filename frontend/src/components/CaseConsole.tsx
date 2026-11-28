import { useEffect, useState } from "react";
import type { Lang } from "../i18n/strings";
import type { T } from "../i18n/useLang";

// Café advisor console: runs one case through the agent (POST /cases, /cases/{id}/resume).
// Every number shown comes from the API; bookings are MOCK and badged.

type Opt = { mandi: string; net_per_quintal: number; net_per_crate: number | null; road_km: number; price_date: string; labels: string[] };
type Wait =
  | { gate: "consent"; ask: string }
  | { gate: "pick_village"; candidates: string[] }
  | { gate: "farmer_decides"; explanation: string; options: Opt[] }
  | { gate: "money"; ask: string };
type CaseOut = {
  case_id: string;
  waiting_for: Wait | null;
  state: { status?: string; actions?: { mock: boolean; reference: string; kind: string }[] };
};

const inr = (n: number) => "₹" + n.toLocaleString("en-IN", { maximumFractionDigits: 0 });
const btn = "rounded-xl px-3.5 py-2 text-sm font-semibold transition active:scale-95 disabled:opacity-50";
const card = "rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100";

export function CaseConsole({ t, lang, openStore }: { t: T; lang: Lang; openStore: () => void }) {
  const [crops, setCrops] = useState<{ name: string; kn: string }[]>([]);
  const [form, setForm] = useState<{ crop: string; crates: number; village_name: string; commission_pct: number | null; transport_multiplier: number; owes_trader: boolean }>({ crop: "Tomato", crates: 0, village_name: "", commission_pct: null, transport_multiplier: 1, owes_trader: false });
  const [c, setC] = useState<CaseOut | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetch("/api/crops")
      .then((r) => r.json())
      .then((d) => setCrops(d.advisory_crops ?? []))
      .catch(() => undefined);
  }, []);

  const call = (url: string, body: unknown) => {
    setBusy(true);
    setErr("");
    fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(async (r) => (r.ok ? r.json() : Promise.reject((await r.json()).detail ?? r.status)))
      .then(setC)
      .catch((e) => setErr(String(e)))
      .finally(() => setBusy(false));
  };
  const resume = (answer: unknown) => c && call(`/api/cases/${c.case_id}/resume`, answer);
  const w = c?.waiting_for;

  return (
    <div className="space-y-4">
      <section className={card}>
        <h2 className="text-xl font-bold text-leaf-900">{t("cafeTitle")}</h2>
        {!c && (
          <div className="mt-3 space-y-3 text-sm">
            <button className={`${btn} min-h-11 w-full bg-leaf-900 text-white`} onClick={openStore}>{t("openStorageCase")}</button>
            <div className="flex flex-wrap gap-2">
              {crops.map((cr) => (
                <button
                  key={cr.name}
                  onClick={() => setForm({ ...form, crop: cr.name })}
                  className={`rounded-full px-3 py-1.5 ring-1 ${form.crop === cr.name ? "bg-tomato-500 text-white ring-tomato-500" : "ring-stone-200"}`}
                >
                  {lang === "kn" ? cr.kn : cr.name}
                </button>
              ))}
            </div>
            <label className="block">
              {t("crates")}
              <input
                type="number"
                min={1}
                value={form.crates || ""}
                onChange={(e) => setForm({ ...form, crates: Number(e.target.value) })}
                className="mt-1 w-full rounded-xl border border-stone-200 bg-cream px-3 py-2"
              />
            </label>
            <label className="block">
              {t("village")}
              <input
                value={form.village_name}
                onChange={(e) => setForm({ ...form, village_name: e.target.value })}
                className="mt-1 w-full rounded-xl border border-stone-200 bg-cream px-3 py-2"
              />
            </label>
            <label className="block">
              {t("commissionAssumed")}
              <select
                value={form.commission_pct ?? ""}
                onChange={(e) => setForm({ ...form, commission_pct: e.target.value === "" ? null : Number(e.target.value) })}
                className="mt-1 w-full rounded-xl border border-stone-200 bg-cream px-3 py-2"
              >
                <option value="">—</option>
                {[0, 5, 10].map((v) => (
                  <option key={v} value={v}>
                    {v}%
                  </option>
                ))}
              </select>
            </label>
            <label className="flex min-h-11 cursor-pointer items-center gap-3 py-1">
              <input type="checkbox" className="h-6 w-6 shrink-0 accent-current" checked={form.owes_trader} onChange={(e) => setForm({ ...form, owes_trader: e.target.checked })} />
              {t("owesTrader")}
            </label>
            <button
              disabled={busy || !form.village_name || !form.crates || form.commission_pct === null}
              onClick={() => call("/api/cases", { crop: form.crop, crates: form.crates, commission_pct: form.commission_pct, transport_multiplier: form.transport_multiplier, lang })}
              className={`${btn} w-full bg-leaf-900 text-white`}
            >
              {t("start")}
            </button>
          </div>
        )}
        {err && <p className="mt-3 rounded-xl bg-tomato-100 px-3 py-2 text-sm text-tomato-600">{err}</p>}
      </section>

      {w?.gate === "consent" && (
        <section className={card}>
          <p className="text-sm text-stone-700">{w.ask}</p>
          <div className="mt-3 flex gap-2">
            <button disabled={busy} onClick={() => resume({ consent: true, village_name: form.village_name, owes_trader: form.owes_trader })} className={`${btn} bg-leaf-900 text-white`}>
              {t("yes")}
            </button>
            <button disabled={busy} onClick={() => resume({ consent: false })} className={`${btn} ring-1 ring-stone-300`}>
              {t("no")}
            </button>
          </div>
        </section>
      )}

      {w?.gate === "pick_village" && (
        <section className={card}>
          <p className="font-semibold text-leaf-900">{t("pickVillage")}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {w.candidates.map((v, i) => (
              <button key={v} onClick={() => resume({ index: i })} className={`${btn} ring-1 ring-stone-300`}>
                {v}
              </button>
            ))}
          </div>
        </section>
      )}

      {w?.gate === "farmer_decides" && (
        <section className="space-y-2.5">
          <p className="rounded-2xl bg-leaf-50 px-4 py-3 text-sm text-leaf-900">{w.explanation}</p>
          {w.options.map((o) => (
            <div key={o.mandi} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-100">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="font-semibold text-leaf-900">{o.mandi}</p>
                  <p className="text-xs text-stone-600">
                    {o.road_km} {t("km")} · {t("priceOf")} {o.price_date}
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-lg font-bold">
                    {inr(o.net_per_quintal)}
                    <span className="text-xs font-normal text-stone-600">{t("perQuintal")}</span>
                  </p>
                  {o.net_per_crate !== null && (
                    <p className="text-xs text-stone-600">
                      {inr(o.net_per_crate)}
                      {t("perCrate")} {t("inHand")}
                    </p>
                  )}
                </div>
              </div>
              <p className="mt-2 text-[11px] text-stone-600">{o.labels.join(" · ")}</p>
              <button disabled={busy} onClick={() => resume({ mandi: o.mandi })} className={`${btn} mt-2 w-full bg-leaf-900 text-white`}>
                {t("choose")}
              </button>
            </div>
          ))}
          <button disabled={busy} onClick={() => resume({ mandi: null })} className={`${btn} w-full ring-1 ring-stone-300`}>
            {t("decideLater")}
          </button>
        </section>
      )}

      {w?.gate === "money" && (
        <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-turmeric-400">
          <span className="rounded-full bg-turmeric-400 px-2 py-0.5 text-[11px] font-bold text-ink">{t("mock")}</span>
          <p className="mt-2 text-sm text-stone-700">{w.ask}</p>
          <div className="mt-3 flex gap-2">
            <button disabled={busy} onClick={() => resume({ approve: true })} className={`${btn} bg-leaf-900 text-white`}>
              {t("approve")}
            </button>
            <button disabled={busy} onClick={() => resume({ approve: false })} className={`${btn} ring-1 ring-stone-300`}>
              {t("decline")}
            </button>
          </div>
        </section>
      )}

      {c && !w && (
        <section className={card}>
          <p className="text-sm">
            <b>{t("caseStatus")}:</b> {c.state.status}
          </p>
          {c.state.actions?.map((a) => (
            <p key={a.reference} className="mt-2 text-sm">
              <span className="mr-2 rounded-full bg-turmeric-400 px-2 py-0.5 text-[11px] font-bold">{t("mock")}</span>
              {a.kind} · {a.reference}
            </p>
          ))}
          <button onClick={() => setC(null)} className={`${btn} mt-3 ring-1 ring-stone-300`}>
            {t("newCase")}
          </button>
        </section>
      )}
    </div>
  );
}
