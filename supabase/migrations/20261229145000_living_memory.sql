-- Mitro: memories that grow between the visits of a reader.
--
-- A look back can now compare the memories of several books, and its suggestions are shown. A
-- suggestion is a link between memories and never changes one of them: it goes with its proof.
-- `memory_moments` keeps where an earlier thought of the reader belonged to the page they reached.
-- The schedule can ask which readers have words that no run has read. The code before it works with it.

-- Without a book, a review compares memories of different books.
alter table public.memory_reviews alter column book_id drop not null;
drop policy write_memory_reviews on public.memory_reviews;
create policy write_memory_reviews on public.memory_reviews for insert to memory_writer
  with check (reader_id = (select auth.uid()) and (book_id is null or app.can_read_book(book_id)));

drop policy write_memory_suggestion_sources on public.memory_suggestion_sources;
create policy write_memory_suggestion_sources on public.memory_suggestion_sources
  for insert to memory_writer with check (
    reader_id = (select auth.uid())
    and exists (select 1 from public.memory_suggestions s
      join public.memory_reviews r on r.id = s.review_id
      join public.memories m on m.id = memory_id
        and (r.book_id is null or m.book_id = r.book_id)
      where s.id = suggestion_id and s.reader_id = (select auth.uid())
        and m.reader_id = (select auth.uid()) and m.status = 'active'
        and (m.event_ids @> array[memory_suggestion_sources.event_id]
          or exists (select 1 from public.memory_support p
            where p.memory_id = m.id and p.event_id = memory_suggestion_sources.event_id)))
    and exists (select 1 from public.reader_events e
      where e.event_id = memory_suggestion_sources.event_id and e.reader_id = (select auth.uid())
        and e.author = 'reader' and not e.without_memory));

-- The reader has seen it, or said that it is not right. A dismissed one stays, so that the same
-- memories are not suggested again.
alter table public.memory_suggestions
  add column seen_at timestamptz,
  add column dismissed_at timestamptz;
grant update (seen_at, dismissed_at) on public.memory_suggestions to authenticated;
create policy answer_memory_suggestions on public.memory_suggestions for update to authenticated
  using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()));

-- One look at a place in a book: does something that the reader said before belong here? Without a
-- memory, nothing did, and the place is not paid for again.
create table public.memory_moments (
  id uuid primary key default gen_random_uuid(),
  reader_id uuid not null references public.profiles (id) on delete cascade,
  book_id uuid not null references public.books (id) on delete cascade,
  session_id uuid references public.reading_sessions (id) on delete set null,
  seq integer not null check (seq > 0),
  memory_id uuid references public.memories (id) on delete cascade,
  passage_id uuid references public.passages (id) on delete cascade,
  relation text check (relation in ('answers', 'echoes', 'against')),
  -- Exact words of the book, never a sentence of the model.
  quote text check (char_length(quote) between 3 and 400),
  created_at timestamptz not null default clock_timestamp(),
  dismissed_at timestamptz,
  check ((memory_id is null) = (relation is null) and (memory_id is null) = (quote is null)
    and (memory_id is null) = (passage_id is null))
);
create index memory_moments_place on public.memory_moments (reader_id, book_id, seq);
create index memory_moments_memory on public.memory_moments (memory_id);
create index memory_moments_book on public.memory_moments (book_id);
create index memory_moments_passage on public.memory_moments (passage_id);
create index memory_moments_session on public.memory_moments (session_id);

alter table public.memory_moments enable row level security;
revoke all on public.memory_moments from anon, authenticated;
grant select, delete on public.memory_moments to authenticated;
grant update (dismissed_at) on public.memory_moments to authenticated;
grant insert on public.memory_moments to memory_writer;
create policy own_memory_moments_read on public.memory_moments for select to authenticated
  using (reader_id = (select auth.uid()));
create policy answer_memory_moments on public.memory_moments for update to authenticated
  using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()));
create policy delete_memory_moments on public.memory_moments for delete to authenticated
  using (reader_id = (select auth.uid()));
-- Only a memory in use, and only a page that the reader has reached.
create policy write_memory_moments on public.memory_moments for insert to memory_writer
  with check (
    reader_id = (select auth.uid()) and app.can_read_book(book_id)
    and exists (select 1 from public.reading_progress r where r.reader_id = (select auth.uid())
      and r.book_id = memory_moments.book_id and r.furthest_seq >= memory_moments.seq)
    and (memory_id is null or exists (select 1 from public.memories m
      where m.id = memory_id and m.reader_id = (select auth.uid()) and m.status = 'active'))
    and (passage_id is null or exists (select 1 from public.passages p
      where p.id = passage_id and p.book_id = memory_moments.book_id
        and p.seq <= memory_moments.seq)));

-- Off: Mitro reads the reader's words only while they use the app.
alter table public.companion_settings
  add column dreams_enabled boolean not null default true;

-- When the schedule last thought about the words of a reader. Only the function below uses it.
create table public.dream_turns (
  reader_id uuid primary key references public.profiles (id) on delete cascade,
  claimed_at timestamptz not null default clock_timestamp()
);
alter table public.dream_turns enable row level security;
revoke all on public.dream_turns from anon, authenticated;

-- Readers who left 20 minutes ago or more, with words that no run has read or with memories that
-- are newer than their last turn. At most one turn in six hours, so a failure cannot cost much.
create function app.claim_dreams(most integer) returns table (reader uuid)
language sql security definer set search_path = '' as $$
  insert into public.dream_turns as t (reader_id)
  select p.id from public.profiles p
  left join public.dream_turns d on d.reader_id = p.id
  left join public.companion_settings c on c.reader_id = p.id
  where coalesce(c.dreams_enabled, true)
    and (d.claimed_at is null or d.claimed_at < now() - interval '6 hours')
    and not exists (select 1 from public.reading_sessions s where s.reader_id = p.id
      and s.last_activity_at > now() - interval '20 minutes')
    and (exists (select 1 from public.reader_events e
        left join public.memory_waiting w on w.event_id = e.event_id
        where e.reader_id = p.id and e.author = 'reader' and not e.without_memory
          and e.event_type in ('QUESTION_ASKED', 'REFLECTION_RECORDED', 'ANNOTATION_CREATED',
            'PASSAGE_HIGHLIGHTED', 'PREFERENCE_STATED')
          and e.payload ->> 'preset' is null and e.payload ->> 'scope' is distinct from 'session'
          and w.exhausted is not true
          and not exists (select 1 from public.memory_checkpoints k where k.event_id = e.event_id))
      or exists (select 1 from public.memories m where m.reader_id = p.id and m.status = 'active'
        and m.kind <> 'preference' and m.updated_at > coalesce(d.claimed_at, '-infinity')))
  order by d.claimed_at nulls first, p.id limit least(most, 20)
  on conflict (reader_id) do update set claimed_at = clock_timestamp()
    where t.claimed_at < now() - interval '6 hours'
  returning t.reader_id;
$$;
revoke all on function app.claim_dreams(integer) from public, anon, authenticated;
grant execute on function app.claim_dreams(integer) to companion_service;
