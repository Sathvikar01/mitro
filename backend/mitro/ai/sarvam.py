"""The only module that talks to Sarvam. It records every attempt, also the failed ones."""

from __future__ import annotations

import asyncio
import base64
import binascii
import re
import time
from dataclasses import dataclass, field
from math import inf
from typing import Any, Literal
from uuid import UUID, uuid4

import httpx

from mitro.config import Settings
from mitro.db import Connection
from mitro.languages import LANGUAGES

Service = Literal["chat", "stt", "tts", "translate", "embedding"]

BCP47 = {code: spec.sarvam for code, spec in LANGUAGES.items()}
VOICE = {code: spec.voice for code, spec in LANGUAGES.items()}
MAX_ATTEMPTS = 2
MAX_SECONDS = 30.0  # For one try.
MIN_SECONDS = 1.0  # With less time left, a call cannot end in time and is not started.
VECTOR_SIZE = 768  # As in the database.
_RETRY_STATUS = frozenset((408, 429, 500, 502, 503, 504))

# INR, pay-as-you-go, without GST. Source: docs.sarvam.ai/api/pricing on 2026-12-25.
CHAT_INPUT_PER_TOKEN = 10 / 1_000_000
CHAT_CACHED_PER_TOKEN = 0.25 / 1_000_000
CHAT_OUTPUT_PER_TOKEN = 25 / 1_000_000
EMBEDDING_PER_TOKEN = 2 / 1_000_000
STT_PER_SECOND = 0.49 / 60
TTS_PER_CHARACTER = 2 / 1000
TRANSLATE_PER_CHARACTER = 2 / 1000

# What one request holds before it starts, in INR. Each is above the normal cost of all its calls.
# The longest path of an answer has four long calls: the answer, its correction, the wider search
# and the answer without notes. With about 5,000 tokens in and 1,100 out for each, that is 0.31.
# Each of them has a check of its sentences, which reads the same passages: 0.06 for each. The small
# calls for the notes and the vectors add less than 0.05.
HOLD_ANSWER = 0.65
HOLD_SCENE = 0.1
HOLD_CONNECTION = 0.1
HOLD_MEMORY = 0.1
HOLD_REVIEW = 0.1
HOLD_MOMENT = 0.06
HOLD_WORD = 0.06
HOLD_ONE_VECTOR = 0.002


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
    # When the request must end, on the clock of `time.monotonic`. None: it can take its time.
    ends_at: float | None = None

    def seconds_left(self) -> float:
        return inf if self.ends_at is None else self.ends_at - time.monotonic()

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
        await self.settle(conn)

    async def settle(self, conn: Connection) -> None:
        """The request pays nothing more. What it held is free again for others."""
        await conn.execute("select app.settle_payment(%s)", (self.request_id,))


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
            timeout=httpx.Timeout(MAX_SECONDS, connect=5),
            headers={"api-subscription-key": settings.sarvam_api_key.get_secret_value()},
        )

    async def close(self) -> None:
        await self.http.aclose()

    async def chat(
        self,
        messages: list[dict[str, str]],
        log: CallLog,
        *,
        prompt_version: str,
        max_tokens: int,
        whole: bool = False,
    ) -> str:
        """`whole`: a reply that the token limit cut off is an error, and not a shorter reply."""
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
        if whole and choice.get("finish_reason") == "length":
            row.update(status="invalid_output", error_code="cut_reply")
            raise SarvamError("chat", "cut_reply")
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
            json={
                "model": self.settings.tts_model,
                "text": text,
                "language_code": BCP47[language],
                "speaker": VOICE[language],
                "output_audio_codec": "mp3",
            },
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
        vectors = _vectors(data.get("data"))
        if len(vectors) != len(texts):
            row.update(status="invalid_output", error_code="bad_vectors")
            raise SarvamError("embedding", "bad_vectors")
        return vectors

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
            seconds = min(MAX_SECONDS, log.seconds_left())
            if seconds < MIN_SECONDS:
                raise SarvamError(service, "out_of_time")
            started = time.monotonic()
            response: httpx.Response | None = None
            timeout = httpx.Timeout(seconds, connect=min(5, seconds))
            try:
                # The limit of httpx is for each read, so a slow reply could pass it many times.
                async with asyncio.timeout(seconds):
                    response = await self.http.post(path, timeout=timeout, **request)
                body = response.json()
                code = "ok" if response.is_success else _error_code(body, response.status_code)
                if code == "ok" and not isinstance(body, dict):
                    code = "bad_response"
            except (httpx.TimeoutException, TimeoutError):
                code = "timeout"
            except httpx.HTTPError:
                code = "network"
            except ValueError:
                code = "bad_response"
            except asyncio.CancelledError:  # Our own time limit, for example of the note check.
                code = "stopped"
                raise
            finally:
                row = log.add(
                    service=service,
                    model=model,
                    prompt_version=prompt_version,
                    attempt=attempt,
                    status="ok" if code == "ok" else "error",
                    error_code=None if code == "ok" else code,
                    latency_ms=round((time.monotonic() - started) * 1000),
                )
            if code == "ok":
                return body, row
            retryable = response is None or response.status_code in _RETRY_STATUS
            # A slow translation can still be billed. It is the dearest call, so it is not repeated.
            if code == "timeout" and service == "translate":
                break
            delay = _retry_delay(response)
            if attempt == MAX_ATTEMPTS or not retryable or log.seconds_left() < delay + MIN_SECONDS:
                break
            await asyncio.sleep(delay)
        raise SarvamError(service, code)


def _vectors(items: Any) -> list[list[float]]:
    """The vectors in the order of the texts. An item with another shape does not count."""
    good = [
        (item["index"], item["embedding"])
        for item in (items if isinstance(items, list) else [])
        if isinstance(item, dict)
        and isinstance(item.get("index"), int)
        and isinstance(item.get("embedding"), list)
        and len(item["embedding"]) == VECTOR_SIZE
        and all(isinstance(x, int | float) for x in item["embedding"])
    ]
    return [vector for _, vector in sorted(good, key=lambda item: item[0])]


def _error_code(body: Any, status: int) -> str:
    """The code goes to the log, so only a name such as `invalid_api_key_error` passes."""
    error = body.get("error") if isinstance(body, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    known = isinstance(code, str) and re.fullmatch(r"[a-z]+(_[a-z]+){1,5}", code)
    return code if known and len(code) <= 60 else f"http_{status}"


def _retry_delay(response: httpx.Response | None) -> float:
    try:
        wait = float(response.headers.get("retry-after", "")) if response is not None else 0.4
    except ValueError:
        wait = 0.8
    return min(max(wait, 0.2), 3.0)
