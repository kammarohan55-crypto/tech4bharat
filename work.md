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

## Market research, public evidence and judge materials · 28 November

- Implemented exact-market and variety selection in Kannada and English. In the running app at 360 CSS pixels, Sirsi Rashi arecanut returned six forecast windows. The first median was ₹45,110/q with an estimated 80% range of ₹41,619–49,014/q, calibrated on 36 earlier outcomes. The exact Rashi state index was ₹46,251/q across 18 reporting markets. [Market verification](reports/storage/research_20261128/market.json)
- Ran the pinned Chronos-2 and TimesFM models on price-only and matching covariate histories. The November research archive contains four estimates for each of 101 windows across 20 crops. Sesamum and turmeric had insufficient contiguous inputs. The paired scorer excludes this replay from prospective comparisons. The Monday 08:00 India-time refresh now also archives and scores the research forecasts. The original 112 state windows are still pending. [Paired archive](reports/storage/covariates/scores.json)
- Added a dated government-notice guard, retrospective event comparisons, six agency contacts, and dated all-India grain stocks for paddy and wheat. Verified the contacts, rice notice and 309.38 lakh metric tonnes of central-pool rice on 1 January 2026 in the running Store view. The [public evidence audit](reports/data/public_context/README.md) reconciles the eight raw public files, 85 months of stock observations and 1,195 rice district-season records. It documents the six paddy command-area studies and twelve copra comparisons. Actual historical release dates and field validation limit causal interpretation.
- The clean replay reproduced the V6 development loss (0.043100 over 13,668 outcomes), all 3,028 ensemble weights within floating-point tolerance, and all 117 forecast-gate classifications. The independent audit identified 413 V1/V2 interval scale values per candidate that changed when future-within-fold observations were excluded. New runs use an issue-time fallback, with a regression test for future observations. [Replay scope and model checks](reports/storage/reproduction_20261128/README.md)
- Fixed the Evidence page's handling of string-valued commission rates in older reports. All three tomato transport scenarios now appear in the running app. The [three-minute demo](reports/submission/maaru-mitra-demo.mp4) records local farmer and café flows. The six-slide judge deck (replaced on 16 Dec by the [13-slide submission deck](reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pdf)) included sources, a native editable chart, field limitations and the proposed café business test.
- The public raw archives are in `F17-public-context-2026-11-28.zip` next to the repo. Extract this ZIP at the project root alongside the original handoff and weekly-data ZIP. All eight file sizes and hashes matched the staged manifest and the ZIP read-back. ZIP SHA-256 is `5ca438d7d69650f311269a9082089563937577770f369aeb44747e9bf5e181ea`.
- Ran the [policy comparisons](reports/storage/20261128T191910+0530_policy_studies/results.json) using a clean checkout at `885f45f`. **Superseded 29 Nov:** that run measured from the news week itself, which includes post-announcement days. The [rerun](reports/storage/20261129T181158+0530_policy_studies/results.json) measures from the last full week before the news (see PROGRESS, 29 Nov). The retrospective study uses only complete earlier years for the seasonal comparison. The [video evidence ledger](reports/submission/demo-evidence.md) lists each demonstrated screen, its source, and the remaining SPEC §9 field and historical-demo items.
- Verified the final code with 245 backend tests, four frontend tests, configuration validation, Ruff and a production frontend build. An isolated Edge session exercised both languages at 360 CSS pixels. The three-minute MP4 decoded successfully, and all six slides rendered and passed presentation package checks. The deck was built as a local PowerPoint file after the live slide editor was unavailable.

## Final cross-check · 29 November 2026

