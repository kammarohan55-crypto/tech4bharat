"""FastAPI app. P0 ships only `/health`; the rest of SPEC §7 arrives in P6."""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
from collections import Counter
from contextlib import asynccontextmanager, closing
from functools import lru_cache

import yaml
from fastapi import FastAPI, HTTPException, Query
from fastapi import Path as ApiPath
from fastapi.middleware.cors import CORSMiddleware

from maaru import __version__
from maaru.config import REPO_ROOT, AssumptionMissing, AssumptionsError, load_assumptions, load_settings
from maaru.data import live
from maaru.data.manifest import Manifest
from maaru.data.ogd import OgdError
from maaru.offers import OfferIn

log = logging.getLogger("maaru.api")

from maaru.observability import init_sentry  # noqa: E402

init_sentry("api")  # no-op unless SENTRY_DSN is set


def _auto_refresh(stop: threading.Event) -> None:
    """Keep the live price board current: refresh from data.gov.in every `live_prices.auto_refresh_minutes`.

    Runs in a daemon thread; the refresh itself enforces the source's minimum gap and verifies completeness.
    A failed refresh keeps the previous verified board (its date is always shown) and is retried next cycle."""
    from maaru.config import get_assumption

    every = 60 * float(get_assumption("live_prices.auto_refresh_minutes").value)
    while not stop.is_set():
        try:
            ref = live.refresh(log=lambda m: None)
            log.info("live prices refreshed: %s", ref.fetched_at)
        except live.RefreshTooSoon:
            pass
        except Exception as exc:  # network/API trouble must not kill the server; the old board stays dated
            log.warning("live price refresh failed: %s", str(exc)[:200])
        try:  # D89: read today's KMV prices for the main crops ahead of the farmer (cached, polite)
            from maaru.agent.compare import CROPS
            from maaru.data import kmv_live

            kmv_live.warm(list(CROPS))
        except Exception as exc:
            log.warning("KMV warm-up failed: %s", str(exc)[:200])
        stop.wait(every)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    stop = threading.Event()
    if os.environ.get("MAARU_AUTO_REFRESH", "1") != "0":
        threading.Thread(target=_auto_refresh, args=(stop,), daemon=True, name="live-refresh").start()
        if os.environ.get("MAARU_IMD_REFRESH", "1") != "0":
            from maaru.data.imd_refresh import run_daily

            threading.Thread(target=run_daily, args=(stop,), daemon=True, name="imd-refresh").start()
    yield
    stop.set()


app = FastAPI(title="Maaru-Mitra API", version=__version__, lifespan=lifespan)


