# F17 work log

## Handoff and weekly forecasts

- Checked out `f17-hold-or-sell` at `e898f25` and ran the API and frontend locally. Installed the compatible Sentry 2.x SDK. Verified the tomato price board, schemes and Store endpoints.
- Verified 5,349 files against the original raw manifest. All present files matched. The supplied handoff omitted 8,073 raw KMV pages and one Laboro photo archive. Checked both manual ZIPs, the case databases and all 17 processed tables. Downloaded and verified the two pinned forecasting models.
- Replayed four frozen V6 components and restored both prediction Parquets, each with 13,911 rows and 13,668 observed targets. Compared the replay with the recorded scores, weights and 761 published forecasts. The maximum difference after rounding was ₹1 per quintal.
- Built and ran the weekly refresh. The 28 November release verified 54 reports, preserved history back to 2002 and served 112 research-only windows across 22 crops. Verified all windows through the frontend API proxy and confirmed a repeat run reused the same issue. Scheduled Mondays at 08:00 India time on the local machine.
- Verification at this milestone included 211 backend tests, four frontend tests, a production frontend build and backend lint. [Weekly release](reports/storage/20261128T063718Z_release/release.json)

## Five priorities · 28 November 2026

| Part | Status and evidence |
| --- | --- |
| 1. Live forecasts | Registered [protocol v4](docs/F17_LIVE_PROTOCOL.md) in commit `7d307f2` before any live outcome matured. Added weekly scoring with first-observed outcomes, immutable seasonal comparisons, adaptive 50% and 80% intervals, and a persistent switch after 26 consecutive weeks of worse pinball loss than B1. Future issues also archive LightGBM and the eligible seasonal storage decisions. The [pilot scoring record](reports/storage/live/2026-11-23.scores.json) has 112 pending windows and zero mature outcomes. Earliest scoring date is 25 January 2027, contingent on sufficient observed index weeks. |
| 2. Field cost evidence | Deferred at the team's request. Warehouse rent, mandi handling charges, commissions and crop losses still need dated local evidence. Unknown values remain explicit. |
| 3. Farmer and café cases | Both open the storage case form in English and Kannada. Storage inputs enter the case after consent. The server enforces the research and storage limits, verifies the release again at approval and binds mock financial approvals to their own steps. A retried reservation approval cannot also approve a pledge draft. |
| 4. Validation | Reproduced the [market and crop audit](reports/data/f17_handoff_audit.md). There are 201 rename candidates for the four crops. The earlier 109 covered tomato and onion. All 12 interim map points match their OSM source records. Human market-identity confirmation, physical-phone speech tests, native Kannada review and crop-specific costs for onion, potato and beans are deferred. Net farmer gains for these crops remain unverified. |
| 5. F17 delivery | Protocol and implementation are on the feature branch. The submission branch is frozen through 30 November. A merge into main is a separate, later team decision. |

## Verification

- The complete backend suite passed 221 tests. Regression cases cover maturity dates, sparse reporting, point-in-time B1, unchanged first-vintage scores, forecast fingerprint changes, 26-week gaps, adaptive intervals, the seasonal guard, consent, disabled reservations and separate financial approvals.
- All four frontend tests and the production TypeScript/Vite build passed. In the running app, the English farmer case reached the research-only decision and closed on **Decide later**. The café opened the Kannada storage form. The further Kannada consent click was interrupted by the browser tool's credit limit. Physical-device and native-language checks remain deferred.
- Re-ran `hold score` and `hold refresh` against the November archive. The second refresh reused the published release. The archived pilot was issued from the working tree at `e898f25`; its original provenance file retains that fact.
