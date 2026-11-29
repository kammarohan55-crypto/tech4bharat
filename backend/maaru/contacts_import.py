"""Import official office phone numbers into config (D84).

Source S27: Department of Horticulture, Karnataka, district and taluk office list (the Kannada page, which is
the department's primary list).

`python -m maaru.cli contacts import-horticulture` fetches the page politely (generic User-Agent), saves
the raw HTML under data/raw/contacts/ with a manifest entry, and writes config/contacts_horticulture.yaml.
Only office designations and office phones are kept (no personal names, golden rule 7). A row is kept
only when its district is one of Karnataka's 30 districts and its phone is a valid Indian number: an
11-digit landline with the STD code or a 10-digit mobile. Malformed numbers on the page are dropped and
counted, never repaired.
"""

from __future__ import annotations

import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import yaml

from maaru.config import REPO_ROOT

URL = "https://horticulturedir.karnataka.gov.in/4/district-offices/kn"
OUT = REPO_ROOT / "config" / "contacts_horticulture.yaml"
RAW_DIR = REPO_ROOT / "data" / "raw" / "contacts"
# karnataka.gov.in servers send no intermediate; this is GlobalSign's public one (see config/certs/README.md)
GOV_KA_INTERMEDIATE = REPO_ROOT / "config" / "certs" / "globalsign_gcc_r46_ov_tls_ca_2025.pem"

DISTRICTS = {  # Kannada heading on the page -> English name
    "ಬಾಗಲಕೋಟೆ": "Bagalkot", "ಬಳ್ಳಾರಿ": "Ballari", "ಬೆಂಗಳೂರು ಗ್ರಾಮಾಂತರ": "Bengaluru Rural",
    "ಬೆಂಗಳೂರು ನಗರ ಜಿಲ್ಲೆ": "Bengaluru Urban", "ಬೆಳಗಾವಿ": "Belagavi", "ಬೀದರ": "Bidar",
    "ಚಾಮರಾಜನಗರ": "Chamarajanagar", "ಚಿಕ್ಕಮಗಳೂರು": "Chikkamagaluru", "ಚಿಕ್ಕಬಳ್ಳಾಪುರ": "Chikkaballapur",
    "ಚಿತ್ರದುರ್ಗ": "Chitradurga", "ದಕ್ಷಿಣ ಕನ್ನಡ": "Dakshina Kannada", "ದಾವಣಗೆರೆ": "Davanagere",
    "ಧಾರವಾಡ": "Dharwad", "ಗದಗ": "Gadag", "ಹಾಸನ": "Hassan", "ಹಾವೇರಿ": "Haveri", "ಕಲಬುರಗಿ": "Kalaburagi",
    "ಕೊಡಗು": "Kodagu", "ಕೋಲಾರ": "Kolar", "ಕೊಪ್ಪಳ": "Koppal", "ಮಂಡ್ಯ": "Mandya", "ಮೈಸೂರು": "Mysuru",
    "ರಾಯಚೂರು": "Raichur", "ರಾಮನಗರ": "Ramanagara", "ಶಿವಮೊಗ್ಗ": "Shivamogga", "ತುಮಕೂರು": "Tumakuru",
    "ಉಡುಪಿ": "Udupi", "ಉತ್ತರ ಕನ್ನಡ": "Uttara Kannada", "ವಿಜಯಪುರ": "Vijayapura", "ಯಾದಗಿರಿ": "Yadgir",
}  # fmt: skip
# English job title from the Kannada designation (the English page lists offices in a different order and
# disagrees on some digits, so only the Kannada page is used; English labels are built from these titles)
TITLES = [
    (r"ಜಂಟಿ\s*ನಿರ್ದೇಶಕ", "Joint Director of Horticulture"),
    (r"ಹಿರಿಯ ಸಹಾಯಕ|ಹಿ\.ಸ\.ತೋ\.ನಿ", "Senior Assistant Director of Horticulture"),
    (r"ಉಪ ನಿರ್ದೇಶಕ", "Deputy Director of Horticulture"),
    (r"ಸಹಾಯಕ ತೋ", "Assistant Director of Horticulture"),
    (r"ನಿರ್ದೇಶಕ", "Director of Horticulture"),
]
_ZW = re.compile("[​-‍⁠﻿]")


