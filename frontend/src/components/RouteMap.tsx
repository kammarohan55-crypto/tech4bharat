import "leaflet/dist/leaflet.css";
import { useEffect, useState } from "react";
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap } from "react-leaflet";
import type { Lang } from "../i18n/strings";
import type { T } from "../i18n/useLang";

// Route + mini-truck hire estimate (F14, D85): every number comes from GET /map/route (OSRM road route, published operator rate cards
// estimate shown as a range with its label, nearest OSM bus stand). Tiles © OpenStreetMap contributors.

type Village = { village_id: string; name: string; name_kn: string | null; lat: number; lon: number };
type Mandi = { market: string; lat: number; lon: number; eligible_tomato: boolean };
type Route = {
  route: { geometry: { coordinates: [number, number][] }; road_km: number; minutes: number };
  hire: { per_trip_low: number; per_trip_high: number; per_crate_low?: number; per_crate_high?: number; crates?: number; per_km_low: number; per_km_high: number; sources: { operator: string; url: string; checked: string }[] };
  nearest_bus_stand: { name: string; lat: number; lon: number; straight_km: number } | null;
  bus_fare: string;
  bus_stand_note: string;
};

function Fit({ pts }: { pts: [number, number][] }) {
  const map = useMap();
  useEffect(() => {
    // No animation: leaving the tab mid-zoom made Leaflet throw "_leaflet_pos" (found by the e2e suite).
    if (pts.length) map.fitBounds(pts, { padding: [24, 24], animate: false });
  }, [map, pts]);
  return null;
}

