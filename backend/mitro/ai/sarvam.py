"""The only module that talks to Sarvam. It records every attempt, also the failed ones."""

from __future__ import annotations

import asyncio
import base64
import binascii
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import UUID, uuid4

import httpx

from mitro.config import Settings
from mitro.db import Connection

Service = Literal["chat", "stt", "tts", "translate", "embedding"]

BCP47 = {"en": "en-IN", "kn": "kn-IN", "hi": "hi-IN"}
VOICE = {"en": "chandrika_en_stories", "kn": "chaitra_kn_narration", "hi": "ishita_hi_edtech"}
MAX_ATTEMPTS = 2
_RETRY_STATUS = frozenset((408, 429, 500, 502, 503, 504))

# INR, pay-as-you-go, without GST. Source: docs.sarvam.ai/api/pricing on 2026-12-25.
CHAT_INPUT_PER_TOKEN = 10 / 1_000_000
CHAT_CACHED_PER_TOKEN = 0.25 / 1_000_000
CHAT_OUTPUT_PER_TOKEN = 25 / 1_000_000
EMBEDDING_PER_TOKEN = 2 / 1_000_000
STT_PER_SECOND = 0.49 / 60
TTS_PER_CHARACTER = 2 / 1000
TRANSLATE_PER_CHARACTER = 2 / 1000


# The longest wait for the next part of a speech. The browser stops the full request at 90 s.
STREAM_SECONDS = 8.0


class SarvamError(Exception):
    """Sarvam did not give a usable result. `code` is safe to log and to show."""

    def __init__(self, service: Service, code: str) -> None:
        super().__init__(f"{service}: {code}")
        self.service = service
        self.code = code


@dataclass(slots=True)
class CallLog:
    """Collects the model calls of one request. `save` writes them in one statement."""

    request_id: UUID = field(default_factory=uuid4)
    rows: list[dict[str, Any]] = field(default_factory=list)

    def add(self, **row: Any) -> dict[str, Any]:
        self.rows.append(row)
        return row

    @property
    def cost_inr(self) -> float:
        return sum(row.get("cost_inr", 0.0) for row in self.rows)

    async def save(self, conn: Connection, reader_id: UUID) -> None:
        for row in self.rows:
            values = {"reader_id": reader_id, "request_id": self.request_id, **row}
            columns = ", ".join(values)
            marks = ", ".join(["%s"] * len(values))
            await conn.execute(
                f"insert into model_calls ({columns}) values ({marks})", list(values.values())
            )
        self.rows.clear()


@dataclass(frozen=True, slots=True)
class Transcript:
    text: str
    language: str | None
    probability: float | None


