-- Undo of 20261228120000_audit_fixes.sql. Run it by hand, and only after the old code is live: the new
-- code gives an error without app.release_corrections when a reader deletes a corrected memory.
-- Nothing that a reader wrote is lost.
begin;
drop function app.release_corrections(uuid[]);
create or replace function app.check_memory() returns trigger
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
create or replace function app.hold_payment(
  request uuid, hold numeric, pool numeric, demo uuid, reserve numeric,
  out recent integer, out unfinished integer, out allowed boolean
) language plpgsql security definer set search_path = '' as $$
declare
  me uuid := auth.uid();
  others numeric;
  demo_part numeric;
begin
  if me is null then
    raise exception 'no reader';
  end if;
  -- The lock ends with the transaction. The next request then sees this hold.
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('payment holds', 0));
  delete from public.paid_starts
    where reader_id = me and started_at < pg_catalog.clock_timestamp() - interval '3 minutes';
  insert into public.paid_starts (reader_id, started_at, request_id, hold_inr)
    values (me, pg_catalog.clock_timestamp(), request, greatest(hold, 0));
  select count(*) filter (where s.started_at > pg_catalog.clock_timestamp() - interval '1 minute'),
      count(*) filter (where s.hold_inr > 0 and s.request_id <> request)
    into recent, unfinished from public.paid_starts s where s.reader_id = me;
  select coalesce(sum(c.inr) filter (where c.who is distinct from demo), 0),
      coalesce(sum(c.inr) filter (where c.who = demo), 0)
    into others, demo_part
    from (
      select m.reader_id as who, m.cost_inr as inr from public.model_calls m
        where m.created_at > pg_catalog.now() - interval '1 day'
      union all
      select s.reader_id, s.hold_inr from public.paid_starts s
        where s.started_at > pg_catalog.clock_timestamp() - interval '3 minutes'
    ) as c;
  if demo is null or me = demo then
    allowed := others + demo_part <= pool;
  else
    -- What the demo account used of its own part does not count against the other readers.
    allowed := others + greatest(demo_part - reserve, 0) <= pool - reserve;
  end if;
end;
$$;
delete from supabase_migrations.schema_migrations where version = '20261228120000';
commit;
