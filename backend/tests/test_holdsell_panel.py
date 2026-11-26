"""F17 panel/targets: point-in-time index, membership rule, sale windows (synthetic fixtures only)."""

import numpy as np
import pandas as pd

from maaru.holdsell import panel, targets


def _prices(n_markets=5, weeks=130, seed=0):
    rng = np.random.default_rng(seed)
    days = pd.date_range("2018-01-01", periods=weeks * 7, freq="D")
    rows = []
    for m in range(n_markets):
        level = 1000 * (1 + 0.1 * m)
        for d in days[::2]:  # every other day
            rows.append(
                {
                    "crop": "paddy",
                    "market": f"M{m}",
                    "variety": "Common",
                    "date": d,
                    "modal_price": level * (1 + 0.05 * np.sin(d.dayofyear / 58)) * rng.uniform(0.98, 1.02),
                    "outlier_flag": False,
                }
            )
    return pd.DataFrame(rows)


def test_index_at_week_w_ignores_any_later_price():
    p = _prices()
    _, idx = panel.build_index(p)
    cut = pd.Timestamp("2019-06-03")
    p2 = p.copy()
    p2.loc[p2["date"] > cut + pd.Timedelta(days=6), "modal_price"] *= 3  # shock after week `cut`
    _, idx2 = panel.build_index(p2)
    a = idx.set_index("week")["log_index"].loc[:cut]
    b = idx2.set_index("week")["log_index"].loc[:cut]
    pd.testing.assert_series_equal(a, b)  # nothing up to week `cut` moved
    assert idx2.set_index("week")["log_index"].loc[cut + pd.Timedelta(days=14) :].dropna().size > 0


def test_membership_needs_a_year_of_history_and_three_members():
    _, idx = panel.build_index(_prices())
    first = idx.dropna(subset=["log_index"])["week"].min()
    assert first >= pd.Timestamp("2018-01-01") + pd.Timedelta(weeks=52)
    assert (idx.dropna(subset=["log_index"])["members"] >= 3).all()
    _, idx2 = panel.build_index(_prices(n_markets=2))
    assert idx2["log_index"].isna().all()  # two markets can never form an index


def test_sale_window_and_label_rules():
    assert targets.window_start(pd.Timestamp("2026-03-02"), 1) == pd.Timestamp("2026-04-06")
    assert targets.window_start(pd.Timestamp("2026-03-02"), 6) == pd.Timestamp("2026-09-07")
    wk = pd.date_range("2020-01-06", periods=60, freq="W-MON")
    idx = pd.DataFrame({"crop": "x", "week": wk, "log_index": np.log(np.linspace(1000, 1600, 60))})
    idx.loc[idx["week"].isin(pd.date_range("2020-06-08", periods=2, freq="W-MON")), "log_index"] = np.nan
    t = targets.make_targets(idx, horizons=(1,))
    row = t[t["issue"] == pd.Timestamp("2020-05-04")].iloc[0]  # window 8 Jun..5 Jul: 2 of 4 weeks missing
    assert row["window_start"] == pd.Timestamp("2020-06-08") and np.isnan(row["y"])
    ok = t[t["issue"] == pd.Timestamp("2020-02-03")].iloc[0]
    assert ok["y"] > 0 and ok["target_end"] == ok["window_start"] + pd.Timedelta(days=27)
    assert (t["target_end"] > t["issue"]).all()  # every label lies in the future of its issue


def test_pinball_and_coverage():
    y = np.array([1.0, 2.0, 3.0])
    assert targets.pinball(y, np.array([1.0, 2.0, 3.0]), 0.5).sum() == 0
    assert targets.coverage(y, np.array([0.0, 2.5, 0.0]), np.array([2.0, 3.0, 4.0])) == 2 / 3


def test_rain_departures_never_read_after_the_reference_date():
    from maaru.holdsell import context_features as CF

    days = pd.date_range("1990-01-01", "2020-12-31", freq="D")
    R = pd.Series(np.random.default_rng(1).gamma(2.0, 2.0, len(days)), index=days)
    r = pd.Timestamp("2019-08-15")
    a = (CF._season_dep(R, r, 6, 9), CF._window_dep(R, r, 0, 365))
    R2 = R.copy()
    R2[R2.index > r] *= 10  # a later monsoon must not leak backwards
    b = (CF._season_dep(R2, r, 6, 9), CF._window_dep(R2, r, 0, 365))
    assert a == b
    assert np.isfinite(a[0])


def test_msp_announced_after_the_issue_is_never_used(tmp_path, monkeypatch):
    from maaru.holdsell import context_features as CF

    msp = pd.DataFrame(
        {
            "crop": "paddy",
            "cacp_name": "Paddy Common",
            "crop_year": [2023, 2024],
            "msp_inr_per_q": [2183.0, 2300.0],
            "available_at": pd.to_datetime(["2023-07-15", "2024-07-15"]),
        }
    )
    (tmp_path / "msp.parquet").write_bytes(b"")
    msp.to_parquet(tmp_path / "msp.parquet")
    monkeypatch.setattr(CF, "PROC", tmp_path)
    rows = pd.DataFrame(
        {
            "crop": "paddy",
            "issue": pd.to_datetime(["2024-07-08", "2024-07-22"]),
            "base_log": np.log([2400.0, 2400.0]),
        }
    )
    f = CF.msp_features(rows).set_index("issue")
    assert np.isclose(f.loc["2024-07-08", "msp_gap"], np.log(2400 / 2183))  # 2024 MSP not yet announced
    assert np.isclose(f.loc["2024-07-22", "msp_gap"], np.log(2400 / 2300))


def test_lockbox_opens_once_and_only_on_a_committed_tree(tmp_path, monkeypatch):
    import pytest

    from maaru.holdsell import lockbox

    monkeypatch.setattr(lockbox, "FLAG", tmp_path / "LOCKBOX_OPENED")
    monkeypatch.setattr(lockbox, "_tree_dirty", lambda: True)
    with pytest.raises(lockbox.LockboxError, match="uncommitted"):
        lockbox.preflight("any_run")
    (tmp_path / "LOCKBOX_OPENED").write_text("earlier_run", "utf-8")
    monkeypatch.setattr(lockbox, "_tree_dirty", lambda: False)
    with pytest.raises(lockbox.LockboxError, match="opens once"):
        lockbox.preflight("any_run")
