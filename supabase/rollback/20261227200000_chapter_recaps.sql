-- Undo of 20261227200000_chapter_recaps.sql. Run it by hand, and only after the old code is live:
-- the new code gives an error without this table. A code rollback alone needs no database change.
-- It deletes the saved chapter texts. They can be written again. Nothing that a reader wrote is lost.
begin;
drop table public.chapter_recaps;
delete from supabase_migrations.schema_migrations where version = '20261227200000';
commit;
