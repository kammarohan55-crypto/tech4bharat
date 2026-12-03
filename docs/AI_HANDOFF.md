# Maaru-Mitra: complete handoff for the next AI or engineer

> **Newer entry point: `HANDOFF.md` (3 Dec 2026)** has the current status, setup, tests and next steps. This file keeps the deep F17 logic.

Written 27 Nov 2026 at commit `f17-hold-or-sell`. Read this file, then `CLAUDE.md` (the golden rules are binding),
then `docs/DECISIONS.md` (D1–D81). Never contradict a decision silently; add a superseding row instead.

---

## 0. What this project is, in one minute

**Maaru-Mitra** (ಮಾರು ಮಿತ್ರ, "selling friend") is a Kannada, voice-first agent for small Karnataka farmers. It
decides **where and when to sell** using real mandi data, then **acts** (MOCK transport booking, warehouse
reservation, pledge-loan draft, e-NAM listing). The farmer approves every step that involves money or personal data.

- **Hackathon:** Tech4Bharat 2026, Theme 6, PS 6.1 ("Farmers sell at the wrong time, place and price"), Agentic AI.
  Online submission 30 Nov 2026; finale 27 Dec 2026, Bangalore.
- **Our edge:** proof on real data. Walk-forward backtests, pre-registered rules, and a one-time lockbox. We publish
  failures too.

**Branches:**

| Branch | What it is | Rule |
|---|---|---|
| `main` | The 30 Nov submission (tomato advisor, F1–F16, prod server) | Do **not** change before 30 Nov. Merge F17 after that (user decision) |
| `f17-hold-or-sell` | Everything in `main` + F17 "Store or sell" (27+ commits) | Active development branch |

---

## 1. Golden rules: how this repo works, and why

These are from `CLAUDE.md`, summarised. They override convenience.

1. **Real data only.** Every number comes from one of three places: `data/raw` + `data/manifest.json` (sha256),
   `config/assumptions.yaml` (with source and status), or an output in `reports/`. An unknown value is `null` +
   `status: field_pending`, never a "reasonable default".
2. **If data is blocked, stop and ask.** Never synthesise.
3. **Mocks are labelled** (`"mock": true`, MOCK badge).
4. **No look-ahead.** A decision for day D uses data ≤ D−1. Every context row carries `available_at`. Walk-forward
   only, with purge asserts.
5. **Money maths is deterministic.** The LLM only extracts slots and phrases numbers that code already computed. There
   are number-equal guards.
6. **The farmer decides.** Approvals use LangGraph `interrupt()`.
7. **Privacy.** Hashed phone only, consent before storing anything, no PII in prompts or logs.
8. **No hardcoded volatile endpoints.** They live in `config/sources.yaml` and `.env`.
9. **Generic User-Agent.** Respect rate limits and cache.

**Evaluation discipline (F17):**
- Protocols are written and committed **before** results (`docs/F17_PROTOCOL.md`).
- Every change after that is a new version with a dated reason.
- Development ledgers are capped at 6 runs.
- The lockbox (sale windows ending ≥ 2025-12-01) **has now been opened once**. It cannot be used again as a clean
  test.

---

## 2. Setup and commands (Windows)

```powershell
py -3.11 -m venv backend/.venv
backend\.venv\Scripts\python -m pip install -e "backend[dev]"
copy .env.example .env   # then fill keys; never print or commit .env
backend\.venv\Scripts\python -m pytest -q backend/tests        # 207 pass
backend\.venv\Scripts\python -m ruff check backend
npm --prefix frontend install; npm --prefix frontend test; npm --prefix frontend run dev   # http://localhost:5173
backend\.venv\Scripts\python -m maaru.cli api serve --reload  # http://127.0.0.1:8000
```

**`.env` keys** (never print them; `config.secret_presence()` shows booleans only):
- `DATA_GOV_IN_API_KEY`, `GEMINI_API_KEY` (model `LLM_MODEL=gemini-3.1-flash-lite`), `SARVAM_API_KEY`,
  `CEDA_API_KEY`, optional `SENTRY_DSN`;
