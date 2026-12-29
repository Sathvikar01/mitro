-- Undoes 20261229170000_error_alerts.sql. Run it only after the older code is live.
-- Only the records of server errors are lost.
drop function app.live_problems();
drop function app.record_server_error(text, text);
drop table public.server_errors;
delete from supabase_migrations.schema_migrations where version = '20261229170000';
