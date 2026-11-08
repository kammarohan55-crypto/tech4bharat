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
| ×1 | +150 [115, 189] | 25.6% → 2.9% | +2 [-18, 22] | 783 / 8,365 |
| ×1.5 | +133 [100, 171] | 24.9% → 2.7% | +43 [23, 64] | 663 / 7,802 |
| ×2 | +119 [88, 156] | 22.7% → 2.2% | +77 [55, 99] | 528 / 7,177 |

**Claim the data supports:** price information alone does not help the typical farmer (median gain ₹0, 1 in 4
decisions lose money). Maaru-Mitra keeps the same upside with a fraction of the risk, and earns more than a
price-board app when transport is costly. Median gain is ₹0 because on most days the home mandi *is* best — and
Maaru-Mitra says so. **Limitations:** modal prices (not prices received), before hamali and transit loss, 2015-16
transport rates, commission assumed equal, tomato only for ₹ results. Field data (`field/`) will calibrate these.

Forecaster (P10/P50/P90, LightGBM, walk-forward, leakage tests incl. a shuffle test): beats "tomorrow = today" at
2 and 3 days (MAE 264 vs 272, 307 vs 321) but **not at 1 day** (207 vs 203); the 80% interval covers 74–80% of outcomes.
The forecaster was improved (v1→v3) while looking at development-period results, so they are optimistic; the
untouched lockbox is the clean test. Glut warning: AUC 0.67; after calibration its Brier score (0.134) equals the
base rate, so it is **not shown to farmers yet**.

## What it does (app tabs)

| Tab | What |
|---|---|
| ರೈತರು / Farmer | Consent first → speak in Kannada → Sarvam STT → Gemini fills a strict JSON form → template read-back spoken by Sarvam TTS |
| ಬೆಲೆಗಳು / Prices | Live prices at 150 Karnataka mandis for 118 crops (data.gov.in), same-day same-variety comparison; road route + transport-cost range + nearest bus stand on a map |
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
python -m pytest -q backend/tests            # 100 tests
python -m maaru.cli api serve  &&  npm --prefix frontend run dev
```

S1 (arrivals) is a login-gated download from India Data Portal; place the zips in `data/raw/manual/idp/<date>/` and
register them with `python -m maaru.cli data manifest-add <file> --source S1 --url <page> --by human`.

## Data provenance

Every raw file is in `data/manifest.json` with sha256; every decision and its reason is in `docs/DECISIONS.md`;
sources and how they were verified are in `docs/DATA_SOURCES.md`; numbers not read from data live in
`config/assumptions.yaml` with a source and status. Mocked: transport, warehouse, KCC/pledge-loan drafts, e-NAM, UPI.