def _json_safe(x):
    """Validation errors echo the bad input; a non-finite float cannot be written as JSON, which turned a 422 into
    a 500. Such values are returned as text instead."""
    import math

    if isinstance(x, float) and not math.isfinite(x):
        return str(x)
    if isinstance(x, dict):
        return {k: _json_safe(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_json_safe(v) for v in x]
    return x


from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402


@app.exception_handler(RequestValidationError)
async def _validation_error(_request, exc: RequestValidationError) -> JSONResponse:
    from fastapi.encoders import jsonable_encoder

    return JSONResponse(status_code=422, content={"detail": _json_safe(jsonable_encoder(exc.errors()))})
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Mock integrations register themselves here in P6 so /health and the UI can badge them.
MOCK_INTEGRATIONS: list[str] = []


@app.get("/health")
def health() -> dict:
    """System status for the UI. Never returns secret values, only whether they're set."""
    try:
        store = load_assumptions()
        assumptions = {
            "valid": True,
            "entries": len(store.entries),
            "open": len(store.open_entries()),
            "by_status": store.counts_by_status(),
        }
    except AssumptionsError as exc:
        assumptions = {"valid": False, "problems": exc.problems}

    files = Manifest().files()
    return {
        "status": "ok" if assumptions["valid"] else "degraded",
        "version": __version__,
        "assumptions": assumptions,
        "data": {
            "raw_files": len(files),
            "by_source": dict(Counter(f["source_id"] for f in files)),
            "latest_live_refresh": (r.fetched_at if (r := live.last_refresh()) else None),
        },
        "secrets_present": load_settings().secret_presence(),
        "mock_integrations": MOCK_INTEGRATIONS,
    }


# -- live mandi prices (F12) -------------------------------------------------------------


@lru_cache(maxsize=2)
def _live_frame(fetched_at: str):
    """Rows of one refresh (cached per refresh timestamp)."""
    return live.load_refresh(live.last_refresh())


def _current():
    ref = live.last_refresh()
    if ref is None:
        raise HTTPException(404, "No live prices fetched yet. POST /prices/refresh or run `data fetch-live`.")
    df, stats = _live_frame(ref.fetched_at)
    return ref, df, stats


@app.get("/crops")
def crops() -> dict:
    """Advisory crops (config/crops.yaml) with Kannada names."""
    return yaml.safe_load((REPO_ROOT / "config" / "crops.yaml").read_text(encoding="utf-8"))


@app.get("/prices/commodities")
def price_commodities() -> dict:
    ref, df, _ = _current()
    return {"fetched_at": ref.fetched_at, "commodities": live.commodities(df)}


@app.get("/prices/live")
def prices_live(commodity: str = Query(...), district: str | None = None) -> dict:
    ref, df, stats = _current()
    out = live.board(df, commodity, district=district)
    out["fetched_at"] = ref.fetched_at
    out["refresh_complete"] = ref.complete
    out["rows_dropped_as_invalid"] = stats["dropped"]
    out["sources"] = sorted({p["source"] for p in ref.pages})
    out["districts"] = sorted(
        df[df["commodity"].str.lower() == commodity.lower()]["district"].dropna().unique()
    )
    return out


@app.get("/prices/compare")
def prices_compare(commodity: str = Query(..., min_length=2, max_length=80), district: str | None = None) -> dict:
    """data.gov.in and Krishi Marata Vahini side by side, per mandi, each with its own date and source (D89)."""
    from datetime import date

    from maaru.data import kmv_live, markets

    ref, df, stats = _current()
    govt = live.board(df, commodity)
    kmv = kmv_live.rows(commodity)
    today = date.today()
    return {
        "commodity": commodity,
        "rows": markets.side_by_side(govt["rows"], kmv["rows"], district),
        "summary": govt["summary"],
        "kmv_summary": markets.summary(kmv["rows"], today),
        "fetched_at": ref.fetched_at,
        "refresh_complete": ref.complete,
        "rows_dropped_as_invalid": stats["dropped"],
        "districts": sorted(
            df[df["commodity"].str.lower() == commodity.lower()]["district"].dropna().unique()
        ),
        "kmv": {k: kmv[k] for k in ("mapped", "kmv_names", "fetched_at", "error")},
        "sources": {
            "govt": {"en": "data.gov.in (Agmarknet)", "kn": "ಸರ್ಕಾರಿ ದತ್ತಾಂಶ (data.gov.in / ಅಗ್‌ಮಾರ್ಕ್‌ನೆಟ್)",
                     "url": "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi"},
            "kmv": {**kmv_live.SOURCE, "url": kmv_live.report_url()},
        },  # fmt: skip
    }


@app.post("/prices/refresh")
def prices_refresh() -> dict:
    try:
        ref = live.refresh(log=lambda m: None)
    except live.RefreshTooSoon as exc:
        return {"refreshed": False, "reason": str(exc), "fetched_at": live.last_refresh().fetched_at}
    except OgdError as exc:
        raise HTTPException(503, str(exc)) from None
    _live_frame.cache_clear()
    return {"refreshed": True, "fetched_at": ref.fetched_at, "pages": len(ref.pages)}


# -- government schemes directory (F13) ----------------------------------------------------


@app.get("/schemes")
def schemes_directory() -> dict:
    """Official scheme links whose latest link check passed (config/schemes.yaml, reports/schemes/)."""
    from maaru.schemes import directory

    return directory()


# -- agent cases (F7) ------------------------------------------------------------------------

from typing import Literal  # noqa: E402

from pydantic import BaseModel, ConfigDict, model_validator  # noqa: E402
from pydantic import Field as PField  # noqa: E402


class ApiIn(BaseModel):
    """Every request body: numbers must be finite. JSON parsers accept 1e309, NaN and Infinity; a non-finite
    quantity or cost would otherwise flow into the money maths (found by the robustness sweep, 2 Dec 2026)."""

    model_config = ConfigDict(allow_inf_nan=False)

from maaru.integrations.mocks import MOCKS  # noqa: E402

MOCK_INTEGRATIONS.extend(m for m in MOCKS if m not in MOCK_INTEGRATIONS)


UnitIn = Literal["quintal", "kg", "tonne", "bag"]


class StorageCostsIn(ApiIn):
    """Store-or-sell inputs (F17), in the farmer's own units. Bounded: no negative costs, commission < 100%."""

    offer: float | None = PField(None, gt=0)  # today's offer; else the latest index price
    offer_unit: UnitIn = "quintal"
    quantity: float | None = PField(None, gt=0)
    quantity_unit: UnitIn = "quintal"
    bag_kg: float | None = PField(None, gt=0)  # needed when any unit is 'bag'
    cash_need_days: int | None = PField(None, ge=0)
    commission_pct: float | None = PField(None, ge=0, lt=100)
    rent: float | None = PField(None, ge=0)
    rent_unit: UnitIn = "quintal"
    rent_period: Literal["month", "year", "one_time"] = "month"
    rent_months: float | None = PField(None, gt=0)  # months the one-time charge covers
    loss_pct: float | None = PField(None, ge=0, lt=100)
    loss_basis: Literal["per_month", "total"] = "per_month"
    loss_months: float | None = PField(None, gt=0)
    interest_pct: float | None = PField(None, ge=0)
    interest_basis: Literal["per_month", "per_year"] = "per_month"
    store_place: Literal["home", "warehouse"] | None = None  # D82: warehouse -> extra trip and loading
    move_cost: float | None = PField(None, ge=0)  # transport + loading to the store and back, farmer's own
    move_unit: UnitIn = "quintal"


class TransportIn(ApiIn):
    """The farmer's own vehicle charge (D82). Not personal data. per_km needs crates per trip and whether the
    vehicle is paid one way or both ways (no default: we never assume a return trip)."""

    amount: float = PField(gt=0, le=100000)
    basis: Literal["per_crate", "per_quintal", "per_km"]
    crates_per_trip: int | None = PField(None, gt=0, le=10000)
    both_ways: bool | None = None

    @model_validator(mode="after")
    def _per_km_needs_load(self):
        if self.basis == "per_km" and (self.crates_per_trip is None or self.both_ways is None):
            raise ValueError("per_km needs crates_per_trip and both_ways")
        return self


class SellCostsIn(ApiIn):
    """The farmer's own selling costs (D83). Each is optional: not entered -> left out and named in the advice."""

    crate_hire: float | None = PField(None, ge=0, le=1000)  # Rs per crate; 0 = own crates
    hamali: float | None = PField(None, ge=0, le=1000)  # Rs per crate, loading/unloading
    transit_loss_pct: float | None = PField(None, ge=0, le=100)  # % of the sale lost on the way


class CaseIn(ApiIn):
    crop: str
    crates: int | None = None
    transport: TransportIn | None = None
    sell_costs: SellCostsIn | None = None
    intent: Literal["sell", "store"] = "sell"  # "store" -> F17 store-or-sell branch for storable crops
    storage: StorageCostsIn | None = None
    commission_pct: float | None = PField(None, ge=0, le=30)  # the farmer's own %; None -> left out (D83)
    transport_multiplier: float | None = None  # research backtest only; rejected here (D82)
    lang: str = "en"
    # village_name and owes_trader are personal: they arrive only with the consent answer (resume payload)


def _graph_out(cfg) -> dict:
    from maaru.agent.graph import GRAPH

    snap = GRAPH.get_state(cfg)
    pending = [{**i.value, "gate_id": i.id} for t in snap.tasks for i in t.interrupts]
    return {
        "case_id": cfg["configurable"]["thread_id"],
        "waiting_for": pending[0] if pending else None,
        "state": {k: v for k, v in snap.values.items() if k != "village"},
    }


class CompareIn(ApiIn):
    """Where to sell today (D86). Nothing is stored, so no consent gate: the answer is computed and returned."""

    crop: str = PField(min_length=2, max_length=80)  # checked against /sell/crops (config/sell_crops.yaml)
    village_id: str = PField(min_length=1, max_length=80)
    quantity: float = PField(gt=0, le=100000)
    unit: Literal["crates", "bags", "quintal", "kg"]
    kg_per_bag: float | None = PField(None, gt=0, le=200)
    extra_cost: float | None = PField(None, ge=0, le=10_000_000)  # the farmer's own total for this trip


@app.get("/sell/crops")
def sell_crop_list() -> dict:
    from maaru.agent.compare import sell_crops

    return sell_crops()


@app.post("/sell/compare")
def sell_compare(body: CompareIn) -> dict:
    from maaru.agent.compare import compare
    from maaru.geo.route import village_by_id

    v = village_by_id(body.village_id)
    if not v:
        raise HTTPException(404, "unknown village")
    try:
        return compare(body.crop, v, body.quantity, body.unit, body.kg_per_bag, body.extra_cost)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except AssumptionMissing as exc:
        raise HTTPException(503, str(exc)) from None


@app.post("/cases")
def start_case(body: CaseIn) -> dict:
    import uuid

    from maaru.agent.graph import GRAPH

    if body.storage is not None or (
        body.intent == "store"
        and any(v is not None for v in (body.crates, body.commission_pct, body.transport, body.sell_costs))
    ):
        raise HTTPException(422, "Send storage inputs only with the consent answer")
    if body.transport_multiplier is not None:
        # D82: live advice never scales the stale 2015-16 transport bands. Send the farmer's own vehicle cost
        # (`transport`) or leave it out: the advice then says transport is not included.
        raise HTTPException(422, "transport_multiplier is research-only; send transport (your cost) or omit it")
    if body.intent == "sell" and body.crates is None:
        raise HTTPException(422, "Sell cases require crates")
    cfg = {"configurable": {"thread_id": f"case-{uuid.uuid4().hex[:10]}"}}
    GRAPH.invoke({**body.model_dump(), "case_id": cfg["configurable"]["thread_id"]}, cfg)
    return _graph_out(cfg)


@app.post("/cases/{case_id}/resume")
def resume_case(case_id: str, answer: dict) -> dict:
    # Serialize the check-and-resume across server workers. Do not hold the
    # LangGraph checkpoint database open while it writes its own transaction.
    db = REPO_ROOT / "data/interim/case_resume.sqlite"
    with closing(sqlite3.connect(db, timeout=30)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        return _resume_case(case_id, answer)


def _resume_case(case_id: str, answer: dict) -> dict:
    from langgraph.types import Command

    from maaru.agent.graph import GRAPH

    cfg = {"configurable": {"thread_id": case_id}}
    snap = GRAPH.get_state(cfg)
    if not snap.values:
        raise HTTPException(404, "unknown case")
    if snap.values.get("intent") == "store":
        gate = next((i for task in snap.tasks for i in task.interrupts), None)
        if gate is None or ("gate_id" in answer and answer["gate_id"] != gate.id):
            return _graph_out(cfg)  # stale browser retry: return the current step without advancing
        if gate.value["gate"] == "money" and answer.get("gate_id") != gate.id:
            raise HTTPException(422, "Approve the displayed money step using its gate_id")
    if "storage" in answer:
        if (
            snap.next != ("consent",)
            or snap.values.get("intent") != "store"
            or answer.get("consent") is not True
        ):
            raise HTTPException(422, "Storage inputs require the storage consent step")
        from pydantic import ValidationError

        try:
            answer["storage"] = StorageCostsIn.model_validate(answer["storage"]).model_dump()
        except ValidationError:
            raise HTTPException(422, "Check the storage amounts, units and periods") from None
    GRAPH.invoke(Command(resume=answer), cfg)
    return _graph_out(cfg)


# -- map: mandis, villages, route + transport cost (F14) ----------------------------------------

_BUS: list[dict] | None = None


def _bus_stands() -> list[dict]:
    global _BUS
    if _BUS is None:
        from maaru.data.crops import load_crops
        from maaru.geo.route import bus_stands

        _BUS = bus_stands(load_crops()["cluster_districts"])
    return _BUS


@app.get("/map/mandis")
def map_mandis() -> dict:
    import pandas as pd

    mandis = yaml.safe_load((REPO_ROOT / "config" / "mandis.yaml").read_text(encoding="utf-8"))["mandis"]
    cov = pd.read_csv(sorted((REPO_ROOT / "reports" / "data").glob("coverage_*.csv"))[-1])
    ok = set(cov[(cov["commodity"] == "Tomato") & cov["eligible"]]["market"])
    return {
        "mandis": [
            {
                "market": m["market"],
                "lat": m["lat"],
                "lon": m["lon"],
                "eligible_tomato": m["market"] in ok,
                "cross_check": m.get("cross_check"),
            }
            for m in mandis
            if m["lat"]
        ]
    }


@app.get("/map/villages")
def map_villages(q: str = Query(..., min_length=2)) -> dict:
    import difflib

    from maaru.geo.osm import load_places
    from maaru.geo.route import VILLAGES_RAW

    vs, ql, qk = load_places(VILLAGES_RAW), q.strip().lower(), q.strip()
    town = ("town", "city")

    def score(v):
        n = v["name"].lower()
        exact = n == ql or (v["name_kn"] or "") == qk
        return (not exact, not n.startswith(ql), v["kind"] not in town, len(n))

    hits = [v for v in vs if ql in v["name"].lower() or qk in (v["name_kn"] or "")]
    if not hits:  # near-miss spellings (Srinivasapura -> Srinivaspur): suggest, never auto-pick
        close = set(difflib.get_close_matches(ql, [v["name"].lower() for v in vs], n=6, cutoff=0.75))
        hits = [v for v in vs if v["name"].lower() in close]
    return {"villages": sorted(hits, key=score)[:10]}


@app.get("/map/route")
def map_route(village_id: str, mandi: str, crates: int = Query(50, ge=1, le=2000)) -> dict:
    from maaru.geo.route import route_view

    try:
        return route_view(village_id, mandi, crates, _bus_stands())
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from None


# -- evidence page (F9): reads ONLY from reports/ ----------------------------------------------


@app.get("/evidence/summary")
def evidence_summary() -> dict:
    import json as _json
    from pathlib import Path

    rep = REPO_ROOT / "reports"

    def latest(pointer: Path) -> Path | None:
        return pointer.parent / pointer.read_text().strip() if pointer.exists() else None

    def load(p: Path | None) -> dict | None:
        return _json.loads(p.read_text(encoding="utf-8")) if p and p.exists() else None

    mm_dir, fc_dir = latest(rep / "backtest" / "LATEST_MM"), latest(rep / "forecast" / "LATEST")
    mm = load(mm_dir / "metrics.json") if mm_dir else None
    fc = load(fc_dir / "metrics.json") if fc_dir else None
    glut_runs = sorted((rep / "forecast").glob("*_tomato_glut"))
    glut = load(glut_runs[-1] / "metrics.json") if glut_runs else None
    val = sorted((rep / "data").glob("validation_*.json"))
    v = load(val[-1]) if val else {}
    head = [
        s
        for s in (mm or {}).get("scenarios", [])
        if s.get("commission_pct") in (5, "5", "5.0") and s.get("risk_tolerance") in (0, "0", "0.0")
    ]
    return {
        "status": "DRAFT (built from uncommitted code)"
        if v.get("provenance", {}).get("git_dirty")
        else "citable",
        "headline": {"run": (mm or {}).get("run_id"), "period": (mm or {}).get("period"), "scenarios": head},
        "forecast": {
            "run": (fc or {}).get("run_id"),
            "metrics": (fc or {}).get("metrics"),
            "shuffle_collapses": ((fc or {}).get("shuffle_test") or {}).get("collapses_to_baseline"),
        },
        "glut": glut,
        "data": {
            "clean_price_rows": v.get("clean_rows"),
            "date_range": [v.get("date_min"), v.get("date_max")],
        },
        "lockbox": "Dec 2025 – May 2026, not opened",
        "limitations": [
            "modal prices, not prices received",
            "before hamali and transit loss",
            "2015-16 transport rates x multiplier",
            "commission assumed equal at all mandis",
            "tomato only for rupee results",
            "1-day forecast is not better than persistence",
            "glut warning calibrated but no sharper than the base rate (levels only, not shown to farmers yet)",
        ],
    }


# -- voice intake (F8): Sarvam STT -> Gemini slots -> template read-back -> Sarvam TTS ------------

from fastapi import File, Form, UploadFile  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402


class TextIn(ApiIn):
    text: str = PField(max_length=2000)  # a spoken or typed request, or a readback line; caps the LLM/TTS cost
    lang: Literal["kn", "en"] = "kn"
    consent: bool = False  # must be true: text goes to the LLM provider


def _intake(text: str, lang: str) -> dict:
    from maaru.llm.slots import SlotError, extract, readback

    try:
        s = extract(text)
    except SlotError as exc:
        raise HTTPException(503, str(exc)) from None
    return {"text": text, "slots": s.model_dump(), "readback": readback(s, lang)}


def _require_consent(given: bool, channel: str) -> None:
    """Golden rule 7: nothing personal leaves the device before consent; the consent itself is audited (no PII)."""
    from maaru.agent.graph import audit

    if not given:
        raise HTTPException(
            403, "consent required before your voice, text or photo is sent to an outside AI service"
        )
    audit("intake", "intake", f"{channel}_consent")


@app.post("/intake/text")
def intake_text(body: TextIn) -> dict:
    _require_consent(body.consent, "text")
    return _intake(body.text, body.lang)


@app.post("/intake/audio")
async def intake_audio(
    file: UploadFile = File(...), lang: str = Form("kn"), consent: bool = Form(False)
) -> dict:
    from maaru.speech.sarvam import SpeechError, stt

    _require_consent(consent, "voice")
    audio = await file.read()
    if len(audio) > 5_000_000:
        raise HTTPException(413, "audio too large (keep it under 30 seconds)")
    try:
        heard = await run_in_threadpool(
            stt, audio, file.filename or "audio.wav", file.content_type or "audio/wav"
        )
    except SpeechError as exc:
        raise HTTPException(503, str(exc)) from None
    intake = await run_in_threadpool(_intake, heard["transcript"], lang)
    return {"transcript": heard["transcript"], **intake}


@app.post("/speech/tts")
def speech_tts(body: TextIn) -> dict:
    import base64

    from maaru.speech.sarvam import SpeechError, tts

    _require_consent(body.consent, "readback")
    try:
        wav = tts(body.text[:500], "kn-IN" if body.lang == "kn" else "en-IN")
    except SpeechError as exc:
        raise HTTPException(503, str(exc)) from None
    return {"audio_wav_b64": base64.b64encode(wav).decode()}


MAX_PHOTO_BYTES = 8 * 1024 * 1024


@app.post("/quality/check")
async def quality_check(
    file: UploadFile = File(...), consent: bool = Form(False), village_id: str | None = Form(None)
) -> dict:
    """One photo check for every crop (D84, maaru.quality.check). With consent the prebuilt vision model
    (Gemini) reads the visible condition of any produce and names what it saw; code turns that into advice.
    Tomato also gets the on-server colour stage and days until fully red. Without consent the photo never
    leaves the server and only the tomato check runs. The photo is decoded in memory and never stored."""
    from maaru.quality import check, ripeness, vision

    body = await file.read(MAX_PHOTO_BYTES + 1)
    if len(body) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "photo larger than 8 MB")
    try:
        bgr = ripeness.decode(body, max_side=1024)
    except ValueError as exc:
        raise HTTPException(400, "not an image") from exc
    out: dict = {"consent": consent, "inspection": None, "advice": None, "ai_error": None, "produce": None}
    if consent:
        try:
            ins = await run_in_threadpool(vision.inspect, bgr)
        except vision.VisionError as exc:
            import logging

            logging.getLogger("maaru.quality").warning("photo check unavailable: %s", str(exc)[:200])
            out["ai_error"] = "unavailable"  # never guess: the farmer can retry later
        else:
            seen = ins.model_dump()
            seen["evidence_en"] = check.clean_evidence(ins.evidence_en)
            seen["evidence_kn"] = check.clean_evidence(ins.evidence_kn)
            out["inspection"], out["advice"] = seen, vision.advice(ins)
            out["produce"] = ins.produce if ins.is_produce and ins.photo_ok else None
    run_tomato = (not consent) or out["produce"] == "tomato"
    out["tomato"] = await _tomato_ripening(bgr, village_id) if run_tomato else None
    out["keeping"] = check.keeping(out["produce"])
    out["reliability"] = check.reliability(out["produce"] or ("tomato" if not consent else None))
    return out


async def _tomato_ripening(bgr, village_id: str | None) -> dict:
    """F15: validated MobileNetV2 band + USDA colour stage, and days until fully red at the village's forecast
    temperature (measured table, Sun et al. 2022). Never guesses a temperature."""
    from maaru.quality import ripeness, shelf

    out = {"crop": "Tomato", **(await run_in_threadpool(ripeness.assess, bgr))}
    if out.get("stage") is None:
        return out
    if not village_id:
        out["days_to_red"] = None
        out["days_note"] = "choose your village to use its temperature forecast"
        return out
    from maaru.geo.route import village_by_id

    v = village_by_id(village_id)
    if not v:
        raise HTTPException(404, "unknown village")
    try:
        temp = await run_in_threadpool(shelf.forecast_mean_temp, v["lat"], v["lon"])
    except Exception as exc:  # weather service down: say so, never guess a temperature
        out["days_to_red"] = None
        out["days_note"] = f"temperature forecast unavailable ({type(exc).__name__})"
        return out
    out["temperature"] = temp
    out["days_to_red"] = shelf.days_to_red(out["stage"], temp["mean_c"])
    # sell_today when the fastest measured cultivar is fully red within a day (conservative; tomato held max a day)
    out["hold"] = "sell_today" if out["days_to_red"]["low"] < 1 else "can_wait"
    out["say"] = _photo_sentences(out)
    return out


def _num(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:.1f}"


def _photo_sentences(o: dict) -> dict:
    """Template sentences for read-aloud (Sarvam TTS) and sharing; numbers copied from the result."""
    d, stage = o["days_to_red"], o["stage"].replace("_", " ")
    lo, hi, temp = _num(d["low"]), _num(d["high"]), _num(d["temp_c"])
    kn = (
        f"ನಿಮ್ಮ ಟೊಮೆಟೊ {o['stage_kn']} ಹಂತದಲ್ಲಿದೆ. ಸುಮಾರು {temp} ಡಿಗ್ರಿ ತಾಪಮಾನದಲ್ಲಿ {lo} ರಿಂದ {hi} "
        "ದಿನಗಳಲ್ಲಿ ಪೂರ್ಣ ಕೆಂಪಾಗುತ್ತದೆ. "
        + ("ಇಂದೇ ಮಾರಾಟ ಮಾಡಿ." if o["hold"] == "sell_today" else "ಇನ್ನೂ ಕೆಲವು ದಿನ ಉಳಿಯುತ್ತದೆ; ಯಾವ ದಿನ ಮಾರಬೇಕು ಎಂದು ನೀವು ಆರಿಸಬಹುದು.")
    )
    en = (
        f"Your tomatoes are at the {stage} stage. At about {temp} degrees they turn fully red in {lo} to {hi} "
        "days. "
        + ("Sell today." if o["hold"] == "sell_today" else "It keeps a few more days; you can choose the day you sell.")
    )
    return {"kn": kn, "en": en}


# ---- F17 Hold-or-Sell (store vs sell) --------------------------------------------------------------
# Reads the published weekly release (reports/storage/LATEST_RELEASE); a web request never fits a model.
# Money maths is maaru.holdsell.decide (deterministic). Unknown storage costs are never filled in: the
# answer then carries the break-even rent instead (D72).


def _storage_release() -> dict:
    from maaru.holdsell.advice import NoRelease, release

    try:
        return release()
    except NoRelease as exc:
        raise HTTPException(503, str(exc)) from None


@app.get("/storage/crops")
def storage_crops_list() -> dict:
    from maaru.data.crops import storage_crops

    rel = None
    try:
        rel = _storage_release()
    except HTTPException:
        pass
    have = (rel or {}).get("crops", {})
    from maaru.holdsell.advice import live_controls

    controls = live_controls()
    return {
        "release": (rel or {}).get("issued_at"),
        "crops": [
            {
                "key": c["key"],
                "kn": c["kn"],
                "tier": c["tier"],
                "available": c["key"] in have,
                "stale_since": (rel or {}).get("stale", {}).get(c["key"]),
                "slices": {
                    h: "research" if controls.get(f"{c['key']}/{h}", {}).get("disabled") else state
                    for h, state in have.get(c["key"], {}).get("slices", {}).items()
                },
            }
            for c in storage_crops()
            if c.get("advise")
        ],
    }


@app.get("/costs/known")
def costs_known(flow: Literal["sell", "store"], crop: str | None = None) -> dict:
    """What is officially known about each cost the farmer can enter, with source and date (D83)."""
    from maaru.costs.known import known_costs

    return known_costs(flow, crop)


@app.get("/contacts")
def phone_contacts() -> dict:
    """Official phone numbers: helplines and mandi offices, each with its source page and checked date (D83)."""
    from maaru.contacts import contacts

    return contacts()


@app.get("/storage/contacts")
def storage_contacts() -> dict:
    from maaru.holdsell.public_context import directory

    return directory()["contacts"]


@app.get("/storage/market")
def storage_market(
    crop: str, market: str | None = None, variety: str | None = None, release: str | None = None
) -> dict:
    from maaru.holdsell import market as markets
    from maaru.holdsell.advice import NoRelease

    try:
        current = markets.latest_id()
        if release and current != release:
            raise HTTPException(409, "The weekly release has changed")
        if market is None and variety is None:
            return markets.market_options(current, crop)
        if variety and market is None:
            return markets.variety_result(current, crop, variety)
        if market and variety:
            return markets.market_result(current, crop, market, variety)
        raise HTTPException(422, "Provide the exact market and variety")
    except (NoRelease, FileNotFoundError) as exc:
        raise HTTPException(404, "Market evidence is unavailable for this selection") from exc


@app.get("/storage/tariffs")
def storage_tariffs(crop: str, bag_kg: float = Query(gt=0, allow_inf_nan=False)) -> list[dict]:
    from maaru.costs.cwc import market_date, warehouse_rates

    try:
        return warehouse_rates(crop, bag_kg, market_date())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@app.get("/storage/outlook")
def storage_outlook(crop: str = Query(..., min_length=2)) -> dict:
    from maaru.holdsell.advice import NoRelease, outlook

    _storage_release()  # 503 when nothing is published
    try:
        return outlook(crop)
    except NoRelease as exc:
        raise HTTPException(404, str(exc)) from None


class StorageAdviceIn(StorageCostsIn):
    """Farmer-entered values in the units they use (quintal / kg / tonne / bag) and periods they quote."""

    crop: str = PField(min_length=2, max_length=40)


@app.post("/storage/advice")
def storage_advice(body: StorageAdviceIn) -> dict:
    from maaru.holdsell.advice import advise

    out = storage_outlook(body.crop)
    try:
        return advise(out, **body.model_dump(exclude={"crop"}))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@app.get("/storage/plain")
def storage_plain(crop: str = Query(..., min_length=2, max_length=40), lang: Literal["kn", "en"] = "kn") -> dict:
    """Will the price go up? A headline and three points built by code from the weekly release (D88)."""
    from maaru.holdsell.plain import money_options, plain_outlook

    return {**plain_outlook(storage_outlook(crop), lang), "money": money_options()}


class PlanIn(ApiIn):
    """The four simple Store questions (D88). Rates are never typed: the money choice picks a sourced rate."""

    crop: str = PField(min_length=2, max_length=40)
    quantity: float = PField(gt=0, le=100_000, allow_inf_nan=False)
    unit: Literal["quintal", "kg", "bag"] = "quintal"
    bag_kg: float | None = PField(default=None, gt=0, le=200, allow_inf_nan=False)
    place: Literal["home", "cwc", "private"]
    warehouse: str | None = PField(default=None, max_length=60)
    rent: float | None = PField(default=None, ge=0, le=100_000, allow_inf_nan=False)
    rent_unit: Literal["quintal", "bag"] = "quintal"
    trip: float | None = PField(default=None, ge=0, le=10_000_000, allow_inf_nan=False)
    money: Literal["own", "kcc_on_time", "kcc", "nwr"]
    cash: Literal["month", "three", "six"]
    loss_pct: float | None = PField(default=None, ge=0, lt=100, allow_inf_nan=False)
    offer: float | None = PField(default=None, gt=0, le=1_000_000, allow_inf_nan=False)


@app.post("/storage/plan")
def storage_plan(body: PlanIn) -> dict:
    """Is storing worth it for me? Sell-now money vs storing, after rent and interest (D88)."""
    from maaru.holdsell.plain import simple_plan

    out = storage_outlook(body.crop)
    try:
        return simple_plan(out, body.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


# -- Farmer home: today's brief and offer comparison ----------------------------------------


def _completed_price_board():
    try:
        ref = live.last_refresh()
        # Load the exact refresh inspected here. The live pointer may move while the request is running.
        return ref, live.load_refresh(ref)[0] if ref and ref.complete else None
    except (OSError, ValueError) as exc:
        log.warning("Price board unavailable for farmer tools (%s)", type(exc).__name__)
        return None, None


@app.get("/farm-brief")
def farm_brief(
    crop: str | None = Query(None, min_length=2, max_length=80),
    district: str | None = Query(None, min_length=2, max_length=80),
    village_id: str | None = Query(None, min_length=1, max_length=80),
    market: str | None = Query(None, min_length=2, max_length=100),
) -> dict:
    from maaru.agent.compare import allowed_crops
    from maaru.farm_brief import build_brief
    from maaru.geo.route import village_by_id

    if crop is not None and crop not in allowed_crops():
        raise HTTPException(422, "Choose a crop from the crop list")
    village = village_by_id(village_id) if village_id else None
    if village_id and not village:
        raise HTTPException(404, "Unknown village")
    ref, frame = _completed_price_board()
    return build_brief(
        frame, crop, market=market, district=district, village=village,
        fetched_at=ref.fetched_at if ref else None, refresh_complete=ref.complete if ref else None,
    )


@app.get("/farm-brief/imd/{lang}/{digest}")
def imd_edition(lang: Literal["en", "kn"], digest: str = ApiPath(pattern=r"^[0-9a-f]{64}$")):
    from fastapi.responses import FileResponse

    from maaru.data.imd_refresh import edition_path

    edition = edition_path(lang, digest)
    if edition is None:
        raise HTTPException(404, "This IMD edition is unavailable")
    return FileResponse(
        edition,
        media_type="application/pdf",
        filename=f"IMD-Karnataka-{lang}.pdf",
        content_disposition_type="inline",
        headers={"Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"},
    )


@app.get("/offers/markets")
def offer_markets(
    crop: str = Query(..., min_length=2, max_length=80),
    district: str | None = Query(None, min_length=2, max_length=80),
) -> dict:
    from maaru.offers import market_day, market_references

    _, frame = _completed_price_board()
    try:
        return market_references(frame, crop, district, market_day())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@app.post("/offers/check")
def offer_check(body: OfferIn) -> dict:
    from maaru.offers import compare_offer

    report = None
    if body.reference_id:
        rows = offer_markets(body.crop, body.district)["rows"]
        report = next((row for row in rows if row["id"] == body.reference_id), None)
        if report is None:
            raise HTTPException(409, "Refresh the mandi prices and select a report again")
    try:
        return compare_offer(body, report)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


def _extract_offer(text: str) -> dict:
    from maaru.llm.offer_slots import extract
    from maaru.llm.slots import SlotError

    if not text.strip():
        raise HTTPException(422, "An offer is required")
    try:
        return {"slots": extract(text).model_dump()}
    except SlotError as exc:
        raise HTTPException(503, str(exc)) from None


@app.post("/offers/intake/text")
def offer_text(body: TextIn) -> dict:
    _require_consent(body.consent, "offer_text")
    return _extract_offer(body.text)


@app.post("/offers/intake/audio")
async def offer_audio(
    file: UploadFile = File(...), lang: Literal["kn", "en"] = Form("kn"), consent: bool = Form(False)
) -> dict:
    from maaru.speech.sarvam import SpeechError, stt

    _require_consent(consent, "offer_voice")
    audio = await file.read(5_000_001)
    if len(audio) > 5_000_000:
        raise HTTPException(413, "Audio too large (keep it under 30 seconds)")
    try:
        heard = await run_in_threadpool(
            stt, audio, file.filename or "offer.wav", file.content_type or "audio/wav",
            "kn-IN" if lang == "kn" else "en-IN",
        )
    except SpeechError as exc:
        raise HTTPException(503, str(exc)) from None
    return {"transcript": heard["transcript"], **await run_in_threadpool(_extract_offer, heard["transcript"])}
