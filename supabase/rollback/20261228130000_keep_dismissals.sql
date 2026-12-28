-- Undoes 20261228130000_keep_dismissals.sql.
drop trigger memories_keep_dismissals on public.memories;
drop function app.keep_dismissals();
delete from supabase_migrations.schema_migrations where version = '20261228130000';
