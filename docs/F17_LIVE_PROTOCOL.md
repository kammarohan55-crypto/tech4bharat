# F17 prospective evaluation, protocol v4

Registered on 28 November 2026 before the first weekly sale window opened. The v3 lockbox stays closed to further model selection. This protocol governs research comparisons and cannot enable advice automatically.

## Forecast comparison

Include all weekly issues dated on or after 1 December 2026 with a recorded publication before the first day of the sale window. Freeze five LightGBM quantiles from the v3 ensemble's admitted LightGBM component at issue. Use its existing feature list, parameters and training cutoff with no additional tuning or calibration. Compare with the published V6 quantiles and B1 on paired observations. Report mean five-quantile pinball loss in log price, absolute log median error and empirical 50% and 80% coverage by crop and horizon. Report the sample count for each comparison. Review after 52 distinct weekly issues per slice have matured. A lower mean pinball than both comparators is the criterion for advancing LightGBM to independent validation. Farmer eligibility still requires the v3 economic and coverage gates.

## Seasonal decision candidate

Use the first Monday issue of each month for dry chillies, potato and April–July onion. At issue, among horizons permitted by the v3 storage limits, choose the largest strictly positive B1 median net gain whose P25 net gain is also positive. Break ties toward the shorter hold. Otherwise sell now. Keep the v3 crop costs and central cost-grid scenario, labelled as such. Score realised gains per starting quintal against selling now. Publish the number of decisions and holds, mean and median gain, and the share of holds with negative realised gain. Review under v3 D1 including its minimum 30 independent monthly episodes and 20% false-hold ceiling. Field validation of cost assumptions remains necessary to make farmer income claims.

## Weekly feedback

Use the first archived, dated weekly index available after the complete 28-day sale window for which at least three of the four Monday observations exist. Freeze this first outcome vintage even if KMV later revises history. Evaluate the rounded price bands as seen by users and freeze B1 on the same rupee scale. The 28 November pilot may supply operational feedback but is outside the v4 comparison.

For each crop, horizon and interval maintain adaptive miscoverage, starting at 0.20 and 0.50. In order of first observation, update by 0.005 times (target miscoverage minus the miss indicator), bounded to [0,1]. Use the resulting coverage level in the original finite-sample residual quantile for subsequent issues. At crossed endpoints preserve the median and nest both bands. Turn a slice off permanently when the mean paired published pinball exceeds B1 over 26 consecutive issued weeks with observations. A gap restarts this comparison. Research slices can accumulate evidence. No feedback rule promotes them.
