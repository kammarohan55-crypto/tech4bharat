import { useEffect, useState } from "react";
import type { T } from "../i18n/useLang";

// Shape of GET /health (backend/maaru/api/main.py). Every number shown here is a count the API
// computed from config/assumptions.yaml and data/manifest.json, not a value typed into the UI.
type Health = {
  status: "ok" | "degraded";
  assumptions: { valid: boolean; entries?: number; open?: number };
  data: { raw_files: number };
  secrets_present: Record<string, boolean>;
};

type State = { kind: "checking" } | { kind: "online"; health: Health } | { kind: "offline" };

function Row({ label, value, tone }: { label: string; value: string; tone: "good" | "warn" | "muted" }) {
  const dot = { good: "bg-leaf-500", warn: "bg-turmeric-400", muted: "bg-stone-300" }[tone];
  return (
    <div className="flex items-center justify-between gap-3 py-2.5">
      <span className="text-sm text-stone-600">{label}</span>
      <span className="flex items-center gap-2 text-sm font-medium text-ink">
        <span className={`h-2 w-2 shrink-0 rounded-full ${dot}`} />
        {value}
      </span>
    </div>
  );
}

export function StatusCard({ t }: { t: T }) {
  const [state, setState] = useState<State>({ kind: "checking" });

  useEffect(() => {
    const ctrl = new AbortController();
    fetch("/api/health", { signal: ctrl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((health: Health) => setState({ kind: "online", health }))
      .catch((e) => {
        if (e?.name !== "AbortError") setState({ kind: "offline" });
      });
    return () => ctrl.abort();
  }, []);

  return (
    <section className="rounded-3xl border border-leaf-100 bg-white p-5 shadow-sm">
      <h2 className="mb-1 text-base font-semibold text-leaf-900">{t("statusTitle")}</h2>
      <div className="divide-y divide-stone-100">
        <Row
          label={t("statusApi")}
          value={state.kind === "online" ? t("statusOnline") : state.kind === "offline" ? t("statusOffline") : t("statusChecking")}
          tone={state.kind === "online" ? "good" : state.kind === "offline" ? "warn" : "muted"}
        />
        {state.kind === "online" && (
          <>
            <Row
              label={t("statusAssumptions")}
              value={
                state.health.assumptions.valid
                  ? `${t("statusValid")} · ${state.health.assumptions.open} ${t("statusOpen")}`
                  : t("statusInvalid")
              }
              tone={state.health.assumptions.valid ? "good" : "warn"}
            />
            <Row
              label={t("statusRawFiles")}
              value={String(state.health.data.raw_files)}
              tone={state.health.data.raw_files > 0 ? "good" : "muted"}
            />
            <Row
              label={t("statusPriceKey")}
              value={state.health.secrets_present.data_gov_in_api_key ? t("statusSet") : t("statusMissing")}
              tone={state.health.secrets_present.data_gov_in_api_key ? "good" : "warn"}
            />
          </>
        )}
      </div>
      {state.kind === "offline" && (
        <p className="mt-3 rounded-xl bg-turmeric-100 px-3 py-2 font-mono text-xs text-stone-700">{t("statusOfflineHint")}</p>
      )}
    </section>
  );
}
