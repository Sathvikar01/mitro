-- Mitro: the exact words behind a memory, with their place in the statement.
--
-- Until now a memory named its statements only. Positions count characters (code points) from 0,
-- and the end is not included. The database compares the words with the statement itself, which
-- never changes. Older memories have no rows here, because their quotes were not kept.
-- The code before it works with it. It is safe to run it again.
create table if not exists public.memory_spans (
  memory_id uuid not null references public.memories (id) on delete cascade,
  event_id uuid not null references public.reader_events (event_id) on delete cascade,
  reader_id uuid not null references public.profiles (id) on delete cascade,
  start_at integer not null check (start_at >= 0),
  end_at integer not null,
  quote text not null,
  primary key (memory_id, event_id, start_at, end_at),
  check (end_at > start_at and char_length(quote) = end_at - start_at)
);
create index if not exists memory_spans_event on public.memory_spans (event_id);
create index if not exists memory_spans_reader on public.memory_spans (reader_id);

-- The reader's own words in a statement. A highlight has none: its words are those of the book.
create or replace function app.own_words(event_type text, payload jsonb) returns text
language sql immutable set search_path = '' as $$
  select case event_type
    when 'QUESTION_ASKED' then payload ->> 'question'
    when 'REFLECTION_RECORDED' then payload ->> 'text'
    when 'ANNOTATION_CREATED' then payload ->> 'note'
    when 'PREFERENCE_STATED' then payload ->> 'value'
    when 'MEMORY_CORRECTED' then payload ->> 'text' end;
$$;

create or replace function app.check_span() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if tg_op = 'UPDATE' then
    raise exception 'the words behind a memory never change' using errcode = 'check_violation';
  end if;
  perform app.refuse_words(new.reader_id, array[new.event_id]);
  if not exists (select 1 from public.memories m
    where m.id = new.memory_id and m.reader_id = new.reader_id
      and (new.event_id = any (m.event_ids) or exists (select 1 from public.memory_support s
        where s.memory_id = m.id and s.event_id = new.event_id))) then
    raise exception 'this statement is not behind this memory' using errcode = 'check_violation';
  end if;
  if not exists (select 1 from public.reader_events e
    where e.event_id = new.event_id and e.author = 'reader'
      and substring(app.own_words(e.event_type, e.payload)
        from new.start_at + 1 for new.end_at - new.start_at) = new.quote) then
    raise exception 'these words are not in the statement' using errcode = 'check_violation';
  end if;
  return new;
end;
$$;
drop trigger if exists memory_spans_check on public.memory_spans;
create trigger memory_spans_check before insert or update on public.memory_spans
  for each row execute function app.check_span();
revoke execute on function app.check_span() from public, anon, authenticated;

alter table public.memory_spans enable row level security;
revoke all on public.memory_spans from anon, authenticated, memory_writer;
grant select on public.memory_spans to authenticated;
grant insert on public.memory_spans to memory_writer;
drop policy if exists own_memory_spans_read on public.memory_spans;
create policy own_memory_spans_read on public.memory_spans for select to authenticated
  using (reader_id = (select auth.uid()));
drop policy if exists write_memory_spans on public.memory_spans;
create policy write_memory_spans on public.memory_spans for insert to memory_writer
  with check (reader_id = (select auth.uid()));
