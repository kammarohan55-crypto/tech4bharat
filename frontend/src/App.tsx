import { useCallback, useState } from "react";
import type { Prefill } from "./components/SellAdvisor";
import { BoxIcon, ChartIcon, HandIcon, MicIcon, PriceTagIcon, ScaleIcon, ShieldIcon, SproutIcon } from "./components/Icons";
import { EvidenceView } from "./components/EvidenceView";
import { FarmBrief } from "./components/FarmBrief";
import { OfferCheck } from "./components/OfferCheck";
import { PhotoCheck } from "./components/PhotoCheck";
import { PricesView } from "./components/PricesView";
import { RouteMap } from "./components/RouteMap";
import { SellAdvisor } from "./components/SellAdvisor";
import { StorageHelp } from "./components/Phones";
import { VoiceIntake } from "./components/VoiceIntake";
import { SchemesView } from "./components/SchemesView";
import { ScreenGuard } from "./components/ScreenGuard";
import { StorageAdvisor } from "./components/StorageAdvisor";
import type { Lang } from "./i18n/strings";
import { useLang, type T } from "./i18n/useLang";

type Tab = "farmer" | "prices" | "store" | "schemes" | "evidence";

function Header({ t, toggle }: { t: T; toggle: () => void }) {
  return (
    <header className="relative overflow-hidden bg-gradient-to-br from-leaf-950 via-leaf-900 to-leaf-700 px-5 pb-16 pt-6 text-white">
      <div className="pointer-events-none absolute -right-10 -top-10 h-44 w-44 rounded-full bg-tomato-500/25 blur-2xl" />
      <div className="pointer-events-none absolute -bottom-16 -left-10 h-44 w-44 rounded-full bg-turmeric-400/15 blur-2xl" />
      <div className="relative flex items-center justify-between">
        <span className="rounded-full bg-white/10 px-3 py-1 text-[11px] font-medium tracking-wide text-leaf-100 ring-1 ring-white/15">
          {t("preview")}
        </span>
        <button
          onClick={toggle}
          className="min-h-11 rounded-full bg-white px-4 text-sm font-semibold text-leaf-900 shadow-sm transition active:scale-95"
        >
          {t("switchLang")}
        </button>
      </div>
      <div className="relative mt-7 flex items-center gap-3">
        <div className="grid h-12 w-12 place-items-center rounded-2xl bg-white/10 ring-1 ring-white/15">
          <SproutIcon className="h-7 w-7 text-leaf-200" />
        </div>
        <div>
          <h1 className="text-[28px] font-bold leading-tight">{t("appName")}</h1>
          <p className="text-xs text-leaf-200">{t("appNameLatin")}</p>
        </div>
      </div>
      <p className="relative mt-4 max-w-sm text-[15px] text-leaf-50/90">{t("tagline")}</p>
    </header>
  );
}

function Step({ icon, title, sub, n }: { icon: React.ReactNode; title: string; sub: string; n: number }) {
  return (
    <li className="flex items-start gap-3">
      <div className="relative grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-leaf-100 text-leaf-700">
        {icon}
        <span className="absolute -right-1 -top-1 grid h-4 w-4 place-items-center rounded-full bg-leaf-900 text-[10px] font-bold text-white">
          {n}
        </span>
      </div>
      <div>
        <p className="font-semibold text-leaf-900">{title}</p>
        <p className="text-sm text-stone-600">{sub}</p>
      </div>
    </li>
  );
}

