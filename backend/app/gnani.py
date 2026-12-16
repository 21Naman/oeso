"""Thin clients for Gnani's speech APIs and its OpenAI-compatible Evon LLM.

Endpoints and field names follow https://docs.gnani.ai (STT REST v3, TTS REST, chat completions).
Every call degrades gracefully: with no key the app still runs on rule-based fallbacks.
"""
import json
import os
import time

import httpx

from . import config

_client = httpx.Client(timeout=httpx.Timeout(25.0, connect=6.0))


def _post(url, **kw):
    """Free plan allows 1 request/second per key; a 429 (RATE_LIMITED) has no Retry-After, so back off once and retry."""
    r = _client.post(url, **kw)
    if r.status_code == 429:
        time.sleep(1.2)
        r = _client.post(url, **kw)
    return r


# Circuit breaker for the LLM: after N consecutive failures chat() fails fast until a cooldown passes, and the
# callers in agents.py (which already catch any exception) use their rules/retrieval fallbacks.
LLM_TIMEOUT = httpx.Timeout(float(os.getenv("LLM_TIMEOUT_S", "12")), connect=5.0)
BREAKER_FAILS = int(os.getenv("LLM_BREAKER_FAILS", "3"))
BREAKER_COOLDOWN = float(os.getenv("LLM_BREAKER_COOLDOWN_S", "30"))
breaker = {"fails": 0, "opened_at": None}
stats = {"llm_fallbacks": 0}


class CircuitOpen(RuntimeError):
    pass


def breaker_reset():
    breaker.update(fails=0, opened_at=None)


def speech_enabled():
    return bool(config.GNANI_API_KEY)


def llm_enabled():
    return bool(config.LLM_KEY)


def stt(audio: bytes, filename="speech.wav", content_type="audio/wav"):
    """Prisma v3.0 with automatic language detection. Clips must be <= 30 s."""
    t0 = time.time()
    r = _post(
        f"{config.GNANI_BASE}/stt/v3",
        headers={"X-API-Key-ID": config.GNANI_API_KEY},
        files={"audio_file": (filename, audio, content_type)},
        data={"model": "prisma-v3.0", "language_code": "indic-auto", "format": "transcribe"},
    )
    r.raise_for_status()
    body = r.json()
    return {"transcript": (body.get("transcript") or "").strip(),
            "language": (body.get("detected_language_code") or "").split("-")[0] or None,
            "ms": round((time.time() - t0) * 1000)}


def tts(text: str, lang="kn"):
    """Timbre v3.0. Tries a small MP3 first, then falls back to the documented WAV example config."""
    code = config.LANG_CODES.get(lang, "en-IN")
    base = {"text": text[:2000], "voice": config.GNANI_VOICE, "model": "timbre-v3.0", "language": code}
    headers = {"X-API-Key-ID": config.GNANI_API_KEY, "Content-Type": "application/json"}
    for cfg, mime in (({"container": "mp3", "sample_rate": 24000, "bitrate": "64k"}, "audio/mpeg"),
                      ({"sample_rate": 48000, "container": "wav"}, "audio/wav")):
        r = _post(f"{config.GNANI_BASE}/api/v1/tts/inference", headers=headers,
                         json={**base, "audio_config": cfg})
        if r.status_code == 200 and r.content:
            return r.content, mime
    raise RuntimeError("TTS failed")


def chat(messages, tools=None, json_mode=False, max_tokens=700, temperature=0.3):
    """OpenAI-compatible chat completion. Thinking is switched off: this is an interactive voice product."""
    if breaker["opened_at"] is not None:
        if time.time() - breaker["opened_at"] < BREAKER_COOLDOWN:
            stats["llm_fallbacks"] += 1
            raise CircuitOpen("LLM circuit open")
        breaker["opened_at"] = None  # cooldown over: let one trial call through (half-open)
    try:
        msg = _chat(messages, tools, json_mode, max_tokens, temperature)
    except Exception:
        stats["llm_fallbacks"] += 1
        breaker["fails"] += 1
        if breaker["fails"] >= BREAKER_FAILS:
            breaker["opened_at"] = time.time()
        raise
    breaker["fails"] = 0
    return msg


def _chat(messages, tools, json_mode, max_tokens, temperature):
    payload = {"model": config.LLM_MODEL, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
    if config.LLM_BASE.startswith(config.GNANI_BASE):
        payload["reasoning_effort"] = "none"
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    r = _post(f"{config.LLM_BASE}/chat/completions",
                     headers={"Authorization": f"Bearer {config.LLM_KEY}", "Content-Type": "application/json"},
                     content=json.dumps(payload), timeout=LLM_TIMEOUT)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]