- `HTTP_USER_AGENT` must be generic (no e-mail).

**F17 CLI** (`python -m maaru.cli hold …`):
- `build`: KMV daily → weekly members → v3 index;
- `kmv`: polite KMV backfill + build;
- `ceda`: CEDA arrivals (quota-limited);
- `baselines`;
- `release --model-run <run>`: weekly outlook. The kind is chosen from the run label: V1/V2 LightGBM, V3 ETS,
  V4 Chronos-2, V5 TimesFM, V6 ensemble;
- `lockbox --model-run <run>`: **already used once; refuses a second opening**.

Ledger scripts that produced the published numbers are in `backend/scripts/f17/` (run from `backend/`):
- `runs_v3_forecast_ledger.py`: part A (V1–V6, final choice, shuffle test, forecast gates);
- `runs_v3_decision_gates.py <run>`: part B (D1 at crop costs, rules a and b).

**Environment gotchas:**
- **D73 import order:** `maaru/__init__.py` imports `lightgbm` **before** pandas/pyarrow. With pyarrow 18.1 loaded
  first, LightGBM 4.7 crashes on Windows. Scripts start with `import lightgbm`.
- **Indian government hosts** are slow or broken over IPv6, and some send incomplete TLS chains. Use
  `data/context.ipv4_client()` (IPv4 + OS trust store via `truststore`). Never disable TLS verification.
- **Rich/console output:** set `PYTHONIOENCODING=utf-8` (₹ and Kannada break cp1252).
- **Git Bash:** use `C:/…` paths inside Python strings. CRLF warnings are harmless.
- **`reports/storage/data/district_weights.csv`** is pinned by sha256 (`run.WEIGHTS_SHA256`) and stored with
  `-text` (`.gitattributes`). Do not re-save it.
- **Laptop sleep pauses long runs.** Keep it plugged in. The keep-awake request was denied by the app classifier.
- **Smart App Control** blocks unsigned DLLs if it is re-enabled (D63). Never change security settings yourself.

### 2b. New teammate setup: what is NOT in git, and how to get it

GitHub has all the code, docs, configs, reports and `data/manifest.json`. It deliberately does **not** have the
secrets file or the downloaded data.

1. **Code:**

   ```powershell
   git clone https://github.com/kammarohan55-crypto/tech4bharat.git
   cd tech4bharat
   git checkout f17-completed-work   # all work up to 3 Dec 2026; start with HANDOFF.md
   ```

   `main` is the 30 Nov submission. Merge after 30 Nov.
2. **Keys:** the only secrets file is **`.env`** in the project root (git-ignored). Two options:
   - Make your own keys and fill a copy of `.env.example`. This is better: usage and quotas are then yours.
     - data.gov.in API key (free sign-up)
     - Google AI Studio `GEMINI_API_KEY`
     - Sarvam `SARVAM_API_KEY`
     - CEDA `CEDA_API_KEY` (register at api.ceda.ashoka.edu.in; about 35 requests before a daily-style HTTP 429)
     - optional `SENTRY_DSN`
   - Or receive the owner's `.env` privately (never through GitHub or public chat).

   Never commit or print it. Keep `HTTP_USER_AGENT` generic.
3. **Data** (`data/`, git-ignored, about 7.7 GB). Either copy the owner's whole `data/` folder (zip it and share
   privately), or at least these:

   | Folder | Size | Needed for | If missing |
   |---|---|---|---|
   | `data/processed/` | ~70 MB | Everything F17 (KMV table, v3 index and features, MSP, rain, reservoirs, CEDA) | Rebuild with the CLI (hours) |
   | `data/interim/` | ~220 MB | Tomato pipeline caches, case DB, explanation cache | Regenerated on use |
   | `data/raw/models/` | 1.4 GB | Chronos-2 and TimesFM weights (pinned revisions) | Re-download the same revisions from Hugging Face; the manifest checks sha256 |
   | `data/raw/kmv/` | 0.84 GB, 8,073 pages | Rebuilding the KMV table (`hold build`) | `hold kmv` re-downloads politely (many hours) |
   | `data/raw/s3b/` | 1.1 GB | Tomato pipeline, v1/v2 F17 | `data fetch-historical` (hours, needs the data.gov.in key) |
   | `data/raw/manual/` | 0.65 GB | S1 India Data Portal zips | **Cannot be re-fetched without a portal sign-in.** Copy them |

   After copying, run `python -m maaru.cli data manifest-verify`. Every file is checked against its sha256.
