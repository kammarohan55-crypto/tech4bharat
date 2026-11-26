"""F17 arrivals family (point in time) and the S22 CEDA adapter (no network)."""

import json

import httpx
import numpy as np
import pandas as pd
import pytest

from maaru.holdsell import context_features as CF


def _ceda_file(tmp_path, days, qty):
    df = pd.DataFrame({"crop": "paddy", "indicator": "quantities", "date": days, "quantity": qty})
    df["available_at"] = df["date"] + pd.Timedelta(days=1)
    p = tmp_path / "ceda.parquet"
    df.to_parquet(p, index=False)
    return p


def test_arrivals_feature_ignores_data_after_issue(tmp_path):
    days = pd.date_range("2008-01-01", "2016-12-31", freq="D")
    rng = np.random.default_rng(0)
    qty = rng.uniform(50, 150, len(days))
    issue = pd.Timestamp("2015-06-01")  # a Monday
    issues = pd.DataFrame({"crop": ["paddy"], "issue": [issue]})
    a = CF.arrivals_features(issues, _ceda_file(tmp_path, days, qty))
    qty2 = qty.copy()
    qty2[days >= issue] *= 50  # anything dated on/after the issue day must not matter
    b = CF.arrivals_features(issues, _ceda_file(tmp_path, days, qty2))
    pd.testing.assert_frame_equal(a, b)
    assert np.isfinite(a.loc[0, "arr_4w_anom"]) and np.isfinite(a.loc[0, "arr_26w_anom"])
    qty3 = qty.copy()
    qty3[(days >= issue - pd.Timedelta(days=7)) & (days < issue)] *= 10  # last complete week does matter
    c = CF.arrivals_features(issues, _ceda_file(tmp_path, days, qty3))
    assert c.loc[0, "arr_4w_anom"] > a.loc[0, "arr_4w_anom"] + 0.5


def test_arrivals_needs_three_past_years(tmp_path):
    days = pd.date_range("2013-01-01", "2015-12-31", freq="D")
    issues = pd.DataFrame({"crop": ["paddy"], "issue": [pd.Timestamp("2015-06-01")]})
    a = CF.arrivals_features(issues, _ceda_file(tmp_path, days, np.full(len(days), 100.0)))
    assert np.isnan(a.loc[0, "arr_4w_anom"])  # only 2 past years -> no norm


def test_ceda_unwraps_output_and_matches_names():
    from maaru.data import ceda

    assert ceda._norm("Sesamum(Sesame,Gingelly,Til)") == ceda._norm("Sesamum(SesameGingellyTil)")
    ids = ceda.crop_ids(
        [
            {"commodity_id": 2, "commodity_name": "Paddy(Dhan)(Common)"},
            {"commodity_id": 999, "commodity_name": "X"},
        ]
    )
    assert ids == {2: "paddy"}
    assert ceda.karnataka_state_id([{"census_state_id": 29, "census_state_name": "Karnataka"}]) == 29


def test_ceda_key_never_in_errors(monkeypatch):
    from pydantic import SecretStr

    from maaru.data import ceda

    secret = "sk-test-not-a-real-key-123"

    class S:
        ceda_api_key = SecretStr(secret)

    monkeypatch.setattr(ceda, "settings", lambda: S())
    monkeypatch.setattr(ceda.time, "sleep", lambda s: None)
    seen = {}

    def handler(req: httpx.Request):
        seen["auth"] = req.headers.get("Authorization")
        seen["url"] = str(req.url)
        return httpx.Response(401, json={"output": {"type": "error", "message": f"bad key {secret}"}})

    from maaru.http import PoliteClient

    pc = PoliteClient(user_agent="test-agent", cache_dir=None, transport=httpx.MockTransport(handler))
    c = ceda.Client(client=pc)
    with pytest.raises(ceda.CedaError) as e:
        c.json("POST", "agmarknet/prices", {"commodity_id": 2})
    assert secret not in str(e.value)
    assert seen["auth"] == f"Bearer {secret}" and secret not in seen["url"]  # header only, never the URL


def test_ceda_success_payload(monkeypatch):
    from pydantic import SecretStr

    from maaru.data import ceda
    from maaru.http import PoliteClient

    class S:
        ceda_api_key = SecretStr("k")

    monkeypatch.setattr(ceda, "settings", lambda: S())
    body = {
        "output": {
            "type": "success",
            "message": "Data exists",
            "data": [{"date": "2024-01-01T00:00:00.000Z"}],
        }
    }
    pc = PoliteClient(
        user_agent="test-agent",
        cache_dir=None,
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)),
    )
    assert (
        ceda.Client(client=pc).json("GET", "agmarknet/commodities") == json.loads(json.dumps(body))["output"]
    )
