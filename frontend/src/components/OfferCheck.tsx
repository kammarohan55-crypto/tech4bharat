import { useEffect, useRef, useState, type ReactNode } from "react";
import { offerStrings } from "../i18n/offerStrings";
import type { Lang, StringKey } from "../i18n/strings";
import type { T } from "../i18n/useLang";
import { createSpeechAudio } from "../speechAudio";
import { ScaleIcon } from "./Icons";
import { OfferVoice, type OfferSlots } from "./OfferVoice";

type Unit = "kg" | "quintal" | "bags" | "crates";
type PriceUnit = "kg" | "quintal" | "bag" | "crate" | "lot";
type Payment = "today" | "later" | "unknown";
type Basis = "reported" | "quoted" | "none";
type MarketRow = {
  id: string;
  market: string;
  market_kn: string | null;
  district: string;
  variety: string;
  grade: string | null;
  date: string;
  source: string;
  source_url: string;
  price_per_quintal: number;
  fresh: boolean;
  phone: string | null;
};
type MarketRows = { rows: MarketRow[]; districts: string[] };
type Result = {
  trader_gross: number;
  trader_net: number;
  mandi_gross: number | null;
  mandi_net: number | null;
  difference: number | null;
  break_even_price: number | null;
  break_even_unit: PriceUnit;
  reference: MarketRow | null;
  basis: Basis;
  reason: "no_reference" | "stale_reference" | "missing_cost" | null;
  trader_payment: Payment;
  mandi_payment: Payment;
};
type Draft = {
  crop: string;
  quantity: string;
  unit: Unit | "";
  kgBag: string;
  traderPrice: string;
  priceUnit: PriceUnit | "";
  traderDeductions: string;
  traderPayment: Payment | "";
  basis: Basis | "";
  district: string;
  referenceId: string;
  gradeMatches: boolean;
  mandiQuote: string;
  mandiCost: string;
  mandiPayment: Payment | "";
};
type Crop = { name: string; kn: string };
type CropList = { main: Crop[]; more: { group: string; crops: Crop[] }[] };
type Step = "crop" | "quantity" | "weight" | "traderPrice" | "traderDeductions" | "traderPayment" | "reference" | "mandiQuote" | "mandiCost" | "mandiPayment";

