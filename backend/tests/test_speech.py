from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from conftest import FakeSarvam, Reader, reply
from fastapi.testclient import TestClient

from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError


def record_voice(reader: Reader, book: str, **changes: Any) -> httpx.Response:
    fields = {"seconds": "4.2", "idempotency_key": uuid.uuid4().hex, "language": "kn"}
    mime = changes.pop("mime", "audio/webm;codecs=opus")
    return reader.request(
        "POST",
        f"/books/{book}/transcriptions",
        files={"audio": ("q.webm", changes.pop("audio", b"\x1aE\xdf\xa3data"), mime)},
        data={**fields, **changes},
    )


def test_voice_question_from_recording_to_audio(
    reader: Reader, sarvam: FakeSarvam, sql: Any
) -> None:
    book = reader.import_story()
    reader.read_to(book, "brass lamp")
    heard = record_voice(reader, book).json()
    assert (heard["transcript"], heard["detected_language"]) == (sarvam.transcript, "kn")

    corrected = "ಮೀರಾ ಹಿತ್ತಾಳೆಯ ದೀಪವನ್ನು ಏಕೆ ತಂದಳು?"
    sarvam.chat = [reply("ಮೆಟ್ಟಿಲುಗಳು ಕತ್ತಲಾಗಿದ್ದವು.", "P1 | Meera carried a brass lamp")]
    answer = reader.ask(
        book, corrected, input_mode="voice", transcript_event_id=heard["transcript_event_id"]
    ).json()
    audio = reader.request("POST", f"/explanations/{answer['explanation_event_id']}/audio")
    assert (audio.headers["content-type"], audio.content) == ("audio/mpeg", b"ID3audio")
    spoken = sarvam.calls("/text-to-speech/stream")[0]
    assert (spoken["text"], spoken["language_code"]) == (answer["answer"], "kn-IN")

    rows = sql(
        "select event_type, author, payload from reader_events"
        " where reader_id = %s and event_type like any (array['VOICE%%', 'TRANSCRIPT%%'])"
        " order by created_at",
        reader.id,
    )
    assert [(r["event_type"], r["author"]) for r in rows] == [
        ("VOICE_TRANSCRIBED", "model"),
        ("TRANSCRIPT_CORRECTED", "reader"),
    ]
    # The first transcript survives the correction.
    assert rows[0]["payload"]["transcript"] == sarvam.transcript
    assert rows[1]["payload"]["original"] == sarvam.transcript
    assert rows[1]["payload"]["corrected"] == corrected


def test_unchanged_transcript_makes_no_correction_event(
    reader: Reader, sarvam: FakeSarvam, sql: Any
) -> None:
    book = reader.import_story()
    reader.read_to(book, "brass lamp")
    heard = record_voice(reader, book).json()
    sarvam.chat = [reply("ಮೆಟ್ಟಿಲುಗಳು ಕತ್ತಲಾಗಿದ್ದವು.", "P1 | Meera carried a brass lamp")]
    asked = reader.ask(
        book,
        heard["transcript"],
        input_mode="voice",
        transcript_event_id=heard["transcript_event_id"],
    )
    assert asked.status_code == 200
    kinds = sql("select event_type from reader_events where reader_id = %s", reader.id)
    assert "TRANSCRIPT_CORRECTED" not in [k["event_type"] for k in kinds]


def test_speech_failures_leave_the_text_path_open(
    reader: Reader, sarvam: FakeSarvam, sql: Any
) -> None:
    book = reader.import_story()
    reader.read_to(book, "brass lamp")
    sarvam.fail = {
        "/speech-to-text": httpx.Response(503, json={"error": {"code": "model_call_error"}}),
        "/text-to-speech/stream": httpx.ConnectError("down"),
        "/text-to-speech": httpx.ConnectError("down"),
    }
    failed = record_voice(reader, book)
    assert (failed.status_code, failed.json()["error"]["code"]) == (503, "speech_unavailable")
    sarvam.chat = [reply("ಮೆಟ್ಟಿಲುಗಳು ಕತ್ತಲಾಗಿದ್ದವು.", "P1 | Meera carried a brass lamp")]
    answer = reader.ask(book, "ಮೀರಾ ದೀಪವನ್ನು ಏಕೆ ತಂದಳು?").json()
    assert answer["status"] == "answered"
    audio = reader.request("POST", f"/explanations/{answer['explanation_event_id']}/audio")
    assert audio.status_code == 503
    failures = sql(
        "select service, count(*) as n from model_calls"
        " where reader_id = %s and status = 'error' group by service",
        reader.id,
    )
    assert {f["service"]: f["n"] for f in failures} == {"stt": 2, "tts": 3}

    # Without the stream, the reader hears the complete speech.
    del sarvam.fail["/text-to-speech"]
    audio = reader.request("POST", f"/explanations/{answer['explanation_event_id']}/audio")
    assert (audio.status_code, audio.content) == (200, b"ID3audio")


@pytest.mark.parametrize("failure", [httpx.ReadTimeout("slow"), httpx.Response(402, json={})])
def test_a_slow_or_refused_stream_does_not_start_a_second_wait(
    reader: Reader, sarvam: FakeSarvam, failure: Any
) -> None:
    book = reader.import_story()
    reader.read_to(book, "brass lamp")
    sarvam.chat = [reply("Dark steps.", "P1 | Meera carried a brass lamp")]
    answer = reader.ask(book, "Why the lamp?", answer_language="en").json()
    sarvam.fail = {"/text-to-speech/stream": failure}
    audio = reader.request("POST", f"/explanations/{answer['explanation_event_id']}/audio")
    assert audio.status_code == 503
    assert [path for path, _ in sarvam.requests if path == "/text-to-speech"] == []


def test_silence_and_wrong_recordings_are_explained(reader: Reader, sarvam: FakeSarvam) -> None:
    book = reader.import_story()
    sarvam.transcript = "  "
    silent = record_voice(reader, book)
    assert (silent.status_code, silent.json()["error"]["code"]) == (422, "no_speech")
    assert record_voice(reader, book, seconds="45").status_code == 422
    assert record_voice(reader, book, mime="text/html").status_code == 415
    assert record_voice(reader, book, audio=b"").status_code == 422


def test_only_own_explanations_can_be_spoken(reader: Reader, sarvam: FakeSarvam) -> None:
    book = reader.import_story()
    reader.read_to(book, "brass lamp")
    sarvam.chat = [reply("Dark steps.", "P1 | Meera carried a brass lamp")]
    answer = reader.ask(book, "Why the lamp?", answer_language="en").json()
    for event_id in (answer["question_event_id"], str(uuid.uuid4())):
        assert reader.request("POST", f"/explanations/{event_id}/audio").status_code == 404
    assert [path for path, _ in sarvam.requests if "text-to-speech" in path] == []


def test_a_stream_that_breaks_keeps_the_first_part_and_its_cost(app_client: TestClient) -> None:
    class Broken(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield b"ID3"
            raise httpx.ReadError("cut")

    settings, log, heard = app_client.app.state.settings, CallLog(), []  # type: ignore[attr-defined]

    async def listen() -> str:
        transport = httpx.MockTransport(lambda _: httpx.Response(200, stream=Broken()))
        http = httpx.AsyncClient(transport=transport, base_url="https://api.sarvam.ai")
        try:
            async for part in SarvamClient(settings, http).speak("Hello", "en", log):
                heard.append(part)
        except SarvamError as error:
            return error.code
        return "complete"

    assert asyncio.run(listen()) == "network"
    assert heard == [b"ID3"]
    assert (log.rows[0]["status"], log.rows[0]["characters"]) == ("ok", 5)
