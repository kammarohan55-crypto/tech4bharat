"""Many farmers at once against the running app (localhost:8080), with live data: 40 where-to-sell requests
for different crops and villages, 10 price boards and 20 store plans, all in parallel. Reports status codes and
times. KMV is read politely (one shared lock), so the first request for a crop waits for its pages."""

import asyncio
import statistics
import time

import httpx

BASE = "http://localhost:8080/api"
CROPS = [
    "Tomato",
    "Onion",
    "Potato",
    "Beans",
    "Brinjal",
    "Carrot",
    "Green Chilli",
    "Cabbage",
    "Ragi(Finger Millet)",
    "Maize",
]
VILLAGES = [
    "Kolar",
    "Srinivaspur",
    "Chintamani",
    "Malur",
    "Bangarpet",
    "Mulbagal",
    "Sidlaghatta",
    "Ramanagara",
    "Kaiwara",
    "Hoskote",
    "Vemgal",
    "Gudibande",
]


async def main():
    async with httpx.AsyncClient(timeout=180) as c:
        vids = []
        for v in VILLAGES:
            r = await c.get(f"{BASE}/map/villages", params={"q": v})
            vs = r.json().get("villages") or []
            if vs:
                vids.append(vs[0]["village_id"])
        jobs = []
        for i in range(28):
            crop = CROPS[i % len(CROPS)]
            unit = "crates" if crop == "Tomato" else "quintal"
            body = {"crop": crop, "village_id": vids[i % len(vids)], "quantity": 5 + i, "unit": unit}
            jobs.append(("sell", c.post(f"{BASE}/sell/compare", json=body)))
        for crop in CROPS:
            jobs.append(("prices", c.get(f"{BASE}/prices/compare", params={"commodity": crop})))
        for i in range(20):
            body = {
                "crop": ["paddy", "ragi", "maize", "tur", "onion"][i % 5],
                "quantity": 10 + i,
                "unit": "quintal",
                "place": "home",
                "money": ["own", "kcc", "kcc_on_time"][i % 3],
                "cash": ["month", "three", "six"][i % 3],
            }
            jobs.append(("plan", c.post(f"{BASE}/storage/plan", json=body)))

        async def timed(kind, coro):
            t = time.perf_counter()
            try:
                r = await coro
                return (
                    kind,
                    r.status_code,
                    time.perf_counter() - t,
                    (r.json().get("kmv") or {}).get("error")
                    if kind != "plan" and r.status_code == 200
                    else None,
                )
            except Exception as exc:  # noqa: BLE001
                return kind, type(exc).__name__, time.perf_counter() - t, None

        t0 = time.perf_counter()
        res = await asyncio.gather(*(timed(k, j) for k, j in jobs))
        wall = time.perf_counter() - t0
    for kind in ("sell", "prices", "plan"):
        rs = [r for r in res if r[0] == kind]
        codes = {}
        for r in rs:
            codes[r[1]] = codes.get(r[1], 0) + 1
        times = [r[2] for r in rs]
        kmv_err = sum(1 for r in rs if r[3])
        print(
            f"{kind:6} n={len(rs)} codes={codes} median={statistics.median(times):.1f}s max={max(times):.1f}s kmv_errors={kmv_err}"
        )
    print(f"all {len(res)} requests in {wall:.1f}s wall time")


asyncio.run(main())
