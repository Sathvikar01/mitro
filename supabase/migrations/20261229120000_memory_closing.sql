-- Mitro: who closed a memory, and with which words.
--
-- A run reads words later than the reader wrote them. So the time when a row was closed does not
-- say which view is newer. For a closing by a run, the words that caused it count. For a closing by
-- the reader, the moment of it counts, as before.
-- Rows that were closed before this have NULL, and count as closed by the reader.
-- The code before it works with it.

alter table public.memories
  add column closed_by text check (closed_by in ('reader', 'run')),
  add column closed_said_at timestamptz,
  add column closed_event_ids uuid[],
  add constraint closed_by_run check (
    (closed_by is not distinct from 'run') = (closed_said_at is not null)
    and (closed_by is not distinct from 'run') = (closed_event_ids is not null)
    and (closed_event_ids is null or cardinality(closed_event_ids) > 0));
grant update (closed_by, closed_said_at, closed_event_ids) on public.memories to memory_writer;

create or replace function app.check_memory() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  proven integer;
begin
  if tg_op = 'UPDATE' then
    if new.status = 'active' then
      new.closed_by := null;
      new.closed_said_at := null;
      new.closed_event_ids := null;
    end if;
    -- supersedes_id may be cleared when the old row is deleted, and evidence may go. It never
    -- comes. The words never change. The reader can use a withdrawn memory again.
    if to_jsonb(new) - '{status,updated_at,supersedes_id,event_ids,closed_by,closed_said_at,closed_event_ids}'::text[]
         <> to_jsonb(old) - '{status,updated_at,supersedes_id,event_ids,closed_by,closed_said_at,closed_event_ids}'::text[]
       or not new.event_ids <@ old.event_ids
       or cardinality(new.event_ids) > cardinality(old.event_ids)
       or (new.supersedes_id is distinct from old.supersedes_id and new.supersedes_id is not null)
       -- How it was closed is written once, together with the closing.
       or (new.status = old.status
         and (new.closed_by, new.closed_said_at, new.closed_event_ids)
           is distinct from (old.closed_by, old.closed_said_at, old.closed_event_ids))
       or (new.status <> old.status and old.status <> 'active'
         and (old.status, new.status) <> ('retracted', 'active')) then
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
  if new.status <> 'active' or new.closed_by is not null
    or (new.supersedes_id is not null and not exists (
    select 1 from public.memories m
    where m.id = new.supersedes_id and m.reader_id = new.reader_id and m.status = 'superseded'))
  then
    raise exception 'this memory replaces the wrong row' using errcode = 'check_violation';
  end if;
  return new;
end;
$$;
