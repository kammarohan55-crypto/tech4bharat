# Build plan: phases, acceptance criteria and target dates

Version 1.2 · 7 Nov 2026 (four crops and the live price board, D38–D41). Decisions behind this plan: `docs/DECISIONS.md`.

**Rules**
- A phase is done only when every **MUST** acceptance criterion has real output pasted into `docs/PROGRESS.md`. **SHOULD** criteria can slip to P9 without blocking the next phase; record the slip in PROGRESS.
- The order is deliberate. The **proof pipeline (data → costs → baselines → backtest) comes before any ML or UI**, so we always have honest numbers to show.
- Tiers come from SPEC §3: **T1** ships by the 30 Nov submission, **T2** by the 21 Dec code freeze.

## How this plan wins (judging criteria → what we show)

| Criterion | What we show | Built in |
|---|---|---|
| Problem relevance | Every PS 6.1 line mapped to a feature and a proof (SPEC §1b); field interviews with the six official questions | SPEC, P8 |
| AI quality | Calibrated P10/P50/P90 that beat persistence and seasonal-naive out of sample; glut AUC/Brier; leakage tests that pass, including the shuffle test | P4 |
| Working prototype | Kannada voice → options → approval → mocked actions, on a real Android phone, on a real historical glut day | P6, P7 |
| Architecture | LangGraph with `interrupt()` gates, deterministic money math, real/mock integration interfaces, full provenance | P0, P6 |
| Innovation | Net-after-loss decisions with uncertainty, debt-aware credit comparison (KCC / pledge loan), crowding-aware adoption analysis | P2, P5, P6 |
| **Proof (our edge)** | ₹/quintal gained vs status quo **and vs a price-board app**, with CIs, downside frequency, capture ratio, glut-loss avoided, break-even and sensitivity tables | P3, P5 |
| Market, business model, scalability | Cited market size; success fee only on measured uplift; referral income; the pipeline works for any Agmarknet crop and state | P8, P9 |
| Job creation | JanAI Café sell advisor role, sized from café visits | P8, P9 |

## Calendar

| Phase | Name | Dates | Owner | Depends on |
|---|---|---|---|---|
| P0 | Scaffold, guardrails, doc fixes | 8–9 Nov | All (A drives) | — |
| P1 | Real data ingestion and validation | 9–12 Nov | A: Data/ML | P0, data.gov.in key, S1 download |
| P2 | Geography, distances, cost model | 12–14 Nov | A | P1 |
| P3 | Baselines + walk-forward harness (first real numbers) | 13–16 Nov | A | P2 |
| P4 | Quantile forecaster + glut warning | 16–20 Nov | A | P3 |
| P5 | Decision engine + headline backtest | 19–22 Nov | A | P4 |
| P6 | Agent, gates, memory, mocks, API | 9–25 Nov | B: Agent/backend | P0 (stub the P5 interface until it lands) |
| P7 | Voice, farmer PWA, café console, evidence page | 9–27 Nov | C: Voice/frontend | P0, P6 API contract |
| P8 | Field data, calibration, real gap, pitch numbers | 14–29 Nov | D: Design/field/business | P1, P3 |
| — | **Submission package frozen** | **30 Nov** | All | P0–P8 T1 |
| P9 | T2 features, hardening, demo mode, finale prep | 1–21 Dec (code freeze 21 Dec) | All | — |
| — | Grand Finale, Bangalore Palace | 27 Dec | All | — |

## Human tasks (on the critical path)

| By | Task | Who | Unblocks |
|---|---|---|---|
| 8 Nov | data.gov.in API key into `.env` (sign up via Jan Parichay → My Account → Generate API Key) | Rohan | P1 (S3, S3b) |
| 9 Nov | Sign in at indiadataportal.com, download "APMC arrivals and prices (Agmarknet)" (Karnataka if a filter exists) into `data/raw/manual/idp/` | Rohan | P1 arrivals, P4 |
| 9 Nov | Email India Data Portal asking for S1's licence terms | Rohan / D | Demo snapshot scope |
| 12 Nov | Sarvam AI key and Gemini key in `.env`; Kannada consent script final | C, B, D | P6, P7, field |
| 13 Nov | Spot-check 5 mandi locations on a map | A | P2 |
| 14–15 Nov | Kolar + Chintamani trips (see `field/README.md`) | D (+1) | Commission, hamali, transport, transit damage, payment delay |
| 21 Nov | Tumakuru trip: **onion storage quote + loss**, KCC / e-NWR terms | D (+1) | **Onion ₹ headline (deadline 19 Nov for cited sources; field data still improves it)** |
| 25 Nov | Record a consented 15-second farmer clip | D | Demo |
| 28–30 Nov | Record the 3-minute demo video; freeze the deck | All | Submission |

