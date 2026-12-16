# Submission form answers: Maaru-Mitra (16 Dec 2026)

Copy each block into the matching form field. Every number traces to a project report or a cited public source
(listed at the end). If a field has a word or character limit, use the **short version** under it.

---

## Theme

Theme 6: Agriculture & Food Processing

(Problem statement 6.1, "Farmers sell at the wrong time, place and price", tagged Agentic AI)

## Project Title

Maaru-Mitra (ಮಾರು ಮಿತ್ರ): a Kannada voice agent that helps small farmers sell at the right mandi, time and price

Short title if needed: **Maaru-Mitra: Kannada Voice Agent for Better Crop Selling Decisions**

## Brief Explanation of the Idea

Most small farmers in Karnataka sell their harvest at the nearest mandi, or to the commission agent who lent them
money for seed and fertiliser. They do this without knowing what a mandi 30–40 km away is paying that day, or how
much they would actually take home after transport. Storable crops are sold at harvest-time lows because nobody
shows them whether waiting would pay.

Maaru-Mitra ("selling friend") is a Kannada-first, voice-first assistant that runs as a mobile web app and an
Android app. A farmer simply says, "I have 50 crates of tomato in Srinivaspur", and the agent:
- compares today's official prices at nearby mandis and shows the money left in hand after transport;
- checks whether a trader's offer is fair and tells the farmer the lowest price worth accepting;
- shows whether storing a crop such as paddy, ragi or tur is likely to pay, with an honest error range;
- reads out the official IMD farm advisory and the village weather in Kannada.

The farmer confirms the details. Code calculates the payouts using dated sources and the farmer’s own costs.

**Short version:** Maaru-Mitra (ಮಾರು ಮಿತ್ರ) is a Kannada voice agent for small Karnataka farmers. The farmer says
what they want to sell and where they are. The agent compares today's official prices at nearby mandis, shows the
money left in hand after transport, checks whether a trader's offer is fair, and says whether storing the crop is
likely to pay. Code calculates payouts from published data and farmer inputs. The farmer makes the final decision.

## Describe your proposed solution and what makes it innovative

**The solution: one Kannada conversation, five tools.**
1. **Where to sell today:** live prices from two official sources (Agmarknet via data.gov.in, and Karnataka's
   Krishi Marata Vahini) for 52 crops. For each nearby mandi it shows road distance, published mini-truck hire,
   money in hand for the farmer's own quantity, the break-even trip cost and the mandi's official phone number where available.
