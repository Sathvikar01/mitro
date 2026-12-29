-- Mitro: a statement that a run could not finish is on record, and it is tried three times only.
--
-- A row stands here from the first failure that the words can cause until a run finishes the
-- statement. An exhausted one is not read again by itself. It has no checkpoint, so it never looks
-- finished. To try it again, delete its row.
-- The code before it works with it, and does not count. It is safe to run it again.
create table if not exists public.memory_waiting (
  event_id uuid primary key references public.reader_events (event_id) on delete cascade,
  reader_id uuid not null references public.profiles (id) on delete cascade,
  run_id uuid references public.memory_runs (id) on delete set null,
  attempts smallint not null default 1 check (attempts between 1 and 3),
  exhausted boolean not null generated always as (attempts >= 3) stored,
  reason text not null check (reason ~ '^[a-z0-9_]{3,60}$'),
  -- Proposals of the last try that nobody decided about, for the whole batch. They are made again.
  unresolved smallint not null default 0 check (unresolved >= 0),
  updated_at timestamptz not null default now()
);
create index if not exists memory_waiting_reader on public.memory_waiting (reader_id);

create or replace function app.check_waiting_words() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  perform app.refuse_words(new.reader_id, array[new.event_id]);
  if exists (select 1 from public.memory_runs r
    where r.id = new.run_id and r.reader_id <> new.reader_id) then
    raise exception 'this run is not of this reader' using errcode = 'insufficient_privilege';
  end if;
  return new;
end;
$$;
drop trigger if exists memory_waiting_words on public.memory_waiting;
create trigger memory_waiting_words before insert or update of event_id, reader_id, run_id
  on public.memory_waiting for each row execute function app.check_waiting_words();

-- A checkpoint says that the statement is finished, whoever writes it: a run, or the reader who
-- ends a memory that came from it.
create or replace function app.stop_waiting() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  delete from public.memory_waiting w where w.event_id = new.event_id;
  return null;
end;
$$;
drop trigger if exists memory_checkpoints_finish on public.memory_checkpoints;
create trigger memory_checkpoints_finish after insert on public.memory_checkpoints
  for each row execute function app.stop_waiting();
revoke execute on function app.check_waiting_words(), app.stop_waiting()
  from public, anon, authenticated;

alter table public.memory_waiting enable row level security;
revoke all on public.memory_waiting from anon, authenticated, memory_writer;
grant select on public.memory_waiting to authenticated;
grant insert, update (attempts, run_id, reason, unresolved, updated_at) on public.memory_waiting
  to memory_writer;
drop policy if exists own_memory_waiting_read on public.memory_waiting;
create policy own_memory_waiting_read on public.memory_waiting for select to authenticated
  using (reader_id = (select auth.uid()));
drop policy if exists write_memory_waiting on public.memory_waiting;
create policy write_memory_waiting on public.memory_waiting for insert to memory_writer
  with check (reader_id = (select auth.uid()));
drop policy if exists count_memory_waiting on public.memory_waiting;
create policy count_memory_waiting on public.memory_waiting for update to memory_writer
  using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()));

-- accepted: written. rejected: decided, and not written. deferred: the memory it was compared with
-- changed, so its statement is read again.
alter table public.memory_proposals drop constraint if exists memory_proposals_outcome_check;
alter table public.memory_proposals add constraint memory_proposals_outcome_check
  check (outcome in ('accepted', 'rejected', 'deferred'));
alter table public.memory_proposals drop constraint if exists memory_proposals_check;
alter table public.memory_proposals add constraint memory_proposals_check
  check ((outcome = 'accepted') = (reason is null));
