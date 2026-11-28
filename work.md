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
| 5. F17 delivery | Committed the protocol at `7d307f2` and implementation at `6d62a8c`. GitHub returned HTTP 403 for the push because the signed-in account lacks write access. The owner can fast-forward F17 from the Git bundle below. The submission branch is frozen through 30 November. A merge into main is a separate, later team decision. |

## Verification

- The complete backend suite passed 221 tests. Regression cases cover maturity dates, sparse reporting, point-in-time B1, unchanged first-vintage scores, forecast fingerprint changes, 26-week gaps, adaptive intervals, the seasonal guard, consent, disabled reservations and separate financial approvals.
- All four frontend tests and the production TypeScript/Vite build passed. In the running app, the English farmer case reached the research-only decision and closed on **Decide later**. The café opened the Kannada storage form. The further Kannada consent click was interrupted by the browser tool's credit limit. I exercised both languages through the live frontend API proxy, including a Kannada explanation, consent, a research-only choice and closure without booking. Switching the interface language now preserves the current crop and case. Physical-device and native-language checks remain deferred.
- Re-ran `hold score` and `hold refresh` against the November archive. The second refresh reused the published release. The archived pilot was issued from the working tree at `e898f25`; its original provenance file retains that fact.
- Backend lint, configuration validation and the staged Git whitespace check passed. Checked all 35 staged implementation files for local credential values and credential-bearing URLs. Verified the Git-staged release and B1 comparison against their recorded SHA-256 digests.
- Replayed the real ensemble for paddy from the frozen weekly inputs in an isolated output directory. Across all five horizons, every published price quantile matched the pilot exactly (maximum difference ₹0/q). All five seasonal quantiles matched the frozen comparator at each horizon. Also checked the new LightGBM quantiles, raw interval calibration inputs and weekly marker. The original release was preserved.
- A final consent audit covered both case types. Direct sell and storage requests reject storage details supplied before approval; a regression test exercises both paths.
- Verified the bundle in a separate repository seeded with the original `e898f25` branch. It fast-forwarded successfully, and the recovered release and B1 files matched their recorded SHA-256 values. The final consent fix is commit `a63e6f1`.

## Public costs and crop validation follow-up · 28 November 2026

- Added the FY 2026–27 CWC rent lookup to Store in Kannada and English, the API and the CLI. The official circular covers five named Karnataka facilities and bag-weight bands for wheat, maize and non-basmati paddy. For a 50 kg paddy bag the live interface showed ₹19.18/q/month at Tumkur and ₹27.04/q/month at BNG-I/APMC/Yeshwanthpur. Checked all 40 configured tariff cells against Annex II. [Evidence and sources](reports/data/f17_public_cost_evidence.md)
- Ran the development backtest for onion, potato and beans in commit `56af3b7`. Audited the walk-forward price lookup and independently reproduced the beans route result. Fourteen villages had two eligible markets within 80 km. The mean gross price difference across 5,484 simulated switches was ₹607.44/q. The matched series ended on 1 July 2025. The route cache had no qualifying onion or potato markets. Current farm-level net gains still require the deferred cost evidence. [Full run](reports/backtest/20261128T090221Z_crop_evidence/summary.json)
- Passed 238 backend tests, four frontend tests, backend lint, configuration validation and the production frontend build. The 17 new regression cases cover calendar gaps, same-day leakage, failed trips at the study cutoff, facility selection, bag-weight limits, tariff expiry and API validation. Replayed the Kannada lookup in Edge, switched to English with the same 50 kg entry and verified the entire result at 360 CSS pixels.
- Rechecked the active Monday 08:00 India-time schedule and ran the scorer. The pilot still has 112 pending windows. The earliest possible live score is 25 January 2027. GitHub returned HTTP 403 for the signed-in account's F17 push. The updated code bundle is the delivery path until repository write access is available.
- Completed the previously interrupted Kannada café test in the running browser. From the café, opened a paddy case without entering identifying or financial details, accepted the local case consent prompt, and chose **ನಂತರ ನಿರ್ಧರಿಸುತ್ತೇನೆ** (Decide later). The case closed and displayed **ಹೊಸ ಪ್ರಕರಣ** (New case). Repeated the weekly refresh and confirmed it reused the same published release. All 60 data ZIP entries matched their local files byte for byte.

## Transfer from the original F17 checkout

The local handoff contains two files alongside the repository folder. `F17-handoff.bundle` carries the commits since `e898f25`. `F17-weekly-data-2026-11-28.zip` contains the two restored prediction Parquets, the dated daily KMV data, weekly index and feature cache, source record, and 54 raw KMV reports. All 60 ZIP entries were read back and matched against their recorded fingerprints. The recipient also needs the original private data handoff and pinned forecasting models.

Place the bundle beside a clone that has `e898f25`, then run these commands from inside the clone.

```powershell
git switch f17-hold-or-sell
git bundle verify ../F17-handoff.bundle
git fetch ../F17-handoff.bundle refs/heads/f17-hold-or-sell
git merge --ff-only FETCH_HEAD
```

Extract the ZIP into the clone's root, preserving the `data/` and `reports/` paths. Run `backend\.venv\Scripts\python -m maaru.cli hold score`. A teammate with repository write access can then run `git push origin f17-hold-or-sell`.
