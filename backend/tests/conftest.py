"""Test-wide settings: no background network refresh from the API during tests."""

import os

os.environ.setdefault("MAARU_AUTO_REFRESH", "0")
os.environ.setdefault("MAARU_KMV_LIVE", "0")  # no live Krishi Marata Vahini requests from tests (D89)
os.environ["SENTRY_DSN"] = ""  # tests never send events to Sentry
