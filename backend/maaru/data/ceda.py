"""S22 CEDA Ashoka Agri Market API (Agmarknet data; non-commercial research use, D70).

Spec read 26 Nov 2026 from the provider's Swagger page (api.ceda.ashoka.edu.in/documentation/, OAS 3.0, v1.0.0):
- GET  /agmarknet/commodities, GET /agmarknet/geographies (ids, census state/district codes)
- POST /agmarknet/prices and /agmarknet/quantities with {commodity_id, state_id (0 = all India), from_date,
  to_date, optional district_id[] and market_id[]} -> {"data": [{date, commodity_id, census_state_id,
  census_district_id, market_id, min/max/modal_price | quantity}]}
Auth is a bearer key read from `.env` (CEDA_API_KEY). The key is sent only in the Authorization header, never in
a URL, file, log or error message. Every response is saved raw and registered in the manifest (sha256).
Point in time: a trade date's value is usable from the next day (`available_at = date + 1 day`), the same rule as
S3b, because CEDA republishes Agmarknet daily reports.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from datetime import date

import httpx
import pandas as pd

from maaru.config import settings
from maaru.data.context import PROCESSED, ipv4_client, save_raw, sources
from maaru.data.crops import storage_crop_aliases

OUT = PROCESSED / "ceda_storage.parquet"
RETRY_WAITS_S = (5, 20, 60)


class CedaError(RuntimeError):
    pass


class Client:
    def __init__(self, client=None):
        key = settings().ceda_api_key
        if not key or not key.get_secret_value():
            raise CedaError("CEDA_API_KEY is not set in .env (register at api.ceda.ashoka.edu.in, then add it)")
        self._key = key.get_secret_value()
        self.base = sources()["ceda"]["base_url"].rstrip("/")
        self.client = client or ipv4_client(min_interval=float(sources()["ceda"].get("min_interval_s", 1.5)))

    def _call(self, method: str, path: str, body: dict | None = None) -> bytes:
        url = f"{self.base}/{path.lstrip('/')}"
        host = httpx.URL(url).host
        last = ""
        for wait in (*RETRY_WAITS_S, None):
            self.client._wait_turn(host)
            try:
                r = self.client._client.request(
                    method, url, json=body, headers={"Authorization": f"Bearer {self._key}"}
                )
            except httpx.HTTPError as exc:
                last = type(exc).__name__
            else:
                if r.status_code == 200:
                    return r.content
                last = f"HTTP {r.status_code}"
                if r.status_code < 500 and r.status_code != 429:  # 401/403/400: not transient, stop
                    break
            if wait is None:
                break
            time.sleep(wait)
        raise CedaError(f"CEDA {method} {path}: {last} (stop and check the key or the API status)")

    def json(self, method: str, path: str, body: dict | None = None, *, save_as: str | None = None) -> dict:
        raw = self._call(method, path, body)
        data = json.loads(raw)
        data = data.get("output", data) if isinstance(data, dict) else data  # responses come wrapped in "output"
        if isinstance(data, dict) and data.get("type") not in (None, "success"):
            raise CedaError(f"CEDA {method} {path}: {str(data.get('message'))[:120]}")
        if save_as:
            rows = len(data.get("data", [])) if isinstance(data, dict) else None
            note = f"{method} {path} {json.dumps(body, sort_keys=True) if body else ''}".strip()
            save_raw("S22", "ceda", save_as, raw, f"{self.base}/{path.lstrip('/')}", rows=rows, notes=note)
        return data

    def commodities(self) -> list[dict]:
        return self.json("GET", "agmarknet/commodities", save_as="commodities.json")["data"]

    def geographies(self) -> list[dict]:
        return self.json("GET", "agmarknet/geographies", save_as="geographies.json")["data"]

    def series(self, kind: str, commodity_id: int, state_id: int, start: str, end: str) -> pd.DataFrame:
        """State-level daily prices or quantities (no district/market filter)."""
        assert kind in ("prices", "quantities")
        body = {"commodity_id": commodity_id, "state_id": state_id, "from_date": start, "to_date": end}
        name = f"{kind}_c{commodity_id}_s{state_id}_{start}_{end}.json"
        return pd.DataFrame(self.json("POST", f"agmarknet/{kind}", body, save_as=name).get("data", []))

    def close(self) -> None:
        self.client.close()


def karnataka_state_id(geos: list[dict]) -> int:
    for g in geos:
        name = str(g.get("census_state_name") or g.get("state_name") or "").strip().lower()
        if name == "karnataka":
            return int(g.get("census_state_id") or g.get("state_id"))
    raise CedaError("Karnataka not found in CEDA geographies (stop and ask)")


def _norm(name: str) -> str:
    """CEDA drops punctuation from some Agmarknet names ("Sesamum(SesameGingellyTil)"); compare letters only."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def crop_ids(commodities: list[dict]) -> dict[int, str]:
    """CEDA commodity id -> our storage crop key, through the same old/new Agmarknet spellings as S3b."""
    aliases = {_norm(k): v for k, v in storage_crop_aliases().items()}
    out = {}
    for c in commodities:
        name = _norm(str(c.get("commodity_name") or c.get("name") or ""))
        if name in aliases:
            out[int(c.get("commodity_id") or c.get("id"))] = aliases[name]
    return out


def backfill(
    start_year: int = 2002, end: date | None = None, log: Callable[[str], None] = print
) -> pd.DataFrame:
    """Karnataka state-level daily prices and quantities for every storable crop, one request per crop x year x
    indicator. Writes `ceda_storage.parquet` (long format) and returns it."""
    end = end or date.today()
    c = Client()
    try:
        ks = karnataka_state_id(c.geographies())
        ids = crop_ids(c.commodities())
        parts = []
        for cid, crop in sorted(ids.items(), key=lambda x: x[1]):
            for y in range(start_year, end.year + 1):
                a, b = f"{y}-01-01", min(f"{y}-12-31", end.isoformat())
                for kind in ("quantities", "prices"):
                    df = c.series(kind, cid, ks, a, b)
                    if not df.empty:
                        df["indicator"], df["crop"] = kind, crop
                        parts.append(df)
            log(f"{crop} (CEDA {cid}): done {start_year}-{end.year}")
    finally:
        c.close()
    out = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    if not out.empty:
        # dates arrive as UTC midnight of the trade date ("2024-01-01T00:00:00.000Z"): keep the calendar date
        out["date"] = pd.to_datetime(out["date"], utc=True).dt.tz_localize(None).dt.normalize()
        out["available_at"] = out["date"] + pd.Timedelta(days=1)
        out["source"] = "S22 CEDA"
        OUT.parent.mkdir(parents=True, exist_ok=True)
        out.to_parquet(OUT, index=False)
    return out
