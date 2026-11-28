"""Extract FCI central-pool observations from the archived DFPD bulletins (requires pdfplumber)."""

import csv
import hashlib
import json
import re
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from html import unescape
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/data/public_context"
GRAINS = ("rice", "wheat", "coarsegrains", "total")
SOURCE = json.loads((REPORT / "sources.json").read_bytes())


def content(entry):
    path = ROOT / entry["path"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError(f"Source changed: {path}")
    return path


def bulletin(path):
    with pdfplumber.open(path) as document:
        text = document.pages[8].extract_text()
    if "Monthwise Stock in Central Pool" not in text or "in lakh tons" not in text:
        raise ValueError(f"Unexpected stock table in {path}")
    # The last year in a PDF has blank cells. Hindi text and wrapped English labels
    # are omitted by the ASCII projection; column values retain their printed order.
    lines = text.split("Foodgrains Stocking Norms")[0].encode("ascii", "ignore").decode().splitlines()
    table = []
    for line in lines:
        values = re.findall(r"\d+\.\d+", line)
        if not values:
            continue
        year = re.match(r"\s*(20\d\d)\b", line)
        if year:
            active_year = int(year.group(1))
        grain = GRAINS[len(table) % 4]
        if (grain == "rice") != bool(year):
            raise ValueError(f"Misaligned year header in {path}")
        label = line[: line.index(values[0])].replace(" ", "").lower()
        if grain not in label and not (grain == "wheat" and label.endswith("eat)")):
            raise ValueError(f"Misaligned commodity in {path}: {label}")
        table.append((active_year, grain, values))
    if len(table) != 16:
        raise ValueError(f"Incomplete table in {path}")
    return table


def main():
    sources = {Path(s["path"]).name: s for s in SOURCE["files"]}
    by_date = defaultdict(dict)
    revisions = []
    components_warnings = []
    overlaps = 0
    for source in (
        "foodgrain_sep2022.pdf",
        "foodgrain_may2023.pdf",
        "foodgrain_may2024.pdf",
        "dfpd_dec2025_table.csv",
    ):
        if source.endswith(".pdf"):
            table = bulletin(content(sources[source]))
        else:
            with content(SOURCE["december_2025_table"]).open(encoding="utf-8", newline="") as stream:
                table = [(int(year), grain, months) for year, grain, *months in list(csv.reader(stream))[1:]]
        vintage = defaultdict(dict)
        for year, grain, months in table:
            for month, number in enumerate(months, start=1):
                if number:
                    vintage[date(year, month, 1).isoformat()][grain] = Decimal(number)
        for as_of, values in vintage.items():
            if set(values) != set(GRAINS):
                raise ValueError(f"Incomplete grain data in {source} on {as_of}")
            error = values["total"] - sum(values[g] for g in GRAINS[:3])
            if abs(error) > Decimal("0.02"):
                components_warnings.append(
                    {"as_of": as_of, "source": source, "total_minus_components": float(error)}
                )
            if by_date[as_of]:
                overlaps += 1
                previous = by_date[as_of]
                if previous["values"] != values:
                    revisions.append(
                        {
                            "as_of": as_of,
                            "older_source": previous["sources"][-1],
                            "older_values": {k: float(v) for k, v in previous["values"].items()},
                            "newer_source": source,
                            "newer_values": {k: float(v) for k, v in values.items()},
                        }
                    )
                previous["values"] = values
                previous["sources"].append(source)
            else:
                by_date[as_of] = {"values": values, "sources": [source]}
    quarter = sources["dfpd_2026_01_quarterly.pdf"]
    with pdfplumber.open(content(quarter)) as doc:
        quarter_text = doc.pages[0].extract_text()
    quarterly = []
    for match in re.finditer(r"^(\d{2}\.\d{2}\.\d{4})\s+((?:\d+\.\d+\s+){6}\d+\.\d+)", quarter_text, re.M):
        day = datetime.strptime(match[1], "%d.%m.%Y").date().isoformat()
        wheat, wheat_norm, rice, rice_norm, *_ = map(Decimal, match[2].split())
        values = by_date[day]["values"]
        if (values["wheat"], values["rice"]) != (wheat, rice):
            raise ValueError(f"Quarterly cross-check disagrees at {day}")
        quarterly.append(
            {
                "as_of": day,
                "wheat_norm": float(wheat_norm),
                "rice_norm": float(rice_norm),
                "wheat_actual_minus_norm": float(wheat - wheat_norm),
                "rice_actual_minus_norm": float(rice - rice_norm),
            }
        )
    if len(quarterly) != 25:
        raise ValueError("Incomplete quarterly cross-check")
    snapshot = content(sources["fci_stock_listing.html"]).read_text(encoding="utf8")
    region = None
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", snapshot, flags=re.S):
        fields = [
            unescape(re.sub(r"<[^>]+>", "", c)).strip()
            for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, flags=re.S)
        ]
        if len(fields) == 13 and fields[2] == "कर्नाटक":
            region = {
                "region": "Karnataka",
                "as_of": datetime.strptime(fields[3], "%d/%m/%Y").date().isoformat(),
                "rice": float(fields[10]),
                "wheat": float(fields[11]),
                "rice_plus_wheat": float(fields[12]),
                "source": "fci_stock_listing.html",
            }
    if region is None:
        raise ValueError("The FCI state listing no longer includes the Karnataka row")
    records = [
        {"as_of": day, **{g: float(v) for g, v in row["values"].items()}, "sources": row["sources"]}
        for day, row in sorted(by_date.items())
    ]
    for a, b in zip(records[:-1], records[1:], strict=True):
        previous, current = date.fromisoformat(a["as_of"]), date.fromisoformat(b["as_of"])
        if (current.year - previous.year) * 12 + current.month - previous.month != 1:
            raise ValueError("Missing month in joined stock series")
    report = {
        "scope": "All-India central pool opening stocks",
        "unit": "lakh metric tonnes",
        "observed_at": "2026-11-28",
        "historical_published_at": None,
        "historical_forecast_eligible": False,
        "availability": (
            "Observation dates are first-of-month stock dates. Public release dates for individual "
            "observations were not established."
        ),
        "months": len(records),
        "records": records,
        "overlapping_month_checks": overlaps,
        "revisions": revisions,
        "reported_total_discrepancies_over_0_02": components_warnings,
        "quarterly_cross_checks": quarterly,
        "quarterly_source": quarter["url_or_page"],
        "karnataka_snapshot": region,
        "sources_file": "sources.json",
    }
    (REPORT / "stocks.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(
        f"{len(records)} months, {len(quarterly)} quarterly checks, {len(revisions)} revisions"
    )


if __name__ == "__main__":
    main()