## Scope-cut rules (decide on the date, don't drift)

| Date | If… | Then… |
|---|---|---|
| 12 Nov | S1 still not downloaded | Start P2/P3 on S3b prices (B0/B1/OR need no arrivals); P4 waits for arrivals; escalate daily |
| 16 Nov | P3 not done | Tomato only for P4–P5; onion, potato and beans become P9 |
| 22 Nov | Tomato headline done but others not | Ship tomato as the ₹ headline; other crops shown on the live board and as forecast evidence only (D41) |
| 19 Nov | No cited source and no field value for onion transport and storage | Onion ships as forecast-quality evidence only; the ₹ headline is tomato-only (no invented onion costs) |
| 22 Nov | MM does not beat B1 meaningfully | Report it honestly; reframe the lead claim on what the data supports (glut-loss avoided, downside frequency); never tune on test months |
| 25 Nov | Kannada voice round trip not working on a phone | Demo text-in, Kannada TTS out; voice moves to P9 |
| 27 Nov | Any T1 screen not working | Cut it from the demo script, not the honesty rules |

---

## P0 · Scaffold, guardrails, doc fixes (8–9 Nov)

**Tasks**
- Create the repo layout from `CLAUDE.md`, `backend/pyproject.toml` on **Python 3.11** (deps: fastapi, uvicorn, pydantic, duckdb, pandas or polars, pyarrow, lightgbm, scikit-learn, httpx, pyyaml, langgraph, python-dotenv; dev: pytest, ruff). Venv: `py -3.11 -m venv backend/.venv`.
- `.gitattributes`: `* text=auto`, LF for `.py .md .yaml .yml .json .csv .ts .tsx` (D30).
- `maaru.config`: load `.env` and `config/assumptions.yaml`. Validate with Pydantic:
  - every entry has a status and one of `value | values | bands | low/high`;
  - `sourced` / `sourced_stale` entries have a source and a year;
  - null only for `field_pending` / `to_verify`;
  - `backtest_treatment` ∈ {`break_even`, `excluded_cancels_in_comparison`} when present.
- `get_assumption(path)` **raises** on null unless the caller passes an explicit sensitivity value, or the caller is the backtest and the entry's `backtest_treatment` allows the exclusion. Either way, the result carries a label.
- `maaru.data.manifest`: add, verify and list raw files (sha256). Strip `api-key` from stored URLs.
- `maaru.http`: one shared client with the `HTTP_USER_AGENT` header, on-disk cache and polite rate limiting.
- `maaru.cli` skeleton (Typer or argparse) with groups `data`, `geo`, `backtest`, `forecast`, `api`.
- Frontend: Vite + React + TS + Tailwind skeleton with a Kannada/English strings file.
- **Research (record in DATA_SOURCES):** replace the CGS-NPF secondary source with the primary notification (S11); find the RBI KCC / interest-subvention circular (S14) and fill `credit.kcc_interest_annual_pct` if it gives the rate.
- Tests: config validation (including a deliberately broken file), manifest hashing, URL key-stripping.

**Acceptance**
- [ ] MUST: `pytest -q` passes; validation fails loudly on a broken assumptions file (test), and passes on the real one.
- [ ] MUST: `python -m maaru.cli --help` lists the command groups.
- [ ] MUST: `npm --prefix frontend run dev` serves the skeleton.
- [ ] SHOULD: S11 and S14 primary sources recorded (or listed as still open in PROGRESS).

## P1 · Real data ingestion and validation (9–12 Nov)

