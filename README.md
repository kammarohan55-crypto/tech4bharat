# Maaru-Mitra (ಮಾರು ಮಿತ್ರ) — "selling friend"

A Kannada, voice-first agent that helps small Karnataka farmers decide **where and when to sell** (tomato, onion,
potato, beans) from **real mandi data**, and then **acts** — with the farmer's approval at every step that involves
money or personal data. Tech4Bharat 2026 · Theme 6 · **PS 6.1 "Farmers sell at the wrong time, place and price"** ·
Agentic AI.

> Everything shown is real data or clearly labelled. Bookings, loans and listings are **MOCK** (no partner
> sandbox exists); every mock returns `mock: true` and is badged in the app.

## What we measured (real data, honest)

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

## Store or sell (F17, branch `f17-hold-or-sell`): research stage, measured honestly

For 18 storable Karnataka crops (paddy, ragi, maize, tur, copra, arecanut, onion…) the app shows a weekly
**price outlook 1–6 months ahead** (middle estimate and usual P10–P90 range of a state median index), the
evidence behind it, and a **store-or-sell calculator** that takes the farmer's own costs in their own units
(quintal/kg/tonne/bag; per month/year/one-time). Rules were **pre-registered before any result**
(`docs/F17_PROTOCOL.md` v1 → v2.1, every change dated and justified), with a one-time lockbox for windows ending
from 1 Dec 2025.

Development ledger (walk-forward from 2015, monthly retrain, 54,870 scored forecasts; lower pinball loss is better;
a family is kept only if it improves the pooled score **and** at least half of the crops):

| Run | Adds | Pooled pinball | Decision |
|---|---|---|---|
| B0 / B1 | "price stays the same" / seasonal pattern | 0.04288 / 0.04409 | baselines |
| R1 | price + season | 0.04131 | base spec |
| R2 | + rainfall (ERA5, district-weighted) | 0.04140 | dropped (better in 48% of crops) |
| R3 | + reservoir water (NWDP, checked command map) | 0.04190 | dropped (17%) |
| **R4** | **+ MSP (CACP, conservative announcement dates)** | **0.04022** | **kept (70%)** → final spec |
| R5 | + mandi arrivals (CEDA, 2003 →) | 0.04025 | dropped (43%) |

Shuffle test: training on shuffled outcomes collapses to the baseline (MAE 0.1179 vs 0.1183): no leak found.

**Pre-registered gates on the final spec (`reports/storage/20261127T015737Z_model_R4/`):**

| Gate | Result |
|---|---|
| F1: middle estimate ≥ 5% better than the best baseline, with confidence | **9 / 117** crop × horizon slices (median gain −4.9% at 1 month, +2.2% at 4, +2.3% at 6) |
| F2: P10–P90 covers 75–85% of outcomes | 53 / 117 (median coverage 79–81%) |
| D1: "store only if even the bad case pays" beats selling now, at the central cost grid (5% commission, 1% loss/month, ₹10/q/month rent, 1%/month interest) | **0 / 22 crops** |

**So no slice is enabled: every crop is shown as research only, and the app makes no store or sell call.** Why:
prices do tend to be higher later (a perfect-foresight seller would have gained 0.4–10.9% per crop, 43.6% for
onion), but the bad-case range a farmer has to survive is wider than what storage costs leave, so the cautious
rule almost never says "store". One lead for the next version: the plain seasonal rule earned +10.9% on onion,
far above our model (+0.3%). Gates were **not** re-tuned after seeing these results.

**Limitations:** state index, not each farmer's mandi (the forecast change is applied to the farmer's own price);
sparse recent data for some crops (paddy has an index in 51 of the last 104 weeks; 5 crops have no recent index
and get no outlook); storage costs are a design grid until field data arrives; district weights for rain and water
come from 2021+ arrivals (geography only; vs 2002–2014 weights the rain signal correlates 0.96–0.999, cotton 0.88);
the reservoir map is a desk check, not yet signed off by an official. Development runs are stamped "DIRTY" only
because the background downloader was still registering files in `data/manifest.json`; their code is commit
`e1efe6b`. The lockbox (with the Chronos-2 challenger) has **not** been opened yet.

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
| ರೈತರು / Farmer | **Tomato photo check** (ripeness, days to full red, listen/share) · **any-produce photo check** · Consent first → speak in Kannada → Sarvam STT → Gemini fills a strict JSON form → template read-back spoken by Sarvam TTS |
| ಬೆಲೆಗಳು / Prices | Live prices (auto-refreshed hourly from data.gov.in) at 150 Karnataka mandis for 118 crops (data.gov.in), same-day same-variety comparison; road route + transport-cost range + nearest bus stand on a map |
| ಯೋಜನೆಗಳು / Schemes | 17 verified official links (PM-KISAN, KCC, crop insurance, e-NAM, warehouse loans, scholarships, Karnataka services) |
| ಕೆಫೆ / Café | Café advisor runs a case: consent → options (live price × road distance × cost model) → farmer decides → MOCK booking |
| ಪುರಾವೆ / Evidence | The numbers above, read only from `reports/` |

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

## Data provenance

Every raw file is in `data/manifest.json` with sha256; every decision and its reason is in `docs/DECISIONS.md`;
sources and how they were verified are in `docs/DATA_SOURCES.md`; numbers not read from data live in
`config/assumptions.yaml` with a source and status. Mocked: transport, warehouse, KCC/pledge-loan drafts, e-NAM, UPI.
