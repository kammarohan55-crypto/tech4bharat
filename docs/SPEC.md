# Maaru-Mitra: product spec

Version 1.2 · 7 Nov 2026 · PS 6.1 (Theme 6, Agentic AI), Tech4Bharat 2026
Changes are logged in `docs/DECISIONS.md` (v1.1: D21–D28; v1.2: D38–D41, four crops and the live price board).

## 1. Problem (sourced)

Official statement (PS 6.1): farmers "sell at local mandi rates without knowing better nearby prices, losing ₹5,000–20,000 per cycle", and "20–30% post-harvest losses come from poor storage and timing". Most sell "to the local commission agent or trader, often the same person who advanced inputs on credit, at whatever price is quoted that day". These figures are the organisers'. We re-measure them with our backtest and field interviews.

Evidence we can cite:

| Fact | Source |
|---|---|
| Farmers get about 33% of the consumer rupee for tomato, 36% for onion, 37% for potato (RBI study, 2024) | [Drishti summary of RBI](https://www.drishtiias.com/daily-updates/daily-news-analysis/middlemen-gain-as-farmers-earn-less-in-agri-produce-rbi/print_manually) |
| In a Kolar glut, tomato fetched ₹80–200 per 15-kg box against about ₹350 per box needed to make a profit | [Deccan Herald](https://deccanherald.com/india/karnataka/tomato-glut-sours-farmers-fortunes-in-karnatakas-kolar-4090868) |
| Kolar APMC study (data 2015-16, n = 80 farmers): commission agents arrange transport for 65% of farmers; 43.2% of farmers take credit from commission agents; that credit's implied cost is over 8% a month; payment reaches farmers about 5 days late | [UAS Bangalore, Mysore J. Agric. Sci. 2019](https://www.uasbangalore.edu.in/images/2019-4th-Issue/13.pdf) |
| When a daily SMS price service was cut for 12 days, the spread in the same crop's price across markets widened by more than 5% (170 crops, 13 states) | [London Business School](https://www.london.edu/think/diie-helping-indias-agricultural-markets) |
| The same price service cut geographic price dispersion by about 12% | [Penn State](https://pure.psu.edu/en/publications/is-it-enough-evidence-from-a-natural-experiment-in-indias-agricul/) |

**Design implication.** Gaps between mandis are real, but price information alone narrows them only a little. The commission agent sells the farmer a **bundle**: credit, transport, a buyer and (slow) payment. A product that replaces only the price information loses to that bundle. So Maaru-Mitra must:
- (a) compare **net** realisation after costs and losses;
- (b) forecast with uncertainty, including gluts;
- (c) **act** on each part of the bundle: transport, storage, credit and payment timing.

## 1b. Problem → feature map (what we solve, and how we prove it)

| PS 6.1 says | Feature | How we prove it (real data only) |
|---|---|---|
| Sell at local rates without knowing better nearby prices | **F12 live mandi price board** (real prices today at every mandi) + F2 net price + F3 forecast + F5 decision | Backtest: MM vs B0 (status quo) **and vs B1 (price-board)**, ₹/quintal with CIs |
| Losing ₹5,000–20,000 per cycle | F9 evidence | Backtest per-quintal gain × field-reported quantity per cycle (labelled illustrative) |
| 20–30% post-harvest losses from poor storage and timing | F2 transit loss, F4 glut warning + **picking-time advice**, F6 hold-vs-sell (onion) | Backtest **glut-loss avoided** metric; field spoilage answers; break-even on transit loss |
| Urgent need for cash | F5 **cash-need constraint** + payment date on every option | Field: payment delay by mandi; shown on every option card |
| Sell to the trader who advanced inputs, at whatever price is quoted | F5 **fair-price check**; F6 debt logic with **KCC route** and pledge loan | Field: trader quote vs modal ("real gap"); cost-of-credit comparison from cited rates |
| Absorb spoilage when they can't move produce in time | Transport booking (MOCK), **solo vs pooled** transport costs, F11 trip pooling | Backtest under both transport scenarios using field quotes |
| Local price data is sparse | Reliability filters; `settle` outcome loop | Coverage report; received-vs-modal from settled cases |
| Perishability is hard to model | Tomato sell window 0–1 day, transit loss, glut warning | Forecast calibration (PICP), glut AUC/Brier |
| Coordinating many parties | Agent with gates; café console; F10 crowding-aware advice | Adoption sensitivity (labelled model-based simulation) |
| The farmer makes the call; every forecast states uncertainty | `interrupt()` gates; P10/P50/P90 everywhere | Tests: no action without an approval record |
| Small farmers need credit, insurance and support they often don't know about | **F13 schemes directory** (official links, verified) | Link-check report `reports/schemes/` |
| Following the money | F9 + pitch: who captures the gap today, what we replace, where our fee comes from | Field received-vs-modal; success fee charged only on measured uplift |

## 2. Users and channels

| User | Need | Channel |
|---|---|---|
| Small or marginal farmer (primary) | "Where and when should I sell these 50 crates, what will I actually take home, and when do I get paid?" | Kannada voice note (PWA or WhatsApp-style flow), IVR fallback, text |
| JanAI Café "sell advisor" (operator) | Run the agent for farmers without a smartphone, approve on their behalf with recorded consent, pool trips, handle cash and disputes | Café console (web) |
| FPO manager (secondary) | Cluster view: where members are sending produce, glut warnings, pooled trips | Café console, FPO view |
| Judge or investor | Evidence that it works | Evidence page (backtest results, field data) |

## 3. MVP scope

- **Geography:** Karnataka. Tomato cluster: Kolar, Chikkaballapur, Bengaluru Rural/Urban and Tumakuru districts. Onion mandis: the top Karnataka onion markets by arrivals, **discovered from the data** (don't assume names).
- **Crops:**
  - **Tomato.** Perishable, so the main decisions are **which mandi** (today or tomorrow) and **when to pick**.
  - **Onion.** Storable, so the decision is **which mandi and when**: sell now, or hold 7, 14 or 30 days. Onion's ₹ headline needs cited or field onion costs by 19 Nov. Otherwise onion ships as forecast-quality evidence only (BUILD_PLAN).
  - **Potato** (storable) and **Beans** (perishable), added in D38 from a real crop scan (`config/crops.yaml`). Same data rules; ₹ headline crop by crop as costs are sourced (D41).
  - The **live price board (F12) covers every commodity** the API reports for Karnataka (126 in the 7 Nov scan).
- **Real data:** historical daily prices (S3b) and arrivals (S1) for the backtest and training, live daily prices (S3) for the demo, road distances, weather (optional feature), and cost parameters in `config/assumptions.yaml`.
- **Mocked and labelled:** transport booking, warehouse slot booking, e-NWR pledge-loan application, KCC application draft, e-NAM/ONDC listing, UPI. None of these has an open sandbox we can rely on.
- **Tiers.** **T1** must ship by the 30 Nov submission. **T2** ships by the 21 Dec code freeze. Each feature below is tagged.

## 4. Features

### F1 · Real data pipeline (T1)
Fetch, store untouched, record in the manifest, clean, validate and serve historical and live mandi data. See `docs/DATA_SOURCES.md`.

### F2 · Net-price cost model (T1)
For a farmer at village *v*, crop *c*, quantity *q* crates, mandi *m* and sell day *d* (harvest day *D*):

```
gross_per_quintal(m,d)   = modal_price(m,d)                    # ₹/quintal, from data or forecast
crates_per_quintal       = 100 / crate_kg                       # assumptions.yaml
commission(m,d)          = commission_pct × gross               # field_pending → sensitivity grid
transit_loss(v,m)        = transit_loss_pct(band(road_km)) × gross   # field_pending → break-even (D21)
transport_per_crate(v,m) = pooled: band_rate(road_km) × transport_multiplier       # UAS bands (stale)
                           solo:   trip_charge(vehicle, road_km) / crates_in_trip   # field/transport_quotes.csv
handling_per_crate       = crate_hire + hamali                  # hamali field_pending (D15)
storage(d−D)             = storage_rate_per_quintal_month × months(d−D)      # storable crops only
storage_loss(d−D)        = loss_pct_per_month × months(d−D) × gross
interest(d−D)            = advance_outstanding × monthly_rate × months(d−D)  # agent only, not in the backtest headline

net_per_quintal(v,m,d) = gross − commission − transit_loss
                         − crates_per_quintal × (transport_per_crate + handling_per_crate)
                         − storage − storage_loss − interest

payment_date(m,d)       = d + payment_delay_days(m)             # shown and used as a constraint, never deducted
```

- Every parameter comes from `config/assumptions.yaml`. Nulls are **never** replaced silently. The backtest handles them with a sensitivity grid, a break-even analysis, or an explicit, labelled exclusion (see the protocol). The live app refuses to compute a value it can't source and says why.
- Show the farmer ₹/quintal, **₹/crate** (farmers think in crates) and the **payment date**.

### F3 · Quantile price forecaster (T1)
- Predict P10/P50/P90 modal price for each (mandi, crop) at horizons of 1–3 days for tomato and up to 30 days for onion.
- Model: LightGBM quantile regression per crop, retrained walk-forward.
- Features use only data from D−1 or earlier:
  - lagged prices and returns at each mandi;
  - arrivals and their growth at each mandi and across the cluster;
  - spreads between mandis;
  - day of week, month and festival flags (from official Karnataka holiday notifications, D20);
  - optional lagged rainfall from Open-Meteo.
- Must beat persistence ("tomorrow = today") and seasonal-naive baselines out of sample.
- The 80% interval must contain the realised price 80% of the time, within ±5 percentage points.

### F4 · Glut early warning + picking-time advice (T1; picking advice T1 as advice, T2 if backtested)
- Classifier for P(modal price falls ≥30% within 7 days) at each mandi. The threshold and horizon are design choices in `assumptions.yaml`.
- Main signal: arrival surges (own mandi plus cluster).
- Evaluate with AUC and Brier score out of sample.
- Output a level (low / medium / high) for the farmer and for the FPO view.
- **Picking-time advice (D22).** If glut risk at the farmer's reachable mandis is high within the horizon, and intake says the farmer can shift picking, suggest picking earlier or in batches. This is **advice with the glut probability shown**, never a rupee claim. It becomes a backtested policy only if field interviews give real picking flexibility (`picking.tomato_flex_days`).
- Live glut warnings need current arrivals. If no live arrivals source exists (D7), the warning runs only in historical replay and is labelled "replay".

### F5 · Decision engine (T1)
- **Options:** every mandi within `max_km` that reports reliably (traded on ≥80% of the same weekday over the last 8 weeks), crossed with every allowed sell day for the crop.
- **Score** each option using the forecast quantiles pushed through F2: net P10, P50 and P90.
- **Risk rule.** Recommend the option with the highest net P50, subject to:
  `net P10(option) ≥ net P50(sell at home mandi today) − risk_tolerance`.
  `risk_tolerance` is a parameter.
- **Cash-need constraint (D23).** If the farmer says they need cash by date X, options whose `payment_date` falls after X are shown as "pays too late for you" and are not recommended. Payment delays come from field data. Until then the card says "payment timing not yet known for this mandi".
- **Fair-price check (D24).** For the farmer's home mandi and crop: the latest real modal price and min–max range, with "prices as of <date>". If the farmer enters the trader's quote, show the difference per crate. This works even when the farmer can't change trader.
- **Output:**
  - the top 3 options and the "sell at home today" reference;
  - ₹ difference per crate and per trip, and the payment date;
  - a plain-language uncertainty statement ("7 out of 10 times, <mandi> pays at least ₹X more per crate than <home>").

  The statement comes from the numbers by template. The LLM only translates and smooths the wording.

### F6 · Debt-aware selling, credit, storage and pledge loan (T1 comparison, mocked actions)
- Intake captures: owes the trader (yes/no), amount band, whether the trader expects the produce.
- If the farmer is tied to a commission agent:
  - show what selling elsewhere would earn (F5);
  - show the **cost of the trader's credit** (`trader_credit.implied_monthly_cost_of_ca_credit`, a lower bound) vs a **KCC loan** (`credit.kcc_interest_annual_pct`, to be cited from the RBI circular) vs, for storable crops, a **pledge loan** (`pledge_loan.*`);
  - draft a KCC application or pledge-loan request (**MOCK**, approval gate). The café advisor helps with documents;
  - let the farmer choose. Never pressure them to leave the trader.
- For storable crops: compare selling now vs holding (storage cost, loss, interest) and draft a warehouse booking and e-NWR pledge-loan request (MOCK, approval gate).
- Debt amounts aren't observable in public data, so debt logic is **not** part of the backtest headline. It's shown in the agent, with every rate cited.

### F7 · Agent workflow (LangGraph) (T1)
See §5. Case memory per farmer: past decisions, the prices they actually received, preferred mandis, trader tie, consent record.

### F8 · Voice + farmer PWA + café console (T1)
- Kannada STT → slot extraction (strict JSON schema with validation) → read-back confirmation in Kannada TTS.
- The PWA works on low-end Android at 360 px, queues audio offline and syncs later.
- Café console: case list, assisted booking, approvals on the farmer's behalf with recorded consent, MOCK badges, cluster map.

### F9 · Evidence page (T1)
Reads only from `reports/`. Shows:
- the latest backtest headline with CIs, MM vs B0 and **vs B1**, the capture ratio, glut-loss avoided;
- per-season breakdown, sensitivity table and **break-even table**, adoption sensitivity (labelled simulation);
- forecast calibration plot and glut AUC;
- the field "real gap" table (received vs modal, received vs best alternative);
- data provenance (sources, date ranges, row counts).

### F12 · Live mandi price board (T1, built 7 Nov)
- Real prices at every Karnataka mandi for any crop: today's live snapshot (S3, labelled "still reporting") plus each mandi's latest daily report within `live_prices.lookback_days` (S3b, queried date by date).
- Every row shows its own date, source, modal ₹/quintal and ₹/kg (via `maaru.costs.units`) and the min–max range.
- The highest-vs-lowest summary compares only reports from the **same date** and says "before transport, commission and losses". It shows the gap in the market; F5 then turns it into money in hand.
- Refresh is rate-limited (`live_prices.min_refresh_minutes`); every response is saved raw and recorded in the manifest.

### F13 · Government schemes directory (T1, built 7 Nov)
- One page of **official** links (central + Karnataka): PM-KISAN, KCC, Agriculture Infrastructure Fund, crop insurance (PMFBY), e-NAM, warehouse receipts/pledge loans (WDRA), Soil Health Card, micro-irrigation, solar pumps, scholarships (NSP, Karnataka SSP), FRUITS, state agriculture/horticulture departments, Seva Sindhu, Bhoomi land records, and myScheme to find more.
- Plain-language summaries in Kannada and English, **no amounts or eligibility numbers** (they change; the official page decides).
- Every link checked (`schemes check-links`) and shown only if it passed; a clear safety notice (official sites only, never pay anyone or share an OTP; we never apply for the farmer).
- Café advisors use it to help farmers apply; the agent can point a tied farmer to KCC or a pledge loan (F6).

### F10 · Crowding-aware advice (T1: adoption sensitivity; T2: console spreading; stretch: full allocation)
- If every nearby farmer is sent to the same mandi, its price falls.
- Estimate each mandi's price response to arrivals from real data (log price on log arrivals with controls, training window only).
- **T1:** the backtest reports MM's gain at several adoption levels (D18), labelled **model-based simulation**.
- **T2:** when the café console has several cases for the same day, it spreads recommendations so the predicted price impact of our own volume stays under a design cap.
- **Stretch:** allocate the cluster's farmers across mandis and days to maximise total net realisation, evaluated in simulation and labelled.

### F11 · Trip pooling (T2)
- The café console groups cases going to the same mandi on the same day within a pooling radius (design parameter).
- Per-crate cost comes from real field quotes (vehicle charge ÷ crates pooled). The booking is MOCK, and each farmer approves their own share.
- Evaluate it as the solo-vs-pooled transport scenario in the backtest (D16).

## 5. Agent workflow

| # | Node | What happens | Gate / recovery |
|---|---|---|---|
| 1 | `intake` | Voice or text → STT → LLM slot extraction: crop, quantity + unit, harvest date, village, trader tie and advance band, trader's quoted price (optional), **need cash by** (optional), **can shift picking** (tomato, optional), storage access. Units are normalised (crates/boxes/bags/quintals/kg) | Read back in Kannada; if confidence is low, re-ask or hand off to the café operator |
| 2 | `consent` | Spoken or clicked consent: purpose, what is stored, who sees it | **Gate: personal data**. Nothing is stored before consent |
| 3 | `locate` | Village matched to OSM coordinates (transliteration-tolerant), nearest reporting mandis, cached road distances | If ambiguous, offer the top 3 matches and ask |
| 4 | `fetch` | Latest real prices (live API) plus the model inputs | If the live API fails, use the last cached real data and say so ("prices as of <date>") |
| 5 | `forecast` | F3 quantiles + F4 glut risk | Model missing for a mandi → exclude it, never impute |
| 6 | `decide` | F5 options (with cash-need constraint and fair-price check) + F6 debt, credit and storage logic + F4 picking advice | Any needed parameter null → say which number is missing instead of guessing |
| 7 | `explain` | Kannada explanation from templated numbers, voice + screen | — |
| 8 | `choose` | Farmer picks an option or "decide later" | **Gate: farmer decides** (`interrupt`) |
| 9 | `act` | As chosen: book transport (MOCK), join a pooled trip (MOCK, T2), reserve warehouse slot (MOCK), draft KCC or pledge loan (MOCK), list on e-NAM (MOCK) | **Gate: money** for each booking or loan; **gate: data sharing** before a listing or loan draft exposes farmer details |
| 10 | `monitor` | Watch prices against the farmer's target; detect mandi holidays or missing reports, transport cancellations (mock events) | Re-plan and notify; never auto-sell |
| 11 | `settle` | Ask the farmer what price they **actually** received, the costs paid and when they were paid | Stored as **real outcome data** for evaluation |
| 12 | `learn` | Update the farmer's case memory and the outcome log; the evidence page counts real outcomes | Audit log of every action and approval |

Every node logs inputs and outputs (without PII) to an audit table. Integration calls go through an interface with real and mock implementations; the mock returns `mock: true`.

## 6. Core data tables (DuckDB)

- `prices_daily(date, state, district, market, market_code, commodity, variety, grade, min_price, max_price, modal_price, source, source_file_sha256)`. Prices are ₹/quintal. `market_code` comes from the name map for S3b rows.
- `arrivals_daily(date, market, market_code, commodity, arrivals_tonnes, source, source_file_sha256)`
- `market_name_map(source, source_market_name, district, market_code, match_method, verified_by)`. Joins S3b/S3 names to S1 codes (D6).
- `mandis(market_code, market, district, lat, lon, coord_source, reporting_rate_tomato, reporting_rate_onion)`
- `villages(village_id, name, name_kn, district, lat, lon, source)`. Source is OSM or Census.
- `distances(origin_id, mandi_code, road_km, duration_min, source, fetched_at)`
- `live_snapshots(fetched_at, arrival_date, rows, source_file_sha256)`. One row per evening pull.
- `forecasts(run_id, as_of_date, market_code, commodity, horizon_days, p10, p50, p90)`
- `decisions` and `outcomes`, for both the backtest and live use (with a `mode` column).
- `cases`, `consents`, `audit_log` (agent).

## 7. API (FastAPI, first cut)

- `POST /intake` (audio or text) → slots + read-back text/audio
- `POST /cases/{id}/consent`
- `GET /cases/{id}/options` → ranked options with net quantiles, payment dates and explanation
- `GET /cases/{id}/credit` → trader credit vs KCC vs pledge-loan comparison (cited rates)
- `POST /cases/{id}/approve` (gate payload) → resumes the graph
- `GET /crops` → advisory crops with Kannada names
- `GET /schemes` → verified official scheme links (F13)
- `GET /prices/commodities` → every commodity in the latest refresh, with mandi counts
- `GET /prices/live?commodity=&district=` → latest real report per mandi + same-date summary
- `POST /prices/refresh` → rate-limited refresh from data.gov.in
- `GET /prices/check?market=&commodity=&quote=` → fair-price check
- `GET /evidence/summary` → reads `reports/`
- `GET /health` → data freshness, model versions, mock flags

## 8. Screens

1. Farmer home (mic button, recent case)
2. Read-back confirm
3. Options: 3 cards with net ₹/crate, uncertainty bar, **payment date**, glut level and map; "sell at home today" reference
4. Fair-price check (today's modal and range vs the trader's quote)
4c. **Government schemes (F13):** category filters, verified official links, safety notice
4b. **Mandi prices (F12):** crop chips, district filter, same-date highest/lowest/difference, one card per mandi with date and source
5. Credit compare (trader credit vs KCC vs pledge loan) with MOCK draft
6. Approval sheet with MOCK badge
7. Tracking and alerts
8. "What did you get?" settle screen
9. Café console: queue, case view, approvals, cluster map, glut warnings, pooled trips (T2)
10. Evidence page

## 9. What we will demo (3 minutes)

1. A 15-second field clip: a farmer explains how they sell today (with consent).
2. A Kannada voice note → read-back → options with net ₹/crate, payment date and uncertainty, on a **real historical glut day** taken from the data. The glut warning fires, with picking advice.
3. **Replay:** what the agent recommended that day versus what actually happened (real prices).
4. **Tied farmer:** fair-price check against the trader's quote → credit comparison (trader vs KCC) → the farmer approves → transport booking + KCC draft (MOCK badges visible) → a simulated transport cancellation → re-plan.
5. Evidence slide: backtest headline with CI vs the status quo **and** vs the price-board baseline, capture ratio, glut-loss avoided, break-even table, adoption sensitivity, field "real gap" table.
6. Following the money, business model and jobs: what the commission agent's bundle costs the farmer, which piece we replace, success fee on measured uplift only, café sell advisor jobs, lender and warehouse referral.

## 10. Non-goals for the hackathon

- No real payments, bookings or loan submissions (they are mocked and labelled).
- No crop-disease detection, no marketplace that holds inventory, no farmer-to-consumer delivery, no cold-storage build, no third crop.
- No claims of real-world income gains beyond what the backtest and field data show.

## 11. Business model and jobs (numbers come only from `reports/` and `field/`)

- **Success fee** charged only on measured uplift over the "sell at home today" reference, recorded in `settle`. The rate is a design choice tested with the field question `would_pay_success_fee_yn`.
- **JanAI Café sell advisor**: a paid local job (assisted intake, approvals with consent, trip pooling, disputes). Jobs per cluster are estimated from case volume in field visits (labelled estimate).
- **Referral income**: lender referral on KCC and pledge loans (`business_model_reference.*`), warehouse booking referral.
- **Unit economics** live in `reports/business/`: backtest ₹/quintal gain × field quantities × a stated adoption scenario. Every input is cited or labelled.

### F15 Tomato photo check (ripeness + days to full red)
Farmer takes a close daylight photo of one tomato and picks the village. `POST /quality/photo` returns the
validated ripeness band (MobileNetV2 head, Laboro TEST accuracy shown), the USDA colour stage, the 3-day mean
forecast temperature (Open-Meteo), days until fully red (measured table, cultivar range) and `sell_today` /
`can_wait`. The photo is processed in memory and not stored; no EXIF is read. Tomato only.

### F17 Store or sell (long-horizon outlook for storable crops)
For 23 storable Karnataka crops: a weekly Karnataka price index (point in time), price bands for 4-week sale
windows 1, 2, 3, 4 and 6 months ahead (calibrated P10–P90), and a store-or-sell decision for the farmer's own lot
from their offer, quantity and storage costs entered in their own units (quintal/kg/tonne/bag; per month/year/
one-time). States: HOLD (P10 gain > 0 on a slice that passed the pre-registered gates), SELL_NOW, UNCERTAIN,
NEEDS_COSTS (break-even rent shown). Evidence by code: driver families with observed values and sources, past
years like this one and what prices did next, and how often storing paid. Rules: `docs/F17_PROTOCOL.md`, D68–D72.
API `/storage/crops|outlook|advice`; UI tab ಸಂಗ್ರಹ / Store.
