# F17 "Hold-or-Sell" advisor: long-horizon price forecasts and storage advice for Karnataka storable crops

Plan, 26 Nov 2026. Build window: 10 days, 27 Nov to 6 Dec 2026. Nothing has been built yet.
On approval, this file is also saved as `maaru-mitra/docs/PLAN_F17_HOLD_OR_SELL.md`.

> **Revisions after the design review (26 Nov 2026, before any analysis).** The binding rules are now in
> [`F17_PROTOCOL.md`](F17_PROTOCOL.md) and decisions D68–D72. Where they differ from this plan, they win:
> - lockbox defined by window **end** (≥ 2025-12-01);
> - ≤25 pre-registered features with monotone priors, and an ablation ledger of ≤6 runs;
> - policy events become evidence cards plus an 8-week guard, not features;
> - Chronos-2 scored only on post-release (lockbox) windows;
> - no LLM-written F17 text;
> - every result shows the break-even storage cost; decision states HOLD_k / SELL_NOW / UNCERTAIN;
> - all F17 outputs kept separate from the tomato pipeline.
>
> Your choices stay: all 23 storable crops, the 6th tab, the 10-day build.

---

## 1. Context

**Problem (PS 6.1: "wrong time").** Farmers who grow crops that keep (paddy, ragi, maize, tur, copra, arecanut, dry chilli…) mostly sell at harvest, when prices are lowest. Prices often recover months later. Sometimes they jump, as when a weak reservoir year cuts the irrigated paddy area and the following harvest is short. Today Maaru-Mitra advises only perishables over 1–3 days.

**What we will build.** For every storable Karnataka crop, a forecast of the mandi price range 1–6 months ahead. A store-or-sell recommendation for the farmer's own lot, which says "store" only when even the pessimistic outcome beats selling now after storage costs and losses. An explanation of why, built from today's drivers (reservoir storage, rainfall, arrivals, MSP, policy, seasonality), from past years that looked like this one ("this happened in 2016-17: …"), and from how often storing paid in the past. The models re-calibrate weekly and retrain monthly as new data arrives.

**Inputs.**
- The ChatGPT/Astra guide `Downloads/Maaru-Mitra-Implementation-Guide.md`, written for a Madhya Pradesh pilot of wheat and chickpea.
- Our existing pipeline: verified data.gov.in fetch, walk-forward LightGBM quantile forecaster, provenance, lockbox, LangGraph agent, FastAPI/React app.
- Three read-only explorations: the repo's data/forecast layer, the agent/API/UI/docs layer, and verified Karnataka data sources and ready-made models.

**Decisions taken with you (26 Nov).**
1. **Scope:** the full advisor for all storable crops within 10 days, including the research-only "did storing pay" slice for paddy, ragi, maize, tur and arecanut.
2. **Chronos-2:** download approved (about 0.5 GB of weights plus about 300 MB of PyTorch for CPU).
3. **Data:** Krishi Marata Vahini (KMV) approved; CEDA approved, which needs your own email/OTP registration; any other useful official source.
4. **Submission:** the 30 Nov online submission stays unchanged. All F17 work happens on branch `f17-hold-or-sell`, `main` stays at the submitted commit, and the branch is merged after 30 Nov and shown at the 27 Dec finale.
5. **App placement:** a new 6th bottom-nav tab, ಸಂಗ್ರಹ / Store.

**Non-negotiable project rules** (CLAUDE.md):
- Real data only (unknown = `null` + `field_pending`).
- Stop and ask if data is blocked.
- No look-ahead: point-in-time `available_at` on every input.
- Money maths in code only; the LLM only phrases numbers the engine computed.
- The farmer decides, through `interrupt()` gates.
- Mocks are labelled.
- Consent before personal data.
- Every number traces to the manifest, assumptions or `reports/`.

---

## 2. From the ChatGPT guide: kept vs changed

