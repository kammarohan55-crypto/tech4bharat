"""D84: official office phones are parsed strictly (valid district and number); nothing is guessed."""

from maaru import contacts_import as ci
from maaru.contacts import horticulture_offices
from maaru.quality.check import clean_evidence

# Same structure as the official page: district heading row, office heading row, data rows (no., name, post,
# phone, email). The name column is never kept.
HTML = """
<table>
<tr><td>ಕೋಲಾರ</td></tr>
<tr><td>ಹಿರಿಯ ಸಹಾಯಕ ತೋಟಗಾರಿಕೆ ನಿರ್ದೇಶಕರು (ಜಿಪಂ) ಬಂಗಾರಪೇಟೆ</td></tr>
<tr><td>1</td><td>A Person</td><td>ಹಿ.ಸ.ತೋ.ನಿ</td><td>08153-254050&#8204;</td><td>x@example.org</td></tr>
<tr><td>ಹಿರಿಯ ಸಹಾಯಕ ತೋಟಗಾರಿಕೆ ನಿರ್ದೇಶಕರು (ಜಿ.ಪಂ) ಹುನಗುಂದ</td></tr>
<tr><td>1</td><td>B Person</td><td>ಹಿಸತೋನಿ</td><td>085351-260469</td><td></td></tr>
<tr><td>Not a district</td></tr>
<tr><td>ತೋಟಗಾರಿಕೆ ಉಪ ನಿರ್ದೇಶಕರು (ರಾವ)</td></tr>
<tr><td>1</td><td>C Person</td><td>DDH</td><td>08152-224033</td><td></td></tr>
</table>
<p>ಇತ್ತೀಚಿನ ನವೀಕರಣ: 24-11-2026</p>
"""


def test_parse_keeps_valid_rows_drops_malformed_and_never_keeps_names():
    kept, dropped = ci.parse(HTML)
    assert len(kept) == 2 and len(dropped) == 1  # the 12-digit number is dropped, not repaired
    a = kept[0]
    assert a["district_en"] == "Kolar" and a["phone"] == "08153254050" and a["display"] == "08153-254050"
    assert a["place_kn"] == "ಬಂಗಾರಪೇಟೆ" and a["en"].startswith("Senior Assistant Director of Horticulture")
    assert "Person" not in str(kept)  # golden rule 7: no personal names
    # a row under an unknown heading keeps the last real district: rows are never attached to a made-up one
    assert kept[1]["district_en"] == "Kolar" and kept[1]["en"].startswith("Deputy Director")
    assert ci.page_date(HTML) == "2026-11-24"


def test_valid_phone_rules():
    assert ci.valid_phone("080-27681204") == "08027681204"
    assert ci.valid_phone("9480823902 / 08531-260101") == "9480823902"
    assert ci.valid_phone("08156-21072") is None and ci.valid_phone("") is None
    assert ci.display("08027681204") == "080-27681204" and ci.display("08212430450") == "0821-2430450"


def test_generated_office_list_is_valid():
    h = horticulture_offices()
    if h is None:  # the generated file is committed; this only guards a fresh checkout without it
        return
    offices = [o for d in h["districts"] for o in d["offices"]]
    assert len(h["districts"]) >= 20 and len(offices) >= 100
    assert h["source"].startswith("https://") and h["checked"]


def test_evidence_with_numbers_is_dropped_in_any_script():
    assert clean_evidence(["soft patch", "keeps ೩ months", "lasts 3 days", "  green  shoots "]) == [
        "soft patch",
        "green shoots",
    ]
