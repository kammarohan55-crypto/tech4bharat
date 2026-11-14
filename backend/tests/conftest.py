"""Test-wide settings: no background network refresh from the API during tests."""

import os

os.environ.setdefault("MAARU_AUTO_REFRESH", "0")
os.environ["SENTRY_DSN"] = ""  # tests never send events to Sentry