| Guide (MP pilot) | F17 (Karnataka) | Why |
|---|---|---|
| Wheat, chickpea | ~15 storable crops in 3 tiers (§3) | Your request |
| Horizons 14/28/56 days, weekly target | Weekly issue; **4-week sale window starting 4, 8, 13, 17, 26 weeks ahead** (39 weeks research-only) | "Store 6 months, sell" needs long horizons |
| Point-in-time snapshots, `available_at`, leakage fixtures | **Kept as is** | Same rule as our golden rule 4 |
| CatBoost quantile P10/P50/P90, one model per horizon | **LightGBM** (installed, same quantile loss) + **Chronos-2** challenger + adaptive ensemble; quantiles 0.1/0.25/0.5/0.75/0.9 | Reuse `forecast/quantile.py`; Chronos-2 approved |
| Tail calibration on a separate window | **Conformalized quantiles + online adaptive conformal inference (ACI)** | Calibration that adapts over time |
| Decision rule: hold only if P10 gain > 0; largest P10 gain, ties go to the earlier week | **Kept as is**, plus an MSP-procurement option and a pledge-loan (e-NWR) option | It protects the farmer |
| Gates: MAE ≥5% better than the best baseline; 80% coverage 75–85%; ≤20% false holds on ≥30 cases | **Kept, per crop × horizon** | Honest enablement |
| PostgreSQL, Hindi | **Parquet + DuckDB + SQLite** (our stack), **Kannada-first** | No new infrastructure |
| CHIRPS / IMD, e-Anugya, MP KVKs | NWDP reservoirs, IMD/Open-Meteo, KMV, Karnataka KVKs, RSKs, KSWC | Karnataka sources |
| 8-week shadow before alerts | Weekly shadow issues from day 6, plus a **one-time F17 lockbox** (last 12 months) | Only 10 days; the gap is disclosed |

---

## 3. Scope: crops, storage forms, horizons

Crops are enabled per crop × horizon only after the gates in §12 pass. A crop that fails shows a **research-only** price range and evidence, with no hold advice. Mandi counts come from the India Data Portal (S1) arrivals zips and the live board.

| Tier | Crop (data.gov.in name, old → new) | Stored as | Horizons | Notes |
|---|---|---|---|---|
| 1 | Paddy (`Paddy(Dhan)(Common)` → `Paddy(Common)`) | Home bags, warehouse | 1–6 mo | MSP + state procurement; reservoir-driven |
| 1 | Ragi (`Ragi (Finger Millet)` → `Ragi(Finger Millet)`) | Home, warehouse | 1–6 mo | Large MSP procurement in Karnataka |
| 1 | Maize | Warehouse | 1–6 mo | 112 mandis, the densest data |
| 1 | Jowar, Bengal Gram | Warehouse | 1–6 mo | MSP crops |
| 1 | Tur (`Arhar (Tur/Red Gram)(Whole)` → `Red Gram/Arhar/Tur(Whole)`) | Warehouse | 1–6 mo | Import and stock-limit policy events |
| 2 | Arecanut, Copra, Dry Chillies, Turmeric | Home / warehouse / cold store | 1–6 mo (+9 research) | Big seasonal swings |
| 2 | Groundnut, Sunflower, Cotton | Warehouse | 1–6 mo | Edible-oil import duty and cotton MSP events |
| 3 | Onion, Potato | Ventilated / cold storage | 1–4 mo | Shorter shelf life |
| — | Rice (milled) | — | context only | Feature for paddy, no farmer advice |

---

## 4. Architecture and modules

```
Official feeds ─► raw + manifest (sha256) ─► canonical Parquet (prices, arrivals, context with available_at)
                                                │
                     point-in-time feature snapshot (as-of joins) ──► baselines | LightGBM | Chronos-2
                                                │                         └─► adaptive ensemble ─► CQR + ACI
                                                ▼
                  published weekly release (reports/f17/<run>, LATEST pointer moved only after gates)
                                                │
      evidence engine (drivers, analog years, base rates, event studies) ─┐
      storage economics + decision rule (deterministic) ─────────────────┼─► API ─► agent gates / React view
      contacts directory (KVK, RSK, WDRA, KSWC, Kisan Call Centre) ──────┘
```

### Reuse (verified in the code)
- **`data/ogd.py`**: `fetch_history_complete(commodity, state=…)` is generic (verified paging, boundary re-fetch, spot checks). `fetch_live` covers the live board.
- **Data utilities:** `data/clean.py` (`clean_s3b`, trailing-only `flag_outliers`), `data/pipeline.py` (`coverage`, `eligibility`, `rename_candidates`, `provenance_stamp`), `data/manifest.py`, `http.py` (`PoliteClient`).
- **`data/s1.py`** (`extract`, `build`): needs a crop list and alias map.
- **`forecast/quantile.py`**: the `walk_forward` monthly-retrain + purge assert, LightGBM quantile fitting with non-crossing sort, `metrics`, shuffle-test pattern. `forecast/glut.py` has the isotonic-calibration pattern.
- **`backtest/`**: `provenance.write_provenance` / `dev_period`, `baselines.latest_before` (`LeakageError`), `_boot` (switched to monthly blocks), `_break_even`, and the `mm.py` risk-rule structure.
- **Agent and credit:** `agent/graph.py` (gates, `SqliteSaver`, `audit`); `agent/credit.py` (pledge-loan option for storable crops); `integrations/mocks.py` (`reserve_warehouse`, `draft_pledge_loan`, `list_on_enam`).
- **LLM:** the `llm/slots.py` strict-JSON Gemini pattern, reused for phrasing.
- **API:** `_require_consent` and the `_auto_refresh` lifespan-thread pattern in `api/main.py`; the rate-limit table and CSP in `api/prod.py`; `observability.py` (Sentry).

