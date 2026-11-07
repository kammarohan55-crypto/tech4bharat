# Build plan: phases, acceptance criteria and target dates

Rule: a phase is done only when **every acceptance criterion has real output pasted into `docs/PROGRESS.md`**.

The order is deliberate. The **proof pipeline (data → costs → baselines → backtest) comes before any ML or UI**, so we always have honest numbers to show.

| Phase | Name | Target dates | Suggested owner | Depends on |
|---|---|---|---|---|
| P0 | Scaffold and guardrails | 8–9 Nov | Data/ML lead | — |
| P1 | Real data ingestion and validation | 9–12 Nov | Data/ML lead | P0 |
| P2 | Geography, distances, cost model | 12–14 Nov | Data/ML lead | P1 |
| P3 | Baselines + walk-forward backtest harness (first real numbers) | 13–16 Nov | Data/ML lead | P2 |
| P4 | Quantile forecaster + glut warning | 16–20 Nov | Data/ML lead | P3 |
| P5 | Decision engine + headline backtest + sensitivity | 19–22 Nov | Data/ML lead | P4 |
| P6 | Agent (LangGraph), gates, memory, mocks, API | 14–25 Nov | Agent/backend lead | P0 (uses P5 through an interface; stub the interface until P5 lands) |
| P7 | Voice + farmer PWA + café console + evidence page | 14–27 Nov | Voice/frontend lead | P0, API contract from P6 |
| P8 | Field data import + calibration + "real gap" analysis | 14–29 Nov (weekend field trips) | Design/field/business lead | P1, P3 |
| — | **Submission package frozen** | **30 Nov** | All | P0–P8 MVP |
| P9 | Hardening, demo mode, stretch F10, pitch | 1–21 Dec (code freeze 21 Dec) | All | — |

Parallel work: P6 and P7 can start after P0 against stubbed interfaces, on separate git branches. P8 runs alongside, on weekends.

---

## P0 · Scaffold and guardrails

**Tasks**
- Create the repo layout from `CLAUDE.md`, `backend/pyproject.toml` (deps: fastapi, uvicorn, pydantic, duckdb, pandas or polars, pyarrow, lightgbm, scikit-learn, httpx, pyyaml, langgraph, python-dotenv; dev: pytest, ruff).
- `maaru.config`: load `.env` and `config/assumptions.yaml`. Validate the schema with Pydantic: every entry has a status and one of `value | values | bands | low/high`; `sourced` and `sourced_stale` entries have a source and a year; null is allowed only for `field_pending` or `to_verify`. Expose `get_assumption(path)`, which **raises** on null unless the caller passes an explicit sensitivity value.
- `maaru.data.manifest`: add, verify and list raw files (sha256).
- `maaru.cli` skeleton (Typer or argparse).
- Frontend: Vite + React + TS + Tailwind skeleton with a Kannada/English strings file.
- Tests: config validation, manifest hashing.

**Acceptance**
- [ ] `pytest -q` passes; config validation fails loudly on a deliberately broken assumptions file (test).
- [ ] `python -m maaru.cli --help` lists the command groups.
- [ ] `npm --prefix frontend run dev` serves the skeleton.

## P1 · Real data ingestion and validation

**Tasks**
- For each of S1–S4 in `docs/DATA_SOURCES.md`: open the page, confirm access, and record the verification date. Write a fetcher **or**, if a login or captcha blocks automation, **stop and tell the human** exactly what to download into `data/raw/manual/<source>/`.
- Fetch Karnataka rows for **tomato** and **onion** (all markets) for the full available history, plus a live pull from S3.
- Clean into `prices_daily` and `arrivals_daily` (Parquet + DuckDB views). Apply the validation rules from DATA_SOURCES §3, and record and report every dropped or flagged row.
- Coverage report: `reports/data/coverage_<date>.md` per market × crop (first and last date, trading days, missing share, median arrivals).
- Cross-check S1 vs S2 on overlapping dates for 3 markets.
- Answer the open questions in DATA_SOURCES §5.

**Acceptance**
- [ ] `data/manifest.json` lists every raw file with sha256.
- [ ] Real row counts and date ranges are printed for tomato and onion in Karnataka.
- [ ] Coverage report exists; tomato-cluster and onion candidate mandis are listed with reporting rates.
- [ ] Validation tests pass; dropped/flagged row counts are reported.
- [ ] No synthetic data anywhere in `data/` (auditor PASS).

## P2 · Geography, distances, cost model

**Tasks**
- `config/mandis.yaml` from real market codes in the target districts, with lat/lon from S1 (cross-checked against OSM). Include reporting rates. A human spot-checks 5 locations on a map.
- `villages` from one OSM Overpass query for the target districts (store raw JSON in `data/raw/osm/`).
- Village → mandi road distance matrix via OSRM (batched `table` calls, cached). Record the fetch time and source.
- `maaru.costs`: unit conversions plus the F2 net-price function, reading **only** from assumptions. Unit tests with hand-computed examples (in tests, label inputs as test fixtures).

**Acceptance**
- [ ] Mandis map PNG in `reports/geo/`, spot-check noted in PROGRESS.
- [ ] Distance matrix row count and a few sample distances printed (village, mandi, km).
- [ ] Cost-model tests pass, including "null assumption raises unless a sensitivity value is supplied".

