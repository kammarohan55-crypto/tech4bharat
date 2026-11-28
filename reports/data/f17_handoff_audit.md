# F17 handoff data audit

28 November 2026. Local evidence from the F17 checkout. This audit covers market identities, route endpoints and crop costs for the short-horizon selling advisor.

| Question | Local result | What still needs evidence |
| --- | --- | --- |
| How many rename suggestions need review? | The current S3b price table reproduces **201** candidate rows across 57 distinct old/new spelling pairs. The handoff's 109 covers tomato (55) and onion (54). Potato adds 48 and beans adds 44. The three dated CSVs from 7, 8 and 14 November are byte-identical. | All 201 confirmation fields are blank. In 59 rows the district labels differ. In 51 rows the old and new identifiers reported prices for the same commodity on at least one common trading date. Check official market identity or local records before joining the series. |
| Where do the routes end? | All 12 configured points match the coordinates in their manifest-verified OSM responses. OSM classified ten as towns, one as a city and one as a suburb. Each point has an S1 candidate within 0.1–1.2 km, using the nearest candidate for each market. One alternate S1 code for Srinivasapur is 387 km away. The cache contains 720 positive, distinct OSRM routes across 60 villages and 12 destinations. | All 12 points retain `human_checked: false`. The venue entrance still needs confirmation before claiming the road distance goes to that entrance. |
| Which other crops can support a rupee-gain claim? | The clean price history has 103,079 onion rows, 76,293 potato rows and 72,599 beans rows. The coverage report marks 4, 3 and 6 market–crop pairs eligible, respectively. The net-proceeds calculation raises `AssumptionMissing` for each of these crops. The local field directory contains two header-only CSV templates. | Crop-specific transport, handling and applicable loss costs still need evidence, followed by a crop-specific backtest. F17's separate storage research does not establish a gain from choosing a different mandi. |

## Reproduce from the project root

Run the following in the project's backend Python environment. The checks read the existing files. The unit inputs in the cost check solely exercise its missing-cost guard.

```python
from collections import Counter
from pathlib import Path
import hashlib, json
import maaru  # Windows native library import order
import pandas as pd
import yaml
from maaru.config import AssumptionMissing
from maaru.costs.net import Scenario, net_per_quintal
from maaru.data.pipeline import rename_candidates

prices = pd.read_parquet("data/processed/prices_daily_s3b.parquet")
files = sorted(Path("reports/data").glob("market_rename_candidates_*.csv"))
assert len({hashlib.sha256(p.read_bytes()).digest() for p in files}) == 1
pairs = pd.read_csv(files[-1], keep_default_na=False, dtype=str)
pd.testing.assert_frame_equal(rename_candidates(prices).astype(str), pairs)
dates = prices.groupby(["commodity", "market", "district"])["date"].agg(set)
overlap = sum(bool(dates[r.commodity, r.old_market, r.old_district] &
                   dates[r.commodity, r.new_market, r.new_district]) for r in pairs.itertuples())
print(pairs.commodity.value_counts(), pairs.human_confirmed.value_counts())
print(pairs[["old_market", "new_market"]].drop_duplicates().shape[0],
      pairs.old_district.ne(pairs.new_district).sum(), overlap)

mandis = yaml.safe_load(Path("config/mandis.yaml").read_text(encoding="utf-8"))["mandis"]
manifest = json.loads(Path("data/manifest.json").read_text(encoding="utf-8"))
hashes = {entry["path"]: entry["sha256"] for entry in manifest["files"]}
for point in mandis:
    body = Path(point["raw"]).read_bytes()
    assert hashlib.sha256(body).hexdigest() == hashes[point["raw"]]
    assert any(float(p["lat"]) == point["lat"] and float(p["lon"]) == point["lon"]
               for p in json.loads(body))
print(Counter(p["osm_type"] for p in mandis), sum(p["human_checked"] for p in mandis))
print([min(s["km_from_osm"] for s in p["s1_codes"]) for p in mandis])
print(max((s["km_from_osm"], p["market"]) for p in mandis for s in p["s1_codes"]))
routes = pd.read_parquet("data/interim/distances.parquet")
assert routes.road_km.gt(0).all() and not routes.duplicated(["village_id", "mandi"]).any()
print(len(routes), routes.village_id.nunique(), routes.mandi.nunique())

coverage = pd.read_csv("reports/data/coverage_2026-11-14.csv")
print(prices.groupby("commodity").size(), coverage[coverage.eligible].groupby("commodity").size())
for crop in ("Onion", "Potato", "Beans"):
    try:
        net_per_quintal(crop, 1, 1, Scenario(1, 0))
    except AssumptionMissing as exc:
        print(crop, str(exc))
    else:
        raise AssertionError(f"Review newly available costs for {crop}")
print({p.name: len(pd.read_csv(p)) for p in Path("field").glob("*.csv")})
```
