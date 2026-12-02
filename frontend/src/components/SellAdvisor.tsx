import { useEffect, useRef, useState } from "react";
import type { Lang, StringKey } from "../i18n/strings";
import type { T } from "../i18n/useLang";
import { useKnown } from "./KnownHint";
import { HelplineCall, MandiCall } from "./Phones";

// Where to sell today (D86): POST /sell/compare. Crop, quantity and village; one optional total for the
// farmer's own trip costs. Every number comes from the API (real mandi prices x quantity; published mini-truck
// rates as a hint). Nothing is stored. Voice can fill the form (prefill from the voice card).

type Village = { village_id: string; name: string; name_kn: string | null; kind?: string };
type Opt = {
  mandi: string; mandi_kn?: string | null; road_km: number; price_date: string; days_old: number; modal_price: number; gross_total: number;
  in_hand_total: number | null; irregular: boolean | null; hire_low: number; hire_high: number;
  source?: string | null; arrivals_q?: number | null; govt?: Side | null; kmv?: Side | null;
};
type Side = { modal_price: number; price_date: string; days_old: number; variety: string; arrivals_q: number | null };
type Out = {
  crop: string; quantity: number; unit: string; quantity_q: number; extra_cost: number | null; options: Opt[];
  nearest: string | null; best: string | null; break_even_total: number | null; max_km: number;
  latest: { mandi: string; mandi_kn?: string | null; road_km: number; modal_price: number; price_date: string; days_old: number; variety: string }[];
  skipped: { mandi: string; reason: string }[];
  compared?: { variety: string | null; grade: string | null; kmv_variety?: string | null };
  kmv?: { mapped: boolean; fetched_at: string | null; error: string | null };
};
export type Prefill = { crop?: string | null; quantity?: number | null; unit?: string | null; kg_per_bag?: number | null; village?: string | null; run: boolean; nonce: number };

const CROPS: [string, StringKey][] = [["Tomato", "cropTomato"], ["Onion", "cropOnion"], ["Potato", "cropPotato"], ["Beans", "cropBeans"]];
const UNIT_KEY: Record<string, StringKey> = { crates: "unitCrates", bags: "unitBags", quintal: "unitQuintal", kg: "unitKg" };
const unitsFor = (crop: string) => (crop === "Tomato" ? ["crates", "quintal", "kg"] : ["bags", "quintal", "kg"]);
const inr = (n: number) => "₹" + Math.round(n).toLocaleString("en-IN");
const fill = (s: string, v: Record<string, string>) => s.replace(/\{(\w+)\}/g, (_, k) => v[k] ?? "");
const field = "mt-1 block min-h-12 w-full rounded-xl border border-stone-300 bg-cream px-3 text-base";

type CropList = { main: { name: string; kn: string }[]; more: { group: string; crops: { name: string; kn: string }[] }[] };
const GROUP_KEY: Record<string, StringKey> = { vegetables: "groupVeg", fruits: "groupFruit", grains_and_pulses: "groupGrain" };

// Which official source gave the price (D89): one line when data.gov.in and Krishi Marata Vahini agree, else the
// source used (the fresher) and the other source's own figure and date.
function SourceLine({ o, t, age }: { o: Opt; t: T; age: (d: number) => string }) {
  const g = o.govt, k = o.kmv;
  const agree = g && k && g.price_date === k.price_date && g.modal_price === k.modal_price;
  const used = o.source === "S21" ? "srcKmvShort" : "srcGovtShort";
  const other = o.source === "S21" ? g : k;
  return (
    <p className="mt-1 text-[11px] text-stone-600">
      {agree ? t("srcBothAgree") : fill(t("priceFrom"), { src: t(used) })}
      {!agree && other && <> · {t(o.source === "S21" ? "srcGovtShort" : "srcKmvShort")}: {inr(other.modal_price)} ({age(other.days_old)})</>}
      {k?.arrivals_q != null && <> · {fill(t("arrivedQ"), { q: k.arrivals_q.toLocaleString("en-IN") })}</>}
    </p>
  );
}

