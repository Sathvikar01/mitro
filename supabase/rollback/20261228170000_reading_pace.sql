-- Undoes 20261228170000_reading_pace.sql. Run it only after the older code is live.
alter table public.companion_settings drop column words_per_minute;
delete from supabase_migrations.schema_migrations where version = '20261228170000';
