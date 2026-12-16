# Maaru-Mitra demo guide

**[Download the five-minute film](https://raw.githubusercontent.com/kammarohan55-crypto/tech4bharat/refs/heads/main/reports/submission/maaru-mitra-demo.mp4)** · [View slides](Maaru-Mitra_Tech4Bharat2026_PS6-1.pdf) · [PowerPoint](Maaru-Mitra_Tech4Bharat2026_PS6-1.pptx) · [README](../../README.md)

The film follows two decisions in the Kannada and English web app. A tomato grower compares nearby markets with a trader’s offer. A paddy grower checks whether a later sale could cover the cost of waiting.

## Film chapters

| Start | What to look for |
| --- | --- |
| 0:00 | Harvest day in Karnataka, falling prices and rising costs |
| 0:25 | Maaru-Mitra and the selling decision |
| 0:32.5 | Consent, voice or text, confirmation and correction |
| 0:45 | Compare five mandis in Kannada and call the market office |
| 1:15 | Refresh two price sources and filter by district |
| 1:27.5 | Map the route from Srinivaspur to Bangarpet and estimate mini-truck hire |
| 1:40 | Match a trader’s offer to a completed market day in Offer Check |
| 2:15 | Check the tomato’s colour and estimate time to full red at the forecast temperature. This does not measure spoilage. |
| 2:35 | Review monthly paddy prices, forecast ranges and past errors |
| 3:05 | Include warehouse rent, interest and travel, compare months and reopen a saved plan |
| 3:35 | Listen to the Farm Brief, check the village weather and open the IMD advisory |
| 3:55 | Find official schemes, district horticulture offices and the Kisan Call Centre |
| 4:10 | Android pilot and offline access to saved prices and briefs |
| 4:15 | **MOCK** demonstration of a transport approval in a separate backend test |
| 4:25 | Historical tomato results and forecast errors |
| 4:42.5 | The farmer makes the final choice |

## The three decisions

The [selected app responses](demo-examples.json) separate dated market observations from example inputs. Market prices are in rupees per quintal (100 kg). The trader quotes rupees per crate. The [source register](../../docs/DATA_SOURCES.md) identifies S21 as Krishi Marata Vahini and S3b as the variety-wise Agmarknet feed. The film shows calculations for demonstration purposes. No farmer sale took place.

### Where to sell on 16 December

Fifty tomato crates of 15 kg each weigh 7.5 quintals. At the provisional Bangarpet price of ₹1,800 per quintal, that gives ₹13,500 before costs. Subtract the example ₹2,500 for the trip and selling fees to get **₹11,000**.

The app uses the same entered expense for every market. Bangarpet leads the nearest market by ₹5,002 at equal costs. Extra charges for the longer trip can erase that advantage. The separate one-way truck estimate does not automatically change the ranking. [Comparison logic](../../backend/maaru/agent/compare.py)

### What to ask the trader

Offer Check uses the completed **15 December** Bangarpet report for the matching grade. At ₹1,500 per quintal the mandi payout is ₹11,250 before costs and ₹8,750 after the example ₹2,500 expense. The example offer of ₹120 per crate gives ₹6,000. With no trader deductions, **₹175 per crate** would match the estimated mandi payout. [Offer calculation](../../backend/maaru/offers.py)

### Whether to store paddy

The Karnataka reference price for the week of 23 November was ₹3,213 per quintal. Ten quintals give ₹32,130 at that reference. The [4 December research release](../storage/20261204T181257Z_release/release.json) shows a March 2027 range of ₹2,928–₹3,579 per quintal. The central estimate is ₹3,209.

The app applies [Tumkur warehouse rent](https://cewacor.nic.in/Docs/REVISEDstorageTARIFFFY2627.pdf) of ₹19.18 per quintal per month for three months, an example ₹500 round trip and [on-time KCC repayment](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2131989) at 4% annually. The resulting March estimate is ₹30,693, **₹1,437 less** than selling now. Weight and quality losses are excluded. The comparison assumes the same selling costs at both dates. The statewide forecast is a research estimate. The film does not demonstrate the separate market-by-variety research panel.

## What the evidence means

The [tomato backtest](../backtest/20261114T040531Z_tomato_mm/summary.md) covers 40,411 simulated decisions in 60 sample villages from 1 January 2023 to 1 July 2025. The base case uses 2015–16 transport bands, equal commission, zero risk tolerance and published modal prices before handling and transit losses.

The price-board strategy lost more than ₹50 per quintal against selling at home in 25.6% of decisions. The research rule did so in 2.6%. The simulation counts trips to markets with no report that day as failed trips. It counted 8,365 for the price board and 681 for the research rule. Neither count measures actual travel by farmers. See [metrics](../backtest/20261114T040531Z_tomato_mm/metrics.json) and the [separate 2026 storage forecast assessment](../assessment/20261202_assessment.md).

## Recording and playback

The film uses real app captures from 16 December 2026, edited for timing with close-ups and touch indicators. The two handheld shots use screen replacements. The Android scene uses a pilot screenshot. Speech and listening features are shown visually over an instrumental score. The tomato example uses a still from Andi Farruku’s footage. The transport example runs separately in the backend. All partner actions are **MOCK**, with no real bookings or payments.

The HD file runs for 5:00 at 1280 × 720, with 7,200 frames at 24 fps, stereo AAC and 17 chapter markers. Its SHA-256 is `30a23abdc9ac46ec4b025d6065e585844bbb0a09f4e4b3537b47c035c7369ec0`.

[November recording and original evidence notes](demo-evidence-2026-11-28.md)

## Music

**Before the Truck Leaves** is an original instrumental score arranged for this cut. The 120 bars move from D minor into D major at 96 beats per minute. Piano, flute, harp, strings, hand percussion and synthesized sounds accompany the film. All location audio is muted. There is no voice-over.

The recorded instruments come from [Versilian Studios Chamber Orchestra 2, Community Edition](https://versilian-studios.com/vsco-community/), distributed under [CC0](https://creativecommons.org/publicdomain/zero/1.0/). See the [instrument library revision](https://github.com/sgossner/VSCO-2-CE/tree/440300901dfe9275fd84e0b7763af1f8443ae62e). No third-party song or pre-recorded music track is mixed into the film.

## Headlines in the opening

The opening shows the headlines in a custom layout with each outlet and publication date. All reporting belongs to the respective publishers. The footage is illustrative.

- 10 seconds · [NDTV Profit, 1 December 2022, on Karnataka tomato and onion prices](https://www.ndtvprofit.com/business/tomato-onion-prices-crash-in-karnataka-after-bumper-harvest-10084220)
- 15 seconds · [The New Indian Express, 11 April 2025, on fuel and cold storage costs](https://www.newindianexpress.com/cities/bengaluru/2025/Apr/11/fuel-price-hike-cold-storage-crunch-hit-karnatakas-horticulture-sector-hard)

## Footage

The following videos were sourced from [Pexels under its free-use licence](https://www.pexels.com/license/). They were cropped, paced and colour-graded for this production. Some clips appear more than once. The people and locations illustrate the story. No interview, participation in an app trial or product endorsement is implied.

| First appearance | Video | Contributor |
| --- | --- | --- |
| 0:00 | [Drone View over Farm Fields at Sunrise](https://www.pexels.com/video/drone-view-over-farm-fields-at-sunrise-13228549/) | Erhan Dayı |
| 0:05 | [Cinematic Indian Farmer Working in Rice Field](https://www.pexels.com/video/cinematic-indian-farmer-working-in-rice-field-35644814/) | Subham Das |
| 0:10 | [Tomatoes in the Market](https://www.pexels.com/video/tomatoes-in-the-market-8108468/) | Steven HAuse |
| 0:15 | [Indian Rural Road With Freight Trucks and Bikes](https://www.pexels.com/video/indian-rural-road-with-freight-trucks-and-bikes-32201083/) | Arunangshu Banerjee |
| 0:20 | [Aerial View of Rural Indian Road and Fields](https://www.pexels.com/video/aerial-view-of-rural-indian-road-and-fields-35493672/) | Bhumik Photography |
| 0:25 | [Aerial View of Lush Rice Fields in Kerala](https://www.pexels.com/video/aerial-view-of-lush-rice-fields-in-kerala-35440605/) | Anil Sharma |
| 0:32.5 | [Close-up View of Hand Holding Smartphone](https://www.pexels.com/video/close-up-view-of-hand-holding-smartphone-12280180/) | Mger Akopyan |
| 1:27.5 | [Aerial View of Rural Road with Red Truck](https://www.pexels.com/video/aerial-view-of-rural-road-with-red-truck-35556556/) | NGUYỄN THÀNH NHƠN |
| 1:40 | [Vibrant Indian Market with Vendor Selling Vegetables](https://www.pexels.com/video/vibrant-indian-market-with-vendor-selling-vegetables-29695848/) | Nishant Aneja |
| 2:10 | [Local Market Scene: Buying Fresh Tomatoes](https://www.pexels.com/video/local-market-scene-buying-fresh-tomatoes-36424373/) | Faisal Ibne Kalam |
| 2:15 | [Close Up of a Tomato Plant](https://www.pexels.com/video/close-up-of-a-tomato-plant-6520478/) | ROMAN ODINTSOV |
| 2:17.5 | [Close Up Video of a Tomato](https://www.pexels.com/video/close-up-video-of-a-tomato-5765539/) | Andi Farruku |
| 2:20 | [Close Up Footage Of A Small Tomato](https://www.pexels.com/video/close-up-footage-of-a-small-tomato-3650329/) | Dapur Melodi |
| 2:35 | [Close Up View of a Rice Field](https://www.pexels.com/video/close-up-view-of-a-rice-field-5222303/) | Srini B |
| 3:55 | [Farmers working in crop field during golden hour in North India](https://www.pexels.com/video/farmers-working-in-crop-field-during-golden-hour-in-north-india-18883013/) | Mehtab Singh Edhan |
| 4:10 | [Hand Holding Cellphone with Green Screen](https://www.pexels.com/video/hand-holding-cellphone-with-green-screen-12039562/) | Mger Akopyan |

## Map, in-app photographs and type

The route screen credits [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) and [Leaflet](https://leafletjs.com/). Price reports are from [data.gov.in](https://www.data.gov.in/) and [Krishi Marata Vahini](https://krishimaratavahini.karnataka.gov.in/). The Farm Brief uses [Open-Meteo](https://open-meteo.com/) for the displayed weather and references [IMD](https://mausam.imd.gov.in/).

The following photos were cropped, resized and converted to WebP for the app. They retain the [CC BY-SA 4.0 licence](https://creativecommons.org/licenses/by-sa/4.0/). See the [project photo credits](../../frontend/public/news/credits.txt).

- [Vegetable stall](https://commons.wikimedia.org/wiki/File:Vegetable_stall.JPG) by S N Barid
- [Flooded paddy field, Raichur, Karnataka](https://commons.wikimedia.org/wiki/File:Flooded_paddy_field_Raichur_Karnataka_India_monsoon_irrigation_July_2025.jpg) by Vraj Acharya, WELL Labs
- [Farmer manually harvesting rice in Raichur, Karnataka](https://commons.wikimedia.org/wiki/File:Farmer_manually_harvesting_rice_in_Raichur,_Karnataka.jpg) by Nanditha Gogate, WELL Labs

The film uses [DM Sans](https://github.com/google/fonts/tree/main/ofl/dmsans), [Newsreader](https://github.com/google/fonts/tree/main/ofl/newsreader) and [Noto Sans Kannada](https://github.com/google/fonts/tree/main/ofl/notosanskannada) under the SIL Open Font License. Maaru-Mitra branding and the interface come from the project.
