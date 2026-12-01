import { useEffect, useState } from "react";
import type { Lang } from "../i18n/strings";
import type { T } from "../i18n/useLang";

type Link = { en: string; kn: string; url: string };
export type PolicyEvent = Link & { id: string; announced: string; active_guard: boolean };
type Directory = { checked: string; entries: Link[] };
export type GrainStocks = { grain: "rice" | "wheat"; as_of: string; lakh_tonnes: number; url: string; observed_at: string; published_at: string | null };

export function StorageSources({ events, stocks, lang, t }: { events: PolicyEvent[]; stocks?: GrainStocks | null; lang: Lang; t: T }) {
  const [open, setOpen] = useState(false);
  const [directory, setDirectory] = useState<Directory>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!open || directory) return;
    const req = new AbortController();
    setFailed(false);
    fetch("/api/storage/contacts", { signal: req.signal })
      .then(r => { if (!r.ok) throw Error(); return r.json(); })
      .then((value: Directory) => { if (!req.signal.aborted) setDirectory(value); })
      .catch(() => { if (!req.signal.aborted) setFailed(true); });
    return () => req.abort();
  }, [open, directory]);
  return <>
    {stocks && <p className="mt-3 text-sm text-stone-700">
      <a className="block py-2.5 leading-snug underline" href={stocks.url}>
        {t(stocks.grain === "rice" ? "storagePublicRice" : "storagePublicWheat")} · {stocks.as_of} · {stocks.lakh_tonnes.toLocaleString(lang === "kn" ? "kn-IN" : "en-IN")} {t("storageLakhTonnes")}
      </a>
      <span className="block text-xs">{t("storageChecked")} {stocks.observed_at} · {stocks.published_at
        ? `${t("storagePublished")} ${stocks.published_at}` : t("storagePublicationUnknown")}</span>
    </p>}
    {events.length > 0 && <details className="mt-3 rounded-xl bg-stone-50 p-3 text-sm" open={events.some(e => e.active_guard) || undefined}>
      <summary className="flex min-h-11 cursor-pointer items-center py-2 font-semibold leading-snug">{t("storageNotices")}</summary>
      <ul>{events.map(e => <li className="mb-2" key={e.id}>
        <a className="block py-2.5 leading-snug underline" href={e.url}>{e.announced.slice(0, 10)} · {e[lang]}</a>
        {e.active_guard && <p>{t("storagePolicyGuard")}</p>}
      </li>)}</ul>
    </details>}
    <details className="mt-3 rounded-xl bg-stone-50 p-3 text-sm" onToggle={e => setOpen(e.currentTarget.open)}>
      <summary className="flex min-h-11 cursor-pointer items-center py-2 font-semibold leading-snug">{t("storageContacts")}</summary>
      {directory ? <>
        <ul>{directory.entries.map(e => <li key={e.url}>
          <a className="block py-2.5 leading-snug underline" href={e.url}>{e[lang]}</a>
        </li>)}</ul>
        <p className="text-xs">{t("storageChecked")} {directory.checked}</p>
      </> : <p aria-live="polite">{t(failed ? "storageSourcesFailed" : "storeLoading")}</p>}
    </details>
  </>;
}
