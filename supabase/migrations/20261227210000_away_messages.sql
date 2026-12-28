-- Mitro: a message that fits how long the reader is away.
--
-- Before, a reader who stopped reading got almost the same briefing on four days, then nothing.
-- Rules this file enforces:
--   * one scheduled message for each reader and local day, as before;
--   * after the first day away, a message comes only on day 3, 7 and 14, and each step only once.
--     When a step was missed, it comes on the next day. After the last step Mitro is silent until
--     the reader comes back;
--   * days are the days of the calendar of the reader, not periods of 24 hours.
-- It only adds. The code before it works with it: app.claim_deliveries and app.finish_delivery
-- stay. A later migration can drop them.

alter table public.deliveries
  add column kind text not null default 'briefing' check (kind ~ '^[a-z]{3,20}$'),
  -- What the message was about, so that it does not come twice. For 'away': the step. Never text.
  add column about text check (char_length(about) between 1 and 80);

-- Which message fits this reader today. No row: Mitro has nothing to say.
create function app.due_message(target uuid, today date, zone text)
returns table (kind text, about text)
language plpgsql stable security definer set search_path = '' as $$
declare
  last_read timestamptz;
  away integer;
  step text;
begin
  select max(p.updated_at) into last_read from public.reading_progress p
    where p.reader_id = target;
  -- A reader who read in the last three hours needs no message.
  if last_read is null or last_read > now() - interval '3 hours' then
    return;
  end if;
  away := today - (last_read at time zone zone)::date;
  if not exists (select 1 from public.reading_progress p
    where p.reader_id = target and p.completed_at is null) then
    return;
  end if;
  if away <= 1 then
    return query select 'briefing', null::text;
    return;
  end if;
  step := case when away >= 14 then '14' when away >= 7 then '7' when away >= 3 then '3' end;
  if step is not null and not exists (select 1 from public.deliveries d
    where d.reader_id = target and d.kind = 'away' and d.about = step
      and d.status in ('sent', 'unknown') and d.created_at > last_read) then
    return query select 'away', step;
  end if;
end;
$$;

-- The readers whose hour has come. The insert is the claim: a second run finds nothing.
create function app.claim_messages(most integer)
returns table (delivery_id uuid, reader uuid, chat bigint, day date, kind text, about text)
language plpgsql security definer set search_path = '' as $$
begin
  return query
  -- One bad time zone must not stop the others, so it is removed before any time is computed.
  with known as materialized (
    select z.name from pg_catalog.pg_timezone_names z
  ), wanted as materialized (
    select s.reader_id, s.brief_at, s.timezone, l.chat_id, now() at time zone s.timezone as here
    from public.companion_settings s
    join public.telegram_links l on l.reader_id = s.reader_id
    join known on known.name = s.timezone
    where s.push_enabled
  ), ready as materialized (
    select w.* from wanted w
    where w.here::time >= w.brief_at
      and w.here < w.here::date + w.brief_at + interval '2 hours'
      and not exists (select 1 from public.deliveries d where d.reader_id = w.reader_id
        and d.channel = 'telegram' and d.local_date = w.here::date
        and not (d.status = 'failed' and d.attempts < 3))
  ), due as (
    select r.reader_id, r.chat_id, r.here::date as today, m.kind, m.about
    from ready r cross join lateral app.due_message(r.reader_id, r.here::date, r.timezone) as m
    order by r.here - (r.here::date + r.brief_at) desc, r.reader_id
    limit most
  ), claimed as (
    insert into public.deliveries as d (reader_id, channel, local_date, kind, about)
    select due.reader_id, 'telegram', due.today, due.kind, due.about from due
    on conflict (reader_id, channel, local_date) do update
      set status = 'claimed', attempts = d.attempts + 1, updated_at = now(),
        kind = excluded.kind, about = excluded.about
      where d.status = 'failed' and d.attempts < 3
    returning d.id, d.reader_id, d.local_date, d.kind, d.about
  )
  select c.id, c.reader_id, due.chat_id, c.local_date, c.kind, c.about
    from claimed c join due using (reader_id);
end;
$$;

-- What was really sent is written down: the reader can come back while a message is made.
create function app.finish_message(target uuid, result text, code text, said text, what text)
returns void
language sql security definer set search_path = '' as $$
  update public.deliveries
    set status = result, error_code = code, kind = said, about = what, updated_at = now()
  where id = target and status = 'claimed';
$$;

revoke all on function app.due_message(uuid, date, text), app.claim_messages(integer),
  app.finish_message(uuid, text, text, text, text) from public;
grant execute on function app.claim_messages(integer),
  app.finish_message(uuid, text, text, text, text) to companion_service;
