-- Undoes 20261228210000_memory_pins.sql. Run it only after the older code is live.
-- The wishes stay. Only the pins and their order go.
drop table public.memory_pins;
delete from supabase_migrations.schema_migrations where version = '20261228210000';
