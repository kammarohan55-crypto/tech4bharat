"""Sarvam AI Kannada speech: STT (audio -> text) and TTS (text -> WAV). Endpoints/models from config/.env.

Callers must obtain consent first (the API enforces it: /intake/* returns 403 without consent); nothing is stored here.
"""

from __future__ import annotations

import base64

import httpx
import yaml

from maaru.config import REPO_ROOT, settings
from maaru.redact import redact

_SRC = yaml.safe_load((REPO_ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))["sarvam"]


class SpeechError(RuntimeError):
    pass


def _headers() -> dict:
    s = settings()
    if not s.sarvam_api_key:
        raise SpeechError("SARVAM_API_KEY is not set in .env")
    return {
        "api-subscription-key": s.sarvam_api_key.get_secret_value(),
        "User-Agent": s.http_user_agent or "maaru",
    }


def stt(
    audio: bytes, filename: str = "audio.wav", mime: str = "audio/wav", language_code: str | None = None
) -> dict:
    s = settings()
    data = {"model": s.sarvam_stt_model, "language_code": language_code or _SRC["language_code"]}
    try:
        r = httpx.post(
            _SRC["stt_url"],
            headers=_headers(),
            data=data,
            files={"file": (filename, audio, mime)},
            timeout=60,
        )
    except httpx.HTTPError as exc:
        raise SpeechError(f"STT request failed: {type(exc).__name__}") from None
    if r.status_code >= 400:
        raise SpeechError(
            f"STT HTTP {r.status_code}: {redact(r.text, [s.sarvam_api_key.get_secret_value()])[:200]}"
        )
    body = r.json()
    return {"transcript": body.get("transcript", ""), "language_code": body.get("language_code")}


def tts(text: str, language_code: str | None = None) -> bytes:
    s = settings()
    payload = {"text": text, "target_language_code": language_code or _SRC["language_code"], "model": s.sarvam_tts_model,
               "speaker": s.sarvam_tts_speaker}  # fmt: skip
    try:
        r = httpx.post(_SRC["tts_url"], headers=_headers(), json=payload, timeout=60)
    except httpx.HTTPError as exc:
        raise SpeechError(f"TTS request failed: {type(exc).__name__}") from None
    if r.status_code >= 400:
        raise SpeechError(
            f"TTS HTTP {r.status_code}: {redact(r.text, [s.sarvam_api_key.get_secret_value()])[:200]}"
        )
    audios = r.json().get("audios") or []
    if not audios:
        raise SpeechError("TTS returned no audio")
    return base64.b64decode(audios[0])
