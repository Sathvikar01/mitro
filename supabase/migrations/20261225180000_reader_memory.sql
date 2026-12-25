-- Serene Reads, Phase 2: persistent memory about the reader.
--
-- Rules this file enforces (the API enforces them first; this is the second lock):
--   * only the role memory_writer may add or change a memory. Ordinary requests can only read;
--   * a memory cites existing events that the same reader wrote. Answers of a model are not
--     evidence, and neither is anything of another reader;
--   * the words of a memory never change. A change is a new row that supersedes the old one, so
--     the id of a memory is also its revision;
--   * when an event is deleted, every memory that cites it is deleted with it.

-- The writer ---------------------------------------------------------------------------
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'memory_writer') then
    create role memory_writer inherit nologin;
  end if;
exception when duplicate_object or unique_violation then null;
end $$;
-- It can do what the reader can do, and also write memories. Row level security still applies.
grant authenticated to memory_writer;
grant memory_writer to serene_api;

-- A correction is a statement of the reader, so it is an event like the others.
alter table public.reader_events drop constraint reader_events_type_author;
alter table public.reader_events add constraint reader_events_type_author check (
  (author = 'reader' and event_type in (
    'BOOK_IMPORTED', 'PASSAGE_HIGHLIGHTED', 'ANNOTATION_CREATED', 'QUESTION_ASKED',
    'TRANSCRIPT_CORRECTED', 'REFLECTION_RECORDED', 'PREFERENCE_STATED', 'MEMORY_CORRECTED'))
  or (author = 'model' and event_type in ('VOICE_TRANSCRIBED', 'EXPLANATION_GENERATED'))
  or (author = 'system' and event_type in (
    'READING_SESSION_STARTED', 'READING_SESSION_ENDED', 'READING_POSITION_UPDATED'))
);