### New modules (backend/maaru)
| Module | Contents |
|---|---|
| `config/storage_crops.yaml` | Crop registry: exact names + old/new aliases, variety groups, `kn` names, storage forms, max hold months, MSP flag, harvest windows (sourced) |
| `data/kmv.py` | Krishi Marata Vahini adapter (polite form posts, cached, manifest) |
| `data/ceda.py` | CEDA API adapter (key from `.env`) |
| `data/context/` | `reservoirs.py` (NWDP CSV), `rainfall.py` (Open-Meteo archive + IMD gridded via `imdlib`), `msp.py` (CACP table), `climate.py` (ONI, IOD), `apy.py` (DES district area/production), `fci.py` (central-pool stocks), `events.py` (curated policy/shock table) |
| `features/pit.py` | As-of joins on `available_at`; weekly series; Karnataka state index; market basis |
| `forecast/long_horizon.py` | Targets, horizons, baselines, LightGBM direct multi-horizon, walk-forward, lockbox purge |
| `forecast/foundation.py` | Chronos-2 zero-shot with covariates (optional import; skipped cleanly if missing) |
| `forecast/calibrate.py` | CQR + ACI; ensemble weights from trailing pinball loss |
| `explain/` | `drivers.py` (LightGBM `pred_contrib` grouped by family), `analogs.py`, `base_rates.py`, `events.py`, `cards.py` (kn/en templates) |
| `decide/storage.py` | Net now / net later scenarios, break-even, decision states, partial hold, MSP and pledge options |
| `backtest/storage.py` | Decision backtest: sell-now, always-hold-k, seasonal rule, model rule, oracle |
| `jobs.py` + CLI group `f17` | `fetch`, `build`, `train`, `evaluate`, `backtest`, `publish`, `issue-weekly` |
| API | `GET /storage/crops`, `GET /storage/forecast`, `GET /storage/evidence`, `POST /storage/advice`, `GET /storage/contacts` |
| Frontend | `StorageAdvisor.tsx`, `FanChart.tsx` (Recharts), `EvidenceCards.tsx`, `PastYears.tsx`, strings |

---

## 5. Data plan (Karnataka-first, point-in-time)

Every source goes through `PoliteClient` (cached, generic User-Agent) and is registered in `data/manifest.json` with sha256. Every context row carries `reference_period` and `available_at`. Status flags: [V] = verified 26 Nov, [P] = page reachable but content not read, [S] = seen in search results only.

