# Data sources: what is real, where it comes from, how to get it


### 4 December 2026 · Automatic IMD bulletin checks

S28 uses the [official English bulletin](https://mausam.imd.gov.in/bengaluru/mcdata/agromete.pdf) and [official Kannada bulletin](https://mausam.imd.gov.in/bengaluru/mcdata/agrometk.pdf) linked by IMD Bengaluru. The PDF paths were verified on 4 December against bulletin 96/2026. The app verifies the issue number and date in both covers and reads the explicit validity range from the English PDF. Official Kannada pages are preserved as published, including their original font encoding. PDFs are stored under `data/raw/imd/editions/` and registered in the local manifest.

### 4 December 2026 · Farm Brief and Offer Check sources

- [Agmarknet variety-wise daily prices](https://data.gov.in/resource/variety-wise-daily-market-prices-data-commodity) feed the dated comparison (S3b). Both tools reuse the saved, completed price-board refresh and omit ongoing trade-day reports from calculations.
- [IMD Bengaluru](https://mausam.imd.gov.in/bengaluru/) publishes Kannada and English agricultural bulletins (S28). Bulletin 96/2026 was checked against the original PDF and archived locally at `data/raw/imd/2026-12-01/agromet-96-2026.pdf`. The source, issue date, page references and fingerprint are in `config/farm_brief.yaml`. Check the bulletin text, district, crop and validity window when adding a notice.
- [Open-Meteo forecast](https://open-meteo.com/en/docs) provides the village weather forecast from the endpoint already configured in `config/sources.yaml`. Rain probability and forecast precipitation are displayed with local dates.
Researched 7 Nov 2026; S1, S3, S3b and S4 checked live on 7 Nov 2026. **Portals change.** Before writing a fetcher, open the page, confirm the URL, fields and access method, then update the "Verified on" column. If a source needs a login or blocks automated download, **stop and ask the human to download it manually** into `data/raw/manual/<source>/`. Never substitute synthetic data.

## 1. Sources

### Market data

| # | Source | What it gives | Coverage | Access | Use in Maaru-Mitra | Verified on |
|---|---|---|---|---|---|---|
| S1 | **India Data Portal: "APMC arrivals and prices (Agmarknet)"** ([resource page, dev mirror](https://ckandev.indiadataportal.com/dataset/apmc-arrivals-and-prices/resource/a83bd1ad-ba46-41c7-9a80-c75537ce1172); production site indiadataportal.com) | Daily, per market: `report_date, state_name, state_code, district_name, district_code, market_center, market_code, latitude, longitude, commodity_type, commodity, variety, origin, arrivals_tonnes, arrivals_unit, min_price, max_price, modal_price, price_unit` (₹/quintal) | **2019 → 29 Oct 2025** (page: "Data last updated 29-10-2025", 4,652 markets, 32 states/UTs, 616 districts) | **Manual.** Production page `indiadataportal.com/p/agriculture-marketing` (checked 7 Nov): two all-India CSVs, **Old Data 2021–2025 (1006.3 MiB)** and **New Source 2025–2026 (765.5 MiB, to 31 May 2026)**, via "Download Data". Licence **"not specified"** (D45) | **Only source of arrivals history**; market codes and lat/lon for `mandis` | 7 Nov 2026 |
| S2 | Ashoka University CEDA Agmarknet ([README](https://agmarknet.ceda.ashoka.edu.in/README.html)) | Cleaned daily prices and arrivals | Prices 2001→, arrivals 2000→; updated to 28 Feb 2022 | CSV from the portal | **Dropped (D4).** Optional cross-check only | — |
| S3 | **data.gov.in "Current Daily Price of Various Commodities from Various Markets (Mandi)"** ([page](https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi)); resource id `9ef84268-d588-465a-a308-a864a43d0070` (confirmed) | `state, district, market, commodity, variety, grade, arrival_date, min_price, max_price, modal_price`. **No arrivals** | **Today only.** A same-day snapshot that fills during the day: at ~11:00 IST on 7 Nov it had 6,247 rows nationally, 3 for Karnataka, 0 for Karnataka tomato | REST API, free key (sign-up through Jan Parichay, then My Account → Generate API Key). `limit` max 1000, `offset` paging. Filters: `filters[state.keyword]`, `filters[district]`, `filters[market]`, `filters[commodity]`, `filters[variety]`, `filters[grade]`. The public sample key returns at most 10 rows. Licence GODL-India | **Live prices** for the app and demo. Pulled every evening, every snapshot kept (D5) | 7 Nov 2026 |
| S3b | **data.gov.in "Variety-wise Daily Market Prices Data of Commodity"** ([page](https://www.data.gov.in/resource/variety-wise-daily-market-prices-data-commodity)); resource id `35985678-0d79-46b4-9ed6-6f13308a1d24` | `Arrival_Date, State, District, Market, Commodity, Commodity_Code, Variety, Grade, Min_Price, Max_Price, Modal_Price` (₹/quintal). **No arrivals, no market code** | **History from at least 2009 to yesterday.** 82,958,795 rows on 7 Nov 2026; `updated_date` 2026-11-06. Test: Karnataka + Tomato + `Arrival_Date=15/11/2025` returned 12 markets | REST API, same key as S3. Filters: `filters[State]`, `filters[District]`, `filters[Commodity]`, `filters[Arrival_Date]` (DD/MM/YYYY). Field names are capitalised, unlike S3. Licence GODL-India | **Main price history (D1)** for the backtest, training and demo snapshot | 7 Nov 2026 |
| S4 | AIKosh "Variety-wise Daily Market Prices Data of Commodity" ([page](https://aikosh.indiaai.gov.in/home/datasets/details/variety_wise_daily_market_prices_data_of_commodity.html)) | Daily variety-wise prices | All India; updated 6 Nov 2026; year range not stated | Download needs a login. Open Government Licence – India | Backup if S3b fails (likely the same data) | 7 Nov 2026 |
| S5 | **Agmarknet 2.0** ([agmarknet.gov.in](https://agmarknet.gov.in)) | Official reports: prices **and arrivals** by commodity, market and date range | Official, current | Web reports (the portal was revamped; old `.aspx` URLs may not work) | **P1 check:** can it give arrivals after Oct 2025 (D7)? Also spot-checks | — |

### Geography and weather

| # | Source | What it gives | Access | Use | Verified on |
|---|---|---|---|---|---|
| S6 | **Open-Meteo Historical Weather API** (`https://archive-api.open-meteo.com/v1/archive`) | Daily rainfall and temperature for any lat/lon, 1940→ | Free, no key, non-commercial use | Optional forecast feature (lagged rainfall) | — |
| S7 | **OpenStreetMap** via Nominatim / Overpass | Village names (often with Kannada `name:kn`) and coordinates; market locations to cross-check S1 lat/lon | Free. Nominatim max 1 request/s, generic User-Agent, cache everything. Prefer one Overpass query for all `place=village` in the target districts | `villages` table, geocoding farmer speech | — |
| S8 | **OSRM** (`https://router.project-osrm.org`, `table` service) | Road distance and duration matrices | Free demo server, **light use only**, cache every result. Alternative: Google Distance Matrix with the team's key | `distances` → transport band, transit-loss band | — |

### Cost, credit and calendar references

| # | Source | What it gives | Use | Verified on |
|---|---|---|---|---|
| S9 | **UAS Bangalore Kolar tomato marketing study** ([PDF](https://www.uasbangalore.edu.in/images/2019-4th-Issue/13.pdf)) | Per-crate transport by distance band, crate hire, crate weight, CA credit share and cost, payment delay (data 2015-16) | `assumptions.yaml` (flagged **stale**) | 7 Nov 2026 |
| S10 | **CWC warehouse tariff 2024-25** ([PDF](https://cewacor.nic.in/Docs/Warehouse_wise_tariff2425.pdf)) | Storage tariff (₹/sq ft/month), Bangalore region; 30% rebate for farmers | Storage reference (per-quintal conversion is field-pending) | 7 Nov 2026 |
| S10 | **[CWC FY 2026–27 tariff](https://cewacor.nic.in/Docs/REVISEDstorageTARIFFFY2627.pdf)** | Annex I maps Karnataka facilities to categories. Annex II gives insured monthly bag rates for wheat, maize and non-basmati paddy. | Store tab and `hold tariff`. Convert using the specified bag weight. [Evidence and scope](../reports/data/f17_public_cost_evidence.md) | 28 Nov 2026 |
| S11 | **CGS-NPF**: [PIB release, 16 Dec 2024 (PRID 2085018)](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2085018) | Guarantee cover 85% for loans up to ₹3 lakh (80% for ₹3–75 lakh) for small/marginal farmers; agricultural loans up to ₹75 lakh; guarantee fee 0.4% p.a. for farmers | Pledge-loan explanation and F6 credit comparison. Primary source verified in a browser (the page returns 403 to automated fetches) | 7 Nov 2026 |
| S12 | **Field data (ours)**: `field/farmer_interviews.csv`, `field/transport_quotes.csv` | Received prices, trader quotes, transport/commission/hamali, payment delay, picking flexibility, transit damage, KCC status, spoilage | Replaces stale and field-pending assumptions; "real gap"; voice test set | — |
| S13 | **Post-harvest loss study** (to find: e.g. ICAR-CIPHET national assessment of harvest and post-harvest losses) | Tomato/onion losses at handling and transport stages | `transit_loss.*` and onion storage loss, if the figures fit our definitions | — |
| S14 | **RBI / NABARD KCC and interest-subvention circulars** (to find: current KCC master circular and Modified Interest Subvention Scheme) | KCC interest rate for small/marginal farmers; whether post-harvest loans against e-NWR qualify | `credit.kcc_interest_annual_pct`, `pledge_loan.interest_rate_annual_pct` | — |
| S15 | **Karnataka government public holiday notifications** (one per year in the training and test period) | Festival and holiday dates | Calendar features (D20). Drop the feature if they can't be sourced | — |
| S16 | **Onion storage cost and loss references** (to find: ICAR-DOGR / NHRDF / NHB) | Ambient and warehouse storage loss per month; storage cost per bag/quintal | `storage.onion_*` | — |
| S17 | **Lender referral reference** ([MyMudra DSA blog](https://www.mymudra.com/blog/dsa-commission-in-india), updated 5 Oct 2026) | DSA commission ranges by loan type; gold loan 0.5–1.5% is the closest analogue | Business-model reference only (D31) | 7 Nov 2026 |

### Paging pitfall (S3/S3b, found 7 Nov 2026)

Plain `offset` paging over a large S3b query is **not reliable**. A full Karnataka tomato and onion download returned exactly the API's row total, but ~24k rows were duplicates (every copy on a different page) and an equal number of real rows were never served. A sample of 18 dates queried with `filters[Arrival_Date]` had 44 more rows than the paged download, and no duplicates. Always use `python -m maaru.cli data fetch-historical`, which:
1. pages with `sort[Arrival_Date]=asc` (`sort[arrival_date]` returns an error), so each date's rows are contiguous;
2. re-fetches every date that straddles a page boundary with a date filter;
3. verifies assembled rows == API total and that a random sample of other dates matches date-filtered queries exactly, writing `data/interim/runs/s3b/<run>/run_summary_<crop>.json`.

`data build` only reads runs whose summaries say `complete: true` (D37). The first, unsorted download (`data/raw/s3b/2026-11-07/`) is kept unedited as evidence and is not used.

### Live price board method (F12, D39)

`python -m maaru.cli data fetch-live` (or `POST /prices/refresh`) saves S3 today (all Karnataka commodities) plus one date-filtered S3b query per day for the last `live_prices.lookback_days` days, all under `data/raw/s3*/live_<UTC timestamp>/`, and writes `data/interim/live/latest_refresh.json`. Rows failing the price-order or date checks are not shown.

## 2. Storage and provenance rules

- `data/raw/<source>/<YYYY-MM-DD>/...`: files exactly as downloaded. **Never edit raw files.** API pages are stored as the JSON received, one file per request.
- `data/manifest.json`: one entry per raw file with `source_id, url_or_page, downloaded_at, sha256, bytes, rows (if tabular), notes`. Manual downloads get `downloaded_by: human`. **API keys never appear in URLs stored in the manifest** (strip the `api-key` parameter).
- `data/processed/*.parquet`: cleaned tables. Each row carries `source` and `source_file_sha256`.
- `data/snapshots/demo/`: a **small real subset** committed to git so the demo runs offline. It is real data, not fabricated.
  - **S1-derived rows are never committed (D3).** The licence is "not specified".
  - The snapshot holds GODL-licensed S3/S3b price rows plus our own model outputs (forecasts, glut probabilities), each with its run id.

## 3. Cleaning and validation rules (implement as tests)

1. **Units:** prices in ₹/quintal; arrivals in tonnes. Conversions to ₹/crate and ₹/kg happen in exactly one module (`maaru.costs.units`) and use `crate_kg` from `assumptions.yaml`.
2. **Price sanity:** `min_price ≤ modal_price ≤ max_price`. Drop or flag rows that break this, and **report the counts** (don't silently fix).
3. **Outliers:** flag modal prices more than `data_quality.outlier_mad_threshold` rolling MADs from the market's `data_quality.outlier_window_days`-day median. Keep them in the data, store a flag, and report them. Never overwrite.
4. **Duplicates:** one row per (date, market, commodity, variety, grade). If duplicates disagree, keep both in an issues table and pick by a documented rule.
5. **Market names:** Agmarknet names vary ("Bangalore", "Binny Mill (F&V), Bangalore APMC", "Chikkaballapura"…).
   - Build `config/mandis.yaml` from S1's own `market_code` values and **check each one manually against a map**.
   - Map S3/S3b names to codes in `market_name_map`: exact match first, then a normalised match (case, punctuation, the "APMC" suffix). Every non-exact match is listed for human review.
   - Unmatched names are excluded and reported, never guessed.
6. **Variety and grade:** for tomato and onion, decide in P1 whether to aggregate across varieties (e.g. arrival-weighted modal) or pick the dominant one. Document the choice and its effect on row counts.
7. **Coverage report:** for each target market × crop, report the first and last date, trading days, missing-day share and median arrivals. Mandis that report on fewer than `data_quality.min_trading_day_coverage` of trading days **before `backtest_periods.test_start`** are excluded from decisions and listed in the report (D32: never select mandis using test-period data). Whole-history coverage is shown as descriptive only.
8. **Cross-source check:** for overlapping dates, compare S1 and S3b modal prices for the target markets. Report the share of rows that match exactly and within 1%.
9. **Freshness:** live data shows "prices as of <date>" everywhere. The UI never presents a cached price as today's.

## 4. What is deliberately not real (and must be labelled)

| Item | Why | How labelled |
|---|---|---|
| Transport booking, pooled trip booking, warehouse booking, e-NWR pledge loan, KCC application, e-NAM/ONDC listing, UPI | No open student sandbox | `integrations/mocks/*`, `"mock": true`, **MOCK** badge |
| Farmer quantity (crates) and the set of farmers in the backtest | Not observable in public data | Declared in the backtest config; results reported mainly **per quintal** |
| Adoption sensitivity and cluster allocation (F10) | Rest on an estimated price response | Labelled "model-based simulation" |
| Glut warnings when no live arrivals exist | Arrivals end Oct 2025 unless S5 extends them | Labelled "replay" with the replayed date |

## 5. Open data questions (record answers here)

- [x] S1 production URL and download method. *7 Nov: the dev mirror has no file; production needs a sign-in → human downloads manually. Covers 2019 → 29 Oct 2025. Licence not specified.*
- [x] Does S2 need a login, and is there data after Feb 2022? *Dropped: S3b covers price history (D4).*
- [x] data.gov.in API key obtained? *7 Nov: yes, in `.env` (one key covers all OGD APIs). Test with `limit=100`: S3 Karnataka 52 rows that day; S3b Karnataka Tomato total 122,301 rows, Onion 103,337 rows (history starts 2006).* Filter syntax confirmed 7 Nov (see S3, S3b). Rate limit: not documented. Measure it politely in P1 and record it here.
- [ ] Does S5 (Agmarknet 2.0) provide arrivals after Oct 2025, and how (report export, API)?
- [ ] Which market codes exist for tomato in the Kolar/Chikkaballapur/Bengaluru/Tumakuru cluster, and how often does each report?
- [ ] Top 8 Karnataka onion markets by arrivals, and their reporting rates.
- [ ] Do S1 and S3b agree on overlapping dates for the target markets? Report the share of rows that match.
- [ ] Which S3b market names fail to map to S1 market codes?

## Photo ripeness and ripening clock (F15, verified 14 Nov 2026)

| ID | Source | What we use | How verified |
|---|---|---|---|
| S9 | **Laboro Tomato** (Laboro.AI, CC BY-NC-SA 4.0), `laboro_tomato.zip` 1.65 GB from `assets.laboro.ai` (official link in github.com/laboroai/LaboroTomato) | 804 greenhouse photos, 9,777 hand-labelled tomatoes with masks; classes fully ripened (≥90% red), half (30–89%), green (<30%); 643/161 train/test images | sha256 in manifest; class counts match the README; used for validation only (non-commercial) |
| S10 | **MobileNetV2** ImageNet weights, ONNX model zoo `mobilenetv2-12.onnx` (13.9 MB) | Frozen feature extractor (1000 outputs) run with OpenCV DNN | sha256 in manifest; OpenCV DNN output equals ONNX Runtime within 1e-5 |
| S11 | Sun et al. (2022) *Sci Rep* 12:7891, Table 2 | Days from mature-green to each USDA stage at 12/15/20/25/30 °C for 3 cultivars → `config/ripening_days.yaml` | Copied from the open-access table page; cultivar caveat shown with every estimate |
| S12 | **Open-Meteo** forecast API (free, no key) | Village daily max/min temperature, next 3 days | Live call verified for Kolar 14 Nov 2026; cached by PoliteClient |
| — | USDA 7 CFR §51.1860 (tomato colour classification) | Stage thresholds: Breakers ≤10%, Turning 10–30%, Pink 30–60%, Light red 60–90%, Red >90% | eCFR text |

## F17 store-or-sell sources (verified 26 Nov 2026; IDs from S20 to avoid earlier collisions, D70)

| ID | Source | What we use | Access and point-in-time rule |
|---|---|---|---|
| S3b | data.gov.in variety-wise daily prices, **Karnataka, 30 spellings of 24 crops** | Daily modal prices 2002 → 2026-11 (1,945,738 raw rows, all runs verified complete with 12/12 spot checks) | Existing verified fetch; trade date + 1 day |
| S20 | **NWDP "Reservoir Data (Manual-Daily) Karnataka"** (CKAN `package_show?id=reservoir-data-karnataka`), licence "Other (Open)" | Daily level, live/gross storage (TMC), % full, inflow, outflow, **canal withdrawal**; KRS, Kabini, Harangi, Hemavathy 1990→; Almatti, Bhadra, Tungabhadra, Hidkal, Malaprabha 2006→ | CSV 16.6 MB over IPv4 with OS-trust-store TLS; observation date + 7 days (weekly portal refresh) |
| S21 | **Krishi Marata Vahini** (krama.karnataka.gov.in/reports/DateWiseReport), user-approved research use | Daily APMC prices **and arrivals** by market, 2002 → 2026, one request per month × crop with "AllMarkets" | Polite form posts (2 s), bounded retry, gzip raw pages in the manifest; trade date + 1 day |
| S22 | CEDA Ashoka Agri Market API | Other-state prices/quantities (optional) | Key in `.env` (`CEDA_API_KEY`), user registers; not yet used |
| S23 | **CACP MSP JSON** (cacp.da.gov.in/json.json) | MSP by crop and crop year 2010-11 → 2027-28 (17 F17 crops) | Conservative availability dates (`assumptions.yaml msp.*`) until PIB dates are sourced |
| S24 | NOAA CPC Oceanic Niño Index | ENSO phase for analog years and long-lead signal | Season end + 1 month + 9 days |
| S25 | NOAA PSL DMI (HadISST) | Indian Ocean Dipole | Month + 2 months + 14 days |
| S6 | **Open-Meteo archive (ERA5)**, one point per district (median of its market coordinates) | Daily rainfall 1981 → 2026-11-20 for 31 districts (519,560 rows) | 20 s between requests (provider limit); date + 6 days; trailing 20-year normals |
| S26 | **Chronos-2** (amazon/chronos-2, Apache-2.0), revision 29ec376, sha256 verified | Challenger forecaster, scored only on lockbox windows (D71) | Weights in `data/raw/models/chronos-2/` |
| S27 | **Department of Horticulture, Karnataka: district and taluk offices** ([Kannada page](https://horticulturedir.karnataka.gov.in/4/district-offices/kn), page dated 24 Nov 2026, read 29 Nov 2026) | Office phones farmers can call about storing and handling produce (D84) | `python -m maaru.cli contacts import-horticulture`; raw HTML in `data/raw/contacts/` with a manifest entry; generated `config/contacts_horticulture.yaml` |
| S1 | India Data Portal arrivals (already downloaded) | 244,200 Karnataka arrival rows for all storable crops, 2021 → 2026-05 | `arrivals_storage_s1.parquet`; trade date + 1 day (reconstructed) |

### F17 v3 storage limits and losses (researched 27 Nov 2026; protocol v3 §7)

Reference sources, not downloaded datasets, so no S-IDs. Values live in `config/storage_crops.yaml` (limits) and
`config/assumptions.yaml storage_loss.*` (losses); `python -m maaru.cli config validate` checks both.
Losses are % per month, compounded as `decide.gain` applies them; a monthly rate is derived only when the source
states both the loss and the storage period it covers.

| Crop | Storage form | Max hold (months) | Status | Max-hold source | Loss %/month | Status | Loss source |
|---|---|---|---|---|---|---|---|
| paddy | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/paddy-commodities) | null | field_pending | grid 0.5/1/2 until field data |
| ragi | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/ragi) | null | field_pending | grid 0.5/1/2 until field data |
| maize | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/notified-commodities-and-grade-standards/agricultural/maize) | null | field_pending | grid 0.5/1/2 until field data |
| jowar | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/notified-commodities-and-grade-standards/agricultural/jawar) | null | field_pending | grid 0.5/1/2 until field data |
| wheat | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/notified-commodities-and-grade-standards/agricultural/wheat) | null | field_pending | grid 0.5/1/2 until field data |
| bajra | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/bajra1) | null | field_pending | grid 0.5/1/2 until field data |
| tur | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/arhar/tur-red-gram-whole) | null | field_pending | grid 0.5/1/2 until field data |
| bengal_gram | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/chana-whole) | null | field_pending | grid 0.5/1/2 until field data |
| green_gram | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/moong-whole-) | null | field_pending | grid 0.5/1/2 until field data |
| black_gram | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/urd-whole) | null | field_pending | grid 0.5/1/2 until field data |
| horse_gram | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/horse-gram) | null | field_pending | grid 0.5/1/2 until field data |
| groundnut | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/groundnut) | null | field_pending | grid 0.5/1/2 until field data |
| sunflower | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/sunflower-oilseed) | null | field_pending | grid 0.5/1/2 until field data |
| soyabean | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/soyabean) | null | field_pending | grid 0.5/1/2 until field data |
| safflower | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/safflower) | null | field_pending | grid 0.5/1/2 until field data |
| sesamum | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/sesame-seeds) | null | field_pending | grid 0.5/1/2 until field data |
| cotton | warehouse | 15 | sourced | [WDRA](https://wdra.gov.in/raw-cotton) | null | field_pending | grid 0.5/1/2 until field data |
| arecanut | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/arecnut) | null | field_pending | grid 0.5/1/2 until field data |
| copra | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/ball-copra) | null | field_pending | grid 0.5/1/2 until field data |
| dry_chillies | warehouse | 18 | sourced | [WDRA](https://wdra.gov.in/chillies/red-chillies) | null | field_pending | grid 0.5/1/2 until field data |
| turmeric | warehouse | 12 | sourced | [WDRA](https://wdra.gov.in/turmeric) | null | field_pending | grid 0.5/1/2 until field data |
| potato | cold_store | 6 | sourced | [WDRA](https://wdra.gov.in/table-potatoes) | 0.67 | sourced | [Chourasia et al. 2005](https://doi.org/10.1111/j.1745-4530.2005.00031.x) |
| onion | ventilated_shed | 4 (issues in months 4,5,6,7; else 1) | design | [ICAR-DOGR 2022](https://www.manage.gov.in/publications/eBooks/Good%20Agricultural%20Practices%20in%20Onion%20and%20Garlic.pdf) | 14.3 | sourced | [ICAR](https://icar.org.in/en/node/4701) |

- **WDRA** commodity pages list "Total Shelf Life" for e-NWR storage in registered warehouses (cold storage for table
  potatoes). Read on each page on 27 Nov 2026. Fresh onion's WDRA shelf life is 2 months, but onion is stored in farm
  ventilated sheds, so its limit comes from ICAR-DOGR instead.
- **Onion seasons**, from ICAR-DOGR *Good Agricultural Practices in Onion and Garlic* (2022, ISBN 978-93-91668-35-8),
  chapter 2. Kharif (harvested Oct–Nov) and late-kharif (Feb–Mar) onion is consumed within one or two months and does
  not need storage. Rabi onion (April–May) "is suitable for storage for next six months", until kharif onion arrives
  in October–November. Design: issues April–July with a 4-month cap, so every window ends by November. Other issue
  months allow 1 month (protocol v3 §7).
- **Onion loss**, ICAR page on DOGR trials: the bottom-and-side ventilated structure loses up to 46% in four months,
  giving 1 − 0.54^(1/4) = 14.3%/month. The same page gives 42% in four months for a thatched bamboo structure, and
  54.9% at 120 days in ventilated storage against 7.1% in DOGR cold storage. The 8–10%/month in the v3 brief did not
  match any ICAR source found. RBI WP 08/2024 (TOP inflation) reportedly agrees on seasons, but rbi.org.in blocked
  scripted access, so it was not read in full and is not cited for any value.
- **Potato loss**, Chourasia, Maji, Baskey and Goswami (2005), *J. Food Process Eng.* 28(4):397–416, checked via
  Crossref. Measured weight loss was 5.1–5.26% after 8 months in a commercial Indian cold store, against a stated
  permissible limit of 5%. That gives 1 − 0.9474^(1/8) = 0.67%/month. Moisture loss only; rot and sprouting are not
  included.
- **Not usable as monthly storage losses**: NABCONS 2022 (PIB PRID 2151371) and ICAR-CIPHET 2015 report total
  post-harvest loss across all farm and market stages. A GoI covered-godown norm (0.2% per 365 days plus moisture
  driage; seen only in search snippets of state warehousing guidelines, not read in full) is for milled rice, not
  paddy. The 21 crops with `field_pending` losses keep the v2 grid. Their best source
  is warehouse weight-in / weight-out records with months stored (KSWC/CWC, field visits).

## Farmer phone numbers and cost hints (D83, verified 29 Nov 2026)

- **Phone numbers** live in `config/mandi_contacts.yaml`. Each entry has an official https page, the page's own date and the day it was checked. No personal names are stored. Verified so far:
  - the Agricultural Marketing Department's free market-price helpline, 1800-425-1552 ([KMV page](https://krishimaratavahini.karnataka.gov.in/68/toll-free-no:-1800-425-1552-to-disseminate-the-market-information-to-farmers-and-public./kn), undated);
  - the Kisan Call Centre, 1800-180-1551;
  - the Kolar APMC office, 08152-222217 ([kolar.nic.in Officers](https://kolar.nic.in/en/officers/), "Last Updated: 27.03.2025").
- **Sources tried that did not work:**
  - The department's district office list (`adddseclist.pdf`, 31 Oct 2024) has names and posts but no phones. It was downloaded with approval, found unusable and deleted.
  - chikkaballapur.nic.in has an expired TLS certificate, so it was not used.
  - The old krishimaratavahini.kar.nic.in portal no longer resolves.
  - Agmarknet 2.0 market profiles (`/viewmarketprofileinputpublic`) list per-market offices, but sit behind a captcha. A person can look a number up there and add it with its date. Code must not try.
- **Cost hints** come from `backend/maaru/costs/known.py`, a read-only view of `config/assumptions.yaml`.
  - New entry: `credit.kcc_interest_annual_pct` = 7%, or 4% with prompt repayment ([PIB, 28 May 2025](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2131989), FY 2025-26). This is a crop-loan rate; pledge-loan rates stay to_verify.
- **29 Nov 2026 (D84):**
  - Horticulture offices (S27): 138 kept and 8 malformed numbers dropped. The English page lists offices in a different order and differs by a digit for some (e.g. Belagavi 0831-2432559 vs 0831-2431559), so only the Kannada page is used.
  - Mandi offices: Yadgir and Shorapur APMC from [yadgir.nic.in](https://yadgir.nic.in/en/contact-directory-2/) (dated 20 Nov 2026). The scan of 31 district sites found no other APMC office landlines.
- **30 Nov 2026 (D85), mini-truck hire:**
  - Sources: [LoadUnload pricing](https://loadunload.in/pricing) (van/mini-truck up to 1,500 kg: ₹260 base + ₹19/km, Bengaluru) and [BookMyTempo Tata Ace](https://www.bookmytempo.in/bangalore/tata-ace-chota-hathi) (₹255 base, ₹44–45/km). Both are private operators' published prices, not tariffs. BookMyTempo's own text ("more than 20km is Rs. 20 per km approximately") contradicts its table; the table is used.
  - Not used: Porter publishes only a starting fare (₹230) with no per-km rate. The mukundlogistic.com page did not load. An RBI working paper (WPS 08/2024) farm-level tomato cost figure was seen only in a search snippet, so it is not cited.
- **30 Nov 2026 (D86):**
  - Feed-name aliases in `config/mandi_names.yaml` were checked by district against the S3 live and S3b history market lists. Mulabagilu = "Mulbagal APMC" (Kolar). Gowribidanoor = "Gauribidanur APMC" (now Chikkaballapur). Doddaballa Pur = "Doddaballapur APMC" (Bengaluru Rural). Binny Mill (F&V), Bangalore = "Binny Mill (F&V), Bengaluru APMC" and "Binny Mill (FF&V) Bengaluru APMC". Channapatana = "Channapatna APMC" (Bengaluru South); Channarayapatna (Hassan) is a different market.
  - Gemini models listed by the API that day included `gemini-3.5-flash-lite`, `gemini-flash-lite-latest`, `gemini-3.5-flash` and `gemini-3.8-flash`. The 2.5 models were listed but returned 404.
- **30 Nov 2026 (D87), warehouse-receipt loans:** [NABARD Interest Subvention Scheme](https://www.nabard.org/content1.aspx?id=602&catid=23&mid=23) says crop loans are at 7% p.a. with a 3% prompt-repayment incentive (4% effective). Small and marginal farmers with KCC get concessional credit for up to six months post-harvest against e-NWRs from WDRA-accredited warehouses. The page lists claims for FY 2025-26. The RBI notification page found by search kept redirecting to the RBI home page, so it is not cited.
- **1 Dec 2026 (D89), Krishi Marata Vahini as a live second source:**
  - The date-wise report form (`kmv.date_wise_report`) listed 271 commodities. A live read of tomato for Nov and Dec 2026 took about 7 s for two pages and returned that day's prices for 12 mandis.
  - On 1 Dec most mandis had the same modal price on the same day in both sources (both record the same APMC reports). KMV was newer for some mandis (Kalaburagi 1 Dec vs 25 Nov on data.gov.in; Kolar 30 Nov vs 26 Nov) and carries arrivals.
  - Robots: `krama.karnataka.gov.in/robots.txt` returned 404 (no rules). Politeness: `kmv.min_interval_s` 2 s, `kmv.live_cache_minutes` 180, `kmv.live_timeout_s` 45.
  - Commercial daily-price sites (NaPanta, CommodityOnline, KisanDeals, Agriplus, ACROP) republish Agmarknet, often days late while labelled "today"; not used.