export function SellAdvisor({ t, lang, prefill, onVillage }: { t: T; lang: Lang; prefill?: Prefill | null; onVillage?: (v: { village_id: string; name: string } | null) => void }) {
  const [crop, setCrop] = useState("Tomato");
  const [list, setList] = useState<CropList | null>(null);
  const [quantity, setQuantity] = useState("");
  const [unit, setUnit] = useState("crates");
  const [kgBag, setKgBag] = useState("");
  const [extra, setExtra] = useState("");
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Village[]>([]);
  const [village, setVillage] = useState<Village | null>(null);
  const [out, setOut] = useState<Out | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const known = useKnown("sell");
  useEffect(() => {
    fetch("/api/sell/crops").then((r) => (r.ok ? r.json() : null)).then((d) => d && setList(d)).catch(() => undefined);
  }, []);
  useEffect(() => onVillage?.(village), [village, onVillage]);
  const top = useRef<HTMLElement>(null);
  const resultRef = useRef<HTMLDivElement>(null);
  const num = (s: string) => (s.trim() === "" || !Number.isFinite(Number(s)) ? null : Number(s));

  const pickCrop = (c: string) => {
    setCrop(c);
    setOut(null);
    if (!unitsFor(c).includes(unit)) setUnit(c === "Tomato" ? "crates" : "quintal");
  };
  const search = async (v: string): Promise<Village[]> => {
    setQ(v);
    setVillage(null);
    if (v.trim().length < 2) {
      setHits([]);
      return [];
    }
    const d = await fetch(`/api/map/villages?q=${encodeURIComponent(v)}`).then((r) => (r.ok ? r.json() : { villages: [] })).catch(() => ({ villages: [] }));
    setHits(d.villages ?? []);
    return d.villages ?? [];
  };
  const qtyOk = (num(quantity) ?? 0) > 0;
  const missing: StringKey | null = !qtyOk ? "needQuantity" : unit === "bags" && !((num(kgBag) ?? 0) > 0) ? "needKgBag" : !village ? "needVillage" : null;

  const run = async (v: Village | null = village, o: Partial<{ crop: string; quantity: string; unit: string; kgBag: string }> = {}) => {
    const c = o.crop ?? crop, qty = num(o.quantity ?? quantity), u = o.unit ?? unit, kg = num(o.kgBag ?? kgBag);
    if (!v || !qty) return;
    setBusy(true);
    setErr(null);
    setOut(null);
    try {
      const r = await fetch("/api/sell/compare", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ crop: c, village_id: v.village_id, quantity: qty, unit: u, kg_per_bag: u === "bags" ? kg : null, extra_cost: num(extra) }),
      });
      if (r.status === 503) throw new Error("sellNoPrices");
      if (!r.ok) throw new Error("sellFailed");
      setOut(await r.json());
      requestAnimationFrame(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
    } catch (e) {
      setErr((e as Error).message === "sellNoPrices" ? t("sellNoPrices") : t("sellFailed"));
    } finally {
      setBusy(false);
    }
  };

  // Voice filled the form: crop, quantity, unit, village. "Yes" also runs the comparison when nothing is missing.
  useEffect(() => {
    if (!prefill) return;
    // any crop in the list (main buttons or "More crops"), not only the four buttons
    const known = list ? new Set([...list.main.map((x) => x.name), ...list.more.flatMap((g) => g.crops.map((x) => x.name))]) : new Set(CROPS.map(([k]) => k));
    const c = prefill.crop && known.has(prefill.crop) ? prefill.crop : crop;
    const u0 = prefill.unit === "boxes" ? "crates" : prefill.unit === "quintals" ? "quintal" : prefill.unit ?? "";
    const u = unitsFor(c).includes(u0) ? u0 : "";
    setCrop(c);
    setUnit(u || (c === "Tomato" ? "crates" : "quintal"));
    const qty = u && prefill.quantity ? String(prefill.quantity) : "";
    setQuantity(qty);
    if (u === "bags" && prefill.kg_per_bag) setKgBag(String(prefill.kg_per_bag));
    setOut(null);
    top.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    (async () => {
      if (!prefill.village) return;
      const vs = await search(prefill.village);
      const exact = vs.filter((v) => v.name.toLowerCase() === prefill.village!.toLowerCase() || v.name_kn === prefill.village);
      const towns = exact.filter((v) => v.kind === "town" || v.kind === "city");
      const one = towns.length === 1 ? towns[0] : exact.length === 1 ? exact[0] : vs.length === 1 ? vs[0] : null;
      if (one) {
        setVillage(one);
        setHits([]);
        if (prefill.run && qty && (u !== "bags" || prefill.kg_per_bag)) run(one, { crop: c, quantity: qty, unit: u, kgBag: prefill.kg_per_bag ? String(prefill.kg_per_bag) : undefined });
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefill?.nonce]);

  const hire = known.mini_truck_hire;
  const unitLabel = (u: string) => t(UNIT_KEY[u] ?? "unitQuintal");
  const mname = (o: { mandi: string; mandi_kn?: string | null }) => (lang === "kn" && o.mandi_kn ? o.mandi_kn : o.mandi);
  const km = (n: number) => `${Math.round(n)} ${t("km")}`;
  const nameOf = (m: string | null) => mname(out?.options.find((o) => o.mandi === m) ?? { mandi: m ?? "" });
  const age = (d: number) => (d === 0 ? t("ageToday") : d === 1 ? t("ageYesterday") : fill(t("ageDays"), { n: String(d) }));

  return (
    <section ref={top} className="scroll-mt-4 rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
      <h2 className="text-lg font-semibold text-leaf-900">{t("sellTitle")}</h2>
      <p className="mt-1 text-sm text-stone-600">{t("sellSub")}</p>

      <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label={t("sellCrop")}>
        {CROPS.map(([k, label]) => (
          <button key={k} type="button" onClick={() => pickCrop(k)} aria-pressed={crop === k}
            className={`min-h-11 rounded-full px-4 text-sm font-medium ring-1 ${crop === k ? "bg-tomato-600 text-white ring-tomato-600" : "bg-white text-stone-800 ring-stone-300"}`}>
            {t(label)}
          </button>
        ))}
      </div>
      {list && (
        <label className="mt-2 block text-sm text-stone-700">
          {t("moreCrops")}
          <select value={CROPS.some(([k]) => k === crop) ? "" : crop} onChange={(e) => e.target.value && pickCrop(e.target.value)}
            className={`mt-1 block min-h-12 w-full rounded-xl border px-3 text-base ${CROPS.some(([k]) => k === crop) ? "border-stone-300 bg-cream" : "border-tomato-500 bg-white font-semibold"}`}>
            <option value="">{t("moreCropsPick")}</option>
            {list.more.map((g) => (
              <optgroup key={g.group} label={t(GROUP_KEY[g.group] ?? "groupVeg")}>
                {g.crops.map((c) => <option key={c.name} value={c.name}>{lang === "kn" ? `${c.kn} · ${c.name}` : `${c.name} · ${c.kn}`}</option>)}
              </optgroup>
            ))}
          </select>
        </label>
      )}

      <div className="mt-3 grid grid-cols-[1fr_auto] items-end gap-2">
        <label className="block text-sm text-stone-700">
          {t("sellHowMuch")}
          <input inputMode="decimal" value={quantity} onChange={(e) => setQuantity(e.target.value)} className={field} />
        </label>
        <select value={unit} onChange={(e) => setUnit(e.target.value)} aria-label={t("sellUnit")} className="min-h-12 rounded-xl border border-stone-300 bg-cream px-2 text-base">
          {unitsFor(crop).map((u) => <option key={u} value={u}>{unitLabel(u)}</option>)}
        </select>
      </div>
      {unit === "bags" && (
        <label className="mt-2 block text-sm text-stone-700">
          {t("sellKgBag")}
          <input inputMode="decimal" value={kgBag} onChange={(e) => setKgBag(e.target.value)} className={field} />
        </label>
      )}

      <label className="mt-3 block text-sm text-stone-700">
        {t("sellVillage")}
        <input value={village ? (lang === "kn" && village.name_kn ? village.name_kn : village.name) : q} onChange={(e) => search(e.target.value)}
          placeholder={t("searchVillage")} className={field} />
      </label>
      {!village && hits.length > 0 && (
        <ul className="mt-1 max-h-56 overflow-auto rounded-xl ring-1 ring-stone-200">
          {hits.map((v) => (
            <li key={v.village_id}>
              <button type="button" onClick={() => { setVillage(v); setHits([]); }} className="min-h-12 w-full px-3 text-left text-base hover:bg-leaf-50">
                {lang === "kn" && v.name_kn ? `${v.name_kn} · ${v.name}` : `${v.name}${v.name_kn ? ` · ${v.name_kn}` : ""}`}
                {v.kind && v.kind !== "village" ? <span className="text-xs text-stone-600"> ({v.kind})</span> : null}
              </button>
            </li>
          ))}
        </ul>
      )}
      {!village && q.trim().length >= 2 && hits.length === 0 && <p className="mt-1 text-xs text-amber-800">{t("villageNoMatch")}</p>}

      <label className="mt-3 block text-sm text-stone-700">
        {t("sellExtra")}
        <input inputMode="decimal" value={extra} onChange={(e) => setExtra(e.target.value)} className={field} />
      </label>
      <p className="mt-1 text-xs text-stone-600">{t("sellExtraHelp")}</p>
      {hire && (
        <p className="mt-1 rounded-lg bg-leaf-50 px-2.5 py-1.5 text-[11px] text-stone-700">
          {t("hireBasis")} ₹{hire.per_km_low}–₹{hire.per_km_high}/km + ₹{hire.base_low}–₹{hire.base_high} ·{" "}
          {hire.sources.map((s, i) => <span key={s.url}>{i > 0 && ", "}<a href={s.url} target="_blank" rel="noreferrer" className="underline">{s.operator}</a></span>)}
          {" "}· {t("phoneChecked")} {hire.sources[0]?.checked}
        </p>
      )}

      <button type="button" disabled={busy || missing !== null} onClick={() => run()}
        className="mt-4 min-h-12 w-full rounded-2xl bg-leaf-900 px-4 text-base font-semibold text-white disabled:opacity-50">
        {busy ? t("loading") : t("sellCompare")}
      </button>
      {missing && !busy && <p className="mt-1 text-center text-xs text-stone-600">{t(missing)}</p>}
      {err && <p role="alert" className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{err}</p>}

      {out && (
        <div ref={resultRef} className="mt-4 scroll-mt-4 space-y-2.5" aria-live="polite">
          {out.options.length > 0 ? (
            <>
              <p className="text-sm font-semibold text-leaf-900">{fill(t("sellResultHead"), { qty: `${out.quantity} ${unitLabel(out.unit)}` })}</p>
              {(out.compared?.variety || out.compared?.kmv_variety) && <p className="-mt-1 text-xs text-stone-600">{t("comparedVariety")}: {[out.compared.variety ?? out.compared.kmv_variety, out.compared.grade].filter(Boolean).join(" · ")}</p>}
              {out.options.map((o) => (
                <div key={o.mandi} className={`rounded-2xl p-4 ring-1 ${o.mandi === out.best ? "bg-leaf-50 ring-leaf-700" : "bg-white ring-stone-200"}`}>
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-semibold text-leaf-900">{mname(o)}</p>
                      <p className="text-xs text-stone-600">{km(o.road_km)} · {inr(o.modal_price)}{t("perQuintal")} · {age(o.days_old)}</p>
                    </div>
                    {o.mandi === out.best && <span className="shrink-0 rounded-full bg-leaf-700 px-2 py-0.5 text-[11px] font-semibold text-white">{t("bestToday")}</span>}
                  </div>
                  <p className="mt-2 text-2xl font-bold text-ink">{inr(o.in_hand_total ?? o.gross_total)}</p>
                  <p className="text-xs text-stone-600">
                    {o.in_hand_total != null ? fill(t("afterYourCosts"), { amount: inr(out.extra_cost ?? 0) }) : t("beforeYourCosts")}
                  </p>
                  <SourceLine o={o} t={t} age={age} />
                  <p className="mt-1 text-xs text-stone-700">{t("hireCardLine")} {inr(o.hire_low)}–{inr(o.hire_high)}</p>
                  {o.irregular && <p className="mt-1 rounded-md bg-turmeric-100 px-2 py-1 text-xs text-amber-900">{t("irregularFlag")}</p>}
                  <MandiCall market={o.mandi} lang={lang} t={t} />
                </div>
              ))}
              {out.break_even_total != null && out.best && out.nearest && (
                <p className="rounded-xl bg-stone-50 p-3 text-sm text-stone-800">
                  {fill(t("breakEvenLine"), { best: nameOf(out.best), nearest: nameOf(out.nearest), amount: inr(out.break_even_total) })}
                </p>
              )}
              <p className="text-[11px] text-stone-600">{t("youDecide")}</p>
            </>
          ) : (
            <>
              <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t("noFreshHead")}</p>
              {out.latest.map((l) => (
                <div key={l.mandi} className="rounded-xl bg-white p-3 text-sm ring-1 ring-stone-200">
                  <p className="font-semibold text-leaf-900">{mname(l)}</p>
                  <p className="text-xs text-stone-600">{km(l.road_km)} · {inr(l.modal_price)}{t("perQuintal")} · {age(l.days_old)} ({l.price_date})</p>
                  <MandiCall market={l.mandi} lang={lang} t={t} />
                </div>
              ))}
              {out.latest.length === 0 && <p className="text-sm text-stone-700">{fill(t("noMandiNear"), { km: String(out.max_km) })}</p>}
            </>
          )}
          {out.skipped.length > 0 && out.options.length > 0 && (
            <p className="text-[11px] text-stone-600">{fill(t("notComparedN"), { n: String(out.skipped.length) })}</p>
          )}
          {out.kmv?.mapped && out.kmv.error && <p className="text-[11px] text-stone-600">{t("kmvDown")}</p>}
          <p className="text-[11px] text-stone-600">{t("sellSourcesNote")}</p>
          <HelplineCall lang={lang} t={t} />
        </div>
      )}
    </section>
  );
}
