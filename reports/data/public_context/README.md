# Public evidence for F17

## Opening foodgrain stocks

`stocks.json` contains 85 consecutive all-India opening balances from January 2019 through January 2026. The four measures are rice, wheat, coarse grains and their published total, in lakh metric tonnes. Eighty-two overlapping monthly observations agreed across bulletin vintages. The independently published quarterly table matched both wheat and rice in all 25 overlapping quarters. The norms and the differences from each norm apply to those quarter dates only. Unmilled paddy stock was not reported in the selected tables. The October 2026 Karnataka figure is a separate state observation. [Stock reports and source fingerprints](sources.json)

The original September 2022, May 2023 and May 2024 PDFs are archived locally. The December 2025 original URL returned HTTP 404. Its indexed official table was accessible, and its numeric cells from printed page 12 are preserved in `dfpd_dec2025_table.csv`. Columns retain the monthly order and blank source cells. The parser checks the overlapping months and reported totals each time it runs. File creation or modification dates in the PDFs do not establish individual historical publication dates. The conservative observation date for this historical extract is 28 November 2026. [December 2025 bulletin](https://dfpd.gov.in/WriteReadData/FoodBulletinUploadDocuments/8cc19261-0d0a-4ca7-b589-ab8708fb1b4d_Foodgrains%20Bulletin%20for%20December%2C%202025.pdf)

## Karnataka rice area and production

`karnataka_rice_district_season.csv` contains all 1,195 official Karnataka rows labelled **Rice**, covering 30 districts in crop years 1997–2014. The national DES catalogue defines area in hectares and production in tonnes. The script derives kg/ha and preserves the original crop and district names. Both pages of the official OGD API matched the public CSV mirror exactly on all keys and both measurements. The OGD API reports an update on 13 July 2021. Earlier release dates for each crop year could not be established. [DES catalogue](https://www.data.gov.in/catalog/district-wise-season-wise-crop-production-statistics-0)

The plan asks for district-season observations through 2022–23. The newer national DES query service timed out. Karnataka’s public 2021–22 catalogue distinguishes annual paddy and rice. ICAR’s district dashboard offers state, district and year filters. Neither establishes a complete Kharif extension and its publication history here. Use the source label **Rice** for the published quantity, since a conversion into unmilled paddy would need a separate documented conversion. [DES query service](https://data.desagri.gov.in/website/crops-apy-report-web) · [Karnataka final estimates](https://karnataka.data.gov.in/catalog/final-estimates-area-production-and-yield-principal-crops-karnataka-202122) · [ICAR district dashboard](https://icar-iirr.org/Rice_APY_Dashboard/?view=district)

## Historical crop comparisons

`paddy_chain.json` gives complete-district annual observations and sign comparisons separately for all six irrigation commands. For Cauvery, 10 of 16 year-to-year changes in stored water and district Kharif area had the same sign. The crop-year bootstrap interval was 44%–81%. The area and production changes had the same sign in 14 of 16 comparisons. The map has a desk check only. The 31 August design date can follow planting, the data aggregate entire districts, and qualifying seasons differ by command. The archive ends before F17 development. A production-to-price link using historically available production estimates remains unverified.

`copra_chain.json` and `copra_rain_comparisons.csv` report both specified lagged rain windows at every F17 horizon. In all 12 comparisons, the annual-block 90% interval for rising prices after a rain deficit included 50%. The underlying records use first-Monday issues, frozen pre-2015 KMV arrival weights, the ERA5 availability lag, and outcomes ending by 30 November 2025. Nine months is a research horizon. Both reports mark farmer-facing causal stories ineligible. No model fitting, prioritisation of a favourable horizon or lockbox evaluation is part of the extraction.

## Reproduction

Restore the local raw files listed in `manifest_entries.json` and the existing project data inputs named in `copra_chain.json`, along with `data/processed/reservoirs_ka.parquet` and `config/reservoir_command.yaml`. `sources.json` records retrieval URLs, times and SHA-256 fingerprints. The official OGD pages use the state's and crop's names as filters, a page size of 1,000 and offsets of 0 and 1,000. Requests to the official API require a privately configured data.gov.in key.

Run from the repository root with the backend environment. The stock parser requires a Python environment with `pdfplumber`. It can run separately from the backend environment.

```text
python backend/scripts/f17/public_context_stocks.py
python backend/scripts/f17/public_context_apy.py
python backend/scripts/f17/public_context_copra.py
```

The stock and APY scripts verify each raw input hash before reading its contents. The rice reconciliation fails on differing keys, values, duplicate keys, invalid areas or incomplete API pages. The stock reconciliation fails on missing months, changed sources, misaligned columns or disagreement with the quarterly official figures. Each diagnostic includes the hashes of its calculation inputs or an accompanying source record.
