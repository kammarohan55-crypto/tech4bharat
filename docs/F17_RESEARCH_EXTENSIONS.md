# F17 research extensions · registered 28 November 2026

These additions implement sections 4–9 of the F17 protocol alongside the frozen state release. Agricultural advice, the development ledger, the lockbox and the registered v4 comparison retain their existing rules.

## Market and variety

Use the exact reported market and variety and INR/quintal KMV observations for the complete week preceding the issue. Require the release's verified daily and index snapshots. Use the v3 weekly price validity and trailing outlier rules. The market basis is the log weekly member price less the log state index. Estimate calendar-month median bases on the earlier history and fit one lag to the deseasonalised observations using only consecutive weeks. Bound the coefficient to [0, 1] for mean reversion. Require at least one year of consecutive-week pairs and at least four earlier observations in the target calendar month. Recursively project each of the four sale weeks and use their median basis.

Centre each published state band on the projected market basis. For each horizon compute widening-only 50% and 80% conformal corrections from the last three development years of matured first-Monday state forecasts, transformed to market forecasts using only information available at each historical issue. Use the finite-sample order statistic and at least 30 matched sale windows for that market, variety and horizon. Use the frozen development daily and index data for these matches. Withhold a horizon with insufficient calibration. Absolute rupee bands are research estimates. The pilot uses a retrospectively assembled snapshot and cannot contribute a prospective score for these extensions.

For variety indices use the same v3 index construction independently for each exact KMV variety label, requiring three eligible members. Show the last complete issue week only. Human-reviewed groupings may later combine aliases. Keep separate labels until that review.

## Covariate experiment

For both pinned foundation models compare price-only with the same price series plus known annual calendar sine and cosine, and log weekly arrivals published by the issue. Only contiguous complete matched histories with at least 60 weeks enter. Use no future arrivals. Use the same crop, horizon, context and issue in each pair. Use the existing 48-week path and four-week sale-window target. The November pilot is an engineering replay only. Freeze prospective inputs and predictions before sale windows open. Compare paired pinball and coverage after 52 matured issues per crop/horizon. The v4 candidate and model weights remain frozen.

Implementation detail recorded before running either covariate model: TimesFM requires every dynamic regressor over the full forecast horizon. Use the log of one plus reported arrivals lagged by 48 weeks (the maximum forecast path) at each weekly step in both models. All of these arrivals have already been reported by issue, including over the forecast horizon. For crops with a published MSP, include the primary crop price floor as of each historical week and carry the already announced value over the future path. Skip unavailable inputs or issues and record why.

## Policy and public context

Curate dated official notifications by affected crop. Withhold storage advice from notification day through day 55 inclusive. Curated historical events are labelled as hindsight selections. Compare their four-week realised log-index change with the seasonal B1 median estimated only from completed windows in earlier years. Exclude missing or incomplete windows and report sample size. An event comparison describes association only. Reference data on central-pool stocks and district area and production must carry the original period, unit and release date or a labelled availability assumption. Rain and reservoir admission requires the reviewed command map in the handoff.

## Correction for future multi-issue calibration

The independent development replay identified a volatility fallback that used later observations within the same monthly test fold in V1 and V2. For new runs compute a missing current volatility using only positive, finite values available by that issue in the same fold and horizon. Keep the original unit-scale fallback when none are available. Historical calibration offsets may use all rows whose target windows matured before the cutoff. Retain the original ledger, reproduction checkout, gates and V6 releases. Test invariance to changes in later weekly observations and equivalence on single-issue folds before using the correction.
