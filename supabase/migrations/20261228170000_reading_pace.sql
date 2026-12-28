-- Mitro: how fast a reader reads, for the stop of a plan and the time that is left.
-- Every plan counted with 180 words a minute. That stays the pace of a reader who sets none.
-- The code before it works with it.

alter table public.companion_settings add column words_per_minute integer not null default 180
  check (words_per_minute between 60 and 400);
