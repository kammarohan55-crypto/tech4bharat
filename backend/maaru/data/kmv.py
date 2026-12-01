"""S21 Krishi Marata Vahini (Karnataka State Agricultural Marketing Board): daily APMC prices AND
arrivals, 2002 onwards.

Access: the public date-wise report form (ASP.NET postback), one request per (month, year, commodity) with
"AllMarkets". User-approved for research use (26 Nov 2026, D70). Polite by construction:
- one request every `kmv.min_interval_s` seconds (config/sources.yaml), IPv4, OS trust store, generic UA;
- resumable: a month already saved is never requested again;
- raw HTML is saved gzip-compressed under data/raw/kmv/<crop>/<YYYY-MM>.html.gz and registered in the
  manifest, so parsing can be improved later without re-downloading;
- the first HTTP error or unexpected page stops the run (golden rule 2: stop and ask, never guess).
"""

from __future__ import annotations

import gzip
import html
import re
import time
from collections.abc import Callable
from datetime import date

import httpx
import pandas as pd

from maaru.data.context import RAW_ROOT, ipv4_client, sources
from maaru.data.crops import storage_crops
from maaru.data.manifest import Manifest

RAW = RAW_ROOT / "kmv"
OUT = RAW_ROOT.parent / "processed" / "kmv_storage.parquet"
PREFIX = "_ctl0:MainContent:"
RETRY_WAITS_S = (10, 30, 90)  # backoff between attempts on a transient failure


class KmvError(RuntimeError):
    pass


def _cells(row: str) -> list[str]:
    return [
        re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
        for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S | re.I)
    ]


class Session:
    """One form session: the hidden ASP.NET fields and the commodity codes come from a single GET."""

    def __init__(self, client=None, timeout: float = 300):
        self.url = sources()["kmv"]["date_wise_report"]
        self.client = client or ipv4_client(
            min_interval=float(sources()["kmv"]["min_interval_s"]), timeout=timeout
        )
        page = self.client.get(self.url, use_cache=False).body.decode("utf-8", "ignore")
        self.hidden = dict(
            re.findall(r'<input[^>]*type="hidden"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', page)
        )
        sel = dict(re.findall(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', page, re.S | re.I))
        opts = re.findall(
            r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', sel[PREFIX + "ddlcommodity"], re.S
        )
        self.codes = {html.unescape(x).strip().upper(): v for v, x in opts}
        if "__VIEWSTATE" not in self.hidden or not self.codes:
            raise KmvError("KMV form changed: no VIEWSTATE or commodity list (stop and ask)")

    def month(
        self, commodity: str, year: int, month: int, waits: tuple[int, ...] = RETRY_WAITS_S
    ) -> bytes:
        """One month's AllMarkets report page. `waits`: backoff between attempts (live use passes () for a
        single attempt, so a slow KMV never holds up the farmer's screen)."""
        code = self.codes.get(commodity.upper())
        if code is None:
            raise KmvError(f"KMV has no commodity {commodity!r}")
        form = {
            **self.hidden,
            PREFIX + "ddlmonth": str(month),
            PREFIX + "ddlyear": str(year),
            PREFIX + "ddlcommodity": code,
            PREFIX + "ddlmarket": "AllMarkets",
            PREFIX + "viewreport": "View Report",
        }
        host = re.sub(r"^https?://([^/]+).*$", r"\1", self.url)
        last = ""
        for wait in (*waits, None):  # transient disconnects/5xx: bounded backoff, then stop
            self.client._wait_turn(host)  # same politeness clock as GETs
            try:
                r = self.client._client.post(self.url, data=form)
            except httpx.HTTPError as exc:
                last = type(exc).__name__
            else:
                if r.status_code == 200 and "Commodity Wise Daily Report" in r.text:
                    return r.content
                last = f"HTTP {r.status_code}"
                if r.status_code < 500:  # a 4xx or an unexpected page is not transient: stop now
                    break
            if wait is None:
                break
            time.sleep(wait)
        raise KmvError(
            f"KMV {commodity} {year}-{month:02d}: {last}, unexpected page or repeated failure (stop)"
        )

    def close(self) -> None:
        self.client.close()


def parse(page: bytes, crop: str, commodity: str) -> pd.DataFrame:
    """Rows of the report table (layout checked 26 Nov 2026): 10 cells per row,
    [market, date, variety, grade, arrivals, unit, min, max, modal, district]; the market cell is filled only
    on the first row of each market group and blank on the rest; the district carries a trailing bullet."""
    t = page.decode("utf-8", "ignore")
    tables = re.findall(r"<table.*?</table>", t, re.S | re.I)
    rows = re.findall(r"<tr.*?</tr>", max(tables, key=len) if tables else "", re.S | re.I)
    out, market, header_seen = [], None, False
    for row in rows:
        c = _cells(row)
        if not c:
            continue
        if "Date" in c and "Arrivals" in c:
            header_seen = True
            continue
        if not header_seen or len(c) < 10 or not re.match(r"\d{1,2}/\d{1,2}/\d{4}$", c[1]):
            continue
        market = c[0] or market
        out.append(
            {
                "market": market,
                "date": c[1],
                "variety": c[2],
                "grade": c[3],
                "arrivals": c[4],
                "unit": c[5],
                "min_price": c[6],
                "max_price": c[7],
                "modal_price": c[8],
                "district": c[9].rstrip("•").strip(),
            }
        )
    df = pd.DataFrame(out)
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"], dayfirst=True, errors="coerce")
    for col in ("arrivals", "min_price", "max_price", "modal_price"):
        df[col] = pd.to_numeric(df[col].str.replace(",", ""), errors="coerce")
    df["crop"], df["kmv_commodity"], df["source"] = crop, commodity, "S21 KMV"
    df["available_at"] = df["date"] + pd.Timedelta(days=1)
    return df


def backfill(
    crops: list[str] | None = None,
    start_year: int = 2002,
    end: date | None = None,
    log: Callable[[str], None] = print,
) -> int:
    """Download every missing (crop, month) for the given crop keys. Returns the number of new pages."""
    end = end or date.today()
    reg = {c["key"]: c for c in storage_crops()}
    keys = crops or [k for k, c in reg.items() if c.get("kmv_names")]
    s, m, new = Session(), Manifest(), 0
    try:
        for key in keys:
            for commodity in reg[key].get("kmv_names", []):
                for y in range(start_year, end.year + 1):
                    for mo in range(1, 13):
                        if (y, mo) > (end.year, end.month):
                            break
                        slug = re.sub(r"[^a-z0-9]+", "_", commodity.lower())
                        p = RAW / key / slug / f"{y}-{mo:02d}.html.gz"
                        if p.exists():
                            continue
                        body = s.month(commodity, y, mo)
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_bytes(gzip.compress(body, mtime=0))
                        m.add(
                            p,
                            source_id="S21",
                            url_or_page=s.url,
                            downloaded_by="code",
                            notes=f"KMV date-wise report {commodity} {y}-{mo:02d} AllMarkets (gzip HTML)",
                        )
                        new += 1
                log(f"{key}/{commodity}: done through {end.isoformat()}")
    finally:
        s.close()
    return new


def build() -> pd.DataFrame:
    parts = []
    for p in sorted(RAW.glob("*/*/*.html.gz")):
        crop, slug = p.parent.parent.name, p.parent.name
        df = parse(gzip.decompress(p.read_bytes()), crop, slug.replace("_", " ").upper())
        if not df.empty:
            parts.append(df)
    out = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT, index=False)
    return out
