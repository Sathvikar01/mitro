-- Mitro: eight more languages. Now a reader can choose each language that Sarvam can chat in, hear,
-- translate and speak: Telugu, Tamil, Malayalam, Marathi, Bengali, Gujarati, Punjabi and Odia.
--
-- The codes are the ones of ISO 639-1, so Odia is `or` here and `od-IN` only for Sarvam.
-- The list is also in backend/mitro/languages/__init__.py. A test compares the two.
-- It only allows more. The code before it works with it.

alter table public.profiles
  drop constraint profiles_answer_language_check,
  add constraint profiles_answer_language_check check (answer_language in
    ('en', 'kn', 'hi', 'te', 'ta', 'ml', 'mr', 'bn', 'gu', 'pa', 'or'));

alter table public.briefings
  drop constraint briefings_language_check,
  add constraint briefings_language_check check (language in
    ('en', 'kn', 'hi', 'te', 'ta', 'ml', 'mr', 'bn', 'gu', 'pa', 'or'));

alter table public.briefing_scenes
  drop constraint briefing_scenes_language_check,
  add constraint briefing_scenes_language_check check (language in
    ('en', 'kn', 'hi', 'te', 'ta', 'ml', 'mr', 'bn', 'gu', 'pa', 'or'));

alter table public.connections
  drop constraint connections_language_check,
  add constraint connections_language_check check (language in
    ('en', 'kn', 'hi', 'te', 'ta', 'ml', 'mr', 'bn', 'gu', 'pa', 'or'));

alter table public.chapter_recaps
  drop constraint chapter_recaps_language_check,
  add constraint chapter_recaps_language_check check (language in
    ('en', 'kn', 'hi', 'te', 'ta', 'ml', 'mr', 'bn', 'gu', 'pa', 'or'));
