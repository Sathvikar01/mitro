-- Mitro: reserve money before a paid call.
--
-- The cost of a call was known only after the call. Requests at the same moment all saw the old
-- sum, so all of them passed the daily limit. Now each request first holds what it may cost.
--   * one lock for the project: requests take their hold one after the other;
--   * a hold ends when the real cost is saved, or after three minutes when the server stopped;
--   * a part of the day can be kept for one demo account. The other readers lose only that part.
-- It only adds. The code before it works with it: app.count_paid_start stays.

alter table public.paid_starts
  add column request_id uuid,
  add column hold_inr numeric(10, 4) not null default 0 check (hold_inr >= 0);

create function app.hold_payment(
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

-- In the same transaction as the real cost, so the sum never has a hole.
create function app.settle_payment(request uuid) returns void
language sql security definer set search_path = '' as $$
  update public.paid_starts set hold_inr = 0
  where reader_id = auth.uid() and request_id = request;
$$;

revoke all on function app.hold_payment(uuid, numeric, numeric, uuid, numeric),
  app.settle_payment(uuid) from public;
grant execute on function app.hold_payment(uuid, numeric, numeric, uuid, numeric),
  app.settle_payment(uuid) to authenticated;
