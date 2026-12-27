-- Mitro, Phase 6.3: a briefing that is worth coming back to.
--
-- Rules this file enforces:
--   * the part of a briefing that costs money is written once for each reader and place;
--   * two requests at the same time do not both pay: the row is the claim;
--   * a reader can hide the briefing of a book for one day.
-- It only adds. The code before it works with it.

create table public.briefing_scenes (
  reader_id uuid not null references public.profiles (id) on delete cascade,
  book_id uuid not null references public.books (id) on delete cascade,
  -- The last passage that the scene may tell about. Never after what the reader has read.
  place integer not null check (place >= 1),
  language text not null check (language in ('en', 'kn', 'hi')),
  prompt_version text not null,
  state text not null default 'writing' check (state in ('writing', 'ready', 'failed')),
  attempts integer not null default 1 check (attempts >= 1),
  -- {scene, quotes: [{seq, quote}], question}
  content jsonb check (jsonb_typeof(content) = 'object' and pg_column_size(content) < 16384),
  claimed_at timestamptz not null default now(),
  primary key (reader_id, book_id, place, language, prompt_version),
  check ((state = 'ready') = (content is not null))
);

create table public.briefing_hides (
  reader_id uuid not null references public.profiles (id) on delete cascade,
  book_id uuid not null references public.books (id) on delete cascade,
  local_date date not null,
  primary key (reader_id, book_id, local_date)
);

-- The claim of the audio. Without it, two open tabs pay for the same speech.
alter table public.briefings add column audio_claimed_at timestamptz;
grant update (audio_claimed_at) on public.briefings to authenticated;

-- A new plan or a new daily time makes the briefing old. The row stays, because it also remembers
-- which question and which memory the reader has heard.
alter table public.briefings add column stale boolean not null default false;
grant update (stale) on public.briefings to authenticated;

do $$
declare
  name text;
begin
  foreach name in array array['briefing_scenes', 'briefing_hides'] loop
    execute format('alter table public.%I enable row level security', name);
    execute format('revoke all on public.%I from anon, authenticated', name);
    execute format('create policy %I on public.%I for all to authenticated'
      ' using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()))',
      'own_' || name, name);
    -- A foreign key does not look at the owner of the book, so this policy does.
    execute format('create policy %I on public.%I as restrictive for insert to authenticated'
      ' with check (app.can_read_book(book_id))', 'own_book_' || name, name);
  end loop;
end $$;
grant select, insert, delete on public.briefing_scenes, public.briefing_hides to authenticated;
grant update (state, attempts, content, claimed_at) on public.briefing_scenes to authenticated;