**Tasks**
- **S3b fetcher** (D1): Karnataka × {Tomato, Onion}, 2019-01-01 → yesterday, paging with `limit=1000`. Each page is stored raw in `data/raw/s3b/<date>/` and added to the manifest. Measure and record the rate limit.
- **S1 registration** (D2): register the human's manual download from `data/raw/manual/idp/`; parse Karnataka tomato and onion.
- **S3 live fetcher** (D5): `python -m maaru.cli data fetch-live` stores each snapshot and a `live_snapshots` row. Document a Windows Task Scheduler entry for evening pulls (times in `config/`, not code).
- **S5 check** (D7): can Agmarknet 2.0 give Karnataka tomato/onion arrivals after Oct 2025? Record the answer and the method. If it needs manual export, tell the human exactly what to download.
- Clean into `prices_daily` and `arrivals_daily` (Parquet + DuckDB views). Apply DATA_SOURCES §3, and record and report every dropped or flagged row.
- `market_name_map`: S3b/S3 names → S1 market codes (exact, then normalised). Write the review list for non-exact matches.
- Coverage report: `reports/data/coverage_<date>.md` per market × crop (first/last date, trading days, missing share, median arrivals).
- Cross-check S1 vs S3b modal prices on overlapping dates for the target markets.
- **Freeze the test period** (D8): set `backtest_periods.test_end` in `assumptions.yaml` from the coverage report. Commit it before P4 starts.
- Research: Karnataka holiday notifications (S15); onion storage cost/loss references (S16).
- Answer the open questions in DATA_SOURCES §5.
- **Added 7 Nov:** verified S3b history for all four advisory crops (`config/crops.yaml`); crop-scan evidence report; **live price board** (`data fetch-live`, `GET /prices/live`, app Prices tab); market-rename review list.

**Acceptance**
- [ ] MUST: `data/manifest.json` lists every raw file with sha256; no API key in any stored URL.
- [ ] MUST: real row counts and date ranges printed for tomato and onion in Karnataka, per source (S1, S3b, S3).
- [ ] MUST: coverage report exists; tomato-cluster and onion candidate mandis listed with reporting rates.
- [ ] MUST: validation tests pass; dropped/flagged row counts reported; S1-vs-S3b match share reported.
- [ ] MUST: `backtest_periods.test_end` set and committed.
- [ ] MUST: no synthetic data anywhere in `data/` (auditor PASS).
- [ ] SHOULD: S5 arrivals answer recorded; at least one evening S3 snapshot captured with Karnataka tomato rows.
- [ ] MUST (added): verified history for Tomato, Onion, Potato, Beans; live board shows real same-date prices for a cluster crop in the app.

## P2 · Geography, distances, cost model (12–14 Nov)

**Tasks**
- `config/mandis.yaml` from real market codes in the target districts, with lat/lon from S1 (cross-checked against OSM) and reporting rates. A human spot-checks 5 locations on a map.
- `villages` from one OSM Overpass query for the target districts (raw JSON in `data/raw/osm/`).
- Village → mandi road distance matrix via OSRM (batched `table` calls, cached). Record the fetch time and source.
- `maaru.costs`: unit conversions plus the full F2 net-price function, reading **only** from assumptions:
  - transit loss by distance band;
  - **pooled** and **solo** transport scenarios;
  - `payment_date`;
  - labelled handling of `backtest_treatment` entries.
- Unit tests with hand-computed examples (inputs labelled as test fixtures).
- Research: post-harvest loss study for transit loss (S13).

**Acceptance**
- [ ] MUST: mandis map PNG in `reports/geo/`, spot-check noted in PROGRESS.
- [ ] MUST: distance matrix row count and a few sample distances printed (village, mandi, km).
- [ ] MUST: cost-model tests pass, including "null assumption raises unless a sensitivity value or allowed treatment is supplied" and "results under an excluded parameter carry the 'before hamali' label".

## P3 · Baselines + walk-forward harness (13–16 Nov)

