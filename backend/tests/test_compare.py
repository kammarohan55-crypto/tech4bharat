"""D86: simple where-to-sell for four crops: real prices x quantity, minus only the farmer's own total."""

import pytest
from fastapi.testclient import TestClient

from maaru.agent.compare import quantity_quintals, rank


def _row(market, price, days_old=0, variety="Local", grade="FAQ"):
    return {"market": market, "modal_price": price, "days_old": days_old, "variety": variety, "grade": grade,
            "date": "2026-11-30", "source": "S3"}  # fmt: skip


def test_quantity_units_are_never_assumed():
    assert quantity_quintals("Onion", 250, "kg") == 2.5
    assert quantity_quintals("Onion", 10, "bags", 50) == 5.0
    with pytest.raises(ValueError):
        quantity_quintals("Onion", 10, "bags")  # bag weight is the farmer's, never a default
    with pytest.raises(ValueError):
        quantity_quintals("Onion", 10, "crates")  # no sourced crate weight for onion
    assert quantity_quintals("Tomato", 20, "crates") == pytest.approx(3.0)  # 15 kg crate (sourced)


def test_rank_uses_fresh_like_for_like_prices_and_the_farmers_total():
    rows = [_row("Kolar APMC", 2000), _row("Far APMC", 2600), _row("Old APMC", 9000, days_old=4),
            _row("Odd APMC", 9000, variety="Hybrid")]  # fmt: skip
    dist = {"Kolar": 26.0, "Far": 57.0, "Old": 30.0, "Odd": 31.0, "Distant": 120.0}
    out = rank(rows, dist, {"Kolar", "Far", "Old", "Odd", "Distant"}, list(dist), 3.0, 500.0, 80.0, 1)
    assert [o["mandi"] for o in out["options"]] == ["Far", "Kolar"]  # old price and other variety left out
    far = out["options"][0]
    assert far["gross_total"] == 7800 and far["in_hand_total"] == 7300  # 2600 x 3 q - the farmer's 500
    assert out["nearest"] == "Kolar" and out["break_even_total"] == 7800 - 6000
    assert far["hire_low"] < far["hire_high"]  # published rate-card hint for this distance
    assert {s["mandi"]: s["reason"] for s in out["skipped"]}["Old"] == "no_fresh_price"


def test_irregular_mandi_with_a_fresh_price_is_compared_but_flagged():
    """D86: the farmer's own town mandi with today's price is not dropped for an irregular record (D32)."""
    rows = [_row("Srinivasapur APMC", 1667), _row("Chintamani APMC", 1333)]
    dist = {"Srinivasapur": 0.0, "Chintamani": 19.6}
    out = rank(rows, dist, {"Chintamani"}, list(dist), 1.0, None, 80.0, 1)
    assert out["best"] == "Srinivasapur" and out["options"][0]["irregular"] is True
    assert out["options"][1]["irregular"] is False


def test_never_recommends_on_old_prices():
    rows = [_row("Kolar APMC", 2000, days_old=3)]
    out = rank(rows, {"Kolar": 26.0}, {"Kolar"}, ["Kolar"], 1.0, None, 80.0, 1)
    assert out["options"] == [] and out["best"] is None
    assert out["latest"][0]["mandi"] == "Kolar" and out["latest"][0]["days_old"] == 3


def test_api_validates_and_needs_a_known_village():
    from maaru.api.main import app

    c = TestClient(app)
    base = {"crop": "Onion", "village_id": "no-such-village", "quantity": 10, "unit": "quintal"}
    assert c.post("/sell/compare", json=base).status_code == 404
    assert c.post("/sell/compare", json={**base, "crop": "Cow"}).status_code in (404, 422)  # not produce
    assert c.post("/sell/compare", json={**base, "quantity": 0}).status_code == 422


def test_village_search_suggests_close_spellings():
    from maaru.api.main import app

    names = [
        v["name"]
        for v in TestClient(app).get("/map/villages", params={"q": "Srinivasapura"}).json()["villages"]
    ]
    assert "Srinivaspur" in names


def test_renamed_feed_names_match_their_mandi():
    """D86: 'Mulbagal APMC' in today's feed is the Mulabagilu mandi; a look-alike town never matches."""
    from maaru.agent.options import alias_map

    rows = [_row("Mulbagal APMC", 1800), _row("Channarayapatna APMC", 9000)]
    dist = {"Mulabagilu": 31.0, "Channapatana": 70.0}
    out = rank(rows, dist, set(), list(dist), 1.0, None, 80.0, 1, alias_map(), {"Mulabagilu": "ಮುಳಬಾಗಿಲು"})
    assert [o["mandi"] for o in out["options"]] == ["Mulabagilu"]
    assert out["options"][0]["mandi_kn"] == "ಮುಳಬಾಗಿಲು"


def test_more_crops_list_has_kannada_names_and_no_livestock_or_processed_goods():
    from maaru.agent.compare import allowed_crops, sell_crops

    s = sell_crops()
    assert [c["name"] for c in s["main"]] == ["Tomato", "Onion", "Potato", "Beans"]
    more = [c for g in s["more"] for c in g["crops"]]
    assert all(c["kn"] for c in more) and len({c["name"] for c in more}) == len(more)
    assert not {"Cow", "Calf", "Rice", "Coconut", "Gur(Jaggery)"} & allowed_crops()


def test_unknown_reporting_record_is_not_called_irregular():
    rows = [_row("Kolar APMC", 3000)]
    out = rank(rows, {"Kolar": 26.0}, None, ["Kolar"], 1.0, None, 80.0, 1)
    assert out["options"][0]["irregular"] is None
