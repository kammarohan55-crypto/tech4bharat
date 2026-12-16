# Maaru-Mitra: technical guide

The [README](../README.md) is the short version for judges and visitors. This file holds the detail: how the
system is built, every measured result with its source run, the verification record, known limits, and how to
set up, run, test and refresh the project.

**Contents:** [Architecture](#architecture) · [Golden rules](#golden-rules) · [Results in detail](#results-in-detail) ·
[Verification record](#verification-record) · [Known limits](#known-limits) · [Set up on a new PC](#set-up-on-a-new-pc-windows) ·
[Run it in production](#run-it-in-production) · [Test everything](#test-everything) · [Weekly Store refresh](#weekly-store-refresh) ·
[Rebuild everything](#rebuild-everything) · [Debugging](#debugging) · [Data provenance](#data-provenance) ·
[What to build next](#what-to-build-next) · [Working in this repo](#working-in-this-repo)

---

## Architecture

```
data.gov.in (S3 live, S3b history) ─┐                        ┌─ LangGraph agent: consent → locate → decide → choose → act
Krishi Marata Vahini (S21) ─────────┤                        │     interrupt() gates · MOCK integrations · audit log
India Data Portal S1 (arrivals) ────┼─ maaru.data (verified,  │
OpenStreetMap + OSRM (villages, ────┤   manifest + sha256) ──┤─ FastAPI ── React PWA (Kannada-first, 360 px)
 mandis, roads)                     │                        │          └─ Flutter Android pilot
IMD bulletins, Open-Meteo ──────────┤                        │
Sarvam (Kannada STT/TTS), Gemini ───┘  maaru.costs · maaru.forecast · maaru.backtest · maaru.holdsell (Store)
 (slot extraction and wording only)
```

| Layer | Choice |
|---|---|
| Language | Python 3.11 (backend), TypeScript (web), Dart (Android pilot) |
| API | FastAPI, Pydantic v2 |
| Data | DuckDB + Parquet, pandas; every downloaded file registered with its SHA-256 in `data/manifest.json` |
| Forecasting | LightGBM quantile regression, AutoETS, Chronos-2 and TimesFM 2.5 (revision-pinned), accuracy-weighted ensemble with conformal ranges |
| Agent | LangGraph state graph, `interrupt()` approval gates, SQLite case memory |
| AI | Gemini (strict-JSON slot extraction, photo condition form, wording), Sarvam AI (Kannada speech to text and read-aloud), MobileNetV2 ONNX (tomato ripeness) |
| Web | React + Vite PWA, Tailwind, Recharts, Leaflet + OpenStreetMap tiles |
| Tests | pytest, Vitest, Playwright (Kannada and English at 360 px, axe accessibility) |

## Golden rules

These rules are enforced by tests and data audits:

1. **Real data only.** Every number comes from a downloaded dataset in `data/manifest.json`, a sourced line in
   `config/assumptions.yaml`, or a report our code produced. Unknown values are `null` with `status: field_pending`.
2. **If real data cannot be fetched, stop.** No synthetic or placeholder data to keep going.
3. **Anything simulated or mocked is labelled.** Mock integrations return `mock: true` and show a MOCK badge.
4. **No look-ahead.** A decision for day D uses only data dated D−1 or earlier (walk-forward harness, leakage tests).
5. **Money maths is deterministic.** The language model only extracts fields and phrases numbers that code computed.
6. **The farmer decides.** No selling, booking, borrowing or data sharing without an explicit approval step.
7. **Privacy.** No Aadhaar, bank numbers or names in files, logs or prompts; phone numbers hashed; consent first.
8. **No hard-coded volatile details.** Model names, endpoints and portal URLs live in `.env` or `config/`.
9. **Polite HTTP.** A generic `User-Agent`, rate limits respected, responses cached on disk.

---

## Results in detail

### Where to sell: tomato walk-forward backtest

Tomato, 60 seeded villages around Kolar and Chikkaballapur, actual decision dates **2023-01-01 → 2025-07-01**
in the development period. The lockbox (Dec 2025 – May 2026) is untouched. Run
[`20261114T040531Z_tomato_mm`](../reports/backtest/20261114T040531Z_tomato_mm/summary.md).

Baselines: **B0** sells at the home mandi. **B1** (price board) goes to the mandi with the best price dated D−1
or earlier, minus transport; if that mandi does not report on day D it is a **failed trip** (round trip paid,
sold at home on its next reporting day).

| Transport cost (× 2015-16 rates) | Maaru-Mitra vs selling at home (mean ₹/quintal, 95% CI) | Bad outcomes (worse by > ₹50/q): price board → Maaru-Mitra | Maaru-Mitra vs price board | Failed trips: Maaru-Mitra / price board |
|---|---|---|---|---|
| ×1 | +152 [118, 192] | 25.6% → 2.6% | +4 [-16, 24] | 681 / 8,365 |
| ×1.5 | +135 [103, 174] | 24.9% → 2.4% | +46 [24, 67] | 568 / 7,802 |
| ×2 | +121 [91, 157] | 22.7% → 2.1% | +79 [56, 102] | 461 / 7,177 |

**What the data supports:** price information alone does not help the typical farmer (median gain ₹0; 1 in 4
decisions lose money). Maaru-Mitra keeps the same upside with a fraction of the risk, and earns more than a
price-board app when transport is costly. The median gain is ₹0 because on most days the home mandi *is* best,
and Maaru-Mitra says so.

**Limits:** modal prices (not prices received), before hamali and transit loss, 2015-16 transport rates,
commission assumed equal, tomato only for rupee results. These are simulated decisions on real prices; field
outcomes are not yet measured. Reproducibility: the pinned environment is the reference; moving pandas 3.1 → 2.2
changed the ×1 gain by +₹2/q (D63).

**Forecaster** (P10/P50/P90, LightGBM, walk-forward, leakage tests including a shuffle test): beats "tomorrow =
today" at 2 and 3 days (MAE 264 vs 272, 306 vs 321) but **not at 1 day** (207 vs 203); the 80% interval covers
74–80% of outcomes. It was improved (v1 → v3) while looking at development-period results, so those are
optimistic; the untouched lockbox is the clean test. Glut warning: AUC 0.67; after calibration its Brier score
(0.134) equals the base rate, so it is **not shown to farmers**.

### Store or sell: weekly outlook for 22 storable crops

The Store tab shows a weekly **price outlook 1–6 months ahead** (middle estimate and P10–P90 range of a Karnataka
market index), how accurate past forecasts were, plain reasons built by code from the release, and a
store-or-sell calculator that takes the farmer's own costs. Rules were **pre-registered before every result**
([`F17_PROTOCOL.md`](F17_PROTOCOL.md) v1 → v3), and nothing was tuned after seeing a score.

**Data (protocol v3):** the price index comes from Krishi Marata Vahini, Karnataka's APMC portal: 2.4 million
daily market rows from 2002, matching data.gov.in on 617,959 market-days (96% within 2%). Each week is an
arrivals-weighted median across markets and varieties, built point-in-time.

**Models:** LightGBM (price, season, MSP); AutoETS; Chronos-2 and TimesFM 2.5 (open, Apache-2.0,
revision-pinned); an ensemble weighted by recent accuracy. Walk-forward from 2015 with monthly retraining. The
shuffle test collapses, so no leak was found.

| Pinball loss, first-Monday issues (lower is better) | Development 2015–Nov 2025 | **Lockbox Dec 2025–Nov 2026 (opened once)** |
|---|---|---|
| "Price stays the same" (B0) | 0.0474 | 0.0509 |
| Seasonal pattern (B1) | 0.0465 | 0.0454 |
| LightGBM (V1) | 0.0441 | **0.0431** |
| Chronos-2 / TimesFM 2.5 | 0.0441 / 0.0450 | 0.0452 / 0.0483 |
| **Ensemble (V6, frozen final)** | **0.0431** (9% better than B0) | 0.0453 (11% better than B0, level with B1) |

Typical error of the final model on the lockbox: 8.4% at 1 month, 13.0% at 3 months, 16.2% at 6 months. Its
range held the real price 74–80% of the time.

**2026 check** ([assessment](../reports/assessment/20261202_assessment.md), 22 crops, model frozen with data to
30 Nov 2025): at 3 months the typical error was 12.1% against 14.1% for "price stays the same" (154 forecasts),
the model was closer in 69% of them, it got the direction right on 78% of moves of 5% or more, and its range
held the real price 7.5 times in 10. It missed sharp 2026 jumps, so the app calls the outlook a guide.

**Decision gates** (each crop's own sourced storage limits and losses, e.g. onion 14.3%/month and stored only
from the April–July harvest):

| Rule | Development result | Lockbox result |
|---|---|---|
| "Store only if even the bad case pays" | 0 of 22 crops pass | 0 holds |
| Seasonal rule | Positive on average for potato (+5.8%), dry chillies (+7.4%) and onion (+2.0%), but 33–41% of holds lost money (limit 20%) | Positive for 16/22 crops: dry chillies +37%, onion +8% (one year, few holds) |

**So no crop is enabled for a store call:** the app shows outlooks and history only. A 1–6 month forecast is
still too uncertain for the cautious rule, and the seasonal rule loses money too often for a farmer who cannot
afford a bad year. Runs: `reports/storage/ledger_v3.csv`, `20261127T075747Z_model_V6/`, `20261127T111722Z_lockbox/`.
Decisions D79–D81.

### Photo checks

**Tomato ripeness** (Laboro Tomato test split, 1,996 hand-labelled tomatoes, scored once; run `20261114T041156Z_ripeness`):

| Method | Accuracy | Macro-F1 |
|---|---|---|
| Always "green" (majority class) | 65.9% | — |
| OpenCV colour vs USDA 7 CFR §51.1860 stages (tuned on train) | 82.7% | 0.68 |
| Pretrained MobileNetV2 + trained head | 88.4% | 0.82 |
| **The app's own code path** (network band + colour stage + disagreement guard) | **89.8%** on the 98% it answers | 0.84 |

Days to full red come from measured ripening times at 12–30 °C (Sun et al. 2022, *Sci Rep*, 3 cultivars, range
shown) and the Open-Meteo 3-day forecast. Limits: greenhouse Japanese data, one tomato per photo, time to red is
not time to spoilage, Kolar hybrids may differ. The photo is never stored.

**Any-produce photo check** (prebuilt Gemini vision model, no training; run `20261114T041642Z_vision`). The model
only fills a strict form of what is visible; fixed rules in code turn that into advice. Consent first; the photo
is re-encoded (no location data) and never stored.

| Check | Result |
|---|---|
| Tomato ripeness vs hand labels (20 per class) | Gemini 87% on 55/60 answered · our MobileNet 80% on the same photos |
| Public photos (potato, onion, beans, brinjal, plus a painting, a logo and a microscope slide) | right advice 11/15, right produce 13/15 |

Misses we report: a painting of potatoes accepted as potatoes, dry onion skin read as cracks, one provider
"high demand" error, and one green-potato photo where our own rule escalated greening to "rot" (fixed after the
run, D67, so 11/15 is the pre-fix score). Fifteen photos is a spot check, not a validation.

---

## Verification record

| Date | Check | Result |
|---|---|---|
| 16 Dec 2026 | Backend tests (`pytest`) | 384 passed |
| 16 Dec 2026 | Ruff, Vitest, production build | clean · 6 passed · built |
| 16 Dec 2026 | Playwright browser suite (21 tests) | 18 passed, 2 Store tests failed because the 4 Dec weekly data archive is missing on that PC (`/api/storage/market` 404), 1 live-AI test skipped by design |
| 16 Dec 2026 | Secrets scan of the files and all commits | no keys; only a test fixture value |
| 4 Dec 2026 | Full suite on the complete data | 382 backend tests, 6 Vitest tests, production build, Ruff, config validation and **21 Chrome end-to-end tests** passed |
| 4 Dec 2026 | Screens | Farmer, Prices, Store, News, Schemes and Evidence in Kannada and English at 360 px, English at 768 and 1440 px; no serious or critical axe findings; no horizontal overflow at 320 px |
| 4 Dec 2026 | KMV merged snapshot | **2,439,283 daily rows through 3 Dec 2026**; all 2,427,643 pre-November rows match the previous snapshot in every column; 11,640 Nov–Dec rows match the current captures |
| 4 Dec 2026 | API | all 35 documented FastAPI operations checked with representative local and live-provider responses |
| 4 Dec 2026 | Store release `20261204T181257Z_release` | 112 forecast windows across 22 crops; all 22 release-input fingerprints verified |

Mobile checks used Chrome touch emulation; physical-device and farmer field checks are still to do.

## Known limits

- **The price outlook is a guide.** On unseen 2026 data its typical error was 12.1% at 3 months against 14.1% for
  "price stays the same", and it missed the mid-2026 rallies (paddy, maize, onion, tur). No crop is enabled for a
  store call.
- **The approval-gated agent is backend only.** The LangGraph agent with approval gates and MOCK
  transport/warehouse/pledge-loan/e-NAM actions is built and tested (`backend/maaru/agent/`, `/cases`), but no
  screen calls it yet.
- **Partner actions are MOCK.** No partner sandbox exists for transport, warehouse, pledge loans, e-NAM or UPI.
- **First use is slow:** a new village needs road distances from the public OSRM demo server (1 request / 2 s) and
  a new crop needs its first KMV download (~7 s).
- **Kannada mandi names** exist for the 12 pilot mandis; others show English names. The Kannada text needs a
  native-speaker review.
- **Field data is pending:** prices actually received, hamali, transit loss and grain storage losses
  (`field_pending` in `config/assumptions.yaml`). Interview templates are in `field/`.
- **The tomato short-term forecast** has a sealed 2026 test (Dec 2025 – May 2026, D50) that has not been opened.
- Chronos-2 and TimesFM saw data up to 2025 in pretraining, so only the lockbox column is clean for them.

---

## Set up on a new PC (Windows)

Install Git, Python **3.11** (not 3.14), Node.js 20+ and Google Chrome.

```powershell
git clone https://github.com/kammarohan55-crypto/tech4bharat.git
cd tech4bharat
py -3.11 -m venv backend/.venv
backend\.venv\Scripts\python -m pip install -e "backend[dev]"
npm --prefix frontend install
copy .env.example .env      # then fill in your own keys
```

**Keys (`.env`; never commit it or paste it anywhere):**

| Key | Needed for | Where |
|---|---|---|
| `DATA_GOV_IN_API_KEY` | live mandi prices | data.gov.in → My Account → Generate API key (free) |
| `GEMINI_API_KEY`, `LLM_MODEL` | voice and typed understanding, photo check | Google AI Studio |
| `SARVAM_API_KEY` | Kannada speech to text and read-aloud | sarvam.ai |
| `CEDA_API_KEY` | only for rebuilding Store arrivals data | api.ceda.ashoka.edu.in |
| `HTTP_USER_AGENT` | every outgoing request | a generic name such as `maaru-mitra-dev`, never a personal email |

**Data (`data/`, git-ignored).** The full local folder is about 7.3 GB, but the app needs only a few files,
shared privately by the team. After copying, run `backend\.venv\Scripts\python -m maaru.cli data manifest-verify`
(checks every file against its SHA-256).

| Path | Size | Needed for | Without it |
|---|---|---|---|
| `data/raw/osm/2026-11-07/` | small | village search, route map, bus stand | "where to sell" cannot find villages |
| `data/raw/models/mobilenetv2-12.onnx` | 14 MB | tomato ripeness stage | tomato stage missing |
| `data/interim/distances.parquet` | tiny | cached road distances | rebuilt on use (slower) |
| `data/processed/` | 71 MB | rebuilding Store forecasts | rebuild with `hold build` (hours) |
| `data/raw/models/chronos-2`, `timesfm-2.5` | 1.3 GB | weekly forecast refresh only | the published forecast is already in `reports/storage/` |
| `data/raw/kmv/`, `s3b/`, `manual/` | ~2.5 GB | rebuilding history only | `hold kmv`, `data fetch-historical`; S1 zips need a portal sign-in |
| `F17-weekly-data-2026-12-04.zip`, extracted at the project root | small | Store market evidence for the 4 Dec release | `/storage/market` returns 404 |

Live prices need no files: your data.gov.in key fetches them when the server starts.

## Run it in production

```powershell
npm --prefix frontend run build
backend\.venv\Scripts\python -m maaru.cli api serve --prod --host 0.0.0.0 --port 8080   # PWA at /, API at /api
```

For development: `python -m maaru.cli api serve --reload` (API on :8000) and `npm --prefix frontend run dev`
(http://localhost:5173, proxies `/api`).

One server: security headers (CSP, no framing), per-client limits on speech, LLM and photo endpoints, hourly
live-price refresh, add-to-home-screen manifest. `MAARU_AUTO_REFRESH=0` stops the refresh and `MAARU_KMV_LIVE=0`
switches KMV off. The production server allows 30 "where to sell" requests per minute per IP.

The server reads six optional credential slots from [.env.example](../.env.example): three Gemini projects and
three Sarvam accounts. One key works on its own. Each provider rotates across the configured accounts; an
account-specific rejection can use another account, and a service outage pauses calls to that service. Prices
and published storage advice stay available while the AI services recover.

**Windows hosting:** after building the frontend, run this in PowerShell from the project directory to serve
at `http://127.0.0.1:8080` while signed in (release port 8080 first). The launcher restarts the web worker after an
exit; a sign-in trigger and a one-minute task trigger keep one launcher running.

```powershell
.\backend\scripts\install-web-task.ps1
Start-ScheduledTask -TaskName 'Maaru-Mitra F17 website'
```

To stop hosting, disable the task and stop it with `Stop-ScheduledTask`. Smart App Control can block newer,
little-used native DLLs; `backend/pyproject.toml` pins releases that load (D63).

## Test everything

| Command | What | Expected (16 Dec 2026) |
|---|---|---|
| `backend\.venv\Scripts\python -m pytest -q backend/tests` | backend unit and API tests (no network) | 384 passed |
| `backend\.venv\Scripts\python -m ruff check backend` | lint | all checks passed |
| `npm --prefix frontend test` | frontend unit tests | 6 passed |
| `npm --prefix frontend run build` | type-check and build | built |
| `$env:PLAYWRIGHT_CHANNEL="chrome"; npm --prefix frontend run e2e` | every tab in Kannada and English at 360 px, layout and axe checks, 768/1440 px, failure modes | 20 passed, 1 skipped (live AI; `$env:MAARU_E2E_LIVE="1"`) with the 4 Dec data archive |
| `backend/scripts/qa/*.py` | robustness sweep, non-finite inputs, providers down, load test, live AI check, 2026 forecast check | see `backend/scripts/qa/README.md` |

The browser suite reads live data, so it needs internet, a `.env` and the data above. It starts the API itself
if nothing is on port 8080.

## Weekly Store refresh

Use Python 3.11 and the CPU build of PyTorch:

```powershell
uv pip install --python backend/.venv/Scripts/python.exe --torch-backend cpu -e "backend[f17,dev]"
backend\.venv\Scripts\python.exe backend/scripts/f17/restore_v6.py
backend\.venv\Scripts\python.exe -m maaru.cli hold refresh
```

Restoration runs once against the original data snapshot. It replays the admitted LightGBM, ETS, Chronos-2 and
TimesFM models, compares scores and ensemble weights with the committed tables, then installs both prediction
Parquets under `reports/storage/20261127T075747Z_model_V6/`.

Run `hold refresh` once per week (Karnataka time). It reads the public KMV reports for the previous and current
months, keeps each dated raw report in the manifest, and archives each issue's forecasts, publication time and
source hashes in `reports/storage/`. The weekly index is `reports/storage/live/YYYY-MM-DD.txt`. A failed run
leaves the last published issue available; repeating a successful week returns its existing status. Reviewed KMV
revisions are listed in `config/kmv_weekly_revisions.yaml`.

Other Store commands (`python -m maaru.cli hold …`): `build` (KMV daily → weekly index), `kmv` (polite backfill),
`ceda` (arrivals; needs `CEDA_API_KEY`), `baselines`, `release --model-run <run>`. The lockbox has been opened once
and refuses a second opening.

## Rebuild everything

```powershell
python -m maaru.cli config validate          # assumptions: every number sourced or labelled
python -m maaru.cli data fetch-historical    # verified S3b history (needs DATA_GOV_IN_API_KEY)
python -m maaru.cli data build               # clean + validate + coverage reports
python -m maaru.cli geo build                # villages, mandis, road distances
python -m maaru.cli backtest baselines       # status quo vs price board vs hindsight
python -m maaru.cli forecast run             # walk-forward forecaster + shuffle test
python -m maaru.cli forecast glut            # calibrated glut warning
python -m maaru.cli backtest mm              # Maaru-Mitra headline
python -m maaru.cli quality evaluate         # photo ripeness on Laboro Tomato
python -m maaru.cli schemes check-links      # re-check every official scheme link
```

S1 (arrivals) is a sign-in download from India Data Portal: place the zips in `data/raw/manual/idp/<date>/` and
register them with `python -m maaru.cli data manifest-add <file> --source S1 --url <page> --by human`.

## Debugging

- **Reproduce in the browser at 360 px first.** Most bugs farmers hit were visual or failure-mode bugs. Add a
  Playwright test that fails, then fix; `frontend/e2e/layout.ts` finds overlapping or cut-off text.
- **Failure modes:** route `**/api/**` to 503 in Playwright and check the farmer sees a plain message. Each screen
  is wrapped in `ScreenGuard`.
- **API inputs:** every request body inherits `ApiIn` (finite numbers only). Run `backend/scripts/qa/api_sweep.py`
  after adding an endpoint; any HTTP 500 is a bug.
- **Load:** `backend/scripts/qa/load_test.py` against port 8080.
- **Windows:** import `lightgbm` before pandas/pyarrow (D73); set `PYTHONIOENCODING=utf-8` to print Kannada;
  Indian government hosts can be slow over IPv6, so use `data/context.ipv4_client()`; never disable TLS checks.

## Data provenance

| Evidence used by the app | How to trace it |
| --- | --- |
| Daily mandi prices and arrivals | S3/S3b and S21 entries in `data/manifest.json`; dated weekly inputs in each release's `data_snapshot.json` under `reports/storage/` |
| Warehouse rent | [CWC circular, facilities and bag bands](../reports/data/f17_public_cost_evidence.md) |
| Central-pool stocks, district rice area and production | [Public sources, dates and reconciliation](../reports/data/public_context/README.md) |
| Simulated tomato decision outcomes | [Pinned development run](../reports/backtest/20261114T040531Z_tomato_mm/summary.md) |

Every raw file is in `data/manifest.json` with SHA-256; every design decision and its reason is in
[`DECISIONS.md`](DECISIONS.md); sources and how they were verified are in [`DATA_SOURCES.md`](DATA_SOURCES.md);
numbers not read from data live in `config/assumptions.yaml` with a source and status. Mocked: transport,
warehouse, KCC/pledge-loan drafts, e-NAM, UPI.

## What to build next

0. **Connect the approval-gated agent** to the Farmer screens and a café console, with visible MOCK badges and an
   approval step before any money or data action.
1. **MSP-or-mandi check** (ragi, jowar, tur, groundnut, paddy): eligible quantity under the caps, extra trip,
   payment wait.
2. **Online-auction checklist** next to Offer Check: free assaying, the right to reject a bid, next-day payment.
3. **Credit panel:** trader advance as a yearly cost next to the 0% cooperative crop loan, KCC, APMC pledge loan
   and e-NWR rates; re-run the Store rules with the pledge loan before claiming storing pays.
4. Pooled trips and lots in the café console (labelled simulation until a real FPO pilot).
5. Arrival-surge warning (tomato, onion) that always offers somewhere else to sell.

Ranked reasoning and sources: [Karnataka farmer income interventions](../reports/Karnataka%20farmer%20income%20interventions.md).

## Working in this repo

- Never commit `.env`, keys, or anything from `data/` except `data/manifest.json`.
- Work on a branch made from `main`; run [Test everything](#test-everything) before every commit.
- Every new number needs a source (`config/assumptions.yaml` with URL and status) or a report file.
- Record a design change as a new row in [`DECISIONS.md`](DECISIONS.md) and add a dated entry to
  [`PROGRESS.md`](PROGRESS.md).
- A visible change is done only after it is checked in the browser at 360 px in Kannada and English.
