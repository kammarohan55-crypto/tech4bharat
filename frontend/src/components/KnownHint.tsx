import { useEffect, useState } from "react";

// What is officially known about each cost (GET /costs/known, D83): a cited value with its source and date, or
// "no official figure". Used by "Where to sell" for the published mini-truck hire rates.

export type Hint = {
  value: number | null; unit: string; status: string; old?: boolean; source: string | null;
  source_name: { en: string; kn: string } | null; dated?: string | null; on_time_value?: number;
  lookup?: string | null; farmer_rebate_pct?: number | null; farmer_rebate_dated?: string | null;
};

export type Hire = { per_km_low: number; per_km_high: number; base_low: number; base_high: number; sources: { operator: string; url: string; checked: string }[] };

export function useKnown(flow: "sell" | "store", crop?: string): Record<string, Hint> & { mini_truck_hire?: Hire } {
  const [k, setK] = useState<Record<string, Hint> & { mini_truck_hire?: Hire }>({});
  useEffect(() => {
    const q = new URLSearchParams({ flow, ...(crop ? { crop } : {}) });
    let live = true;
    fetch(`/api/costs/known?${q}`).then((r) => (r.ok ? r.json() : null)).then((d) => { if (live && d) setK({ ...(d.fields ?? {}), ...(d.mini_truck_hire ? { mini_truck_hire: d.mini_truck_hire } : {}) }); }).catch(() => undefined);
    return () => { live = false; };
  }, [flow, crop]);
  return k;
}
