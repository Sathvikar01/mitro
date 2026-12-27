-- Undoes 20261227170000_connection_answers.sql. Run it only after the older code is live.
alter table public.connection_checks drop column answers;
delete from supabase_migrations.schema_migrations where version = '20261227170000';
