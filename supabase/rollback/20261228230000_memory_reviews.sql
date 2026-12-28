-- Undoes 20261228230000_memory_reviews.sql. Run it only after the older code is live.
-- The memories and the statements stay. Only the reviews and their suggestions go.
drop table public.memory_suggestion_sources;
drop function app.forget_suggestions();
drop table public.memory_suggestions;
drop table public.memory_reviews;
delete from supabase_migrations.schema_migrations where version = '20261228230000';
