<div align="center">

# ಮಾರು ಮಿತ್ರ · Maaru-Mitra

### A Kannada voice assistant that tells a small farmer **where and when to sell**, using real mandi prices

Tech4Bharat 2026 · Theme 6 Agriculture & Food Processing · **PS 6.1 "Farmers sell at the wrong time, place and price"** · Agentic AI

**[Demo video (3 min)](reports/submission/maaru-mitra-demo.mp4)** ·
**[Presentation (PDF, 13 slides)](reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pdf)** ·
**[Android app (APK)](mobile/distribution/maaru-mitra-pilot.apk)** ([install notes](flutter.md)) ·
**[Submission answers](reports/submission/form-answers.md)**

</div>

---

## The problem

A small farmer in Kolar has 50 crates of tomatoes and one day to sell them. A trader at the farm gate makes an
offer. Is it fair? Would a mandi farther away pay more after the truck? Will the price be better next month?

Price apps show a list of prices, but research found that price information alone did not raise the prices
farmers received ([Fafchamps & Minten, 2012](https://web.stanford.edu/~fafchamp/rml.pdf)). Our own replay of real
tomato prices shows why: chasing yesterday's best price **did worse than simply selling at home in 1 of every 4
decisions**.

## What Maaru-Mitra does

The farmer speaks in Kannada. The app answers with the **money left in hand**, not just the highest price:

| | |
|---|---|
| **Where to sell today** | Today's official prices at nearby mandis for **52 crops** from two government sources (Agmarknet and Karnataka's Krishi Marata Vahini), road distance, the money for the farmer's own quantity (minus their own costs), truck hire, the break-even trip cost and the mandi's official phone number |
| **Offer Check** | The farmer says the trader's offer; the app compares take-home amounts and says the minimum price to ask for |
| **Store or sell** | A weekly 1–6 month price outlook for **22 storable crops**, with its measured accuracy, and a store-or-sell calculator using official warehouse rent and loan rates |
| **Farm Brief** | The daily IMD Karnataka agromet bulletin, village weather and crop news, read aloud in Kannada |
| **Photo check** | One photo of the produce → condition and keep-or-sell advice; tomatoes also get days until fully ripe |

<table>
<tr>
<td align="center" width="33%"><img src="docs/images/app-home_kn.jpg" width="220" alt="Home screen in Kannada with a large microphone button and a consent checkbox"><br><sub><b>Speak in Kannada</b>, consent first</sub></td>
<td align="center" width="33%"><img src="docs/images/app-sell_en.jpg" width="220" alt="Where to sell results: Bangarpet best today with 13,500 rupees for 50 crates, Kolar with the APMC office phone number"><br><sub><b>Where to sell</b>: money for 50 crates at each mandi</sub></td>
<td align="center" width="33%"><img src="docs/images/app-offer_en.jpg" width="220" alt="Offer Check comparing a trader's offer with the mandi take-home"><br><sub><b>Offer Check</b>: is the trader's price fair?</sub></td>
</tr>
<tr>
<td align="center"><img src="docs/images/app-store_en.jpg" width="220" alt="Store tab: paddy price outlook chart with likely range and MSP line"><br><sub><b>Store or sell</b>: outlook with its likely range</sub></td>
<td align="center"><img src="docs/images/app-prices_en.jpg" width="220" alt="Prices tab comparing two official price sources by mandi"><br><sub><b>Prices</b> from two official sources</sub></td>
<td align="center"><img src="docs/images/app-news_kn.jpg" width="220" alt="Farm Brief in Kannada with the IMD agromet bulletin and weather"><br><sub><b>Farm Brief</b>, read aloud in Kannada</sub></td>
</tr>
</table>

The same screens run as a website (phone and desktop) and as a Kannada-first Android app.

## Results, measured on real data

<table>
<tr>
<td align="center" width="25%"><h3>25.6%&nbsp;→&nbsp;2.6%</h3><sub>tomato decisions that lost over ₹50 a quintal against selling at home (price-board app → Maaru-Mitra)</sub></td>
<td align="center" width="25%"><h3>8,365&nbsp;→&nbsp;681</h3><sub>wasted trips to a mandi that did not trade that day</sub></td>
<td align="center" width="25%"><h3>+₹152</h3><sub>a quintal: average gain over selling at home (95% CI ₹118–192)</sub></td>
<td align="center" width="25%"><h3>12.1%&nbsp;vs&nbsp;14.1%</h3><sub>3-month price outlook error on unseen 2026 prices, against "price stays the same"</sub></td>
</tr>
<tr>
<td align="center"><h3>52 crops</h3><sub>in "where to sell", from two official price sources</sub></td>
<td align="center"><h3>2.4 million</h3><sub>daily Karnataka market rows (2002–2026) behind the store outlook</sub></td>
<td align="center"><h3>89.8%</h3><sub>tomato ripeness accuracy on 1,996 hand-labelled tomatoes (on the 98% it answers)</sub></td>
<td align="center"><h3>384 + 21</h3><sub>backend tests and browser tests (Kannada and English, 360 px phones)</sub></td>
</tr>
</table>

<p align="center">
<img src="docs/images/backtest-risk.svg" width="760" alt="Bar charts. Decisions that lost over 50 rupees a quintal: price-board app 25.6 percent, Maaru-Mitra 2.6 percent. Trips to a mandi that did not trade: price-board app 8,365, Maaru-Mitra 681.">
</p>

**How we measured it.** We replayed real Agmarknet tomato prices for 60 villages around Kolar and Chikkaballapur,
day by day from January 2023 to July 2025 (40,411 decisions), using only data available the day before each
decision. The price outlook was frozen with data to November 2025 and then checked once on 2026 prices it had
never seen. Every number links to the run that produced it: [backtest](reports/backtest/20261114T040531Z_tomato_mm/summary.md) ·
[2026 check](reports/assessment/20261202_assessment.md) · [all sources](reports/submission/form-answers.md#sources-for-every-number).

<details>
<summary><b>What these results do not show (honest limits)</b></summary>

- The backtest uses simulated decisions on real prices. The price a farmer actually receives has not been measured
  yet; a field pilot will do that.
- On most days the home mandi *is* the best choice, so the median gain is ₹0. The value is in avoiding the bad days.
- The price outlook is a guide, not a promise: it missed sharp 2026 jumps. No crop gets a "store it" call yet,
  because the cautious rule never passed.
- Bookings for transport, warehouse, loans and e-NAM are **MOCK** (labelled in the app) until partner APIs exist.
  The approval-gated agent that will run them is built and tested in the backend; connecting it to the farmer
  screens is the next step.

Full detail: [docs/TECHNICAL.md](docs/TECHNICAL.md#known-limits).
</details>

## How it works

```mermaid
flowchart TD
    F(["Farmer speaks Kannada<br/>'50 crates of tomato, Kolar'"]) --> S["Sarvam AI<br/>speech to text"]
    S --> G["Gemini fills a strict form<br/>crop · quantity · village<br/>(never does maths)"]
    G --> C{"Farmer confirms<br/>the read-back"}
    C -- yes --> M["Code computes the money<br/>price × quantity − farmer's own costs<br/>truck hire and break-even shown beside it"]
    D[("Official data<br/>Agmarknet · Krishi Marata Vahini<br/>OpenStreetMap roads · IMD · CWC rates")] --> M
    M --> A(["Answer on screen<br/>and read aloud in Kannada"])
```

**Six rules we do not break:** real data only (every number traces to an official dataset or a sourced line) ·
no look-ahead in any test · the AI never computes money · the farmer decides every step · consent before voice,
photos or personal data · anything mocked is labelled MOCK.

<details>
<summary><b>Tech stack</b></summary>

| Part | Tools |
|---|---|
| AI | Google Gemini (strict-JSON understanding, photo check), Sarvam AI (Kannada speech in and out), LangGraph agent with approval gates, MobileNetV2 (tomato ripeness) |
| Forecasting | LightGBM, AutoETS, Chronos-2 and TimesFM 2.5 in an accuracy-weighted ensemble; walk-forward tests with leakage checks |
| Backend | Python 3.11, FastAPI, DuckDB, Parquet |
| Apps | React + TypeScript PWA (phone and desktop), Flutter Android app, Leaflet maps |
| Quality | pytest, Vitest, Playwright browser tests in Kannada and English with accessibility checks |
| Data | Agmarknet (data.gov.in), Krishi Marata Vahini, IMD, Open-Meteo, OpenStreetMap, CWC tariff, RBI KCC rates, MSP |

Architecture, every result table and setup steps: [docs/TECHNICAL.md](docs/TECHNICAL.md).
</details>

## Why it can grow

- **Reach:** Karnataka alone has 86.81 lakh farm holdings, about 80% small or marginal. Agmarknet is national, so
  another state needs only its price portal and a language pack.
- **Free for farmers, paid by those who gain:** government licences (agriculture departments, Raitha Samparka
  Kendras), FPO subscriptions, referral fees paid by warehouses, banks (e-NWR and KCC loans) and transport
  partners, and an optional success fee charged only on a recorded gain.
- **Jobs:** JanAI Café "sell advisors", local young people and women, run the app for farmers without smartphones,
  pool trips and handle warehouse or loan paperwork, earning per assisted sale and referral.
- **Low running cost:** public data APIs, open-source models, cached road distances and short AI calls.
- **Next:** a three-month pilot with one FPO and a JanAI Café in Kolar to record the price farmers actually receive.

Sources for these figures: [submission answers](reports/submission/form-answers.md#sources-for-every-number).

## For judges: where to find each criterion

| Criterion | Where to look |
|---|---|
| Working prototype | [Demo video](reports/submission/maaru-mitra-demo.mp4) · [Android APK](mobile/distribution/maaru-mitra-pilot.apk) · screens above |
| Architecture | [How it works](#how-it-works) · [technical guide](docs/TECHNICAL.md#architecture) |
| Quality of AI | [Results](#results-measured-on-real-data) · [forecast and photo-check tables](docs/TECHNICAL.md#results-in-detail) |
| Innovation | Money in hand instead of the highest price; risk-aware advice; accuracy shown to the farmer |
| Problem relevance | [The problem](#the-problem) · [research on Karnataka farmers](reports/Karnataka%20farmer%20income%20interventions.md) |
| Market, business model, scale, jobs | [Why it can grow](#why-it-can-grow) · [presentation](reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pdf) |

<details>
<summary><b>Run it yourself</b></summary>

Windows, Python 3.11 and Node.js 20+:

```powershell
git clone https://github.com/kammarohan55-crypto/tech4bharat.git
cd tech4bharat
py -3.11 -m venv backend/.venv
backend\.venv\Scripts\python -m pip install -e "backend[dev]"
npm --prefix frontend install
npm --prefix frontend run build
copy .env.example .env    # add your own data.gov.in, Gemini and Sarvam keys
backend\.venv\Scripts\python -m maaru.cli api serve --prod --port 8080
```

Open http://localhost:8080. Data files, tests and the weekly refresh: [docs/TECHNICAL.md](docs/TECHNICAL.md#set-up-on-a-new-pc-windows).
</details>

<details>
<summary><b>What is in this repository</b></summary>

| Folder | Contents |
|---|---|
| `frontend/` | The farmer web app (six tabs: Farmer, Prices, Store, News, Schemes, Evidence) |
| `backend/maaru/` | API, data pipelines, cost model, forecasts, backtest, agent, speech and AI adapters |
| `mobile/` | Flutter Android app and the pilot APK |
| `reports/` | Every measured result, the weekly store outlooks and the submission files |
| `config/` | Sourced assumptions, mandis, crops and official contacts |
| `docs/` | [Technical guide](docs/TECHNICAL.md), [design decisions](docs/DECISIONS.md), [data sources](docs/DATA_SOURCES.md), [progress log](docs/PROGRESS.md) |
| `field/` | Farmer interview and transport-quote templates for the field pilot |

Raw data (about 7 GB) is not on GitHub; every file is listed with its SHA-256 in `data/manifest.json`.
</details>
