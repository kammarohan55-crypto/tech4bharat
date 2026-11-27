"""F17 "why this outlook" LLM phrasing: the numbers guard and the cache, with a fake LLM (no network)."""

from __future__ import annotations

import json

import pytest

from maaru.holdsell import explain_llm as X

# Prices, drivers and base rates copied from the paddy entry of release 20261127T043801Z_release.
# The analog year and the accuracy block are made-up TEST values that exercise the shape only.
PACK = {
    "crop": "paddy",
    "crop_kn": "ಭತ್ತ",
    "base_price": 2977.0,
    "windows": [
        {"h": 1, "p10": 2753.0, "p25": 2814.0, "p50": 2988.0, "p75": 3046.0, "p90": 3091.0},
        {"h": 6, "p10": 2405.0, "p25": 2612.0, "p50": 3017.0, "p75": 3254.0, "p90": 3535.0},
    ],
    "msp": {"crop_year": "2026-27", "price": 2441.0},
    "guards": [],
    "drivers": [
        {"family": "price", "share": 0.555, "direction": "up", "values": {"vs_13w_pct": 9.3}},
        {"family": "msp", "share": 0.432, "direction": "down", "values": {"vs_msp_pct": 22.0}},
    ],
    "analogs": {
        "analogs": [{"year": 2015, "distance": 0.4, "change_pct": {"1": -1.0612, "6": 4.2318}}],  # TEST
        "enso": "el_nino",
    },
    "base_rates": {
        "1": {
            "years": 21,
            "years_up": 16,
            "median_change_pct": 1.0914450887883564,
            "worst_change_pct": -5.401917522504962,
            "best_change_pct": 11.534673892654057,
            "first_year": 2003,
            "last_year": 2024,
        }
    },
    "accuracy": {"1": {"typical_error_pct": 6.24, "range_coverage_pct": 78.0}},  # TEST values
}

GOOD = {
    "kn": [
        "ಇಂದಿನ ಬೆಲೆ ₹೨,೯೭೭, ಇದು ಕನಿಷ್ಠ ಬೆಂಬಲ ಬೆಲೆ ₹೨,೪೪೧ ಕ್ಕಿಂತ ಶೇ ೨೨ ಹೆಚ್ಚು.",
        "ಮೂರು ತಿಂಗಳ ಹಿಂದಿಗಿಂತ ಬೆಲೆ 9.3% ಹೆಚ್ಚಾಗಿದೆ.",
        "ಹಿಂದಿನ ೨೧ ವರ್ಷಗಳಲ್ಲಿ ೧೬ ವರ್ಷ ಬೆಲೆ ಏರಿತ್ತು.",
        "ಇವು ಹೊಂದಾಣಿಕೆಗಳು, ಖಚಿತ ಕಾರಣಗಳಲ್ಲ.",
    ],
    "en": [
        "Today's price is ₹2,977, which is 22% above the MSP of ₹2,441; in past years such a gap went with "
        "lower prices later.",
        "The price is 9.3% higher than 3 months ago, which went with higher prices later.",
        "In 16 of the 21 years from 2003 to 2024, the price 1 month later was higher, with a middle change "
        "of 1.1%; the worst year fell 5.4%.",
        "In 2015, a year like this one, the price changed 4.2% after 6 months.",
    ],
}


class FakeLLM:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts: list[str] = []

    def __call__(self, prompt: str) -> str:
        self.prompts.append(prompt)
        a = self.answers[min(len(self.prompts), len(self.answers)) - 1]
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, str) else json.dumps(a, ensure_ascii=False)


def _with(lang: str, i: int, text: str) -> dict:
    out = json.loads(json.dumps(GOOD))
    out[lang][i] = text
    return out


def test_faithful_text_accepted(tmp_path):
    llm = FakeLLM(GOOD)
    out = X.explain(PACK, call=llm, cache_dir=tmp_path)
    assert out == GOOD
    assert len(llm.prompts) == 1
    p = llm.prompts[0]
    assert '"price_now_rs": 2977' in p and '"value_pct": 9.3' in p
    assert "1.0914" not in p  # the LLM only sees display-rounded numbers
    assert '"middle_change_pct": 1.1' in p


@pytest.mark.parametrize(
    "lang,i,text",
    [
        ("en", 2, "In 18 of the 21 years from 2003 to 2024, the price 1 month later was higher."),
        ("en", 2, "Prices were higher in 76% of past years."),  # 16/21 computed by the LLM
        ("en", 0, "Today's price is ₹3,000, close to the usual."),  # rounded by the LLM
        ("en", 0, "The middle price could be ₹16 more."),  # a count passed off as rupees
        ("en", 1, "The price is 9.3% higher than 2 years ago."),  # a year count not in the pack
        ("en", 3, "In 2019 the same thing happened."),  # a past year not in the pack
        ("en", 2, "In eighteen of the years the price went up."),  # spelled-out number
        ("en", 2, "Prices rose in ¾ of the years."),  # non-digit numeral
    ],
)
def test_invented_number_rejected(tmp_path, lang, i, text):
    llm = FakeLLM(_with(lang, i, text))
    assert X.explain(PACK, call=llm, cache_dir=tmp_path) is None
    assert len(llm.prompts) == X.ATTEMPTS
    assert "rejected" in llm.prompts[1]  # the retry is told why


