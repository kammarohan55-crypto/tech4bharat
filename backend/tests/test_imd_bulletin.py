"""Parser regressions using synthetic document text, never feed data."""

from datetime import date
from io import BytesIO
from types import SimpleNamespace

import pytest
from pypdf import PdfWriter
from pypdf.errors import LimitReachedError

from maaru.data import imd_bulletin

_PUBLISHER = """Government of India
India Meteorological Department
State Agro-Meteorological Centre,
Bengaluru- 560 001
"""
_EN_HEADER = (
    _PUBLISHER
    + """Agromet Advisory Service Bulletin for the State of Karnataka
Bulletin No. 96/2026
Issued on 01.12.2026
"""
)
_KN_HEADER = (
    _PUBLISHER
    + """ಕ£ಾ\x8fಟಕ ªಾಜÍ\x90ಾ´Ė ಕೃĽ ಸಲ²ಾ ±ೇ®ಾ ಬು¬ೆġŖ
ಬು¬ೆġŖ ಸಂ\x91ೆÍ  ೯೬ / ೨೦೨೬
೧.೧೨.೨೦೨೬ ರಂದು Īೕಡ¬ಾĖ¡ೆ
"""
)
_WARNINGS = """WEATHER WARNING FOR KARNATAKA FOR NEXT SEVEN DAYS: *
Thunderstorm Warning:
Nil
Gusty wind Warning: Nil
Heavy Rainfall Warning: Nil
TEMPERATURE FORECAST:
Minimum temperature is likely to remain steady.
TEMPERATURE WARNING: Nil.
"""
_WINDOW = "Summary of Seven days rainfall over the State (01st December 2026 –07th Dec. 2026)"
_EN_PDF = b"%PDF-1.7\nEN fixture\n%%EOF\n"
_KN_PDF = b"%PDF-1.7\nKN fixture\n%%EOF\n"


@pytest.fixture
def parse_synthetic_pair(monkeypatch):
    def parse(english=_EN_HEADER + _WARNINGS, kannada=_KN_HEADER, coverage=_WINDOW):
        documents = {_EN_PDF: [english, coverage], _KN_PDF: [kannada]}

        def reader(stream):
            def page(text):
                return SimpleNamespace(extract_text=lambda: text)

            return SimpleNamespace(
                is_encrypted=False, pages=[page(text) for text in documents[stream.read()]]
            )

        monkeypatch.setattr(imd_bulletin, "PdfReader", reader)
        return imd_bulletin.parse_bulletin_pair(_EN_PDF, _KN_PDF)

    return parse


@pytest.mark.parametrize("number_label", ["ಬು¬ೆġŖ ಸಂ\x91ೆÍ", "ಬುಲೆಟಿನ್ ಸಂಖ್ಯೆ"])
def test_pair_checks_matching_native_digits_and_explicit_cover_dates(parse_synthetic_pair, number_label):
    facts = parse_synthetic_pair(
        kannada=_KN_HEADER.replace("ಬು¬ೆġŖ ಸಂ\x91ೆÍ", number_label),
        coverage="Extended range forecast (27.11.2026 to 03.12.2026)\n" + _WINDOW,
    )
    assert facts == imd_bulletin.BulletinFacts(
        "96/2026", date(2026, 12, 1), date(2026, 12, 1), date(2026, 12, 7), (), True
    )


def test_issue_number_from_the_december_four_kannada_pdf_font(parse_synthetic_pair):
    english = _EN_HEADER.replace("96/2026", "97/2026").replace("01.12.2026", "04.12.2026")
    kannada = _PUBLISHER + "ಬುಲೆಟಿನ್ ಸಂಖ್ೆಯ 97 / 2026\n04.12.2026 ರಂದು ನೇಡಲನಗಿದೆ\n"
    coverage = "Summary of Seven days rainfall over the State (04th December 2026 –10th Dec. 2026)"
    facts = parse_synthetic_pair(english=english, kannada=kannada, coverage=coverage)
    assert facts.issue_number == "97/2026"
    assert (facts.issue_date, facts.coverage_end) == (date(2026, 12, 4), date(2026, 12, 10))


def test_december_fifteen_header_without_state_agro_in_english(parse_synthetic_pair):
    """IMD's 15 Dec 2026 layout keeps "State Agro-" only in Hindi; the English line is shorter."""
    short = _PUBLISHER.replace("State Agro-Meteorological Centre,", "Meteorological Centre,")
    facts = parse_synthetic_pair(
        english=_EN_HEADER.replace(_PUBLISHER, short) + _WARNINGS,
        kannada=_KN_HEADER.replace(_PUBLISHER, short),
    )
    assert facts.issue_number == "96/2026"


