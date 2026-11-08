# Baseline backtest: Tomato (2023-01-01 → 2025-10-31) — DRAFT (uncommitted code)

Run `20261107T151530Z_tomato_baselines`. 60 sampled villages (OSM, seeded), home mandi = nearest eligible by road (OSRM), 879 trading days, 40,411 decisions per scenario. Prices: S3b verified, variety 'Tomato', grade 'FAQ' (54,448 rows; 8,382 other-variety/grade rows excluded).

**What this measures:** ₹ per quintal gained by a price-board farmer (B1: best yesterday's price minus transport) over selling at the home mandi (B0), and the hindsight upper bound (OR, never achievable).

| transport × | commission % | B1−B0 median [95% CI] | B1−B0 mean [95% CI] | B1 worse > downside | failed trips | break-even transit loss % | OR−B0 median (upper bound) |
|---|---|---|---|---|---|---|---|
| 1 | 0 | 0.0 [0, 0] | 159.15 [113, 207] | 26.3% | 8556 | None | 60.0 |
| 1 | 5 | 0.0 [0, 0] | 146.55 [104, 192] | 25.6% | 8399 | None | 51.83 |
| 1 | 10 | 0.0 [0, 0] | 131.47 [91, 174] | 25.7% | 8382 | None | 40.33 |
| 1.5 | 0 | 0.0 [0, 0] | 102.58 [58, 150] | 24.7% | 7865 | None | 0.0 |
| 1.5 | 5 | 0.0 [0, 0] | 88.4 [46, 133] | 25.0% | 7837 | None | 0.0 |
| 1.5 | 10 | 0.0 [0, 0] | 74.55 [35, 117] | 24.6% | 7779 | None | 0.0 |
| 2 | 0 | 0.0 [0, 0] | 48.77 [5, 95] | 24.3% | 7461 | None | 0.0 |
| 2 | 5 | 0.0 [0, 0] | 41.26 [0, 85] | 22.7% | 7205 | None | 0.0 |
| 2 | 10 | 0.0 [0, 0] | 29.43 [-9, 72] | 22.6% | 7108 | None | 0.0 |

**Limitations (stated in every report):** modal prices, not prices actually received (grade/negotiation gap); **before hamali and before transit loss** (break-even column shows how much extra damage on farther trips would erase B1's median gain); transport uses 2015-16 band rates × multiplier; commission applied equally at all mandis (sensitivity values, not observed); mandi points are INTERIM OSM town points; test period is provisional (ends before the Nov-2025 market renames) until `backtest_periods.test_end` is frozen; MM (Maaru-Mitra) is not in this run — it arrives with the forecaster (P4) and decision engine (P5).
