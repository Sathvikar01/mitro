-- Undo of 20261227210000_away_messages.sql. Run it by hand, and only after the old code is live:
-- the new code gives an error without these functions. A code rollback alone needs no database
-- change. Undo the later migrations first. Nothing that a reader wrote is lost.
begin;
drop function app.claim_messages(integer);
drop function app.finish_message(uuid, text, text, text, text);
drop function app.due_message(uuid, date, text);
alter table public.deliveries drop column kind, drop column about;
delete from supabase_migrations.schema_migrations where version = '20261227210000';
commit;
