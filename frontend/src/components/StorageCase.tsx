import { useState } from "react";
import type { Lang, StringKey } from "../i18n/strings";
import type { T } from "../i18n/useLang";

type Gate =
  | { gate: "consent" }
  | { gate: "farmer_decides_storage"; state: string; explanation: string; reservable_horizons: number[]; windows: { h: number; window_start: string; window_end: string }[] }
  | { gate: "money"; kind: "warehouse_reservation" | "pledge_loan_draft"; quantity_q?: number };
type Reply = { case_id: string; waiting_for: (Gate & { gate_id: string }) | null; state: { status: string; actions?: { reference: string; kind: string }[] } };

const endLabels: Record<string, StringKey> = {
  "ended: no consent": "caseDeclined",
  "ended: reservation declined": "caseDeclined",
  "ended: sell now (see the Prices tab)": "chooseSellNow",
  "ended: decide later": "decideLater",
  "storage reserved (MOCK)": "warehouseReserved",
};
const decisionLabels: Partial<Record<string, StringKey>> = {
  RESEARCH_ONLY: "storeResearchOnly",
  WITHHELD: "storeWithheld",
};

export function StorageCase({ crop, lang, t, inputs }: { crop: string; lang: Lang; t: T; inputs: () => object }) {
  const [reply, setReply] = useState<Reply | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const gate = reply?.waiting_for;
  const decisionLabel = gate?.gate === "farmer_decides_storage" ? decisionLabels[gate.state] : undefined;
  const button = "min-h-11 rounded-xl px-4 py-2 font-semibold ring-1 ring-leaf-700 disabled:opacity-50";

  async function send(body: object) {
    if (busy) return;
    setBusy(true);
    setError(false);
    try {
      const url = reply ? `/api/cases/${reply.case_id}/resume` : "/api/cases";
      const payload = gate ? { ...body, gate_id: gate.gate_id } : body;
      const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      if (!r.ok) throw new Error(String(r.status));
      setReply(await r.json());
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return <div className="mt-4 space-y-3 border-t border-leaf-100 pt-4 text-sm" aria-live="polite">
    {!reply && <button className={button} disabled={busy} onClick={() => send({ intent: "store", crop, lang })}>{t("openStorageCase")}</button>}
    {gate?.gate === "consent" && <>
      <p>{t("storageCaseConsent")}</p>
      <button className={button} disabled={busy} onClick={() => send({ consent: true, storage: inputs() })}>{t("yes")}</button>{" "}
      <button className={button} disabled={busy} onClick={() => send({ consent: false })}>{t("no")}</button>
    </>}
    {gate?.gate === "farmer_decides_storage" && <>
      <p>{decisionLabel ? t(decisionLabel) : gate.explanation}</p>
      {gate.windows.filter(w => gate.reservable_horizons.includes(w.h)).map(w =>
        <button key={w.h} className={button} disabled={busy} onClick={() => send({ action: "store", h: w.h })}>{t("selectStorageWindow")} · {w.window_start} – {w.window_end}</button>
      )}
      <div className="flex flex-wrap gap-2">
        <button className={button} disabled={busy} onClick={() => send({ action: "sell_now" })}>{t("chooseSellNow")}</button>
        <button className={button} disabled={busy} onClick={() => send({ action: "later" })}>{t("decideLater")}</button>
      </div>
    </>}
    {gate?.gate === "money" && <>
      <p><b>{t("mock")}</b> · {gate.kind === "warehouse_reservation" ? t("confirmWarehouse") : t("confirmPledge")} {gate.quantity_q != null && <>{gate.quantity_q} {t("unitQuintal")}</>}</p>
      <button className={button} disabled={busy} onClick={() => send({ approve: true })}>{t("approve")}</button>{" "}
      <button className={button} disabled={busy} onClick={() => send({ approve: false })}>{t("decline")}</button>
    </>}
    {reply && !gate && <>
      <p>{t(endLabels[reply.state.status] ?? "caseUnavailable")}</p>
      {reply.state.actions?.map(a => <p key={a.reference}>{t("mock")} · {t(a.kind === "pledge_loan_draft" ? "pledgeDraft" : "warehouseReserved")} · {a.reference}</p>)}
      <button className={button} onClick={() => { setReply(null); setError(false); }}>{t("newCase")}</button>
    </>}
    {error && <p role="alert">{t("storeInputError")}</p>}
  </div>;
}
