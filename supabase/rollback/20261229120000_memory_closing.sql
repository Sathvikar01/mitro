-- Undoes 20261229120000_memory_closing.sql. Run it only after the older code is live.
-- How a memory was closed is lost. The memories stay.
create or replace function app.check_memory() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  proven integer;
begin
  if tg_op = 'UPDATE' then
    -- supersedes_id may be cleared when the old row is deleted, and evidence may go. It never
    -- comes. The words never change. The reader can use a withdrawn memory again.
    if to_jsonb(new) - '{status,updated_at,supersedes_id,event_ids}'::text[]
         <> to_jsonb(old) - '{status,updated_at,supersedes_id,event_ids}'::text[]
       or not new.event_ids <@ old.event_ids
       or cardinality(new.event_ids) > cardinality(old.event_ids)
       or (new.supersedes_id is distinct from old.supersedes_id and new.supersedes_id is not null)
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
  if new.status <> 'active' or (new.supersedes_id is not null and not exists (
    select 1 from public.memories m
    where m.id = new.supersedes_id and m.reader_id = new.reader_id and m.status = 'superseded'))
  then
    raise exception 'this memory replaces the wrong row' using errcode = 'check_violation';
  end if;
  return new;
end;
$$;
alter table public.memories drop constraint closed_by_run;
alter table public.memories
  drop column closed_by, drop column closed_said_at, drop column closed_event_ids;
delete from supabase_migrations.schema_migrations where version = '20261229120000';
