"""F17 Hold-or-Sell: long-horizon outlooks and store-or-sell decisions for storable Karnataka crops.

Binding rules: docs/F17_PROTOCOL.md (pre-registered) and DECISIONS D68-D72. Everything here writes to its own
files (data/processed/*storage*, reports/storage/) and never touches the tomato pipeline (D69).
"""

from maaru.config import REPO_ROOT

PROCESSED = REPO_ROOT / "data" / "processed"
REPORTS = REPO_ROOT / "reports" / "storage"
PRICES = PROCESSED / "prices_storage_s3b.parquet"
PANEL = PROCESSED / "panel_storage_weekly.parquet"
INDEX = PROCESSED / "index_storage_weekly.parquet"
DEV_END = "2025-11-30"  # protocol §3: development = target windows ending on or before this date
TEST_START = "2015-01-01"
