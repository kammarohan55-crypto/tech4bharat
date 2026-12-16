# Maaru-Mitra (ಮಾರು ಮಿತ್ರ) — "selling friend"

> **Judges, start here:** [presentation (PDF, 13 slides)](reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pdf) ·
> [three-minute demo video](reports/submission/maaru-mitra-demo.mp4) ·
> [Android pilot APK](mobile/distribution/maaru-mitra-pilot.apk) ([install notes](flutter.md)) ·
> [submission answers with a source for every number](reports/submission/form-answers.md)
>
> **Continuing this project?** Start with [`HANDOFF.md`](HANDOFF.md): status, setup, tests and next steps. All work is on `main`.

A Kannada, voice-first agent that helps small Karnataka farmers decide **where and when to sell** (52 crops in
"where to sell", a 1–6 month outlook for 22 storable crops) from **real mandi data**, and then **acts**, with the
farmer's approval at every step that involves money or personal data. Tech4Bharat 2026 · Theme 6 ·
**PS 6.1 "Farmers sell at the wrong time, place and price"** · Agentic AI.

> Everything shown is real data or clearly labelled. Bookings, loans and listings are **MOCK** (no partner
> sandbox exists); every mock returns `mock: true` and is badged in the app.

## What we measured (real data, honest)

The Store tab publishes weekly Karnataka price outlooks. The 28 November pilot includes 22 crops and 112
research-only sale windows. The Farmer and Store tabs can open a consent-based storage case. The first window
closes on 24 January 2027. See the [weekly score record](reports/storage/live/2026-11-23.scores.json)
and the [handoff and verification log](work.md).

Open Store to inspect an exact mandi and variety, compare published warehouse rents, or find agriculture and warehouse contacts.
The [three-minute demo](reports/submission/maaru-mitra-demo.mp4) follows a farmer and café operator through the app.
The [submission deck](reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pdf) ([editable PowerPoint](reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pptx))
summarises the problem, the live prototype, the measured results and the business model.

Walk-forward backtest, tomato, 60 seeded villages around Kolar/Chikkaballapur, **2023-01-01 → 2025-07-01** (actual decision
dates in the development period; the lockbox Dec 2025 – May 2026 is untouched). Source: `reports/backtest/<LATEST_MM>/summary.md`.

| Transport cost (× 2015-16 rates) | Maaru-Mitra vs selling at home (mean ₹/quintal, 95% CI) | Bad outcomes (worse by > ₹50/q): price board → Maaru-Mitra | Maaru-Mitra vs price board | Failed trips: Maaru-Mitra / price board |
|---|---|---|---|---|
| ×1 | +152 [118, 192] | 25.6% → 2.6% | +4 [-16, 24] | 681 / 8,365 |
| ×1.5 | +135 [103, 174] | 24.9% → 2.4% | +46 [24, 67] | 568 / 7,802 |
| ×2 | +121 [91, 157] | 22.7% → 2.1% | +79 [56, 102] | 461 / 7,177 |

**Claim the data supports:** price information alone does not help the typical farmer (median gain ₹0, 1 in 4
decisions lose money). Maaru-Mitra keeps the same upside with a fraction of the risk, and earns more than a
price-board app when transport is costly. Median gain is ₹0 because on most days the home mandi *is* best — and
Maaru-Mitra says so. **Limitations:** modal prices (not prices received), before hamali and transit loss, 2015-16
transport rates, commission assumed equal, tomato only for ₹ results. Field data (`field/`) will calibrate these. Reproducibility: the pinned environment is the reference; moving pandas 3.1 → 2.2 changed the ×1 gain by +2 ₹/q (D63).

Forecaster (P10/P50/P90, LightGBM, walk-forward, leakage tests incl. a shuffle test): beats "tomorrow = today" at
2 and 3 days (MAE 264 vs 272, 306 vs 321) but **not at 1 day** (207 vs 203); the 80% interval covers 74–80% of outcomes.
The forecaster was improved (v1→v3) while looking at development-period results, so they are optimistic; the
untouched lockbox is the clean test. Glut warning: AUC 0.67; after calibration its Brier score (0.134) equals the
base rate, so it is **not shown to farmers yet**.

## Store or sell (F17): research stage, measured honestly