class _Tables(HTMLParser):
    """Rows of every <table>, cell text only."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, _attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append(" ".join(_ZW.sub("", "".join(self._cell)).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None and self.tables:
            self.tables[-1].append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def valid_phone(raw: str) -> str | None:
    """First valid number in a cell: 11-digit landline with STD code, or 10-digit mobile. Otherwise None."""
    for part in re.split(r"[/,;]| or ", _ZW.sub("", raw)):
        digits = re.sub(r"[\s-]", "", part)
        if re.fullmatch(r"0\d{10}", digits) or re.fullmatch(r"[6-9]\d{9}", digits):
            return digits
    return None


FOUR_DIGIT_STD = ("0816", "0820", "0821", "0824", "0831", "0836")  # Tumakuru, Udupi, Mysuru, Mangaluru, ...


def display(phone: str) -> str:
    if len(phone) == 10:
        return f"{phone[:5]} {phone[5:]}"
    n = 3 if phone.startswith("080") else 4 if phone[:4] in FOUR_DIGIT_STD else 5
    return f"{phone[:n]}-{phone[n:]}"


def title_en(office_kn: str) -> str:
    base = next((en for pat, en in TITLES if re.search(pat, office_kn)), "Horticulture office")
    if re.search(r"ಜಿ\.?\s?ಪಂ|ಜಿಲ್ಲಾ ಪಂಚಾಯ", office_kn):
        base += " (Zilla Panchayat)"
    elif re.search(r"ರಾ\.?\s?ವ|ರಾಜ್ಯ\s?ವಲಯ", office_kn):
        base += " (State sector)"
    return base


def place_kn(office_kn: str) -> str:
    """The town in an office title: the text after the last ')' or ',' (e.g. '... (ಜಿಪಂ) ಬಂಗಾರಪೇಟೆ')."""
    tail = re.split(r"[),]", office_kn)[-1].strip(" .")
    return tail or office_kn


def parse(html: str) -> tuple[list[dict], list[dict]]:
    p = _Tables()
    p.feed(html)
    kept, dropped, seen = [], [], set()
    for table in p.tables:
        district = office = ""
        for row in table:
            cells = [c for c in row if c]
            if not cells:
                continue
            if len(cells) == 1:
                if cells[0] in DISTRICTS:
                    district, office = cells[0], ""
                else:
                    office = cells[0]
                continue
            if not district or not re.fullmatch(r"\d+", row[0]) or len(row) < 4 or not row[3]:
                continue
            label = office or f"{row[2]} {district}"
            phone = valid_phone(row[3])
            if not phone:
                dropped.append({"district": DISTRICTS[district], "office_kn": label, "as_printed": row[3]})
                continue
            if (label, phone) in seen:
                continue
            seen.add((label, phone))
            kept.append({"district_en": DISTRICTS[district], "district_kn": district, "kn": label,
                         "en": title_en(label), "place_kn": place_kn(label), "phone": phone,
                         "display": display(phone)})  # fmt: skip
    return kept, dropped


def page_date(html: str) -> str | None:
    m = re.search(r"ಇತ್ತೀಚಿನ ನವೀಕರಣ\s*:?\s*(?:<[^>]+>\s*)*(\d{2})-(\d{2})-(\d{4})", html)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


def import_horticulture(today: date | None = None) -> Path:
    from maaru.data.manifest import Manifest
    from maaru.http import PoliteClient

    today = today or date.today()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    raw = RAW_DIR / f"horticulture_district_offices_kn_{today.isoformat()}.html"
    if not raw.exists():  # one download per day: the page has a visitor counter, so bytes differ per fetch
        with PoliteClient(min_interval=2.0, extra_ca=GOV_KA_INTERMEDIATE) as c:
            raw.write_bytes(c.get(URL, use_cache=False).body)
    html = raw.read_text("utf-8", errors="replace")
    kept, dropped = parse(html)
    if len(kept) < 50:
        raise RuntimeError(f"only {len(kept)} offices parsed: the page layout may have changed; not writing")
    Manifest().add(raw, source_id="S27", url_or_page=URL, rows=len(kept),
                   notes=f"{len(kept)} offices kept, {len(dropped)} malformed phones dropped")  # fmt: skip
    doc = {
        "generated_by": "python -m maaru.cli contacts import-horticulture (do not edit by hand)",
        "source": URL,
        "source_en": "Department of Horticulture, Karnataka: district and taluk offices",
        "source_kn": "ತೋಟಗಾರಿಕೆ ಇಲಾಖೆ, ಕರ್ನಾಟಕ: ಜಿಲ್ಲಾ ಮತ್ತು ತಾಲೂಕು ಕಚೇರಿಗಳು",
        "source_date": page_date(html),
        "checked": today.isoformat(),
        "raw_file": str(raw.relative_to(REPO_ROOT)).replace("\\", "/"),
        "dropped_malformed": dropped,
        "offices": kept,
    }
    OUT.write_text(
        "# Generated from the official Horticulture Department page; see maaru/contacts_import.py.\n"
        + yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=200),
        "utf-8",
    )
    return OUT
