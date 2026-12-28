"""Do not use a memory while a newer statement of the reader about the same thing waits.

A statement becomes a memory only after its session, and later when a run fails or a limit is
reached. Until then an older memory can say the opposite of what the reader wrote a minute ago. So
the memory rests, and the next run decides between the two.

No model is asked, because this is a part of each answer. The words decide: a sentence that has two
words of substance in common with the memory, or one in a statement that takes something back. So a
memory can rest although the two agree. A statement is not seen when its language is not that of the
memory or of the words behind it.
"""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from mitro.db import Connection
from mitro.languages import nfc, rule

MAX_WAITING = 50
SHORT = 400  # A long reflection behind a memory has words about many other things.

# Words of a view, of reading and of a story say nothing about what the view is about.
_EMPTY = frozenset(
    "think thought feel felt find found see saw seen say said tell told ask know knew believ seem"
    " wonder notic consid regard read reader book stori novel chapter page part scene charact line"
    " word thing way time peopl one two realli still also even much mani like want get got go make"
    " made mean interest good bad now never ever alway mayb wrong chang mind longer anymor".split()
)
_TAKES_BACK = re.compile(
    r"\b(?:was|were|am) (?:\w+ )?(?:wrong|mistaken)\b|\bchang(?:ed|ing) my mind\b|\bno longer\b"
    r"|(?:\bnot|n['’]t)\b[^.!?]{0,60}\bany ?more\b|\btake (?:it|that|this) back\b"
    r"|ತಪ್ಪಾಗಿ|ತಪ್ಪು (?:ತಿಳಿ|ಭಾವಿ|ಅಂದು)|(?:ಅಭಿಪ್ರಾಯ|ಮನಸ್ಸು|ಮನಸು) ಬದಲ|ಈಗ (?:\S+ ){0,4}\S*(?:ಿಲ್ಲ|ಇಲ್ಲ|ಅಲ್ಲ)"
    r"|(?:ग़लत|गलत) (?:था|थी|थे|समझ|सोच)|(?:राय|मन|विचार) बदल|अब (?:\S+ ){0,4}नहीं"
    rf"|{rule('takes_back')}",
    re.IGNORECASE,
)
_WORDS = """nullif(concat_ws(' ', e.payload ->> 'text', e.payload ->> 'note',
  case when e.payload ->> 'preference' = 'answer_language' then null
    else e.payload ->> 'value' end), '')"""


async def resting(conn: Connection, reader_id: UUID, memory_ids: list[UUID]) -> set[UUID]:
    """Those of the memories that a newer statement can have made untrue. A question makes none."""
    if not memory_ids:
        return set()
    waiting = await (
        await conn.execute(
            f"select e.book_id, e.created_at, e.event_type, {_WORDS} as words,"
            " e.payload ->> 'scope' as scope from reader_events e"
            " where e.reader_id = %s and e.author = 'reader' and not e.without_memory"
            " and e.event_type in"
            "  ('REFLECTION_RECORDED', 'ANNOTATION_CREATED', 'PREFERENCE_STATED')"
            " and e.payload ->> 'scope' is distinct from 'session'"
            " and not exists (select 1 from memory_checkpoints c where c.event_id = e.event_id)"
            f" and {_WORDS} is not null order by e.created_at desc limit %s",
            (reader_id, MAX_WAITING),
        )
    ).fetchall()
    if not waiting:
        return set()
    known = await (
        await conn.execute(
            f"select m.id, m.kind, m.book_id, m.text, max(e.created_at) as newest,"
            f" array_remove(array_agg({_WORDS}), null) as words"
            " from memories m join reader_events e on e.event_id = any(m.event_ids)"
            " or e.event_id in (select s.event_id from memory_support s where s.memory_id = m.id)"
            " where m.reader_id = %s and m.id = any(%s) group by m.id",
            (reader_id, memory_ids),
        )
    ).fetchall()
    sentences = [_sentences(row["words"]) for row in waiting]
    texts = {m["id"]: [m["text"], *(w for w in m["words"] if len(w) <= SHORT)] for m in known}
    stems = await _stems(conn, [t for part in (*sentences, *texts.values()) for t in part])
    rest = set()
    for m in known:
        about = set().union(*(stems[t] for t in texts[m["id"]]))
        for row, said in zip(waiting, sentences, strict=True):
            takes_back = bool(_TAKES_BACK.search(nfc(row["words"])))
            # A thought about the story does not change a wish about the answers.
            speaks = m["kind"] != "preference" or row["event_type"] == "PREFERENCE_STATED"
            if (
                (speaks or takes_back)
                and _in_scope(m, row)
                and _same_subject([stems[s] for s in said], about, takes_back)
            ):
                rest.add(m["id"])
    return rest


def _in_scope(memory: dict[str, Any], statement: dict[str, Any]) -> bool:
    """Words about another book change nothing here, and neither do words from before the memory."""
    books = memory["book_id"], statement["book_id"]
    if memory["kind"] == "preference" and statement["event_type"] == "PREFERENCE_STATED":
        # A wish for one book does not end the one for every book, and the other way round.
        same = memory["book_id"] == (statement["book_id"] if statement["scope"] else None)
        return same and statement["created_at"] > memory["newest"]
    return statement["created_at"] > memory["newest"] and (None in books or books[0] == books[1])


def _same_subject(sentences: list[set[str]], known: set[str], takes_back: bool) -> bool:
    least = 1 if takes_back else 2
    return any(sum(_among(word, known) for word in words) >= least for words in sentences)


def _among(word: str, known: set[str]) -> bool:
    """Indian words change at their end, so a common start is enough. English words are stems."""
    if word in known:
        return True
    return word[0] > "\u08ff" and any(
        word[:4] == other[:4] and min(len(word), len(other)) >= 4 for other in known
    )


def _sentences(words: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?।])\s+|\n+", words) if s.strip()]


async def _stems(conn: Connection, texts: list[str]) -> dict[str, set[str]]:
    """The words of substance of each text. The database knows the stems of English words."""
    rows = await (
        await conn.execute(
            "select t.text, tsvector_to_array(to_tsvector('english', t.text)) as stems"
            " from unnest(%s::text[]) as t (text)",
            (list(dict.fromkeys(texts)),),
        )
    ).fetchall()
    return {
        row["text"]: {s for s in row["stems"] if re.fullmatch(r"[a-z][a-z'’-]*", s)} - _EMPTY
        | set(re.findall(r"[\u0900-\u0963\u0966-\u0dff]{3,}", nfc(row["text"])))
        for row in rows
    }
