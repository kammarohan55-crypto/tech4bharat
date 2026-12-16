# F17 demonstration and evidence audit

28 November 2026. [Play the three-minute demonstration](maaru-mitra-demo-2026-11-28.mp4).

The recording follows the local production app from Kannada intake to a dated price comparison, a paddy storage decision and an assisted café case. English narration, chapter text and selectable English captions accompany actual browser footage. The example cases ran in a separate local database without provider credentials. Both cases ended with the farmer choosing **Decide later**.

## Running order

| Time | Screen and evidence |
| --- | --- |
| 0:00–0:15 | Kannada intake, English toggle and consent prompt for voice processing. The recording uses text and an English narration track. |
| 0:15–0:33 | The 28 November tomato board compares Chamarajanagar with Ramanagara. The two same-grade, same-day quotes are still provisional. |
| 0:33–1:07 | Store opens the paddy index and its January forecast range. The UI displays the research warning. |
| 1:07–1:24 | A 50 kg bag lookup retrieves published CWC rents for non-basmati paddy. |
| 1:24–1:43 | Storage consent, research-only outcome and the farmer’s decision to defer. |
| 1:43–2:17 | The café example uses four tomato crates, the public village of Devara Guttahalli and a 5% commission sensitivity. The case finds no reachable mandi with a recent eligible quote. Partner transactions are labelled MOCK. |
| 2:17–2:48 | The Evidence tab compares three transport scenarios. The narration interprets the 1× tomato result against both home sale and the price board. |
| 2:48–3:00 | The 22-crop pilot has 112 pending windows. The first closes on 24 January 2027. |

## Source checks

| Claim | Independent check |
| --- | --- |
| Tomato price spread | The archived 09:01:31 UTC government response contains two records for the Tomato variety, Local grade, dated 28 November. Chamarajanagar APMC reported ₹3,200/q and Ramanagara APMC ₹3,000/q. The ₹200/q difference excludes transport, commission and loss. The local file is `data/raw/s3/live_2026-11-28T090131Z/karnataka_sorted_commodity_keyword_offset_0000000.json`, SHA-256 `24c78c6f5a6ae56a43a66986398efc46cec5f698019e731dacd48beda3be3afe`. [Data source register](../../docs/DATA_SOURCES.md) |
| Paddy outlook and pilot | The release records ₹3,245/q for the week of 16 November. Its 28 December–24 January window has P10/P50/P90 of ₹3,014/₹3,202/₹3,483 per quintal. Counting the released windows gives 112 across 22 crops. Every released forecast horizon has the research designation. The score file records 112 pending and zero matured, and its release hash matches the release bytes. [Published release](../storage/20261128T063718Z_release/release.json) · [Score record](../storage/live/2026-11-23.scores.json) |
| Warehouse list price | The official circular places Tumkur and Davangere in category 780 on PDF page 11. Page 30 gives 959 paise per bag per month, including insurance, for non-basmati paddy above 35 kg and up to 50 kg. Two 50 kg bags equal one quintal, giving ₹19.18/q/month. Both API records match. The circular runs through 31 March 2027. Taxes, extra services, rebates and availability depend on the arrangement. [CWC FY 2026–27 tariff, Annexes I and II](https://cewacor.nic.in/Docs/REVISEDstorageTARIFFFY2627.pdf) · [Project cost evidence](../data/f17_public_cost_evidence.md) |
| Historical performance | The pinned tomato metrics contain 40,411 simulated decisions in the base scenario, with 60 seeded villages. Reported mean gain versus home was ₹151.85/q, 95% CI ₹117.61–191.56, and the median was ₹0. Versus the price board the mean was ₹4.04/q, 95% CI −₹16.29 to +₹24.27. The published one-decimal shares losing more than ₹50/q against home were 25.6% for the board and 2.6% for the app. Failed trips were 8,365 and 681 respectively. These are development-period results for 1 January 2023–1 July 2025 using modal prices, 2015–16 transport bands, equal commission and a zero risk-tolerance scenario. Hamali and transit losses are excluded. [Run summary](../backtest/20261114T040531Z_tomato_mm/summary.md) · [Metrics](../backtest/20261114T040531Z_tomato_mm/metrics.json) · [Input fingerprints](../backtest/20261114T040531Z_tomato_mm/data_snapshot.json) |
| Decision integrity | The café case used a cached, attributed OSRM response. The case log records consent, a matched village, zero eligible options and deferral. The storage case retained its research designation. No financial action was executed. A capture-time check found that a numeric-only commission filter hid all historical scenarios. After the fix, the live Evidence API returned all three zero-tolerance transport rows and matched the pinned JSON exactly. [Agent flow](../../backend/maaru/agent/graph.py) · [Evidence API](../../backend/maaru/api/main.py) |

Four targeted tests passed covering future-price/arrivals/MSP invariance, strict forecast target ordering, weekly-index cutoff and historical analog selection. The pinned tomato forecast’s shuffle control reports collapse to baseline. This audit checked the saved run and its API presentation. [Forecast metrics](../forecast/20261114T040253Z_tomato_forecast/metrics.json)

## Playback and scope

The MP4 is 5,303,750 bytes, SHA-256 `b8e05067648881813384a93da0096cc99041e748dec45bcbc64ce5ee988b44e6`. A full H.264/AAC decode completed without errors. The stream contains 4,320 frames at 24 fps, 1600 × 900 pixels, and 180.00 seconds of audio. Each of the eleven decoded chapter samples matched its source composition. English captions are embedded as a separate subtitle track.

The three-minute script in SPEC §9 also envisages a consenting farmer interview, a recorded Kannada voice note, historical glut-day replay, partner cancellation and re-planning, and field-calibrated business figures. This recording demonstrates the working paths listed above. A phone check, native Kannada review, warehouse availability, farmer income and adoption remain field questions. The days-ahead glut warning is withheld from farmers. The separate F17 pilot still awaits its first observed outcome. [Demo specification](../../docs/SPEC.md) · [Pilot method](../../docs/F17_PROTOCOL.md)