## P3 · Baselines + walk-forward harness (first real numbers)

**Tasks**
- Implement the harness from `docs/BACKTEST_PROTOCOL.md` with policies **B0, B1, OR** (no ML yet).
- Leakage-check framework (the D−1 assertion, built into the feature/lookup layer).
- Run configs for tomato and onion at sensitivity multiplier 1.0 and the other grid points.
- Write `reports/backtest/<run_id>/` with all required files.

**Acceptance**
- [ ] First real numbers: **B1 vs B0** and **OR vs B0** per quintal, with CIs, for both crops. This sizes the opportunity on real data.
- [ ] Failed-trip counts reported.
- [ ] `leakage_checks.json` all pass.
- [ ] Results summarised honestly in PROGRESS (including if B1 already captures most of the gap).

## P4 · Quantile forecaster + glut warning

**Tasks**
- Feature builder (lags, returns, arrivals and growth, cluster arrivals, cross-mandi spreads, calendar, optional lagged Open-Meteo rainfall), all from data ≤ D−1.
- LightGBM quantile models (P10/P50/P90), monthly walk-forward retraining; tuning only on the pre-test period.
- Glut classifier (≥30% drop within 7 days) with the same discipline.
- Shuffle test and other leakage tests.

**Acceptance**
- [ ] P50 MAE/sMAPE vs persistence and seasonal-naive per horizon and crop (table with real numbers).
- [ ] PICP of the 80% interval and the calibration plot.
- [ ] Glut AUC and Brier score out of sample.
- [ ] Shuffle test collapses to baseline (proving no leakage).

## P5 · Decision engine + headline backtest

**Tasks**
- F5 options, risk rule, and the F6 debt and storage logic.
- Add **MM** to the harness. Run the full sensitivity grid. Open the **lockbox** once at the end.
- Build the headline `summary.md` per the reporting rules.

**Acceptance**
- [ ] MM vs B0 and **MM vs B1**: mean, median, P10, downside frequency, 95% CIs, per crop.
- [ ] Sensitivity table across the grid; lockbox result reported separately.
- [ ] Breakdowns by year, season and distance band.
- [ ] `reports/backtest/LATEST` set; auditor PASS.

## P6 · Agent, gates, memory, mocks, API

**Tasks**
- LangGraph graph with the nodes in SPEC §5, `interrupt()` at every gate, a SQLite checkpointer, and an audit log.
- Integration interfaces with real implementations (live prices) and **mock** ones (transport, warehouse, pledge loan, e-NAM, UPI) returning `mock: true`.
- Recovery paths: live API down → cached real data with an "as of" date; mandi not reporting → exclude; transport cancelled (mock event) → re-plan.
- FastAPI endpoints from SPEC §7. Scripted conversation tests: happy path, low-confidence intake, decline at a gate, cancellation re-plan.
- LLM use is limited to slot extraction (JSON schema validation, retry on failure) and phrasing. Add a test that rupee values in explanations exactly match the engine output.

**Acceptance**
- [ ] The scripted tests pass end to end against a real data snapshot.
- [ ] No action executes without an approval record (test).
- [ ] Every mock response carries `mock: true` (test).

## P7 · Voice, farmer PWA, café console, evidence page

**Tasks**
- Sarvam STT/TTS client (current model names from docs, kept in `.env`), audio capture, offline queue, text fallback.
- Screens from SPEC §8 at 360 px, Kannada-first, MOCK badges, "prices as of <date>".
- Café console with approvals on behalf of the farmer (with consent record), plus a cluster map.
- Evidence page reading **only** from `reports/`.

**Acceptance**
- [ ] Voice round trip in Kannada works on a real Android phone (record a short screen capture).
- [ ] Every number on screen traces to the API, which traces to data, assumptions or reports (auditor PASS).
- [ ] Lighthouse mobile check is reasonable; the PWA installs.

## P8 · Field data import and calibration

**Tasks**
- Import `field/farmer_interviews.csv` and `field/transport_quotes.csv` (validate against the templates; reject PII columns).
- Update `config/assumptions.yaml` where field data fills a parameter (status → `sourced`, with n and dates). Re-run the P5 backtest with a **field-calibrated central** scenario.
- "Real gap" analysis per BACKTEST_PROTOCOL §8. Voice test set: word error rate (WER) and slot accuracy on consented field recordings.

**Acceptance**
- [ ] Field-calibrated headline in `reports/backtest/LATEST/summary.md`.
- [ ] Real-gap table (n, median, range).
- [ ] Voice WER and slot accuracy on field audio reported honestly.

## P9 · Hardening, demo, stretch

- Demo mode on `data/snapshots/demo/` (a real subset): replay of a real glut day, scripted transport cancellation, recorded backup video.
- Stretch F10, cluster allocation (labelled model-based simulation).
- README for judges: architecture diagram, how to rerun the backtest, the data provenance table, what is mocked.
- Code freeze 21 Dec. Rehearse the 3-minute demo daily.

---

## Copy-paste prompts for Claude Code

**First session (no code yet):**
```
Read CLAUDE.md, then every file in docs/ and config/assumptions.yaml. Summarise in 15 bullets what we are building, the golden rules, and the backtest protocol. Then list anything ambiguous or any risk you see, especially around getting real data. Do not write code yet.
```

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