export function RouteMap({ t, lang }: { t: T; lang: Lang }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Village[]>([]);
  const [village, setVillage] = useState<Village | null>(null);
  const [mandis, setMandis] = useState<Mandi[]>([]);
  const [mandi, setMandi] = useState("Kolar");
  const [crates, setCrates] = useState(50);
  const [rt, setRt] = useState<Route | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    // An error reply has no list: never let it replace the data (the e2e "server down" test crashed here).
    fetch("/api/map/mandis").then((r) => (r.ok ? r.json() : null)).then((d) => setMandis(d?.mandis ?? [])).catch(() => undefined);
  }, []);
  useEffect(() => {
    if (q.trim().length < 2 || village?.name === q) return setHits([]);
    const id = setTimeout(() => {
      fetch(`/api/map/villages?q=${encodeURIComponent(q)}`).then((r) => (r.ok ? r.json() : null)).then((d) => setHits(d?.villages ?? [])).catch(() => undefined);
    }, 300);
    return () => clearTimeout(id);
  }, [q, village]);
  useEffect(() => {
    if (!village) return;
    setBusy(true);
    fetch(`/api/map/route?village_id=${village.village_id}&mandi=${encodeURIComponent(mandi)}&crates=${crates}`)
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(setRt)
      .catch(() => setRt(null))
      .finally(() => setBusy(false));
  }, [village, mandi, crates]);

  const line: [number, number][] = rt ? rt.route.geometry.coordinates.map(([lon, lat]) => [lat, lon]) : [];
  const pts: [number, number][] = line.length ? line : mandis.map((m) => [m.lat, m.lon]);
  const inr = (n: number) => "₹" + n.toLocaleString("en-IN", { maximumFractionDigits: 0 });

  return (
    <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-leaf-100">
      <h2 className="text-lg font-bold text-leaf-900">{t("routeTitle")}</h2>
      <div className="mt-3 grid grid-cols-2 gap-2 text-sm">
        <div className="relative col-span-2">
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setVillage(null);
            }}
            placeholder={t("searchVillage")}
            className="min-h-12 w-full rounded-xl border border-stone-200 bg-cream px-3 text-base"
          />
          {hits.length > 0 && (
            <ul className="absolute z-[1000] mt-1 max-h-48 w-full overflow-auto rounded-xl bg-white shadow-lg ring-1 ring-stone-200">
              {hits.map((v) => (
                <li key={v.village_id}>
                  <button
                    onClick={() => {
                      setVillage(v);
                      setQ(v.name);
                      setHits([]);
                    }}
                    className="min-h-12 w-full px-3 text-left hover:bg-leaf-50"
                  >
                    {lang === "kn" && v.name_kn ? v.name_kn : v.name}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <select value={mandi} onChange={(e) => setMandi(e.target.value)} aria-label={t("routeMandi")} className="min-h-12 rounded-xl border border-stone-200 bg-cream px-3 text-base">
          {mandis.map((m) => (
            <option key={m.market} value={m.market}>
              {m.market}
              {m.eligible_tomato ? "" : " *"}
            </option>
          ))}
        </select>
        <input
          type="number"
          min={1}
          value={crates}
          onChange={(e) => setCrates(Number(e.target.value) || 1)}
          className="min-h-12 rounded-xl border border-stone-200 bg-cream px-3 text-base"
          aria-label={t("crates")}
        />
      </div>

      <div className="mt-3 h-64 overflow-hidden rounded-2xl ring-1 ring-stone-200">
        <MapContainer center={[13.15, 77.9]} zoom={9} className="h-full w-full" scrollWheelZoom={false}>
          <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
          {mandis.map((m) => (
            <CircleMarker key={m.market} center={[m.lat, m.lon]} radius={m.market === mandi ? 8 : 5}
              pathOptions={{ color: "#c8432f", fillColor: "#e2553f", fillOpacity: 0.9 }}>
              <Tooltip>{m.market}</Tooltip>
            </CircleMarker>
          ))}
          {village && (
            <CircleMarker center={[village.lat, village.lon]} radius={7} pathOptions={{ color: "#1f5f45", fillColor: "#2f8f62", fillOpacity: 0.95 }}>
              <Tooltip>{village.name}</Tooltip>
            </CircleMarker>
          )}
          {rt?.nearest_bus_stand && (
            <CircleMarker center={[rt.nearest_bus_stand.lat, rt.nearest_bus_stand.lon]} radius={5}
              pathOptions={{ color: "#b07d0a", fillColor: "#f2b632", fillOpacity: 0.95 }}>
              <Tooltip>{rt.nearest_bus_stand.name}</Tooltip>
            </CircleMarker>
          )}
          {line.length > 0 && <Polyline positions={line} pathOptions={{ color: "#12372a", weight: 4 }} />}
          <Fit pts={pts} />
        </MapContainer>
      </div>

      {busy && <p className="mt-2 text-xs text-stone-600">{t("loading")}</p>}
      {rt && !busy && (
        <div className="mt-3 space-y-2 text-sm">
          <p className="font-semibold text-leaf-900">
            {rt.route.road_km} {t("km")} · {rt.route.minutes} {t("minutes")}
          </p>
          <p>
            {t("hireEstimate")}: <b>{inr(rt.hire.per_trip_low)}–{inr(rt.hire.per_trip_high)}</b> {t("perTrip")}
            {rt.hire.per_crate_low != null && <> · <b>{inr(rt.hire.per_crate_low)}–{inr(rt.hire.per_crate_high ?? 0)}</b>{t("perCrate")} ({rt.hire.crates} {t("crates")})</>}
          </p>
          <p className="text-[11px] text-stone-600">
            {t("hireBasis")} ₹{rt.hire.per_km_low}–₹{rt.hire.per_km_high}/km ·{" "}
            {rt.hire.sources.map((s, i) => <span key={s.url}>{i > 0 && ", "}<a href={s.url} target="_blank" rel="noreferrer" className="underline">{s.operator}</a></span>)}
            {" "}· {t("phoneChecked")} {rt.hire.sources[0]?.checked}. {t("hireNote")}
          </p>
          {rt.nearest_bus_stand && (
            <p className="text-xs text-stone-600">
              {t("nearestBus")}: {rt.nearest_bus_stand.name} ({rt.nearest_bus_stand.straight_km} {t("km")}) ·{" "}
              <span className="text-stone-600">{t("busStandNote")}</span>
            </p>
          )}
          <p className="text-[11px] text-stone-600">{t("busFareNote")}</p>
        </div>
      )}
      <p className="mt-2 text-[11px] text-stone-600">{t("notReliableNote")}</p>
    </section>
  );
}
