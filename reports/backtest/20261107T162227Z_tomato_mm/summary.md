# Headline backtest: Maaru-Mitra vs status quo and price board (tomato) — DRAFT (uncommitted code)

Run `20261107T162227Z_tomato_mm`, forecasts `20261107T161853Z_tomato_forecast` (walk-forward; leakage fixes D55, D60). **Actual decision period 2023-01-01 → 2025-07-01** (decision days = days the home mandi reported (B0 needs that price); the standard Tomato/FAQ series under the pre-rename market names ends here in S3b). Lockbox Dec 2025 – May 2026 untouched (D50). 60 seeded villages; home = nearest eligible mandi; commission 5% (sensitivity value); ₹ per quintal. Provenance: config.yaml, git_commit.txt, data_snapshot.json.

| transport × | risk tol ₹/q | MM−B0 median | MM−B0 mean [95% CI] | worse than B0 by >₹50: price board / MM | MM−B1 mean [95% CI] | failed trips MM / B1 |
|---|---|---|---|---|---|---|
| 1 | 0 | 0.0 | 149.67 [115, 189] | 25.6% / 2.9% | 1.86 [-18, 22] | 783 / 8365 |
| 1 | 50 | 0.0 | 152.86 [119, 193] | 25.6% / 3.9% | 5.05 [-14, 25] | 959 / 8365 |
| 1 | 100 | 0.0 | 155.58 [120, 197] | 25.6% / 6.2% | 7.77 [-11, 27] | 1248 / 8365 |
| 1.5 | 0 | 0.0 | 133.0 [100, 171] | 24.9% / 2.7% | 43.24 [23, 64] | 663 / 7802 |
| 1.5 | 50 | 0.0 | 135.66 [102, 174] | 24.9% / 3.4% | 45.9 [27, 66] | 803 / 7802 |
| 1.5 | 100 | 0.0 | 136.72 [103, 176] | 24.9% / 5.7% | 46.96 [28, 67] | 1102 / 7802 |
| 2 | 0 | 0.0 | 119.15 [88, 156] | 22.7% / 2.2% | 76.68 [55, 99] | 528 / 7177 |
| 2 | 50 | 0.0 | 120.84 [89, 158] | 22.7% / 3.1% | 78.37 [57, 100] | 672 / 7177 |
| 2 | 100 | 0.0 | 122.7 [90, 161] | 22.7% / 5.3% | 80.23 [60, 101] | 946 / 7177 |

**Reading:** Maaru-Mitra matches the price-board farmer's average gain over selling at home at today's transport rates (MM−B1 not significant at ×1.0) with far less risk: decisions worse than the status quo by more than ₹50/q fall from about 1 in 4 to about 3%, and failed trips fall ~90%. When transport is costlier (×1.5, ×2.0), MM also beats the price board (CIs above zero). Median gain is ₹0: on most days the home mandi is right and MM stays.

**Disclosures:** decision days are days the home mandi reported (needed for B0); the forecaster was iterated (v1→v3) while looking at development-period metrics, so these results are optimistic — the lockbox is the only clean test; modal prices, not prices received; before hamali and transit loss; 2015-16 transport bands × multiplier; commission assumed equal at all mandis; tomato held at most one day (no in-day spoilage); tomato only.