| # | Source | What we take | Access | `available_at` rule | Status / fallback |
|---|---|---|---|---|---|
| 1 | data.gov.in S3b history | Daily min/max/modal, all crops, Karnataka 2001→ | Existing verified fetch, per crop and alias | Trade date + 1 day | [V] in repo; run for all crops (≈2–3 h, in the background) |
| 2 | **KMV** `krama.karnataka.gov.in/reports/DateWiseReport.aspx` | Karnataka APMC prices **and arrivals** 2002→ | ASP.NET form posts (VIEWSTATE) via httpx; MIT Selenium scraper as reference | Trade date + 1 day (flagged "reconstructed") | [V] page; probe day 1. Use "All markets" if offered, else top markets; ≤1 request per 2 s; stop and ask if blocked or the load is too high |
| 3 | S1 India Data Portal zips (already downloaded) | Arrivals 2021→May 2026, all target crops | `s1.build` with crop list + aliases | Trade date + 1 day (reconstructed) | [V] local |
| 4 | **CEDA API** | Other-state prices (AP, TN, Telangana, Kerala, Maharashtra) + quantities | `CEDA_API_KEY` in `.env` (you register) | Trade date + 1 day | [V] 401 without a key; optional, model runs without it |
| 5 | **NWDP reservoirs** (CKAN `package_show?id=reservoir-data-karnataka`) | Daily level, live storage, % full, inflow/outflow, 1990→19 Nov 2026: KRS, Kabini, Harangi, Hemavathy, Tungabhadra, Bhadra, Almatti, Hidkal, Malaprabha, VV Sagar | CSV (16.6 MB) | Observation date + 1 day | [V]; fallbacks: CWC weekly PDFs 2015→, KSNDMC daily PDFs |
| 6 | Rainfall | District daily rain → SW monsoon (Jun–Sep) and NE monsoon (Oct–Dec) departures, harvest-time rain | Open-Meteo archive (no key, 1940→) for production-weighted district points; IMD 0.25° grids (`imdlib`, 1901–2024) to cross-check | Open-Meteo: date + 5 days; IMD: reconstructed | [V] both |
| 7 | **MSP** | Crop-year MSP + announcement date | CACP table (2010-11→2027-28) + KMV MSP page (2001-02→) | Announcement date (press release) | [V] |
| 8 | ENSO / IOD | ONI monthly, DMI monthly | NOAA CPC text file, NOAA PSL | Release date (≈ month + 5 days) | [V] |
| 9 | DES APY | District × crop × season area / production / yield, 1997-98→2022-23 | Excel export (web form) | Publication date per release | [V] page; if export is form-only → **ask you to export** (≈10 min) |
| 10 | FCI central-pool stocks | Monthly rice / paddy / coarse-grain stocks vs buffer | Monthly reports | Publication date (else month + 15 days, flagged) | [P]; optional family |
| 11 | Policy / shock events (hand-curated, sourced) | E.g. non-basmati rice export ban 20-07-2023 (DGFT 20/2023), lifted 28-09-2024 (MEP US$490), MEP removed 23-10-2024; tur stock limits; edible-oil duty changes; arecanut minimum import price; Karnataka drought declarations; Cauvery shortfall years; procurement windows | `config/events_karnataka.yaml`: announced_at, effective_from, crops, region, source URL | Announcement date | Only events with a verified official or primary URL enter |
| 12 | Storage costs and losses | CWC tariff (in assumptions, stale), KSWC tariff, national post-harvest loss study (ICAR-CIPHET), KAPC cost-of-cultivation PDFs | `assumptions.yaml` with source + status | — | Missing → `field_pending` + sensitivity grid + break-even |
| 13 | Contacts | Karnataka KVKs (ICAR ATARI Zone XI), WDRA warehouses in Karnataka, KSWC, Raitha Samparka Kendras, Kisan Call Centre | Curated `config/contacts_karnataka.yaml` with verified dates | — | Show only verified entries |

### Data hygiene (day 1–2)
- **Alias map** old ↔ new commodity names.
- **Variety groups per crop:** e.g. arecanut Rashi / Bette / Saraku / Chali, Byadgi chilli, copra milling / ball. A human reviews the mapping sheet before groups are merged.
- **Market renames:** 201 candidates already listed in `reports/data`.
- **Eligibility for weekly series:** ≥3 price days per week in ≥60% of weeks over the 4 pre-test years. The value lives in assumptions as `design`; the current daily rule is too strict for grain mandis.

---

## 6. Drivers (feature families) and their Karnataka mechanisms

Each family is admitted only if it **improves held-out pinball loss in ≥2 of 3 rolling folds** and has a reliable feed. The mechanisms below are hypotheses that the data must confirm. They are not claims.

| Family | Features (all as-of the issue date) | Mechanism |
|---|---|---|
| Price | Weekly median; lags 4/13/26/52 w; momentum; volatility; price vs seasonal norm (training years only); state index; peer markets; other states (CEDA) | Mean reversion and seasonality; cross-state arbitrage |
| Season / harvest | Weeks since main harvest start; **"new harvest arrives inside the target window"** flag; festival windows (Sankranti, Ugadi, Ganesha, Deepavali) | Prices fall when the new crop arrives; holding past the next harvest is risky |
| Supply | Arrivals vs seasonal norm; season-to-date cumulative arrivals vs norm (KMV 2002→, S1 2021→) | Low marketed surplus now → tighter later |
| **Water** | Live storage % and anomaly vs the 10-year same-day mean, per **command index** weighted by district production share. Index map in `config/reservoir_command.yaml`, to be verified against WRD command-area documents: Cauvery (KRS, Kabini, Harangi, Hemavathy) → Mandya, Mysuru, Chamarajanagar, Hassan; Tungabhadra → Raichur, Koppal, Ballari, Vijayanagara; Bhadra → Davanagere, Shivamogga; Upper Krishna (Almatti) → Vijayapura, Bagalkote, Yadgir; Ghataprabha / Malaprabha → Belagavi, Dharwad, Gadag. Plus storage **at the last sowing-decision date** (e.g. end-Aug for kharif, Dec for summer paddy) | Your example: low dam water → canal releases cut → smaller irrigated paddy area → short harvest → higher prices months later |
| Rain | Production-weighted SW / NE monsoon departure; harvest-time excess rain | Rain-fed output (ragi, maize, tur, groundnut); quality damage |
| Production | DES district area / production trends; state estimate changes by vintage | Supply shock size |
| Policy | MSP level and `log(price/MSP)`; procurement-open flag; export / import / stock-limit event states | MSP floor; export bans cap prices; duty cuts depress oilseeds |
| Stocks / climate | FCI rice stocks vs buffer norm; ONI, IOD (lead 3–9 months) | National supply; monsoon outlook |

