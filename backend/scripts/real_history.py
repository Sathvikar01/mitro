"""Count genuine reading history: real accounts whose readers agreed to share it.

    python -m scripts.real_history

Synthetic accounts and readers without consent are never counted. It prints no names and no text.
"""

from __future__ import annotations

from scripts.live_check import owner_sql

REAL = "p.is_synthetic = false and p.history_consent_at is not null"


def main() -> None:
    readers = owner_sql(f"select count(*) from profiles p where {REAL}")[0][0]
    others = owner_sql(f"select count(*) from profiles p where not ({REAL})")[0][0]
    print(f"Consenting real readers: {readers}. Other accounts, not counted here: {others}.")
    for name, count in owner_sql(
        "select e.event_type, count(*) from reader_events e join profiles p on p.id = e.reader_id"
        f" where {REAL} group by 1 order by 2 desc"
    ):
        print(f"{count:6} {name}")
    complete = owner_sql(
        "select count(*) from reading_sessions s join profiles p on p.id = s.reader_id"
        f" where {REAL} and s.ended_at is not null and s.end_seq > s.start_seq"
        " and exists (select 1 from reader_events e where e.session_id = s.id"
        "   and e.event_type = 'VOICE_TRANSCRIBED')"
        " and exists (select 1 from reader_events e where e.session_id = s.id"
        "   and e.event_type = 'EXPLANATION_GENERATED')"
    )[0][0]
    print(f"Complete sessions with reading, a voice question and an answer: {complete}")


if __name__ == "__main__":
    main()