function FarmerView({ t, lang, openStore }: { t: T; lang: Lang; openStore: () => void }) {
  const [prefill, setPrefill] = useState<Prefill | null>(null);
  const [villageId, setVillageId] = useState<string | null>(null);
  const onVillage = useCallback((v: { village_id: string } | null) => setVillageId(v?.village_id ?? null), []);
  return (
    <div className="space-y-4">
      <VoiceIntake t={t} lang={lang} onUse={(s, run) => setPrefill({ crop: s.crop, quantity: s.quantity, unit: s.unit, kg_per_bag: s.kg_per_bag ?? null, village: s.village, run, nonce: Date.now() })} />
      <FarmBrief lang={lang} villageId={villageId} />
      <OfferCheck t={t} lang={lang} />
      <SellAdvisor t={t} lang={lang} prefill={prefill} onVillage={onVillage} />
      <button className="min-h-12 w-full rounded-2xl bg-leaf-900 px-4 text-white" onClick={openStore}>{t("openStorageCase")}</button>
      <PhotoCheck t={t} lang={lang} villageId={villageId} />
      <StorageHelp t={t} lang={lang} />

      <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
        <ol className="space-y-4">
          <Step n={1} icon={<MicIcon className="h-5 w-5" />} title={t("stepTell")} sub={t("stepTellSub")} />
          <Step n={2} icon={<ScaleIcon className="h-5 w-5" />} title={t("stepCompare")} sub={t("stepCompareSub")} />
          <Step n={3} icon={<HandIcon className="h-5 w-5" />} title={t("stepDecide")} sub={t("stepDecideSub")} />
        </ol>
        <p className="mt-5 flex items-center gap-2 rounded-2xl bg-leaf-50 px-3 py-2.5 text-sm font-medium text-leaf-800">
          <ShieldIcon className="h-5 w-5 shrink-0" />
          {t("decide")}
        </p>
      </section>

    </div>
  );
}

function BottomNav({ tab, setTab, t }: { tab: Tab; setTab: (t: Tab) => void; t: T }) {
  const items: { id: Tab; label: string; icon: React.ReactNode }[] = [
    { id: "farmer", label: t("tabFarmer"), icon: <SproutIcon className="h-6 w-6" /> },
    { id: "prices", label: t("tabPrices"), icon: <PriceTagIcon className="h-6 w-6" /> },
    { id: "store", label: t("tabStore"), icon: <BoxIcon className="h-6 w-6" /> },
    { id: "schemes", label: t("tabSchemes"), icon: <ShieldIcon className="h-6 w-6" /> },
    { id: "evidence", label: t("tabEvidence"), icon: <ChartIcon className="h-6 w-6" /> },
  ];
  return (
    <nav className="fixed inset-x-0 bottom-0 z-10 border-t border-stone-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur">
      <div className="mx-auto grid max-w-md grid-cols-5">
        {items.map((it) => {
          const active = it.id === tab;
          return (
            <button
              key={it.id}
              onClick={() => setTab(it.id)}
              aria-current={active ? "page" : undefined}
              className={`flex flex-col items-center gap-0.5 py-2.5 text-[11px] font-medium leading-tight transition ${
                active ? "text-leaf-700" : "text-stone-600"
              }`}
            >
              <span className={`rounded-full px-2.5 py-1 transition ${active ? "bg-leaf-100" : ""}`}>{it.icon}</span>
              {it.label}
            </button>
          );
        })}
      </div>
    </nav>
  );
}

export default function App() {
  const { t, toggle, lang } = useLang();
  const [tab, setTab] = useState<Tab>("farmer");

  return (
    <div className="mx-auto min-h-screen max-w-md bg-cream pb-28 shadow-xl shadow-stone-900/5">
      <Header t={t} toggle={toggle} />
      <main className="relative z-[1] -mt-10 space-y-4 px-4">
        <ScreenGuard key={tab} message={t("screenFailed")} reload={t("screenReload")}>
          {tab === "farmer" && <FarmerView t={t} lang={lang} openStore={() => setTab("store")} />}
          {tab === "prices" && <PricesView t={t} lang={lang} />}
          {tab === "prices" && <RouteMap t={t} lang={lang} />}
          {tab === "store" && <StorageAdvisor t={t} lang={lang} />}
          {tab === "schemes" && <SchemesView t={t} lang={lang} />}
          {tab === "evidence" && <EvidenceView t={t} />}
        </ScreenGuard>
        <p className="px-2 pt-2 text-center text-xs text-stone-600">{t("principle")}</p>
      </main>
      <BottomNav tab={tab} setTab={setTab} t={t} />
    </div>
  );
}
