-- Mitro: the story so far, up to the page that the reader has read.
--
-- Rules this file enforces:
--   * the text of one part of a book is written once for each reader and language;
--   * two requests at the same time do not both pay: the row is the claim;
--   * no text can tell about a passage after the furthest page of the reader.
-- It only adds. The code before it works with it.

create table public.chapter_recaps (
  reader_id uuid not null references public.profiles (id) on delete cascade,
  book_id uuid not null references public.books (id) on delete cascade,
  -- The passages that the text tells about: a chapter, or a piece of a long or open one.
  first_seq integer not null check (first_seq >= 1),
  last_seq integer not null,
  language text not null check (language in ('en', 'kn', 'hi')),
  prompt_version text not null,
  state text not null default 'writing' check (state in ('writing', 'ready', 'failed')),
  -- In the last 24 hours.
  attempts integer not null default 1 check (attempts >= 1),
  -- {text, quotes: [{seq, quote}]}
  content jsonb check (jsonb_typeof(content) = 'object' and pg_column_size(content) < 16384),
  claimed_at timestamptz not null default now(),
  primary key (reader_id, book_id, last_seq, language, prompt_version),
  check (last_seq >= first_seq),
  check ((state = 'ready') = (content is not null))
);

alter table public.chapter_recaps enable row level security;
revoke all on public.chapter_recaps from anon, authenticated;
create policy own_chapter_recaps on public.chapter_recaps for all to authenticated
  using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()));
create policy own_recap_sources on public.chapter_recaps as restrictive for insert to authenticated
  with check (app.can_read_book(book_id) and exists (
    select 1 from public.reading_progress r where r.reader_id = (select auth.uid())
      and r.book_id = chapter_recaps.book_id and r.furthest_seq >= last_seq));
grant select, insert, delete on public.chapter_recaps to authenticated;
grant update (state, attempts, content, claimed_at) on public.chapter_recaps to authenticated;
