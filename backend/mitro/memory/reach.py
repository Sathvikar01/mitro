"""How far into a book the words of a reader can look. Shared by everything that has a limit."""

from __future__ import annotations

# How far into the book the words of the event `e` can look, with its passage `p`. A note on page 1
# can tell the end, when the reader wrote it later. So the place of the reader at that time counts
# too. A question keeps its own limit, and its marked words can cover more passages.
REACH = """greatest(
  case when p.book_id = %(book)s then p.seq + length(coalesce(e.payload ->> 'selection', ''))
    - length(replace(coalesce(e.payload ->> 'selection', ''), e'\\n', '')) end,
  coalesce(case when e.book_id = %(book)s then (e.payload ->> 'furthest_seq')::int end,
    (select (r.payload ->> 'furthest_seq')::int from reader_events r
      where r.reader_id = e.reader_id and r.book_id = %(book)s
        and r.event_type = 'READING_POSITION_UPDATED' and r.created_at <= e.created_at
      order by r.created_at desc limit 1)))"""

# Every statement behind the memory `m`: those that it was made from, and those that say it again.
STATEMENTS = """(m.event_ids || array(
  select u.event_id from memory_support u where u.memory_id = m.id))"""
