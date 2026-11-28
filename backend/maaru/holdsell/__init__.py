"""F17 Hold-or-Sell: long-horizon outlooks and store-or-sell decisions for storable Karnataka crops.

Binding rules: docs/F17_PROTOCOL.md (pre-registered) and DECISIONS D68-D79. Everything here writes to its own
files (data/processed/*storage*, reports/storage/) and never touches the tomato pipeline (D69).

Protocol v3 (27 Nov 2026) is active: the index is built from Krishi Marata Vahini (index_v3.py). The v1/v2 S3b
index and its runs are kept for the record (INDEX_V2, reports/storage/ledger.csv).
"""

import os
from pathlib import Path

from maaru.config import REPO_ROOT

PROTOCOL = "v3"
PROCESSED = REPO_ROOT / "data" / "processed"
REPORTS = REPO_ROOT / "reports" / "storage"
PRICES = PROCESSED / "prices_storage_s3b.parquet"
# A weekly worker rebuilds these four changing products in its own snapshot.
# The original development inputs stay available for exact protocol replays.
WEEKLY_DATA = Path(os.environ.get("MAARU_F17_DATA_DIR", PROCESSED))
KMV = WEEKLY_DATA / "kmv_storage.parquet"
PANEL = WEEKLY_DATA / "panel_storage_weekly_v3.parquet"
INDEX = WEEKLY_DATA / "index_storage_weekly_v3.parquet"
PANEL_V2 = PROCESSED / "panel_storage_weekly.parquet"
INDEX_V2 = PROCESSED / "index_storage_weekly.parquet"
DEV_END = "2025-11-30"  # protocol §3: development = target windows ending on or before this date
TEST_START = "2015-01-01"
