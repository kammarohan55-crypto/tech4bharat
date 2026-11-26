"""F17 context sources (reservoirs, rainfall, MSP, climate indices, production, events).

Shared rules for every adapter here (CLAUDE.md golden rules 1, 4, 8, 9):
- endpoints come from config/sources.yaml, never from code;
- every download goes through PoliteClient (generic User-Agent, rate limit, retries), is saved raw under
  data/raw/<source>/<date>/ and registered in data/manifest.json with its sha256;
- every normalised row carries `available_at`: the first date the value could have been known (point-in-time).
"""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path

import httpx
import yaml

from maaru.config import REPO_ROOT
from maaru.data.manifest import Manifest
from maaru.http import PoliteClient

RAW_ROOT = REPO_ROOT / "data" / "raw"
PROCESSED = REPO_ROOT / "data" / "processed"


@lru_cache(maxsize=1)
def sources() -> dict:
    return yaml.safe_load((REPO_ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))


def ipv4_client(min_interval: float = 1.0, timeout: float = 120.0) -> PoliteClient:
    """PoliteClient bound to IPv4 (several Indian government hosts are slow or unreachable over IPv6 here).

    Certificates are verified against the operating system's trust store (truststore): some government servers
    send an incomplete certificate chain that the OS can complete but Python's bundled CA list cannot. TLS
    verification is never turned off."""
    import ssl

    import truststore

    ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    return PoliteClient(
        min_interval=min_interval,
        cache_dir=None,
        timeout=timeout,
        transport=httpx.HTTPTransport(local_address="0.0.0.0", retries=1, verify=ctx),
    )


def save_raw(
    source_id: str, folder: str, name: str, body: bytes, url: str, *, rows: int | None = None, notes: str = ""
) -> Path:
    """Write a raw download and register it. Identical content is a no-op; changed content on the same day is
    kept as name_vN (the manifest treats an edited file as an error, so nothing is ever overwritten)."""
    out = RAW_ROOT / folder / date.today().isoformat()
    out.mkdir(parents=True, exist_ok=True)
    p = out / name
    n = 1
    while p.exists() and p.read_bytes() != body:
        n += 1
        p = out / f"{Path(name).stem}_v{n}{Path(name).suffix}"
    if not p.exists():
        p.write_bytes(body)
    Manifest().add(p, source_id=source_id, url_or_page=url, downloaded_by="code", rows=rows, notes=notes)
    return p
