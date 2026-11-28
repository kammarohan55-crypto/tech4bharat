# F17 public cost evidence · 28 November 2026

## What the Store tab can quote

Enter the bag weight for wheat, maize or non-basmati paddy to see insured monthly base rent at five Karnataka CWC facilities. The rate depends on the facility category and the upper weight limit of the bag band. For example, 50 kg of non-basmati paddy at Tumkur costs ₹9.59 per bag per month, or ₹19.18 per quintal per month. The tariff applies from 1 April 2026 through 31 March 2027. Annex I lists the facilities and Annex II gives the bag rates in paise. A qualifying grower storing their own produce may receive a 30% rebate. Applicable taxes, extra services and actual availability depend on the arrangement. [CWC tariff and terms](https://cewacor.nic.in/Docs/REVISEDstorageTARIFFFY2627.pdf)

The rates apply to the named CWC facilities. The onion entry in Annex III applies at Ambad, Maharashtra. Karnataka also operates a separate state warehousing system. A dated facility quote is still needed for a Karnataka onion cold store or a KSWC customer rate. [CWC Annex III](https://cewacor.nic.in/Docs/REVISEDstorageTARIFFFY2627.pdf) · [Karnataka warehouse system directory](https://negd.gov.in/isl/Directory/statedata/422)

## What the historical cost studies measured

| Evidence | Published measurement | Limit for this project |
| --- | --- | --- |
| Karnataka onions, 125 farmers in five APMCs, October 2012 | Mean farmer transport to APMC ₹81.20/q plus unloading ₹4.40/q, total ₹85.60/q. Village marketing total ₹12.80/q. | The APMC commission cell is blank. The study gives historical costs by channel and place. Current route distances and charges are required to estimate a farmer's net gain. [CCI/ISEC, Table 4.9](https://www.cci.gov.in/images/marketstudie/en/docs1652438188.pdf) |
| Karnataka potatoes, 60 growers in Hassan and Belgaum, March 2011 | Pooled gross ₹762.50/q less ₹143/q marketing cost yielded ₹619.50/q net. | The thesis reports transport and loading per acre elsewhere. The ₹619.50/q is the return those surveyed growers received in that study. [UAS Bangalore, Tables 4.8 and 4.15](https://ageconsearch.umn.edu/record/113945/files/my%20thesis.pdf) |
| Karnataka French beans, 1995 | Producers spent ₹22.69/q on marketing, including ₹8.58 transport, ₹1.35 loading and unloading, and ₹11.84 commission. | The study measures French beans. Both routed app markets report “Beans (Whole)”. The paper's percentages divide up marketing expenditure. [IIHR study, Table 3](https://ageconsearch.umn.edu/record/265876/files/aerr-08-02-006.pdf) |

Loss studies also depend on crop, storage and duration. A Karnataka ambient-storage trial measured total onion weight loss over four months across 30 genotypes. Central-pool grain norms depend on factors including moisture, region and time in storage. Crop- and facility-specific monthly loss remains open where the project lacks measurements. [Karnataka onion trial](https://www.ijcmas.com/abstractview.php?ID=19859&SNo=375&vol=9-10-2020) · [DFPD quality control manual, §8](https://www.fciqms.in/dfpd/assets/images/pdf/Quality_Contol_Manual_27.06.2024.pdf)

## What the price records support

The development test compares each daily modal price with the last report for the same district, market, variety and grade within the previous seven calendar days. Eligibility and series selection use reports from before January 2023. The test ends on 30 November 2025, before the lockbox. It measures a short-term price baseline. F17's weekly storage forecasts have a separate live scoring protocol. [Run settings and results](../backtest/20261128T090221Z_crop_evidence/summary.json) · [F17 live protocol](../../docs/F17_LIVE_PROTOCOL.md)

| Crop | Eligible markets | Paired / eligible daily reports | Mean absolute error, ₹/q | Villages with two reachable markets |
| --- | ---: | ---: | ---: | ---: |
| Onion | 4 | 4,567 / 4,649 | 110.82 | 0 / 60 |
| Potato | 3 | 2,231 / 2,291 | 97.88 | 0 / 60 |
| Beans | 6 | 2,956 / 2,983 | 593.20 | 14 / 60 |

For beans, the two eligible destinations within 80 km were Kolar and Binny Mill (F&V), Bangalore. Kolar was nearest for 12 of the 14 villages. The matched reports cover 802 decision days from 1 January 2023 through 1 July 2025. These villages share two market-price histories.

At each decision the simulation used earlier prices, then scored the chosen destination against selling at home. It stayed at home 4,436 times and attempted 5,484 switches. On 1,308 switches the destination had no report, so the simulation used the next reported home price. The mean gross difference was **₹607.44/q per attempted switch**, with a median of ₹500/q. Average additional transport, wasted trips, commission, handling and losses would have to total less than ₹607.44/q for this simulated policy to show a positive mean net gain. Actual farmer earnings remain unmeasured. No eligible onion or potato market matched the current route cache. [Detailed result](../backtest/20261128T090221Z_crop_evidence/summary.json)

Reproduce from the repository root with `python -m maaru.cli backtest crop-evidence`. The run records the input hashes, configuration hash and code revision. Its working-tree marker includes a live manifest update and documentation edits. The report also records the exact calculation source file's fingerprint. [Input fingerprints](../backtest/20261128T090221Z_crop_evidence/data_snapshot.json) · [Configuration](../backtest/20261128T090221Z_crop_evidence/config.yaml)
