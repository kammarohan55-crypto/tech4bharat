# Backtest protocol: how we prove Maaru-Mitra helps, using real data

This is the core of the pitch. It must be reproducible, leakage-free and honest. Anyone with the repo and the raw data files listed in `data/manifest.json` must be able to rerun it and get the same numbers. Changes from the first version are logged in `docs/DECISIONS.md` (D8–D19).

## 1. The question

> For a small farmer near Kolar with tomato ready to sell, or an onion farmer in a Karnataka onion belt, how many more rupees per quintal would they have taken home, **after transport, losses and other costs**, by following Maaru-Mitra instead of what they do today, or instead of just checking a price board? How often would they have ended up worse off? How much of a glut crash would they have avoided?

## 2. Simulated farmers on real geography and real market days

- **Villages:** sample real villages (OSM `place=village`, with coordinates) in the target districts. Tomato: Kolar and Chikkaballapur districts. Onion: districts around the top onion mandis found in P1. Use a fixed random seed and store the list in `reports/backtest/<run_id>/villages.csv`. Target 30–60 villages per crop.
- **Home mandi:** the nearest mandi by road (OSRM) that reports the crop reliably. This is "what farmers do today" (supported by the UAS Kolar study: commission agents at the local APMC arrange most transport).
- **Harvest/decision days:** every trading day in the test period on which the home mandi reports the crop.
- **Quantity:** a declared parameter (e.g. 50 crates of tomato; 20 quintals of onion). Headline results are reported **per quintal**, so the quantity matters only for per-trip rupee figures and for the solo transport scenario. Label those figures "for an illustrative 50-crate trip".

## 3. Policies compared

| Code | Policy | Represents |
|---|---|---|
| **B0** | Sell at the home mandi on the decision day | Status quo |
| **B1** | Choose the reachable mandi with the best **yesterday's** modal price minus transport; sell on the decision day | A farmer with a price-SMS or price-board app (information only, no forecast, no loss, cost or risk logic) |
| **B2** (onion only) | **MM restricted to sell-day offset 0**: same forecasts, costs and risk rule, but no holding (D10) | Isolates the value of the storage/hold decision |
| **MM** | Maaru-Mitra decision engine (F5 with F2 costs, F3 forecasts, risk rule) | Our product |
| **OR** | Hindsight best option (knows realised prices) | Upper bound only. **Never** presented as achievable |

- Comparing against **B1** is essential. It shows what we add beyond price information, which the research says narrows gaps only modestly.
- **Choosing vs realising (D11).** Each policy *chooses* with its own information, as above. Every policy's *realised* outcome is computed the same way: the actual modal price through the full F2 cost model.

## 4. Walk-forward, no look-ahead

- **Data availability rule:** a decision made on day D may use rows dated **≤ D−1** only.
- **Training windows:** expanding window from the first S1 date (2019), retrained at the start of every month in the test period. Each monthly model may use data up to the last day of the previous month. Within the month, features update daily, still using only data up to D−1.
- **Test period (D8):**
  - It starts `backtest_periods.test_start` (2023-01-01) and ends on the last full month with S1 arrivals, currently Oct 2025. If P1 finds that S5 extends arrivals, the end moves to the last such month.
  - The **lockbox** is the final `backtest_periods.lockbox_months` (6) months of the test period. We evaluate it **once**, after all tuning is done.
  - The end date and lockbox are written to `assumptions.yaml` at the end of P1, **before any model is trained**, and are not changed after that.
- **Recent price-only check (D9):** B0, B1 and OR also run from the end of the test period to the latest S3b date. These need prices only. Reported separately, as "the opportunity still exists in 2026".
- **Hyperparameter tuning:** only on the period before the test period, never on the test months.
- **Leakage tests (must exist and pass):**
  1. For every feature row for date D, the maximum source date used is ≤ D−1 (assert in code).
  2. Shuffle test: train on targets shuffled in time. Performance must collapse to baseline; if it doesn't, there is leakage.
  3. Scalers, encoders and target statistics are fit inside each training window only.
  4. The realised price of the chosen option is never used in choosing it (OR is the only exception, and it is reported separately).
  5. **Target purge (D13):** every training row's *target* date is ≤ the training cutoff. This matters for multi-day horizons (onion up to 30 days).
  6. The price-response model used in adoption sensitivity (§7c) is fit on the training window only.

## 5. Realised outcome for each decision

