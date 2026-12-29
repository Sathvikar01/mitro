-- Undoes 20261229131000_deletion_rebuild.sql. Run it only after the older code is live.
-- The marks that say "do not read again" are lost. Their checkpoints stay, so no run reads the
-- statements again.
drop trigger on_auth_user_deleted on auth.users;
drop trigger books_lock on public.books;
drop trigger reader_events_lock on public.reader_events;
drop trigger memories_end_older on public.memories;
drop trigger memories_forget_words on public.memories;
create or replace function app.forget_deleted_evidence() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  delete from public.memory_checkpoints c
  using public.memory_support s, public.memories m, gone g
  where m.reader_id = g.reader_id and m.event_ids @> array[g.event_id] and m.status = 'active'
    and s.memory_id = m.id and c.event_id = s.event_id and c.reader_id = g.reader_id;
  delete from public.memories m using gone g
  where m.reader_id = g.reader_id and m.event_ids @> array[g.event_id];
  return null;
end;
$$;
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
drop function app.lock_memories();
drop function app.end_older_versions();
drop function app.forget_words();
drop function app.read_no_more(uuid[], uuid);
drop function app.ended_by_reader(uuid[]);
drop function app.words_of(uuid[]);
drop index public.memories_closers;
drop index public.memory_checkpoints_memories;
drop index public.memory_checkpoints_reader;
alter table public.memory_checkpoints drop column final;
delete from supabase_migrations.schema_migrations where version = '20261229131000';
