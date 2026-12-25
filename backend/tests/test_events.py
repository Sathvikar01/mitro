from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest
from conftest import Reader
from pydantic import ValidationError

from serene_reads.events import AUTHOR, payload_adapter

REQUIRED = {
    "BOOK_IMPORTED",
    "READING_SESSION_STARTED",
    "READING_SESSION_ENDED",
    "READING_POSITION_UPDATED",
    "PASSAGE_HIGHLIGHTED",
    "ANNOTATION_CREATED",
    "QUESTION_ASKED",
    "VOICE_TRANSCRIBED",
    "TRANSCRIPT_CORRECTED",
    "EXPLANATION_GENERATED",
    "REFLECTION_RECORDED",
    "PREFERENCE_STATED",
    "MEMORY_CORRECTED",
}


def statement(kind: str = "REFLECTION_RECORDED", key: str | None = None, **more: Any) -> dict:
    content = {"text": "I liked the lamp."} if kind == "REFLECTION_RECORDED" else {}
    return {
        "statement": {"event_type": kind, **content, **more},
        "idempotency_key": key or uuid.uuid4().hex,
    }


def test_vocabulary_is_the_same_in_the_code_and_the_database(sql: Any) -> None:
    assert set(AUTHOR) == REQUIRED
    rule = sql(
        "select pg_get_constraintdef(oid) as rule from pg_constraint"
        " where conname = 'reader_events_type_author'"
    )[0]["rule"]
    assert all(f"'{kind}'" in rule for kind in REQUIRED)


@pytest.mark.parametrize(
    "payload",
    [
        {"event_type": "MIND_READ", "text": "x"},
        {"event_type": "REFLECTION_RECORDED"},
        {"event_type": "REFLECTION_RECORDED", "text": "   "},
        {"event_type": "REFLECTION_RECORDED", "text": "ok", "mastery": 0.9},
        {"event_type": "PREFERENCE_STATED", "preference": "guessed_mood", "value": "sad"},
        {"event_type": "READING_SESSION_STARTED", "start_seq": 0},
    ],
)
def test_wrong_payloads_are_refused(payload: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        payload_adapter.validate_python(payload)


def test_same_key_is_stored_once_and_a_changed_body_conflicts(reader: Reader, sql: Any) -> None:
    body = statement(key="reflection-1")
    first = reader.ok("POST", "/statements", json=body)
    second = reader.ok("POST", "/statements", json=body)
    assert first["event_id"] == second["event_id"]
    changed = reader.request("POST", "/statements", json=statement(key="reflection-1", text="No."))
    assert (changed.status_code, changed.json()["error"]["code"]) == (409, "idempotency_conflict")
    rows = sql("select * from reader_events where reader_id = %s", reader.id)
    assert len(rows) == 1
    event = rows[0]
    assert (event["author"], event["schema_version"]) == ("reader", 1)
    assert event["created_at"].tzinfo is not None


def test_two_readers_may_use_the_same_key(new_reader: Any) -> None:
    ids = {
        new_reader().ok("POST", "/statements", json=statement(key="same-key-x"))["event_id"]
        for _ in range(2)
    }
    assert len(ids) == 2


def test_client_cannot_write_model_or_system_events(reader: Reader) -> None:
    for kind in sorted(REQUIRED - {"REFLECTION_RECORDED", "PREFERENCE_STATED"}):
        response = reader.request(
            "POST", "/statements", json=statement(kind, text="Reader knows it")
        )
        assert response.status_code == 422, kind


def test_database_refuses_model_text_as_reader_speech_and_any_update(
    reader: Reader, sql: Any
) -> None:
    insert = (
        "insert into reader_events (reader_id, event_type, author, payload, idempotency_key)"
        " values (%s, %s, %s, '{}', %s)"
    )
    for kind, author in (("EXPLANATION_GENERATED", "reader"), ("REFLECTION_RECORDED", "model")):
        with pytest.raises(psycopg.errors.CheckViolation):
            sql(insert, reader.id, kind, author, uuid.uuid4().hex)
    event = reader.ok("POST", "/statements", json=statement())
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        sql("update reader_events set payload = '{}' where event_id = %s", event["event_id"])


def test_stated_language_updates_the_profile(reader: Reader) -> None:
    body = statement("PREFERENCE_STATED", preference="answer_language", value="kn")
    reader.ok("POST", "/statements", json=body)
    assert reader.ok("GET", "/me")["answer_language"] == "kn"
    wrong = statement("PREFERENCE_STATED", preference="answer_language", value="fr")
    assert reader.request("POST", "/statements", json=wrong).status_code == 422


def test_reader_can_delete_one_event(reader: Reader) -> None:
    event = reader.ok("POST", "/statements", json=statement())
    reader.ok("DELETE", f"/events/{event['event_id']}")
    assert reader.ok("GET", "/history")["reflections"] == []
    assert reader.request("DELETE", f"/events/{event['event_id']}").status_code == 404


def test_history_consent_is_off_until_the_reader_gives_it(reader: Reader) -> None:
    assert reader.ok("GET", "/me")["history_consent_at"] is None
    assert reader.ok("PATCH", "/me", json={"history_consent": True})["history_consent_at"]
    assert reader.ok("PATCH", "/me", json={"history_consent": False})["history_consent_at"] is None
