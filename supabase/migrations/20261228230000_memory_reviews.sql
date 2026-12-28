-- Mitro: a look back at the memories of earlier sessions, that only makes suggestions.
--
-- A run reads the memories of one reader and one book that are new since the last finished run, and
-- the ones closest to them. It writes down which of them may repeat an idea, say the same or not fit
-- together. It changes no memory, no correction and no checkpoint, and no page shows it yet.
-- The code before it works with it.

create table public.memory_reviews (
  id uuid primary key default gen_random_uuid(),
  reader_id uuid not null references public.profiles (id) on delete cascade,
  book_id uuid not null references public.books (id) on delete cascade,
  status text not null default 'running' check (status in ('running', 'done', 'failed')),
  error_code text,
  prompt_version text,
  -- The new or changed memories that a finished run has read. The id of a memory is its revision, so
  -- this is exact. A time is not: a memory can be committed after one with a later time.
  read_ids uuid[] not null default '{}',
  shown integer not null default 0,
  suggested integer not null default 0,
  rejected integer not null default 0,
  -- Not the start of the transaction. That can be before a change that this run has read.
  started_at timestamptz not null default clock_timestamp(),
  finished_at timestamptz
);
-- One review at a time for each reader.
create unique index memory_reviews_single on public.memory_reviews (reader_id)
  where status = 'running';
create index memory_reviews_reader on public.memory_reviews (reader_id, started_at desc);
create index memory_reviews_book on public.memory_reviews (book_id);

-- A suggestion counts only while each of its memories is active. One that the reader sets aside can
-- come back, so closing a memory deletes nothing here.
create table public.memory_suggestions (
  id uuid primary key default gen_random_uuid(),
  reader_id uuid not null references public.profiles (id) on delete cascade,
  review_id uuid not null references public.memory_reviews (id) on delete cascade,
  kind text not null check (kind in ('repeat', 'duplicate', 'conflict')),
  -- A sentence of the model. It can repeat the words of the reader.
  reason text not null check (char_length(reason) between 8 and 240),
  created_at timestamptz not null default now()
);
create index memory_suggestions_review on public.memory_suggestions (review_id);
create index memory_suggestions_reader on public.memory_suggestions (reader_id, created_at desc);

-- The memories of a suggestion, and each statement behind them that the model has read.
create table public.memory_suggestion_sources (
  suggestion_id uuid not null references public.memory_suggestions (id) on delete cascade,
  memory_id uuid not null references public.memories (id) on delete cascade,
  event_id uuid not null references public.reader_events (event_id) on delete cascade,
  reader_id uuid not null references public.profiles (id) on delete cascade,
  primary key (suggestion_id, memory_id, event_id)
);
create index memory_suggestion_sources_memory on public.memory_suggestion_sources (memory_id);
create index memory_suggestion_sources_event on public.memory_suggestion_sources (event_id);
create index memory_suggestion_sources_reader on public.memory_suggestion_sources (reader_id);

-- When a memory or a statement goes, the whole suggestion goes, because its reason can repeat it.
create function app.forget_suggestions() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  delete from public.memory_suggestions s using gone g where s.id = g.suggestion_id;
  return null;
end;
$$;
create trigger memory_suggestion_sources_forget after delete on public.memory_suggestion_sources
  referencing old table as gone
  for each statement execute function app.forget_suggestions();
revoke execute on function app.forget_suggestions() from public, anon, authenticated;

do $$
declare
  name text;
begin
  foreach name in array array['memory_reviews', 'memory_suggestions', 'memory_suggestion_sources']
  loop
    execute format('alter table public.%I enable row level security', name);
    execute format('revoke all on public.%I from anon, authenticated', name);
    execute format('grant select on public.%I to authenticated', name);
    execute format('create policy %I on public.%I for select to authenticated'
      ' using (reader_id = (select auth.uid()))', 'own_' || name || '_read', name);
    execute format('grant insert on public.%I to memory_writer', name);
  end loop;
end;
$$;

create policy write_memory_reviews on public.memory_reviews for insert to memory_writer
  with check (reader_id = (select auth.uid()) and app.can_read_book(book_id));
grant update (status, error_code, read_ids, suggested, rejected, finished_at)
  on public.memory_reviews to memory_writer;
create policy close_memory_reviews on public.memory_reviews for update to memory_writer
  using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()));
-- A row names a book, so it goes when the reader deletes the history of that book.
grant delete on public.memory_reviews to authenticated;
create policy delete_memory_reviews on public.memory_reviews for delete to authenticated
  using (reader_id = (select auth.uid()));

create policy write_memory_suggestions on public.memory_suggestions for insert to memory_writer
  with check (reader_id = (select auth.uid()) and exists (select 1 from public.memory_reviews r
    where r.id = review_id and r.reader_id = (select auth.uid()) and r.status = 'running'));
-- An active memory of the same reader and book, and a statement that this memory comes from.
create policy write_memory_suggestion_sources on public.memory_suggestion_sources
  for insert to memory_writer with check (
    reader_id = (select auth.uid())
    and exists (select 1 from public.memory_suggestions s
      join public.memory_reviews r on r.id = s.review_id
      join public.memories m on m.id = memory_id and m.book_id = r.book_id
      where s.id = suggestion_id and s.reader_id = (select auth.uid())
        and m.reader_id = (select auth.uid()) and m.status = 'active'
        and (m.event_ids @> array[memory_suggestion_sources.event_id]
          or exists (select 1 from public.memory_support p
            where p.memory_id = m.id and p.event_id = memory_suggestion_sources.event_id)))
    and exists (select 1 from public.reader_events e
      where e.event_id = memory_suggestion_sources.event_id and e.reader_id = (select auth.uid())
        and e.author = 'reader' and not e.without_memory));
