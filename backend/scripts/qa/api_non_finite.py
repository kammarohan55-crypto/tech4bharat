"""Raw JSON bodies with 1e309, NaN and Infinity on the money endpoints: every reply must be 422, never 500
(bug found and fixed 2 Dec 2026). Runs in-process, no network."""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]  # repo root (backend/scripts/qa/<file>)
import os
import sys

os.environ.update({"SENTRY_DSN": "", "MAARU_AUTO_REFRESH": "0", "MAARU_KMV_LIVE": "0"})
sys.path.insert(0, str(ROOT / "backend"))
from fastapi.testclient import TestClient

from maaru.api.main import app

c = TestClient(app, raise_server_exceptions=False)
v = c.get("/map/villages", params={"q": "Kolar"}).json()["villages"][0]["village_id"]
raw = {
    "/sell/compare": '{"crop":"Tomato","village_id":"%s","quantity":%s,"unit":"crates","extra_cost":%s}',
    "/storage/plan": '{"crop":"paddy","quantity":%s,"unit":"quintal","place":"private","rent":%s,"money":"own","cash":"six"}',
    "/storage/advice": '{"crop":"paddy","quantity":%s,"rent":%s,"loss_pct":1,"interest_pct":7,"commission_pct":0,"store_place":"home"}',
    "/cases": '{"intent":"sell","crop":"Tomato","village_id":"%s","crates":%s,"lang":"kn","transport":%s}',
}
for path, tpl in raw.items():
    for a, b in [
        ("1e309", "10"),
        ("10", "1e309"),
        ("NaN", "10"),
        ("10", "NaN"),
        ("-1e309", "10"),
        ("10", "Infinity"),
    ]:
        body = (
            tpl % ((v, a, b) if '%s","quantity' in tpl or path == "/cases" else (a, b))
            if tpl.count("%s") == 3
            else tpl % (a, b)
        )
        r = c.post(path, content=body.encode(), headers={"Content-Type": "application/json"})
        print(r.status_code, path, a, b, r.text[:120].replace("\n", " "))
