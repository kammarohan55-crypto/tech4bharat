<div align="center">

# Maaru-Mitra ಮಾರು&nbsp;ಮಿತ್ರ

**Where should I sell, what should I ask for, and can I afford to wait?**

A voice assistant for Karnataka’s farmers, in Kannada and English

**[▶&nbsp;Demo video (5 min)](https://raw.githubusercontent.com/kammarohan55-crypto/tech4bharat/refs/heads/main/reports/submission/maaru-mitra-demo.mp4)** ·
**[PDF](reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pdf)** ·
**[PPTX](https://raw.githubusercontent.com/kammarohan55-crypto/tech4bharat/refs/heads/main/reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pptx)**

<a href="https://raw.githubusercontent.com/kammarohan55-crypto/tech4bharat/refs/heads/main/reports/submission/maaru-mitra-demo.mp4"><img src="docs/images/demo-cover.jpg" width="880" alt="Download the five-minute Maaru-Mitra demo. Two phones show the Kannada voice screen and a comparison of nearby tomato markets."></a>

**Tech4Bharat 2026** · Agriculture &amp; Food Processing · **PS 6.1** · Agentic AI

[Film chapters and sources](reports/submission/demo-evidence.md) · [Android pilot](flutter.md) · [Submission answers](reports/submission/form-answers.md) · [Technical guide](docs/TECHNICAL.md)

</div>

## The problem

In the demo, a grower in Srinivaspur has **50 crates of tomatoes**. A trader offers ₹120 a crate at the farm. A distant mandi lists a better price, but the grower has to hire a truck, pay market fees and decide when the family will need cash.

Farmers we spoke with in Davanagere and Gangavathi described why a quick local sale can make sense. Checking several markets takes time, especially when the information is in English or requires typing on a phone. Those conversations shaped the Kannada voice input, the comparison after costs and the option to call a market office before leaving.

## How it works

The farmer can speak, type or fill in a form. Sarvam handles speech, Gemini extracts the details, and the farmer can correct them. **Python calculates the rupee amounts** from dated reports and the farmer’s inputs.

<picture>
  <source media="(max-width: 660px)" srcset="docs/images/how-it-works-mobile.svg">
  <img src="docs/images/how-it-works.svg" width="100%" alt="After confirming the details, choose a market comparison, a trader offer check or a storage plan. The demo gives ₹11,000 after costs in Bangarpet, ₹175 per crate to match the previous day's mandi price, and an estimated ₹1,437 less from storing paddy. The farmer decides. Booking is a separate mock demonstration.">
</picture>

The two tomato examples use different dates. The market board uses the provisional **16 December** rate. Offer Check uses the last completed trading day, **15 December**. The paddy plan is a separate research estimate. [See the three calculations](reports/submission/demo-evidence.md#the-three-decisions) · [Open the full diagram](docs/images/how-it-works.svg)

## Inside the app

| In the film | What the farmer can do |
| --- | --- |
| **0:32.5** · Farmer | Speak in Kannada or English, check the read-back and compare nearby mandis for [52 crops](docs/DECISIONS.md). See the extra cost that would cancel out a better price. |
| **1:15** · Prices | Refresh government reports, filter by district, compare sources and check the route, travel time and estimated truck hire. |
| **1:40** · Offer Check | Enter the trader’s offer, match the grade, include deductions and see the price per crate that would match the mandi payout. |
| **2:15** · Photo check | With consent, check visible crop condition. For tomatoes, see the estimated time to full red colour. |
| **2:35** · Store | Explore up to six months of price ranges for [22 crops](reports/storage/20261204T181257Z_release/release.json), inspect past errors, compare rent and loan costs, then save and reopen a plan. |
| **3:35** · News and schemes | Listen to the Farm Brief, check village weather and IMD advisories, find official scheme links or call a local horticulture office. |
| **4:10** · Android pilot | Reopen previously saved prices and briefs offline. The [Android guide](flutter.md) explains which tools open in the web app. |
| **4:25** · Evidence | Inspect past forecast errors, the cost assumptions and the results of simulated selling decisions. |

<details>
<summary><b>View six screens in Kannada and English</b></summary>

<table>
<tr>
<td align="center" width="33%"><img src="docs/images/app-home_kn.jpg" width="220" alt="Kannada microphone and consent checkbox"><br><b>Voice input</b></td>
<td align="center" width="33%"><img src="docs/images/app-sell_en.jpg" width="220" alt="Estimated proceeds before costs at nearby tomato markets"><br><b>Market comparison</b></td>
<td align="center" width="33%"><img src="docs/images/app-offer_en.jpg" width="220" alt="Trader payout compared with the estimated mandi payout"><br><b>Offer Check</b></td>
</tr>
<tr>
<td align="center"><img src="docs/images/app-store_en.jpg" width="220" alt="Paddy price history, forecast range and minimum support price"><br><b>Storage outlook</b></td>
<td align="center"><img src="docs/images/app-prices_en.jpg" width="220" alt="Dated prices from two official sources"><br><b>Prices</b></td>
<td align="center"><img src="docs/images/app-news_kn.jpg" width="220" alt="Kannada Farm Brief with local weather and an IMD bulletin"><br><b>Farm Brief</b></td>
</tr>
</table>

</details>

## Results measured on real data

**How often did the chosen market pay less than selling at home?** We replayed [40,411 tomato selling decisions](reports/backtest/20261114T040531Z_tomato_mm/summary.md) across 60 sample villages in Kolar and Chikkaballapur, from January 2023 to July 2025. The research rule used only information available before each decision day.

<p align="center">
  <img src="docs/images/backtest-risk.svg" width="760" alt="In the historical simulation, the share losing over ₹50 per quintal against selling at home was 25.6% for the price board and 2.6% for the research rule. Failed trips numbered 8,365 and 681 respectively.">
</p>

The simulated mean gain over selling at home was **₹152 per quintal** (95% confidence interval ₹118–192). The median was **₹0**. Against the price board, the mean difference was only ₹4 per quintal, with an interval spanning zero. The clearest result was fewer large losses. [Methods and cost assumptions](docs/TECHNICAL.md#results-in-detail)

**How accurate were the storage forecasts?** Across [154 three-month forecasts for 2026](reports/assessment/20261202_forecast_2026/summary_by_horizon.csv), typical error was **12.1%** for the model and **14.1%** for carrying the last price forward. The estimated range contained the actual price about three times in four. [Forecast evaluation](reports/assessment/20261202_assessment.md)

### What the prototype can do today

- **Market comparisons** rank fresh reports by gross proceeds, using distance to break ties. A cost entered by the farmer applies to every destination. The app shows route-specific truck estimates separately.
- **Research results** describe historical simulations. The live comparison uses a [different rule](backend/maaru/agent/compare.py). A field pilot is still needed to measure what farmers actually receive.
- **Storage forecasts** show uncertainty and past errors. No crop passed the project’s threshold for recommending storage.
- **MOCK partner actions** run in a separate [LangGraph backend demonstration](backend/maaru/agent/graph.py). The farmer screens cannot book a truck, reserve a warehouse, issue a loan or list produce on e-NAM.

## Technical design

| Component | Implementation |
| --- | --- |
| Web and Android | React, TypeScript and Vite for the mobile web app, Flutter for the Android pilot, Leaflet for maps |
| Speech and photos | Sarvam speech recognition and playback, Gemini for structured inputs and visible crop checks, MobileNetV2 for tomato ripeness |
| Calculations | FastAPI and Python for [market comparisons](backend/maaru/agent/compare.py), [offers](backend/maaru/offers.py) and [storage](backend/maaru/holdsell/) |
| Forecasts | LightGBM, AutoETS, Chronos-2 and TimesFM, with historical tests and uncertainty ranges |
| Sources | Agmarknet, Krishi Marata Vahini, OpenStreetMap, IMD, Open-Meteo and published warehouse and credit rates. [Source register](docs/DATA_SOURCES.md) |

[Architecture](docs/TECHNICAL.md#architecture) · [Verification record](docs/TECHNICAL.md#verification-record) · [Known limits](docs/TECHNICAL.md#known-limits)

## Pilot and business model

We plan to test the app with a farmer producer organisation and a JanAI Café in Kolar. The pilot would record the offer at the farm, actual transport costs, prices received and payment timing. A local adviser could help farmers without smartphones compare options or arrange a shared trip.

The goal is to keep the service free for farmers. Potential revenue comes from government licences, subscriptions for farmer producer organisations and partner-paid referrals. [Market research](reports/Karnataka%20farmer%20income%20interventions.md) · [Scale and jobs in the presentation](reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pdf)

## Run locally

The [setup guide](docs/TECHNICAL.md#set-up-on-a-new-pc-windows) lists the keys and data files each feature needs. The public repository includes the published forecasts and reports. Village search, the tomato model and the detailed market-by-variety outlook need additional local files.

<details>
<summary><b>Windows quick start with Python 3.11 and Node.js</b></summary>

```powershell
git clone https://github.com/kammarohan55-crypto/tech4bharat.git
cd tech4bharat
py -3.11 -m venv backend/.venv
backend\.venv\Scripts\python.exe -m pip install -e "backend[dev]"
npm --prefix frontend ci
npm --prefix frontend run build
Copy-Item .env.example .env
```

Add your own provider keys to the local `.env` file, then start the web app.

```powershell
backend\.venv\Scripts\python.exe -m maaru.cli api serve --prod --port 8080
```

Open [localhost:8080](http://localhost:8080). See [testing](docs/TECHNICAL.md#test-everything) and [weekly updates](docs/TECHNICAL.md#weekly-store-refresh).

</details>

## Submission files

| Material | Link |
| --- | --- |
| Five-minute walkthrough | [MP4 · 720p · 67 MB](reports/submission/maaru-mitra-demo.mp4) · [Chapters, calculations and credits](reports/submission/demo-evidence.md) |
| 13-slide presentation | [View PDF](reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pdf) · [Editable PowerPoint with speaker notes](reports/submission/Maaru-Mitra_Tech4Bharat2026_PS6-1.pptx) |
| Android pilot | [Download APK](https://raw.githubusercontent.com/kammarohan55-crypto/tech4bharat/refs/heads/main/mobile/distribution/maaru-mitra-pilot.apk) · [Connect to a backend](flutter.md) |
| Supporting material | [Form answers and sources](reports/submission/form-answers.md) · [Project decisions](docs/DECISIONS.md) · [Progress log](docs/PROGRESS.md) |