4. **Check:** `pytest -q backend/tests` (207 pass); `npm --prefix frontend test`; then `api serve` and
   `npm --prefix frontend run dev`, and open the ಸಂಗ್ರಹ / Store tab.

---

### 2c. Restoring the frozen V6 files and running a weekly refresh

Use Python 3.11 and the CPU build of PyTorch. With the project's `uv` setup, install the forecast
environment from the repository root. The commands below assume a separate environment at `backend/.venv`.

```powershell
uv pip install --python backend/.venv/Scripts/python.exe --torch-backend cpu -e "backend[f17,dev]"
backend\.venv\Scripts\python.exe backend/scripts/f17/restore_v6.py
backend\.venv\Scripts\python.exe -m maaru.cli hold refresh
```

Restoration runs once against the original data snapshot. It replays the admitted LightGBM, ETS, Chronos-2
and TimesFM models, compares the raw and calibrated scores and ensemble weights with the committed tables,
then installs both prediction Parquets under `reports/storage/20261127T075747Z_model_V6/`. It resumes
from completed monthly folds in `data/interim/f17_replay/`. The development ledger and lockbox are preserved.

Run `hold refresh` once per week in Karnataka time. It reads the public KMV reports for the previous and
current calendar months and covers intervening months after a missed run. It retains each dated raw report
in the manifest and carries the historical rows forward into `data/interim/f17_weekly/`. Each successful
issue archives its forecasts, actual publication time and source hashes in `reports/storage/`. The weekly
index is `reports/storage/live/YYYY-MM-DD.txt` (the issue week's Monday). The publisher then switches
`LATEST_RELEASE` for the running Store tab. Missing crop data is marked stale. A failed run leaves the last
published issue available, and repeating a successful week returns its existing status.

## 3. Repository map

```
backend/maaru/
  config.py                 Settings (.env, SecretStr), assumptions loader (no defaults)
  data/                     S3b fetch/clean (ogd.py, clean.py), manifest, s1.py (India Data Portal), kmv.py (S21),
                            ceda.py (S22), crops.py, context/ (reservoirs S20, rain S6/ERA5, msp S23, climate S24/S25)
  forecast/ decide/ backtest/ geo/ costs/   tomato pipeline (F2–F5, F10)
  agent/graph.py            LangGraph: consent → locate → decide → choose → act; store branch (intent="store"):
                            storage → storage_choose → storage_act (MOCK warehouse + pledge draft)
  holdsell/                 F17 (details in §5)
  llm/slots.py              Gemini strict-JSON slot extraction (pattern reused by holdsell/explain_llm.py)
  api/main.py, api/prod.py  FastAPI (+ rate limits, CSP); /storage/* endpoints at the end of main.py
frontend/src/               React + TS + Vite PWA; components/StorageAdvisor.tsx = Store tab; i18n/strings.ts
                            (kn + en, **no digits/₹/% in strings**, enforced by strings.test.ts)
config/                     assumptions.yaml, storage_crops.yaml (F17 registry + storage limits),
                            reservoir_command.yaml, sources.yaml, crops.yaml, mandis.yaml
data/                       git-ignored except manifest.json (sha256 of every raw file) and snapshots/demo
reports/                    backtest/ (tomato), storage/ (F17 runs, ledgers, releases, lockbox), ui/ (Lighthouse)
docs/                       SPEC, BUILD_PLAN, DATA_SOURCES, DECISIONS (D1–D81), BACKTEST_PROTOCOL,
                            F17_PROTOCOL (v1 → v3), PLAN_F17_HOLD_OR_SELL, PROGRESS, this file
```

---

## 4. Feature status (whole product)

| # | Feature | Status | Evidence / notes |
|---|---|---|---|
| F1 | Real data pipeline (S3b verified fetch, cleaning, coverage, manifest) | Done | `data/`, D32–D42 |
| F2 | Net-price cost model (commission, transport ×grid, hamali pending) | Done (some costs `field_pending`) | `costs/`, D33–D35, D61 |
| F3 | Quantile price forecaster (tomato, 1–3 days) | Done | Beats "tomorrow = today" at 2–3 days, **not** at 1 day (README) |
| F4 | Glut warning | Built, **not shown to farmers** | Brier score equals the base rate (D59) |
| F5 | Decision engine + headline backtest | Done | Tomato, development period 2023–2025-07: +₹152/q vs home mandi [118, 192]; bad outcomes 25.6% → 2.6% (README, D56/D60) |
| F6 | Debt-aware selling, credit, storage/pledge (mock actions) | Done (MOCK) | `agent/credit.py`, `integrations/mocks.py` |
| F7 | Agent workflow with approval gates | Done | `agent/graph.py`, SQLite checkpointer, audit log |
| F8 | Kannada voice (Sarvam STT/TTS + Gemini slots), PWA; the café console was removed on 29 Nov 2026 (D84) and its sell comparison moved to the Farmer tab | Done | D58; **real-phone voice test still open** |
| F9 | Evidence page | Done | Headline numbers from `reports/` |
| F10 | Crowding-aware advice | Adoption sensitivity only | Console spreading / feedback not built |
| F11 | Trip pooling | **Not built** (T2) | |
| F12 | Live mandi price board | Done | Auto-refresh in the API lifespan; registers files in the manifest |
| F13 | Government schemes directory | Done | Link checker |
| F14 | Route + transport-cost map | Done | OSRM, D57 |
| F15 | Tomato photo ripeness + days to red | Done | 89.8% on the app path (D64) |
| F16 | Any-produce photo check (Gemini) | Done, spot check only | 11/15 (D67) |
| Prod | Production server, Sentry, uptime HEAD | Done | D65/D66 |
| **F17** | **Store or sell (storable crops, 1–6 months)** | **Built and measured; no crop enabled (research only)** | §5 |

---

## 5. F17 "Store or sell": full logic

### 5.1 Goal
For storable Karnataka crops, forecast the price range 1–6 months ahead. Say "store" only when even the bad case
pays after storage costs. Explain why with evidence: driver values, similar past years, how often prices rose,
and our own accuracy record. Let the farmer enter their own costs in their own units.

### 5.2 Protocol history (`docs/F17_PROTOCOL.md`)

| Version | What changed | Why |
|---|---|---|
| v1 | Pre-registration: S3b index, features, gates, lockbox | Limit forking paths |
| v1.1 | No monotone constraints in training | LightGBM quantile loss rejects them (D74). Priors are kept as an explanation filter |
| v1.2 | Water map checked; CEDA arrivals; R3/R5 ledger order; frozen district weights | Data availability |
| v2 | Leave-one-year-out `b1_q50` (training rows contained their own target) | Code-review finding (D75) |
| v2.1 | Conservative MSP/ONI dates (copra MSP was about a year early), WITHHELD/RESEARCH_ONLY states, offer-relative forecasts, hashed inputs | Data audit (D77/D78) |
| **v3** | **KMV index**, model candidates V1–V6, crop-specific storage, rules (a)/(b) | v2 index was patchy (D79) |

### 5.3 Data and point-in-time rules
- **S21 KMV** (krama.karnataka.gov.in DateWiseReport, ASP.NET form, 2 s politeness, gzip raw pages in the
  manifest): 2,436,423 daily market × variety rows, 24 crops, 2002 → 2026-11-26. Prices in Rs/quintal and
  arrivals in quintals.
  - Same data as S3b: 617,959 market-day pairs, median difference 0%.
  - Available trade date + 1 day.
- **S3b** data.gov.in (the v1/v2 source, cross-check). **S1** India Data Portal arrivals 2021+ (geography only).
- **S22 CEDA API:** bearer key; **quota of about 35 requests before HTTP 429**; one request per crop for the whole
  period; resumable. Used for the v1.2/v2 arrivals family, which was not admitted.
- **S20 NWDP reservoirs:** observation + 7 days.
- **S6 ERA5 rain** (Open-Meteo, 20 s pacing): + 6 days.
- **S23 CACP MSP:** conservative availability.
  - Kharif: 15 Jul of crop year Y.
  - Rabi: 31 Dec of Y (approvals ran into November).
  - Copra: the CACP row Y is the season Y+1 MSP, known 31 Mar of Y+1 (PIB dates in `assumptions.yaml`).
- **S24 ONI:** season end + 1 month + 9 days. **S25 DMI:** + 2 months + 14 days.
- **S26 Chronos-2** (`amazon/chronos-2` rev `29ec376`) and **S27 TimesFM 2.5** (`google/timesfm-2.5-200m-pytorch`
  rev `1d95242`): Apache-2.0, weights in `data/raw/models/`, sha256 in the manifest.
  - **Moirai and TimesFM 3 weights are non-commercial: excluded.**

### 5.4 Price index v3 (`holdsell/index_v3.py`)
Per crop, the member series is market × variety.
- **Weekly price:** the median daily modal (Mon–Sun); modal prices outside [min, max] are dropped.
- **Weekly outlier:** |log p − trailing 13-week median| > log 2 is dropped (≥ 4 earlier weeks).
- **Member at w:** observed at w and in ≥ 4 of the trailing 26 weeks.
- **Basis:** trailing 26-week median of (log p − cross-sectional median).
- **Index:** the arrivals-weighted median of (log p − basis), weighted by trailing 52-week arrivals. It needs ≥ 3
  members and nothing is interpolated.
- **Coverage:** 105/105 recent weeks for 20 crops. Bajra is sparse in KMV and gets no outlook.
- The v2 index (`INDEX_V2`) is kept for the record.

### 5.5 Targets, evaluation, calibration
- **Issue:** Monday t uses the index up to the week ending Sunday t−1.
- **Horizons:** h ∈ {1, 2, 3, 4, 6} months; 9 months is research only (copra, arecanut, turmeric, dry chillies);
  onion and potato h ≤ 4.
- **Sale window:** 4 ISO weeks from the first Monday ≥ t + h months.
- **Target:** y = median(log index in the window) − log index(t−1), with ≥ 3/4 weeks observed
  (`targets.make_targets`).
- **Walk-forward** (`evaluate.walk_forward`): monthly cutoffs from 2015. Train only on rows with `target_end` <
  cutoff. The purge assert checks max train `target_end` < min test issue. Development = `target_end` ≤ 2025-11-30.
- **v3 comparisons** use **first-Monday issues** (the common subset). LightGBM trains on all weekly issues.
- **Calibration** (`calibrate.py`): split-conformal per h from **raw** out-of-sample predictions that matured before
  the cutoff (last 3 years), scaled by 13-week volatility. The median is never moved.

### 5.6 Models (v3 candidates; ledger `reports/storage/ledger_v3.csv`)
- **V1 LightGBM** (`model.py`): fixed parameters; features pos52, ret4/13/26, vol13, yoy, h, ISO-week sin/cos,
  crop_code, b1_q50 (leave-one-year-out for training rows), msp_gap, msp_yoy.
- **V2:** V1 + KMV arrivals. Not admitted.
- **V3 AutoETS(52)** (`series_models.ets_fp`, statsforecast 2.1.1).
- **V4 Chronos-2** and **V5 TimesFM 2.5**: zero-shot on the weekly log index up to t−7.
  - Window quantile = median over the window weeks of each weekly quantile.
  - TimesFM quartiles = mean of neighbouring deciles.
  - **No covariates were used** (the plan mentioned MSP/arrivals covariates; protocol v3 registered zero-shot).
- **V6 ensemble** (`ensemble.py`): quantile-wise weighted mean of V1 + V3 + V4 + V5.
  - Weights ∝ 1 / trailing 3-year pinball loss on matured outcomes; equal until 30.
  - Then calibration.
  - **Chosen as the final spec** (lowest development pinball).

### 5.7 Storage economics and decision rules
- **Formulas** (`decide.py`):
  - `net_now = ref·(1−c)`
  - `G_k = Q_k·(1−c)·(1−ℓ)^k − rent·k − fixed − net_now·(1+i·k)`
- **Inputs:**
  - Ref = the farmer's offer. The forecast % change is applied to it (D77).
  - One-time rent is paid in full, and windows longer than the period it covers are blocked (D76).
  - Inputs are bounded; missing costs → gains withheld (NEEDS_COSTS).
- **States:** WITHHELD (guard), RESEARCH_ONLY (no gated horizon), HOLD (P10 gain > 0, best P10, ties go to the
  earlier window), SELL_NOW (every enabled P50 < 0), UNCERTAIN.
- **Storage rules** (`storage_rules.py`, `config/storage_crops.yaml`, `assumptions.yaml storage_loss.*`):
  - Max hold comes from WDRA shelf life: 12 months for grains, pulses and oilseeds, 15 for cotton, 18 for dry
    chillies, 6 for potato in cold storage.
  - Onion (ICAR-DOGR): issues in Apr–Jul up to 4 months, otherwise 1.
  - Loss: onion 14.3%/month and potato 0.67%/month are sourced; all others are `field_pending` (grid 0.5/1/2%).
- **Rule (a):** the P10 hold above.
- **Rule (b)** (`decision_v3.seasonal_rule_backtest`): hold to the window with the largest B1-median gain > 0 at the
  crop's costs. Judged against selling now.
- **Gates** (`gates.py`), per crop × h:
  - **F1:** P50 MAE ≥ 5% better than the best of B0/B1/B2, with bootstrap CI90 low > 0.
  - **F2:** P10–P90 coverage 75–85% and below-P10 5–15%.
  - **D1:** mean gain > 0 with CI low > 0, median ≥ 0, false holds ≤ 20%, ≥ 30 episodes, ≥ seasonal.
  - **Bootstrap:** crop-year blocks, 1,000 resamples.
  - The lockbox can only switch slices off.

### 5.8 Release and app
- **`issue.release`:** live forecast from the final spec (ensemble weights = latest development weights), then
  calibration offsets from the run's raw predictions.
- **Evidence:** LightGBM `pred_contrib` families, shown only with ≥ 2% share, the same sign in 3 monthly refits and
  agreement with the prior. Plus analog years (`analogs.py`, K ≤ 5, distance ≤ 1, ENSO tag), base rates, and the
  **accuracy** record (typical error, range held of 10, past 3-month forecasts vs actual).
- **Gemini explanation** (`explain_llm.py`): every number must equal a number in the evidence pack, or it falls back
  to templates; cached; labelled AI-written.
- **Freshness:** crops whose last complete index week is > 28 days old get no outlook.
- **API:** `GET /storage/crops`, `GET /storage/outlook?crop=`, `POST /storage/advice` (units quintal/kg/tonne/bag;
  per month/year/one-time). Logic is in `holdsell/advice.py`.
- **Agent:** `POST /cases` with `intent: "store"` → storage branch with gates (tests in `test_agent.py`). **The
  frontend does not use the store branch yet**; the Store tab calls `/storage/*` directly.
- **Store tab** (`StorageAdvisor.tsx`):
  - outlook chart (history, range, middle, MSP, today), month rows and a research banner;
  - cost form, result and missing-cost hints;
  - accuracy table and past-forecast chart;
  - evidence and AI explanation.
  - Lighthouse (mobile, Store tab): 100/100/100 in kn and en.

### 5.9 Results (all on first-Monday issues; lower pinball is better)

| | B0 "same price" | B1 seasonal | V1 LightGBM | V4 Chronos-2 | V5 TimesFM | **V6 ensemble (final)** |
|---|---|---|---|---|---|---|
| Development 2015 – Nov 2025 | 0.0474 | 0.0465 | 0.0441 | 0.0441 | 0.0450 | **0.0431** |
| **Lockbox Dec 2025 – Nov 2026 (opened once)** | 0.0509 | 0.0454 | **0.0431** | 0.0452 | 0.0483 | 0.0453 |

- **Shuffle test:** collapses, so no leak was found.
- **Lockbox typical error (V6):** 8.4% (1 month), 13.0% (3), 16.2% (6). Coverage 74–80%.
- **Forecast gates (development):** F1 23/117, F2 57/117.
- **D1 (development):**
  - Rule (a): 0/22.
  - Rule (b): 0/22. Best: potato +5.8%, dry chillies +7.4%, onion +2.0%, but 33–41% losing holds.
- **D1 (lockbox):**
  - Rule (a): no holds.
  - Rule (b): positive for 16/22 crops (dry chillies +37%, onion +8%; one year).
- **Result: no crop × horizon is enabled. Every crop is research-only** (D79–D81).

Runs:
- `reports/storage/20261127T075747Z_model_V6/` (final development)
- `20261127T111722Z_lockbox/`
- release `20261127T110230Z_release/`
- v2 history in `ledger.csv`, `20261127T015737Z_model_R4/`

---

## 6. Delivery status and outstanding work

1. **Live track record (the only clean way forward now that the lockbox is used).**
   - Weekly fetch, rebuild, release and archiving are implemented. Section 2c describes restoration and operation.
   - Each weekly refresh scores completed sale windows using the first available verified weekly index. Run
     `python -m maaru.cli hold score` to verify the archive or recover after an interrupted publication.
     Inspect `reports/storage/live/YYYY-MM-DD.scores.json` for pending, insufficient-data and matured counts,
     adaptive coverage and disabled crop/horizon pairs. The first pilot window closes 24 January 2027.
   - The feedback step applies γ = 0.005 and turns a slice off after 26 consecutive paired weeks worse than
     B1. New weekly releases freeze the B1 and LightGBM quantiles, ensemble residual inputs and seasonal choices.
   - To continue the pilot from a new checkout, also copy the dated daily KMV Parquet referenced by
     `weekly_refresh.daily_file` in the latest archived weekly release. The next fetch checks its SHA-256.
     The private handoff's original data and two restored model-run prediction Parquets are also needed.
   - This checkout uses a local Codex automation on Mondays at 08:00 Asia/Kolkata. A new checkout needs its
     own schedule and forecast environment. Sentry cron check-ins remain optional.
   - Done when weekly releases accumulate and the scores appear in `reports/storage/live/`.
2. **Protocol v4, pre-registered before any new result.**
   - [Registered protocol and decision thresholds](F17_LIVE_PROTOCOL.md), committed before outcomes on
     28 November. The prospective comparison includes weekly issues dated from 1 December 2026.
3. **Field data that unlocks advice.**
   - Grain, pulse and oilseed storage loss (now `field_pending`).
   - KSWC/WDRA warehouse rent.
   - Commission and hamali per mandi.
   - Put them in `config/assumptions.yaml` with a source and `status: sourced`.
4. **Market-level forecasts.** Store shows dated research ranges for an exact market and variety where enough
   prior observations exist. The seasonal market basis and interval calibration use verified KMV observations
   and the archived development forecast. The registered method is in [F17 research extensions](F17_RESEARCH_EXTENSIONS.md).
5. **Variety-specific indices.** Store calculates an index across reporting markets for each exact KMV label.
   Combining aliases such as local paddy grades into a single group still needs the team's variety review.
6. **Foundation models with covariates.** The engineering pilot ran both pinned models with matched price-only
   and covariate inputs. In the forecast environment install the optional CPU dependency with
   `python -m pip install -e "backend[f17,f17-research]"`. After each successful `hold refresh`, run
   `python -m maaru.cli hold covariates` and `python -m maaru.cli hold covariate-scores`. Retrying reuses
   the crop files. The Monday schedule includes both commands. Comparisons require 52 matured paired issues
   per crop and horizon. See [paired scoring](../reports/storage/covariates/scores.json).
7. **Rain and water families** were not admitted in v2 (rain 48% of crops better, water 17%).
   - Retry only with KMV 2002–2014 district weights (sensitivity: rain correlation 0.96–0.999 vs current weights)
     and the checked command map.
   - The reservoir map (`config/reservoir_command.yaml`) needs **human sign-off** (`human_checked: false`).
8. **Policy and public evidence.** Three selected government notices cover a stock limit, an export restriction
   and a duty change. The guard uses the announcement time and applies only to directly affected crops.
   Run `python -m maaru.cli hold event-studies` for the retrospective comparisons. Maintaining the list
   requires adding dated notices as they are verified. Store includes six bilingual agency contacts and dated
   national rice or wheat stocks. The [public evidence audit](../reports/data/public_context/README.md)
   documents 85 monthly stock observations, 1,195 Karnataka rice records and six command-area comparisons.
   The paddy production-to-price link lacks timely published data. The twelve copra comparisons support
   no causal advice. The separate public-context ZIP restores the eight raw inputs.
9. **Agent store branch in the UI:** farmer and café entry points now open the same bilingual storage
   case. Research and withheld windows provide a price view. A warehouse reservation and pledge-loan
   draft each require a separate, current approval and are clearly marked MOCK.
10. **Merge `f17-hold-or-sell` into `main` after 30 Nov** (user decision). Then update the README top section.
11. **Tomato pipeline open items** (PROGRESS "Still open"):
    - mandi map spot-check;
    - 201 candidate rename rows for four crops, including the 109 tomato/onion rows in the original handoff
      ([reproducible audit](../reports/data/f17_handoff_audit.md));
    - field trips (commission, hamali, transport quotes, transit damage, onion storage, payment delay);
    - native Kannada review;
    - real-phone voice test;
    - farm-level net rupee gains for onion, potato and beans. The [development study](../reports/backtest/20261128T090221Z_crop_evidence/summary.json)
      records the available gross price comparisons and gaps in route coverage.
12. **Housekeeping:**
    - The [clean development replay](../reports/storage/reproduction_20261128/README.md) records the verified
      comparisons and a historical volatility fallback issue in V1 and V2. The original runs retain their stamps.
    - The manifest regression now waits for both writer processes to finish startup before racing their updates.
      It checks each expected path and reaps subprocesses on failure.
    - The commit security-review plugin returned HTTP 401 (re-authenticate it).

---

## 7. Conventions to keep

- Kannada first.
- **Strings in `i18n/strings.ts` contain no digits, ₹ or %.** Numbers come from the API.
- 360 px phone layout, 44 px targets.
- One focus ring rule in `index.css`.
- Use the design tokens (leaf, tomato, turmeric, cream, ink).
- Every new external dependency, account, key or download needs the user's approval. State size and licence. Pin
  revisions and add sha256 to the manifest.
- Before a new evaluation result: write the protocol change, commit it, then run.
- One ledger per protocol version (≤ 6 runs).
- Keep `LATEST_*` pointers consistent (`LATEST_RELEASE`, `LATEST_GATES`, `LATEST_BASELINES`).
- Run the `data-auditor` checklist (`.claude/agents/data-auditor.md`) and the code review after each feature.
  Update `docs/PROGRESS.md` and `docs/DECISIONS.md`.
