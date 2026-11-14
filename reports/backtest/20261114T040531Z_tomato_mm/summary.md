# Headline backtest: Maaru-Mitra vs status quo and price board (tomato)

Run `20261114T040531Z_tomato_mm`, forecasts `20261114T040253Z_tomato_forecast` (walk-forward; leakage fixes D55, D60). **Actual decision period 2023-01-01 → 2025-07-01** (decision days = days the home mandi reported (B0 needs that price); the standard Tomato/FAQ series under the pre-rename market names ends here in S3b). Lockbox Dec 2025 – May 2026 untouched (D50). 60 seeded villages; home = nearest eligible mandi; commission 5% (sensitivity value); ₹ per quintal. Provenance: config.yaml, git_commit.txt, data_snapshot.json.

| transport × | risk tol ₹/q | MM−B0 median | MM−B0 mean [95% CI] | worse than B0 by >₹50: price board / MM | MM−B1 mean [95% CI] | failed trips MM / B1 |
|---|---|---|---|---|---|---|
| 1 | 0 | 0.0 | 151.85 [118, 192] | 25.6% / 2.6% | 4.04 [-16, 24] | 681 / 8365 |
| 1 | 50 | 0.0 | 155.26 [121, 197] | 25.6% / 3.6% | 7.45 [-12, 28] | 856 / 8365 |
| 1 | 100 | 0.0 | 158.79 [124, 200] | 25.6% / 5.8% | 10.98 [-9, 31] | 1130 / 8365 |
| 1.5 | 0 | 0.0 | 135.29 [103, 174] | 24.9% / 2.4% | 45.53 [24, 67] | 568 / 7802 |
| 1.5 | 50 | 0.0 | 138.11 [105, 177] | 24.9% / 3.2% | 48.35 [28, 70] | 703 / 7802 |
| 1.5 | 100 | 0.0 | 139.81 [106, 179] | 24.9% / 5.3% | 50.05 [30, 71] | 983 / 7802 |
| 2 | 0 | 0.0 | 121.24 [91, 157] | 22.7% / 2.1% | 78.77 [56, 102] | 461 / 7177 |
| 2 | 50 | 0.0 | 123.05 [91, 161] | 22.7% / 2.9% | 80.58 [59, 103] | 612 / 7177 |
| 2 | 100 | 0.0 | 124.87 [93, 163] | 22.7% / 5.0% | 82.4 [61, 105] | 841 / 7177 |

**Reading:** Maaru-Mitra matches the price-board farmer's average gain over selling at home at today's transport rates (MM−B1 not significant at ×1.0) with far less risk: decisions worse than the status quo by more than ₹50/q fall from about 1 in 4 to about 3%, and failed trips fall ~90%. When transport is costlier (×1.5, ×2.0), MM also beats the price board (CIs above zero). Median gain is ₹0: on most days the home mandi is right and MM stays.

**Disclosures:** decision days are days the home mandi reported (needed for B0); the forecaster was iterated (v1→v3) while looking at development-period metrics, so these results are optimistic — the lockbox is the only clean test; modal prices, not prices received; before hamali and transit loss; 2015-16 transport bands × multiplier; commission assumed equal at all mandis; tomato held at most one day (no in-day spoilage); tomato only.