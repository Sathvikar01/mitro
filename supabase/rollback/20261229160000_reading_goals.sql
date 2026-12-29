-- Undoes 20261229160000_reading_goals.sql. Run it only after the older code is live.
-- The yearly goals of the readers are lost. Streaks and milestones stay: they have no table.
alter table public.companion_settings drop column yearly_books;
delete from supabase_migrations.schema_migrations where version = '20261229160000';
