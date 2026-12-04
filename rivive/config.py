"""
Rivive configuration.

Every endpoint, model name, voice and key comes from the environment (.env).
Nothing service-specific is hard-coded here: if a required value is missing the
worker refuses to start and names the variable, rather than silently falling
back to a default that would make the demo behave differently from what the
.env says.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


class MissingConfig(RuntimeError):
    pass


def _get(key: str, *, required: bool = True) -> str:
    value = (os.getenv(key) or "").strip().strip('"').strip("'")
    if required and not value:
        raise MissingConfig(f"{key} is not set. Add it to .env (see .env.example).")
    return value


def _flag(key: str) -> bool:
    return _get(key, required=False).lower() in ("1", "true", "on", "yes")


@dataclass(frozen=True)
class Settings:
    # LiveKit
    livekit_url: str
    livekit_api_key: str
    livekit_api_secret: str
    agent_name: str

    # LLM (any OpenAI-compatible endpoint)
    llm_base_url: str
    llm_model: str
    llm_api_key: str

    # ElevenLabs speech
    elevenlabs_api_key: str
    stt_model: str
    stt_language: str
    stt_silence_secs: float
    stt_keyterms: tuple[str, ...]
    tts_model: str
    tts_voice_id: str

    # Branding of the simulated providers
    telco_name: str
    disco_name: str
    bank_name: str

    # Which scenario the demo caller is attached to
    demo_issue_id: str

    noise_cancellation: bool


def load() -> Settings:
    return Settings(
        livekit_url=_get("LIVEKIT_URL"),
        livekit_api_key=_get("LIVEKIT_API_KEY"),
        livekit_api_secret=_get("LIVEKIT_API_SECRET"),
        agent_name=_get("AGENT_NAME"),
        llm_base_url=_get("LLM_ENDPOINT"),
        llm_model=_get("LLM_MODEL"),
        llm_api_key=_get("LLM_API_KEY"),
        elevenlabs_api_key=_get("ELEVENLABS_API_KEY"),
        stt_model=_get("ELEVENLABS_STT_MODEL"),
        stt_language=_get("ELEVENLABS_STT_LANGUAGE", required=False),
        stt_silence_secs=float(_get("ELEVENLABS_STT_SILENCE_SECS")),
        stt_keyterms=tuple(
            t.strip() for t in _get("ELEVENLABS_STT_KEYTERMS", required=False).split(",") if t.strip()
        ),
        tts_model=_get("ELEVENLABS_TTS_MODEL"),
        tts_voice_id=_get("ELEVENLABS_VOICE_ID"),
        telco_name=_get("RIVIVE_TELCO_NAME"),
        disco_name=_get("RIVIVE_DISCO_NAME"),
        bank_name=_get("RIVIVE_BANK_NAME"),
        demo_issue_id=_get("RIVIVE_DEMO_ISSUE"),
        noise_cancellation=_flag("RIVIVE_NOISE_CANCELLATION"),
    )
