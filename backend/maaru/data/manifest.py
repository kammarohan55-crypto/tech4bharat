"""`data/manifest.json`: one entry per raw file, with sha256, so every number traces to a file.

Rules (docs/DATA_SOURCES.md §2):
* raw files are never edited, so re-registering a path with a different hash is an error;
* stored URLs never contain API keys;
* manual downloads are marked `downloaded_by: human`.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from maaru.config import REPO_ROOT
from maaru.redact import strip_secrets

MANIFEST_PATH = REPO_ROOT / "data" / "manifest.json"
DownloadedBy = Literal["code", "human"]


class ManifestError(RuntimeError):
    pass


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


@dataclass(frozen=True)
class VerifyResult:
    path: str
    status: Literal["ok", "missing", "changed"]


class _FileLock:
    """Cross-process lock (an exclusive lock file), so two fetchers never lose each other's entries
    with interleaved load -> append -> save. A lock older than `stale_s` is treated as abandoned."""

    def __init__(self, path: Path, timeout_s: float = 120.0, stale_s: float = 600.0):
        self.path, self.timeout_s, self.stale_s = path, timeout_s, stale_s

    def __enter__(self) -> _FileLock:
        start = time.monotonic()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except (FileExistsError, PermissionError):  # Windows: PermissionError while a delete is pending
                try:
                    if time.time() - self.path.stat().st_mtime > self.stale_s:
                        self.path.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    # no lock file, yet creating it is refused: a delete is pending (brief) or the folder is
                    # not writable (permanent) -> give up after a few seconds instead of the full timeout
                    if time.monotonic() - start > 5:
                        raise ManifestError(f"cannot create {self.path} (folder not writable?)") from None
                except PermissionError:
                    pass
                if time.monotonic() - start > self.timeout_s:
                    raise ManifestError(f"timed out waiting for {self.path}") from None
                time.sleep(0.05)

    def __exit__(self, *exc) -> None:
        for _ in range(100):  # Windows may refuse the delete for a moment while another writer probes it
            try:
                self.path.unlink(missing_ok=True)
                return
            except PermissionError:
                time.sleep(0.02)
        self.path.unlink(missing_ok=True)


class Manifest:
    def __init__(self, path: Path = MANIFEST_PATH, root: Path = REPO_ROOT):
        self.path = path
        self.root = root

    # -- storage -------------------------------------------------------------------
    def _load(self) -> dict:
        if not self.path.exists():
            return {"version": 1, "files": []}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if data.get("version") != 1 or not isinstance(data.get("files"), list):
            raise ManifestError(f"{self.path} is not a version-1 manifest")
        return data

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".manifest.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        # Windows refuses to replace a file another process has open for a moment (a reader,
        # antivirus, an editor). Retry briefly instead of losing the entry.
        for attempt in range(20):
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError:
                if attempt == 19:
                    os.unlink(tmp)
                    raise
                time.sleep(0.25)

    def _rel(self, file: Path) -> str:
        file = file.resolve()
        try:
            return file.relative_to(self.root.resolve()).as_posix()
        except ValueError as exc:
            raise ManifestError(f"{file} is outside the repo; raw files belong under data/raw/") from exc

    # -- API -----------------------------------------------------------------------
    def files(self) -> list[dict]:
        return self._load()["files"]

    def add(
        self,
        file: Path,
        *,
        source_id: str,
        url_or_page: str,
        downloaded_by: DownloadedBy = "code",
        rows: int | None = None,
        notes: str = "",
        downloaded_at: datetime | None = None,
    ) -> dict:
        """Register a raw file. Re-adding an identical file is a no-op; a changed file is an error."""
        file = Path(file)
        if not file.is_file():
            raise ManifestError(f"{file} does not exist")
        rel = self._rel(file)
        digest = sha256_file(file)
        with _FileLock(self.path.with_name(".manifest.lock")):
            return self._add_locked(
                file, rel, digest, source_id, url_or_page, downloaded_by, rows, notes, downloaded_at
            )

    def _add_locked(
        self, file, rel, digest, source_id, url_or_page, downloaded_by, rows, notes, downloaded_at
    ) -> dict:
        data = self._load()
        for existing in data["files"]:
            if existing["path"] == rel:
                if existing["sha256"] == digest:
                    return existing
                raise ManifestError(
                    f"{rel} is already registered with a different sha256. Raw files must never change; "
                    "save the new download under a new dated folder instead."
                )
        entry = {
            "path": rel,
            "source_id": source_id,
            "url_or_page": strip_secrets(url_or_page),
            "downloaded_at": (downloaded_at or datetime.now(UTC)).isoformat(timespec="seconds"),
            "downloaded_by": downloaded_by,
            "sha256": digest,
            "bytes": file.stat().st_size,
            "rows": rows,
            "notes": notes,
        }
        data["files"].append(entry)
        self._save(data)
        return entry

    def verify(self) -> list[VerifyResult]:
        out = []
        for entry in self.files():
            p = self.root / entry["path"]
            if not p.is_file():
                out.append(VerifyResult(entry["path"], "missing"))
            elif sha256_file(p) != entry["sha256"]:
                out.append(VerifyResult(entry["path"], "changed"))
            else:
                out.append(VerifyResult(entry["path"], "ok"))
        return out
