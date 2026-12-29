from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from uuid import UUID

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: SecretStr = SecretStr("")
    supabase_url: str = ""
    sarvam_api_key: SecretStr = SecretStr("")
    sarvam_base_url: str = "https://api.sarvam.ai"
    allowed_origins: str = "http://localhost:3000"

    # Verified on 2026-12-25; see docs/audit.md. Bulbul v4 Flash and Saaras v4 are current.
    chat_model: str = "sarvam-105b-conversations"
    stt_model: str = "saaras:v4"
    tts_model: str = "bulbul:v4-flash"
    embedding_model: str = "embeddinggemma-2"

    max_upload_bytes: int = 4 * 1024 * 1024  # Vercel Functions reject larger request bodies.
    max_audio_bytes: int = 3 * 1024 * 1024
    # Each reader's paid calls in 24 hours. It protects the shared Sarvam credit.
    daily_call_limit: int = 400
    minute_call_limit: int = 30
    # A visitor without an account. A new guest is free to make, so all guests share a limit too.
    guest_daily_call_limit: int = 30
    guest_daily_spend_limit_inr: float = 40
    # All readers together, in 24 hours.
    daily_spend_limit_inr: float = 200
    # A part of that sum that only one demo account can use. Off while there is no account.
    demo_reader_id: UUID | None = None
    demo_reserve_inr: float = Field(default=0, ge=0)
    # Off: nothing new is remembered, and answers do not use memories. The Memory page still works.
    memory_enabled: bool = True
    # Experimental. Enable only after applying the source vector migration.
    memory_source_index_enabled: bool = False
    # After the words of a session are read, paid calls compare the memories of earlier sessions and
    # of other books. They only write suggestions, and never change a memory.
    memory_review_enabled: bool = True
    # A separate model question before a run closes a memory: does the new statement really replace
    # it? Off until a live measurement shows that it refuses no true change. The rules in code hold
    # in both cases.
    memory_relation_check_enabled: bool = False

    app_url: str = "https://mitro-reads.vercel.app"
    # Work without a signed-in reader. Each part stays off while its secret is empty.
    cron_secret: SecretStr = SecretStr("")
    telegram_bot_token: SecretStr = SecretStr("")
    telegram_webhook_secret: SecretStr = SecretStr("")
    telegram_bot_name: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
