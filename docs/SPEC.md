# Maaru-Mitra: product spec

Version 1.0 · 7 Nov 2026 · PS 6.1 (Theme 6, Agentic AI), Tech4Bharat 2026

## 1. Problem (sourced)

Official statement (PS 6.1): farmers "sell at local mandi rates without knowing better nearby prices, losing ₹5,000–20,000 per cycle". Most sell "to the local commission agent or trader, often the same person who advanced inputs on credit, at whatever price is quoted that day". These loss figures are the organisers'. We will re-measure them with our backtest and field interviews.

Evidence we can cite:

| Fact | Source |
|---|---|
| Farmers get about 33% of the consumer rupee for tomato, 36% for onion, 37% for potato (RBI study, 2024) | [Drishti summary of RBI](https://www.drishtiias.com/daily-updates/daily-news-analysis/middlemen-gain-as-farmers-earn-less-in-agri-produce-rbi/print_manually) |
| In a Kolar glut, tomato fetched ₹80–200 per 15-kg box against about ₹350 per box needed to make a profit | [Deccan Herald](https://deccanherald.com/india/karnataka/tomato-glut-sours-farmers-fortunes-in-karnatakas-kolar-4090868) |
| Kolar APMC study (data 2015-16, n = 80 farmers): commission agents arrange transport for 65% of farmers; 43.2% of farmers take credit from commission agents; that credit's implied cost is over 8% a month; payment reaches farmers about 5 days late | [UAS Bangalore, Mysore J. Agric. Sci. 2019](https://www.uasbangalore.edu.in/images/2019-4th-Issue/13.pdf) |
| When a daily SMS price service was cut for 12 days, the spread in the same crop's price across markets widened by more than 5% (170 crops, 13 states) | [London Business School](https://www.london.edu/think/diie-helping-indias-agricultural-markets) |
| The same price service cut geographic price dispersion by about 12% | [Penn State](https://pure.psu.edu/en/publications/is-it-enough-evidence-from-a-natural-experiment-in-indias-agricul/) |

**Design implication.** Gaps between mandis are real, but price information alone narrows them only a little, and debt ties farmers to one trader. So Maaru-Mitra must (a) compare **net** realisation after costs, (b) forecast with uncertainty, and (c) **act** on transport, storage and the trader's credit.

## 2. Users and channels

| User | Need | Channel |
|---|---|---|
| Small or marginal farmer (primary) | "Where and when should I sell these 50 crates, and what will I actually take home?" | Kannada voice note (PWA or WhatsApp-style flow), IVR fallback, text |
| JanAI Café "sell advisor" (operator) | Run the agent for farmers without a smartphone, approve on their behalf with recorded consent, handle cash and disputes | Café console (web) |
| FPO manager (secondary) | Cluster view: where members are sending produce, glut warnings | Café console, FPO view |
| Judge or investor | Evidence that it works | Evidence page (backtest results, field data) |

## 3. MVP scope

- **Geography:** Karnataka. Tomato cluster: Kolar, Chikkaballapur, Bengaluru Rural/Urban and Tumakuru districts. Onion mandis: the top Karnataka onion markets by arrivals, **discovered from the data** (don't assume names).
- **Crops:**
  - **Tomato.** Perishable, so the main decision is **which mandi**, today or tomorrow.
  - **Onion.** Storable, so the decision is **which mandi and when**: sell now, or hold 7, 14 or 30 days.
  - Add a third crop only after both work end to end.
- **Real data:** historical daily prices and arrivals (backtest + training), live daily prices (demo), road distances, weather (optional feature), and cost parameters in `config/assumptions.yaml`.
- **Mocked and labelled:** transport booking, warehouse slot booking, e-NWR pledge-loan application, e-NAM/ONDC listing, UPI. None of these has an open sandbox we can rely on.

## 4. Features

### F1 · Real data pipeline
Fetch, store untouched, record in the manifest, clean, validate and serve historical and live mandi data. See `docs/DATA_SOURCES.md`.

### F2 · Net-price cost model
For a farmer at village *v*, crop *c*, quantity *q* crates, mandi *m* and sell day *d* (harvest day *D*):

```
gross_per_quintal(m,d)   = modal_price(m,d)                  # ₹/quintal, from data or forecast
crates_per_quintal       = 100 / crate_kg                     # assumptions.yaml
commission(m,d)          = commission_pct × gross             # assumptions (field_pending → sensitivity grid)
transport_per_crate(v,m) = band_rate(road_km(v,m)) × transport_multiplier
handling_per_crate       = crate_hire + hamali                # assumptions
storage(d−D)             = storage_rate_per_quintal_month × months(d−D)      # storable crops only
storage_loss(d−D)        = loss_pct_per_month × months(d−D) × gross
interest(d−D)            = advance_outstanding × monthly_rate × months(d−D)  # debt-aware, per quintal share

net_per_quintal(v,m,d) = gross − commission
                         − crates_per_quintal × (transport_per_crate + handling_per_crate)
                         − storage − storage_loss − interest
```

- Every parameter comes from `config/assumptions.yaml`. Nulls are **never** replaced silently. The backtest runs a sensitivity grid over them instead (see the protocol).
- Show the farmer both ₹/quintal and **₹/crate**, because farmers think in crates.

### F3 · Quantile price forecaster
- Predict P10/P50/P90 modal price for each (mandi, crop) at horizons of 1–3 days for tomato and up to 30 days for onion.
- Model: LightGBM quantile regression per crop, retrained walk-forward.
- Features use only data from D−1 or earlier:
  - lagged prices and returns at each mandi;
  - arrivals and their growth at each mandi and across the cluster;
  - spreads between mandis;
  - day of week, month and festival flags (from a sourced calendar);
  - optional lagged rainfall from Open-Meteo.
- Must beat persistence ("tomorrow = today") and seasonal-naive baselines out of sample.
- The 80% interval must contain the realised price 80% of the time, within ±5 percentage points.

### F4 · Glut early warning
- Classifier for P(modal price falls ≥30% within 7 days) at each mandi. The 30% threshold is a design choice and is configurable.
- Main signal: arrival surges (own mandi plus cluster).
- Evaluate with AUC and Brier score out of sample.
- Output a level for the farmer (low / medium / high) and for the FPO view.

### F5 · Decision engine
- **Options:** every mandi within `max_km` that reports reliably (traded on ≥80% of the same weekday over the last 8 weeks), crossed with every allowed sell day for the crop.
- **Score** each option using the forecast quantiles pushed through F2: net P10, P50 and P90.
- **Risk rule.** Recommend the option with the highest net P50, subject to:
  `net P10(option) ≥ net P50(sell at home mandi today) − risk_tolerance`.
  `risk_tolerance` is a parameter.
- **Output:** the top 3 options, the "sell at home today" reference, ₹ difference per crate and per trip, and a plain-language uncertainty statement ("7 out of 10 times, Chintamani pays at least ₹X more per crate than Kolar"). The statement is generated from the numbers by template; the LLM only translates and smooths the wording.

### F6 · Debt-aware selling, storage and pledge loan
- Intake captures: owes the trader (yes/no), amount band, whether the trader expects the produce.
- If the farmer is tied to a commission agent:
  - show what selling elsewhere would earn;
  - show the cost of clearing the advance with a pledge loan against stored produce (storable crops), using `assumptions.pledge_loan.*`;
  - let the farmer choose.
- For storable crops: compare selling now vs holding (storage cost, loss, interest) and draft a warehouse booking and e-NWR pledge-loan request (MOCK, approval gate).

### F7 · Agent workflow (LangGraph)
See §5. Case memory per farmer: past decisions, the prices they actually received, preferred mandis, trader tie, consent record.

### F8 · Voice + farmer PWA + café console
- Kannada STT → slot extraction (strict JSON schema with validation) → read-back confirmation in Kannada TTS.
- The PWA works on low-end Android at 360 px, queues audio offline and syncs later.
- Café console: case list, assisted booking, approvals on the farmer's behalf with recorded consent, MOCK badges, cluster map.

### F9 · Evidence page
Shows the latest backtest headline with confidence intervals, per-season breakdown, sensitivity table, forecast calibration plot, glut AUC, field-interview "real gap" table, and data provenance (sources, date ranges, row counts). Reads only from `reports/`.

### F10 · (Stretch) Cluster allocation to avoid self-made gluts
- If every nearby farmer is sent to the same mandi, its price falls.
- Estimate each mandi's price response to arrivals from real data (log price on log arrivals with controls, training window only).
- Allocate the cluster's farmers across mandis and days to maximise total net realisation under that response.
- Evaluate in simulation and label the result **model-based simulation**.

## 5. Agent workflow

| # | Node | What happens | Gate / recovery |
|---|---|---|---|
| 1 | `intake` | Voice or text → STT → LLM slot extraction: crop, quantity + unit, harvest date, village, trader tie and advance band, storage access. Units are normalised (crates/boxes/bags/quintals/kg) | Read back in Kannada; if confidence is low, re-ask or hand off to the café operator |
| 2 | `consent` | Spoken or clicked consent: purpose, what is stored, who sees it | **Gate: personal data**. Nothing is stored before consent |
| 3 | `locate` | Village matched to OSM coordinates (transliteration-tolerant), nearest reporting mandis, cached road distances | If ambiguous, offer the top 3 matches and ask |
| 4 | `fetch` | Latest real prices (live API) plus the model inputs | If the live API fails, use the last cached real data and say so ("prices as of <date>") |
| 5 | `forecast` | F3 quantiles + F4 glut risk | Model missing for a mandi → exclude it, never impute |
| 6 | `decide` | F5 options + F6 debt and storage logic | — |
| 7 | `explain` | Kannada explanation from templated numbers, voice + screen | — |
| 8 | `choose` | Farmer picks an option or "decide later" | **Gate: farmer decides** (`interrupt`) |
| 9 | `act` | As chosen: book transport (MOCK), reserve warehouse slot (MOCK), draft pledge loan (MOCK), list on e-NAM (MOCK) | **Gate: money** for each booking or loan; **gate: data sharing** before a listing exposes farmer details |
| 10 | `monitor` | Watch prices against the farmer's target; detect mandi holidays or missing reports, transport cancellations (mock events) | Re-plan and notify; never auto-sell |
| 11 | `settle` | Ask the farmer what price they **actually** received and the costs paid | Stored as **real outcome data** for evaluation |
| 12 | `learn` | Update the farmer's case memory and the outcome log; the evidence page counts real outcomes | Audit log of every action and approval |

Every node logs inputs and outputs (without PII) to an audit table. Integration calls go through an interface with real and mock implementations; the mock returns `mock: true`.

## 6. Core data tables (DuckDB)

- `prices_daily(date, state, district, market, market_code, commodity, variety, grade, min_price, max_price, modal_price, source, source_file_sha256)`. Prices are ₹/quintal.
- `arrivals_daily(date, market, market_code, commodity, arrivals_tonnes, source, source_file_sha256)`
- `mandis(market_code, market, district, lat, lon, coord_source, reporting_rate_tomato, reporting_rate_onion)`
- `villages(village_id, name, name_kn, district, lat, lon, source)`. Source is OSM or Census.
- `distances(origin_id, mandi_code, road_km, duration_min, source, fetched_at)`
- `forecasts(run_id, as_of_date, market_code, commodity, horizon_days, p10, p50, p90)`
- `decisions` and `outcomes`, for both the backtest and live use (with a `mode` column).
- `cases`, `consents`, `audit_log` (agent).

## 7. API (FastAPI, first cut)

- `POST /intake` (audio or text) → slots + read-back text/audio
- `POST /cases/{id}/consent`
- `GET /cases/{id}/options` → ranked options with net quantiles and explanation
- `POST /cases/{id}/approve` (gate payload) → resumes the graph
- `GET /prices/live?commodity=&district=`
- `GET /evidence/summary` → reads `reports/`
- `GET /health` → data freshness, model versions, mock flags

## 8. Screens

1. Farmer home (mic button, recent case)
2. Read-back confirm
3. Options: 3 cards with net ₹/crate, uncertainty bar and map; "sell at home today" reference
4. Approval sheet with MOCK badge
5. Tracking and alerts
6. "What did you get?" settle screen
7. Café console: queue, case view, approvals, cluster map, glut warnings
8. Evidence page

## 9. What we will demo (3 minutes)

1. A 15-second field clip: a farmer explains how he sells today (with consent).
2. A Kannada voice note → read-back → options with net ₹/crate and uncertainty, on a **real historical day** taken from the data (for example a glut day).
3. **Replay:** what the agent recommended that day versus what actually happened (real prices).
4. The farmer approves → transport + storage + pledge-loan draft (MOCK badges visible) → a simulated transport cancellation → re-plan.
5. Evidence slide: backtest headline with CI against the status quo and against a "price-board" baseline, plus the sensitivity range, forecast calibration and field-interview gap table.
6. Business model and jobs: café sell advisor, success fee, lender and warehouse referral.

## 10. Non-goals for the hackathon

- No real payments, bookings or loan submissions (they are mocked and labelled).
- No crop-disease detection, no marketplace that holds inventory, no farmer-to-consumer delivery.
- No claims of real-world income gains beyond what the backtest and field data show.
