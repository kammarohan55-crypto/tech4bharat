# Maaru-Mitra: test, debug and problem-fit assessment (2 Dec 2026)

Scope: (1) how good the price prediction is on 2026 data it never saw; (2) testing and robustness, with every bug
found and fixed; (3) how well PS 6.1 is addressed; (4) research on what actually helps farmers with this problem.
Nothing new was built for (3) and (4). Numbers come from files under `reports/` (cited) or from the sources linked.

## 1. Price prediction on 2026 (out of sample)

**What was tested.** The Store-tab outlook (F17 final spec V6, LightGBM + ETS + Chronos-2 + TimesFM ensemble with
conformal ranges) was frozen with development data ending 30 Nov 2025. The one-time lockbox
(`reports/storage/20261127T111722Z_lockbox`) then re-made every forecast for sale windows from Dec 2025 on,
retraining each month on data before the issue date only (`cutoff == issue` on every row). Here those saved
forecasts for issue dates **Jan–Sep 2026** were converted to rupees and compared with what the Karnataka price
index actually did. Files: `reports/assessment/20261202_forecast_2026/` (row-level CSV, summaries, `meta.json`;
script `.scratch/assess_2026.py`).

**Result (22 crops, 2026 issue dates):**

| Months ahead | Forecasts | Typical error, model | Typical error, "price stays the same" | Model closer | Range held (target 8/10) | Direction right on moves ≥ 5% |
|---|---|---|---|---|---|---|
| 1 | 198 | 8.0% | 9.0% | 62% | 8.0/10 | 72% |
| 2 | 176 | 9.7% | 11.1% | 65% | 7.9/10 | 75% |
| 3 | 154 | 12.1% | 14.1% | 69% | 7.5/10 | 78% |
| 4 | 132 | 13.6% | 15.5% | 68% | 7.7/10 | 79% |
| 6 | 80 | 16.5% | 17.9% | 73% | 7.6/10 | 78% |

Whole lockbox, against the pre-registered baselines (mean absolute error of the log change): 1 month 0.084 vs
0.094 no-change vs 0.087 seasonal; 3 months 0.130 vs 0.149 vs 0.132 (`lockbox_model_vs_baselines.csv`).

**Main crops, 3 months ahead (predicted middle vs actual, ₹/quintal, Karnataka index):**
- **Paddy:** right while prices were flat (Jan–Mar issues, errors 1.5–2.4%), but missed the Jul–Oct 2026 rise
  (Jul issue: predicted ₹2,579, actual ₹3,312; outside the range). Predicted direction was still right.
- **Onion:** direction right in all 7 months, but the mid-2026 jump was far beyond the range (Jun issue: predicted
  ₹1,838, range up to ₹3,107, actual ₹4,556). Error 34% vs 48% for "no change".
- **Potato:** good from February on (errors 1–9%), large miss in January (37%).
- **Ragi, tur:** about as good as "no change" (5–9% errors); tur missed the Oct rise (predicted ₹7,386, actual ₹9,719).
- **Maize:** missed the Mar–Jun rally (errors 14–22%, outside the range).
- **Groundnut:** range held in 7/7 months.

**Verdict.** On data it never saw, the outlook is honest and a little better than assuming the price stays the
same: about 2 points less error and closer in two forecasts out of three. Its ranges are about right, if slightly
narrow at 3 months. It does **not** catch sharp rallies or crashes (paddy, maize, onion, tur in 2026). That is
not good enough to tell a farmer "store", and the app correctly says "guide only". The decision rule the app uses
(store only if even the bad case pays) recommended **no** holds in 2026 (0 of 370 crop-months), so it never cost
anyone money, and never earned any. The seasonal rule held 105 times, 74% gained, but no crop passed the
pre-registered test (`decision_gates_rule_b.csv`). The best possible timing gain shows the room left: paddy
+6.6%, tur +11.1%, onion +23.6% on average.

**Not tested here:** the short-term tomato forecast (1–3 days, Evidence tab). Its own sealed 2026 test
(Dec 2025 – May 2026, D50) has never been opened; opening it is a one-time decision for the team. Its development
results (2023–2025): beats persistence at 2–3 days, not at 1 day (D52).

## 2. Testing and robustness

**What ran:**
- **Backend:** 330 tests, ruff clean (19 new this round).
- **Frontend:** 6 unit tests.
- **Browser:** 10 end-to-end tests at 360 px, Kannada and English, with the overlap/cut-off layout check on every tab.
- **API sweep:** every endpoint with empty, huge, negative, wrong-type, unicode, script and path-traversal
  inputs (several thousand requests).
- **Providers down:** network down and HTTP 500/429/503 from Gemini and Sarvam.
- **Load test:** 58 simultaneous requests against the live app, cold and warm.
- **Code review:** of the new KMV, Store and compare code.

**Bugs found and fixed:**