2. **Offer Check:** the farmer speaks the trader's offer. The app compares take-home amounts and states the
   minimum price to ask for. In the [demo example](demo-evidence.md#what-to-ask-the-trader), a ₹120 offer falls short of the ₹175 per crate needed to match the estimated mandi payout.
3. **Store or sell:** a weekly 1–6 month price outlook for 22 storable crops, with likely ranges and measured
   accuracy. It also works out sell-now vs store using official CWC warehouse rent and KCC and e-NWR loan rates.
4. **Farm Brief:** the daily IMD Karnataka agromet bulletin, village weather and crop news, read aloud.
5. **Photo check:** produce condition and keep-or-sell advice from one photo.

A separate [LangGraph demonstration](../../backend/maaru/agent/graph.py) asks for approval before simulating a transport booking, a warehouse reservation or a pledge loan draft. The [e-NAM mock](../../backend/maaru/integrations/mocks.py) is separate from this flow. All partner actions are **MOCK**. The farmer screens do not execute transactions.

**What makes it innovative:**
- **Money in hand, not just the highest price.** We replayed real Kolar and Chikkaballapur tomato prices from
  2023 to 2025 (40,411 simulated decisions). A farmer who chased yesterday's best price lost more than ₹50 per
  quintal, compared with simply selling at home, in 25.6% of decisions. Maaru-Mitra's risk-aware rule cut that to
  2.6%, cut wasted trips from 8,365 to 681, and averaged ₹152 per quintal more than selling at home.
- **Proof before claims.** The forecasting rules were fixed in advance and tested once on 2026 prices the model had
  never seen: 12.1% typical error at 3 months, against 14.1% for "the price stays the same". The app shows farmers
  this accuracy and calls the outlook a guide, not a promise.
- **Safe AI.** Gemini and Sarvam only understand speech and phrase answers. Every rupee figure is computed by code
  from cited data and can be reproduced.
- **Built for low literacy:** Kannada voice in, Kannada read-back out, large touch targets, consent before voice or
  photos, and a proposed assisted service through JanAI Cafés.

**Short version:** It optimises money in hand, not the highest price. On real 2023–25 tomato prices, chasing the
best price lost money in 25.6% of decisions; Maaru-Mitra's rule cut that to 2.6% and averaged ₹152 per quintal
more than selling at home. Forecasts were tested once on unseen 2026 prices (12.1% vs 14.1% error at 3 months),
and the app shows that accuracy. AI interprets speech, text and photos. Code computes each payout. The farmer decides what to do.

## What tech stacks, tools and dataset did you use?

**AI and agent:** Google Gemini (strict-JSON extraction of crop, quantity, village and offer from Kannada or English;
photo check; plain-language wording), Sarvam AI (Kannada speech-to-text and text-to-speech), LangGraph (agent graph
with approval gates and SQLite case memory), MobileNetV2 in ONNX (tomato ripeness).

**Forecasting:** LightGBM quantile regression, AutoETS, and the open foundation models Chronos-2 and TimesFM 2.5
(version-pinned), combined in an accuracy-weighted ensemble with conformal ranges. Walk-forward backtesting with
leakage tests (point-in-time features and a label-shuffle check).

**Backend:** Python 3.11, FastAPI, Pydantic v2, DuckDB, Parquet, pandas.

**Web and mobile:** React + TypeScript + Vite PWA, Tailwind CSS, Recharts, Leaflet with OpenStreetMap; Flutter for
the Android app.

**Quality:** 384 backend tests (pytest), Vitest, 21 Playwright browser tests in Kannada and English at 360 px with
axe accessibility checks, Ruff, Sentry.

**Datasets** (official or open; every downloaded file is fingerprinted with SHA-256 in a data manifest):
- Agmarknet daily mandi prices and arrivals (data.gov.in API)
- Krishi Marata Vahini, Karnataka State Agricultural Marketing Board: APMC prices and arrivals, 2.4 million daily
  market rows (2002–2026)
- CEDA, Ashoka University: historical Agmarknet arrivals
- IMD Karnataka agromet advisory bulletins; Open-Meteo weather
- OpenStreetMap villages, roads and bus stands; OSRM road distances
- Central Warehousing Corporation tariff 2026-27; RBI interest-subvention (KCC) circular; MSP (CACP and PIB)
- Department of Horticulture and APMC office contacts; official scheme portals

**Short version:** Gemini, Sarvam AI (Kannada speech) and a LangGraph agent with approval gates; a LightGBM, AutoETS,
Chronos-2 and TimesFM ensemble; Python, FastAPI and DuckDB; a React PWA and a Flutter Android app; 384 backend and
21 browser tests. Data: Agmarknet (data.gov.in), Krishi Marata Vahini, IMD bulletins, Open-Meteo, OpenStreetMap and
OSRM, CWC tariff, RBI KCC rates and MSP.

## How would this scale or sustain itself beyond the hackathon (business model, scalability)?

**Reach.** Karnataka alone has 86.81 lakh farm holdings, about 80% of them small or marginal (Agriculture Census
2015-16). Agmarknet covers mandis across India, so the same engine extends to any state: add that state's price
portal and a language pack. It already handles 52 crops.

**Business model: free for farmers, paid for by those who gain.**
1. **Government licence:** a Kannada advisory layer for the state Agriculture and Horticulture departments, the
   State Agricultural Marketing Board and Raitha Samparka Kendras. It complements national voice-AI programmes such
   as Bharat-VISTAAR, which has a ₹150 crore budget.
2. **FPO subscription:** a dashboard for Farmer Producer Organisations to pool members' lots and trips, check
   offers and plan storage. India's 10,000-FPO programme has 56.32 lakh members.
3. **Partner referrals,** paid by the partner and never by the farmer: WDRA-registered warehouses, banks for e-NWR
   pledge loans and KCC, and transport operators. Storage plus credit already runs profitably in India (Arya.ag
   takes about 3.8%).
4. **Optional success fee,** charged only on a recorded gain over selling at home and capped well below it,
   because measured price gains in Indian markets are about 1–5%.

**Jobs.** JanAI Café "sell advisors" are local young people and women who run the app for farmers without
smartphones, pool trips and handle warehouse or loan paperwork. They earn per assisted sale and referral, much as
PMFBY pays village CSC operators per enrolled farmer.

**Low running cost.** Public data APIs, open-source models, cached road distances and short AI calls keep costs low.
For comparison, publicly funded AI farm advice already runs at about ₹33 per farmer per year (Farmer.Chat).

**Next steps.** A three-month pilot with one FPO and a JanAI Café in Kolar will record the price farmers actually
receive against the same-day mandi price. Then the service expands district by district across Karnataka, and then
to other states.

**Short version:** Free for farmers. Revenue comes from government licences (state agriculture departments and
RSKs), FPO subscriptions, and referral fees paid by warehouses, banks (e-NWR and KCC loans) and transport partners,
plus an optional success fee charged only on measured gain. It creates JanAI Café sell-advisor jobs. Karnataka has
86.81 lakh farm holdings (80% small or marginal), and Agmarknet is national, so it extends to every state.

## Demo video and presentation

[Download the five-minute demo](https://raw.githubusercontent.com/kammarohan55-crypto/tech4bharat/refs/heads/main/reports/submission/maaru-mitra-demo.mp4) · [Chapters and calculations](demo-evidence.md)

[View the 13-slide PDF](Maaru-Mitra_Tech4Bharat2026_PS6-1.pdf) · [Download the editable PowerPoint with speaker notes](https://raw.githubusercontent.com/kammarohan55-crypto/tech4bharat/refs/heads/main/reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pptx)

The PDF includes embedded fonts for Kannada. The deck covers the farmer’s decision, product screens, the historical simulation, forecast evaluation, architecture, business model and pilot plan.

---

## Sources for every number

| Number | Source |
|---|---|
| 25.6% → 2.6% losing decisions, 8,365 → 681 failed trips, +₹152/q (95% CI ₹118–192), 40,411 decisions, 2023-01-01 to 2025-07-01 | `reports/backtest/20261114T040531Z_tomato_mm/summary.md`, `reports/submission/demo-evidence.md` |
| 12.1% vs 14.1% at 3 months; 69% closer; 78% direction; ranges 7.5 in 10 | `reports/assessment/20261202_assessment.md` §1 |
| 52 crops, 22-crop outlook, 112 windows | `docs/DECISIONS.md` D87; `reports/storage/20261204T181257Z_release/` |
| Bangarpet ₹13,500 for 50 crates, ₹175 per crate Offer Check | [Dated app responses](demo-examples.json) and [calculations](demo-evidence.md#the-three-decisions) for 15 and 16 December 2026 |
| 2.4 million KMV daily rows | [`docs/TECHNICAL.md`](../../docs/TECHNICAL.md#verification-record) (2,439,283 rows through 3 Dec 2026) |
| 384 backend tests, 21 browser tests | Test runs on 16 Dec 2026 and 4 Dec 2026 ([`docs/TECHNICAL.md`](../../docs/TECHNICAL.md#verification-record)) |
| 86.81 lakh holdings, 80% small or marginal | [NABARD State Focus Paper 2025-26, Karnataka](https://www.nabard.org/auth/writereaddata/tender/pub_2102250728421375.pdf); [Agriculture Census 2015-16](https://www.fao.org/fileadmin/templates/ess/ess_test_folder/World_Census_Agriculture/WCA_2020/WCA_2020_new_doc/IND_REP_ENG_2015_2016.pdf) |
| 43.2% of Kolar farmers borrow from commission agents, >8% a month | [UAS Bangalore, Mysore J. Agric. Sci. 2019](https://www.uasbangalore.edu.in/images/2019-4th-Issue/13.pdf) |
| SMS price information did not raise prices received | [Fafchamps & Minten, World Bank Economic Review 2012](https://web.stanford.edu/~fafchamp/rml.pdf) |
| Bharat-VISTAAR ₹150 crore; 56.32 lakh FPO members; Arya.ag 3.8%; ₹33 per farmer a year; 1–5% gains | `reports/Karnataka farmer income interventions.md` (PIB, Rural Voice and study links inside) |