For 18–22 storable Karnataka crops (paddy, ragi, maize, tur, copra, arecanut, onion…) the Store tab shows a weekly
**price outlook 1–6 months ahead**: the middle estimate and the usual P10–P90 range of a Karnataka market index.
It also shows:
- **how accurate past forecasts were**;
- a short Kannada/English **"why"** written by Gemini, where every number is checked against code output and the
  text is labelled as AI-written;
- a **store-or-sell calculator** that takes the farmer's own costs in their own units.

Rules were **pre-registered before every result** (`docs/F17_PROTOCOL.md` v1 → v3), and nothing was tuned after
seeing a score.

**Data (protocol v3):** the price index comes from Krishi Marata Vahini, Karnataka's APMC portal. It is
2.4 M daily market rows from 2002 to 26 Nov 2026, and matches data.gov.in on 617,959 market-days (96% within 2%).
Each week is an arrivals-weighted median across markets and varieties, built point-in-time. Recent weeks have a
value 105/105 for 20 crops; the old data.gov.in index had 17–75.

**Models:**
- LightGBM (price, season, MSP);
- AutoETS;
- Chronos-2 and TimesFM 2.5 (open, Apache-2.0, revision-pinned);
- an ensemble weighted by recent accuracy.

Walk-forward from 2015 with monthly retraining. The shuffle test collapses, so no leak was found.

| Pinball loss, first-Monday issues (lower is better) | Development 2015–Nov 2025 | **Lockbox Dec 2025–Nov 2026 (opened once)** |
|---|---|---|
| "Price stays the same" (B0) | 0.0474 | 0.0509 |
| Seasonal pattern (B1) | 0.0465 | 0.0454 |
| LightGBM (V1) | 0.0441 | **0.0431** |
| Chronos-2 / TimesFM 2.5 | 0.0441 / 0.0450 | 0.0452 / 0.0483 |
| **Ensemble (V6, frozen final)** | **0.0431** (9% better than B0) | 0.0453 (11% better than B0, level with B1) |

**Typical error of the final model on the lockbox:** 8.4% at 1 month, 13.0% at 3 months, 16.2% at 6 months. Its
range held the real price 74–80% of the time.

**2026 check** ([assessment](reports/assessment/20261202_assessment.md), 22 crops, model frozen with data to
30 Nov 2025): at 3 months the typical error was 12.1% against 14.1% for "price stays the same" (154 forecasts),
the model was closer in 69% of them, it got the direction right on 78% of moves of 5% or more, and its range held
the real price 7.5 times in 10. It missed sharp 2026 jumps, so the app calls the outlook a guide.

**Decision gates** (each crop's own sourced storage limits and losses, e.g. onion 14.3%/month and stored only from
the April–July harvest):

| Rule | Development result | Lockbox result |
|---|---|---|
| "Store only if even the bad case pays" | 0 of 22 crops pass | 0 holds |
| Seasonal rule | Positive on average for potato (+5.8%), dry chillies (+7.4%) and onion (+2.0%), but 33–41% of holds lost money (limit 20%) | Positive for 16/22 crops: dry chillies +37%, onion +8% (one year, few holds) |

**So no crop is enabled: the app shows outlooks and history but makes no store or sell call.** Prices often do rise
later. But a 1–6 month forecast is still too uncertain for the cautious rule, and the seasonal rule loses money too
often to recommend to a farmer who cannot afford a bad year.

**Limitations:**
- state index, not each farmer's mandi (the forecast change is applied to the farmer's own price);
- grain storage losses are still `field_pending` (field data needed);
- the reservoir map is a desk check;
- Chronos-2 and TimesFM saw data up to 2025 in pretraining, so only the lockbox column is clean for them.

Runs: `reports/storage/ledger_v3.csv`, `20261127T075747Z_model_V6/`, `20261127T111722Z_lockbox/`. Decisions D79–D81.

## Tomato photo check (validated, new)

A close photo of one tomato gives its ripeness and **how many days until it is fully red at the village's
forecast temperature**, which tells the farmer whether waiting for a better price day is safe.

