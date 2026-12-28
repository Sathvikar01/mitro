from __future__ import annotations

import json
import logging
import re
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Any

import httpx
import psycopg
import pytest
from conftest import (
    ROOT,
    STORY,
    SUPABASE,
    FakeSarvam,
    FakeTelegram,
    Reader,
    chat_id,
    due,
    link,
    run_tick,
    update,
)
from test_isolation import COMPANION

from mitro.ai.retrieval import Passage
from mitro.ai.validation import InvalidAnswer
from mitro.companion import briefing
from mitro.companion.assembly import (
    MAX_SECONDS,
    Facts,
    build,
    line_at,
    sentences,
    spoken_seconds,
    spoken_title,
)
from mitro.companion.briefing import check_brief, mp3_seconds
from mitro.companion.connections import Side, choose, confirmed
from mitro.companion.plan import minutes_in
from mitro.companion.replies import choose_way
from mitro.companion.themes import THEMES, in_words, sentences_with
from mitro.config import Settings
from mitro.languages import CODES

SAVED = json.loads((ROOT / "docs/reports/final-eval.json").read_text(encoding="utf-8"))["outputs"][
    "briefings"
]
LETTER = "In the morning Meera found a torn letter under the lamp."


def brief(
    scene: str = "Meera finds a torn letter under the lamp in the morning.",
    quote: str = "Meera found a torn letter under the lamp",
    question: str = "Who wrote the letter in green ink?",
    names: str = "Meera",
) -> str:
    return f"SCENE:\n{scene}\nCITATIONS:\nP1 | {quote}\nQUESTION:\n{question}\nNAMES: {names}\nEND"


def remember(reader: Reader, sarvam: FakeSarvam, book: str, words: str, memory: str) -> str:
    reader.ok(
        "POST",
        "/statements",
        json={
            "statement": {"event_type": "REFLECTION_RECORDED", "text": words},
            "book_id": book,
            "idempotency_key": uuid.uuid4().hex,
        },
    )
    sarvam.chat = [f"ACTION: ADD\nKIND: semantic\nQUOTE E1: {words}\nMEMORY: {memory}\nEND"]
    assert reader.ok("POST", "/memories/consolidation")["accepted"] == 1
    return next(m["id"] for m in reader.ok("GET", "/memories") if m["text"] == memory)


def make(reader: Reader) -> dict[str, Any]:
    return reader.ok("POST", "/companion/briefing")


PLAIN = ["place", "line", "progress", "plan"]  # Without the model, it is still a briefing.


def kinds(briefing: dict[str, Any]) -> list[str]:
    return [p["kind"] for p in briefing["parts"]]


# Briefing -------------------------------------------------------------------------------


