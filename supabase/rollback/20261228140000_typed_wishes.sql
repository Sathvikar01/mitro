-- Undoes 20261228140000_typed_wishes.sql. Run it only after the older code is live.
alter table public.memories drop column typed;
delete from supabase_migrations.schema_migrations where version = '20261228140000';
