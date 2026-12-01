import { useEffect, useState } from "react";
import type { T } from "../i18n/useLang";

type Member = { market: string; variety: string };
type Menu = { release: string; members: Member[] };
type Win = { h: number; start: string; p10: number; p50: number; p90: number };
type Quote = { windows: Win[]; interval_level: number };
type Index = { week: string; markets: number; inr_q: number };

async function read<T>(params: Record<string, string>, signal: AbortSignal): Promise<T | null> {
  const r = await fetch(`/api/storage/market?${new URLSearchParams(params)}`, { signal });
  if (!r.ok) return null;
  return r.json();
}

export function MarketOutlook({crop, t}: {crop: string; t: T}) {
  const [open, setOpen] = useState(false);
  const [menu, setMenu] = useState<Menu | null>(null);
  const [selection, setSelection] = useState("");
  const [quote, setQuote] = useState<Quote | null>(null);
  const [index, setIndex] = useState<Index | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  useEffect(() => {
    if (!open) return;
    const req = new AbortController();
    setStatus("loading");
    read<Menu>({crop}, req.signal).then(m => {
      if (!req.signal.aborted) { setMenu(m); setStatus(m?.members.length ? "ready" : "error"); }
    }).catch(() => { if (!req.signal.aborted) setStatus("error"); });
    return () => req.abort();
  }, [open, crop]);
  useEffect(() => {
    if (!open || !menu || !selection) return;
    const req = new AbortController();
    const {market, variety} = JSON.parse(selection) as Member;
    const params = {crop, variety, release: menu.release};
    setStatus("loading");
    Promise.all([read<Quote>({...params, market}, req.signal), read<Index>(params, req.signal)]).then(([q,i]) => {
      if (!req.signal.aborted) { setQuote(q); setIndex(i); setStatus("ready"); }
    }).catch(() => { if (!req.signal.aborted) setStatus("error"); });
    return () => req.abort();
  }, [open, menu, selection, crop]);
  return <details className="mt-4 rounded-xl bg-leaf-50 p-3 text-sm" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary className="flex min-h-11 cursor-pointer items-center py-2 font-semibold leading-snug">{t("marketResearch")}</summary>
    {menu && <label>{t("marketVariety")}
      <select className="mt-1 min-h-11 w-full rounded-lg bg-white px-2" value={selection}
        onChange={e => {setSelection(e.target.value); setQuote(null); setIndex(null);}}>
        <option value="">{t("marketChoose")}</option>
        {menu.members.map(m => <option key={JSON.stringify(m)} value={JSON.stringify(m)}>{m.market} · {m.variety}</option>)}
      </select></label>}
    <div aria-live="polite">
      {status === "loading" && <p>{t("storeLoading")}</p>}
      {status === "error" && <p>{t("marketUnavailable")}</p>}
      {status === "ready" && selection && <>
        {index && <p className="mt-2">{t("exactVarietyIndex")} · {index.week} · ₹{index.inr_q}/{t("unitQuintal")} · {t("marketCount")} {index.markets}</p>}
        {quote?.windows.length ? <><p className="mt-2">{t("marketBand")} ({Math.round(quote.interval_level * 100)}%)</p>
          <ul>{quote.windows.map(w => <li className="mt-1" key={w.h}>{w.start} · ₹{w.p50} (₹{w.p10}–₹{w.p90})</li>)}</ul>
        </> : <p>{t("marketUnavailable")}</p>}
      </>}
    </div>
  </details>;
}
