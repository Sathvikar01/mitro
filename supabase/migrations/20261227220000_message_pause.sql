-- Mitro: a reader can ask for quiet for some days without ending the messages.
--
-- Rules this file enforces:
--   * no scheduled message before the day `paused_until`, in the time zone of the reader;
--   * a pause that comes while a message is made still stops it.
-- It only adds. The code before it works with it.

-- The first day on which a message may come again.
alter table public.companion_settings add column paused_until date;

create or replace function app.due_message(target uuid, today date, zone text)
returns table (kind text, about text)
language plpgsql stable security definer set search_path = '' as $$
declare
  last_read timestamptz;
  away integer;
  step text;
begin
  if exists (select 1 from public.companion_settings s
    where s.reader_id = target and s.paused_until > today) then
    return;
  end if;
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

-- Asked again just before the message leaves.
create or replace function app.may_send(target uuid, chat bigint) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.deliveries d
    join public.telegram_links l on l.reader_id = d.reader_id and l.chat_id = chat
    join public.companion_settings s on s.reader_id = d.reader_id and s.push_enabled
      and (s.paused_until is null or s.paused_until <= d.local_date)
    where d.id = target and d.status = 'claimed');
$$;
