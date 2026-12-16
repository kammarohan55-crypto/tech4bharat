# Progress log

### 16 December 2026 · Submission guide and product film

The [README](../README.md) links to the [five-minute demonstration](../reports/submission/maaru-mitra-demo.mp4), [PDF](../reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pdf) and [editable PowerPoint](../reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pptx). The diagram follows three decisions from the film, with a separate phone layout and a labelled mock booking flow. The [demo guide](../reports/submission/demo-evidence.md) records the market dates, example costs and storage forecast limits. The [November demonstration](../reports/submission/demo-evidence-2026-11-28.md) remains available for its original evidence.

> Updated at the end of every task, so anyone can see the state of the build.
> Only record numbers that our code produced from real data, and link the report file each one came from.

**Current phase:** P0–P7 built (first cuts); P8 field data + P9 hardening next
**Last updated:** 7 Nov 2026 (P0 done; P1: verified history for 4 crops + live mandi price board)

## Phase checklist

- [x] P0 Scaffold, guardrails, doc fixes
- [ ] P1 Real data ingestion and validation (in progress: S3b done; S1 arrivals pending)
- [ ] P2 Geography, distances, cost model (in progress: built with interim OSM mandi points; human map check pending)
- [ ] P3 Baselines + walk-forward harness (first real numbers) — **baseline run done** (provisional period; DRAFT until commit)
- [ ] P4 Quantile forecaster + glut warning (built; beats persistence at 2–3 days; glut needs calibration — D52)
- [ ] P5 Decision engine + headline backtest + sensitivity (headline run done on development period — D56; lockbox not opened)
- [ ] P6 Agent, gates, memory, mocks, API (first cut built — D53; LLM slots wait for Gemini key)
- [ ] P7 Voice, farmer PWA, café console, evidence page (voice loop, café console, evidence, map built; real-phone test + PWA install pending)
- [ ] P8 Field data, calibration, real gap, pitch numbers
- [ ] Submission package frozen (30 Nov)
- [ ] P9 T2 features, hardening, demo, finale (code freeze 21 Dec)

## P0 acceptance (7 Nov 2026)

