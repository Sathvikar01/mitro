-- Mitro: a message when a book is finished.
--
-- It comes once for each book, in the three days after the last page. It takes the place of the
-- other messages of that day. It also reaches a reader who has no other open book.
-- It only adds. The code before it works with it, and skips this message.

create or replace function app.due_message(target uuid, today date, zone text)
returns table (kind text, about text)
language plpgsql stable security definer set search_path = '' as $$
declare
  last_read timestamptz;
  away integer;
  step text;
  done uuid;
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
  -- A finished book comes first. It is the only message that asks for the reader's own words.
  select p.book_id into done from public.reading_progress p
    where p.reader_id = target and p.completed_at > now() - interval '3 days'
      and not exists (select 1 from public.deliveries d where d.reader_id = target
        and d.kind = 'finished' and d.about = p.book_id::text and d.status in ('sent', 'unknown'))
    order by p.completed_at desc limit 1;
  if done is not null then
    return query select 'finished', done::text;
    return;
  end if;
  -- Sunday looks back at the week. After three days away, the message about that comes instead.
  if app.ends_week(today) and away <= 2 and exists (
    select 1 from public.reading_sessions r where r.reader_id = target
      and (r.started_at at time zone zone)::date > today - 7) then
    return query select 'weekly', null::text;
    return;
  end if;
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