- The realised net comes from the **actual modal price** of the chosen mandi on the chosen sell day, from the data, put through the F2 cost model with the same assumptions as at decision time.
- **Missing realisation** (the chosen mandi has no report that day) counts as a **failed trip (D12)**:
  - the farmer pays a wasted round trip to that mandi (2 × the one-way transport band);
  - then sells at the home mandi on its next reporting day (one-way band, home's realised price that day);
  - transit loss applies to both legs.

  Report failed-trip counts separately. This penalises policies that pick unreliable mandis.
- **Modal vs actual received:** modal price is a market-wide central value. Individual farmers receive more or less depending on grade. State this limitation in every report, and use field data (§8) to measure the gap.

## 6. Metrics

**Decision value (headline):**
- Gain of MM over B0 and over B1, in ₹ per quintal: **median first**, then mean, P10 (worst decile) and P90.
- Share of decisions where MM ≥ B0. Share where MM is worse than B0 by more than ₹50/quintal (**downside frequency**).
- **Capture ratio (D17):** (MM − B0) / (OR − B0), the share of the hindsight-available gain that MM captures. Report it as a share; never present OR itself as achievable.
- **Glut-loss avoided (D17):** on decision days inside a glut event at the home mandi (modal falls ≥ `glut_warning.drop_threshold_pct` within `glut_warning.horizon_days`), MM − B0 median and mean, and the share of the B0 loss that MM avoided.
- Per-trip ₹ gain for the illustrative quantity, and per-farmer per-season totals (labelled illustrative).
- Breakdown by year, by season (glut vs normal months: `glut_warning.glut_month_arrivals_quantile`, D19) and by distance band.
- **Uncertainty:** block bootstrap over weeks (decisions in the same week are correlated), 1,000+ resamples, 95% CIs on mean and median gains.

**Forecast quality:**
- MAE and sMAPE of P50 at each horizon, against **persistence** (last modal price) and **seasonal-naive** baselines.
- Interval coverage (PICP) for P10–P90: target 80% ± 5 pp. Report mean interval width.
- Calibration plot per crop.

**Glut warning:** AUC, Brier score, precision at a fixed recall (e.g. 70%), and lead time in days.

## 7. Sensitivity grid (because some costs are field-pending)

Run the full backtest over the grid and report the headline as a **range**:

| Parameter | Values | Why |
|---|---|---|
| Transport scenario (D16) | **pooled**: 2015-16 band rates × 1.0, 1.5, 2.0; **solo**: field quotes ÷ illustrative crates (once `field/transport_quotes.csv` exists) | Band rates are stale and assume agent-pooled trucks |
| Commission % (applied equally at all mandis) | 0, 5, 10 | Not yet sourced |
| Onion storage loss %/month | 2, 5, 10 | Not yet sourced |
| Risk tolerance ₹/quintal | 0, 50, 100 | Design choice |

- **Hamali (D15)** is excluded from the backtest with a visible label. A uniform per-crate charge cancels exactly in every policy difference (it's paid on every crate sold, whatever the mandi). Absolute nets are labelled "before hamali". If field data shows hamali differs by mandi, it enters F2 per mandi and the label is removed.
- Once field data fills a parameter, add a "**field-calibrated central**" scenario and make it the headline. Keep the grid in the appendix.

## 7b. Break-even analysis (D14)

For every field-pending parameter that has no sourced grid, especially **transit loss % per distance band**, code computes the value at which MM's **median** gain over B0, and over B1, falls to zero. Example wording: "MM's gain over B0 survives unless extra transit damage exceeds X% of gross per extra distance band." X is computed, never typed. The table goes in `summary.md` and the evidence page. When field data arrives, compare the measured value to the break-even.

## 7c. Adoption sensitivity: "what if everyone uses it?" (D18, model-based simulation)

- Fit each mandi's price response to arrivals (log modal on log arrivals with day-of-week and month controls) **on the training window only**.
- For each adoption share s in `adoption_sensitivity.shares`, add s × cluster arrivals to the mandis MM chooses on each day, and shift their realised prices by the fitted response.
- Report MM's median gain over B0 and B1 at each s. This is labelled **model-based simulation** everywhere it appears.

## 8. Field validation (real farmers)

Using `field/farmer_interviews.csv`, for each interview with a known crop, mandi and sale date:
1. Look up the real modal price at that mandi on that date, and at reachable alternatives.
2. Report:
   - **price received vs modal** (the grade and negotiation gap);
   - **trader's quote vs modal**, where recorded;
   - **received vs best net alternative** that day (the "real gap").
3. Report n, median and range. Never extrapolate to "all farmers" without saying it is a small sample.

## 9. Outputs (every run)

`reports/backtest/<run_id>/` must contain:
- `config.yaml` (exact config, including assumptions snapshot), `git_commit.txt`, `data_snapshot.json` (sha256 of the input processed tables)
- `decisions.csv` (one row per farmer-day-policy: inputs, options considered, choice, forecast quantiles, realised net)
- `metrics.json`, `summary.md` (headline, CIs, capture ratio, glut-loss avoided, breakdowns, sensitivity table, break-even table, adoption sensitivity, limitations), charts as PNG/SVG
- `leakage_checks.json` (results of the leakage tests)

`reports/backtest/LATEST` points to the run the evidence page and pitch use.

## 10. Reporting rules

- Lead with the **median** and the **downside frequency**, not just the mean.
- Always show MM vs **B1**, not only vs B0.
- Never present OR as achievable. The capture ratio is the only place OR appears in the headline.
- Label every simulated or excluded item: "illustrative", "model-based simulation", "before hamali", "replay".
- If MM does not beat B1 meaningfully, say so. Then improve the model or reframe the claim (for example "Maaru-Mitra avoids X% of glut losses") based on what the data shows. **Don't massage the numbers.**
- Every number in the pitch deck links back to a file in `reports/`.