const EMPTY: Draft = {
  crop: "", quantity: "", unit: "", kgBag: "", traderPrice: "", priceUnit: "", traderDeductions: "",
  traderPayment: "", basis: "", district: "", referenceId: "", gradeMatches: false, mandiQuote: "", mandiCost: "", mandiPayment: "",
};
const CORE_CROPS: Record<string, StringKey> = { Tomato: "cropTomato", Onion: "cropOnion", Potato: "cropPotato", Beans: "cropBeans" };
const UNIT_LABEL: Record<Unit, StringKey> = { kg: "unitKg", quintal: "unitQuintal", bags: "unitBags", crates: "unitCrates" };
const PRICE_LABEL = { kg: "perKg", quintal: "perQuintal", bag: "perBag", crate: "perCrate", lot: "perLot" } as const;
const BASIS_LABEL = { reported: "reported", quoted: "quoted", none: "noReference" } as const;
const PAYMENTS: Payment[] = ["today", "later", "unknown"];
const OFFER_QUESTIONS = ["crop", "quantity", "weight", "traderPrice", "traderDeductions", "traderPayment"] as const;
const field = "mt-1 block min-h-12 w-full min-w-0 rounded-xl border border-stone-300 bg-cream px-3 text-base";
const primary = "min-h-12 rounded-xl bg-leaf-900 px-4 text-sm font-semibold text-white disabled:opacity-50";
const secondary = "min-h-12 rounded-xl border border-leaf-700 px-4 text-sm font-semibold text-leaf-900 disabled:opacity-50";
const money = (value: number) => `₹${value.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

function number(value: string): number | null {
  const text = value.trim().replace(/[೦-೯]/g, (digit) => String(digit.charCodeAt(0) - "೦".charCodeAt(0)));
  if (!/^(?:(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})(?:\.\d+)?|\.\d+)$/.test(text)) return null;
  const parsed = Number(text.replace(/,/g, ""));
  return Number.isFinite(parsed) ? parsed : null;
}

function entry(value: number | null | undefined) {
  return value == null ? "" : String(value);
}

function isPayment(value: string | null): value is Payment {
  return PAYMENTS.some((payment) => payment === value);
}

const positive = (value: string) => (number(value) ?? 0) > 0;
const usesPackages = (unit: Draft["unit"]) => unit === "bags" || unit === "crates";

function allowedPriceUnits(unit: Draft["unit"]): PriceUnit[] {
  if (unit === "bags") return ["kg", "quintal", "bag", "lot"];
  if (unit === "crates") return ["kg", "quintal", "crate", "lot"];
  return ["kg", "quintal", "lot"];
}

function offerSteps(draft: Draft) {
  return OFFER_QUESTIONS.filter((step) => step !== "weight" || usesPackages(draft.unit));
}

function validOffer(draft: Draft) {
  return {
    crop: Boolean(draft.crop),
    quantity: positive(draft.quantity) && Boolean(draft.unit),
    weight: positive(draft.kgBag),
    traderPrice: positive(draft.traderPrice) && draft.priceUnit !== "" && allowedPriceUnits(draft.unit).includes(draft.priceUnit),
    traderDeductions: number(draft.traderDeductions) !== null,
    traderPayment: Boolean(draft.traderPayment),
  };
}

function AmountField({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return (
    <label className="block text-sm font-medium text-stone-800">
      {label}
      <input className={field} inputMode="decimal" value={value} onChange={(event) => onChange(event.target.value)} maxLength={24} />
    </label>
  );
}

function MarketDetails({ row, lang, t, explainAge = true }: { row: MarketRow; lang: Lang; t: T; explainAge?: boolean }) {
  const s = offerStrings(lang);
  const market = lang === "kn" ? row.market_kn ?? row.market : row.market;
  const source = row.source === "S21" ? t("srcKmvShort") : row.source === "S3" || row.source === "S3b" ? t("srcGovtShort") : row.source;
  return (
    <div className="rounded-xl bg-stone-50 p-3 text-sm text-stone-800">
      <p className="break-words font-semibold text-leaf-900">{market} · {row.district}</p>
      <p className="break-words">{row.variety} · {row.grade || s("ungraded")}</p>
      <p>{money(row.price_per_quintal)} {s("perQuintal")} · <time dateTime={row.date}>{row.date}</time></p>
      {row.source_url && <a href={row.source_url} target="_blank" rel="noreferrer" className="inline-flex min-h-11 items-center font-medium text-leaf-800 underline">{source}</a>}
      {explainAge && !row.fresh && <p className="mt-1 text-amber-900">{s("stale")}</p>}
      {row.phone && /^\+?[\d -]+$/.test(row.phone) && <a href={`tel:${row.phone.replace(/[ -]/g, "")}`} className="flex min-h-11 items-center font-medium text-leaf-800 underline">{s("phone")} · {row.phone}</a>}
    </div>
  );
}

export function OfferCheck({ t, lang }: { t: T; lang: Lang }) {
  const s = offerStrings(lang);
  const [open, setOpen] = useState(false);
  return (
    <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
        className="flex min-h-11 w-full items-center gap-3 text-left text-leaf-900">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-leaf-100 text-leaf-800"><ScaleIcon className="h-5 w-5" /></span>
        <span className="min-w-0 flex-1">
          <span className="block text-lg font-bold">{s("title")}</span>
          <span className="block text-sm font-normal text-stone-600">{s("subtitle")}</span>
        </span>
        <span aria-hidden className="text-xl">{open ? "−" : "+"}</span>
      </button>
      {open && <OfferForm t={t} lang={lang} />}
    </section>
  );
}

function OfferForm({ t, lang }: { t: T; lang: Lang }) {
  const s = offerStrings(lang);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [step, setStep] = useState<Step | "review" | "result">("crop");
  const [editing, setEditing] = useState(false);
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [consent, setConsent] = useState(false);
  const [voiceNotice, setVoiceNotice] = useState<"voiceFilled" | "voiceEmpty" | null>(null);
  const [crops, setCrops] = useState<CropList | null>(null);
  const [markets, setMarkets] = useState<{ crop: string; data: MarketRows | null } | null>(null);
  const [retry, setRetry] = useState(0);
  const [error, setError] = useState<"invalid" | "checkFailed" | "referenceChanged" | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const [speechAudio] = useState(createSpeechAudio);
  const [playError, setPlayError] = useState(false);
  const [playing, setPlaying] = useState(false);
  const request = useRef<AbortController | null>(null);
  const player = useRef<HTMLAudioElement | null>(null);
  const speaking = useRef<symbol | null>(null);
  const title = useRef<HTMLHeadingElement | null>(null);
  const shouldFocus = useRef(false);

  useEffect(() => () => {
    request.current?.abort();
    speaking.current = null;
    player.current?.pause();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/sell/crops", { signal: controller.signal }).then((response) => response.ok ? response.json() : null)
      .then((data: CropList | null) => { if (!controller.signal.aborted) setCrops(data); }).catch(() => undefined);
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!draft.crop || draft.basis !== "reported") return;
    const crop = draft.crop;
    const controller = new AbortController();
    fetch(`/api/offers/markets?crop=${encodeURIComponent(crop)}`, { signal: controller.signal })
      .then((response) => response.ok ? response.json() : null)
      .then((data: MarketRows | null) => { if (!controller.signal.aborted) setMarkets({ crop, data }); })
      .catch(() => { if (!controller.signal.aborted) setMarkets({ crop, data: null }); });
    return () => controller.abort();
  }, [draft.crop, draft.basis, retry]);

  useEffect(() => {
    if (shouldFocus.current) title.current?.focus();
  }, [step]);

  function go(next: typeof step) {
    stopAudio();
    setPlayError(false);
    shouldFocus.current = true;
    setError(null);
    setStep(next);
  }

  function update(changes: Partial<Draft>) {
    setDraft((current) => ({ ...current, ...changes }));
    setError(null);
  }

  function onSlots(slots: OfferSlots) {
    const unit = Object.keys(UNIT_LABEL).find((key) => key === slots.unit) as Unit | undefined;
    const priceUnit = Object.keys(PRICE_LABEL).find((key) => key === slots.price_unit) as PriceUnit | undefined;
    const supportedCrop = [...Object.keys(CORE_CROPS), ...(crops?.more.flatMap((group) => group.crops.map((crop) => crop.name)) ?? [])]
      .find((crop) => crop.toLowerCase() === slots.crop?.toLowerCase());
    const changes: Partial<Draft> = {
      ...(supportedCrop && { crop: supportedCrop, district: "", referenceId: "", gradeMatches: false }),
      ...(slots.quantity != null && { quantity: entry(slots.quantity) }),
      ...(unit && { unit, kgBag: entry(slots.kg_per_bag) }),
      ...(slots.trader_price != null && { traderPrice: entry(slots.trader_price) }),
      ...(priceUnit && { priceUnit }),
      ...(slots.trader_deductions != null && { traderDeductions: entry(slots.trader_deductions) }),
      ...(slots.mandi_cost != null && { mandiCost: entry(slots.mandi_cost) }),
      ...(isPayment(slots.trader_payment) && { traderPayment: slots.trader_payment }),
    };
    update(changes);
    setVoiceNotice(Object.keys(changes).length ? "voiceFilled" : "voiceEmpty");
    setVoiceOpen(false);
    const filled = { ...draft, ...changes };
    const valid = validOffer(filled);
    const missing = offerSteps(filled).find((question) => !valid[question]);
    go(missing ?? "reference");
  }

  const marketData = markets?.crop === draft.crop ? markets.data : undefined;
  const row = marketData?.rows.find((item) => item.id === draft.referenceId);
  const usesContainers = usesPackages(draft.unit);
  const compareMandi = draft.basis === "quoted" || (draft.basis === "reported" && !!row?.fresh);
  const priceUnits = allowedPriceUnits(draft.unit);
  const questions: Step[] = [...offerSteps(draft), "reference"];
  if (draft.basis === "quoted") questions.push("mandiQuote");
  if (compareMandi) questions.push("mandiCost", "mandiPayment");

  const valid: Record<Step, boolean> = {
    ...validOffer(draft),
    reference: draft.basis === "none" || draft.basis === "quoted" || !!(draft.basis === "reported" && row && (!row.fresh || draft.gradeMatches)),
    mandiQuote: positive(draft.mandiQuote),
    mandiCost: !draft.mandiCost.trim() || number(draft.mandiCost) !== null,
    mandiPayment: Boolean(draft.mandiPayment),
  };

  function next() {
    if (step === "review" || step === "result") return;
    if (!valid[step]) {
      setError("invalid");
      return;
    }
    if (editing) {
      const missing = questions.find((question) => !valid[question]);
      if (!missing) setEditing(false);
      go(missing ?? "review");
      return;
    }
    go(questions[questions.indexOf(step) + 1] ?? "review");
  }

  function edit(question: Step) {
    setEditing(true);
    go(question);
  }

  async function compare() {
    const missing = questions.find((question) => !valid[question]);
    if (missing) {
      edit(missing);
      return;
    }
    stopAudio();
    setBusy(true);
    setError(null);
    const controller = new AbortController();
    request.current = controller;
    try {
      const response = await fetch("/api/offers/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          crop: draft.crop,
          quantity: number(draft.quantity),
          unit: draft.unit,
          kg_per_bag: usesContainers ? number(draft.kgBag) : null,
          trader_price: number(draft.traderPrice),
          price_unit: draft.priceUnit,
          trader_deductions: number(draft.traderDeductions),
          trader_payment: draft.traderPayment,
          reference_id: draft.basis === "reported" ? row?.id : null,
          mandi_price_per_quintal: draft.basis === "quoted" ? number(draft.mandiQuote) : null,
          mandi_cost: compareMandi ? number(draft.mandiCost) : null,
          mandi_payment: compareMandi ? draft.mandiPayment : "unknown",
          district: draft.basis === "reported" ? draft.district || null : null,
        }),
        signal: controller.signal,
      });
      if (response.status === 409 && draft.basis === "reported") {
        update({ referenceId: "", gradeMatches: false });
        setMarkets(null);
        setRetry((count) => count + 1);
        edit("reference");
        setError("referenceChanged");
        return;
      }
      if (!response.ok) throw new Error("Offer check failed");
      const data: Result = await response.json();
      if (controller.signal.aborted) return;
      setResult(data);
      go("result");
    } catch {
      if (!controller.signal.aborted) setError("checkFailed");
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  async function speak(text: string) {
    if (speaking.current) return;
    const token = Symbol();
    speaking.current = token;
    setPlaying(true);
    setPlayError(false);
    try {
      const source = await speechAudio(text, lang, consent);
      if (speaking.current !== token) return;
      const audio = new Audio(source);
      player.current = audio;
      audio.onended = () => { if (speaking.current === token) stopAudio(); };
      await audio.play();
    } catch {
      if (speaking.current === token) {
        stopAudio();
        setPlayError(true);
      }
    }
  }

  function stopAudio() {
    speaking.current = null;
    player.current?.pause();
    setPlaying(false);
  }

  function reset() {
    setVoiceNotice(null);
    setDraft(EMPTY);
    setResult(null);
    setEditing(false);
    go("crop");
  }

  const cropGroup = (group: string) => group === "vegetables" ? t("groupVeg") : group === "fruits" ? t("groupFruit") : t("groupGrain");
  const cropsByName = crops?.more.flatMap((group) => group.crops).find((crop) => crop.name === draft.crop);
  const cropName = draft.crop in CORE_CROPS ? t(CORE_CROPS[draft.crop]) : (lang === "kn" ? cropsByName?.kn ?? draft.crop : draft.crop);
  const select = <V extends string>(label: string, value: V | "", options: readonly V[], display: (value: V) => string, change: (value: V | "") => void) => (
    <label className="block min-w-0 text-sm font-medium text-stone-800">
      {label}
      <select aria-label={label} className={field} value={value} onChange={(event) => change(event.target.value as V | "")}>
        <option value="">{s("pick")}</option>
        {options.map((option) => <option key={option} value={option}>{display(option)}</option>)}
      </select>
    </label>
  );

  const selectedRows = marketData?.rows.filter((item) => !draft.district || item.district === draft.district) ?? [];
  const questionFields: Record<Step, ReactNode> = {
    crop: (
      <select aria-label={s("crop")} className={field} value={draft.crop} onChange={(event) => update({ crop: event.target.value, district: "", referenceId: "", gradeMatches: false })}>
        <option value="">{s("pick")}</option>
        {Object.entries(CORE_CROPS).map(([name, key]) => <option key={name} value={name}>{t(key)}</option>)}
        {crops?.more.map((group) => (
          <optgroup key={group.group} label={cropGroup(group.group)}>
            {group.crops.map((crop) => <option key={crop.name} value={crop.name}>{lang === "kn" ? crop.kn : crop.name}</option>)}
          </optgroup>
        ))}
      </select>
    ),
    quantity: (
      <div className="grid grid-cols-2 gap-3">
        <AmountField label={s("quantityValue")} value={draft.quantity} onChange={(quantity) => update({ quantity })} />
        {select(s("quantityUnit"), draft.unit, Object.keys(UNIT_LABEL) as Unit[], (unit) => t(UNIT_LABEL[unit]), (unit) => update({ unit, kgBag: "" }))}
      </div>
    ),
    weight: <AmountField label={t("unitKg")} value={draft.kgBag} onChange={(kgBag) => update({ kgBag })} />,
    traderPrice: (
      <div className="grid grid-cols-2 gap-3">
        <AmountField label={s("rupees")} value={draft.traderPrice} onChange={(traderPrice) => update({ traderPrice })} />
        {select(s("priceUnit"), draft.priceUnit, priceUnits, (unit) => s(PRICE_LABEL[unit]), (priceUnit) => update({ priceUnit }))}
      </div>
    ),
    traderDeductions: (
      <>
        <p className="text-sm text-stone-600">{s("deductionHint")}</p>
        <AmountField label={s("rupees")} value={draft.traderDeductions} onChange={(traderDeductions) => update({ traderDeductions })} />
      </>
    ),
    traderPayment: select(s("payment"), draft.traderPayment, PAYMENTS, (payment) => s(payment), (traderPayment) => update({ traderPayment })),
    reference: (
      <>
        {select(s("reference"), draft.basis, ["reported", "quoted", "none"] as const, (basis) => s(BASIS_LABEL[basis]), (basis) => update({ basis, referenceId: "", gradeMatches: false }))}
        {draft.basis === "reported" && marketData === undefined && <p role="status" className="text-sm text-stone-600">{t("loading")}</p>}
        {draft.basis === "reported" && marketData === null && (
          <p role="status" className="text-sm text-amber-900">
            {s("referenceUnavailable")} <button type="button" className="min-h-11 font-semibold underline" onClick={() => { setMarkets(null); setRetry(retry + 1); }}>{s("tryAgain")}</button>
          </p>
        )}
        {draft.basis === "reported" && marketData && marketData.rows.length === 0 && <p className="text-sm text-amber-900">{s("noRows")}</p>}
        {draft.basis === "reported" && marketData && marketData.rows.length > 0 && (
          <>
            <label className="block text-sm font-medium text-stone-800">
              {s("district")}
              <select aria-label={s("district")} className={field} value={draft.district} onChange={(event) => update({ district: event.target.value, referenceId: "", gradeMatches: false })}>
                <option value="">{s("allDistricts")}</option>
                {marketData.districts.map((district) => <option key={district}>{district}</option>)}
              </select>
            </label>
            <label className="block text-sm font-medium text-stone-800">
              {s("marketRow")}
              <select aria-label={s("marketRow")} className={field} value={draft.referenceId} onChange={(event) => update({ referenceId: event.target.value, gradeMatches: false })}>
                <option value="">{s("pick")}</option>
                {selectedRows.map((item) => <option key={item.id} value={item.id}>{lang === "kn" ? item.market_kn ?? item.market : item.market} · {item.variety} · {item.grade || s("ungraded")} · {item.date}</option>)}
              </select>
            </label>
            {row && <MarketDetails row={row} lang={lang} t={t} />}
            {row?.fresh && (
              <label className="flex min-h-11 items-center gap-3 text-sm text-leaf-900">
                <input type="checkbox" checked={draft.gradeMatches} onChange={(event) => update({ gradeMatches: event.target.checked })} className="h-6 w-6 shrink-0" />
                {s("exactMatch")}
              </label>
            )}
          </>
        )}
      </>
    ),
    mandiQuote: <><p className="text-sm text-stone-600">{s("mandiQuoteHint")}</p><AmountField label={s("rupees")} value={draft.mandiQuote} onChange={(mandiQuote) => update({ mandiQuote })} /></>,
    mandiCost: <><p className="text-sm text-stone-600">{s("mandiCostHint")}</p><AmountField label={s("rupees")} value={draft.mandiCost} onChange={(mandiCost) => update({ mandiCost })} /></>,
    mandiPayment: select(s("payment"), draft.mandiPayment, PAYMENTS, (payment) => s(payment), (mandiPayment) => update({ mandiPayment })),
  };

  const summary: Record<Step, ReactNode> = {
    crop: cropName,
    quantity: `${draft.quantity} ${draft.unit ? t(UNIT_LABEL[draft.unit]) : ""}`,
    weight: `${draft.kgBag} ${t("unitKg")}`,
    traderPrice: `${money(number(draft.traderPrice) ?? 0)} ${draft.priceUnit ? s(PRICE_LABEL[draft.priceUnit]) : ""}`,
    traderDeductions: money(number(draft.traderDeductions) ?? 0),
    traderPayment: s(draft.traderPayment || "unknown"),
    reference: row && draft.basis === "reported" ? <MarketDetails row={row} lang={lang} t={t} /> : s(draft.basis ? BASIS_LABEL[draft.basis] : "unknown"),
    mandiQuote: `${money(number(draft.mandiQuote) ?? 0)} ${s("perQuintal")}`,
    mandiCost: number(draft.mandiCost) === null ? s("unknown") : money(number(draft.mandiCost)!),
    mandiPayment: s(draft.mandiPayment || "unknown"),
  };

  const reviewSpeech = [
    s("offerRead", {
      crop: cropName,
      quantity: String(summary.quantity),
      price: String(summary.traderPrice),
      deductions: String(summary.traderDeductions),
      payment: String(summary.traderPayment),
    }),
    usesContainers && s("packageRead", { weight: String(summary.weight) }),
    draft.basis === "none" && s("missingReference"),
    draft.basis === "quoted" && s("quoteRead", { price: String(summary.mandiQuote) }),
    draft.basis === "reported" && row && s("reportedRead", {
      market: lang === "kn" ? row.market_kn ?? row.market : row.market,
      price: `${money(row.price_per_quintal)} ${s("perQuintal")}`,
      variety: row.variety,
      grade: row.grade ?? s("ungraded"),
      date: row.date,
    }),
    draft.basis === "reported" && row && !row.fresh && s("stale"),
    compareMandi && s("mandiTermsRead", { cost: String(summary.mandiCost), payment: String(summary.mandiPayment) }),
  ].filter(Boolean).join(" ");

  const difference = result?.difference;
  const comparison = difference == null ? "" : difference === 0 ? s("even") : s(difference > 0 ? "mandiMore" : "traderMore", { amount: money(Math.abs(difference)) });
  const noEstimate = result?.reason ? s(result.reason === "missing_cost" ? "missingCost" : result.reason === "stale_reference" ? "stale" : "missingReference") : "";
  const resultSpeech = result ? [
    s("traderRead", { amount: money(result.trader_net), payment: s(result.trader_payment) }),
    result.mandi_net === null ? noEstimate : s("mandiRead", { amount: money(result.mandi_net), payment: s(result.mandi_payment) }),
    comparison,
  ].filter(Boolean).join(" ") : "";

  const audioConsent = (
    <label className="flex min-h-11 items-start gap-3 text-xs text-stone-700">
      <input type="checkbox" checked={consent} disabled={busy} onChange={(event) => { setConsent(event.target.checked); if (!event.target.checked) stopAudio(); }} className="h-6 w-6 shrink-0" />{s("consent")}
    </label>
  );

  return (
    <div className="mt-4 space-y-4 border-t border-stone-200 pt-3">
      {step !== "review" && step !== "result" && (
        <div>
          <button type="button" aria-expanded={voiceOpen} onClick={() => setVoiceOpen(!voiceOpen)} className="min-h-11 text-sm font-semibold text-leaf-900 underline">
            {s("voice")}
          </button>
          {voiceOpen && <OfferVoice t={t} lang={lang} consent={consent} onConsent={setConsent} onSlots={onSlots} />}
          {voiceNotice && <p role="status" className="rounded-xl bg-leaf-50 p-2 text-sm text-leaf-900">{s(voiceNotice)}</p>}
        </div>
      )}
      {step !== "review" && step !== "result" && (
        <form onSubmit={(event) => { event.preventDefault(); next(); }} className="space-y-2">
          <h2 ref={title} tabIndex={-1} className="text-lg font-bold text-leaf-900">{s(step)}</h2>
          {questionFields[step]}
          {error && <p role="alert" className="text-sm text-tomato-800">{s(error)}</p>}
          <div className="flex justify-between gap-3 pt-2">
            {(step !== "crop" || editing) && <button type="button" className={secondary} onClick={() => {
              if (editing) { setEditing(false); go("review"); }
              else go(questions[questions.indexOf(step) - 1]);
            }}>{s("back")}</button>}
            <button type="submit" className={`${primary} ml-auto`}>{s("next")}</button>
          </div>
        </form>
      )}
      {step === "review" && (
        <div className="space-y-3">
          <h2 ref={title} tabIndex={-1} className="text-lg font-bold text-leaf-900">{s("review")}</h2>
          <p className="text-sm text-stone-700">{s("reviewHint")}</p>
          <dl className="divide-y divide-stone-200 rounded-xl bg-stone-50 px-3">
            {questions.map((question) => (
              <div key={question} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 py-2">
                <dt className="text-xs text-stone-600">{s(question)}</dt>
                <dd className="col-start-1 break-words text-sm font-medium text-leaf-900">{summary[question]}</dd>
                <dd className="col-start-2 row-span-2 row-start-1"><button type="button" disabled={busy} onClick={() => edit(question)} aria-label={`${s("edit")} · ${s(question)}`} className="min-h-11 px-2 text-sm font-semibold text-leaf-900 underline">{s("edit")}</button></dd>
              </div>
            ))}
          </dl>
          {error && <p role="alert" className="text-sm text-tomato-800">{s(error)}</p>}
          {audioConsent}
          <button type="button" disabled={!consent || playing || busy} className={secondary} onClick={() => speak(reviewSpeech)}>{s("listenReview")}</button>
          {playError && <p role="alert" className="text-sm text-tomato-800">{t("playbackUnavailable")}</p>}
          <button type="button" disabled={busy} onClick={compare} className={`${primary} w-full`}>{s(busy ? "wait" : "confirm")}</button>
        </div>
      )}
      {step === "result" && result && (
        <div className="space-y-3">
          <h2 ref={title} tabIndex={-1} className="text-lg font-bold text-leaf-900">{s("result")}</h2>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <div className="rounded-xl bg-leaf-50 p-3 text-sm text-leaf-900">
              <h3 className="font-bold">{s("resultTrader")}</h3>
              <p>{s("gross")} · {money(result.trader_gross)}</p>
              <p className="font-semibold">{s("net")} · {money(result.trader_net)}</p>
              <p>{s("payment")} · {s(result.trader_payment)}</p>
            </div>
            {result.mandi_gross !== null && (
              <div className="rounded-xl bg-leaf-50 p-3 text-sm text-leaf-900">
                <h3 className="font-bold">{s("resultMandi")}</h3>
                <p>{s("mandiGross")} · {money(result.mandi_gross)}</p>
                {result.mandi_net !== null && <p className="font-semibold">{s("net")} · {money(result.mandi_net)}</p>}
                <p>{s("payment")} · {s(result.mandi_payment)}</p>
              </div>
            )}
          </div>
          {comparison && <p className="rounded-xl bg-leaf-900 p-3 text-sm font-semibold text-white">{comparison}</p>}
          {result.break_even_price !== null && <p className="text-sm text-stone-800">{s("breakEven", { price: `${money(result.break_even_price)} ${s(PRICE_LABEL[result.break_even_unit])}` })}</p>}
          {noEstimate && <p className="rounded-xl bg-turmeric-100 p-3 text-sm text-stone-800">{noEstimate}</p>}
          {result.reference && <MarketDetails row={result.reference} lang={lang} t={t} explainAge={false} />}
          {result.basis !== "none" && result.mandi_gross !== null && <p className="text-sm text-stone-700">{s(result.basis === "quoted" ? "quoteBasis" : "reportBasis")}</p>}
          {audioConsent}
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={!consent || playing} className={secondary} onClick={() => speak(resultSpeech)}>{s("listen")}</button>
            <button type="button" className={secondary} onClick={reset}>{s("restart")}</button>
          </div>
          {playError && <p role="alert" className="text-sm text-tomato-800">{t("playbackUnavailable")}</p>}
        </div>
      )}
    </div>
  );
}
