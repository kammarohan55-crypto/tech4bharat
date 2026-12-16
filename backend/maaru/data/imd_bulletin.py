"""Validate the two editions of a Bengaluru IMD state agromet bulletin."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError, PyPdfError

_DIGITS = str.maketrans("೦೧೨೩೪೫೬೭೮೯", "0123456789")
# From 15 Dec 2026 the English text layer reads only "Meteorological Centre, Bengaluru";
# "State Agro-" survives only in the Hindi line. Title, number, date and window still bind the issue.
_PUBLISHER = re.compile(
    r"\bIndia\s+Meteorological\s+Department\b.*?"
    r"\b(?:State\s+Agro[- ])?Meteorological\s+Centre\b.*?\bBengaluru\b",
    re.IGNORECASE | re.DOTALL,
)
_EN_TITLE = re.compile(
    r"\bAgro\s*met\s+Advisory\s+Service\s+Bulletin\s+for\s+the\s+State\s+of\s+Karnataka\b",
    re.IGNORECASE,
)
_ISSUE_NUMBER = r"([0-9]{1,4})\s*/\s*([0-9]{4})\b"
_EN_NUMBER = re.compile(rf"\bBulletin\s+No\.?\s*:?\s*{_ISSUE_NUMBER}", re.IGNORECASE)
# The two verified Kannada layouts render the number label differently in PDF text extraction.
_KN_NUMBER = re.compile(rf"(?:ಬುಲೆಟಿನ್\s+(?:ಸಂಖ್ಯೆ|ಸಂಖ್ೆಯ)|ಬು¬ೆġŖ\s+ಸಂ\x91ೆÍ)\s*[:.]?\s*{_ISSUE_NUMBER}")
_NUMERIC_DATE = r"[0-9]{1,2}\s*[./-]\s*[0-9]{1,2}\s*[./-]\s*[0-9]{4}"
_NAMED_DATE = r"[0-9]{1,2}(?:st|nd|rd|th)?\s+[a-z]+\.?[,]?\s+[0-9]{4}"
_DATE = rf"(?:{_NUMERIC_DATE}|{_NAMED_DATE})"
_EN_ISSUED = re.compile(rf"\bIssued\s+on\s*:?\s*({_DATE})\b", re.IGNORECASE)
_KN_ISSUED = re.compile(rf"\s*(?:ದಿನಾಂಕ\s*:?\s*)?({_NUMERIC_DATE})\s+ರಂದು(?=\s|[.,]|$)")
_COVERAGE = re.compile(
    r"\bSummary\s+of\s+Seven\s+days\s+rainfall\s+over\s+the\s+State\s*\(([^()]*)\)",
    re.IGNORECASE,
)
_WINDOW = re.compile(rf"\s*({_DATE})\s*(?:[-–—−]|\bto\b)\s*({_DATE})\s*", re.IGNORECASE)
_MONTHS = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)
_MONTH_NUMBER = {name: number for number, month in enumerate(_MONTHS, 1) for name in (month, month[:3])}
_MONTH_NUMBER["sept"] = 9

_WARNING_SECTION = re.compile(
    r"\bWeather warning for Karnataka for next seven days\s*:\s*\*?",
    re.IGNORECASE,
)
_WARNING_FIELDS = {
    "thunderstorm warning": "thunderstorm",
    "gusty wind warning": "gusty_wind",
    "heavy rainfall warning": "heavy_rainfall",
    "temperature warning": "temperature",
}
_WARNING_LABEL = re.compile(
    r"(?:^|\n)\s*(" + "|".join((*_WARNING_FIELDS, "temperature forecast")) + r")\s*:",
    re.IGNORECASE,
)
_NIL = re.compile(r"(?:nil|none)\.?", re.IGNORECASE)
_HAZARD = {
    "thunderstorm": r"thunderstorms?(?:\s+with\s+lightning)?",
    "gusty_wind": r"gusty winds?",
    "heavy_rainfall": r"(?:heavy(?:\s+to\s+very\s+heavy)?|very\s+heavy)\s+rain(?:fall)?",
    "temperature": r"(?:heat|cold)\s+wave(?: conditions)?",
}
_EXPLICIT_WARNING = {
    category: re.compile(
        rf"^{hazard}\s+(?:(?:is|are)\s+)?(?:very\s+)?(?:likely|expected)"
        r"(?:\s+to\s+occur)?(?=[.]|$|\s+(?:at|in|over|on|from|during|along|across|for)\b)",
        re.IGNORECASE,
    )
    for category, hazard in _HAZARD.items()
}
_WARNING_NEGATION = re.compile(r"\b(?:no|not|nil|none|unlikely|cancelled|withdrawn)\b", re.IGNORECASE)


class BulletinParseError(ValueError):
    """The bulletin does not reliably identify a paired IMD issue and coverage window."""


@dataclass(frozen=True)
class BulletinFacts:
    issue_number: str
    issue_date: date
    coverage_start: date
    coverage_end: date
    warning_categories: tuple[str, ...]
    warnings_clear: bool


def _front_pages(pdf: bytes, edition: str, count: int) -> tuple[str, ...]:
    if not pdf.startswith(b"%PDF-") or not pdf.rstrip().endswith(b"%%EOF"):
        raise BulletinParseError(f"Invalid {edition} PDF")
    try:
        reader = PdfReader(BytesIO(pdf))
        if reader.is_encrypted:
            raise PdfReadError("Encrypted document")
        return tuple(page.extract_text().translate(_DIGITS) for page in reader.pages[:count])
    except (PyPdfError, KeyError, TypeError, ValueError) as exc:
        raise BulletinParseError(f"Unreadable {edition} PDF") from exc


def _parse_date(value: str) -> date:
    try:
        if re.fullmatch(_NUMERIC_DATE, value):
            day, month, year = map(int, re.split(r"[./-]", value))
        else:
            day_text, month_text, year_text = value.lower().split()
            day = int(re.sub(r"(st|nd|rd|th)$", "", day_text))
            month, year = _MONTH_NUMBER[month_text.rstrip(".,")], int(year_text)
        return date(year, month, day)
    except (KeyError, ValueError) as exc:
        raise BulletinParseError("Invalid date in bulletin") from exc


def _identity(header: str, edition: str) -> tuple[str, date]:
    if not _PUBLISHER.search(header):
        raise BulletinParseError(f"Missing IMD Bengaluru publisher in {edition} PDF")
    if edition == "English" and not _EN_TITLE.search(header):
        raise BulletinParseError("Missing Karnataka agromet bulletin title")
    number_pattern = _EN_NUMBER if edition == "English" else _KN_NUMBER
    numbers = list(number_pattern.finditer(header))
    if len(numbers) != 1:
        raise BulletinParseError(f"Missing or ambiguous issue number in {edition} PDF")
    number = numbers[0]
    if edition == "English":
        dates = _EN_ISSUED.findall(header)
    else:
        # Bind the Kannada date to the issue line even with a legacy font. Other
        # dates on the page, and PDF creation or modification dates, are unrelated.
        issued = _KN_ISSUED.match(header, number.end())
        dates = [issued[1]] if issued else []
    if len(dates) != 1:
        raise BulletinParseError(f"Missing or ambiguous issue date in {edition} PDF")
    issued_on = _parse_date(dates[0])
    if int(number[1]) == 0 or int(number[2]) != issued_on.year:
        raise BulletinParseError(f"Inconsistent issue number and date in {edition} PDF")
    return f"{int(number[1])}/{issued_on.year}", issued_on


def _coverage(pages: tuple[str, ...], issued_on: date) -> tuple[date, date]:
    headings = _COVERAGE.findall("\n".join(pages))
    window = _WINDOW.fullmatch(headings[0]) if len(headings) == 1 else None
    if window is None:
        raise BulletinParseError("Missing or ambiguous seven-day rainfall coverage window")
    starts_on, ends_on = _parse_date(window[1]), _parse_date(window[2])
    if (ends_on - starts_on).days != 6 or (starts_on - issued_on).days not in (0, 1):
        raise BulletinParseError("Inconsistent issue date and seven-day rainfall coverage window")
    return starts_on, ends_on


def _warnings(header: str) -> tuple[tuple[str, ...], bool]:
    heading = _WARNING_SECTION.search(header)
    if heading is None:
        return (), False
    section = header[heading.end() :]
    labels = list(_WARNING_LABEL.finditer(section))
    names = [match[1].casefold() for match in labels]
    expected = {*_WARNING_FIELDS, "temperature forecast"}
    if len(names) != len(expected) or set(names) != expected:
        return (), False
    if section[: labels[0].start()].strip() or len(re.findall(r"\bwarning\s*:", section, re.I)) != 4:
        return (), False

    values = {}
    for label, next_label in zip(labels, [*labels[1:], None], strict=True):
        category = _WARNING_FIELDS.get(label[1].casefold())
        if category is not None:
            end = next_label.start() if next_label is not None else len(section)
            values[category] = " ".join(section[label.end() : end].split())
    active = tuple(
        category
        for category, value in values.items()
        if _EXPLICIT_WARNING[category].match(value) and not _WARNING_NEGATION.search(value)
    )
    clear = all(_NIL.fullmatch(value) for value in values.values())
    return active, clear


def parse_bulletin_pair(english_pdf: bytes, kannada_pdf: bytes) -> BulletinFacts:
    """Return facts supported by the matching issue and dated state coverage heading."""
    english = _front_pages(english_pdf, "English", 2)
    kannada = _front_pages(kannada_pdf, "Kannada", 1)
    if not english or not kannada:
        raise BulletinParseError("Missing issue cover page")
    issue_number, issue_date = _identity(english[0], "English")
    if (issue_number, issue_date) != _identity(kannada[0], "Kannada"):
        raise BulletinParseError("English and Kannada bulletin issues do not match")
    starts_on, ends_on = _coverage(english, issue_date)
    categories, clear = _warnings(english[0])
    return BulletinFacts(issue_number, issue_date, starts_on, ends_on, categories, clear)
