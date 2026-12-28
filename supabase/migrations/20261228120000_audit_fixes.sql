-- Mitro: two corrections of rules that the database enforces.
--
--   * A reader deletes an old version of a memory. The correction behind it goes too, because it holds
--     the words. A newer version named that correction as evidence, so it was deleted with it. Now it
--     lets go of the correction first and stays, when it has other evidence.
--   * The cost of a deleted account still counts for the limit of the day when there is no demo account.
-- The code before it works with it.

create or replace function app.check_memory() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  proven integer;
begin
  if tg_op = 'UPDATE' then
    -- supersedes_id may be cleared when the old row is deleted, and evidence may go. It never
    -- comes. The words never change.
    if to_jsonb(new) - '{status,updated_at,supersedes_id,event_ids}'::text[]
         <> to_jsonb(old) - '{status,updated_at,supersedes_id,event_ids}'::text[]
       or not new.event_ids <@ old.event_ids
       or cardinality(new.event_ids) > cardinality(old.event_ids)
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

-- The writer still has no right to change the evidence. It can only let go of corrections.
-- A memory without other evidence keeps them, and goes with them.
create function app.release_corrections(corrections uuid[]) returns void
language sql security definer set search_path = '' as $$
  update public.memories m set event_ids = rest.ids
  from (
    select o.id, array_agg(e.id order by e.place) as ids
    from public.memories o, unnest(o.event_ids) with ordinality as e (id, place)
    where o.reader_id = auth.uid() and o.event_ids && corrections
      and not exists (select 1 from public.reader_events c
        where c.event_id = e.id and c.event_id = any (corrections)
          and c.reader_id = o.reader_id and c.event_type = 'MEMORY_CORRECTED')
    group by o.id
  ) as rest
  where m.id = rest.id;
$$;
revoke all on function app.release_corrections(uuid[]) from public;
grant execute on function app.release_corrections(uuid[]) to memory_writer;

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
  -- A call of a deleted account has no reader. Without a demo account, NULL is not that account.
  select coalesce(sum(c.inr) filter (where demo is null or c.who is distinct from demo), 0),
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
