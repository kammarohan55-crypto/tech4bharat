"""Shared run provenance (BACKTEST_PROTOCOL §9) and the development-period dates derived from assumptions."""

from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

from maaru.config import ASSUMPTIONS_PATH, REPO_ROOT, get_assumption
from maaru.data.manifest import sha256_file


def dev_period() -> tuple[str, str, str]:
    """(train_start, test_start, development end = test_end minus the lockbox months), all from assumptions."""
    train_start = str(get_assumption("backtest_periods.train_start").value)
    test_start = str(get_assumption("backtest_periods.test_start").value)
    import pandas as pd  # local: provenance writing must work without pandas

    test_end = pd.Timestamp(get_assumption("backtest_periods.test_end").value)
    months = int(get_assumption("backtest_periods.lockbox_months").value)
    lockbox_start = (test_end - pd.DateOffset(months=months)) + pd.Timedelta(days=1)
    return train_start, test_start, str((lockbox_start - pd.Timedelta(days=1)).date())


def write_provenance(out: Path, config: dict, inputs: list[Path]) -> None:
    """config.yaml, git_commit.txt (DIRTY flagged), data_snapshot.json (sha256 of every input)."""
    commit = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    dirty = bool(
        subprocess.run(
            ["git", "-C", str(REPO_ROOT), "status", "--porcelain", "--", ".", ":!reports"],
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    (out / "git_commit.txt").write_text(
        f"{commit}{' (DIRTY: uncommitted changes)' if dirty else ''}\n", "utf-8"
    )
    cfg = {**config, "assumptions_sha256": sha256_file(ASSUMPTIONS_PATH)}
    (out / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False, default_flow_style=False), "utf-8")
    snap = {
        str(p.relative_to(REPO_ROOT)) if p.is_relative_to(REPO_ROOT) else str(p): sha256_file(p)
        for p in inputs
        if p.exists()
    }
    (out / "data_snapshot.json").write_text(__import__("json").dumps(snap, indent=2), "utf-8")
