-- Undo of 20261228090000_more_languages.sql. Run it by hand, and here BEFORE the old code is live: the
-- old code gives an error for a reader who has one of the eight new languages.
-- Those readers get English again. Their briefings and chapter texts in the new languages are deleted.
-- They can be written again. Nothing that a reader wrote is lost.
-- One thing stays: the events of answers in a new language. The old code cannot show their notes.
begin;
update public.profiles set answer_language = 'en', updated_at = now()
  where answer_language not in ('en', 'kn', 'hi');
delete from public.briefings where language not in ('en', 'kn', 'hi');
delete from public.briefing_scenes where language not in ('en', 'kn', 'hi');
delete from public.chapter_recaps where language not in ('en', 'kn', 'hi');
-- A link between two books can have a note of the reader, so it stays.
update public.connections set language = 'en' where language not in ('en', 'kn', 'hi');

alter table public.profiles
  drop constraint profiles_answer_language_check,
  add constraint profiles_answer_language_check check (answer_language in ('en', 'kn', 'hi'));
alter table public.briefings
  drop constraint briefings_language_check,
  add constraint briefings_language_check check (language in ('en', 'kn', 'hi'));
alter table public.briefing_scenes
  drop constraint briefing_scenes_language_check,
  add constraint briefing_scenes_language_check check (language in ('en', 'kn', 'hi'));
alter table public.connections
  drop constraint connections_language_check,
  add constraint connections_language_check check (language in ('en', 'kn', 'hi'));
alter table public.chapter_recaps
  drop constraint chapter_recaps_language_check,
  add constraint chapter_recaps_language_check check (language in ('en', 'kn', 'hi'));
delete from supabase_migrations.schema_migrations where version = '20261228090000';
commit;
