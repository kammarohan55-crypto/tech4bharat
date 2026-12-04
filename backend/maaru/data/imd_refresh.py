"""Daily, atomic publication of the matching IMD Bengaluru language editions."""

from __future__ import annotations

import logging
import os
import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Event
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

import yaml
from pydantic import AwareDatetime, BaseModel, Field

from maaru.config import REPO_ROOT
from maaru.data.imd_bulletin import parse_bulletin_pair
from maaru.data.manifest import Manifest, ManifestError, sha256_file
from maaru.http import HttpError, PoliteClient

INDIA = ZoneInfo("Asia/Kolkata")
STATE = REPO_ROOT / "data" / "interim" / "imd" / "latest.json"
ARCHIVE = REPO_ROOT / "data" / "raw" / "imd" / "editions"
CONFIG = REPO_ROOT / "config" / "farm_brief.yaml"
Language = Literal["en", "kn"]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
# Runtime limits. The initial English and Kannada PDFs were 2.1 MB and 5.3 MB.
MAX_PDF_BYTES = 20 * 1024 * 1024
LOG = logging.getLogger(__name__)


class Bulletin(BaseModel):
    issue_number: str
    issue_date: date
    coverage_start: date
    coverage_end: date
    warning_categories: tuple[str, ...]
    warnings_clear: bool
    english_sha256: Digest
    kannada_sha256: Digest
    verified_at: AwareDatetime


class SyncState(BaseModel):
    last_checked_at: AwareDatetime | None = None
    check_failed: bool = False
    bulletin: Bulletin | None = None


@lru_cache(maxsize=1)
def _publication_config() -> dict:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["imd_publication"]


def read_state() -> SyncState:
    try:
        return SyncState.model_validate_json(STATE.read_bytes())
    except (OSError, ValueError):
        return SyncState()


def _replace(path: Path, body: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        temp.write_bytes(body)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def edition_path(lang: Language, digest: Digest) -> Path | None:
    """Only serve the exact bytes named by a verified bulletin URL."""
    path = ARCHIVE / f"{digest}-{lang}.pdf"
    try:
        return path if path.is_file() and sha256_file(path) == digest else None
    except OSError:
        return None


def _archive(lang: Language, digest: Digest, url: str, body: bytes, bulletin: Bulletin) -> None:
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    path = ARCHIVE / f"{digest}-{lang}.pdf"
    if not path.exists():
        _replace(path, body)
    elif sha256_file(path) != digest:
        raise ManifestError("The archived bulletin fingerprint changed")
    Manifest().add(
        path,
        source_id="S28",
        url_or_page=url,
        notes=f"IMD Bengaluru {lang} edition, bulletin {bulletin.issue_number}, {bulletin.issue_date}",
    )


def _due(state: SyncState, now: datetime) -> bool:
    if state.last_checked_at is None:
        return True
    if state.check_failed:
        return now - state.last_checked_at >= timedelta(hours=1)
    now_ist = now.astimezone(INDIA)
    check_hour = _publication_config()["check_after_hour_ist"]
    slot = now_ist.replace(hour=check_hour, minute=0, second=0, microsecond=0)
    if slot > now_ist:
        slot -= timedelta(days=1)
    return state.last_checked_at < slot


def _pull(client: PoliteClient, now: datetime, previous: Bulletin | None) -> Bulletin:
    cfg = _publication_config()
    en_url, kn_url = cfg["english_url"], cfg["kannada_url"]
    en = client.get(en_url, use_cache=False, max_bytes=MAX_PDF_BYTES).body
    kn = client.get(kn_url, use_cache=False, max_bytes=MAX_PDF_BYTES).body
    en_hash, kn_hash = sha256(en).hexdigest(), sha256(kn).hexdigest()

    facts = parse_bulletin_pair(en, kn)
    if facts.issue_date > now.astimezone(INDIA).date():
        raise ValueError("IMD issue date is in the future")
    if previous and facts.issue_date < previous.issue_date:
        raise ValueError("Publisher returned an older IMD issue")
    bulletin = Bulletin(
        issue_number=facts.issue_number,
        issue_date=facts.issue_date,
        coverage_start=facts.coverage_start,
        coverage_end=facts.coverage_end,
        warning_categories=facts.warning_categories,
        warnings_clear=facts.warnings_clear,
        english_sha256=en_hash,
        kannada_sha256=kn_hash,
        verified_at=now,
    )
    _archive("en", en_hash, en_url, en, bulletin)
    _archive("kn", kn_hash, kn_url, kn, bulletin)
    return bulletin


def refresh(*, force: bool = False, now: datetime | None = None) -> SyncState:
    """A failed or partially published pair never replaces the last verified edition."""
    now = now or datetime.now(UTC)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(STATE.with_name("refresh.sqlite"), timeout=0)) as lock:
        try:
            lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                return read_state()
            raise
        state = read_state()
        if not force and not _due(state, now):
            return state
        try:
            with PoliteClient(timeout=30, min_interval=2, max_retries=1, cache_dir=None) as client:
                bulletin = _pull(client, now, state.bulletin)
        except (HttpError, OSError, ValueError, ManifestError) as exc:
            LOG.warning("IMD bulletin check failed (%s)", type(exc).__name__)
            state = SyncState(last_checked_at=now, check_failed=True, bulletin=state.bulletin)
        else:
            state = SyncState(last_checked_at=now, bulletin=bulletin)
        _replace(STATE, state.model_dump_json().encode("utf-8"))
        return state


def run_daily(stop: Event) -> None:
    while not stop.is_set():
        try:
            refresh()
        except (OSError, sqlite3.Error):
            LOG.exception("Could not save the IMD refresh state")
        stop.wait(timedelta(minutes=15).total_seconds())
