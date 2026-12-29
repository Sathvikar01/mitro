-- Undoes 20261229141000_memory_waiting.sql. Run it only after the older code is live.
-- Which statements failed is lost. They have no checkpoint, so the older code reads them again.
drop trigger memory_checkpoints_finish on public.memory_checkpoints;
drop table public.memory_waiting;
drop function app.stop_waiting();
drop function app.check_waiting_words();
delete from public.memory_proposals where outcome in ('deferred', 'unresolved');
alter table public.memory_proposals drop constraint memory_proposals_outcome_check;
alter table public.memory_proposals add constraint memory_proposals_outcome_check
  check (outcome in ('accepted', 'rejected'));
alter table public.memory_proposals drop constraint memory_proposals_check;
alter table public.memory_proposals add constraint memory_proposals_check
  check ((outcome = 'rejected') = (reason is not null));
delete from supabase_migrations.schema_migrations where version = '20261229141000';