@pytest.mark.parametrize(
    "text",
    [
        "ಹಿಂದಿನ ೨೧ ವರ್ಷಗಳಲ್ಲಿ ೧೮ ವರ್ಷ ಬೆಲೆ ಏರಿತ್ತು.",  # Kannada digits, 18 is not in the pack
        "ಬೆಲೆ ಶೇ ೭೬ ವರ್ಷಗಳಲ್ಲಿ ಏರಿತ್ತು.",  # computed percentage in Kannada digits
        "ಹಿಂದಿನ ವರ್ಷಗಳಲ್ಲಿ ಹದಿನೆಂಟು ವರ್ಷ ಬೆಲೆ ಏರಿತ್ತು.",  # Kannada number word for 18
        "ಇಪ್ಪತ್ತೊಂದು ವರ್ಷಗಳಲ್ಲಿ ಬೆಲೆ ಏರಿತ್ತು.",  # compound number word: digits required
        "ಬೆಲೆ ೩,೦೦೦ ರೂಪಾಯಿ ಆಗಬಹುದು.",  # invented rupee amount
    ],
)
def test_invented_kannada_number_rejected(tmp_path, text):
    assert X.explain(PACK, call=FakeLLM(_with("kn", 2, text)), cache_dir=tmp_path) is None


@pytest.mark.parametrize(
    "answer",
    [
        "not json at all",
        '{"kn": ["ಬೆಲೆ"], "en": ["price"]',  # truncated
        "[]",
        {"kn": [], "en": GOOD["en"]},  # empty language
        {"en": GOOD["en"]},  # missing language
        {"kn": GOOD["kn"], "en": GOOD["en"] + ["One more sentence."]},  # 5 sentences
        {"kn": ["The price went up."], "en": GOOD["en"]},  # "kn" not in Kannada
        {"kn": GOOD["kn"], "en": ["ಬೆಲೆ ಏರಿತ್ತು."]},  # "en" in Kannada
        {"kn": GOOD["kn"], "en": [""]},
    ],
)
def test_bad_output_rejected(tmp_path, answer):
    assert X.explain(PACK, call=FakeLLM(answer), cache_dir=tmp_path) is None


def test_cache_hit_skips_the_call(tmp_path):
    llm = FakeLLM(GOOD)
    first = X.explain(PACK, call=llm, cache_dir=tmp_path)
    second = X.explain(dict(reversed(PACK.items())), call=llm, cache_dir=tmp_path)  # same pack, other order
    assert first == second == GOOD
    assert len(llm.prompts) == 1
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_rejection_is_cached_but_errors_are_not(tmp_path):
    bad = FakeLLM("not json")
    assert X.explain(PACK, call=bad, cache_dir=tmp_path) is None
    assert X.explain(PACK, call=bad, cache_dir=tmp_path) is None
    assert len(bad.prompts) == X.ATTEMPTS  # the second explain() hit the cached rejection

    other = {**PACK, "base_price": 2915.0}
    down = FakeLLM(RuntimeError("network down"))
    assert X.explain(other, call=down, cache_dir=tmp_path) is None
    assert not (tmp_path / f"{X.cache_key(other)}.json").exists()
    assert len(down.prompts) == X.ATTEMPTS


def test_retry_after_a_failed_call(tmp_path):
    llm = FakeLLM(RuntimeError("ReadTimeout"), GOOD)
    assert X.explain(PACK, call=llm, cache_dir=tmp_path) == GOOD
    assert "rejected" not in llm.prompts[1]  # a timeout is not a guard rejection


def test_retry_after_a_rejected_first_answer(tmp_path):
    llm = FakeLLM(_with("en", 2, "Prices were higher in 76% of past years."), GOOD)
    assert X.explain(PACK, call=llm, cache_dir=tmp_path) == GOOD
    assert "'76'" in llm.prompts[1]


def test_changed_pack_changes_the_cache_key():
    assert X.cache_key(PACK) != X.cache_key({**PACK, "base_price": 2915.0})


def test_only_whitelisted_fields_reach_the_prompt(tmp_path):
    llm = FakeLLM(GOOD)
    X.explain({**PACK, "farmer_name": "NAME-MUST-NOT-LEAK", "phone": "PHONE-MUST-NOT-LEAK"}, call=llm,
              cache_dir=tmp_path)  # fmt: skip
    assert "MUST-NOT-LEAK" not in llm.prompts[0]


def test_malformed_pack_returns_none_without_a_call(tmp_path):
    llm = FakeLLM(GOOD)
    assert X.explain({"drivers": []}, call=llm, cache_dir=tmp_path) is None
    assert llm.prompts == []


def test_no_similar_year_and_warning_are_stated():
    f = X.facts(
        {**PACK, "analogs": {"analogs": [], "reason": "no close past year"}, "guards": ["out_of_range"]}
    )
    assert "similar_past_years" not in f and f["similar_past_years_note"]
    assert f["warnings"] and "unlike most past years" in f["warnings"][0]
