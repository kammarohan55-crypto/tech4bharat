# Data sources: what is real, where it comes from, how to get it

Researched 7 Nov 2026. **Portals change.** Before writing a fetcher, open the page, confirm the URL, fields and access method, then update the "Verified on" column. If a source needs a login or blocks automated download, **stop and ask the human to download it manually** into `data/raw/manual/<source>/`. Never substitute synthetic data.

## 1. Sources

| # | Source | What it gives | Coverage | Access | Use in Maaru-Mitra | Verified on |
|---|---|---|---|---|---|---|
| S1 | **India Data Portal: "APMC arrivals and prices (Agmarknet)"** ([dataset page, dev mirror](https://ckandev.indiadataportal.com/dataset/apmc-arrivals-and-prices/resource/a83bd1ad-ba46-41c7-9a80-c75537ce1172); find the production page on indiadataportal.com) | Daily, per market: `report_date, state_name, district_name, market_center, market_code, latitude, longitude, commodity, variety, arrivals_tonnes, min_price, max_price, modal_price` (₹/quintal) | 2019–2025 (page says last updated Dec 2024 / Apr 2025), 4,549 markets, 32 states/UTs | Download (may need a free login). Licence "not specified" | **Main historical source** for the backtest and training. **Market lat/lon** for `mandis` | — |
| S2 | **Ashoka University CEDA Agmarknet** ([README](https://agmarknet.ceda.ashoka.edu.in/README.html)) | Cleaned daily prices (min/max/modal ₹/quintal, variety, grade) and arrivals (tonnes), with Census 2011 district mapping, duplicates handled | Prices 2001→, arrivals 2000→; download section said updated to 28 Feb 2022 | CSV download from the portal (steps not documented, possibly a login) | Longer history before 2019 for training; cross-check S1 where they overlap | — |
| S3 | **data.gov.in "Current Daily Price of Various Commodities from Various Markets (Mandi)"** ([page](https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi)); API resource id commonly `9ef84268-d588-465a-a308-a864a43d0070` (confirm on the page) | Today's or latest `state, district, market, commodity, variety, grade, arrival_date, min_price, max_price, modal_price` | Current day only, all India | REST API with a **free API key** (register on data.gov.in). The public sample key returns only a few records. Paginate with `limit`/`offset`; confirm the filter syntax (e.g. `filters[state.keyword]=Karnataka`) by testing | **Live prices** in the app and demo; daily append to keep history growing | — |
| S4 | **AIKosh "Variety-wise Daily Market Prices Data of Commodity"** ([page](https://aikosh.indiaai.gov.in/home/datasets/details/variety_wise_daily_market_prices_data_of_commodity.html)) | Daily variety-wise prices from Agmarknet | All India; page says updated daily | Download button; **Open Government Licence – India** | Backup or extension for 2025–2026 if S1 stops at 2025 | — |
| S5 | **Agmarknet portal** ([agmarknet.gov.in](https://agmarknet.gov.in)) | Official reports: daily prices and arrivals by commodity, market and date range | Official, current | Web reports (the portal was revamped; old `.aspx` report URLs may not work). Scraping may be fragile, so prefer S1/S3/S4 | Fill recent gaps; spot-check numbers | — |
| S6 | **Open-Meteo Historical Weather API** (`https://archive-api.open-meteo.com/v1/archive`) | Daily rainfall and temperature for any lat/lon | 1940→ | Free, no key, non-commercial use | Optional forecast feature (lagged rainfall in growing districts) | — |
| S7 | **OpenStreetMap** via Nominatim / Overpass | Village names (often with Kannada `name:kn`) and coordinates; market locations to cross-check S1 lat/lon | Current | Free. Nominatim: max 1 request/s, generic User-Agent, cache everything. Prefer one Overpass query for all `place=village` in the target districts | `villages` table, geocoding farmer speech | — |
| S8 | **OSRM** (`https://router.project-osrm.org`, `table` service) | Road distance and duration matrices | Global (OSM roads) | Free demo server, **light use only**; cache every result. For heavy use, self-host OSRM with a Geofabrik southern-zone extract. Alternative: Google Distance Matrix with the team's key | `distances` table → transport cost band | — |
| S9 | **UAS Bangalore Kolar tomato marketing study** ([PDF](https://www.uasbangalore.edu.in/images/2019-4th-Issue/13.pdf)) | Per-crate transport rates by distance band, crate hire, crate weight, CA credit share and cost, payment delay | Kolar APMC, data from 2015-16, published 2019 | Public PDF | Values in `config/assumptions.yaml` (flagged **stale**) | 7 Nov 2026 |
| S10 | **CWC warehouse tariff 2024-25** ([PDF](https://cewacor.nic.in/Docs/Warehouse_wise_tariff2425.pdf)) | Storage tariff (₹/sq ft/month) for Bangalore-region warehouses (Tumkur, Chitradurga, Davangere, Hubli…); 30% rebate for bona fide agriculturists | 2024-25 | Public PDF | Storage-cost reference in `assumptions.yaml` (per-quintal conversion is field-pending) | 7 Nov 2026 |
| S11 | **CGS-NPF (credit guarantee for e-NWR pledge loans)** ([summary](https://visionias.in/current-affairs/news-today/2024-12-17/schemes-in-news/credit-guarantee-scheme-for-e-nwr-based-pledge-financing-cgs-npf-launched)) | Loan limits (₹75 lakh agricultural), guarantee cover (85% for small and marginal farmers on loans up to ₹3 lakh) | Launched Dec 2024 | Public | Pledge-loan explanation; the interest rate is to be verified | 7 Nov 2026 |
| S12 | **Field data (ours)**: `field/farmer_interviews.csv`, `field/transport_quotes.csv` | Real prices received, real transport, commission and hamali charges, trader ties, spoilage | Collected by the team, Nov 2026 | Our own CSVs (templates in `field/`) | Replace stale or field-pending assumptions; "real gap" analysis; voice test set | — |

## 2. Storage and provenance rules

- `data/raw/<source>/<YYYY-MM-DD>/...`: files exactly as downloaded. **Never edit raw files.**
- `data/manifest.json`: one entry per raw file with `source_id, url_or_page, downloaded_at, sha256, bytes, rows (if tabular), notes`. Manual downloads get `downloaded_by: human`.
- `data/processed/*.parquet`: cleaned tables. Each row carries `source` and `source_file_sha256`.
- `data/snapshots/demo/`: a **small real subset** (e.g. the tomato cluster for chosen dates) committed to git so the demo runs offline. It is real data, not fabricated.

## 3. Cleaning and validation rules (implement as tests)

1. **Units:** prices in ₹/quintal; arrivals in tonnes. Conversions to ₹/crate and ₹/kg happen in exactly one module (`maaru.costs.units`) and use `crate_kg` from `assumptions.yaml`.
2. **Price sanity:** `min_price ≤ modal_price ≤ max_price`. Drop or flag rows that break this, and **report the counts** (don't silently fix).
3. **Outliers:** flag modal prices more than ~5 rolling MADs from the market's 30-day median (the threshold is configurable). Keep them in the data, store a flag, and report them. Never overwrite.
4. **Duplicates:** one row per (date, market_code, commodity, variety, grade). If duplicates disagree, keep both in an issues table and pick by a documented rule.
5. **Market names:** Agmarknet names vary ("Bangalore", "Binny Mill (F&V), Bangalore", "Chikkaballapura"…). Build `config/mandis.yaml` from the data's own `market_code` values and **check each one manually against a map**. Don't hardcode names from memory.
6. **Variety and grade:** for tomato and onion, decide in Phase 1 whether to aggregate across varieties (e.g. arrival-weighted modal) or pick the dominant one. Document the choice and its effect on row counts.
7. **Coverage report:** for each target market × crop, report the first and last date, trading days, missing-day share and median arrivals. Mandis that report on fewer than 60% of trading days are excluded from decisions and listed in the report.
8. **Freshness:** live data shows "prices as of <date>" everywhere. The UI never presents a cached price as today's.

## 4. What is deliberately not real (and must be labelled)

| Item | Why | How labelled |
|---|---|---|
| Transport booking, warehouse booking, e-NWR pledge loan, e-NAM/ONDC listing, UPI | No open student sandbox | `integrations/mocks/*`, `"mock": true`, **MOCK** badge |
| Farmer quantity (crates) and the set of farmers in the backtest | Not observable in public data | Declared in the backtest config; results reported mainly **per quintal**, so quantity doesn't drive the headline |
| Cluster allocation (F10) results | Rest on an estimated price response | Labelled "model-based simulation" |

## 5. Open data questions to resolve in Phase 1 (record answers here)

- [ ] Production URL and download method for S1; does it include 2025? Licence?
- [ ] Does S2 need a login? Is there data after Feb 2022?
- [ ] data.gov.in API key obtained? Exact filter syntax and rate limit?
- [ ] Which market codes exist for tomato in the Kolar/Chikkaballapur/Bengaluru/Tumakuru cluster, and how often does each report?
- [ ] Top 8 Karnataka onion markets by arrivals, and their reporting rates.
- [ ] Do S1 and S2 agree on overlapping dates for 3 sample markets? Report the share of rows that match.