- Refit both historical LightGBM specifications over 129 nonempty monthly folds each. Each contributed 59,287 scored weekly outcomes. All six development ledger entries matched at their published precision. The original seeded label-shuffle also reproduced its recorded pass. The state ensemble replay covered 13,911 rows times five quantiles with zero numerical difference after the issue-time correction. [Clean development audit](reports/storage/reproduction_20261128/README.md)
- Reran the separate covariate pilot from archived inputs. Seventeen of the twenty eligible crops reproduced every rounded estimate exactly, and two differed by at most ₹1/q. The first paddy engineering run used a price-filtered arrivals series. Counting all reported arrivals changed the paddy covariate estimates by up to ₹30/q, and both price-only estimates matched exactly. The original pilot and the [independent replay](reports/storage/research_20261128/README.md) are available separately. Neither counts toward prospective performance.
- Closed the independent audit findings. The paired scorer waits for 52 distinct matured weeks before reporting a model comparison, and rejects duplicate crop/horizon issues. The policy study requires all four weeks; all four archived comparisons reproduced. Store now shows when the stock source was checked and that its first publication date is unknown. Rechecked these changes in the API, the bilingual interface and the full test suite. The independent audit passed for this scope.
- Rehashed the working data manifest. All 5,529 present raw files matched. The 8,073 historical KMV pages and original Laboro archive omitted from the teammate's transfer still account for every missing file. The restored forecast inputs and model files passed their separate release fingerprint checks.
- Fast-forwarded a separate checkout from GitHub's `e898f25` with the handoff bundle. Read back all 68 entries in the weekly-data and public-context ZIPs and checked release inputs, paired forecast fingerprints, the MP4 and the PowerPoint. The app served the updated bilingual Store view at `http://127.0.0.1:8080`. The 29 November refresh correctly reused the published issue. GitHub returned HTTP 403 on the F17 push for the configured account. Use the verified bundle with the fast-forward commands above. Submission tagging and a subsequent merge into main remain team release decisions.

## 29 November · Provider rotation and local site recovery

- Added two Gemini and two Sarvam credentials to the private configuration. The example has six blank slots. Each Gemini project returned generated text and each Sarvam account returned WAV audio in a direct live check.
- Intake, photo inspection and forecast explanations share Gemini rotation. Transcription and read-aloud share Sarvam rotation. Each service skips a limited account, respects retry delays and returns a localized error during an outage. A farmer can still use prices and published storage advice. Replaying a readback reuses the audio in memory.
- Ran 260 backend tests and six frontend tests, backend lint and the production frontend build. Regression tests exercised concurrent requests, account failover, delayed recovery, provider outages, credential redaction and read-aloud consent.
- Installed the local Windows sign-in task. In an isolated drill, forcibly ending a healthy worker brought up a new worker that passed the health check. Stopping its supervisor released the port. Verified the installed production task on loopback and checked the homepage, built JavaScript, prices, storage and API health. Hosting requires an awake PC and a signed-in user.

## 29 November · Separate GitHub handoff branch

Prepared `f17-completed-work` from local F17 commit `dcee013`. The branch includes the forecast and website changes, submission materials, and the six blank AI credential slots in `.env.example`. Verified the SHA-256 fingerprints of all 64 additional price-data manifest entries against the local files. The data archive and filled `.env` are transferred privately.

## 3 December · Run and verify the updated project

- Built and served commit `89e8918` on local port 8080. All 331 backend tests, six frontend tests and 16 Chrome tests passed. The live API check exercised all 29 documented operations and checked their response contents.
- Restored two OSRM road-distance files for 3 December from local cached responses matching their registered SHA-256 fingerprints. The Kolar tomato comparison then returned six mandi options and the Srinivaspur browser test passed.
- Verified Gemini text and photo interpretation, Sarvam Kannada speech synthesis and transcription, KMV prices, OSRM routing and Open-Meteo forecasts. Gemini returned intermittent HTTP 503 responses during the initial run. The completed data.gov.in refresh contained 618 current observations and 4,213 from the previous seven days.
- CEDA returned HTTP 401 and identified the historical-data key as expired. Rebuilding from CEDA requires a replacement credential in the private environment file.

## 4 December · Farm Brief and Offer Check

