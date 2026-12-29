-- Undoes 20261229140000_memory_spans.sql. Run it only after the older code is live.
-- The places of the quotes are lost. The memories and the statements stay.
drop table public.memory_spans;
drop function app.check_span();
drop function app.own_words(text, jsonb);
delete from supabase_migrations.schema_migrations where version = '20261229140000';
