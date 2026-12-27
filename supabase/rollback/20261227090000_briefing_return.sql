-- Undo of 20261227090000_briefing_return.sql. Run it by hand, and only after the old code is live:
-- the new code gives an error without these tables. A code rollback alone needs no database change.
-- It deletes the saved scenes and the "hide for today" marks. Nothing that a reader wrote is lost.
begin;
drop table public.briefing_scenes;
drop table public.briefing_hides;
-- Old code would show a stale briefing as new. The next place or day makes a new one, so these go.
delete from public.briefings where stale;
alter table public.briefings drop column stale, drop column audio_claimed_at;
delete from supabase_migrations.schema_migrations where version = '20261227090000';
commit;
