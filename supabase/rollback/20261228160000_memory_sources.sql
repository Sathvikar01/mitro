-- Undoes 20261228160000_memory_sources.sql. Run it only after the older code is live.
alter table public.memory_checkpoints drop column memory_ids;
delete from supabase_migrations.schema_migrations where version = '20261228160000';
