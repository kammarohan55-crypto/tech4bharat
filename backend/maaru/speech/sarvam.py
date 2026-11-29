"""Sarvam AI Kannada speech: STT (audio -> text) and TTS (text -> WAV). Endpoints/models from config/.env.

Callers must obtain consent first (the API enforces it: /intake/* returns 403 without consent); nothing is stored here.
"""

from __future__ import annotations

import base64

import yaml

from maaru.config import REPO_ROOT, settings
from maaru.provider_keys import provider_post

_SRC = yaml.safe_load((REPO_ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))["sarvam"]


class SpeechError(RuntimeError):
    pass


def stt(
    audio: bytes, filename: str = "audio.wav", mime: str = "audio/wav", language_code: str | None = None
) -> dict:
    s = settings()
    data = {"model": s.sarvam_stt_model, "language_code": language_code or _SRC["language_code"]}
    r = provider_post(
        s,
        "sarvam",
        "stt",
        _SRC["stt_url"],
        SpeechError,
        data=data,
        files={"file": (filename, audio, mime)},
        timeout=60,
    )
    try:
        body = r.json()
        if not isinstance(body["transcript"], str):
            raise ValueError
        return {"transcript": body["transcript"], "language_code": body.get("language_code")}
    except (ValueError, TypeError, KeyError):
        raise SpeechError("STT returned no transcript") from None


def tts(text: str, language_code: str | None = None) -> bytes:
    s = settings()
    payload = {"text": text, "target_language_code": language_code or _SRC["language_code"], "model": s.sarvam_tts_model,
               "speaker": s.sarvam_tts_speaker}  # fmt: skip
    r = provider_post(s, "sarvam", "tts", _SRC["tts_url"], SpeechError, json=payload, timeout=60)
    try:
        audio = base64.b64decode(r.json()["audios"][0], validate=True)
        if not audio:
            raise ValueError
        return audio
    except (ValueError, TypeError, KeyError, IndexError):
        raise SpeechError("TTS returned no usable audio") from None
