# F17 Hold-or-Sell: pre-registered evaluation protocol (v1, 26 Nov 2026)

This file fixes the F17 data rules, features, model settings, gates, lockbox and explanation rules **before** any
storable-crop price data is analysed. Committing it first limits forking paths. Any later change is a new
protocol version with a DECISIONS row, and results under the old version stay reported.

**Timing disclosure.** The S3b history download for the storable crops started about an hour before this commit
(verified fetch, raw pages only). Before the commit, nobody looked at storable-crop prices. The only probe was
the API's row totals per commodity name, which are recorded in `config/storage_crops.yaml`.

## 1. Scope
- **Crops:** `config/storage_crops.yaml` with `advise: true` (23 crops). Rice is a context series only.
- **State:** Karnataka only.
- **Outputs:** live in separate files and folders: `data/processed/*storage*`, `reports/storage/` with its own `LATEST_*` pointers. Nothing under `reports/forecast` or `reports/backtest` is touched, and the tomato pipeline is unchanged.

## 2. Series (point in time)
- **Daily rows:** S3b modal prices; rows flagged by the existing trailing-only outlier rule are excluded; all old/new names are joined through `storage_crops.yaml`.
- **Member series:** market × variety, with market renames joined only after a person confirms them.
- **Weekly price per member:** the median daily modal over the ISO week (Mon–Sun).
- **Membership at week w:** the member reported in ≥60% of the trailing 52 weeks and in ≥8 of the trailing 26 weeks. All counts use weeks ≤ w−1.
- **Basis:** `b_s,w` = the trailing-26-week median of `(log p_s − log median_all)`, using weeks ≤ w−1.
- **State index:** `I_w = median over members (log p_s,w − b_s,w)`. It needs ≥3 members, otherwise NaN. It is equal-weight, because arrivals history only starts in 2021.
- **Issue:** Monday t, using index values up to the week ending Sunday t−1. Every context input is as-of `available_at ≤ t` (registry in §4).

## 3. Targets, horizons, periods
- **Horizons:** h ∈ {1, 2, 3, 4, 6} months. Research only: 9 months (copra, arecanut, turmeric, dry chillies). Onion and potato: h ≤ 4.
- **Sale window W(t, h):** 4 ISO weeks starting on the first Monday on or after t + h calendar months.
- **Target:** `y = log(median of I over the observed weeks of W) − log(I_{t−1})`. Valid only if ≥3 of the 4 weeks are observed.
- **Purge:** training and calibration rows need `target_end < retrain cutoff`. This is asserted in code.
- **Test start:** 2015-01-01.
- **Development:** `target_end ≤ 2025-11-30`.
- **Lockbox:** `target_end ≥ 2025-12-01`, up to the latest S3b date. Opened **once**, with the frozen spec, by the lockbox runner. The runner refuses a second run or an uncommitted tree.
- **Reporting:** results are also reported for first-Monday-of-month issues only, which reduces overlap.

## 4. Availability rules (`available_at`)

| Source | Rule |
|---|---|
| S3b prices | Trade date + 1 day |
| S1 arrivals | Trade date + 1 day (reconstructed) |
| NWDP reservoirs (S20) | Observation date + 7 days (design, until the weekly refresh lag is measured) |
| ERA5 rain via the Open-Meteo archive (S6) | Date + 6 days |
| MSP (S23) | Conservative dates in `assumptions.yaml` `msp.*` |
| ONI (S24) | Season end + 1 month + 9 days |
| DMI (S25) | Month + 2 months + 14 days |
| Curated policy events | Notification date |

A feature at issue t may only use rows with `available_at ≤ t`. Breaking this raises `LeakageError`.

## 5. Features (pre-registered, ≤25)

| Family | Features | Monotone constraint (on the target y) |
|---|---|---|
| Price/season | Position vs the 52-week median of I; I returns over 4, 13 and 26 weeks; 13-week volatility; B1 seasonal ratio for (ISO week, h); ratio to the same week last year; crop; h; ISO-week sin/cos | none |
| Rain | Season-to-date SW monsoon (Jun–Sep) departure, production-weighted over the crop's districts; same for the NE monsoon (Oct–Dec); for copra, the 12- and 24-month lagged deficit | departure ↑ → y ↓ (−1) |
| Water | Capacity-weighted live storage in the crop's command reservoirs (`config/reservoir_command.yaml`, human-checked); its anomaly vs the trailing 10-year same-day median; storage at the last sowing-decision date | anomaly ↑ → y ↓ (−1) |
| MSP | `log(I / MSP in force)`; MSP announced for the next crop year (flag) | gap ↑ → y ↓ (−1) |
| Arrivals | *Conditional:* only if the KMV backfill gives ≥10 years. Arrivals vs the seasonal norm; season-to-date cumulative vs norm | arrivals ↑ → y ↓ (−1) |

