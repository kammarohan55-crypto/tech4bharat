# Headline backtest: Maaru-Mitra vs status quo and price board (tomato) — DRAFT (uncommitted code)

Run `20261107T154057Z_tomato_mm`, forecasts `20261107T153738Z_tomato_forecast` (walk-forward, leakage-fixed D55). Development period 2023-01-01 → 2025-11-30; lockbox Dec 2025 – May 2026 untouched (D50). 60 seeded villages, home = nearest eligible mandi, commission 5% (sensitivity value), ₹ per quintal.

| transport × | risk tol ₹/q | MM−B0 median | MM−B0 mean [95% CI] | MM worse than B0 by >₹50 | MM−B1 mean [95% CI] | failed trips MM / B1 | MM moved |
|---|---|---|---|---|---|---|---|
| 1 | 0 | 0.0 | 149.76 [115, 189] | 2.9% | 1.95 [-18, 22] | 784 / 8365 | 23% |
| 1 | 50 | 0.0 | 152.93 [119, 193] | 3.9% | 5.12 [-14, 25] | 961 / 8365 | 26% |
| 1 | 100 | 0.0 | 155.66 [120, 197] | 6.2% | 7.85 [-11, 28] | 1250 / 8365 | 31% |
| 1.5 | 0 | 0.0 | 133.05 [100, 171] | 2.7% | 43.29 [23, 64] | 664 / 7802 | 20% |
| 1.5 | 50 | 0.0 | 135.73 [102, 174] | 3.4% | 45.96 [27, 66] | 804 / 7802 | 23% |
| 1.5 | 100 | 0.0 | 136.79 [103, 176] | 5.7% | 47.03 [28, 67] | 1103 / 7802 | 26% |
| 2 | 0 | 0.0 | 119.16 [88, 156] | 2.3% | 76.7 [55, 99] | 529 / 7177 | 18% |
| 2 | 50 | 0.0 | 120.86 [89, 158] | 3.1% | 78.39 [57, 100] | 673 / 7177 | 20% |
| 2 | 100 | 0.0 | 122.74 [90, 161] | 5.3% | 80.27 [60, 101] | 947 / 7177 | 23% |

**Reading (honest):** Maaru-Mitra matches the price-board farmer's average gain over selling at home at today's transport rates (MM−B1 not significant at ×1.0) but with far less risk: decisions worse than the status quo by more than ₹50/q fall from about 1 in 4 (price board) to about 3%, and failed trips fall by about 90%. When transport costs are higher (×1.5, ×2.0), MM also beats the price board in money (+₹43 and +₹77/q, CIs above zero). The median gain is ₹0 because on most days the home mandi is the right choice and MM stays.

**Limitations:** modal prices, not prices received; before hamali and transit loss; 2015-16 transport bands × multiplier; commission assumed equal at all mandis; tomato only; tomato held at most one day (no in-day spoilage modelled); development period, not the lockbox.