---

## 7. Targets, series, evaluation design

- **Issue time:** weekly, Monday 08:00 IST, using data with `available_at` ≤ Sunday (D−1 rule).
- **Target:** for horizon H ∈ {4, 8, 13, 17, 26} weeks (+39 research), the **median daily modal price in the 4-week sale window [issue+H, issue+H+4w)**. It needs ≥6 valid trading days in the window; otherwise the label is missing. The model predicts `log(target / issue-week median)` (as decided in D50).
- **Hierarchy:** forecast the **Karnataka state index** per crop × variety group (weekly median across eligible markets, arrivals-weighted where arrivals exist). This series is dense and goes back to 2001. A **market basis** `log(market/state)` is modelled separately as a mean-reverting term (seasonal median basis + recent EWMA), with intervals widened by basis volatility. Market forecast = state forecast × basis. This handles sparse grain mandis.
- **Walk-forward:** expanding window. Retrain monthly in production; in the dev backtest, retrain quarterly to fit the compute budget, and disclose that. **Purge:** a training row is used only if its whole target window ends before the retrain date (asserted in code and tested).
- **F17 lockbox (new decision D68):** every target window starting on or after **2025-12-01** (≈12 months). It is never scored during development and is opened **once on day 9** with frozen settings. Development target windows run 2008→2025-11, which includes the 2016 and 2023 droughts, the 2018–19 floods and the 2023–24 rice export ban.
- **Small samples, stated plainly:** at 26 weeks there are only ≈2 independent windows per year. CIs come from a monthly-block bootstrap, and per-slice gates decide; pooling across crops helps the model but not the gate.

---

## 8. Models, calibration, adaptivity

1. **Baselines (must be beaten):**
   - B0: persistence.
   - **B1: seasonal index**, the median historical log-change from this issue week to the target window, from training years only. This is the classic Indian agri-economics forecast, and published Karnataka work (copra at Tiptur, arecanut at Shimoga) uses it.
   - B2: last year's same-window change.
2. **M1, LightGBM pooled quantile**, direct multi-horizon (horizon as a feature), quantiles 0.1/0.25/0.5/0.75/0.9, crop / variety / market as categoricals, NaN-tolerant for optional families. Reuses the existing fit / sort / metrics code.
3. **M2, Chronos-2 (approved)**, zero-shot on the weekly state-index series:
   - past covariates: arrivals, water index, rain;
   - known-future covariates: calendar, and MSP once announced;
   - outputs quantiles natively;
   - also tried as a stacked feature (its P50 ratio) inside M1.
   - It is kept only if it improves held-out pinball loss. TimesFM 2.5 (Apache-2.0) is a stretch alternative; Moirai and TimesFM 3.0 are excluded (non-commercial licences).