- [x] MUST `pytest -q` passes: `python -m pytest -q backend/tests` → **36 passed**. `ruff check backend` → all checks passed.
- [x] MUST validation fails loudly on a broken file and passes on the real one:
  - real file: `config validate` → `PASS … 41 entries` (definition 1, design 15, field_pending 10, sourced 5, sourced_stale 7, to_verify 3; 13 open entries, each listed with how it's handled);
  - broken fixture: `FAIL … 2 problem(s): mandi_charges.commission: null value is only allowed for field_pending / to_verify, not design; mandi_charges.rate: status sourced needs both a source and a year`, exit code 1;
  - plus 9 parametrised broken-file tests in `backend/tests/test_config.py`.
- [x] MUST `python -m maaru.cli --help` lists the groups: config, data, geo (P2), backtest (P3), forecast (P4), api.
- [x] MUST `npm --prefix frontend run dev` serves the skeleton at http://localhost:5173 (Kannada-first, English toggle, 360 px layout). `npm --prefix frontend run build` OK; `npm --prefix frontend test` → 4 passed (string parity, Kannada script present, no numeric facts in UI copy).
- [x] End to end: `GET /health` → `status ok`, assumptions valid (41 entries, 13 open), raw files 0, `data_gov_in_api_key: true` (boolean only), mock integrations []. The UI status card shows the same, read through the `/api` dev proxy.
- [ ] SHOULD S11 (CGS-NPF primary) and S14 (RBI KCC circular) sources: still open, moved to P1 research.

## P1 acceptance (in progress, 7 Nov 2026)

- [x] MUST every raw file in `data/manifest.json` with sha256, no API key in any stored URL: `data manifest-verify` → **687/687 files ok**; the auditor's scan found the key in 0 of 692 data files.
- [~] MUST real row counts and date ranges per source:
  - **S3b (price history), verified run `data/interim/runs/s3b/2026-11-07_sorted`:** Tomato **122,301** rows = API total (111 page-boundary dates re-fetched by date, spot checks 12/12); Onion **103,337** = API total (98 boundary dates, 12/12). Assembled rows are all distinct. Clean `prices_daily_s3b`: **224,877 rows, 2001-01-10 → 2026-11-06** (`reports/data/validation_2026-11-07.json`).
  - S1 (arrivals): **pending human download**. S3 (live): fetcher built, no evening snapshot yet.
- [x] MUST coverage report: `reports/data/coverage_2026-11-07.md|csv`. Eligibility uses only data before 2023-01-01 (D32): reporting rate ≥ 60% and ≥ 250 pre-test trading days. **17 of 321** market × crop pairs eligible:
  - Tomato, Kolar–Bangalore cluster (8): Kolar, Chintamani, Mulabagilu, Channapatana, Binny Mill (F&V) Bangalore, Ramanagara, Chickkaballapura, Doddaballa Pur. Srinivasapur misses at 58.4%.
  - Onion (4): Bangalore, Hubli (Amaragol), Belgaum, Davangere.
- [x] MUST validation tests pass; dropped/flagged counts reported: non-positive price 109, min/modal/max order 22, exact duplicates 618, disagreeing duplicate groups 12 (first kept, all logged), outliers flagged and kept 15,090. Every dropped row is in `data/processed/price_issues_s3b.parquet` with a reason.
- [ ] MUST S1 vs S3b match share: needs S1.
- [ ] MUST `backtest_periods.test_end` frozen: needs S1 (or S5) arrivals coverage.
- [ ] MUST auditor PASS: rows 3/4/6 fixed; final re-audit of rows 1/6 running.
- [ ] SHOULD S5 arrivals answer; an evening S3 snapshot with Karnataka tomato rows.

**Findings worth knowing:**
- **Plain offset paging over S3b silently loses data** (D37). The first download matched the API total but held 24,389 duplicates and missed as many real rows (18-date sample: 44 missing). Sorted paging, boundary re-fetch and spot checks fixed it: **23,784 real rows recovered**. The flawed run `data/raw/s3b/2026-11-07/` is kept as evidence and not used.
- **Market names changed from 2025-11-01** (e.g. 'Kolar' → 'Kolar APMC'; districts split, e.g. 'Bengaluru South'). 109 old→new candidates are listed for **human review** in `reports/data/market_rename_candidates_2026-11-07.csv`; nothing is merged automatically (D6).

## Added 7 Nov (team request): four crops + live mandi price board

- **Crops (D38):** Tomato, Onion, Potato, Beans, chosen from a real scan of 10,555 mandi reports over 14 dates (`reports/data/crop_scan_2026-11-07.md`). Verified history: Potato **76,537** = API total (68 boundary dates, 12/12 checks), Beans **72,925** = API total (66, 12/12).
- **All four crops cleaned:** **373,769 rows** (2001-01-10 → 2026-11-06). Eligible pairs (pre-2023 only): Tomato 13, Onion 4, Potato 3, Beans 6 (`reports/data/coverage_2026-11-07.csv`; DRAFT until committed and rebuilt).
- **Live price board (F12, D39):** first refresh 2026-11-07T10:52:55Z → **4,630 valid rows, 118 commodities, 150 mandis** (S3 today 233 rows + S3b 31 Oct–6 Nov). Same-day tomato comparison on 7 Nov (7 mandis so far): **Gundlupet APMC ₹2,000/quintal vs Chintamani APMC ₹1,000**; within Kolar district, **Bangarpet APMC ₹1,500 vs Kolar APMC ₹1,000**. Modal prices before transport, commission and losses.
- App: **Prices tab** (Kannada/English), crop chips, every-commodity picker, district filter, same-date summary, one card per mandi with date and source. Checked at 375 px: no horizontal overflow.
- Manifest writes now take a cross-process lock (D40). `manifest-verify` → 1021/1021 ok. 60 backend tests, 4 frontend tests pass.

## Real numbers produced so far

| Metric | Value | Crop | Report file | Date |
|---|---|---|---|---|
| Clean price rows (S3b, verified) | 224,877 (2001-01-10 → 2026-11-06) | Tomato + Onion | reports/data/validation_2026-11-07.json | 7 Nov 2026 |
| Eligible mandis (pre-2023 data only) | Tomato 13 (8 in the Kolar–Bangalore cluster), Onion 4, Potato 3, Beans 6 | 4 crops | reports/data/coverage_2026-11-07.csv | 7 Nov 2026 |
| Clean price rows, 4 crops (S3b, verified) | 373,769 (2001-01-10 → 2026-11-06) | 4 crops | reports/data/validation_2026-11-07.json | 7 Nov 2026 |
| Live board, same-day tomato spread (7 Nov, 7 mandis, partial day) | Gundlupet APMC ₹2,000 vs Chintamani APMC ₹1,000 per quintal (modal, before costs) | Tomato | GET /prices/live (raw: data/raw/s3/live_2026-11-07T105255Z) | 7 Nov 2026 |

## Data sources verified

| Source | Verified on | Access method | Notes |
|---|---|---|---|
| S1 India Data Portal (APMC arrivals and prices) | 7 Nov 2026 | Manual download (dev mirror has no file; production needs sign-in) | 2019 → 29 Oct 2025; arrivals, market codes, lat/lon; licence not specified → never committed |
| S3 data.gov.in current daily price (`9ef84268-…`) | 7 Nov 2026 | REST API, key required (sample key ≤10 rows) | Same-day snapshot, no arrivals; filter `filters[state.keyword]`; GODL-India |
| S3b data.gov.in variety-wise daily prices (`35985678-…`) | 7 Nov 2026 | REST API, same key | 82,958,795 rows from 2009, updated 6 Nov 2026; filters State/District/Commodity/Arrival_Date; no arrivals; GODL-India |
| S4 AIKosh variety-wise prices | 7 Nov 2026 | Download needs login | Backup only |
| S17 MyMudra DSA blog | 7 Nov 2026 | Public page | Updated 5 Oct 2026; corrected reference to the gold-loan row 0.5–1.5% |

## Open issues / blockers

- **Human:** S1 manual download (indiadataportal.com → "APMC arrivals and prices (Agmarknet)") into `data/raw/manual/idp/`. This blocks arrivals, the S1-vs-S3b check, `test_end` and P4.
- **Human:** review `reports/data/market_rename_candidates_2026-11-07.csv` and fill `human_confirmed` (yes/no) for the cluster mandis first.
- **Human:** email India Data Portal about S1's licence.
- **Human:** commit when ready, then regenerate reports (`python -m maaru.cli data build`) so their provenance stamp cites a clean commit.
- Start evening S3 pulls (`python -m maaru.cli data fetch-live`, Windows Task Scheduler).
- Does S5 (Agmarknet 2.0) give arrivals after Oct 2025? (P1)
- Onion ₹ headline needs onion transport + storage costs: cited source or field value by **19 Nov**, else onion ships as forecast-only.
- Primary sources still to find: RBI KCC circular (S14), Karnataka holidays (S15), onion storage (S16), post-harvest loss (S13). CGS-NPF (S11) is done.

## Session log

- 7 Nov 2026: project docs created (SPEC, DATA_SOURCES, BACKTEST_PROTOCOL, BUILD_PLAN, assumptions.yaml).
- 7 Nov 2026: setup done (`.env` from template, git init, commit `0b0bf1c`).
- 7 Nov 2026: live source checks (S1, S3, S3b, S4, S17). Plan v1.1: 31 decisions in `docs/DECISIONS.md`. SPEC, DATA_SOURCES, BACKTEST_PROTOCOL, BUILD_PLAN, assumptions.yaml and the field kit updated. `assumptions.yaml` passes its schema rules (41 entries, 13 open nulls, all `field_pending`/`to_verify`).
- 7 Nov 2026: **P0 built.** Backend package (`maaru.config` validator + `get_assumption` that never defaults, `maaru.data.manifest`, `maaru.redact`, `maaru.http` polite cached client, Typer CLI, FastAPI `/health`), frontend shell (Vite 8 + React + TS + Tailwind 4), `.gitattributes`. Early P1 code written but **not yet run on real data**: `maaru.data.ogd` (S3/S3b fetchers, CLI `data fetch-historical` / `data fetch-live`) and `maaru.data.clean`.
  - Install note: PyPI downloads over this machine's default (IPv6) route ran at ~8 KB/s; over IPv4 at ~2.6 MB/s. Workaround used: `pip install --dry-run --report` to resolve, download the 73 wheels with `curl -4` from files.pythonhosted.org (all sha256 verified against PyPI), then `pip install --no-index --find-links <wheelhouse>`. Wheelhouse kept outside the repo at `..\.wheelhouse`.
- 7 Nov 2026: data.gov.in API key generated (account owner signed in; key moved clipboard → `.env`, never printed). Test: S3 Karnataka 52 rows that day; S3b Karnataka Tomato 122,301 rows, Onion 103,337 rows.
- 7 Nov 2026: **Audit round 1 FAIL → fixed.** Coverage look-ahead (D32), CGS-NPF primary source + stale CWC tariff + explicit design values (D33–D35), provenance stamps and secret hardening (D36). **Paging data loss found and fixed** (D37): S3b re-downloaded with verification; 23,784 rows recovered. Audit round 2: rows 3/4/10b PASS; rows 1/6 fixed (per-crop run selection, distinct-rows gate, computed rename sentence, untracked = dirty, summary hashes). 53 backend tests, 4 frontend tests pass.
- 7 Nov 2026: **Team request: more crops + live prices.** Crop scan → 4 advisory crops (D38); verified Potato/Beans history; live mandi price board (backend `maaru.data.live`, API, app Prices tab) (D39); manifest cross-process lock (D40); crop-by-crop headline rule (D41). SPEC v1.2, BUILD_PLAN v1.2.
- 7 Nov 2026: **Audit FAIL on the new features → fixed (D42).** Verified split fetch for busy days (live + crop scan); board summary like-for-like (same variety/grade/date, ≥ 2 mandis, ties listed, partial flagged); dropped-row counts; units tested directly (₹/crate keeps its stale label); crop rationale wording fixed (Beans/Carrot/Brinjal tie; perishable set listed). Re-run: crop scan 14/14 dates complete (ranking unchanged); live refresh 2026-11-07T11:03:43Z complete, 4,705 rows, 0 dropped, 118 commodities, 150 mandis; manifest 1051/1051 ok; 65 backend + 4 frontend tests pass.
- 7 Nov 2026: **Government schemes directory (F13, D44)**: 19 official central + Karnataka links; link check 17/19 passed (PM-KISAN, KCC page and horticulture confirmed in a browser; PM-JAY and PM Kisan Maan-Dhan hidden until re-verified); `GET /schemes`; app Schemes tab (Kannada/English, safety notice). **S1 located (D45):** Old Data 2021–2025 (1006.3 MiB) + New Source 2025–2026 (765.5 MiB); awaiting the team's go-ahead to download. 70 backend + 4 frontend tests pass.
- 7 Nov 2026: **S1 needs a login**: "Download Data" opens the India Data Portal (ISB) sign-in page (email or Google). The team must sign in in Chrome; then the two files (≈1.77 GB) can be downloaded.
- 7 Nov 2026: **P2 built (interim, D46).** Villages: 2,012 (OSM, `data/raw/osm/2026-11-07/villages_overpass.json`). Mandis: 12 cluster mandis located (`config/mandis.yaml`, INTERIM, human check pending; map `reports/geo/mandis_map.svg`). Distances: 60 sampled villages × 12 mandis = 720 OSRM routes, 0 missing (`data/interim/distances.parquet`, `reports/geo/villages_sample.csv`); e.g. median km to Kolar 47.2, Chintamani 47.7, Binny Mill 91.6. Cost model F2 (`maaru/costs/net.py`) for tomato with labelled exclusions (before hamali, before transit loss) and declared transport grid; other crops refuse until costs are sourced. 78 backend tests pass; manifest 1074/1074 ok.
  - **P2 acceptance still open:** human spot-check of 5 mandi points on a map (set `human_checked: true`), then replace interim points with S1 coordinates once downloaded.
- 7 Nov 2026: **S1 requested** (both files) via the team's signed-in Chrome session; India Data Portal emails a download link when the zip is ready (D48). Next: drop files into `data/raw/manual/idp/`.
- 7 Nov 2026: **P2 audit fixes**: commission restricted to its grid; real hamali/transit values deducted once filled; crate conversion in `maaru.costs.units`; Nominatim one shared rate-limited client; endpoints in `config/sources.yaml`; changed raw responses kept as new versions; geo summary stamped INTERIM + provenance. 84 tests.
- 7 Nov 2026: **P3 first real numbers** (`reports/backtest/LATEST`, tomato, 60 villages, 2023-01-01 → 2025-10-31 provisional, 40,411 decisions per scenario). **B1 (price board) vs B0 (home mandi): median ₹0/q in every scenario; mean +₹159/q [95% CI 113–207] at transport ×1.0, +₹103 [58–150] at ×1.5, +₹49 [5–95] at ×2.0 (commission 0); ~25% of decisions worse by > ₹50/q; ~18–21% failed trips. OR (hindsight, never achievable) vs B0: median ₹60/q at ×1.0, ₹0 at ×1.5–2.0.** Honest reading: price information alone does not help the typical farmer and often backfires (stale prices, mandis that don't report); gains are concentrated on specific days. MM must win through forecasts, reliability, real costs and the risk rule (P4–P5). Before hamali/transit loss; modal prices; interim mandi points.
- 7 Nov 2026: **S1 loaded** (88,994 Karnataka rows, 4 crops, 2021-01-01 → 2026-05-31, arrivals all in tonnes; `reports/data/s1_extract.json`). S1 coordinates unreliable across codes; OSM points cross-checked within 0.1–1.2 km (D51). `test_end` frozen 2026-05-31; lockbox Dec 2025 – May 2026 (D50).
- 7 Nov 2026: **P4** forecaster v1 → v3 and glut warning (D49, D52). **P6** agent first cut with gates + mocks + case API (D53). 93 backend tests pass. **P5** MM headline backtest running.
- 7 Nov 2026: **End-to-end case on real data** (village Devara Guttahalli, OSRM distances, live prices): consent → options → choice → MOCK transport booking `MOCK-76F23F9A`. First run picked a non-eligible mandi on a 5-day-old price → fixed (D54). App: café **case console** (Café tab) drives the full flow with MOCK badges.
- 7 Nov 2026: **P5 headline (D55 leakage fixed first, D56):** MM vs status quo mean +₹150/q [115–189], downside 2.9% (price board ~25%), failed trips 784 vs 8,365; MM vs price board +₹2 [−18, 22] at transport ×1.0, +₹43 [23, 64] at ×1.5, +₹77 [55, 99] at ×2.0. Before hamali/transit loss; modal prices; development period only.
- 7 Nov 2026: **Route + transport map (F14, D57)** in the Prices tab (Leaflet + OSM tiles, OSRM route, cost range, nearest OSM bus station; no bus fares). **Evidence tab (F9)** shows the real headline, forecast and glut metrics from `reports/` with DRAFT status. 96 backend + 4 frontend tests pass.
- 7 Nov 2026: **Kannada voice loop live (D58):** keys verified (never printed); Sarvam TTS→STT round trip exact; Gemini `gemini-3.1-flash-lite` slot extraction (Kannada: Tomato 50 crates, village ದೇವರಗುಟ್ಟಹಳ್ಳಿ, owes trader; English: Onion 20 quintals, cash in 3 days; small talk → all null). API: `/intake/text`, `/intake/audio`, `/speech/tts`; app mic records → WAV → transcript + read-back spoken in Kannada. python-multipart added (sha256-verified wheel). 97 backend tests pass.
- 7 Nov 2026: **Pending work finished (D59):** glut calibration (Brier 0.134 ≈ base rate; levels only), credit options for farmers who owe a trader, CLI `forecast run|glut`, `backtest mm`, judges' `README.md`. 98 backend tests pass. Final audit running.
- **Still open (team):** commit; mandi map spot-check; 109 rename reviews; field trips (commission, hamali, transport quotes, transit damage, onion storage, payment delay); native Kannada review; real-phone voice test; onion/potato/beans costs → their ₹ results.
- 7 Nov 2026: **Final audit FAIL → fixed (D60)** and headline rerun `20261107T162227Z_tomato_mm`: actual period 2023-01-01 → 2025-07-01; MM vs home +150/q [115, 189], bad outcomes 25.6% (price board) → 2.9% (MM), failed trips 783 vs 8365; MM vs price board +2 [-18, 22] at ×1.0, +43 at ×1.5, +77 at ×2.0. Consent before voice/LLM; like-for-like live options; labelled explanations; provenance in every run. 100 backend tests.

- 8 Nov 2026: **Data-auditor re-audit of D60: PASS on all 6 items** (home_ref never uses the realised price; real period; provenance in each run; consent before voice/LLM; like-for-like options with labelled caveat; README matches metrics). Removed a pandas deprecation warning. 100 backend tests, ruff clean, 4 frontend tests, build OK. Next: commit, then rerun `data build`, `forecast run`, `forecast glut`, `backtest mm` so the runs carry a clean git hash (currently DRAFT/DIRTY).
- 8 Nov 2026: Committed `0da0fb0`; rerun reproduced the headline exactly (+₹150/q, 2.9% bad outcomes, 783 vs 8,365 failed trips). 360 px UI check (Playwright): no horizontal overflow, no console errors; enlarged the café checkbox. **D61** current transport from field quotes (no reliable current web/official tariff exists; 2015-16 bands stay labelled until ≥3 quotes per band) + map badge. **D62** towns in place lookup, SQLite case memory, merged stale labels, tie → nearer mandi. Live forecast in advice blocked: arrivals (S1) end 31 May 2026 — needs a newer India Data Portal download. 102 backend tests.
- 14 Nov 2026: **F15 tomato photo check** (MobileNetV2 + OpenCV, Laboro test 89.8% on the app path; days to full red from Sun et al. 2022 at the Open-Meteo forecast), **F16 any-produce photo check** (Gemini, tomato 87%, spot check 11/15), production server (`api serve --prod`, CSP, rate limits, hourly live-price refresh, PWA manifest), listen/share in Kannada, Lighthouse fixes (contrast, robots.txt). D63: pinned widely used pandas/pyarrow/duckdb/sklearn because Windows Smart App Control blocks newer DLLs; headline rerun on the pinned environment (+152 ₹/q at ×1). Code review (9 findings) fixed. 125 backend tests, 4 frontend.
- 26 Nov 2026 (F17 day 1, branch `f17-hold-or-sell`): plan approved and saved (`docs/PLAN_F17_HOLD_OR_SELL.md`); design review adopted; **protocol pre-registered and committed (`1e6101b`) before any storable-crop price analysis** (D68–D72). Crop registry for 23 storable crops + rice context, old/new data.gov.in spellings verified by API totals. Context sources: NWDP reservoirs 1990→20 Nov 2026 (125,825 daily rows incl. canal withdrawal; S20), CACP MSP 2010-11→2027-28 (378 rows; S23; conservative availability), NOAA ONI/DMI (S24/S25). S1 arrivals for all storable crops: 244,200 Karnataka rows, 313 markets (`arrivals_storage_s1.parquet`). KMV (S21) adapter works (prices + arrivals, 2002→; AllMarkets per month); full backfill running in the background. S3b history fetch for all crops running (paddy/ragi verified complete). Chronos-2 (Apache-2.0, pinned revision, sha256 verified, S26) + CPU PyTorch 2.15 installed and smoke-tested. CEDA key pending the user's registration.

- 26 Nov 2026 (F17 day 1, evening):
  - **Reservoir map desk-checked** at the user's request against WRD annual reports and the UKP record.
    Unconfirmed districts were dropped; the map is marked `checked`, with `human_checked: false` until a person
    signs it off.
  - **CEDA key** set by the user in `.env` (never printed). `maaru.data.ceda` adapter added: bearer key in the
    header only, raw responses in the manifest. The API rate-limits at about 35 quick requests, so the
    downloader now makes one request per crop for 2002 → today and resumes from saved files.
  - **Arrivals family** (CEDA state arrivals, 4- and 26-week anomalies vs a trailing 5-year norm) built with a
    no-look-ahead test.
  - **Code review (10 findings, all fixed).** Main fix: training rows' seasonal feature contained their own
    outcome → **protocol v2**, ledger restarted; v1 R1 (pinball 0.04138 vs B0 0.04288) stays reported. Also:
    - release calibration now matches the backtest;
    - §9 driver filter applied;
    - one-time storage charges paid in full;
    - bounded inputs;
    - missing costs withhold gains;
    - Kannada driver cards.
  - **Data audit FAIL → fixed (protocol v2.1, D77–D78).**
    - **Copra MSP rule was about a year early** (CACP row Y = season Y+1): now known from 31 Mar Y+1 (PIB dates
      cited).
    - Rabi MSP now known from 31 Dec; ONI per protocol.
    - WITHHELD and RESEARCH_ONLY states; SELL_NOW only from gated horizons.
    - The offer gets the forecast % change.
    - Provenance hashes every input; weights pinned.
    - Real purge test; leave-one-year-out test.
  - **Agent store-or-sell branch:** consent → village → storage advice → farmer gate → MOCK warehouse
    reservation (+ MOCK pledge-loan draft when cash is needed sooner). 160 backend tests and 4 frontend tests
    pass.
  - **Running:** v2 development ledger R1–R5 + shuffle + gates; KMV backfill (13/24 crops); CEDA arrivals
    download (rate-limit back-off).
- 27 Nov 2026 (F17 day 2):
  - **v2 ledger finished** (R1–R5; the laptop slept overnight, so runs resumed in the morning).
    - Kept: MSP (R4, pinball 0.04022 vs 0.04131).
    - Dropped: rain, water and arrivals.
    - Shuffle test collapses.
  - **Gates: F1 9/117, F2 53/117, D1 0/22 → no slice enabled** (D79); README section "Store or sell" reports this
    honestly.
  - **CEDA arrivals** downloaded after the quota reset: 173,420 rows, 24 crops, 2003 →.
  - **Release** `20261127T043801Z_release`: 18 crops; 5 crops with no recent index get no outlook (freshness rule,
    28 days). Release fit bug (out-of-range check) found by publishing and fixed.
  - **Store tab:**
    - browser-tested at 360/768/1440 px; design review (14 findings) all fixed;
    - Lighthouse mobile on the Store tab: accessibility, best practices and SEO 100 in Kannada and English.
  - **Weights sensitivity:** S1 vs KMV 2002–2014 rain feature correlation 0.96–0.999 (cotton 0.88, partial KMV).
  - **Open:** lockbox (one-time, with Chronos-2); KMV backfill finishing; storage costs from the field; official
    sign-off of the reservoir map.
- 27 Nov 2026 (F17 v3):
  - **Index:** KMV-based (complete weekly coverage).
  - **Ledger V1–V6:** ensemble final, 9% better than B0 in development.
  - **Lockbox** opened once: ensemble 11% better than B0 and level with the seasonal baseline; LightGBM alone was best.
  - **Decision rules:** no crop passes; all research-only (D80–D81).
  - **Side sessions:** sourced storage limits and losses per crop; Gemini explanations with a number guard.
  - **Store tab:** accuracy table, past-forecast chart and AI-labelled explanations, verified at 360 px.

### 28 Nov 2026 · F17 weekly publication

The frozen V6 replay restored both prediction Parquets with 13,911 rows each, including 13,668 scored
outcomes. Across 761 previously published forecast windows, the largest difference after rounding was
₹1 per quintal. The replay checks the archived scores and ensemble weights before installing either file.
See the [restoration and refresh instructions](TECHNICAL.md#weekly-store-refresh).

The [weekly release](../reports/storage/20261128T063718Z_release/release.json) for 23 November includes
22 crops and 112 research-only forecast windows. The refresh verified 54 KMV reports and retained daily
market history from 2002 through 27 November 2026. Bajra lacked a current weekly index. The Store API
returned all 112 archived windows. The backend test suite passed all 211 tests.

### 28 November · Prospective scoring and cases

The [live scoring record](../reports/storage/live/2026-11-23.scores.json) contains 112 pending windows.
The first possible completed-window observation is 25 January 2027. Weekly refreshes now calculate adaptive
intervals and the B1 switch, and freeze prospective comparators under the [v4 protocol](F17_LIVE_PROTOCOL.md).
Both farmer and café flows now open storage cases. Research-only and withheld windows cannot be reserved,
and the mock warehouse reservation and pledge draft require different approvals. The backend passed 221 tests.
Deferred field checks are listed in [TECHNICAL.md](TECHNICAL.md#known-limits).

### 28 November · Warehouse rates and crop price evidence

The Store tab, API and CLI now quote FY 2026–27 CWC monthly rent for wheat, maize and non-basmati paddy at five Karnataka facilities. Entering a 50 kg non-basmati paddy bag returned ₹19.18/q/month at Tumkur in the running app. The Kannada and English flows, the 360-pixel layout, 238 backend tests, four frontend tests, lint and the frontend build passed. [Public sources and scope](../reports/data/f17_public_cost_evidence.md)

The development price baseline scored 4,567 onion, 2,231 potato and 2,956 beans observations. Fourteen villages supported a two-market beans comparison. Its gross margin available for extra costs averaged ₹607.44/q per simulated switch. The route cache and local costs cannot establish net gains for the three crops. The 112 weekly storage predictions are awaiting future observed prices. [Crop results](../reports/backtest/20261128T090221Z_crop_evidence/summary.json) · [Weekly scoring record](../reports/storage/live/2026-11-23.scores.json)

### 28 November · Market and variety research, public sources and judging materials

The running Store view shows exact-market forecasts and exact-variety indices, curated policy notices, government contacts and dated grain stocks. The separate paired Chronos-2 and TimesFM pilot covers 101 windows and the scheduled weekly workflow includes prospective scoring. Market aliases, command-area sign-off, field costs and live outcome maturity remain open.

On 29 November the final audit verified the 52-week comparison gate, full four-week policy windows, historical source dates and the bilingual Store interface. Both historical LightGBM specifications and the seeded shuffle passed their independent development checks. The [paired replay](../reports/storage/research_20261128/README.md) quantifies the paddy pilot's changed arrivals inputs.

### 29 November · Gemini and Sarvam availability

The local F17 site rotates requests across three independently configured Gemini projects and three Sarvam accounts. All six passed a short live request. The local production server recovered from a simulated worker crash in an isolated drill. The [production setup](TECHNICAL.md#run-it-in-production) covers teammate installation.

### 29 November · Review of the continued branch, farmer-entered transport (D82)

- **Data from the two ZIPs:** they were extracted into subfolders, so the app could not see 220 files. The files were copied into place. Verified: 13,485 files match their recorded hashes, 0 mismatches. The 27 Nov predictions were kept as `*.orig-27nov.parquet`.
- **Transport (D82):** selling and warehouse storage now use only the farmer's own cost. Unknown means left out and labelled, never guessed. A browser test at 360 px, in Kannada and English, found and fixed a server check that still demanded the old multiplier.
- **Smaller fixes:**
  - the CWC office diary was labelled as a KSWC directory;
  - voice and photo errors and the case consent question now appear in Kannada;
  - the Evidence page headings are now in Kannada.
- **Policy study:** the base week was the news week itself, which already includes days after the announcement. It now uses the last full week before the news. Rerun: [`20261129T181158+0530_policy_studies`](../reports/storage/20261129T181158+0530_policy_studies/results.json). The onion excess change flips from −0.062 to +0.119 log points, so these single-event comparisons stay descriptive only.
- **Tests:** backend 266 passed, ruff clean; frontend 6 passed, tsc clean, production build OK.
- **Open (owner's call):** the 1-day price-age rule leaves the café sale advice empty on most days in the Kolar pilot area. On 29 Nov the newest Kolar and Chintamani tomato prices were 3–4 days old.

### 29 November · Farmer-entered costs with cited hints, official phone numbers (D83)

- **Café:**
  - Commission is now any percent; crate hire, hamali and loss on the way are optional.
  - Blank costs are left out and named in the advice.
  - Hand check on the 25 Nov Chickkaballapura price: ₹2,150 − 8% − ₹5 per crate × 6.67 crates = ₹1,944.67, which is what the app gives.
- **Hints:** every field shows the cited official figure or "no official figure", with a **Use** button. In the browser test, the CWC Tumkur rate for a 50 kg paddy bag filled rent with ₹19.18 per quintal per month, which matches 959 paise per bag.
- **Phones:**
  - Market price helpline 1800-425-1552, Kisan Call Centre, and Kolar APMC 08152-222217, each with its source and dates.
  - Call buttons appear on the price board and café results. Unverified mandis point to the helpline.
- **Tests:** backend 273 passed, ruff clean; frontend 6 passed, tsc clean, build OK. Browser test at 360 px in Kannada and English.

### 29 November · One farmer app, one photo check, storage-help phones (D84)

- **Café page removed.** "Where to sell today" now sits in the Farmer tab. Bottom bar: Farmer, Prices, Store, Schemes, Evidence.
- **One photo check for every crop.** Real Gemini calls on this machine:
  - onion: "fresh red onions", "no visible defects", keeps up to 4 months with about 14.3% loss a month;
  - sprouting potato: "visible sprouts on potato", do not store;
  - tomato: unripe, with the on-server stage green.
  - Without consent, Gemini is never called (a test fails if it is).
- **Storage help:** 138 official Horticulture Department offices in 27 districts, plus Yadgir and Shorapur APMC.
- **Cleanup:** removed the café console, the separate any-crop component, the two old photo endpoints and 22 unused strings.
- **Tests:** backend 279 passed, ruff clean; frontend 6 passed, tsc clean, build OK. Browser check at 360 px in Kannada, no console errors.

### 30 November · Simpler farmer screens, cited transport estimate, farmer walk-through (D85)

- **Farmer tab:**
  - The voice mic shows first, with consent inside the card.
  - No crop buttons, no system status card.
  - The photo check has one upload consent.
- **Route card:** Srinivaspur → Kolar is 26 km. Mini-truck hire is ₹754–1,425 one way, or ₹15–29 per crate for 50 crates. Hand check: 260 + 19 × 26 = 754 and 255 + 45 × 26 = 1,425. Sources and date are shown.
- **Real tests:**
  - photo: beans ("four fresh bean pods") and brinjal ("green brinjals", "some minor discolouration") were identified correctly;
  - voice: Kannada speech, made by Sarvam TTS, was transcribed exactly, and the slots were tomato, 50 crates, village ಶ್ರೀನಿವಾಸಪುರ.
  - Gemini 503 (overloaded) on 4 of 6 calls; the app shows the Kannada "not available" message.
- **Found, not yet fixed (owner to choose):**
  - voice does not fill the sell form;
  - a misspelled village ends the case with an English message that mentions the removed café;
  - the price board ranks a 7-day-old price first;
  - inputs are 39–41 px tall, under the 44 px touch-target minimum.
- **Tests:** backend 280 passed, ruff clean; frontend 6 passed, build OK.

### 30 November · Simple where-to-sell for four crops, fixes from a farmer walk-through (D86)

- **Where to sell:** crop buttons back (tomato, onion, potato, beans); quantity, village and one optional total cost. Real results on 30 Nov:
  - From Srinivaspur, tomato 50 crates: Srinivasapur ₹1,667/q → ₹12,502; Bangarpet ₹11,250; Chintamani ₹9,998.
  - From Kolar, tomato 40 crates: Binny Mill Bengaluru ₹2,200/q → ₹13,200, with a break-even of ₹4,200 over the nearest mandi (Bangarpet).
  - Onion, 10 bags × 50 kg with ₹1,500 costs: Bangarpet → ₹21,000.
- **Voice:** a typed Kannada sentence → "ಹೌದು, ಹೋಲಿಸಿ" → the form filled and compared automatically.
- **Fixed:**
  - five renamed APMCs whose fresh prices were skipped;
  - the town's own mandi dropped as "irregular";
  - a 7-day-old price topping the board;
  - village misspellings leading to a dead end;
  - English notes on Kannada screens;
  - controls under 44 px on the Prices, Schemes and Store tabs.
- **Gemini fallback** for 503 overloads.
- **Tests:** backend 290 passed, ruff clean; frontend 6 passed, build OK. Browser walk-through at 360 px in Kannada and English.

### 30 November · More crops to compare, simpler photo check, verified loan rates (D87)

- **"Where to sell" adds "More crops":** 48 crops in Kannada and English. Real results from Kolar: brinjal 300 kg → Bengaluru ₹8,700, Bangarpet ₹6,600, break-even ₹2,100; banana (Elakki Bale) Bengaluru ₹4,500/q; green chilli Bengaluru ₹4,500/q; ragi no fresh price (last Bangarpet ₹3,200, 26 Nov).
- **Photo check:** consent and photo only. With Kolar chosen above, a real tomato photo gave the pink stage and 3–3.5 days to fully red at 21.2 °C.
- **Loan rates:** KCC 7% / 4% (PIB) and the warehouse-receipt pledge loan 7% (NABARD) are now sourced.
- **Tests:** backend 292 passed, ruff clean; frontend 6 passed, build OK.

### 1 December · Simple Store tab, KMV beside data.gov.in, browser tests (D88, D89)

- **Store tab, step 1 "Will the price go up?":** paddy reads "Latest Karnataka price: ₹3,245 a quintal (week of 16 Nov). In March: likely about the same, between ₹2,924 and ₹3,593", with three reasons (18 of 24 years higher by March, +3.5%; 33% above the MSP of ₹2,441; so about ₹3,204), the measured ±5% error, and "guide only".
- **Store tab, step 2 "Is storing worth it for me?":** hand-checked: 10 quintals of paddy at CWC Tumkur (₹19.18 a quintal a month, 50 kg bags) on a 7% KCC loan: sell now ₹32,450; store until March likely ₹30,897 (bad case ₹28,097); interest about ₹568; trip and storage loss named as not included. Ragi at home on a 4% KCC loan: likely ₹249 more, bad case ₹2,831 less. Onion: no call this week (out-of-range guard); harvested now it keeps safely only until about January; ICAR loss 14.3% a month.
- **Second price source:** KMV beside data.gov.in in "where to sell" and on the Prices tab. 50 crates of tomato from Srinivaspur: Bangarpet ₹11,250 (best), Chintamani ₹9,998, Srinivasapur ₹9,495, and Kolar ₹7,950, which appeared only thanks to KMV (30 Nov, 11,250 quintals arrived).
- **Browser tests:** `npm --prefix frontend run e2e` (Playwright) checks every tab in Kannada and English at 360 px with no console errors, no horizontal scroll and no control under 44 px, plus the sell, store and prices flows. It found and fixed a Leaflet map error when leaving the Prices tab mid-zoom, and the 35 px language button.
- **Tests:** backend 311 passed, ruff clean; frontend 6 passed, build OK; e2e 6 passed (twice in a row).


### 1 December (later) · Store chart back in view, no overlapping text anywhere

- **Store tab:** the price chart (history, today, forecast range, support price) is back in step 1, right under the headline. Price labels have their own margin and the support price is named in the legend, so no label sits on a line; dates show the full year. The month table, past accuracy, markets and news stay under "Details".
- **Overlaps and cut-off text fixed on every tab:** phone buttons (office name above the number, never cut off), long mandi names on the Prices tab, scheme website names, expandable headings and notice links (room inside their 44 px boxes), the warehouse list (name and rent side by side, rent unit in the heading).
- **Browser tests:** `e2e/layout.ts` checks every tab in Kannada and English, with all "Details" panels open, for text drawn on text, cut-off text, text touching its button's edge, controls under 44 px and sideways scroll; a test proves it catches each kind. e2e 7 passed (twice); frontend 6 passed, build OK.

### 2 December · 2026 forecast test, robustness sweep, problem-fit research

- **2026 out-of-sample price test** (Store outlook, sealed lockbox, issues Jan–Sep 2026, 22 crops): typical error 8.0% at 1 month and 12.1% at 3 months vs 9.0% and 14.1% for "price stays the same"; model closer in about 2 of 3 forecasts; range held 7.5–8 times in 10; missed the mid-2026 rallies in paddy, maize, onion and tur. The cautious store rule made no holds in 2026. Files: `reports/assessment/20261202_forecast_2026/`.
- **Robustness:** API sweep (thousands of odd inputs), providers-down tests, 58-request load test, code review. Ten bugs fixed (non-finite numbers → 500, Prices tab crash when offline, developer message on farmer screens, misleading refresh notice, broken saved plan, Windows lock race under load, four KMV cache/failure issues); screen safety net added; typed input capped. Load: 58/58 succeed (warm: sell 9 s median with 28 at once).
- **Problem fit and research:** `reports/assessment/20261202_assessment.md`: strong on where to sell, honest but weak on when, thin on the trader-credit trap and visible agent actions; evidence on what helps farmers (UMP, e-NAM, warehouse receipts, FPOs, MSP procurement).
- **Tests:** backend 330 passed, ruff clean; frontend 6; e2e 10 (incl. server down, AI busy, broken saved plan).

### 3 December · Second bug sweep and Theme 6 research plan

- **Fixed:** voice/typed requests now accept all 52 where-to-sell crops and keep the spoken bag weight; axe accessibility fixes (contrast, labels, keyboard); browser tests now cover accessibility in both languages, 768/1440 px and the route map (15 pass; an opt-in live AI test). Checked with real inputs: photo check (onion good/rotten, sprouting potato) and Kannada/English typed requests.
- **Research:** `reports/Karnataka farmer income interventions.md` (notes in `research_notes/`). Theme 6 has four statements (6.1 selling, 6.2 livestock, 6.3 micro-processors, 6.4 FPO supply). Measured gains come from giving the farmer a second buyer or the cash to wait (UMP +3.5–5.1%, MSP gap for ragi ~₹1,750/q, harvest credit), not from price information alone. Ranked plan: agent reachable from farmer screens (rule), MSP-or-mandi check, bid-and-quote check with UMP checklist, credit panel (APMC pledge loan 0% for 90 days, KCC, PACS), pooled trips (simulation), arrival-surge warning.
- **Config:** KCC/MISS limit note corrected to Rs 3 lakh (RBI circular 13 Jan 2026).

### 3 December · Live API verification on Windows

Tested the running production build at commit `89e8918`. All 29 application API routes passed with representative inputs, including Kannada speech, photo inspection and mandi comparison. Gemini initially returned HTTP 503 and recovered on retest. The optional CEDA historical-data API rejected the configured key as expired.

### 4 December · Farm Brief and Offer Check

The Farmer screen now opens a bilingual audio brief with completed-day mandi comparisons, a selected village's rain forecast and reviewed IMD advisories. Saved audio and text retain the original date. Expired notices drop out of the brief and its playback. The Offer Check reads out a draft from Kannada or English input, allows edits and calculates the take-home amounts once the farmer confirms the terms. Live checks exercised dated market data, local weather, official advisories and Kannada audio intake.

### 4 December · Automatic IMD Farm Brief updates

The Farm Brief checks IMD Bengaluru each day after 18:00 India time while the backend is running. Verified bulletin 96/2026 in both languages and archived both PDFs. The current advisory card shows the issue date, validity and last verification date. Archived editions stay available when a download fails or advice expires. See `python -m maaru.cli data fetch-imd --force` for an immediate check.

### 4 December · Dedicated News page

Today’s Farm Brief is available at `/news`, from the bottom navigation and the Farmer screen. Separate Kannada and English buttons read the same dated news without changing the website language. Each language can replay its saved recording. Local market and farm photographs carry Wikimedia Commons credits and are labelled as illustrations.

### 4 December · Data slice and official data check

All 59 supplied ZIP files already matched the workspace. Restored 134 missing historical files from local copies with the exact manifest SHA-256. Verified the current Agmarknet refresh and all published F17 input paths. Updated the IMD parser for the Kannada cover used in bulletin 97/2026 and downloaded both matched editions, valid through 10 December.

### 4 December · KMV weekly release and mobile verification

Verified one soybean grade correction and two Sira trade withdrawals against 54 dated KMV reports and an independent repeat download. The weekly merge now permits those exact source revisions while preserving the archived 23 November issue and stopping on other row losses. The [new Store release](../reports/storage/20261204T181257Z_release/release.json) was issued on 4 December at 23:42 IST with 112 windows across 22 crops. The refreshed snapshot includes trades through 3 December, and the forecast baseline uses the last complete week ending 29 November.

The production site served the new outlook and both Kannada and English Store plans passed after publication. All 382 backend tests, six frontend tests and 21 Chrome end-to-end tests passed. Fixed three cramped Farmer and photo labels, then verified all six tabs at 320 and 360 CSS pixels in both languages. The remaining field limits are in [TECHNICAL.md](TECHNICAL.md#known-limits).


### 7 December · Android Flutter pilot

Built an Android APK with native Kannada and English screens for selling, prices, Store outlook, Farm Brief, schemes and research evidence. The six client tests passed against fixtures and the running API. The signed APK passed installation and navigation checks on a 360-dp Android 15 emulator, including recovery of a dated Farm Brief after the backend connection was removed. The [Android guide](../flutter.md) contains the APK, build commands and scope of the pilot.

### 16 December · Final submission files, and `main` brought up to date

- IMD changed the English header of its Karnataka bulletin on 15 Dec ("Meteorological Centre, Bengaluru" without
  "State Agro-"). The parser accepts both forms and still requires the IMD, Bengaluru, title, number, date and
  validity checks; two regression tests cover it.
- Added the [13-slide submission deck](../reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pdf) (PDF with
  embedded Segoe UI and Nirmala UI fonts, plus the editable PowerPoint with speaker notes) and the
  [form answers](../reports/submission/form-answers.md) with a source for every number. Live screens were captured
  on 16 Dec at 360 px. Removed the superseded six-slide judge deck and the outdated `START_HERE.md`.
- README now opens with links for judges (deck, demo, APK, answers), lists all six tabs with the 52-crop
  "where to sell", Offer Check, Store and News, and adds the 2026 forecast check. The setup notes
  now point to `main`, which was fast-forwarded to `android-flutter-pilot` (no other branch had unmerged work).
- Checks before the push: no keys in the files or the git history (only a test fixture value), 62 relative doc
  links resolve, 384 backend tests passed, ruff clean, six frontend tests and the production build passed,
  and 18 of 21 Chrome end-to-end tests passed at 360 px in Kannada and English. The two Store tests failed only
  because this PC lacks the 4 Dec weekly market data (`/api/storage/market` answers 404 "Market evidence is
  unavailable"; the outlook itself loads), and the live-voice test is skipped by design because it calls the real
  AI. Flutter is not installed on this PC, so the Android client was not rebuilt; its 7 Dec APK is unchanged.