-- Memories -----------------------------------------------------------------------------
create table public.memories (
  id uuid primary key default gen_random_uuid(),
  reader_id uuid not null references public.profiles (id) on delete cascade,
  kind text not null check (kind in ('episodic', 'semantic', 'preference')),
  text text not null check (char_length(text) between 3 and 600),
  event_ids uuid[] not null check (cardinality(event_ids) between 1 and 40),
  -- NULL for a preference: it is about the reader and not about one book.
  book_id uuid references public.books (id) on delete cascade,
  status text not null default 'active' check (status in ('active', 'superseded', 'retracted')),
  supersedes_id uuid unique references public.memories (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  schema_version integer not null default 1 check (schema_version >= 1),
  -- Search index of `text`. It is made from the text and goes away with the row.
  embedding extensions.vector (768)
);
create index memories_reader on public.memories (reader_id, status, updated_at desc);
create index memories_evidence on public.memories using gin (event_ids);

create function app.check_memory() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  proven integer;
begin
  if tg_op = 'UPDATE' then
    -- supersedes_id may be cleared when the old row is deleted. The words never change.
    if to_jsonb(new) - '{status,updated_at,supersedes_id}'::text[]
         <> to_jsonb(old) - '{status,updated_at,supersedes_id}'::text[]
       or (new.supersedes_id is distinct from old.supersedes_id and new.supersedes_id is not null)
       or (new.status <> old.status and old.status <> 'active') then
      raise exception 'a memory cannot be rewritten' using errcode = 'check_violation';
    end if;
    return new;
  end if;
  -- The lock makes a deletion of the evidence wait for this row, or this row for the deletion.
  select count(*) into proven from (
    select 1 from public.reader_events e
    where e.event_id = any (new.event_ids) and e.reader_id = new.reader_id
      and e.event_type in ('QUESTION_ASKED', 'REFLECTION_RECORDED', 'ANNOTATION_CREATED',
        'PASSAGE_HIGHLIGHTED', 'PREFERENCE_STATED', 'MEMORY_CORRECTED')
      and e.payload ->> 'preset' is null
    for key share
  ) as evidence;
  if proven <> cardinality(new.event_ids) then
    raise exception 'the evidence of this memory is not valid' using errcode = 'check_violation';
  end if;
  if new.status <> 'active' or (new.supersedes_id is not null and not exists (
    select 1 from public.memories m
    where m.id = new.supersedes_id and m.reader_id = new.reader_id and m.status = 'superseded'))
  then
    raise exception 'this memory replaces the wrong row' using errcode = 'check_violation';
  end if;
  return new;
end;
$$;
create trigger memories_check before insert or update on public.memories
  for each row execute function app.check_memory();

create function app.forget_deleted_evidence() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  delete from public.memories m using gone g
  where m.reader_id = g.reader_id and m.event_ids @> array[g.event_id];
  return null;
end;
$$;
create trigger reader_events_forget after delete on public.reader_events
  referencing old table as gone
  for each statement execute function app.forget_deleted_evidence();

-- What an answer used ----------------------------------------------------------------------
-- The sentence about the reader stands here and not in the saved answer. So it disappears with
-- its memory, and the answer about the book stays.
create table public.memory_notes (
  explanation_event_id uuid not null references public.reader_events (event_id) on delete cascade,
  memory_id uuid not null references public.memories (id) on delete cascade,
  reader_id uuid not null references public.profiles (id) on delete cascade,
  -- NULL for a preference that shaped the answer and is not mentioned in it.
  note text check (char_length(note) between 1 and 600),
  created_at timestamptz not null default now(),
  primary key (explanation_event_id, memory_id)
);
create index memory_notes_memory on public.memory_notes (memory_id);

-- Consolidation ------------------------------------------------------------------------------
-- These three tables hold ids, counts and reason codes. They hold no words of the reader.
create table public.memory_runs (
  id uuid primary key default gen_random_uuid(),
  reader_id uuid not null references public.profiles (id) on delete cascade,
  status text not null default 'running' check (status in ('running', 'done', 'failed')),
  error_code text,
  prompt_version text,
  events integer not null default 0,
  accepted integer not null default 0,
  rejected integer not null default 0,
  started_at timestamptz not null default now(),
  finished_at timestamptz
);
-- One consolidation at a time for each reader.
create unique index memory_runs_single on public.memory_runs (reader_id) where status = 'running';
create index memory_runs_reader on public.memory_runs (reader_id, started_at desc);

-- An event with a row here was read by a completed run. It is never read again.
create table public.memory_checkpoints (
  event_id uuid primary key references public.reader_events (event_id) on delete cascade,
  reader_id uuid not null references public.profiles (id) on delete cascade,
  run_id uuid references public.memory_runs (id) on delete set null,
  processed_at timestamptz not null default now()
);

create table public.memory_proposals (
  id uuid primary key default gen_random_uuid(),
  reader_id uuid not null references public.profiles (id) on delete cascade,
  run_id uuid not null references public.memory_runs (id) on delete cascade,
  action text not null check (action in ('add', 'update', 'retract', 'unknown')),
  kind text check (kind in ('episodic', 'semantic', 'preference')),
  outcome text not null check (outcome in ('accepted', 'rejected')),
  reason text check (reason ~ '^[a-z_]{3,40}$'),
  memory_id uuid references public.memories (id) on delete set null,
  created_at timestamptz not null default now(),
  check ((outcome = 'rejected') = (reason is not null))
);
create index memory_proposals_run on public.memory_proposals (run_id);

-- Access ---------------------------------------------------------------------------------------
do $$
declare
  name text;
begin
  foreach name in array array['memories', 'memory_notes', 'memory_runs', 'memory_checkpoints',
    'memory_proposals'] loop
    execute format('alter table public.%I enable row level security', name);
    execute format('revoke all on public.%I from anon, authenticated', name);
    execute format('grant select on public.%I to authenticated', name);
    execute format('create policy %I on public.%I for select to authenticated'
      ' using (reader_id = (select auth.uid()))', 'own_' || name || '_read', name);
    execute format('grant insert on public.%I to memory_writer', name);
  end loop;
end $$;

create policy write_memories on public.memories for insert to memory_writer with check (
  reader_id = (select auth.uid()) and (book_id is null or app.can_read_book(book_id)));
grant update (status, updated_at) on public.memories to memory_writer;
create policy close_memories on public.memories for update to memory_writer
  using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()));
grant delete on public.memories to memory_writer;
create policy delete_memories on public.memories for delete to memory_writer
  using (reader_id = (select auth.uid()));

-- A foreign key does not look at the owner, so these policies do.
create policy write_memory_notes on public.memory_notes for insert to memory_writer with check (
  reader_id = (select auth.uid())
  and exists (select 1 from public.memories m
    where m.id = memory_id and m.reader_id = (select auth.uid()))
  and exists (select 1 from public.reader_events e
    where e.event_id = explanation_event_id and e.reader_id = (select auth.uid())));
create policy write_memory_checkpoints on public.memory_checkpoints for insert to memory_writer
  with check (reader_id = (select auth.uid()) and exists (select 1 from public.reader_events e
    where e.event_id = memory_checkpoints.event_id and e.reader_id = (select auth.uid())));
create policy write_memory_proposals on public.memory_proposals for insert to memory_writer
  with check (reader_id = (select auth.uid()));
create policy write_memory_runs on public.memory_runs for insert to memory_writer
  with check (reader_id = (select auth.uid()));
grant update (status, error_code, accepted, rejected, finished_at) on public.memory_runs
  to memory_writer;
create policy close_memory_runs on public.memory_runs for update to memory_writer
  using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()));

revoke execute on function app.check_memory() from public, anon, authenticated;
revoke execute on function app.forget_deleted_evidence() from public, anon, authenticated;
