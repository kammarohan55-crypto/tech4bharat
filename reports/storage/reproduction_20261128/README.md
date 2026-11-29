# F17 development reproduction, 28 November 2026

The 27 November state ensemble reproduced its archived first-Monday pooled pinball loss of **0.043100** across **13,668** realised outcomes. All **117** forecast gate classifications and every tested storage decision matched. The conservative rule held once in 2,676 episodes. The seasonal rule held 1,137 times in the same number of episodes. Neither passed the development decision gate.

## Evidence

The code ran in a clean, detached checkout of `1f0a152de3340c1dbfe06b026c4c64c782b751a3`. Its sparse working tree contained backend code, config, development reference CSVs and no lockbox directory. The parquet reader selected targets ending by 30 November 2025. Each training fold required the target window to end before that fold’s first test issue. The comparison used the original six ledger rows and no new model selection.

| Computation | First-Monday pooled pinball | Verification |
| --- | ---: | --- |
| B0 persistence | 0.047419196 | Fresh walk-forward baseline |
| B1 seasonal | 0.046489948 | Fresh walk-forward baseline |
| B2 previous year | 0.065438120 | Fresh walk-forward baseline |
| V1 LightGBM with prices, season and MSP | 0.044069420 | Refit all 129 scoreable monthly folds |
| V2 LightGBM with KMV arrivals added | 0.044141589 | Refit all 129 scoreable monthly folds |
| V3 AutoETS | 0.047761934 | Recalibrated and rescored the saved forecast for every fold |
| V4 Chronos-2 | 0.044061157 | Recalibrated and rescored the saved forecast for every fold |
| V5 TimesFM | 0.044956184 | Recalibrated and rescored the saved forecast for every fold |
| V6 ensemble | 0.043100250 | Recalculated all 3,028 weights, combined the four raw components, calibrated the intervals and scored the results |

V1 and V2 each produced 60,229 weekly forecast rows with 59,287 realised outcomes. Their all-week pooled losses were 0.043994605 and 0.044023389 respectively. Both matched every recorded crop/horizon score to within 1.2 × 10⁻¹⁶, including the first-Monday scores. V1’s five freshly fitted first-Monday raw quantiles matched every value in the earlier LightGBM cache exactly.

For each of the four ensemble components, concatenating the 131 previously restored individual fold files reproduced its saved aggregate exactly. These caches contain first-Monday issues. V1 and V2 used all weekly issues for their original calibration.

As an independent check, all three series models ran afresh for **5 January 2015**, the first development issue. The input index ended on the week of 29 December 2014. For 117 crop/horizon rows and 585 quantiles per model, maximum absolute log-price differences from the saved folds were 0 for AutoETS, 0.000000954 for Chronos-2 and 0.000001908 for TimesFM. The model files matched the clean checkout’s manifest. [Fresh first-fold results and model fingerprints](series.json)

The replay matched all recorded weight maturity counts. Maximum absolute weight difference was 0.000000096. F1 passed for 23 slices and F2 passed for 57. For each rule, the selected horizon matched for every episode. The largest difference in realised model gain per quintal was under ₹0.000000000002. Development decisions use state-index prices and the archived design cost grid.

[Machine-readable score, weight and decision comparisons](development.json) include row counts, numerical differences, package versions, cache digests and all ten verified development input fingerprints. Every candidate recorded the same ten files. The frozen assumptions SHA-256 matched `config/assumptions.yaml` at `3bdf637a5dfd75ef54a03c85d4d88b0e821722d5` with the original Windows line endings. The clean checkout used those exact bytes for storage decisions. The original model folders recorded a dirty working tree at `cfd2392`, which prevents identifying every original source-code byte from the Git stamp alone.

## Calibration timing

Changing the volatility fallback to use only information available through each issue moved the first-Monday pooled loss from 0.044069420 to 0.044070634 for V1 and from 0.044141589 to 0.044142540 for V2. V1 still has the lower loss. The corresponding all-week losses were 0.043995231 and 0.044023901. [Original and issue-time scores](development.json)

The frozen LightGBM code sometimes fills a missing or zero volatility value with a median taken across *all weekly issues in that monthly test fold*. Computing the same fallback with data available through the particular issue changes the scale for **413** realised development rows per candidate, including **139** first Mondays. The largest relative scale difference is 24.09%. This can change the V1 and V2 interval widths and their reported losses. It does not change their raw forecasts. The production candidate V6 incorporates raw first-Monday forecasts and calibrates on a single issue date per fold. Historical data were reconstructed using the stored source-availability rules. These results measure development performance and cannot establish prospective accuracy. [Independent timing check](scale_audit.json)

## Shuffled-label check

Using seed `20261126`, the diagnostic advanced the original random generator through all 131 monthly cutoffs and refit LightGBM on permuted training labels for all 129 scoreable folds. Across 59,287 realised weekly outcomes in 117 crop/horizon slices, the mean of the slice median-forecast errors (MAEs) was **0.131579024**. The freshly fitted B0 baseline yielded **0.130995342**. The original criterion required shuffled MAE to reach at least 98% of B0 MAE, or **0.128375435**. The measured result reproduced the recorded pass. The original summary archived the verdict alone. [Shuffle results](shuffle.json)

## Reproduction

Run from the project folder in PowerShell with the F17 Python environment. The paths below match this handoff. To prepare a new clean clone, give it a new directory name and run these steps. The sparse checkout selects only the reference files needed for development.

```powershell
$clone = "../.maaru-runtime/reproduction-1f0a152"
git clone --shared --no-checkout . $clone
git -C $clone sparse-checkout set --no-cone '/backend/' '/config/' '/.gitignore' '/reports/storage/ledger_v3.csv' '/reports/storage/20261127T*_model_V*/' '/reports/storage/20261127T052614Z_baselines/' '/reports/storage/data/district_weights.csv'
git -C $clone checkout --detach 1f0a152
```

Use the existing clone and fold directory to verify this handoff. Use an empty scratch/output path for fresh fits.

```powershell
$audit = "reports/storage/reproduction_20261128"
$clone = "../.maaru-runtime/reproduction-1f0a152"
$scratch = "../.maaru-runtime/repro-work"
$py = "../.maaru-runtime/forecast/Scripts/python.exe"
& $py "$audit/fit.py" --clone $clone --input-repo . --out "$scratch/fits"
& $py "$audit/replay.py" --clone $clone --input-repo . --scratch $scratch --fit-dir "$scratch/fits" --result "$scratch/development.json"
& $py "$audit/scale_audit.py" --clone $clone --input-repo . --result "$scratch/scale_audit.json"
& $py "$audit/series_spotcheck.py" --clone $clone --input-repo . --scratch $scratch --result "$scratch/series.json"
& $py "$audit/shuffle.py" --clone $clone --input-repo . --out "$scratch/shuffle"
& $py "$audit/shuffle.py" --clone $clone --input-repo . --out "$scratch/shuffle" --summarize "$scratch/shuffle.json"
```

The fit and shuffle runners resume completed fold files. Each supports independent shards using `--shards N --shard I`, with a distinct zero-based index for each process. The shuffle runner advances the seeded random generator at every original cutoff in every shard before deciding whether to fit, preserving the original permutation sequence. The cache-only scoring command omits `--fit-dir`.

## Manifest concurrency

The existing `backend/tests/test_manifest_and_redact.py::test_concurrent_adds_from_two_processes_lose_nothing` regression passed in 12 consecutive runs from the same clean checkout, using a fresh temporary manifest each time. All 480 expected entries survived concurrent registration by 24 writer processes.
