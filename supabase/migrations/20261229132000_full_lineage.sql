-- Mitro: a memory names all its sources.
--
-- Each new version keeps the sources of the older one. The limit was 40, and the code cut off the
-- oldest ones, so their deletion did not reach the memory. One run reads at most 24 statements. 400
-- is more than 16 full runs that all change one memory, and it is 6.4 kB of ids in a row. Above
-- it the code refuses the change. It never cuts.
-- The code before it works with it. It is safe to run it again.
alter table public.memories drop constraint if exists memories_event_ids_check;
alter table public.memories add constraint memories_event_ids_check
  check (cardinality(event_ids) between 1 and 400);