**Tasks**
- Harness from `docs/BACKTEST_PROTOCOL.md` with policies **B0, B1, OR** (no ML yet), the failed-trip rule (D12) and glut-event detection.
- Leakage-check framework (the D−1 assertion, built into the feature/lookup layer; test 4).
- Metrics: gains with block-bootstrap CIs, downside frequency, capture-ratio plumbing, glut-event breakdown, year/season/distance breakdowns.
- **Break-even engine** (D14) for `break_even` parameters (transit loss), shown first for B1 vs B0.
- Run configs for tomato and onion at each pooled-transport multiplier and commission grid point.
- **Recent price-only check** (D9) for B0/B1/OR to the latest S3b date.
- Write `reports/backtest/<run_id>/` with all required files.

**Acceptance**
- [ ] MUST: first real numbers: **B1 vs B0** and **OR vs B0** per quintal, with CIs, for tomato (and onion if its costs exist). This sizes the opportunity on real data.
- [ ] MUST: failed-trip counts reported; `leakage_checks.json` all pass.
- [ ] MUST: results summarised honestly in PROGRESS, including whether B1 already captures most of the gap.
- [ ] SHOULD: break-even transit loss for B1 vs B0; recent price-only check reported.

## P4 · Quantile forecaster + glut warning (16–20 Nov)

**Tasks**
- Feature builder (lags, returns, arrivals and growth, cluster arrivals, cross-mandi spreads, calendar from S15, optional lagged Open-Meteo rainfall), all from data ≤ D−1.
- LightGBM quantile models (P10/P50/P90), monthly walk-forward retraining, tuning only on the pre-test period, **target purge** (D13).
- Glut classifier (≥30% drop within 7 days) with the same discipline.
- Leakage tests 1, 2 (shuffle), 3 and 5.

**Acceptance**
- [ ] MUST: P50 MAE/sMAPE vs persistence and seasonal-naive per horizon and crop (table with real numbers).
- [ ] MUST: PICP of the 80% interval and the calibration plot.
- [ ] MUST: glut AUC and Brier score out of sample.
- [ ] MUST: the shuffle test collapses to baseline; the purge test passes.

## P5 · Decision engine + headline backtest (19–22 Nov)

**Tasks**
- F5 options and risk rule. Cash-need constraint and fair-price check are exposed through the decision interface for P6; neither enters the backtest.
- F6 credit comparison (trader credit vs KCC vs pledge loan) as a pure function over cited assumptions, for P6.
- Add **MM** and **B2** (D10) to the harness. Run the full sensitivity grid. Compute capture ratio, glut-loss avoided and break-even tables.
- **Adoption sensitivity** (D18): price-response fit on the training window only (leakage test 6), MM gain at each share, labelled model-based simulation.
- Open the **lockbox** once at the end. Build `summary.md` per the reporting rules.

**Acceptance**
- [ ] MUST: MM vs B0 and **MM vs B1**: median, mean, P10, downside frequency, 95% CIs, per crop (onion only if its costs exist).
- [ ] MUST: sensitivity table across the grid; break-even table; lockbox result reported separately.
- [ ] MUST: breakdowns by year, season and distance band; glut-loss avoided; capture ratio.
- [ ] MUST: `reports/backtest/LATEST` set; auditor PASS.
- [ ] SHOULD: adoption-sensitivity table (else P9).

## P6 · Agent, gates, memory, mocks, API (9–25 Nov)

**Tasks**
- LangGraph graph with the nodes in SPEC §5:
  - new intake slots: trader quote, need cash by, can shift picking;
  - `interrupt()` at every gate;
  - a SQLite checkpointer and an audit log.
- Integration interfaces with real implementations (live prices) and **mock** ones (transport, warehouse, pledge loan, **KCC draft**, e-NAM, UPI), returning `mock: true`.
- Endpoints from SPEC §7, including `/prices/check` and `/cases/{id}/credit`.
- Recovery paths:
  - live API down → cached real data with an "as of" date;
  - mandi not reporting → exclude;
  - transport cancelled (mock event) → re-plan;
  - a needed parameter is null → say which number is missing.
- Scripted conversation tests: happy path, low-confidence intake, decline at a gate, cancellation re-plan, **tied farmer** (fair-price check → credit compare → KCC draft).
- LLM use is limited to slot extraction (JSON schema validation, retry on failure) and phrasing. A test checks that rupee values in explanations exactly match the engine output.