| # | Bug | Where | Found by |
|---|---|---|---|
| 1 | A request with `1e309`, `NaN` or `Infinity` crashed 4 endpoints (HTTP 500); `/storage/advice` accepted an infinite quantity | API input models, error reply | API sweep |
| 2 | Prices tab went blank (whole app crashed) when the server became unreachable | `RouteMap.tsx` read an error reply as data | e2e "server down" |
| 3 | Farmers saw a developer message, "python -m maaru.cli api serve", on Prices, Schemes and Evidence when offline | `strings.ts` | e2e |
| 4 | "Refresh" said "Refreshed recently" when the refresh had failed | `PricesView.tsx` | e2e |
| 5 | A damaged saved plan showed "NaN" on the Store tab | `StorageAdvisor.tsx` | e2e |
| 6 | 5 of 40 simultaneous "where to sell" requests failed (Windows lock-file race in the download ledger) | `data/manifest.py` | load test |
| 7 | A KMV variable set on only one path (introduced and caught in this round) | `kmv_live.py` | load test |
| 8 | One failed KMV page hid all KMV prices for that crop for 15 minutes, including pages already read | `kmv_live.py` | code review |
| 9 | An expired KMV page was dropped instead of shown with its date when the refresh failed | `kmv_live.py` | code review |
| 10 | A cached crop's request waited behind another crop's first KMV download | `kmv_live.py` | load test |

**Also hardened:**
- Typed requests are capped at 2,000 characters, which caps the AI cost per request.
- Every screen has a safety net: a failure shows a message and a reload button, never a blank page.
- A genuinely unwritable data folder now fails in 5 s instead of hanging for 120 s.

**Already robust (checked):**
- Uploads: photos over 8 MB and audio over 5 MB are refused.
- Consent: voice, typing and photo require it.
- Network outage: provider outages give a clear 503 ("temporarily unavailable"), and the photo check still answers.
- Rate limits: the production server limits each phone to 30 sell requests a minute; docs pages are off in production.

**Load result after fixes:** 58 of 58 simultaneous requests succeeded.

| Run | Sell (28 at once) | Price board | Store plans |
|---|---|---|---|
| Cold (nothing cached) | 50 s each | — | — |
| Warm (cached) | 9 s median | 3 s | 4 s |

The cold time is the free public routing server (one request per 2 s) and the first KMV read of each crop.

**Known limits, not bugs:**
- First use of a new village or a rarely used crop takes several seconds.
- The OSRM demo server is for development only; production needs its own routing or a paid service.
- Non-pilot mandis show English names on Kannada screens.

## 3. Does the app address PS 6.1?

PS 6.1: farmers "sell at local mandi rates without knowing better nearby prices", "20–30% post-harvest losses
come from poor storage and timing", and they sell "to the local commission agent or trader, often the same person
who advanced inputs on credit".