def test_publisher_still_requires_imd_and_bengaluru(parse_synthetic_pair):
    english = _EN_HEADER.replace("Bengaluru- 560 001", "Chennai- 600 006") + _WARNINGS
    with pytest.raises(imd_bulletin.BulletinParseError, match="publisher"):
        parse_synthetic_pair(english=english)


@pytest.mark.parametrize(
    "old,new",
    [
        ("೯೬", "೯೫"),
        ("೧.೧೨.೨೦೨೬", "೨.೧೨.೨೦೨೬"),
    ],
)
def test_different_issues_are_rejected(parse_synthetic_pair, old, new):
    with pytest.raises(imd_bulletin.BulletinParseError, match="do not match"):
        parse_synthetic_pair(kannada=_KN_HEADER.replace(old, new))


@pytest.mark.parametrize(
    "coverage",
    [
        "Extended range forecast (27.11.2026 to 03.12.2026)",
        _WINDOW.replace("07th", "12th"),
        _WINDOW.replace("December", "November"),
        _WINDOW + "\n" + _WINDOW,
    ],
)
def test_alternative_or_inconsistent_windows_are_rejected(parse_synthetic_pair, coverage):
    with pytest.raises(imd_bulletin.BulletinParseError, match="coverage window"):
        parse_synthetic_pair(coverage=coverage)


def test_numeric_window_may_continue_into_new_year(parse_synthetic_pair):
    facts = parse_synthetic_pair(
        english=_EN_HEADER.replace("01.12.2026", "29.12.2026"),
        kannada=_KN_HEADER.replace("೧.೧೨.೨೦೨೬", "೨೯.೧೨.೨೦೨೬"),
        coverage="Summary of Seven days rainfall over the State (29-12-2026 to 04-01-2027)",
    )
    assert (facts.coverage_start, facts.coverage_end) == (date(2026, 12, 29), date(2027, 1, 4))


def test_missing_issue_metadata_cannot_be_inferred_from_other_dates(parse_synthetic_pair):
    with pytest.raises(imd_bulletin.BulletinParseError, match="issue date"):
        parse_synthetic_pair(kannada=_KN_HEADER.replace("ರಂದು", "ಇಂದು"))


def test_warning_categories_use_explicit_statements_and_ignore_temperature_forecast(parse_synthetic_pair):
    warnings = _WARNINGS.replace(
        "Heavy Rainfall Warning: Nil", "Heavy Rainfall Warning: Heavy rainfall likely at isolated places."
    ).replace("Minimum temperature is likely to remain steady.", "A rise in temperature is expected.")
    facts = parse_synthetic_pair(english=_EN_HEADER + warnings)
    assert facts.warning_categories == ("heavy_rainfall",)
    assert not facts.warnings_clear


@pytest.mark.parametrize(
    "warnings",
    [
        _WARNINGS.replace("Heavy Rainfall Warning: Nil", ""),
        _WARNINGS.replace("Heavy Rainfall Warning: Nil", "Heavy Rainfall Warning: See district table."),
        _WARNINGS.replace(
            "Heavy Rainfall Warning: Nil", "Heavy Rainfall Warning: Heavy rainfall likely to end."
        ),
        _WARNINGS.replace(
            "Heavy Rainfall Warning: Nil", "Heavy Rainfall Warning: Heavy rainfall is not expected."
        ),
        _WARNINGS.replace("TEMPERATURE WARNING:", "Fog Warning: See table.\nTEMPERATURE WARNING:"),
    ],
)
def test_ambiguous_warnings_preserve_publisher_only_bulletin(parse_synthetic_pair, warnings):
    facts = parse_synthetic_pair(english=_EN_HEADER + warnings)
    assert facts.warning_categories == ()
    assert not facts.warnings_clear


@pytest.mark.parametrize("invalid", [b"<html>Error</html>", b"%PDF-1.5\ntruncated", b"%PDF-1.5\n%%EOF"])
def test_bad_pdf_rejected_at_reader_boundary(invalid):
    with pytest.raises(imd_bulletin.BulletinParseError, match="English PDF"):
        imd_bulletin.parse_bulletin_pair(invalid, b"")


def test_encrypted_pdfs_rejected():
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.encrypt("fixture-only")
    out = BytesIO()
    writer.write(out)
    with pytest.raises(imd_bulletin.BulletinParseError, match="Unreadable English PDF"):
        imd_bulletin.parse_bulletin_pair(out.getvalue(), out.getvalue())


def test_reader_limit_is_reported_as_an_invalid_bulletin(monkeypatch):
    def exceeded(_stream):
        raise LimitReachedError("fixture limit")

    monkeypatch.setattr(imd_bulletin, "PdfReader", exceeded)
    with pytest.raises(imd_bulletin.BulletinParseError, match="Unreadable English PDF"):
        imd_bulletin.parse_bulletin_pair(_EN_PDF, _KN_PDF)