4. **Ensemble:** quantile-wise weighted average of M1, M2 and B1, with weights = softmax of −(trailing 26-week pinball loss) per crop × horizon. Recomputed weekly, which is one form of adapting.
5. **Calibration:**
   - CQR offsets per crop × horizon on a rolling 52-week calibration window;
   - then **adaptive conformal inference** (Gibbs–Candès update of the miscoverage target as each window's outcome matures);
   - quantiles re-sorted, non-negative.
6. **Adaptive operations:**
   - weekly issue + ACI + ensemble-weight update;
   - monthly retrain → champion/challenger on the trailing 52 weeks; `LATEST` moves only if the gates pass;
   - drift monitors: freshness, PSI on key features, 13-week rolling error vs B1. Any breach **auto-disables hold advice** for that slice (the price view stays, dated);
   - analog-year and event libraries grow automatically each season;
   - Sentry cron monitors on the jobs.
7. **Compute budget:** state-level rows ≈ 15 crops × ~1,000 issues × 6 horizons, so LightGBM retrains take seconds to minutes. Chronos-2 runs once per issue per series on CPU, in batches.

---

## 9. Explanation and evidence engine ("why, with proof")

All numbers are computed in code. The LLM (Gemini, strict JSON) only phrases cards, and a test asserts that every number in the text equals the engine output. Kannada and English templates work without the LLM.

1. **Driver attribution:**
   - LightGBM `pred_contrib` (built-in TreeSHAP, no new dependency) on the P50 model;
   - summed by family; top 3 by size with sign;
   - each with a **witness observation** carrying source and date. Format: "Cauvery reservoirs held {x}% of live capacity on {date} vs a 10-year average of {y}% (NWDP)."
   - Shown only if the witness direction agrees with the contribution and coverage is adequate.
2. **Analog years:**
   - For the same crop and calendar point (±2 weeks), build a standardised vector of key drivers: price vs seasonal norm, water-index anomaly, monsoon departure, arrivals anomaly, MSP gap, policy state.
   - Weighted distance, with family weights = mean |SHAP|.
   - Pick the K=3 nearest **past** years (lockbox years and later excluded in the backtest), with a similarity floor (distance below the 30th percentile of all year-pairs, otherwise "no close past year").
   - Show each analog's **realised price path over the next 6 months**, where it peaked, and which drivers differ from today.
   - Analogs never change the forecast numbers.
3. **Base rates:**
   - "Storing from {week} to {window} beat selling now in {k} of {n} past years (median {m}%)."
   - Computed gross, and net of the break-even storage cost.
   - This is the **research-only slice**, shipped first.
4. **Event studies:**
   - For each curated event type (drought, flood, export ban or lift, stock limit, duty change, MSP jump, procurement start), the price change over the next 1–6 months **minus the seasonal-index expectation**, averaged across past events with n and CI.
   - Shown only when today matches the event's trigger (e.g. a water anomaly below a design threshold at the decision date) and n ≥ 2.
5. **Guardrails:**
   - wording is "associated with", never "caused";
   - a card is dropped if its sign disagrees with the model;
   - the period and source are always shown;
   - a "how sure" line gives interval width, analog agreement and data age.

---

## 10. Storage economics and decision rule (deterministic)

Using the guide's equations, per starting quintal:

- `net_now = offer (or the latest dated modal price if no offer) − selling costs`
- `net_later(H, q) = P_q(H) × (1 − weight_loss_H) × grade_factor_H − storage_rent_H − handling − interest_H − selling costs`
- `gain = net_later − net_now`
- `break_even_price = (net_now + later_costs) / ((1 − loss) × grade_factor)`

**Cost inputs:**
- `assumptions.yaml` entries per crop × storage form, each with source and status;
- rent from the CWC / KSWC tariff;
- losses from the ICAR-CIPHET national study;
- interest: KCC / pledge loan, to verify;
- anything unknown → `field_pending`, and the advice shows a **sensitivity grid + break-even** instead of a single rupee figure;
- the farmer can override every cost and loss (stored with the advice record).

**Rule:**
- recommend a window only if the **P10 gain > 0** (strictly) and the whole window is inside the confirmed safe-storage period;
- choose the largest P10 gain; ties go to the earlier window;
- respect cash needs (`need_cash_within_days` already exists in voice slots) and capacity;
- offer **partial hold** (sell the cash-need share now, store the rest).

**Extra options:**
- **sell to MSP procurement** when a window is open and MSP beats the net market price (paddy, ragi, jowar);
- **pledge loan on stored produce** (e-NWR; MOCK draft) when the farmer needs cash but storing pays.

**States:** `consider_storage`, `no_clear_gain`, `needs_information`, `unsupported_or_stale` (the guide's set), plus `research_only` for slices that fail the gates.

---

## 11. Agent, API, UI

- **Agent:**
  - a new `storage_node` after `decide` for storable crops;
  - it calls the forecast, evidence and decision code;
  - `choose_node` shows the hold options;
  - money gates: MOCK `reserve_warehouse` / `draft_pledge_loan` in `act_node`;
  - an optional "watch" (in-app alert when a window opens or the advice changes).
- **API:** the endpoints in §4, using the guide's response shape (decision state, candidates with P10/P50/P90 net scenarios, break-even, reasons, sources, `as_of`). `POST /storage/advice` is rate-limited in `prod.LIMITS`; consent is required only when personal lot data is saved.
- **UI:**
  - a new **ಸಂಗ್ರಹ / Store–Sell** tab (bottom nav goes to 6 columns, tested at 360 px);
  - a **fan chart** (Recharts): 2 years of history, P10–P90 and P25–P75 bands, P50, an MSP line and a break-even line;
  - a decision card, evidence cards, a past-years table, and a "research-only" badge where gates fail;
  - all copy in `strings.ts` (Kannada-first, no digits); all numbers come from the API.

---

## 12. Gates and decision backtest

Per crop × horizon, on the development walk-forward **and** on the one-time lockbox:

| Gate | Pass condition |
|---|---|
| Median accuracy | P50 MAE ≥ 5% better than the best of B0/B1/B2 |
| Intervals | Calibrated 80% interval coverage 75–85%; both tail-miss rates reported |
| Leakage | Shuffle test collapses; availability-cutoff fixtures pass |
| Decision value | Model rule vs sell-now: positive mean net gain (bootstrap CI reported) **and** ≤20% false holds on ≥30 evaluable recommendations; also compared with always-hold-k, the seasonal rule and the oracle |
| Stress review | 2016 and 2023 droughts, 2018–19 floods, 2023–24 rice export ban: behaviour shown, not hidden |

A slice that fails shows a research-only price view and evidence. The README and Evidence page report **per-slice results, including the failures**.

---

## 13. Ten-day schedule (27 Nov to 6 Dec)

Background jobs (long fetches) run in parallel. Each day ends with tests, a commit and a `PROGRESS.md` entry.

| Day | Date | Build | Exit evidence |
|---|---|---|---|
| 1 | 27 Nov | `storage_crops.yaml` with aliases; **S3b history fetch for all crops** (background); NWDP reservoir CSV; S1 build for all crops; CACP MSP; ONI / IOD; KMV + CEDA probes (you register for CEDA); Chronos-2 + torch-CPU install (verified wheels) | Manifest rows, row counts, coverage per crop |
| 2 | 28 Nov | KMV arrivals backfill (polite, background); Open-Meteo district rain; DES APY (or ask you to export it); curated events and contacts with sources; alias / variety / rename mapping sheet for your review; PIT feature store | Leakage fixtures (late value, correction, future event) pass |
| 3 | 29 Nov | Weekly series, state index, eligibility; baselines B0–B2; **research-only slice**: base rates + past-years tables for paddy, ragi, maize, tur, arecanut, with API + UI card | Baseline scorecards; slice working on the branch (not in the 30 Nov submission, as you chose) |
| 4 | 30 Nov | M1 LightGBM core (price + season + supply); Chronos-2 zero-shot; first dev scorecard | Pinball / MAE / coverage vs baselines |
| 5 | 1 Dec | Context families (water, rain, MSP / policy, climate, production, stocks) with admission ablations; Chronos-2 with covariates; stacking; ensemble | Family admission table |
| 6 | 2 Dec | CQR + ACI; drift monitors; champion/challenger; weekly `issue-weekly` job + Sentry cron; **start shadow issues**; **features frozen** | Calibration curves over time; first shadow release |
| 7 | 3 Dec | Explanation engine: drivers, analogs, base rates, event studies, cards (kn / en); guardrail tests; optional Gemini phrasing with the numbers-equal test | Evidence cards for 3 example cases |
| 8 | 4 Dec | Storage economics + decision rule (guide cases A and B as tests); decision backtest; agent `storage_node` + gates + mocks; API endpoints; contacts | Decision backtest table per slice |
| 9 | 5 Dec | UI tab, fan chart, cards (Playwright at 360 px, Lighthouse); **F17 lockbox opened once**; enable passing slices | Final scorecards; enablement list |
| 10 | 6 Dec | data-auditor + code-review passes and fixes; README / SPEC (F17) / DECISIONS (D68+) / DATA_SOURCES / BACKTEST_PROTOCOL addendum; Evidence page section; demo script; final clean-commit rerun | Audit PASS, clean provenance stamps |

**If the schedule slips:** the gates decide what is enabled, not the calendar. Cut in this order: TimesFM (stretch), FCI / production families, the 39-week research horizon, the alert "watch".

---

## 14. Tools: skills, plugins, libraries, downloads

- **Use (already installed):**
  - the repo's **data-auditor** agent (look-ahead, unsourced constants) on days 3, 6 and 10;
  - the **code-review** skill after each major module;
  - **Playwright** + **Chrome DevTools / Lighthouse** for the UI at 360 px;
  - the **Sentry** connector (cron monitors for the weekly job, error triage).
- **Reconnect:** **Context7** (failed to connect this session; retry through `/mcp`) for current docs on chronos-forecasting, LightGBM and Recharts; **GitHub** token, for backup and push if you want.
- **No new plugins required.** More plugins would add noise without adding capability here.
- **Python** (sha256-verified wheels, `curl -4`):
  - `torch` (CPU), `chronos-forecasting` 2.3.x;
  - `openpyxl` (DES Excel), `lxml` (KMV forms), `imdlib` (IMD grids);
  - optionally `mapie` 1.6 (ACI is about 40 lines of NumPy if we skip it).
  - SHAP is not needed (LightGBM `pred_contrib`).
- **npm:** `recharts`.
- **Downloads (approved):** Chronos-2 weights (~0.5 GB) and PyTorch CPU. Correction to my earlier estimate: PyTorch is about a 200 MB download but ~1 GB installed, so the total disk footprint is ≈1.5 GB. Smart App Control is now off; if a DLL is blocked again, I stop and tell you (D63).
- **CEDA key:** you register at `api.ceda.ashoka.edu.in` with your own email and OTP, then paste the key into `maaru-mitra/.env` as `CEDA_API_KEY=…`. Never paste it in chat; I only read it from `.env`.
- **Learn-from-only repos** (no copying code without a licence): MandiWatch (LightGBM + conformal), the onion-mandi-forecast backtests; `kmvahini` (MIT) as the reference for the KMV form.

---

## 15. Risks and stop-and-ask triggers

| Risk | Mitigation |
|---|---|
| KMV blocks scraping or the load is too high | Polite rate, cache, "All markets" query; **stop and ask**; fall back to S3b prices + S1 / CEDA arrivals |
| CEDA key not ready | Optional family; the model runs without it |
| Name / market renames split series | Alias map + human-reviewed merge sheet; series key uses the canonical ID |
| Few independent long-horizon samples | Hierarchy (state index), pooling, block-bootstrap CIs, per-slice gates, honest research-only labels |
| Explanations read as causal stories | Analog similarity floor, sign-agreement rule, "associated with" wording, sources and dates on every card |
| Storage cost / loss not sourced | `field_pending` → sensitivity grid + break-even; farmer override |
| 10-day schedule | Prioritised day plan; a working slice by day 3; features frozen day 6; lockbox once on day 9 |
| Lockbox temptation | Settings frozen before day 9; any re-tune after opening = new candidate, disclosed |

---

## 16. Verification

- **Unit tests (pytest):**
  - alias mapping; weekly targets (≥6 days); purge (no target window crosses a retrain date);
  - **availability fixtures**: inject a late arrival, a correction and a future-dated event, and assert earlier rows are unchanged;
  - lockbox exclusion; quantile ordering; CQR / ACI coverage on synthetic test fixtures;
  - economics: the guide's worked cases A (no window) and B (₹51.33/q) reproduced exactly; break-even equality → no hold; window past the safe date → blocked; quantity above capacity → rejected;
  - analog determinism and the similarity floor;
  - the numbers-equal test for phrased explanations.
- **Runs:** every `reports/f17/<run>/` has `config.yaml`, `git_commit.txt` (clean), `data_snapshot.json` and `metrics.json`; scorecards per crop × horizon; lockbox opened once (logged in DECISIONS).
- **Audits:** data-auditor PASS (no look-ahead, no unsourced constants, mocks labelled); code-review with no open findings.
- **UI:** Playwright flow at 360 px (choose crop → fan chart → evidence → advice → farmer decides), Lighthouse ≥95, `strings.test.ts` passing.
- **End-to-end:** the weekly job issues a release and Sentry shows the cron check-in. A demo case: paddy, Mandya, 20 q, cash needed in 30 days → partial-hold advice with evidence.

### Decisions and docs to add
- **Decisions:** D68 F17 lockbox; D69 crops, horizons and targets; D70 new sources and their terms (KMV research use, CEDA non-commercial); D71 Chronos-2 adoption gate; D72 storage-cost status.
- **Docs:** SPEC F17; DATA_SOURCES (new IDs after S12); BACKTEST_PROTOCOL addendum (long-horizon purge, monthly blocks); README results with failures included.
