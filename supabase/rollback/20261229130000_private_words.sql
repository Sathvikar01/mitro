-- Undoes 20261229130000_private_words.sql. Run it only after the older code is live.
-- The marks that the database set stay.
alter table public.model_calls drop constraint model_calls_cost;
drop trigger memories_closing on public.memories;
drop trigger memory_checkpoints_private on public.memory_checkpoints;
drop trigger memory_support_private on public.memory_support;
drop trigger memories_private on public.memories;
drop trigger reading_sessions_private on public.reading_sessions;
drop trigger reader_events_private on public.reader_events;
drop function app.check_closing_words();
drop function app.refuse_private_words();
drop function app.refuse_words(uuid, uuid[]);
drop function app.keep_private_session();
drop function app.mark_private_event();
delete from supabase_migrations.schema_migrations where version = '20261229130000';