- Added a Kannada and English Farm Brief with crop and district filters, a village forecast, sources and dates, and saved public audio for replay. Archived and fingerprinted IMD Karnataka Bulletin 96/2026. Reviewed notices expire according to the bulletin's date window.
- Added a voice-first Offer Check with manual entry, a readback for confirmation, and a calculation of the difference in take-home amounts and the offer needed to match the mandi. A selected reported price carries its market, variety, grade, source and date. A farmer can also enter a confirmed mandi quote. An unknown trip cost or stale report leaves the net comparison unavailable.
- Verified the production API with actual Agmarknet and Open-Meteo responses, the Karnataka IMD bulletin, and one Kannada speech round trip. Checked both tools at phone width, including expired and stale information and editable offer confirmation.

## 4 December · Daily IMD refresh

- Added a daily public IMD check with a matched Kannada and English issue, independently readable original PDFs, issue dates, and verified statewide warning categories. Download failures keep the last verified pair and retry after one hour.
- Verified the live bulletin 96/2026 through 7 December, registered both archived files, and tested a mismatched edition, a provider outage, an expired advisory and Kannada/English PDF links on a phone-width screen.

## 4 December · Standalone News page

- Moved the Farm Brief to `/news` and added News navigation and a Farmer-screen shortcut. Both read-aloud buttons work on either interface language and retain separate saved recordings.
- Added three locally served WebP illustrations with photographer credits and reuse terms. Verified all three image responses and both live Sarvam audio responses. Browser checks covered direct navigation, both language controls, and removal of expired guidance and audio.

## 4 December · Data slice and download verification

- Compared all 59 files in `maaru-mitra-data-slice.zip` against the checkout. All matched by SHA-256. Both published F17 input snapshots matched their recorded fingerprints, including the model weights and forecast Parquets.
- Restored 134 files recorded in the previous GitHub manifest from exact copies in local data and archives. Of those 404 manifest additions, 257 older snapshots remain absent and 10 locally present 3 December KMV pages differ from the registered copies. Recovery of those historical versions requires the original bytes.
- Confirmed the 22:00 IST Agmarknet refresh was complete and checked the raw page fingerprints. The live site returned KMV tomato observations, Offer Check references, storage crops and village lookup. Verified both official IMD editions of bulletin 97/2026, issued 4 December and valid through 10 December. The Kannada cover regression is covered by the bulletin tests.

## 4 December · KMV weekly refresh repair