**Acceptance**
- [ ] MUST: the scripted tests pass end to end against a real data snapshot.
- [ ] MUST: no action executes without an approval record (test).
- [ ] MUST: every mock response carries `mock: true` (test).

## P7 · Voice, farmer PWA, café console, evidence page (9–27 Nov)

**Tasks**
- Sarvam STT/TTS client (current model names from docs, kept in `.env`), audio capture, offline queue, text fallback.
- Screens from SPEC §8 at 360 px, Kannada-first:
  - option cards with **payment date** and glut level;
  - fair-price check;
  - credit compare;
  - MOCK badges and "prices as of <date>".
- Café console with approvals on behalf of the farmer (with consent record), plus a cluster map.
- Evidence page reading **only** from `reports/`, including capture ratio, glut-loss avoided, break-even, adoption sensitivity (labelled) and the real-gap table.

**Acceptance**
- [ ] MUST: voice round trip in Kannada works on a real Android phone (record a short screen capture), or the 25 Nov scope-cut is applied and recorded.
- [ ] MUST: every number on screen traces to the API, which traces to data, assumptions or reports (auditor PASS).
- [ ] SHOULD: Lighthouse mobile check is reasonable; the PWA installs.

## P8 · Field data, calibration, real gap, pitch numbers (14–29 Nov)

**Tasks**
- Import `field/farmer_interviews.csv` and `field/transport_quotes.csv` (validate against the templates; reject PII columns).
- Update `config/assumptions.yaml` where field data fills a parameter (status → `sourced`, with n and dates):
  - commission, hamali, solo transport, transit loss, payment delay, picking flexibility, onion storage.
- Re-run the P5 backtest with a **field-calibrated central** scenario. Compare measured transit loss with the break-even.
- "Real gap" analysis per BACKTEST_PROTOCOL §8, including trader quote vs modal.
- Voice test set: word error rate (WER) and slot accuracy on consented field recordings.
- Pitch numbers (all cited or computed):
  - market size from an official source (e.g. Karnataka horticulture statistics);
  - unit economics in `reports/business/`;
  - café sell-advisor jobs from café visits.

**Acceptance**
- [ ] MUST: field-calibrated headline in `reports/backtest/LATEST/summary.md` (or a recorded reason it's not possible yet).
- [ ] MUST: real-gap table (n, median, range).
- [ ] SHOULD: voice WER and slot accuracy on field audio; unit-economics report.

## Submission package (frozen 30 Nov)

- [ ] Deck: problem (PS map), field evidence, architecture, **headline with CIs vs B0 and B1**, glut-loss avoided, break-even, business model, jobs. Every number links to `reports/`.
- [ ] 3-minute demo video following SPEC §9.
- [ ] README for judges: architecture diagram, how to rerun the backtest, data provenance table, what is mocked.
- [ ] Repo state tagged `submission-2026-11-30`; auditor PASS on `all`.

## P9 · T2 features, hardening, demo, finale (1–21 Dec)

- F11 trip pooling in the café console (needs field quotes).
- F10 console spreading rule; adoption sensitivity if it slipped from P5; stretch: full allocation (labelled model-based simulation).
- Picking-time advice as a backtested policy, if field picking flexibility exists.
- Onion ₹ headline, if it was cut on 19 Nov and costs have since arrived.
- Demo mode on `data/snapshots/demo/` (GODL-licensed real subset + our model outputs): replay of a real glut day, scripted transport cancellation, recorded backup video.
- Code freeze 21 Dec. Rehearse the 3-minute demo daily. Grand Finale 27 Dec.

---

## Copy-paste prompts for Claude Code

**Each phase:**
```
/next-phase
```
(or `/next-phase P3` to pick a specific phase)

**When Claude says a download is blocked:** download the file yourself as instructed and put it where it says. Then:
```
I placed the files in data/raw/manual/<source>/. Register them in the manifest and continue P1.
```

**After field trips:**
```
New field data is in field/farmer_interviews.csv and field/transport_quotes.csv. Run P8: validate, update assumptions with sources, re-run the backtest with the field-calibrated central scenario, and update the evidence summary.
```

**Before every commit:**
```
/audit-data
```