| Method (Laboro Tomato test split, 1,996 hand-labelled tomatoes, scored once) | Accuracy | Macro-F1 |
|---|---|---|
| Always "green" (majority class) | 65.9% | — |
| OpenCV colour vs USDA 7 CFR §51.1860 stages (tuned on train) | 82.7% | 0.68 |
| Pretrained MobileNetV2 + trained head | 88.4% | 0.82 |
| **The app's own code path** (network band + colour stage + disagreement guard) | **89.8%** on the 98% it answers | 0.84 |

Days to full red come from measured ripening times at 12–30 °C (Sun et al. 2022, *Sci Rep*, 3 cultivars,
range shown) and the Open-Meteo 3-day forecast. **Limits:** greenhouse Japanese data, one tomato per photo,
time to red is not time to spoilage, Kolar hybrids may differ. The photo is never stored. Run `20261114T041156Z_ripeness`.

### Any-produce photo check (onion, potato, beans, brinjal and more): prebuilt model, no training

A ready-made vision model (Gemini) only fills a strict form of what is *visible* (produce, ripeness, rot, mould,
sprouting, greening, bruises, share affected); fixed rules in code turn that into advice (sort and sell now /
sell soon, don't store / good, can store). Consent first; the photo is re-encoded (no location data) and never
stored. Measured before use (run `20261114T041642Z_vision`):

| Check | Result |
|---|---|
| Tomato ripeness vs hand labels (20 per class) | Gemini **87%** on 55/60 answered · our MobileNet 80% on the same photos |
| Public photos (potato, onion, beans, brinjal, plus a painting, a logo and a microscope slide) | right advice **11/15**, right produce 13/15 |

Misses we report: a Van Gogh potato painting accepted as potatoes, dry onion skin read as cracks, one
"high demand" error from the provider, and one green-potato photo where our own rule (not the model) escalated
a large share of greening to "rot" — fixed after the run (D67), so the 11/15 is the pre-fix
score. 15 photos is a spot check, not a validation.

## What it does (app tabs)

| Tab | What |
|---|---|
| ರೈತರು / Farmer | Speak in Kannada (consent first → Sarvam STT → Gemini fills a strict JSON form → read-back by Sarvam TTS) · **Where to sell today** for 52 crops (tomato, onion, potato and beans plus a "More crops" list): quantity + village (voice can fill it) → today's real prices at nearby mandis from data.gov.in and Krishi Marata Vahini × quantity, minus one optional total cost, with a mini-truck estimate, the break-even trip cost and a call button per mandi · **Offer Check**: the trader's offer against the estimated mandi take-home, and the minimum price to ask · **One photo check for every crop** (Gemini names what it sees; tomato also gets the on-server ripeness stage and days to full red; keeping time only from sourced figures; measured accuracy shown) · **Call about storage**: official Horticulture Department offices by district |
| ಬೆಲೆಗಳು / Prices | Live prices from two official sources: data.gov.in (auto-refreshed hourly; 150 Karnataka mandis, 118 crops) and Krishi Marata Vahini, with a same-day same-variety comparison; road route + transport-cost range + nearest bus stand on a map |
| ಸಂಗ್ರಹ / Store | "Will the price go up?": a weekly 1–6 month outlook for 22 storable crops with the likely range, the MSP line, past accuracy and plain reasons · "Is storing worth it for me?" in four questions, with published warehouse rent and loan rates. Research only: no crop is enabled for a store call |
| ಸುದ್ದಿ / News | Farm Brief: the daily IMD Karnataka agromet bulletin, village weather and crop news, with Kannada read-aloud |
| ಯೋಜನೆಗಳು / Schemes | 17 verified official links (PM-KISAN, KCC, crop insurance, e-NAM, warehouse loans, scholarships, Karnataka services) |
| ಪುರಾವೆ / Evidence | The numbers above, read only from `reports/` |

The same six tabs run as a native Kannada-first Flutter app for Android: see [flutter.md](flutter.md) to install the
[pilot APK](mobile/distribution/maaru-mitra-pilot.apk).

## Architecture

```
data.gov.in (S3 live, S3b history) ─┐                        ┌─ LangGraph agent: consent → locate → decide → choose → act
India Data Portal S1 (arrivals) ────┼─ maaru.data (verified,  │     interrupt() gates · MOCK integrations · audit log
OpenStreetMap + OSRM (villages, ────┤   manifest + sha256) ──┤─ FastAPI ── React PWA (Kannada-first, 360 px)
 mandis, roads)                     │                        │
Sarvam (Kannada STT/TTS), Gemini ───┘  maaru.costs (F2) · maaru.forecast (F3/F4) · maaru.backtest (P3/P5)
 (slot extraction only)
```

Golden rules (enforced by tests and an auditor): real data only; no look-ahead; money math is deterministic (the
LLM only extracts slots and phrases); the farmer decides; mocks are labelled; privacy (no PII, consent first).

## Rebuild everything

```bash
py -3.11 -m venv backend/.venv && backend\.venv\Scripts\python -m pip install -e "backend[dev]"
python -m maaru.cli config validate          # assumptions: every number sourced or labelled
python -m maaru.cli data fetch-historical    # verified S3b history (needs DATA_GOV_IN_API_KEY)
python -m maaru.cli data build               # clean + validate + coverage reports
python -m maaru.cli geo build                # villages, mandis, road distances
python -m maaru.cli backtest baselines       # P3: status quo vs price board vs hindsight
python -m maaru.cli forecast run             # P4: walk-forward forecaster + shuffle test
python -m maaru.cli forecast glut            # P4: calibrated glut warning
python -m maaru.cli backtest mm              # P5: Maaru-Mitra headline
python -m maaru.cli quality evaluate         # F15: validate photo ripeness on Laboro Tomato
python -m pytest -q backend/tests            # backend tests
python -m maaru.cli api serve  &&  npm --prefix frontend run dev
```

S1 (arrivals) is a login-gated download from India Data Portal; place the zips in `data/raw/manual/idp/<date>/` and
register them with `python -m maaru.cli data manifest-add <file> --source S1 --url <page> --by human`.

## Run it in production

```bash
npm --prefix frontend run build
python -m maaru.cli api serve --prod --host 0.0.0.0 --port 8080   # PWA at /, API at /api
```

One server: security headers (CSP, no framing), per-client limits on speech/LLM/photo endpoints, hourly
live-price refresh, add-to-home-screen manifest. **Windows note:** Smart App Control blocks newer, little-used
native DLLs; `backend/pyproject.toml` pins widely used releases that load (D63).

The server reads six optional credential slots from [.env.example](.env.example), three Gemini
projects and three Sarvam accounts. Put their values in the private root `.env` and restart the
server. One key still works on its own. Each provider rotates across the configured accounts.
An account-specific rejection can use another account. A service outage pauses calls to the affected
service. Prices and published storage advice remain available while the AI services recover.
Gemini measures quota per project and Sarvam per account. [Gemini limits](https://ai.google.dev/gemini-api/docs/rate-limits) · [Sarvam limits](https://docs.sarvam.ai/api/getting-started/pricing)

On Windows, after building the frontend, run the following in PowerShell from the project directory
to serve at `http://127.0.0.1:8080` while signed in. Release port 8080 first if a manual server is using it.
The launcher restarts the web worker after an exit. A sign-in trigger and a one-minute
Windows task trigger keep one launcher running while the computer is awake and the user is signed in.

```powershell
.\backend\scripts\install-web-task.ps1
Start-ScheduledTask -TaskName 'Maaru-Mitra F17 website'
```

To stop hosting, disable the task and then stop it with `Stop-ScheduledTask`.

## Data provenance

| Evidence used by the app | How to trace it |
| --- | --- |
| Daily mandi prices and arrivals | S3/S3b and S21 entries in `data/manifest.json`, dated weekly inputs in the [F17 handoff](docs/AI_HANDOFF.md) |
| Warehouse rent | [CWC circular, facilities and bag bands](reports/data/f17_public_cost_evidence.md) |
| Central-pool stocks, district rice area and production | [Public sources, dates and reconciliation](reports/data/public_context/README.md) |
| Simulated tomato decision outcomes | [Pinned development run](reports/backtest/20261114T040531Z_tomato_mm/summary.md) |

Every raw file is in `data/manifest.json` with sha256; every decision and its reason is in `docs/DECISIONS.md`;
sources and how they were verified are in `docs/DATA_SOURCES.md`; numbers not read from data live in
`config/assumptions.yaml` with a source and status. Mocked: transport, warehouse, KCC/pledge-loan drafts, e-NAM, UPI.
