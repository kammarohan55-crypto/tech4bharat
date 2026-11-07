# Backtest protocol: how we prove Maaru-Mitra helps, using real data

This is the core of the pitch. It must be reproducible, leakage-free and honest. Anyone with the repo and the raw data files listed in `data/manifest.json` must be able to rerun it and get the same numbers.

## 1. The question

> For a small farmer near Kolar with tomato ready to sell, or an onion farmer in a Karnataka onion belt, how many more rupees per quintal would they have taken home, **after transport and other costs**, by following Maaru-Mitra instead of what they do today? How often would they have ended up worse off?

## 2. Simulated farmers on real geography and real market days

- **Villages:** sample real villages (OSM `place=village`, with coordinates) in the target districts. Tomato: Kolar and Chikkaballapur districts. Onion: districts around the top onion mandis found in Phase 1. Use a fixed random seed and store the list in `reports/backtest/<run_id>/villages.csv`. Target 30–60 villages per crop.
- **Home mandi:** the nearest mandi by road (OSRM) that reports the crop reliably. This is "what farmers do today" (supported by the UAS Kolar study: commission agents at the local APMC arrange most transport).
- **Harvest/decision days:** every trading day in the test period on which the home mandi reports the crop.
- **Quantity:** a declared parameter (e.g. 50 crates of tomato; 20 quintals of onion). Headline results are reported **per quintal**, so the quantity matters only for per-trip rupee figures. Label those figures "for an illustrative 50-crate trip".

## 3. Policies compared

| Code | Policy | Represents |
|---|---|---|
| **B0** | Sell at the home mandi on the decision day | Status quo |
| **B1** | Sell at the reachable mandi with the best **yesterday's** modal price minus transport, on the decision day | A farmer with a price-SMS or price-board app (information only, no forecast, no cost or risk logic) |
| **B2** (onion only) | Always sell on the decision day, at the B1 choice | Information but no storage decision |
| **MM** | Maaru-Mitra decision engine (F5 with F2 costs, F3 forecasts, risk rule) | Our product |
| **OR** | Hindsight best option (knows realised prices) | Upper bound only. **Never** presented as achievable |

Comparing against **B1** is essential. It shows what we add beyond price information, which the research says narrows gaps only modestly.

## 4. Walk-forward, no look-ahead

- **Data availability rule:** a decision made on day D may use rows dated **≤ D−1** only.
- **Training windows:** expanding window, retrained at the start of every month in the test period. Each monthly model may use data up to the last day of the previous month. Within the month, features update daily, still using only data up to D−1.
- **Test period:** the most recent 2–3 full years for which we have real data (decide in Phase 3 from the coverage report), e.g. Jan 2023 onwards. Hold out the final 6 months as a **lockbox** that we evaluate **once**, after all tuning is done.
- **Hyperparameter tuning:** only on the period before the test period, never on the test months.
- **Leakage tests (must exist and pass):**
  1. For every feature row for date D, the maximum source date used is ≤ D−1 (assert in code).
  2. Shuffle test: train on targets shuffled in time. Performance must collapse to baseline; if it doesn't, there is leakage.
  3. Scalers, encoders and target statistics are fit inside each training window only.
  4. The realised price of the chosen option is never used in choosing it (OR is the only exception, and it is reported separately).

## 5. Realised outcome for each decision

- The realised net comes from the **actual modal price** of the chosen mandi on the chosen sell day, from the data, put through the F2 cost model with the same assumptions as at decision time.
- **Missing realisation** (the chosen mandi has no report that day): count it as a **failed trip**. The farmer sells at the home mandi on the next reporting day and pays the wasted transport both ways. Report failed-trip counts separately. This penalises policies that pick unreliable mandis.
- **Modal vs actual received:** modal price is a market-wide central value. Individual farmers receive more or less depending on grade. State this limitation in every report, and use field data (§8) to measure the gap between what farmers actually received and the modal price.

## 6. Metrics

**Decision value (headline):**
- Gain of MM over B0 and over B1, in ₹ per quintal: mean, median, P10 (worst-decile) and P90.
- Share of decisions where MM ≥ B0. Share where MM is worse than B0 by more than ₹50/quintal (downside frequency).
- Per-trip ₹ gain for the illustrative quantity, and per-farmer per-season totals (labelled illustrative).
- Breakdown by year, by season (glut vs normal months, defined from arrivals) and by distance band.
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
| Transport multiplier on the 2015-16 band rates | 1.0, 1.5, 2.0 | Rates are stale |
| Commission % (applied equally at all mandis) | 0, 5, 10 | Not yet sourced |
| Onion storage loss %/month | 2, 5, 10 | Not yet sourced |
| Risk tolerance ₹/quintal | 0, 50, 100 | Design choice |

Once field data fills a parameter, add a "**field-calibrated central**" scenario and make it the headline. Keep the grid in the appendix.

## 8. Field validation (real farmers)

Using `field/farmer_interviews.csv`, for each interview with a known crop, mandi and sale date:
1. Look up the real modal price at that mandi on that date, and at reachable alternatives.
2. Report **price received vs modal** (the grade and negotiation gap) and **received vs best net alternative** that day (the "real gap").
3. Report n, median and range. Never extrapolate to "all farmers" without saying it is a small sample.

## 9. Outputs (every run)

`reports/backtest/<run_id>/` must contain:
- `config.yaml` (exact config, including assumptions snapshot), `git_commit.txt`, `data_snapshot.json` (sha256 of the input processed tables)
- `decisions.csv` (one row per farmer-day-policy: inputs, options considered, choice, forecast quantiles, realised net)
- `metrics.json`, `summary.md` (headline, CIs, breakdowns, sensitivity table, limitations), charts as PNG/SVG
- `leakage_checks.json` (results of the leakage tests)

`reports/backtest/LATEST` points to the run the evidence page and pitch use.

## 10. Reporting rules

- Lead with the **median** and the **downside frequency**, not just the mean.
- Always show MM vs **B1**, not only vs B0.
- Never present OR as achievable.
- If MM does not beat B1 meaningfully, say so. Then improve the model or reframe the claim (for example "Maaru-Mitra avoids X% of glut losses") based on what the data shows. **Don't massage the numbers.**
- Every number in the pitch deck links back to a file in `reports/`.