class SarvamClient:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self.http = http or httpx.AsyncClient(
            base_url=settings.sarvam_base_url,
            timeout=httpx.Timeout(30, connect=5),
            headers={"api-subscription-key": settings.sarvam_api_key.get_secret_value()},
        )

    async def close(self) -> None:
        await self.http.aclose()

    async def chat(
        self, messages: list[dict[str, str]], log: CallLog, *, prompt_version: str, max_tokens: int
    ) -> str:
        data, row = await self._post(
            "chat",
            self.settings.chat_model,
            "/v2/chat/completions",
            log,
            prompt_version=prompt_version,
            json={
                "model": self.settings.chat_model,
                "messages": messages,
                "temperature": 0.2,
                "max_tokens": max_tokens,
                # The docs say null turns reasoning off. Live tests show that only "none" does.
                "reasoning_effort": "none",
            },
        )
        usage = data.get("usage") or {}
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        prompt = usage.get("prompt_tokens") or 0
        output = usage.get("completion_tokens") or 0
        row.update(
            input_tokens=prompt,
            cached_tokens=cached,
            output_tokens=output,
            cost_inr=(prompt - cached) * CHAT_INPUT_PER_TOKEN
            + cached * CHAT_CACHED_PER_TOKEN
            + output * CHAT_OUTPUT_PER_TOKEN,
        )
        choice = (data.get("choices") or [{}])[0]
        content = (choice.get("message") or {}).get("content")
        if not isinstance(content, str) or not content.strip():
            row.update(status="invalid_output", error_code="empty_answer")
            return ""
        return content

    async def transcribe(
        self, audio: bytes, mime: str, seconds: float, log: CallLog, *, hint: str | None
    ) -> Transcript:
        data, row = await self._post(
            "stt",
            self.settings.stt_model,
            "/speech-to-text",
            log,
            files={"file": (f"question.{mime.split('/')[-1]}", audio, mime)},
            data={
                "model": self.settings.stt_model,
                "mode": "transcribe",
                "language_code": BCP47.get(hint or "", "unknown"),
            },
        )
        row.update(audio_seconds=round(seconds, 2), cost_inr=seconds * STT_PER_SECOND)
        text = data.get("transcript")
        if not isinstance(text, str) or not text.strip():
            row.update(status="invalid_output", error_code="no_speech")
            raise SarvamError("stt", "no_speech")
        return Transcript(text.strip(), data.get("language_code"), data.get("language_probability"))

    async def synthesize(self, text: str, language: str, log: CallLog) -> bytes:
        data, row = await self._post(
            "tts",
            self.settings.tts_model,
            "/text-to-speech",
            log,
            json=self._speech(text, language),
        )
        row.update(characters=len(text), cost_inr=len(text) * TTS_PER_CHARACTER)
        try:
            audio = base64.b64decode("".join(data["audios"]), validate=True)
        except (KeyError, TypeError, binascii.Error):
            audio = b""
        if not audio:
            row.update(status="invalid_output", error_code="no_audio")
            raise SarvamError("tts", "no_audio")
        return audio

    async def to_english(self, text: str, log: CallLog) -> str:
        data, row = await self._post(
            "translate",
            "mayura:v1",
            "/translate",
            log,
            json={
                "model": "mayura:v1",
                "input": text,
                "source_language_code": "auto",
                "target_language_code": "en-IN",
            },
        )
        row.update(characters=len(text), cost_inr=len(text) * TRANSLATE_PER_CHARACTER)
        translated = data.get("translated_text")
        if not isinstance(translated, str) or not translated.strip():
            row.update(status="invalid_output", error_code="empty_translation")
            raise SarvamError("translate", "empty_translation")
        return translated.strip()

    async def embed(self, texts: list[str], log: CallLog) -> list[list[float]]:
        data, row = await self._post(
            "embedding",
            self.settings.embedding_model,
            "/v2/embeddings",
            log,
            json={"model": self.settings.embedding_model, "input": texts},
        )
        tokens = (data.get("usage") or {}).get("total_tokens") or 0
        row.update(input_tokens=tokens, cost_inr=tokens * EMBEDDING_PER_TOKEN)
        items = sorted(data.get("data") or [], key=lambda item: item["index"])
        if len(items) != len(texts):
            row.update(status="invalid_output", error_code="wrong_vector_count")
            raise SarvamError("embedding", "wrong_vector_count")
        return [item["embedding"] for item in items]

    async def speak(self, text: str, language: str, log: CallLog) -> AsyncIterator[bytes]:
        """The same speech in parts. The first part comes in about 0.3 s, all of it in 2 s.

        The row of the call is complete when the first part is here, and `latency_ms` is the time
        to that part: how long the reader waits for the sound.
        """
        started, begun, code = time.monotonic(), False, "no_audio"
        row = log.add(
            service="tts", model=self.settings.tts_model, prompt_version=None, attempt=1,
            status="error", error_code=code, latency_ms=0,
        )  # fmt: skip
        try:
            request = self.http.stream(
                "POST", "/text-to-speech/stream", json=self._speech(text, language),
                timeout=httpx.Timeout(STREAM_SECONDS, connect=5),
            )  # fmt: skip
            async with request as response:
                if response.is_success:
                    async for part in response.aiter_bytes():
                        if part and not begun:
                            begun = True
                            row.update(
                                status="ok",
                                error_code=None,
                                latency_ms=round((time.monotonic() - started) * 1000),
                                characters=len(text),
                                cost_inr=len(text) * TTS_PER_CHARACTER,
                            )
                        if part:
                            yield part
                else:
                    code = f"http_{response.status_code}"
        except httpx.TimeoutException:
            begun, code = False, "timeout"
        except httpx.HTTPError:
            begun, code = False, "network"
        if not begun:
            if row["status"] == "error":
                row.update(error_code=code, latency_ms=round((time.monotonic() - started) * 1000))
            raise SarvamError("tts", code)

    def _speech(self, text: str, language: str) -> dict[str, str]:
        return {
            "model": self.settings.tts_model,
            "text": text,
            "language_code": BCP47[language],
            "speaker": VOICE[language],
            "output_audio_codec": "mp3",
        }

    async def _post(
        self,
        service: Service,
        model: str,
        path: str,
        log: CallLog,
        *,
        prompt_version: str | None = None,
        **request: Any,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        code = "unknown"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            started = time.monotonic()
            response: httpx.Response | None = None
            try:
                response = await self.http.post(path, **request)
                body = response.json()
                code = "ok" if response.is_success else _error_code(body, response.status_code)
            except httpx.TimeoutException:
                code = "timeout"
            except httpx.HTTPError:
                code = "network"
            except ValueError:
                code = "bad_response"
            row = log.add(
                service=service,
                model=model,
                prompt_version=prompt_version,
                attempt=attempt,
                status="ok" if code == "ok" else "error",
                error_code=None if code == "ok" else code,
                latency_ms=round((time.monotonic() - started) * 1000),
            )
            if code == "ok" and isinstance(body, dict):
                return body, row
            retryable = response is None or response.status_code in _RETRY_STATUS
            if attempt == MAX_ATTEMPTS or not retryable:
                break
            await asyncio.sleep(_retry_delay(response))
        raise SarvamError(service, code)


def _error_code(body: Any, status: int) -> str:
    error = body.get("error") if isinstance(body, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    return str(code)[:80] if code else f"http_{status}"


def _retry_delay(response: httpx.Response | None) -> float:
    try:
        wait = float(response.headers.get("retry-after", "")) if response is not None else 0.4
    except ValueError:
        wait = 0.8
    return min(max(wait, 0.2), 3.0)
