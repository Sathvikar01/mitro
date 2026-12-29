-- Mitro: a goal of books for each year. 0 is no goal, the value of every reader before.
-- Streaks, freezes and milestones need no table: the code counts them from reading_sessions and
-- reading_progress each time. The code before it works with it.

alter table public.companion_settings add column yearly_books integer not null default 0
  check (yearly_books between 0 and 366);
