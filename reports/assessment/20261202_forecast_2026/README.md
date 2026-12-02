# 2026 out-of-sample check of the Store-tab price outlook

Source forecasts: `reports/storage/20261127T111722Z_lockbox/predictions_V6.parquet` (final spec V6, retrained
monthly on data before each issue date; `cutoff == issue` on every row; sale windows from Dec 2025). Base prices
from `data/processed/features_storage_v3.parquet`. Script: `.scratch/assess_2026.py` (workspace scratch).

- `predicted_vs_actual_2026.csv`: one row per crop × issue month (Jan–Sep 2026) × months ahead, in ₹/quintal:
  base, predicted middle, range (P10–P90), actual, errors of the model and of "price stays the same".
- `summary_by_horizon.csv`, `summary_by_crop_h1.csv`, `summary_by_crop_h3.csv`: typical error, share of forecasts
  closer than "no change", how often the range held, direction right on moves of 5% or more.
- `lockbox_model_vs_baselines.csv`: whole lockbox, V6 vs B0 (no change) and B1 (seasonal).
- Write-up: `reports/assessment/20261202_assessment.md` §1.
