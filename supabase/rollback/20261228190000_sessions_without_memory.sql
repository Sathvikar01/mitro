-- Undoes 20261228190000_sessions_without_memory.sql. Run it only after the older code is live.
-- The older code reads each waiting event. So this deletes the words of the sessions without memory
-- that no run may see. Without this, the next run would learn from them.
delete from public.reader_events where without_memory and author = 'reader';
alter table public.reader_events drop column without_memory;
alter table public.reading_sessions drop column without_memory;
delete from supabase_migrations.schema_migrations where version = '20261228190000';
