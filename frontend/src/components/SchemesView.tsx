import { useEffect, useMemo, useState } from "react";
import type { Lang } from "../i18n/strings";
import type { T } from "../i18n/useLang";

// Data comes from GET /schemes: official links from config/schemes.yaml that passed the latest
// link check (reports/schemes/). Nothing here is hardcoded.

type Category = { id: string; en: string; kn: string };
type Scheme = {
  id: string;
  category: string;
  level: "central" | "karnataka";
  name_en: string;
  name_kn: string;
  summary_en: string;
  summary_kn: string;
  url: string;
};
type Directory = { categories: Category[]; schemes: Scheme[]; checked_at: string | null };

export function SchemesView({ t, lang }: { t: T; lang: Lang }) {
  const [dir, setDir] = useState<Directory | null>(null);
  const [state, setState] = useState<"loading" | "ok" | "offline">("loading");
  const [cat, setCat] = useState("");

  useEffect(() => {
    fetch("/api/schemes")
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((d: Directory) => {
        setDir(d);
        setState("ok");
      })
      .catch(() => setState("offline"));
  }, []);

  const shown = useMemo(() => (dir?.schemes ?? []).filter((s) => !cat || s.category === cat), [dir, cat]);
  const usedCats = useMemo(
    () => (dir?.categories ?? []).filter((c) => dir?.schemes.some((s) => s.category === c.id)),
    [dir],
  );
  const L = (en: string, kn: string) => (lang === "kn" ? kn : en);
  const checked = dir?.checked_at ? new Date(dir.checked_at).toLocaleDateString(lang === "kn" ? "kn-IN" : "en-IN") : "";

  return (
    <div className="space-y-4">
      <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
        <h2 className="text-xl font-bold text-leaf-900">{t("schemesTitle")}</h2>
        <p className="mt-1 text-sm text-stone-600">{t("schemesSub")}</p>
        <p className="mt-3 rounded-2xl bg-tomato-100 px-3 py-2.5 text-sm font-medium text-tomato-600">{t("schemesSafety")}</p>
        {checked && (
          <p className="mt-2 text-xs text-stone-600">
            {t("linksChecked")}: {checked}
          </p>
        )}
        <div className="mt-3 flex gap-2 overflow-x-auto pb-1">
          {[{ id: "", en: t("all"), kn: t("all") }, ...usedCats].map((c) => (
            <button
              key={c.id || "all"}
              onClick={() => setCat(c.id)}
              className={`min-h-11 shrink-0 rounded-full px-3.5 text-sm font-medium ring-1 transition ${
                cat === c.id ? "bg-leaf-900 text-white ring-leaf-900" : "bg-white text-stone-700 ring-stone-200"
              }`}
            >
              {L(c.en, c.kn)}
            </button>
          ))}
        </div>
      </section>

      {state === "loading" && <p className="px-2 text-sm text-stone-600">{t("loading")}</p>}
      {state === "offline" && (
        <p className="rounded-2xl bg-turmeric-100 px-4 py-3 font-mono text-xs text-stone-700">{t("statusOfflineHint")}</p>
      )}

      <ul className="space-y-2.5">
        {shown.map((s) => {
          const host = new URL(s.url).host;
          return (
            <li key={s.id} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-100">
              <span
                className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-medium ${
                  s.level === "karnataka" ? "bg-turmeric-100 text-stone-700" : "bg-leaf-100 text-leaf-800"
                }`}
              >
                {s.level === "karnataka" ? t("karnatakaGov") : t("central")}
              </span>
              <h3 className="mt-2 font-semibold leading-snug text-leaf-900">{L(s.name_en, s.name_kn)}</h3>
              <p className="mt-1 text-sm text-stone-600">{L(s.summary_en, s.summary_kn)}</p>
              <a
                href={s.url}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-3 flex min-h-11 items-center justify-between gap-3 rounded-xl bg-leaf-900 px-3.5 py-2.5 text-sm font-semibold text-white transition active:scale-[0.98]"
              >
                <span className="shrink-0">{t("openSite")}</span>
                <span className="min-w-0 break-all text-right text-xs font-normal text-leaf-200">{host} ↗</span>
              </a>
            </li>
          );
        })}
      </ul>
      {state === "ok" && <p className="px-2 text-center text-xs text-stone-600">{t("schemesHelp")}</p>}
    </div>
  );
}