| Part of the problem | What the app does | Strength |
|---|---|---|
| **Wrong place** | "Where to sell": today's prices from two official sources at every nearby mandi, road distance, money in hand for the farmer's quantity, published truck-hire estimate, break-even trip cost, official phone numbers. Backtest (tomato, 2023–25): same average gain as a price-board farmer but decisions worse than selling at home by more than ₹50/q fall from about 1 in 4 to about 3%, failed trips fall ~90% (`reports/backtest/20261114T040531Z_tomato_mm/summary.md`) | **Strong**, measured |
| **Wrong time** | Store tab: plain outlook with measured accuracy; sell-now vs store maths with official rent and loan rates; safe-storage limits | **Honest but weak**: 2026 test shows a small edge over "no change"; advice stays "guide only" |
| **Wrong price** (taking the trader's quote) | Mandi prices to compare with the quote; own-price field in Store | **Partial**: no direct "is this quote fair?" check in the sell flow |
| **Credit tied to the trader** | KCC 7%/4% and warehouse-receipt loan 7% shown with sources; scheme links | **Partial**: information only; this is the deepest cause (see §4) |
| **Post-harvest loss** | Photo check (stage, days to red, keep-or-sell), sourced loss rates, storage-help phones | **Moderate** |
| **Agentic AI** (theme tag) | Voice/text intake fills the form and runs the comparison; the backend agent (LangGraph, approval gates, MOCK bookings) exists but is no longer reachable from the farmer screens since the Store tab was simplified | **Weak in the UI**: judges may see a calculator with voice, not an agent |

**Fit verdict.** Strong on "where", honest on "when", thin on the trader-credit trap and on visible agent actions.

## 4. What actually helps farmers (research, nothing built)

1. **Price information alone helps little.**
   - A randomized trial of SMS market prices in 100 Maharashtra villages found no significant effect on the price
     farmers received ([Fafchamps & Minten 2012](https://web.stanford.edu/~fafchamp/rml.pdf);
     [J-PAL](https://www.povertyactionlab.org/evaluation/improving-price-negotiations-and-profits-through-sms-based-agricultural-information)).
   - Price information did narrow price gaps between markets by about 12%
     ([Parker, Ramdas & Savva](https://pubsonline.informs.org/doi/abs/10.1287/mnsc.2015.2270)).
   - Our own "where to sell" result fits this: the gain comes from avoiding bad trips, not from information alone.
2. **Better price discovery inside the market works, at small scale.**
   - Karnataka's Unified Market Platform raised modal prices 5.1% for paddy, 3.6% for groundnut and 3.5% for maize.
     Because margins are thin, that is a large profit gain
     ([PNAS 2020](https://www.pnas.org/doi/10.1073/pnas.1906854117)).
   - e-NAM shows modest gains: +4.7–8.2% for storable standardised crops, little for perishables, and only ~6% of
     APMC volume ([Social Catalyst Lab](https://ape.socialcatalystlab.org/papers/apep_0446/v1/paper.pdf);
     [CASA](https://casasouth.org/transforming-agricultural-trading-and-commerce-in-india-role-of-e-nam-and-potential-of-digital-trade/)).
   - Implication: link farmers to UMP/e-NAM lots for paddy, maize and groundnut, not more price charts.
3. **Storage plus credit is the strongest lever on timing, but almost no small farmer uses it.**
   - The 2007 warehouse-receipt reform raised prices farmers got for storable crops and cut harvest-time volatility
     ([EconStor study, ~2,000 markets](https://www.econstor.eu/bitstream/10419/300171/1/1889595047.pdf)).
   - Yet e-NWR financing covers under 1% of foodgrain output, and the credit-guarantee portal had 62 farmer
     applicants by July 2025. Traders dominate; barriers are awareness and distant warehouses
     ([IMPRI](https://www.impriindia.com/insights/credit-guarantee-scheme-for-e-nwr-based-pledge-financing-cgs-npf-2025/);
     [EPRA study](https://eprajournals.com/IJIR/article/14987/download)).
   - The biggest real help is walking a farmer through an e-NWR loan at a nearby accredited (or PACS) warehouse,
     which matches the agent the team originally planned (MOCK today).
4. **The trader-credit trap is the root cause of selling at the wrong time.** Studies from Punjab and Karnataka
   (Shivamogga 2026) find most smallholders sell right after harvest because of advance credit from traders and
   commission agents ([Punjab interlinked credit](https://www.researchgate.net/publication/262124285_Interlinked_Agrarian_Credit_Markets_Case_Study_of_Punjab);
   [JAAFR 2026](https://rjwave.org/jaafr/papers/JAAFR2607116.pdf)). The Kolar APMC study in our spec found 43% of
   farmers borrow from commission agents at an implied cost over 8% a month. A cheaper KCC route plus a fair-quote
   check addresses the cause; better forecasts do not.
5. **Collective selling (FPOs) gives the most consistent price gains.**
   - NABARD found +7.5–12.5% price realisation in Madhya Pradesh and +45% in Kerala for FPO members.
   - Members of market-focused FPOs had much lower marketing costs and earned ₹14.54 more net farm income per ₹100
     than non-members
     ([Business Standard on NABARD](https://www.business-standard.com/industry/agriculture/over-75-of-govt-s-target-to-form-10-000-fpos-reached-in-three-years-123122500613_1.html);
     [IJAE 2024](https://www.isaeindia.com/publication/download-pdf/329)).
   - Pooling trips and lots through an FPO or café (the spec's F11) is a strong, under-built direction.
6. **MSP procurement is the floor that matters most for ragi.**
   - Ragi trades about 34% below its ₹5,205 MSP, and Kolar farmers were still waiting for procurement centres in
     Nov 2026 ([Deccan Herald](https://www.deccanherald.com/india/karnataka/bumper-ragi-harvest-in-sight-procurement-remains-uncertain-4223193)).
   - Telling farmers when and where procurement opens, and helping with registration, is worth more than any
     forecast for this crop.
7. **For tomato gluts, processing and storage capacity, not prediction, is the fix.** Operation Greens has been
   underspent and has not stopped crashes ([Down To Earth](https://www.downtoearth.org.in/agriculture/why-has-governments-operation-greens-scheme-aka-tomato-onion-potato-top-failed)).
   Post-harvest loss is about 21.5% for tomato ([Frontiers 2026](https://www.frontiersin.org/journals/sustainable-food-systems/articles/10.3389/fsufs.2026.1773566/full)).
8. **Public price forecasts already exist.** UAS Bangalore's market-intelligence work and the Karnataka
   Agricultural Price Commission cell publish 3-month forecasts
   ([UAS](https://old.uasbangalore.edu.in/index.php/department-of-agril-marketing-cooperation-en)). Our edge is
   measured accuracy shown to the farmer, not the forecast itself.

**Where the product would help farmers most next** (research recommendation, not built):
1. A **fair-quote check** in "where to sell": the farmer says the trader's offer and sees the gap to today's
   nearby prices and to the MSP.
2. **Credit escape**: KCC vs trader-credit cost for the farmer's own loan, and a guided e-NWR application at the
   nearest accredited warehouse, as an agent step with approval.
3. **MSP procurement alerts and registration help** (ragi, jowar, paddy, tur).
4. **Pooled trips and lots** via FPOs and cafés for small quantities.
5. **UMP/e-NAM lot listing** for paddy, maize and groundnut, where measured gains exist.
6. Bring the **agent actions back into the farmer UI** (with MOCK badges) so the "Agentic AI" tag is visible.
