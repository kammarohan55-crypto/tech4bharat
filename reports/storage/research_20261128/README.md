# November market and variety check

[market.json](market.json) records the responses from the running F17 production API for Sirsi Rashi arecanut, together with the bilingual 360-pixel browser checks. The issue week starts 23 November. The last complete price week starts 16 November. INR per quintal is the unit for every price. Calibration counts are historical sale windows at the named horizon.

The [weekly release](../20261128T063718Z_release/release.json) supplied the state price ranges. Its [input snapshot](../20261128T063718Z_release/data_snapshot.json) identifies the daily KMV observations, weekly index, pinned model weights and development predictions. Code revision `885f45f` contains the API and the pre-registered market method. From the local production service, the two read-only requests below reproduce the market and variety objects.

```text
GET /api/storage/market?crop=arecanut&market=SIRSI&variety=RASHI&release=20261128T063718Z_release
GET /api/storage/market?crop=arecanut&variety=RASHI&release=20261128T063718Z_release
```

The API deliberately returns HTTP 409 after the active release changes, so a selection cannot mix two weeks. For a historical replay in the restored checkout, call `market_result("20261128T063718Z_release", "arecanut", "SIRSI", "RASHI")` and `variety_result("20261128T063718Z_release", "arecanut", "RASHI")` from `maaru.holdsell.market`. Farmer advice continues to use the registered state-level decision rules.

## Independent paired model replay

The [crop-by-crop replay](paired-replay.json) ran both pinned foundation models again from the verified inputs using two CPU threads. Among the twenty crops with sufficient history, seventeen reproduced all four arms exactly after rupee rounding. Copra and dry chillies used identical feature bytes and differed by at most ₹1/q. Sesamum and turmeric again had insufficient history.

Paddy's first engineering pilot used arrivals from rows that passed the price filter. The final implementation counts reported nonnegative arrivals even when that row lacks a usable price. The [replayed paddy estimates](paddy-arrivals-replay.json) used the same 853-week price history. Both price-only arms reproduced exactly. The largest change across the five sale windows was ₹30/q for Chronos-2 with covariates and ₹9/q for TimesFM with covariates. Both November runs are outside the prospective scoring period. The published state ensemble is independently reproducible across all 13,911 rows and five quantiles.
