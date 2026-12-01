import { useEffect, useState } from "react";
import type { Lang } from "../i18n/strings";
import type { T } from "../i18n/useLang";
import { PhoneIcon } from "./Icons";

// Official phone numbers (GET /contacts, config/mandi_contacts.yaml). Each number shows the official page it came
// from and when it was checked. A mandi without a verified number gets the free market-price helpline instead.

export type Contact = {
  en: string; kn: string; phone: string; display: string; source: string; source_en: string; source_kn: string;
  source_date: string | null; checked: string; key?: string;
};
type Contacts = { checked: string; helplines: (Contact & { id: string })[]; mandis: Record<string, Contact>; lookup: Record<string, string>; storage_help?: StorageHelpData | null };

// Same rule as backend maaru.contacts.market_key: "Kolar APMC" / "KOLAR" -> "kolar"
export const marketKey = (name: string) => name.toLowerCase().replace(/\bapmc\b|\(f&v\)/g, "").replace(/[^a-z]/g, "");

let cache: Promise<Contacts | null> | null = null;
export function useContacts(): Contacts | null {
  const [c, setC] = useState<Contacts | null>(null);
  useEffect(() => {
    cache ??= fetch("/api/contacts").then((r) => (r.ok ? r.json() : null)).catch(() => null);
    let live = true;
    cache.then((d) => { if (live) setC(d); });
    return () => { live = false; };
  }, []);
  return c;
}

export function CallLink({ c, lang, t, compact = false }: { c: Contact; lang: Lang; t: T; compact?: boolean }) {
  return (
    <div className={compact ? "mt-2" : "mt-2 rounded-xl bg-leaf-50 p-2.5"}>
      <a href={`tel:${c.phone}`} className="flex min-h-11 items-center gap-3 rounded-xl bg-white px-3 py-2 text-sm font-semibold text-leaf-900 ring-1 ring-leaf-700 active:scale-[0.98]">
        <PhoneIcon className="h-5 w-5 shrink-0" />
        <span className="min-w-0 flex-1">
          <span className="block break-words leading-snug">{lang === "kn" ? c.kn : c.en}</span>
          <span className="block text-base tabular-nums">{c.display}</span>
        </span>
      </a>
      <p className="mt-1 text-[11px] text-stone-600">
        {t("phoneSource")}:{" "}
        <a href={c.source} target="_blank" rel="noreferrer" className="underline">{lang === "kn" ? c.source_kn : c.source_en}</a>
        {c.source_date && <> · {t("phonePageDate")} {c.source_date}</>} · {t("phoneChecked")} {c.checked}
      </p>
    </div>
  );
}

// The office number for one mandi, only if verified on an official page (never a guessed number).
export function MandiCall({ market, lang, t }: { market: string; lang: Lang; t: T }) {
  const c = useContacts();
  const office = c?.mandis[marketKey(market)];
  return office ? <CallLink c={office} lang={lang} t={t} compact /> : null;
}

// Shown once under a list of mandis: the free market-price helpline for any mandi without a verified office number.
export function HelplineCall({ lang, t }: { lang: Lang; t: T }) {
  const c = useContacts();
  const help = c?.helplines.find((h) => h.id === "market_price_helpline");
  if (!help) return null;
  return (
    <div className="rounded-2xl bg-white p-3 shadow-sm ring-1 ring-stone-100">
      <p className="text-[11px] text-stone-600">{t("phoneNoOffice")}</p>
      <CallLink c={help} lang={lang} t={t} compact />
    </div>
  );
}

export function Helplines({ lang, t }: { lang: Lang; t: T }) {
  const c = useContacts();
  if (!c) return null;
  return (
    <section className="rounded-3xl bg-white p-4 shadow-sm ring-1 ring-leaf-100">
      <h3 className="font-semibold text-leaf-900">{t("phonesTitle")}</h3>
      {c.helplines.map((h) => <CallLink key={h.id} c={h} lang={lang} t={t} />)}
      {Object.values(c.mandis).map((m) => <CallLink key={m.key ?? m.phone} c={m} lang={lang} t={t} />)}
      {c.lookup.agmarknet_market_profile && (
        <p className="mt-2 text-[11px] text-stone-600">
          {t("phoneLookupHelp")}{" "}
          <a href={c.lookup.agmarknet_market_profile} target="_blank" rel="noreferrer" className="underline">{t("phoneLookup")}</a>
        </p>
      )}
    </section>
  );
}

type StorageHelpData = {
  source: string; source_en: string; source_kn: string; source_date: string | null; checked: string;
  districts: { district_en: string; district_kn: string; offices: { kn: string; en: string; place_kn: string; phone: string; display: string }[] }[];
};

// Horticulture Department district/taluk offices (official list, S27): who to call about storing and handling a
// harvest. The farmer picks a district; the choice is remembered on this phone only.
export function StorageHelp({ lang, t }: { lang: Lang; t: T }) {
  const c = useContacts();
  const [district, setDistrict] = useState(() => localStorage.getItem("maaru.district") ?? "");
  const h = c?.storage_help;
  const kcc = c?.helplines.find((x) => x.id === "kisan_call_centre");
  if (!c) return null;
  const pick = h?.districts.find((d) => d.district_en === district);
  return (
    <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
      <h3 className="font-semibold text-leaf-900">{t("storeHelpTitle")}</h3>
      <p className="mt-1 text-sm text-stone-600">{t("storeHelpSub")}</p>
      {h && (
        <>
          <label className="mt-2 block text-sm text-stone-700">
            {t("storeHelpDistrict")}
            <select value={district} onChange={(e) => { setDistrict(e.target.value); localStorage.setItem("maaru.district", e.target.value); }}
              className="mt-1 block min-h-11 w-full rounded-xl border border-stone-300 px-3">
              <option value="">{t("storeHelpPick")}</option>
              {h.districts.map((d) => <option key={d.district_en} value={d.district_en}>{lang === "kn" ? d.district_kn : d.district_en}</option>)}
            </select>
          </label>
          {pick?.offices.map((o) => (
            <a key={o.kn + o.phone} href={`tel:${o.phone}`} className="mt-2 flex min-h-11 items-center gap-3 rounded-xl bg-white px-3 py-2 text-sm font-semibold text-leaf-900 ring-1 ring-leaf-700">
              <PhoneIcon className="h-5 w-5 shrink-0" />
              <span className="min-w-0 flex-1">
                <span className="block break-words leading-snug">{lang === "kn" ? o.kn : `${o.en}, ${o.place_kn}`}</span>
                <span className="block text-base tabular-nums">{o.display}</span>
              </span>
            </a>
          ))}
          <p className="mt-2 text-[11px] text-stone-600">
            {t("phoneSource")}: <a href={h.source} target="_blank" rel="noreferrer" className="underline">{lang === "kn" ? h.source_kn : h.source_en}</a>
            {h.source_date && <> · {t("phonePageDate")} {h.source_date}</>} · {t("phoneChecked")} {h.checked}
          </p>
        </>
      )}
      {kcc && <CallLink c={kcc} lang={lang} t={t} />}
    </section>
  );
}
