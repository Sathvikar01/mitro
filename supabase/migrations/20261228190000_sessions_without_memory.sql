-- Mitro: a reading session that Mitro keeps out of the memory.
-- Each event of such a session carries the mark itself, from the moment it is written. So a later
-- run, a reminder or a new session can never take it in. History still shows it.
-- The code before it works with it, but does not know the mark. Run it before the new code is live.

alter table public.reading_sessions add column without_memory boolean not null default false;
alter table public.reader_events add column without_memory boolean not null default false;
