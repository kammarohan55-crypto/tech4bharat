"""Production entry point: one server for the built PWA (frontend/dist) and the API under /api.

`python -m maaru.cli api serve --prod` runs this. Adds what the dev setup leaves out:
- the API mounted at /api (same paths the Vite dev proxy uses), the PWA at /, SPA fallback to index.html;
- security headers (no sniffing, no framing, strict referrer, a CSP that allows only our origin, OSM tiles
  and blob/data images; camera and microphone only for this origin);
- a per-client rate limit on the endpoints that call paid or rate-limited services (speech, LLM, photo,
  price refresh), so one phone cannot exhaust the Sarvam/Gemini quota or hammer data.gov.in.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from maaru.api.main import app as api
from maaru.api.main import lifespan
from maaru.config import REPO_ROOT

DIST = REPO_ROOT / "frontend" / "dist"
# requests per client IP per minute on costly endpoints (ops setting, not a data number)
LIMITS = {
    "/intake/audio": 6,
    "/intake/text": 20,
    "/speech/tts": 20,
    "/quality/check": 8,
    "/storage/advice": 30,
    "/sell/compare": 30,
    "/prices/refresh": 2,
}
SHARED_LIMITS = {"/offers/intake/text": "/intake/text", "/offers/intake/audio": "/intake/audio"}
_hits: dict[tuple[str, str], deque] = defaultdict(deque)

CSP = (
    "default-src 'self'; "
    "img-src 'self' data: blob: https://tile.openstreetmap.org https://*.tile.openstreetmap.org; "
    "media-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
    "connect-src 'self' https://*.ingest.de.sentry.io; frame-ancestors 'none'; base-uri 'self'"
)

# mounted sub-apps do not run their own lifespan, so the live-price auto-refresh is attached here
app = FastAPI(title="Maaru-Mitra", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path.removeprefix("/api")
    limited_path = SHARED_LIMITS.get(path, path)
    limit = LIMITS.get(limited_path) if request.method == "POST" else None
    if limit:
        key = (request.client.host if request.client else "?", limited_path)
        q, now = _hits[key], time.monotonic()
        while q and now - q[0] > 60:
            q.popleft()
        if not q:
            _hits.pop(key, None)
            q = _hits[key]
        if len(q) >= limit:
            return JSONResponse({"detail": "too many requests, please wait a minute"}, status_code=429)
        q.append(now)
    resp = await call_next(request)
    resp.headers.update({
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(self), microphone=(self), geolocation=()",
        "Content-Security-Policy": CSP,
    })  # fmt: skip
    return resp


app.mount("/api", api)

if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def spa(path: str):
    """Static files from the build; anything else is the single-page app."""
    if not (DIST / "index.html").exists():
        return JSONResponse({"detail": "frontend not built: run `npm --prefix frontend run build`"}, 503)
    f = (DIST / path).resolve()
    if path and f.is_file() and DIST.resolve() in f.parents:
        # Windows does not always register the WebP MIME type.
        return FileResponse(f, media_type="image/webp" if f.suffix.lower() == ".webp" else None)
    return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})
