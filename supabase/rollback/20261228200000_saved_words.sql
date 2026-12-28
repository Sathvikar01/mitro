-- Undoes 20261228200000_saved_words.sql. Run it only after the older code is live.
-- The saved memories stay. The older code shows them like every other thought of the reader.
drop policy name_memory_checkpoints on public.memory_checkpoints;
revoke update (memory_ids) on public.memory_checkpoints from memory_writer;
delete from supabase_migrations.schema_migrations where version = '20261228200000';