- Downloaded 54 official November and December KMV AllMarkets pages and matched all 54 against the manifest. An independent repeat download confirmed that the 26 November Haveri soybean trade changed from AVERAGE to FAQ and that the 23 November Sira tur and copra trades were absent from the updated reports. KMV gave no reason for the Sira changes. [Official reports](https://krama.karnataka.gov.in/reports/DateWiseReport) · [Reviewed revisions](config/kmv_weekly_revisions.yaml)
- Updated the weekly merge to accept only the exact registered prior and current values for each verified removal or replacement. Any other missing trade identity still stops publication. Regression tests cover a mismatched parent row, wrong replacement price, duplicate replacement, unrelated missing row, and use of a review before its confirmation date.
- Independently verified the merged snapshot. It contains 2,439,283 daily rows through 3 December. All 2,427,643 pre-November rows match the previous snapshot across every column, and 11,640 November–December rows match the current captures by partition. The merge also incorporates newly reported rows and updated values on trade identities that remain present. The same refresh fix passed 11 focused tests in the local F17 checkout used by the scheduled job.
- Published `20261204T181257Z_release` at 23:42:57 IST with the pinned V6 ensemble. The forecast uses the week ending 29 November as its price baseline. The 4 December capture includes trade records through 3 December for subsequent refreshes and scoring. The release provides 112 forecast windows across 22 crops. Bajra remains unavailable because its last usable weekly index is from 17 November 2025. Verified all 22 release-input fingerprints, the earlier release fingerprint and the scoring chain. Both issues together have 224 windows pending and none matured. [Published release](reports/storage/20261204T181257Z_release/release.json) · [Archive scores](reports/storage/live/2026-11-30.scores.json)
- Confirmed the running API serves the new release. The paddy index baseline changed from ₹3,245 to ₹3,213 per quintal. The plain outlook in both languages, Store plan, advice, exact-market and exact-variety research routes resolve the new release. Both mobile paddy plans passed again after publication. Repeating `hold refresh` reused the weekly release and preserved its archive.
- Ran the separate Chronos-2 and TimesFM paired research archive and scorer. Verified four ordered forecasts for each of 101 new pilot windows across 20 crops. Sesamum and turmeric lacked sufficient contiguous inputs for the paired experiment. Its 30 November issue week places it in the pilot, and the 202 pilot windows stay outside the prospective comparison. Verified all 46 score-input fingerprints. [Paired research scores](reports/storage/covariates/scores.json)

## 4 December · End-to-end and mobile checks

- Passed 382 backend tests, six Vitest tests, the production build, Ruff, configuration validation, and 21 Chrome end-to-end tests including the live typed-intake case. Tested Farmer, Prices, Store, News, Schemes and Evidence in Kannada and English at 360 CSS pixels, and in English at 768 and 1440 pixels. The bilingual 360-pixel accessibility scan had no serious or critical Axe findings.
- Fixed three cramped labels. The Kannada Farmer shortcuts for Store and photo upload now wrap with clearance at 320 pixels. The English photo read-aloud and sharing controls wrap at 360 pixels. Both regression tests reproduced the problem before the rebuild and passed after it. Touch-emulated runs across all six tabs at 320 pixels passed in both languages with no horizontal overflow or clipped labels. Longer content is reachable by scrolling.
- Verified mandi comparisons, routing and costs, manual and reported-price Offer Check, confirmation and correction, agent consent, photo inspection and recovery, public contacts and warehouse tariffs, schemes, Evidence and the offline News cache. The browser voice and outage cases used labelled test responses. Live checks separately exercised Gemini input extraction and photo inspection, Sarvam transcription, and both Kannada and English playback from the News page. Both official IMD PDFs and the images on the live brief were reachable.
- Checked all 35 documented FastAPI operations with representative local and live-provider responses. Both archived IMD editions served valid PDFs, and all three local News image assets returned WebP files.
- A live Kannada Offer Check transcribed and extracted the test offer of ten bags at ₹500 per bag. Open-Meteo returned a current forecast for Srinivaspur. The local-only tomato model identified a publicly licensed unripe tomato as green and returned a temperature-based range. It returned a retake result for the existing spoiled tomato example. [Unripe tomato photo by tooony, CC BY-SA 3.0](https://commons.wikimedia.org/wiki/File:Closeup_of_an_unripe_tomato_fruit.jpg)
- Mobile verification used Chrome touch emulation. Physical device and farmer field checks remain deferred. Booking, credit and listing integrations still run in the labelled mock mode.

## 5 December · GitHub handoff

The branch carries the code, forecast release, score archives, source manifest and test results. The dated inputs remain part of the separate data handoff. Extract `F17-weekly-data-2026-12-04.zip` at the project root on top of the existing F17 data handoff. It supplies the 4 December weekly snapshot, its KMV source reports and the last verified IMD editions. Keep the earlier processed data, pinned model weights and both V6 prediction Parquets listed in the [restore guide](docs/AI_HANDOFF.md#2c-restoring-the-frozen-v6-files-and-running-a-weekly-refresh). Check the release inputs against [their recorded fingerprints](reports/storage/20261204T181257Z_release/data_snapshot.json).


### 7 December · Android pilot

Built and installed the first Flutter APK on Android 15. Checked all six native screens, the Kannada and English interfaces, the live backend, narrow layout and dated offline news. The [Android guide](flutter.md) includes the installable APK, verification details, server setup and the features that open in the browser.
