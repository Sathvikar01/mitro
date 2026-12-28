-- Undoes 20261228220000_memory_links.sql. Run it only after the older code is live.
-- The pages stay. Only the links between them and the hidden pairs go.
drop table public.memory_link_hides;
drop table public.memory_links;
delete from supabase_migrations.schema_migrations where version = '20261228220000';
