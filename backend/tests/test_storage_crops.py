"""F17 crop registry: every spelling maps to exactly one canonical crop; old and new names join."""

import pytest

from maaru.data import crops as C


def test_registry_loads_and_old_new_names_join():
    assert C.canonical_crop("Paddy(Dhan)(Common)") == C.canonical_crop("Paddy(Common)") == "paddy"
    assert (
        C.canonical_crop("Arhar (Tur/Red Gram)(Whole)")
        == C.canonical_crop("Red gram/Arhar/Tur(whole)")
        == "tur"
    )
    assert C.canonical_crop("ragi (finger millet)") == "ragi"  # case-insensitive
    assert C.canonical_crop("Tomato") is None  # not a storable F17 crop


def test_rice_is_context_only_and_horizons_are_sane():
    by_key = {c["key"]: c for c in C.storage_crops()}
    assert by_key["rice"]["advise"] is False
    for c in by_key.values():
        assert all(h > 0 for h in c.get("horizons_weeks", []))
        assert max(c.get("horizons_weeks", [0]) or [0]) <= 26  # longer horizons are research-only


def test_duplicate_spelling_is_rejected(tmp_path):
    p = tmp_path / "s.yaml"
    p.write_text("crops:\n  - {key: a, names: [X]}\n  - {key: b, names: [x]}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="maps to both"):
        C.storage_crops(p)