def test_a_briefing_proves_each_sentence(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    memory = remember(
        reader, sarvam, book, "The lamp feels like a promise.", "Sees the lamp as a promise."
    )
    sarvam.chat = [brief()]
    made = make(reader)
    assert kinds(made) == ["place", "scene", "memory", "question", "plan"]
    by_kind = {p["kind"]: p for p in made["parts"]}
    assert by_kind["scene"]["evidence"]["quotes"][0]["quote"].startswith("Meera found a torn")
    assert by_kind["memory"]["evidence"] == {"memory_id": memory}
    assert by_kind["memory"]["text"] == "You noted: “The lamp feels like a promise.”"
    assert "The Lamp of Hampi" in by_kind["place"]["text"]
    assert reader.ok("GET", "/companion/today")["briefing"]["id"] == made["id"]


@pytest.mark.parametrize(
    ("language", "scene", "question"),
    [
        ("en", "Meera found a torn letter. My husband never saw it.", "Who wrote the letter?"),
        ("hi", "Meera को एक फटी चिट्ठी मिली। मेरे पति ने उसे नहीं देखा।", "चिट्ठी किसने लिखी?"),
        ("kn", "Meera ಅವರಿಗೆ ಹರಿದ ಪತ್ರ ಸಿಕ್ಕಿತು. ನನ್ನ ಗಂಡ ಅದನ್ನು ನೋಡಲಿಲ್ಲ.", "ಪತ್ರ ಬರೆದವರು ಯಾರು?"),
    ],
)
def test_mitro_does_not_speak_as_a_person_in_the_book(
    language: str, scene: str, question: str
) -> None:
    page = Passage(uuid.uuid4(), 1, LETTER, "text", "One")
    quote = "Meera found a torn letter"
    with pytest.raises(InvalidAnswer, match="not a person in the book"):
        check_brief(brief(scene, quote, question), [page], language)
    first = re.split(r"(?<=[.।]) ", scene)[0]
    assert check_brief(brief(first, quote, question), [page], language).scene == first


def test_a_word_in_two_scripts_is_refused() -> None:
    page = Passage(uuid.uuid4(), 1, LETTER, "text", "One")
    raw = brief("Meera को राजाहouse में चिट्ठी मिली।", "Meera found a torn letter", "चिट्ठी किसने लिखी?")
    with pytest.raises(InvalidAnswer, match="two scripts"):
        check_brief(raw, [page], "hi")


def test_the_model_sees_nothing_past_the_place(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    sarvam.chat = [brief()]
    make(reader)
    assert "torn letter" in sarvam.prompts[-1]
    assert "mangoes" not in sarvam.prompts[-1] and "Basava" not in sarvam.prompts[-1]


def test_a_jump_ahead_does_not_open_the_text(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    last = reader.passages(book)[-1]
    reader.move(book, last["id"], "jump")
    sarvam.chat = [brief()]
    made = make(reader)
    assert "grandfather" not in sarvam.prompts[-1] + json.dumps(made)


def test_the_same_day_and_place_costs_nothing_more(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    sarvam.chat = [brief()]
    first = make(reader)
    assert make(reader)["id"] == first["id"]
    for _ in range(2):
        audio = reader.request("POST", f"/companion/briefings/{first['id']}/audio")
        assert audio.content == b"ID3audio"
    assert len(sarvam.prompts) == 1
    assert len(sarvam.calls("/text-to-speech")) == 1


@pytest.mark.parametrize(
    "bad",
    [
        brief(quote="a sentence that is not in the book"),
        brief(scene="Basava wrote the letter to Meera himself.", names="Basava"),
        brief(question="Meera will meet her grandfather."),
        brief(scene="As you said, Meera finds a torn letter."),
        brief(scene="ಮೀರಾಗೆ ದೀಪದ ಕೆಳಗೆ ಹರಿದ ಪತ್ರ ಸಿಕ್ಕಿತು."),
        "Sorry, I cannot do that.",
    ],
)
def test_a_bad_scene_is_never_spoken(
    reader: Reader, sarvam: FakeSarvam, book: str, bad: str
) -> None:
    sarvam.chat = [bad, bad]
    made = make(reader)
    assert kinds(made) == PLAIN and made["story"] == "available"


def test_a_service_failure_still_gives_the_place(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    sarvam.fail["/v2/chat/completions"] = httpx.Response(400, json={})
    assert kinds(make(reader)) == PLAIN


def test_the_model_never_sees_the_words_of_the_reader(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    remember(reader, sarvam, book, "The lamp feels like a promise.", "Sees the lamp as a promise.")
    sarvam.chat = [brief()]
    make(reader)
    assert "promise" not in sarvam.prompts[-1]


def test_a_name_must_stand_as_the_book_spells_it(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    reader.ok("PATCH", "/companion/settings", json={"answer_language": "kn"})
    good = brief("Meera ದೀಪದ ಕೆಳಗೆ ಹರಿದ ಪತ್ರವನ್ನು ಕಂಡಳು.", question="ಆ ಪತ್ರವನ್ನು ಯಾರು ಬರೆದರು?")
    sarvam.chat = [good.replace("Meera ದೀಪದ", "ಮೀನಾ ದೀಪದ"), good]
    assert "Meera" in next(p["text"] for p in make(reader)["parts"] if p["kind"] == "scene")
    assert len(sarvam.prompts) == 2


@pytest.mark.parametrize("change", ["correct", "retract", "delete", "event"])
def test_a_closed_memory_takes_its_briefing_away(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, change: str
) -> None:
    memory = remember(
        reader, sarvam, book, "The lamp feels like a promise.", "Sees the lamp as a promise."
    )
    sarvam.chat = [brief()]
    make(reader)
    if change == "correct":
        body = {"text": "I think the lamp is a warning.", "idempotency_key": uuid.uuid4().hex}
        reader.ok("POST", f"/memories/{memory}/correction", json=body)
    elif change == "retract":
        reader.ok("POST", f"/memories/{memory}/retraction")
    elif change == "delete":
        reader.ok("DELETE", f"/memories/{memory}")
    else:
        event = reader.ok("GET", "/memories")[0]["evidence"][0]["event_id"]
        reader.ok("DELETE", f"/events/{event}")
    assert reader.ok("GET", "/companion/today")["briefing"] is None
    assert sql("select 1 from briefings where reader_id = %s", reader.id) == []


def test_deleted_history_takes_the_briefing_along(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [brief()]
    make(reader)
    reader.ok("DELETE", "/history")
    assert sql("select 1 from briefings where reader_id = %s", reader.id) == []


def test_a_briefing_leaves_out_a_memory_that_a_newer_statement_can_change(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    remember(reader, sarvam, book, "The lamp feels like a promise.", "Sees the lamp as a promise.")
    sarvam.chat = [brief()]
    assert "memory" in kinds(make(reader))
    before = paid(sarvam)
    session = reader.open(book)
    statement = {"event_type": "REFLECTION_RECORDED", "text": "I was wrong about the lamp."}
    body = {"statement": statement, "session_id": session, "book_id": book}
    said = reader.ok("POST", "/statements", json={**body, "idempotency_key": uuid.uuid4().hex})
    assert reader.ok("GET", "/companion/today")["briefing"] is None
    assert "memory" not in kinds(make(reader)) and paid(sarvam) == before
    sql("delete from reader_events where event_id = %s", said["event_id"])
    sql("delete from briefings where reader_id = %s", reader.id)
    assert "memory" in kinds(make(reader)) and paid(sarvam) == before


def test_a_memory_that_closes_during_the_writing_is_not_saved(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    memory = remember(
        reader, sarvam, book, "The lamp feels like a promise.", "Sees the lamp as a promise."
    )

    def write(prompt: str) -> str:
        sql("update memories set status = 'retracted' where id = %s", memory)
        return brief()

    sarvam.chat = [write]
    assert "memory" not in kinds(make(reader))
    assert sql("select memory_id from briefings where reader_id = %s", reader.id) == [
        {"memory_id": None}
    ]
    # The database refuses it too, for the moment between the check and the insert.
    sql(
        "insert into briefings (reader_id, book_id, local_date, language, current_seq,"
        " furthest_seq, parts, memory_id) select reader_id, book_id, local_date, 'hi',"
        " current_seq, furthest_seq, parts, %s from briefings where reader_id = %s",
        memory, reader.id,
    )  # fmt: skip
    assert len(sql("select 1 from briefings where reader_id = %s", reader.id)) == 1


def test_no_open_book_has_no_briefing(reader: Reader) -> None:
    assert reader.request("POST", "/companion/briefing").status_code == 409
    today = reader.ok("GET", "/companion/today")
    assert today["book"] is None and today["week"]["days"] == [False] * 7


@pytest.mark.parametrize(
    ("title", "spoken"),
    [
        ("CHAPTER II. The Pool of Tears", "The Pool of Tears"),
        ("CHAPTER TWO", "CHAPTER TWO"),
        ("Bimala's Story", "Bimala's Story"),
    ],
)
def test_a_chapter_number_is_not_read_aloud(title: str, spoken: str) -> None:
    assert spoken_title(title) == spoken


def test_the_length_of_an_mp3_is_counted() -> None:
    frame = bytes([0xFF, 0xF3, 0x44, 0xC0]) + bytes(188)  # MPEG-2, 32 kbit/s, 24 kHz: 24 ms.
    assert mp3_seconds(frame[:96] * 100) == pytest.approx(2.4)
    assert mp3_seconds(b"not audio") is None


def wish(reader: Reader, book: str | None = None, story: bool = False) -> dict[str, Any]:
    body = {"story": story, **({"book_id": book} if book else {})}
    return reader.ok("POST", "/companion/briefing", json=body)


def part(briefing: dict[str, Any], kind: str) -> dict[str, Any]:
    return next(p for p in briefing["parts"] if p["kind"] == kind)


def days_pass(sql: Any, reader: Reader, days: int = 1) -> None:
    """Everything that the companion made for this reader is some days older."""
    for change in (
        "briefings set local_date = local_date - %s, created_at = created_at - interval '1 day'",
        "briefing_hides set local_date = local_date - %s",
        "reading_plans set local_date = local_date - %s",
        "briefing_scenes set claimed_at = claimed_at - make_interval(days => %s)",
        "reading_progress set updated_at = updated_at - make_interval(days => %s)",
    ):
        sql(f"update {change} where reader_id = %s", days, reader.id)


def paid(sarvam: FakeSarvam) -> int:
    return len(sarvam.prompts)


def test_a_new_reader_gets_a_true_briefing_without_the_model(
    reader: Reader, sarvam: FakeSarvam
) -> None:
    book = reader.import_story()
    reader.open(book)
    reader.move(book, reader.passages(book)[1]["id"])
    made = make(reader)
    assert kinds(made) == PLAIN and made["story"] == "none" and paid(sarvam) == 0
    line = part(made, "line")
    assert line["evidence"]["quotes"][0]["quote"] in reader.passages(book)[1]["content"]
    assert "chapter 1 of 3" in part(made, "progress")["text"]


def test_the_next_morning_has_no_old_hook_and_costs_nothing(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    remember(reader, sarvam, book, "The lamp feels like a promise.", "Sees the lamp as a promise.")
    before = paid(sarvam)
    sarvam.chat = [brief()]
    make(reader)
    days_pass(sql, reader)
    assert reader.ok("GET", "/companion/today")["briefing"] is None
    second = make(reader)
    assert kinds(second) == ["place", "scene", "progress", "plan"]
    assert paid(sarvam) == before + 1
    # After a week away, both can come back, with a welcome and no count of the days.
    days_pass(sql, reader, 8)
    third = make(reader)
    assert kinds(third) == ["place", "scene", "memory", "question", "plan"]
    assert part(third, "place")["text"].startswith("Welcome back")
    assert not re.search(r"\d", part(third, "place")["text"])


def test_reading_on_waits_for_a_wish_before_it_costs_again(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    sarvam.chat = [brief()]
    assert make(reader)["story"] == "ready"
    reader.read_to(book, "three mangoes")
    second = make(reader)
    assert kinds(second) == PLAIN and second["story"] == "available" and paid(sarvam) == 1
    sarvam.chat = [brief()]
    third = wish(reader, book, story=True)
    assert third["story"] == "ready" and "question" not in kinds(third) and paid(sarvam) == 2
    assert reader.ok("GET", "/companion/today")["briefing"]["id"] == third["id"]
    assert wish(reader, book, story=True)["id"] == third["id"] and paid(sarvam) == 2


def test_a_failed_scene_stops_after_three_tries(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    sarvam.chat = ["no"] * 20
    make(reader)
    for _ in range(4):
        made = wish(reader, book, story=True)
    assert paid(sarvam) == 6 and made["story"] == "none" and kinds(made) == PLAIN


def test_a_used_up_budget_still_gives_a_briefing(
    reader: Reader, sarvam: FakeSarvam, book: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    used = Settings(_env_file=None, supabase_url=SUPABASE, daily_spend_limit_inr=0)
    monkeypatch.setattr(reader.client.app.state.sarvam, "settings", used)
    made = make(reader)
    assert kinds(made) == PLAIN and made["story"] == "available" and paid(sarvam) == 0
    body = {"book_id": book, "story": True}
    assert reader.request("POST", "/companion/briefing", json=body).status_code == 429
    assert reader.request("POST", f"/companion/briefings/{made['id']}/audio").status_code == 429


def test_a_claim_during_the_check_is_seen_complete_or_not_at_all(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Else a second tab does not wait for the scene, and shows the short briefing."""
    check, states = briefing._scene_state, []

    async def interrupted(conn: Any, day: Any, passages: Any) -> dict[str, Any]:
        if states:
            return await check(conn, day, passages)

        class Claimed:
            async def execute(self, *query: Any) -> Any:
                found = await conn.execute(*query)
                sql(
                    "insert into briefing_scenes (reader_id, book_id, place, language,"
                    " prompt_version, claimed_at) values (%s, %s, %s, %s, %s, now())"
                    " on conflict do nothing",
                    *day.scene_key,
                )
                return found

        states.append(await check(Claimed(), day, passages))  # type: ignore[arg-type]
        sql("delete from briefing_scenes where reader_id = %s", day.reader)
        return states[0]

    monkeypatch.setattr(briefing, "_scene_state", interrupted)
    sarvam.chat = [brief()]
    make(reader)
    assert (states[0]["story"], states[0]["written_today"]) == ("available", False)


def test_two_requests_at_once_pay_once(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    def slowly(prompt: str) -> str:
        time.sleep(0.7)
        return brief()

    sarvam.chat = [slowly, slowly]
    with ThreadPoolExecutor(3) as pool:
        made = list(pool.map(lambda _: make(reader), range(3)))
    assert paid(sarvam) == 1 and all(m["story"] == "ready" for m in made)
    assert len({m["id"] for m in made}) == 1  # Each tab can still ask for the sound.
    path = f"/companion/briefings/{reader.ok('GET', '/companion/today')['briefing']['id']}/audio"
    with ThreadPoolExecutor(3) as pool:
        sounds = list(pool.map(lambda _: reader.request("POST", path).content, range(3)))
    assert sounds == [b"ID3audio"] * 3 and len(sarvam.calls("/text-to-speech")) == 1


def test_a_new_daily_time_does_not_bring_an_old_question_back(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [brief()]
    first = make(reader)
    assert part(first, "question")
    reader.ok("PATCH", "/companion/settings", json={"daily_minutes": 5})
    reader.read_to(book, "three mangoes")
    sarvam.chat = [brief()]
    assert "question" not in kinds(wish(reader, book, story=True))


def test_sound_of_a_briefing_that_is_gone_is_not_given(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sarvam.chat = [brief()]
    path = f"/companion/briefings/{make(reader)['id']}/audio"
    client = reader.client.app.state.sarvam
    speak = client.synthesize

    async def corrected_meanwhile(*args: Any) -> bytes:
        sql("delete from briefings where reader_id = %s", reader.id)
        return await speak(*args)

    monkeypatch.setattr(client, "synthesize", corrected_meanwhile)
    assert reader.request("POST", path).status_code == 404


def test_a_tab_that_waited_for_failed_audio_does_not_pay_again(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [brief()]
    path = f"/companion/briefings/{make(reader)['id']}/audio"
    sql("update briefings set audio_claimed_at = clock_timestamp() where reader_id = %s", reader.id)
    with ThreadPoolExecutor(1) as pool:
        waits = pool.submit(lambda: reader.request("POST", path).status_code)
        time.sleep(1)
        sql("update briefings set audio_claimed_at = null where reader_id = %s", reader.id)
        assert waits.result() == 503
    assert sarvam.calls("/text-to-speech") == []


def test_failed_audio_can_be_asked_for_again(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    sarvam.chat = [brief()]
    path = f"/companion/briefings/{make(reader)['id']}/audio"
    assert sarvam.calls("/text-to-speech") == []  # Nobody asked for sound yet.
    sarvam.fail["/text-to-speech"] = httpx.Response(400, json={})
    assert reader.request("POST", path).status_code == 503
    assert part(reader.ok("GET", "/companion/today")["briefing"], "scene")
    del sarvam.fail["/text-to-speech"]
    assert reader.request("POST", path).content == b"ID3audio"


def test_the_plan_uses_the_time_of_the_reader(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    sarvam.chat = [brief()]
    first = part(make(reader), "plan")
    assert first["evidence"]["minutes"] == 15 and "start the next one" in first["text"]
    reader.ok("PATCH", "/companion/settings", json={"daily_minutes": 5})
    assert part(make(reader), "plan")["evidence"]["minutes"] == 5
    send(reader, book, "I only have ten minutes today")
    asked = part(make(reader), "plan")
    assert asked["evidence"]["asked"] and asked["evidence"]["minutes"] == 10
    assert paid(sarvam) == 1  # The scene stayed.
    assert "Basava" not in asked["text"] and "THREE" not in asked["text"]


def test_the_plan_and_the_time_that_is_left_use_the_pace_of_the_reader(
    reader: Reader, sarvam: FakeSarvam, sql: Any
) -> None:
    line = "Meera walked on with the lamp and the rain did not stop at all today"  # 14 words.
    body = "\n\n".join(f"{line}, {number}." for number in range(300))
    book = reader.import_story(f"{STORY}\n\nCHAPTER FOUR\n\n{body}\n")
    reader.read_to(book, f"{line}, 0.")
    place = "select current_seq, furthest_seq from reading_progress where book_id = %s"
    before = sql(place, book)

    def plan(pace: int) -> dict[str, Any]:
        reader.ok("PATCH", "/companion/settings", json={"words_per_minute": pace})
        return send(reader, book, "I have ten minutes")["plan"]

    slow, usual, fast = plan(90), plan(180), plan(270)
    assert [round(p["words"], -2) for p in (slow, usual, fast)] == [900, 1800, 2700]
    assert slow["to_seq"] < usual["to_seq"] < fast["to_seq"]
    assert not slow["ends_chapter"]
    # A plan is not reading.
    assert sql(place, book) == before

    # Half of the slow plan is read. The rest of it takes the other five minutes.
    plan(90)
    halfway = next(p for p in reader.passages(book) if p["content"] == f"{line}, 30.")
    reader.read_to(book, halfway["content"])
    sarvam.fail = {"/v2/chat/completions": httpx.Response(400, json={})}  # No scene is needed.
    assert "5 minutes" in part(wish(reader, book), "plan")["text"]
    reader.ok("PATCH", "/companion/settings", json={"words_per_minute": 400})
    assert "2 minutes" in part(wish(reader, book), "plan")["text"]


def test_a_short_last_chapter_fits_each_pace(reader: Reader, book: str) -> None:
    for pace in (60, 400):
        reader.ok("PATCH", "/companion/settings", json={"words_per_minute": pace})
        plan = send(reader, book, "I have ten minutes")["plan"]
        assert plan["to_seq"] == reader.passages(book)[-1]["seq"] and plan["ends_chapter"]


def test_each_open_book_has_its_own_briefing(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    other = reader.import_story(STORY.replace("Lamp of Hampi", "Lamp of Badami"))
    reader.read_to(other, "torn letter")
    sarvam.chat = [brief(), brief()]
    assert make(reader)["book_id"] == other
    first = wish(reader, book)
    assert first["book_id"] == book and first["story"] == "ready"
    assert "Hampi" in part(first, "place")["text"]
    today = reader.ok("GET", f"/companion/today?book_id={book}")
    assert today["briefing"]["id"] == first["id"] and today["book"]["id"] == book
    assert reader.ok("GET", "/companion/today")["book"]["id"] == other


def test_a_corrected_memory_changes_the_briefing_for_free(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    memory = remember(
        reader, sarvam, book, "The lamp feels like a promise.", "Sees the lamp as a promise."
    )
    sarvam.chat = [brief()]
    make(reader)
    before = paid(sarvam)
    body = {"text": "I think the lamp is a warning.", "idempotency_key": uuid.uuid4().hex}
    reader.ok("POST", f"/memories/{memory}/correction", json=body)
    said = part(make(reader), "memory")
    assert "warning" in said["text"] and "promise" not in said["text"]
    assert said["evidence"]["memory_id"] != memory and paid(sarvam) == before
    reader.ok("DELETE", f"/memories/{said['evidence']['memory_id']}")
    assert "memory" not in kinds(make(reader)) and paid(sarvam) == before


def test_a_hidden_briefing_stays_hidden_for_the_day(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    def hide(hidden: bool) -> None:
        body = {"book_id": book, "hidden": hidden}
        reader.ok("PUT", "/companion/briefing/hidden", json=body)

    hide(True)
    hide(True)
    reader.read_to(book, "three mangoes")
    assert reader.ok("GET", "/companion/today")["hidden"] is True
    hide(False)
    assert reader.ok("GET", "/companion/today")["hidden"] is False
    hide(True)
    days_pass(sql, reader)
    assert reader.ok("GET", "/companion/today")["hidden"] is False


def test_another_reader_reaches_nothing_of_a_briefing(
    reader: Reader, sarvam: FakeSarvam, book: str, new_reader: Callable[[], Reader], sql: Any
) -> None:
    sarvam.chat = [brief()]
    made, stranger = make(reader), new_reader()
    audio = stranger.request("POST", f"/companion/briefings/{made['id']}/audio")
    assert audio.status_code == 404 and sarvam.calls("/text-to-speech") == []
    body: dict[str, Any] = {"book_id": book}
    assert stranger.request("POST", "/companion/briefing", json=body).status_code == 409
    assert stranger.ok("GET", f"/companion/today?book_id={book}")["briefing"] is None
    hide = {"book_id": book, "hidden": True}
    assert stranger.request("PUT", "/companion/briefing/hidden", json=hide).status_code == 409
    owners = sql("select distinct reader_id from briefing_scenes where book_id = %s", book)
    assert [str(row["reader_id"]) for row in owners] == [str(reader.id)]


def test_a_word_that_the_reader_read_after_a_jump_opens_the_scene(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    last = reader.passages(book)[-1]
    reader.move(book, last["id"], "jump")
    sarvam.chat = [brief()]
    first = make(reader)
    assert "grandfather" not in json.dumps(first)
    title = reader.ok("GET", f"/books/{book}")["chapters"][-1]["title"]
    assert title not in json.dumps(first)  # A title can tell the story too.
    assert part(first, "place")["evidence"]["chapter_title"].startswith("Chapter ")
    reader.move(book, last["id"], "marked_read")
    assert reader.ok("GET", "/companion/today")["briefing"] is None


# The words around the scene ----------------------------------------------------------------

FACTS = Facts(
    title="The Lamp", seq=40, furthest=40, days_away=0, chapter_title="CHAPTER II. The Pool",
    chapter=2, chapters=12, passages=400, words_left=900, minutes=15,
)  # fmt: skip


@pytest.mark.parametrize(
    ("words", "minutes", "chapter", "says"),
    [
        (2700, 15, 2, "In about 15 minutes you can finish this chapter."),
        (900, 15, 2, "In about 5 minutes you can finish this chapter and start the next one."),
        (900, 15, 12, "In about 5 minutes you can finish the book."),
        (0, 15, 2, "With 15 minutes, you can start the next chapter."),
        (5400, 15, 2, "about 30 minutes left. With 15 minutes, you can read about half of it."),
        (60000, 5, 2, "With 5 minutes, you can read a part of it."),
    ],
)
def test_the_plan_fits_the_time(words: int, minutes: int, chapter: int, says: str) -> None:
    facts = replace(FACTS, words_left=words, minutes=minutes, chapter=chapter)
    assert build(facts, "en")[0][-1]["text"].endswith(says)


@pytest.mark.parametrize("language", CODES)
def test_a_long_briefing_is_cut_in_order_and_never_too_long(language: str) -> None:
    long = "Meera carried the lamp up the steps of the temple before the evening rain came. "
    quotes = [{"seq": 1, "quote": "a"}, {"seq": 2, "quote": "b"}]
    scene = {"scene": (long + long).strip(), "quotes": quotes, "question": "Who lit the lamp?"}
    note = {"id": uuid.uuid4(), "said": "You noted: “" + "The lamp is a promise. " * 8 + "”"}
    parts, used = build(replace(FACTS, scene=scene, note=note), language)
    assert spoken_seconds(parts, language) <= MAX_SECONDS
    assert [p["kind"] for p in parts][:3] == ["place", "scene", "memory"] and used == note["id"]
    assert len(parts[1]["evidence"]["quotes"]) == 1
    assert parts[-1]["kind"] == "plan"


def test_a_short_title_does_not_end_a_sentence() -> None:
    assert sentences("Mr. Darcy left. She laughed.") == ["Mr. Darcy left.", "She laughed."]
    assert len(sentences("Why does Mr. Darcy refuse to dance?")) == 1
    said = "Mr. Darcy refuses to dance with Elizabeth. " + "She laughs with her friend. " * 12
    scene = {"scene": said.strip(), "quotes": [{"seq": 1, "quote": "a"}], "question": "Why?"}
    note = {"id": uuid.uuid4(), "said": "You noted: “I would laugh too.”"}
    parts, _ = build(replace(FACTS, scene=scene, note=note), "en")
    assert parts[1]["text"] == "Mr. Darcy refuses to dance with Elizabeth."


@pytest.mark.parametrize("language", CODES)
def test_a_scene_that_cannot_be_cut_gives_its_place_to_the_line(language: str) -> None:
    scene = {"scene": "word " * 83 + "end.", "quotes": [], "question": "Who " + "x" * 190 + "?"}
    line = {"seq": 40, "quote": "The lamp was still warm when Meera came back to the temple steps."}
    parts, _ = build(replace(FACTS, scene=scene, line=line), language)
    assert spoken_seconds(parts, language) <= MAX_SECONDS
    assert [p["kind"] for p in parts] == ["place", "line", "plan"]


def test_a_begun_plan_tells_only_what_is_left() -> None:
    plan = {"minutes": 15, "words": 2700, "ends_chapter": True}
    parts, _ = build(replace(FACTS, plan=plan, plan_left={"minutes": 3, "words": 500}), "en")
    assert "about 500 words" in parts[-1]["text"] and "3 minutes" in parts[-1]["text"]
    assert parts[-1]["evidence"]["minutes"] == 15


def test_a_line_with_its_own_marks_has_no_second_pair() -> None:
    line = {"seq": 3, "quote": "“Who are you?” said the Caterpillar."}
    assert build(replace(FACTS, line=line), "en")[0][1]["text"].endswith(f"says: {line['quote']}")


@pytest.mark.parametrize(
    ("content", "quote"),
    [
        ("“Who are you?” said the Caterpillar. " + "It was not a good start. " * 12, None),
        ("Mr. " + "word " * 100, None),
        ("Short line", "Short line"),
    ],
)
def test_the_line_at_the_place_is_an_exact_quotation(content: str, quote: str | None) -> None:
    found = line_at(3, content)["quote"]
    assert found in content and 10 <= len(found) <= 200 and quote in (None, found)


@pytest.mark.parametrize("case", SAVED, ids=[c["id"] for c in SAVED])
def test_the_saved_real_scenes_fit_the_new_briefing(case: dict[str, Any]) -> None:
    """The ten briefings of the last paid run, built again without a call."""
    old = {p["kind"]: p for p in case["parts"]}
    language = case["language"]
    scene = {
        "scene": old["scene"]["text"],
        "quotes": old["scene"]["evidence"]["quotes"],
        "question": old["question"]["text"],
    }
    note = {"id": uuid.uuid4(), "said": old["memory"]["text"]} if "memory" in old else None
    title = {"alice": "Alice's Adventures in Wonderland", "home": "The Home and the World"}
    chapter = old["place"]["evidence"]["chapter_title"]
    facts = replace(FACTS, title=title[case["book"]], chapter_title=chapter, scene=scene)
    parts, _ = build(replace(facts, note=note), language)
    assert 20 <= spoken_seconds(parts, language) <= MAX_SECONDS
    assert {"place", "scene", "question", "plan"} <= {p["kind"] for p in parts}
    again, _ = build(replace(facts, ask=False), language)
    assert 15 <= spoken_seconds(again, language) <= MAX_SECONDS


# Replies and plans ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "minutes"),
    [
        ("I only have ten minutes today", 10),
        ("got 25 mins", 25),
        ("half an hour free tonight", 30),
        ("ಇವತ್ತು ನನ್ನ ಹತ್ರ ಹತ್ತೇ ನಿಮಿಷ ಇದೆ", 10),
        ("आज मेरे पास सिर्फ 15 मिनट हैं", 15),
        ("Alice waits ten minutes for the Caterpillar to speak to her", None),
        ("0 minutes", None),
        ("I like this chapter", None),
    ],
)
def test_the_time_of_the_reader_is_understood(text: str, minutes: int | None) -> None:
    assert minutes_in(text) == minutes


@pytest.mark.parametrize(
    ("text", "way"),
    [
        ("stop", "paused"),
        ("ನಿಲ್ಲಿಸಿ", "paused"),
        ("Do not stop the lamp from burning", "noted"),
        ("Why did Meera bring the lamp?", "answer"),
        ("ಮೀರಾ ದೀಪ ಯಾಕೆ ತಂದಳು", "answer"),
        ("The lamp makes me think of home", "noted"),
        ("/stop", "paused"),
        ("/help", "help"),
        ("/sotp", "help"),
    ],
)
def test_a_reply_goes_one_way(text: str, way: str) -> None:
    assert choose_way(text) == way


def send(reader: Reader, book: str, text: str, key: str | None = None) -> dict[str, Any]:
    body = {"text": text, "book_id": book, "idempotency_key": key or uuid.uuid4().hex}
    return reader.ok("POST", "/companion/replies", json=body)


def test_a_plan_counts_words_and_tells_no_story(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    answer = send(reader, book, "I only have ten minutes today")
    plan = answer["plan"]
    assert (answer["kind"], plan["minutes"]) == ("plan", 10)
    assert plan["to_seq"] == reader.passages(book)[-1]["seq"] and plan["ends_chapter"]
    assert "Basava" not in json.dumps(answer) and "THREE" not in json.dumps(answer)
    assert reader.ok("GET", "/companion/today")["plan"] == plan
    assert sarvam.calls("/v2/chat/completions") == []


def test_a_thought_becomes_the_readers_own_words(reader: Reader, book: str, sql: Any) -> None:
    key = uuid.uuid4().hex
    assert send(reader, book, "The lamp makes me think of home", key)["kind"] == "noted"
    send(reader, book, "The lamp makes me think of home", key)
    rows = sql("select author, payload from reader_events where event_type = 'REFLECTION_RECORDED'"
               " and reader_id = %s", reader.id)  # fmt: skip
    assert rows == [
        {
            "author": "reader",
            "payload": {
                "text": "The lamp makes me think of home",
                "transcript_event_id": None,
            },
        }
    ]


def test_a_command_is_never_kept_as_a_thought(reader: Reader, book: str) -> None:
    answer = send(reader, book, "/sumary")
    assert answer["kind"] == "help" and "/stop" in answer["text"]
    assert reader.ok("GET", "/history")["reflections"] == []


def test_the_week_counts_only_sessions(reader: Reader, book: str) -> None:
    assert reader.ok("GET", "/companion/today")["week"]["days"] == [False] * 6 + [True]


# Settings -------------------------------------------------------------------------------


def test_settings_start_silent_and_are_checked(reader: Reader) -> None:
    first = reader.ok("GET", "/companion/settings")
    assert first["push_enabled"] is False
    assert first["telegram"] == {"available": False, "linked": False}
    changed = reader.ok(
        "PATCH", "/companion/settings", json={"timezone": "Europe/London", "brief_at": "07:30"}
    )
    assert (changed["timezone"], changed["brief_at"]) == ("Europe/London", "07:30")
    for bad in ({"timezone": "Mars/Base"}, {"brief_at": "03:00"}, {"brief_at": "12:75"},
                {"daily_minutes": 1}, {"words_per_minute": 20}, {"reader_id": "x"}):  # fmt: skip
        assert reader.request("PATCH", "/companion/settings", json=bad).status_code == 422


# Telegram -------------------------------------------------------------------------------


def test_a_code_links_one_chat_once(
    reader: Reader, telegram: FakeTelegram, new_reader: Callable[[], Reader]
) -> None:
    code = link(reader, chat_id())
    state = reader.ok("GET", "/companion/settings")
    assert state["push_enabled"] and state["telegram"] == {"available": True, "linked": True}
    other = chat_id()
    update(reader, other, text=f"/start {code}")
    assert "old or was used" in telegram.sent[-1][1]
    update(reader, other, text="What did the reader say?")
    assert "to link this chat" in telegram.sent[-1][1]
    assert new_reader().ok("GET", "/companion/settings")["telegram"]["linked"] is False


def test_a_link_of_someone_else_needs_a_yes_and_never_moves_a_chat(
    reader: Reader, telegram: FakeTelegram, new_reader: Callable[[], Reader], sql: Any
) -> None:
    stranger, chat = new_reader(), chat_id()
    code = stranger.ok("POST", "/companion/telegram/link")["url"].split("start=")[1]
    update(reader, chat, text=f"/start {code}")
    mail = sql("select email from auth.users where id = %s", stranger.id)[0]["email"]
    asked = telegram.sent[-1][1]
    assert f"{mail[:2]}•••@" in asked and mail not in asked
    assert not stranger.ok("GET", "/companion/settings")["telegram"]["linked"]
    link(reader, chat)
    update(reader, chat, text=f"/start {code}")
    assert "another Mitro account" in telegram.sent[-1][1]
    update(reader, chat, text="/yes")
    assert reader.ok("GET", "/companion/settings")["telegram"]["linked"]
    assert not stranger.ok("GET", "/companion/settings")["telegram"]["linked"]


def test_sent_messages_do_not_block_other_readers(
    reader: Reader, telegram: FakeTelegram, new_reader: Callable[[], Reader], sql: Any
) -> None:
    readers = [reader, *(new_reader() for _ in range(2))]
    for one in readers:
        one.read_to(one.import_story(), "torn letter")
        link(one, chat_id())
        due(sql, one)
    # One time zone that the database does not know, set behind the API.
    broken = new_reader()
    broken.ok("PATCH", "/companion/settings", json={"push_enabled": True})
    sql("insert into telegram_links values (%s, %s)", broken.id, chat_id())
    sql("update companion_settings set timezone = 'Mars/Base' where reader_id = %s", broken.id)
    claimed = [sql("select reader from app.claim_messages(2)") for _ in range(3)]
    ours = {str(row["reader"]) for rows in claimed for row in rows}
    assert {str(one.id) for one in readers} <= ours
    assert str(broken.id) not in ours


def test_a_stop_during_the_work_stops_the_message(
    reader: Reader, telegram: FakeTelegram, sql: Any, book: str, sarvam: FakeSarvam
) -> None:
    link(reader, chat_id())
    due(sql, reader)

    def stop(_: str) -> str:
        sql("delete from telegram_links where reader_id = %s", reader.id)
        return brief()

    sarvam.chat, before = [stop], len(telegram.sent)
    run_tick(reader)
    assert len(telegram.sent) == before


@pytest.mark.parametrize("words", ["My secret about Leela", "I only have ten minutes for Leela"])
def test_deleted_words_of_a_voice_message_are_gone(
    reader: Reader, telegram: FakeTelegram, sql: Any, book: str, sarvam: FakeSarvam, words: str
) -> None:
    chat = chat_id()
    link(reader, chat)
    sarvam.transcript, sarvam.transcript_language = words, "en-IN"
    update(reader, chat, voice={"file_id": "f", "duration": 4, "mime_type": "audio/ogg"})
    assert "Leela" in telegram.sent[-1][1]
    for entry in reader.ok("GET", "/history")["reflections"]:
        reader.ok("DELETE", f"/events/{entry['event_id']}")
    left = sql("select 1 from reader_events where reader_id = %s and payload::text like %s",
               reader.id, "%Leela%")  # fmt: skip
    assert left == []


def test_the_bot_token_is_not_logged(
    reader: Reader, telegram: FakeTelegram, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        update(reader, chat_id(), text="hello")
    assert "api.telegram.org" not in caplog.text


def test_a_burst_of_requests_cannot_pass_the_limit(
    reader: Reader, sarvam: FakeSarvam, sql: Any, book: str
) -> None:
    sql("insert into paid_starts select %s, clock_timestamp() from generate_series(1, 30)",
        reader.id)  # fmt: skip
    body = {"story": True}
    assert reader.request("POST", "/companion/briefing", json=body).status_code == 429
    assert kinds(make(reader)) == PLAIN and paid(sarvam) == 0


def test_an_old_code_does_nothing(reader: Reader, telegram: FakeTelegram, sql: Any) -> None:
    code = reader.ok("POST", "/companion/telegram/link")["url"].split("start=")[1]
    sql("update telegram_codes set expires_at = now() - interval '1 second'"
        " where reader_id = %s", reader.id)  # fmt: skip
    update(reader, chat_id(), text=f"/start {code}")
    assert reader.ok("GET", "/companion/settings")["telegram"]["linked"] is False


def test_a_hidden_briefing_is_not_sent(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    due(sql, reader)
    reader.ok("PUT", "/companion/briefing/hidden", json={"book_id": book, "hidden": True})
    assert run_tick(reader)["sent"] == 0
    assert paid(sarvam) == 0 and sarvam.calls("/text-to-speech") == []


def test_a_due_briefing_is_sent_once(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    due(sql, reader)
    sarvam.chat = [brief()]
    assert run_tick(reader) == {"sent": 1, "failed": 0}
    assert run_tick(reader) == {"sent": 0, "failed": 0}
    voices = [body for method, body in telegram.sent if method == "sendVoice"]
    assert len(voices) == 1 and f"/read/{book}" in voices[0]


@pytest.mark.parametrize(
    ("failure", "status", "again"),
    [
        (httpx.ConnectError("no"), "failed", 1),
        (httpx.ConnectTimeout("slow"), "failed", 1),  # Nothing was sent here either.
        (httpx.Response(429, json={"ok": False}), "failed", 1),
        # Telegram may have it. A second message is worse than none.
        (httpx.ReadTimeout("late"), "unknown", 0),
        (httpx.Response(403, json={"ok": False}), "skipped", 0),
    ],
)
def test_a_failed_send_never_becomes_two(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any,
    failure: Any, status: str, again: int,
) -> None:  # fmt: skip
    link(reader, chat_id())
    due(sql, reader)
    sarvam.chat = [brief()]
    telegram.fail = failure
    assert run_tick(reader)["failed"] == 1
    rows = sql("select status from deliveries where reader_id = %s", reader.id)
    assert rows == [{"status": status}]
    telegram.fail = None
    assert run_tick(reader)["sent"] == again
    if status == "skipped":
        assert reader.ok("GET", "/companion/settings")["push_enabled"] is False


@pytest.mark.parametrize(
    "change",
    [
        "update companion_settings set push_enabled = false where reader_id = %s",
        "delete from telegram_links where reader_id = %s",
        "update reading_progress set updated_at = now() where reader_id = %s",
        # A book that was finished in the last three days gets one message: see test_messages.py.
        "update reading_progress set completed_at = now() - interval '4 days' where reader_id = %s",
        "update companion_settings set brief_at = brief_at + interval '30 minutes'"
        " where reader_id = %s",
        "update reading_progress set updated_at = now() - interval '2 days' where reader_id = %s",
    ],
)
def test_no_message_without_a_reason(
    reader: Reader, telegram: FakeTelegram, book: str, sql: Any, change: str
) -> None:
    link(reader, chat_id())
    due(sql, reader)
    sql(change, reader.id)
    before = len(telegram.sent)
    assert run_tick(reader) == {"sent": 0, "failed": 0}
    assert len(telegram.sent) == before


def test_a_voice_note_gets_a_plan_and_a_repeat_gets_nothing(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str
) -> None:
    chat = chat_id()
    link(reader, chat)
    sarvam.transcript, sarvam.transcript_language = "I only have ten minutes today", "en-IN"
    voice = {"file_id": "f", "duration": 4, "mime_type": "audio/ogg"}
    number = uuid.uuid4().int % 2**52
    before = len(telegram.sent)
    for _ in range(2):
        update(reader, chat, number, voice=voice)
    assert len(telegram.sent) == before + 1
    assert "10 minutes is a good amount" in telegram.sent[-1][1]


def test_stop_ends_the_link(reader: Reader, telegram: FakeTelegram) -> None:
    chat = chat_id()
    link(reader, chat)
    update(reader, chat, text="/stop")
    state = reader.ok("GET", "/companion/settings")
    assert not state["push_enabled"] and not state["telegram"]["linked"]


def test_help_needs_no_open_book_and_a_command_can_name_the_bot(
    reader: Reader, telegram: FakeTelegram
) -> None:
    chat = chat_id()
    link(reader, chat)
    for text in ("/help", "/start", "/help@mitro_bot"):
        update(reader, chat, text=text)
        assert "Ask about your book" in telegram.sent[-1][1]
    update(reader, chat, text="/stop@mitro_bot")
    assert not reader.ok("GET", "/companion/settings")["telegram"]["linked"]


def test_strangers_cannot_call_the_schedule_or_the_webhook(
    reader: Reader, telegram: FakeTelegram
) -> None:
    client = reader.client
    for headers in ({}, {"authorization": "Bearer wrong"}, reader.headers):
        assert client.post("/api/v1/companion/tick", headers=headers).status_code == 401
    for headers in ({}, {"x-telegram-bot-api-secret-token": "wrong"}):
        response = client.post("/api/v1/telegram/webhook", json={}, headers=headers)
        assert response.status_code == 401


def test_a_group_chat_is_ignored(reader: Reader, telegram: FakeTelegram) -> None:
    body = {"update_id": uuid.uuid4().int % 2**52,
            "message": {"chat": {"id": -5, "type": "group"}, "text": "/start"}}  # fmt: skip
    headers = {"x-telegram-bot-api-secret-token": "hook"}
    assert reader.client.post("/api/v1/telegram/webhook", json=body, headers=headers).is_success
    assert telegram.sent == []


def test_the_service_role_reads_no_table(database_url: str) -> None:
    with psycopg.connect(database_url) as conn:
        conn.execute("set role companion_service")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("select * from reader_events")


# Connections ----------------------------------------------------------------------------


def story(title: str, *said: str) -> str:
    """Twenty passages. The given ones come after passage 12, the last chapter is not read."""
    filler = "The carts of {} went slowly to the market on day {}, and the road was dry and long."
    return (
        f"Title: {title}\nAuthor: Test\nLanguage: English\n\nCHAPTER ONE\n\n"
        + "\n\n".join(filler.format(title, n) for n in range(1, 14))
        + "".join(f"\n\n{text}" for text in said)
        + "\n\nThe lamp was put out at the end of the evening."
        + "\n\nCHAPTER TWO\n\nCaptain Joshi asked himself: who am I, after all these years at sea?"
    )


LOST = 'Leela looked at the river for a long time. "Who am I, now that the school is gone?"'
SURE = 'Ravi laughed at the clerk. "I know who I am, and what I truly am is a boatman\'s son."'
LEFT = "Ravi stood at the gate. He wished he had never said those words to his old father."


def two(reader: Reader, first: tuple[str, ...], second: tuple[str, ...]) -> tuple[str, str]:
    ids = []
    for title, said in (("The Ferry", first), ("The School", second)):
        book_id = reader.import_story(story(title, *said))
        reader.read_to(book_id, "The lamp was put out")
        ids.append(book_id)
    return ids[0], ids[1]


def says(**answers: int) -> Any:
    """The model, with one answer for each passage that holds the word."""

    def write(prompt: str) -> str:
        blocks = re.findall(r'<passage number="(\d+)">\n(.*?)\n</passage>', prompt, re.DOTALL)
        return "\n".join(
            f"{number} | a short reason | "
            f"{next((side for word, side in answers.items() if word in text), 0)}"
            for number, text in blocks
        )

    return write


def refresh(reader: Reader) -> str:
    return reader.ok("POST", "/connections/refresh")["outcome"]


def test_a_connection_shows_both_books_and_can_be_dismissed(
    reader: Reader, sarvam: FakeSarvam, sql: Any
) -> None:
    ids = two(reader, (SURE,), (LOST,))
    sarvam.chat = [says(Leela=1, Ravi=2)]
    assert refresh(reader) == "found"
    (link,) = reader.ok("GET", "/connections")
    sides = {side["book_id"]: side for side in (link["a"], link["b"])}
    assert set(sides) == set(ids)
    # Each quote is in the passage that its link opens.
    for side, text in ((sides[ids[0]], SURE), (sides[ids[1]], LOST)):
        assert side["quote"] in text
        passage = sql(
            "select content from passages where book_id = %s and seq = %s",
            side["book_id"], side["seq"],
        )  # fmt: skip
        assert side["quote"] in passage[0]["content"]
    # The two sides differ, and the text names the right book for each of them.
    assert "but they differ" in link["explanation"]
    assert "In The School, someone is unsure who they are." in link["explanation"]
    assert "In The Ferry, someone is sure who they are." in link["explanation"]
    assert "a short reason" not in str(link)  # Words of the model are never shown.
    # The model was not told that a link is wanted, and it saw nothing that is not read.
    assert not re.search("Captain|The Ferry|The School|connection", sarvam.prompts[-1])

    calls = len(sarvam.prompts)
    assert refresh(reader) == "idle"  # Nothing new was read, so nothing is paid.
    reader.ok("POST", f"/connections/{link['id']}/dismissal")
    assert reader.ok("GET", "/connections") == []
    sql("update connection_checks set checked_at = now() - interval '2 days', state = 'x'"
        " where reader_id = %s", reader.id)  # fmt: skip
    assert refresh(reader) == "none"  # The same passages do not come back.
    assert len(sarvam.prompts) == calls


@pytest.mark.parametrize("way", ["memory", "event"])
def test_a_dismissal_outlives_the_memory_that_was_attached(
    reader: Reader, sarvam: FakeSarvam, sql: Any, way: str
) -> None:
    ids = two(reader, (SURE,), (LOST,))
    passage = next(p for p in reader.passages(ids[1]) if "Leela looked" in p["content"])
    statement = {"event_type": "REFLECTION_RECORDED", "text": "Leela sounds like my aunt."}
    said = reader.ok("POST", "/statements", json={
        "statement": statement, "book_id": ids[1], "passage_id": passage["id"],
        "idempotency_key": uuid.uuid4().hex,
    })  # fmt: skip
    sarvam.chat = [
        "ACTION: ADD\nKIND: semantic\nQUOTE E1: Leela sounds like my aunt\n"
        "MEMORY: Thinks that Leela sounds like an aunt.\nEND"
    ]
    assert reader.ok("POST", "/memories/consolidation")["accepted"] == 1
    sarvam.chat = [says(Leela=1, Ravi=2)]
    assert refresh(reader) == "found"
    (link,) = reader.ok("GET", "/connections")
    assert "aunt" in link["note"]
    reader.ok("POST", f"/connections/{link['id']}/dismissal")
    gone = f"/memories/{link['memory_id']}" if way == "memory" else f"/events/{said['event_id']}"
    reader.ok("DELETE", gone)
    (row,) = sql("select * from connections where reader_id = %s", reader.id)
    assert (row["status"], row["note"], row["memory_id"]) == ("dismissed", None, None)
    sql("update connection_checks set checked_at = now() - interval '2 days', state = 'x'"
        " where reader_id = %s", reader.id)  # fmt: skip
    assert refresh(reader) == "none"
    assert reader.ok("GET", "/connections") == []
    # A deletion of the history still takes everything.
    reader.ok("DELETE", "/history")
    assert sql("select 1 from connections where reader_id = %s", reader.id) == []


def test_the_same_side_is_said_as_the_same(reader: Reader, sarvam: FakeSarvam) -> None:
    two(reader, (SURE.replace("I know who I am", "Who am I, then"),), (LOST,))
    sarvam.chat = [says(Leela=1, Ravi=1)]
    assert refresh(reader) == "found"
    (link,) = reader.ok("GET", "/connections")
    assert link["explanation"] == (
        "Both passages are about being sure or unsure of who you are."
        " In both, someone is unsure who they are."
    )


@pytest.mark.parametrize(
    "reply",
    [
        says(Leela=1),  # One passage only uses the words.
        says(),
        "",
        "They are both about identity.",
        "1 | a | 1\n1 | a | 2\n2 | b | 1",  # Two answers for one passage.
        "1 | a | 3\n2 | b | 1",
        "1 | a | 1",
        "7 | a | 1\n8 | b | 1",
        "1 | a | 1\n1 | a | 1\n2 | b | 1",
        "1 | no | 0 | 1\n2 | b | 1",
        "1 | a | 1 or 2\n1 | a | 1\n2 | b | 1",
        "1 |  | 1\n2 | b | 1",
    ],
)
def test_without_two_clear_answers_there_is_no_connection(
    reader: Reader, sarvam: FakeSarvam, reply: Any
) -> None:
    two(reader, (SURE,), (LOST,))
    sarvam.chat = [reply]
    assert refresh(reader) == "none"
    assert reader.ok("GET", "/connections") == []


def test_shared_things_and_words_are_not_asked_about(reader: Reader, sarvam: FakeSarvam) -> None:
    key = "{} put the little golden key on the glass table and looked at the garden door."
    two(reader, (key.format("Ravi"),), (key.format("Leela"),))
    assert refresh(reader) == "none"
    assert sarvam.prompts == []


def test_an_unread_passage_is_not_used(reader: Reader, sarvam: FakeSarvam) -> None:
    """Both books ask "who am I" in the chapter that is not read yet."""
    two(reader, (LEFT,), (LOST,))
    assert refresh(reader) == "none"
    assert sarvam.prompts == []


def test_a_later_look_keeps_the_answers(reader: Reader, sarvam: FakeSarvam, sql: Any) -> None:
    ids = two(reader, (SURE,), (LOST,))
    sarvam.chat = [says(Leela=1)]
    assert refresh(reader) == "none"
    calls = len(sarvam.prompts)
    sql("update connection_checks set checked_at = now() - interval '2 days'"
        " where reader_id = %s", reader.id)  # fmt: skip
    reader.read_to(ids[0], "Captain Joshi")
    sarvam.chat = [says(Captain=1)]
    assert refresh(reader) == "found"
    # Only the new page was asked about. The first book's passage was refused, the second's kept.
    assert len(sarvam.prompts) == calls + 1
    assert "Captain" in sarvam.prompts[-1]
    assert "Ravi" not in sarvam.prompts[-1] and "Leela" not in sarvam.prompts[-1]


def test_a_cut_reply_gives_no_link_and_the_question_stays_open(
    reader: Reader, sarvam: FakeSarvam, sql: Any
) -> None:
    ids = two(reader, (SURE,), (LOST,))
    sarvam.chat = [lambda prompt: says(Leela=1, Ravi=2)(prompt).split("\n")[0]]
    assert refresh(reader) == "none"
    sql("update connection_checks set checked_at = now() - interval '2 days'"
        " where reader_id = %s", reader.id)  # fmt: skip
    reader.read_to(ids[0], "Captain Joshi")
    sarvam.chat = [says(Leela=1, Ravi=2, Captain=1)]
    assert refresh(reader) == "found"


def test_the_saved_check_gives_the_same_links_again() -> None:
    """The proposals of evals/companion/situations.json with the saved answers of two AI reviewers.
    It proves the code, not the quality: the reviewers called few of these links good."""
    saved = json.loads(
        (ROOT / "backend/evals/companion/situations.json").read_text(encoding="utf-8")
    )
    shown: dict[str, set[str]] = {"opus": set(), "astra": set()}
    for case in saved:
        a, b = (
            Side(case["theme"], {
                "id": f"{case['id']}{side}", "title": case[side]["book"],
                "content": case[side]["text"],
            }, case[side]["quote"])
            for side in "ab"
        )  # fmt: skip
        for one in (a, b):
            assert sentences_with(one.row["content"])[one.theme] == one.quote
        for who, links in shown.items():
            answers = {
                side.key: case[place]["answers"][who] for side, place in ((a, "a"), (b, "b"))
            }
            for _, text in confirmed([(a, b)], answers):
                links.add(case["id"])
                assert a.row["title"] in text or "In both" in text
            assert (case["id"] in links) == (case["judged"][who]["link"] != "none")
    assert shown == {
        "opus": {"middle-1", "middle-2", "whole-3", "whole-4"},
        "astra": {"middle-2", "whole-3", "whole-4"},
    }


def test_a_third_link_waits_for_the_next_look(reader: Reader, sarvam: FakeSarvam, sql: Any) -> None:
    more = (
        '{} stood by the well and said, "I was so ashamed of my torn shirt that I hid all day."',
        '{} closed the door and said, "I am lonely here, and the evenings have grown so long."',
    )
    two(reader, (SURE, *(m.format("Ravi") for m in more)),
        (LOST, *(m.format("Leela, tired,") for m in more)))  # fmt: skip
    sarvam.chat = [says(Leela=1, Ravi=2)]
    assert refresh(reader) == "found"
    assert len(reader.ok("GET", "/connections")) == 2
    calls = len(sarvam.prompts)
    assert refresh(reader) == "idle"
    sql("update connection_checks set checked_at = now() - interval '2 days'"
        " where reader_id = %s", reader.id)  # fmt: skip
    assert refresh(reader) == "found"  # Already answered, so it costs nothing.
    assert len(reader.ok("GET", "/connections")) == 3
    assert len(sarvam.prompts) == calls


def test_a_third_open_book_does_not_hide_the_other_two(reader: Reader, sarvam: FakeSarvam) -> None:
    two(reader, (SURE,), (LOST,))
    third = reader.import_story(story("The Market"))
    reader.read_to(third, "The lamp was put out")
    sarvam.chat = [says(Leela=1, Ravi=2)]
    assert refresh(reader) == "found"


def test_only_whole_sentences_are_quoted() -> None:
    assert sentences_with("He said that Mr. Rao was so ashamed that he hid in the boat house.") == {
        "shame": "He said that Mr. Rao was so ashamed that he hid in the boat house."
    }
    cut = "I was so ashamed that I hid in the boat house until the rain and then I w"
    assert sentences_with(cut) == {}


def test_long_titles_fit_and_large_books_stay_small() -> None:
    says_it = in_words(THEMES[0], "A" * 300, 1, "B" * 300, 2)
    assert len(says_it) <= 600
    rows = [
        {"id": n, "book_id": n % 2, "title": str(n % 2), "seq": n,
         "content": f"I was so ashamed on day {n} that I hid in the boat house until the rain."}
        for n in range(4000)
    ]  # fmt: skip
    assert len(choose(rows, {})) == 1


def test_a_failed_call_is_tried_again(reader: Reader, sarvam: FakeSarvam) -> None:
    two(reader, (SURE,), (LOST,))
    sarvam.fail["/v2/chat/completions"] = httpx.Response(500, json={})
    assert refresh(reader) == "none"
    sarvam.fail.clear()
    sarvam.chat = [says(Leela=1, Ravi=2)]
    assert refresh(reader) == "found"


def test_another_reader_sees_and_removes_nothing(
    reader: Reader, sarvam: FakeSarvam, new_reader: Any
) -> None:
    two(reader, (SURE,), (LOST,))
    sarvam.chat = [says(Leela=1, Ravi=2)]
    assert refresh(reader) == "found"
    (link,) = reader.ok("GET", "/connections")
    other = new_reader()
    assert refresh(other) == "idle"
    assert other.ok("GET", "/connections") == []
    assert other.request("POST", f"/connections/{link['id']}/dismissal").status_code == 404
    assert len(reader.ok("GET", "/connections")) == 1


def test_one_book_needs_no_model(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    before = len(sarvam.requests)
    assert refresh(reader) == "idle"
    assert len(sarvam.requests) == before


# Isolation ------------------------------------------------------------------------------


def test_a_stranger_cannot_touch_the_companion(
    reader: Reader, sarvam: FakeSarvam,
    new_reader: Callable[[], Reader], database_url: str, telegram: FakeTelegram, sql: Any,
) -> None:  # fmt: skip
    ids = two(reader, (SURE,), (LOST,))
    sarvam.chat = [says(Leela=1, Ravi=2)]
    refresh(reader)
    connection = reader.ok("GET", "/connections")[0]["id"]
    sarvam.chat = ["bad", "bad"]
    send(reader, ids[0], "I have ten minutes")
    reader.ok("PATCH", "/companion/settings", json={"daily_minutes": 20})
    briefing = make(reader)["id"]
    hide = {"book_id": ids[0], "hidden": True}
    reader.ok("PUT", "/companion/briefing/hidden", json=hide)
    sarvam.chat = ["bad", "bad"]
    assert reader.request("POST", "/companion/recap").status_code == 503  # It leaves a row.
    link(reader, chat_id())
    reader.ok("POST", "/companion/telegram/link")
    sql("insert into deliveries (reader_id, channel, local_date, status)"
        " values (%s, 'telegram', current_date, 'sent')", reader.id)  # fmt: skip
    for table in COMPANION:
        assert sql(f"select 1 from {table} where reader_id = %s", reader.id), table
    stranger = new_reader()
    assert stranger.ok("GET", "/connections") == []
    for path in (f"/companion/briefings/{briefing}/audio", f"/connections/{connection}/dismissal"):
        assert stranger.request("POST", path).status_code == 404
    body = {"text": "ten minutes", "book_id": ids[0], "idempotency_key": uuid.uuid4().hex}
    assert stranger.request("POST", "/companion/replies", json=body).status_code == 404
    # The same without the API.
    with psycopg.connect(database_url) as conn:
        conn.execute("set role authenticated")
        conn.execute("select set_config('request.jwt.claim.sub', %s, false)", (str(stranger.id),))
        for table in COMPANION:
            assert conn.execute(f"select * from {table}").fetchall() == []
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("insert into telegram_links values (%s, 5)", (stranger.id,))


def test_telegram_shows_the_own_words_that_the_answer_points_to(
    reader: Reader, telegram: FakeTelegram, book: str
) -> None:
    chat = chat_id()
    link(reader, chat)
    send(reader, book, "The lamp makes me think of home")
    update(reader, chat, text="What did I say about the lamp?")
    assert "You noted: “The lamp makes me think of home”" in telegram.sent[-1][1]
