"""Manifest hashing and secret stripping. Files written here are TEST FIXTURES in tmp dirs."""

from __future__ import annotations

import hashlib
import json

import pytest

from maaru.data.manifest import Manifest, ManifestError
from maaru.redact import redact, strip_secrets

FAKE_KEY = "f" * 56  # test fixture, not a real key


def make_manifest(tmp_path):
    root = tmp_path / "repo"
    (root / "data" / "raw" / "s3b").mkdir(parents=True)
    return Manifest(path=root / "data" / "manifest.json", root=root), root


def test_strip_secrets_removes_api_key_and_keeps_filters():
    url = f"https://api.data.gov.in/resource/abc?api-key={FAKE_KEY}&format=json&filters%5BState%5D=Karnataka"
    out = strip_secrets(url)
    assert FAKE_KEY not in out
    assert "api-key" not in out
    assert "format=json" in out and "Karnataka" in out


def test_redact_masks_long_hex():
    assert FAKE_KEY not in redact(f"error for key {FAKE_KEY} at host")


def test_add_records_sha256_bytes_and_strips_key(tmp_path):
    m, root = make_manifest(tmp_path)
    f = root / "data" / "raw" / "s3b" / "page_0001.json"
    f.write_bytes(b'{"records": []}')
    entry = m.add(
        f, source_id="S3b", url_or_page=f"https://api.data.gov.in/x?api-key={FAKE_KEY}&offset=0", rows=0
    )
    assert entry["sha256"] == hashlib.sha256(b'{"records": []}').hexdigest()
    assert entry["bytes"] == len(b'{"records": []}')
    assert entry["path"] == "data/raw/s3b/page_0001.json"
    assert FAKE_KEY not in json.dumps(json.loads(m.path.read_text(encoding="utf-8")))


def test_re_adding_identical_file_is_noop_but_changed_file_is_error(tmp_path):
    m, root = make_manifest(tmp_path)
    f = root / "data" / "raw" / "s3b" / "a.json"
    f.write_text("one")
    m.add(f, source_id="S3b", url_or_page="https://e.org")
    m.add(f, source_id="S3b", url_or_page="https://e.org")
    assert len(m.files()) == 1
    f.write_text("two")
    with pytest.raises(ManifestError, match="must never change"):
        m.add(f, source_id="S3b", url_or_page="https://e.org")


def test_verify_detects_missing_and_changed(tmp_path):
    m, root = make_manifest(tmp_path)
    a = root / "data" / "raw" / "s3b" / "a.json"
    b = root / "data" / "raw" / "s3b" / "b.json"
    a.write_text("a")
    b.write_text("b")
    m.add(a, source_id="S3b", url_or_page="https://e.org/a")
    m.add(b, source_id="S3b", url_or_page="https://e.org/b", downloaded_by="human")
    a.write_text("tampered")
    b.unlink()
    assert {r.path: r.status for r in m.verify()} == {
        "data/raw/s3b/a.json": "changed",
        "data/raw/s3b/b.json": "missing",
    }


def test_files_outside_repo_are_rejected(tmp_path):
    m, _ = make_manifest(tmp_path)
    outside = tmp_path / "elsewhere.csv"
    outside.write_text("x")
    with pytest.raises(ManifestError, match="outside the repo"):
        m.add(outside, source_id="S1", url_or_page="https://e.org")


def test_redact_masks_key_glued_to_text_and_exact_secret_values():
    assert FAKE_KEY not in redact(f"key={FAKE_KEY}abc")
    short_secret = "not-hex-but-secret-123"  # test fixture
    assert short_secret not in redact(f"error: {short_secret}", [short_secret])


def test_error_body_is_redacted_before_truncation():
    import httpx

    from maaru.http import HttpError, PoliteClient

    body = "x" * 180 + FAKE_KEY  # the key straddles the 200-char cut
    client = PoliteClient(
        user_agent="t/1",
        cache_dir=None,
        transport=httpx.MockTransport(lambda r: httpx.Response(403, text=body)),
        sleep=lambda s: None,
    )
    with pytest.raises(HttpError) as exc:
        client.get("https://x.org/a", {"api-key": FAKE_KEY})
    assert FAKE_KEY[:20] not in str(exc.value)


def test_concurrent_adds_from_two_processes_lose_nothing(tmp_path):
    """Two processes registering files at the same time must not drop each other's entries."""
    import subprocess
    import sys
    import textwrap
    import time

    m, root = make_manifest(tmp_path)
    for i in range(40):
        (root / "data" / "raw" / "s3b" / f"f{i:02d}.json").write_text(str(i))
    script = textwrap.dedent(f"""
        import sys
        import time
        from pathlib import Path
        from maaru.data.manifest import Manifest
        root = Path(r"{root}")
        m = Manifest(path=root / "data" / "manifest.json", root=root)
        (root / ("ready-" + sys.argv[1])).touch()
        while not (root / "start").exists():
            time.sleep(0.05)
        for i in range(int(sys.argv[1]), 40, 2):
            m.add(root / "data" / "raw" / "s3b" / f"f{{i:02d}}.json", source_id="S3b", url_or_page="https://e.org")
    """)
    procs = []
    try:
        for k in (0, 1):
            procs.append(subprocess.Popen([sys.executable, "-c", script, str(k)]))
        # Give Windows native-library imports their own budget so the 120-second
        # writer deadline measures contention on the manifest itself.
        startup_deadline = time.monotonic() + 300
        while not all((root / f"ready-{k}").exists() for k in (0, 1)):
            assert all(p.poll() is None for p in procs), "manifest writer failed during startup"
            assert time.monotonic() < startup_deadline, "manifest writer could not start"
            time.sleep(0.05)
        (root / "start").touch()
        deadline = time.monotonic() + 120
        assert all(p.wait(timeout=max(0, deadline - time.monotonic())) == 0 for p in procs)
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
            p.wait()
    assert {e["path"] for e in m.files()} == {f"data/raw/s3b/f{i:02d}.json" for i in range(40)}


def test_many_writers_at_once_never_fail_or_lose_entries(tmp_path):
    """Windows raises PermissionError (not FileExistsError) while another writer deletes the lock file; that
    must mean "wait", not a crash. Found by the 2 Dec 2026 load test (5 of 40 requests failed)."""
    from concurrent.futures import ThreadPoolExecutor

    from maaru.data.manifest import Manifest

    files = []
    for i in range(80):
        f = tmp_path / "raw" / f"page_{i}.txt"
        f.parent.mkdir(exist_ok=True)
        f.write_text(f"test page {i}")
        files.append(f)
    m = Manifest(tmp_path / "manifest.json", root=tmp_path)

    def add(f):
        Manifest(m.path, root=tmp_path).add(
            f, source_id="TEST", url_or_page="https://example.org", downloaded_by="code"
        )

    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(add, files))
    assert len(m.files()) == 80