Policy events are **not** model features. They appear as evidence cards, and a guard withholds hold advice for 8 weeks after a new notification for that crop.

## 6. Models
- **Baselines:**
  - **B0:** persistence (y = 0).
  - **B1:** seasonal ratio, the median y over training years for (crop, ISO week, h), with empirical quantiles.
  - **B2:** last year's y for the same (ISO week, h).
- **Core model:** pooled LightGBM, one per quantile in {0.1, 0.25, 0.5, 0.75, 0.9}, with crop and h as features. Fixed settings: `num_leaves=15, min_data_in_leaf=200, learning_rate=0.03, n_estimators=400, seed=20261126`. Quantiles are sorted so they never cross. Monotone constraints as in §5.
- **Walk-forward:** monthly expanding window from 2015-01; retrain each month with the purge.
- **Market level:** forecast = index forecast + an AR(1) basis reverting to the market's seasonal median basis, with intervals conformalised at market level.
- **Calibration:** normalised CQR per h (scores scaled by the crop's trailing 13-week volatility), fitted on the last 3 purged training years at each retrain. The lower tail is checked separately.
- **Live adaptation:** ACI with delayed feedback, γ = 0.005, logged and applied.
- **Kill-switch:** a crop × h slice is switched off when its pinball loss on matured outcomes is worse than B1 over 26 weeks.
- **Out-of-range check:** if >10% of an issue's features fall outside the training 1–99% range, advice is withheld.
- **Chronos-2:** a challenger scored **only on lockbox windows** (it was released Oct 2025, so its pretraining may cover the development period). It cannot drive advice until it has a fresh, post-release record.
- **Ablation ledger (≤6 development runs):**
  - R1: price/season.
  - R2: +rain.
  - R3: +water.
  - R4: +MSP.
  - R5: +arrivals (conditional).
  - R6: the final spec plus a shuffle run.
- **Family admission:** a family is kept only if pooled development pinball loss improves **and** it improves in at least half of the crops. Every run is logged in `reports/storage/ledger.csv`.

## 7. Storage economics and decision
- **Inputs:**
  - `ref`: the farmer's quote, else last week's market median.
  - `c`: commission, grid {0, 5, 10}%.
  - `ℓ`: weight/quality loss per month, `field_pending` with a grid.
  - `r`: rent in ₹/q/month, `field_pending` with a grid unless sourced.
  - `i`: monthly interest by scenario: own funds 0; pledge loan `to_verify` with a grid; trader credit ≥8%/month (`sourced_stale`).
- **Formulas:**
  - `net_now = ref × (1 − c)`
  - `net_k = Q_k × (1 − c) × (1 − ℓ)^k − r × k`
  - `G_k = net_k − net_now × (1 + i × k)`
- **Excluded:** transport and hamali, equal now and later at the same mandi (labelled).
- **States:**
  - **HOLD_k** if max_k P10(G_k) > 0 (largest P10; ties go to the earlier window). Needs an enabled slice, the cash-need check (D23), and no policy-shock or out-of-range flag.
  - **SELL_NOW** if P50(G_k) < 0 for every k.
  - **UNCERTAIN** otherwise.
- **Always shown:** the break-even rent at which P10 = 0 and at which P50 = 0.

## 8. Gates (per crop × h, on development data)
- **F1:** P50 MAE ≥ 5% better than the best of B0/B1/B2, with the 90% bootstrap CI lower bound > 0.
- **F2:** P10–P90 coverage 75–85% and P(y < P10) between 5% and 15%.
- **D1, model rule vs SELL_NOW:**
  - mean G > 0 with the CI lower bound > 0, and median ≥ 0;
  - false holds ≤ 20%;
  - ≥ 30 independent episodes (crop × market × calendar month);
  - the model rule ≥ the seasonal rule.
- **Bootstrap:** crop-year blocks, 1,000 resamples.
- **Lockbox:** a slice is switched off if its mean G < 0 or its coverage < 65%.
- **Display:** enabled slices show the decision with "prototype, live record from <date>". Past decisions are shown in REPLAY mode, where outcomes are known.

## 9. Explanations (code-computed, no LLM text)
- **Attribution:** `pred_contrib` from the P50 model, grouped by family. A family is shown only if all three hold:
  - it contributes ≥2% of the predicted change;
  - its sign is the same in the last 3 monthly models;
  - the sign agrees with §5's prior, given the observed driver value.

  Each shown family carries its value, date and source, plus "association, not proof".
- **Analog years:**
  - **Candidates:** the same ISO week ±1 in past years, with anchor + 6 months + 4 weeks ≤ t − 1 day.
  - **Key vector:** 3–5 drivers fixed per crop (price position, rain departure, water anomaly, MSP gap), plus regime tags that each add 1 to the distance on a mismatch.
  - **Scaling and distance:** z-scores computed on candidates only; RMS distance with equal weights.
  - **Selection:** K ≤ 5 with distance ≤ 1.0; if fewer than 3 qualify, "no close past year".
  - **Display:** each analog's realised index path and G_k at the farmer's costs; the base rate over **all** years.
  - **Labels:** if analog means don't beat B1 in development, analogs are labelled "context only".
  - **Test:** permuting outcomes must not change which years are selected.
- **Causal chains (pre-registered):**
  - Paddy: storage at sowing → kharif area in the command districts (DES APY) → production → index change.
  - Copra: lagged rain deficit → index change.

  Per link, report n seasons, the share with the expected sign, and a block-bootstrap CI. The story is shown only if every link passes and today's driver is in its extreme tercile. Failures are published.
- **Event studies:** the response vs a B1 counterfactual built from years before the event; n shown; labelled "curated with hindsight".

## Amendment v1.1 (26 Nov 2026, before any development result was computed)
- **Monotone constraints dropped from training.** LightGBM refuses `monotone_constraints` with the quantile
  objective (error raised on the first fit). The §5 priors are kept and enforced where §9 already uses them:
  a driver family is shown only when its fitted sign agrees with its prior. No result had been computed when
  this changed (the first development run had not completed a single fold). D74.
- **Import order.** LightGBM is loaded before pandas/pyarrow in every process (`maaru/__init__.py`): with
  pyarrow 18.1 loaded first, LightGBM 4.7 crashes on Windows (D73). No effect on results.


## Amendment v1.2 (26 Nov 2026, before any water or arrivals result was computed)
Committed before runs R3 and R5 start. At the time of writing, R1 was still training and no model score of any
family had been seen. Baseline scores (B0/B1/B2) had been seen.
- **Water family (R3) is now runnable.** The reservoir-to-district map (`config/reservoir_command.yaml`) was
  checked on 26 Nov 2026. The user delegated the check. It was done against the Karnataka WRD annual reports,
  the Upper Krishna Project record and a secondary summary; the sources are listed in the file. Districts that
  could not be confirmed were removed (Shivamogga from Bhadra; Kodagu, Tumakuru, Ramanagara from the Cauvery
  group). Confirmed districts were added (Raichur to Upper Krishna, Bagalkote to Malaprabha). The official CADA
  page was unreachable, so a field check with an irrigation official is still welcome.
- **Ledger order.** The map check finished after R1, R2, R4 and R6 had been queued, so the order is
  R1, R2, R4, R6_final, then **R3 (+water)**, then **R5 (+arrivals)**. That is 6 runs, the protocol maximum.
  Each new family is tested against the best spec so far, with the same §6 admission rule.
- **Final spec.** If neither family is admitted, R6_final stays the record. If one or both are admitted, the
  last admitted trial run *is* the final spec. Training is deterministic (fixed seed), so a re-run would be
  identical and is not counted again. The shuffle test and the §8 gates are then re-run on that run.
- **Arrivals source.** S22 CEDA (Agmarknet quantities, Karnataka state level, daily 2003 →) replaces KMV.
  - Why: the KMV backfill is market-level and was incomplete at this point, while CEDA covers every crop from
    2003. That is more than 10 pre-test years, so the §5 condition holds.
  - Features:
    - `arr_4w_anom` = log(arrivals over the 4 ISO weeks ending Sunday t−1) − log(median of the same span in
      each of the previous 5 years, needing ≥3 years);
    - `arr_26w_anom` = the same over 26 weeks.
  - The 5-year norm limits drift from changes in how many markets report.
  - Prior −1, as in §5.
  - KMV is kept as a cross-check.
- **District weights, disclosed limitation.** Every v1 development run uses the same frozen file,
  `reports/storage/data/district_weights.csv`. This is the labelled S1 fallback (2021–2026 arrivals, used for
  geography only), because KMV was not built when features were computed.
  - What it touches: the weights only choose which districts' rain and reservoir water count for a crop. They
    contain no prices.
  - Why it matters: they still use post-2015 information.
  - Follow-up: a sensitivity check against KMV 2002–2014 weights will be reported. Changing the weights needs a
    new protocol version.

## Version 2 (26 Nov 2026): bug fix in the seasonal feature; the development ledger restarts
- **What was wrong.** For *training* rows, `b1_q50` (§5 "B1 seasonal ratio") was looked up in a table built
  from those same training rows, so each row's own outcome was inside its feature (target leakage in training).
  Test-time predictions never saw future data, so v1 scores are honest out-of-sample numbers. But the model was
  trained to over-trust a feature that is much weaker at test time. The code review found this on 26 Nov 2026.
- **Fix.** Training rows get the leave-one-year-out median of their (crop, ISO week, h) cell (one issue per
  ISO week per year, so it excludes exactly the row's own outcome). Test and live rows still use the full
  training table. A test checks it against a brute-force calculation.
- **v1 results stay reported.** R1 (price/season) scored pooled pinball 0.04138 vs B0 0.04288. R2 was stopped
  before it finished, and no score of it was seen. The v1 ledger is archived as `reports/storage/ledger_v1.csv`.
- **v2 ledger (≤6 runs), in the pre-registered order:**
  - R1 price/season;
  - R2 +rain;
  - R3 +water (checked map, v1.2);
  - R4 +MSP;
  - R5 +arrivals (CEDA, v1.2);
  - R6 = the final spec. Per v1.2 this is the last admitted trial (deterministic) plus the shuffle test and the
    gates, so it uses no extra training run.
- **Unchanged:** the admission rule, gates, cost grid, horizons, model settings, frozen district weights
  (v1.2 limitation) and the lockbox.
- **Release fixes found in the same review** (do not affect development scores):
  - live bands are calibrated from the run's raw out-of-sample predictions, exactly as in the backtest;
  - the §9 driver filter (2% share, stable sign in the last 3 monthly models, agreement with the §5 prior) is
    now applied;
  - crop and horizon inputs are left out of driver attribution;
  - partial weeks are never used as the base;
  - a stale feature cache is rebuilt;
  - an empty release is refused.

## Amendment v2.1 (26 Nov 2026, from the data audit, before any v2 model result)
Committed before the v2 ledger starts. No v2 training run had finished.
- **Availability dates made conservative (look-ahead fixes).**
  - **Copra:** the CACP row for crop year Y is the MSP for season Y+1. It was approved between late November
    of Y and early February of Y+1 (PIB releases cited in `assumptions.yaml`). It is now known from 31 March of
    Y+1. The v1 rule (31 Dec of Y−1) was about a year early.
  - **Rabi:** now known from 31 December of the crop year, not 31 October, because the 2015 and 2016 approvals
    came in November.
  - **Kharif:** stays 15 July; the latest approval seen was 4 July 2018.
  - **ONI:** now follows §4 as written (season end + 1 month + 9 days). The code had counted from the first day
    of the end month.
- **Constants not named in v1, now pre-registered as written in the code:**
  - **Rain:** trailing 20-year normal, needing ≥10 years, with a past season counted only if ≥90% of its days
    are present.
  - **Water:**
    - a crop needs ≥20% of its district weight inside command areas;
    - reservoir gaps are forward-filled ≤7 days;
    - capacity is the largest live storage seen so far;
    - the anomaly needs ≥5 past years;
    - sowing-decision dates are 31 Aug and 15 Dec (design).
  - **Calibration:** ≥30 matured predictions per horizon.
  - **ENSO tags:** ONI ±0.5 (the NOAA CPC threshold).
  - **Drivers:** at most 3 cards.
  - **Price features:** min_periods 26 (`pos52`) and 8 (`vol13`).
  - **MSP family:** `msp_gap` and `msp_yoy`. `msp_yoy` replaces §5's "next-year MSP announced" flag, which the
    CACP table cannot date.
- **Decision states.**
  - **WITHHELD** when a guard trips: no advice either way, per §6 "advice is withheld".
  - **RESEARCH_ONLY** when no horizon of the crop passed the gates.
  - **SELL_NOW** only from enabled horizons.
  - The farmer's offer gets the forecast **% change** of the state index. The v1 code compared their offer
    with index rupees (D77).
- **D1 episode unit.** It is crop × first-Monday issue month at state-index level, not crop × market × month,
  because the model and the release are index-level (D78).
- **Provenance and checks.**
  - Every run hashes all its inputs: prices, index, features, frozen weights, rain, reservoirs, MSP, climate
    and CEDA.
  - The frozen weights file is pinned by sha256 `8feeea31…`.
  - The purge check now asserts that every training label ends before the fold's first test issue.
  - New tests: walk-forward purge, and the leave-one-year-out median against brute force (ties and NaN).
- **Reservoir map status.** The file now records a *desk check delegated by the user* (`checked: true`) and
  `human_checked: false` until a person signs it off.

## Version 3 (27 Nov 2026): KMV index, model ensemble, crop-specific storage. Committed before any v3 result.
The v2 development result (D79) is final and stays reported. v3 changes the target data and the candidate models.
The gates (§8), the bootstrap, the lockbox boundary (windows ending ≥ 2025-12-01) and the cutoffs are unchanged.
No v3 model has been trained or scored when this is committed.

**§2 (series) replaced: KMV index** (`maaru/holdsell/index_v3.py`).
- **Data:** S21 Krishi Marata Vahini daily market × variety prices and arrivals, 2002 →. KMV matches S3b on
  617,959 market-day pairs (median difference 0%, 96% within 2%) and has 3+ markets in 105/105 recent weeks for
  20 crops (the S3b index had 0–75).
- **Weekly price:** the median daily modal per ISO week. Modal prices outside [min, max] are dropped.
- **Weekly outlier:** dropped when |log p − trailing 13-week median of the series| > log 2 (needs ≥4 earlier
  weeks).
- **Member:** observed at w and in ≥4 of the trailing 26 weeks.
- **Basis:** the trailing 26-week median of (log p − cross-sectional median), ≥4 earlier weeks.
- **Index:** the arrivals-weighted median of basis-adjusted log prices. Weights are the trailing 52-week arrivals,
  at least 1 q. It needs ≥3 members and nothing is interpolated.
- **Composition:** the index follows all varieties, weighted by arrivals. Its 13-week moves correlate 0.77–0.98
  with the v2 index for most crops (paddy 0.66, wheat 0.51); the difference is the variety mix.
- **Excluded:** bajra has too few KMV markets (2 of the last 104 weeks indexed). It is excluded from v3 advice
  and kept as research.

**Targets, horizons, issues:** as §3, on the v3 index. All candidates are compared on **first-Monday-of-month
issues** (the common subset). LightGBM still trains on all weekly issues.

**Candidates (ledger v3, ≤6 runs, `reports/storage/ledger_v3.csv`):**
- **V1:** LightGBM, v2 final spec (price + season + MSP).
- **V2:** V1 + KMV arrivals, admitted by the §6 family rule:
  - `arr_kmv_4w`: log(arrivals over the last 4 weeks) − log(median of the same weeks in the previous 5 years);
  - `arr_kmv_season`: the same for the season-to-date sum since the crop's last 1 June.

  The 5-year norm needs ≥3 years.
- **V3:** AutoETS per crop (`statsforecast`, Apache-2.0).
  - Fitted on the weekly log index up to the issue week and refitted at each monthly cutoff.
  - Quantiles 0.1/0.25/0.75/0.9 come from its 80% and 50% prediction intervals.
  - Each window quantile is the median of the weekly quantile over the window weeks.
- **V4:** Chronos-2 zero-shot (S26, revision `29ec376`), context = weekly log index to the issue week, the same
  window rule.
- **V5:** TimesFM 2.5 zero-shot (`google/timesfm-2.5-200m-pytorch`, Apache-2.0, revision pinned in the manifest),
  the same rule.
- **V6:** ensemble. A quantile-wise weighted mean of V1 or V2 (whichever is admitted), V3, V4 and V5.
  - Weights per horizon ∝ 1 / (trailing 3-year pinball loss on outcomes matured before the cutoff).
  - Equal weights until 30 matured outcomes exist.
  - Then the §6 conformal calibration.

**Foundation-model caveat:** V4 and V5 were pretrained on data up to 2025, so their development scores may be
optimistic. They are reported with that label. The lockbox is the clean test.

**Final spec:** the candidate with the lowest pooled development pinball on first-Monday issues, if it beats B0.
The §8 gates are run on it. The lockbox scores every frozen candidate once; only the final spec's slices can be
enabled.

**§7 storage economics: crop-specific.**
- Loss per month and the maximum hold come from sourced per-crop entries (`assumptions.yaml storage_loss.*`,
  `storage_crops.yaml`). Unknown values stay `field_pending` and use the v2 grid.
- Onion holds are allowed only from rabi-harvest issues (Apr–Jul) up to 4 months. Kharif-harvest onion is allowed
  up to 1 month.
- **D1 rules (both pre-registered):**
  - (a) P10 hold as in §7;
  - (b) the seasonal rule: hold to the window with the largest B1 median gain when that gain is > 0 at the crop's
    costs.

  A slice is enabled under a rule only if that rule passes D1 at the crop's own costs. Rule (b) is compared with
  selling now.
- **Not changed after seeing results:** the cost values are fixed from their sources before the v3 decision
  backtest runs.
