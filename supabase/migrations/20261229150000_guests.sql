-- Mitro: guests. A visitor can read and ask before making an account.
--
--   * a guest is a user of Supabase with `is_anonymous`. Only the sign-in service changes that, so
--     the database knows at once when a guest becomes a full reader. A token knows it an hour later;
--   * all guests together have their own part of the money of a day. The cost keeps its mark when the
--     guest becomes a full reader or goes away, so a new guest does not start with new money;
--   * a reader can delete the account, and only their own;
--   * a guest who did nothing for 30 days is deleted.
-- It only adds. The code before it works with it, and refuses guests. It is safe to run it again.

create or replace function app.is_guest() returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce((select u.is_anonymous from auth.users u where u.id = auth.uid()), false);
$$;

-- The money of the guests ------------------------------------------------------------------
alter table public.model_calls add column if not exists by_guest boolean not null default false;

create or replace function app.mark_guest_call() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  new.by_guest := new.by_guest
    or exists (select 1 from auth.users u where u.id = new.reader_id and u.is_anonymous);
  return new;
end;
$$;
drop trigger if exists model_calls_guest on public.model_calls;
create trigger model_calls_guest before insert on public.model_calls
  for each row execute function app.mark_guest_call();

-- What all guests used in 24 hours, together with what they hold now. NULL for a full reader.
-- Call it after app.hold_payment in the same transaction: the lock is the same one, so no other
-- request can take a hold between the two.
create or replace function app.guest_spending() returns numeric
language plpgsql security definer set search_path = '' as $$
begin
  if not app.is_guest() then
    return null;
  end if;
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('payment holds', 0));
  return (
    select coalesce(sum(m.cost_inr), 0) from public.model_calls m
    where m.by_guest and m.created_at > pg_catalog.now() - interval '1 day'
  ) + (
    select coalesce(sum(s.hold_inr), 0)
    from public.paid_starts s join auth.users u on u.id = s.reader_id and u.is_anonymous
    where s.started_at > pg_catalog.clock_timestamp() - interval '3 minutes'
  );
end;
$$;

-- The end of an account ----------------------------------------------------------------------
-- Each table names the profile, and the profile names the user, so all rows go with the user. Of the
-- calls of the models only the cost stays, without a name.
create or replace function app.delete_reader() returns void
language plpgsql security definer set search_path = '' as $$
declare
  me uuid := auth.uid();
begin
  if me is null then
    raise exception 'no reader';
  end if;
  -- First the lock of the memories, then the lock of the money, in the order of the other code.
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('memories:' || me::text, 0));
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('payment holds', 0));
  -- A call that runs now cannot save its cost any more. What it holds counts instead. Without this,
  -- "ask, delete the account, start again" would cost money that no limit sees.
  insert into public.model_calls
    (request_id, service, model, status, error_code, latency_ms, cost_inr, by_guest)
  select s.request_id, 'chat', 'unknown', 'error', 'account_deleted', 0, s.hold_inr, app.is_guest()
  from public.paid_starts s
  where s.reader_id = me and s.hold_inr > 0 and s.request_id is not null
    and s.started_at > pg_catalog.clock_timestamp() - interval '3 minutes';
  delete from auth.users u where u.id = me;
end;
$$;

-- The history of a sample is a script. Research must not read it, so the account gets the mark. It
-- stays when the guest becomes a full reader. False: this is not a guest, and nothing changed.
create or replace function app.mark_sample() returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  update public.profiles set is_synthetic = true, updated_at = pg_catalog.now()
    where id = auth.uid() and app.is_guest();
  return found;
end;
$$;

-- For the schedule. It returns how many guests it deleted, `most` at once.
create or replace function app.delete_old_guests(most integer) returns integer
language plpgsql security definer set search_path = '' as $$
declare
  since timestamptz := pg_catalog.now() - interval '30 days';
  gone integer;
begin
  delete from auth.users u where u.is_anonymous and u.id in (
    select p.id from public.profiles p join auth.users g on g.id = p.id and g.is_anonymous
    where p.created_at < since and p.updated_at < since
      and not exists (select 1 from public.reader_events e
        where e.reader_id = p.id and e.created_at >= since)
      and not exists (select 1 from public.reading_progress r
        where r.reader_id = p.id and r.updated_at >= since)
      and not exists (select 1 from public.model_calls m
        where m.reader_id = p.id and m.created_at >= since)
    order by p.created_at limit most);
  get diagnostics gone = row_count;
  return gone;
end;
$$;

-- A dream costs money, and most guests never come back. So the schedule does not dream for them.
-- It is the function of 20261229145000_living_memory.sql with one more condition.
create or replace function app.claim_dreams(most integer) returns table (reader uuid)
language sql security definer set search_path = '' as $$
  insert into public.dream_turns as t (reader_id)
  select p.id from public.profiles p
  left join public.dream_turns d on d.reader_id = p.id
  left join public.companion_settings c on c.reader_id = p.id
  where coalesce(c.dreams_enabled, true)
    and not exists (select 1 from auth.users g where g.id = p.id and g.is_anonymous)
    and (d.claimed_at is null or d.claimed_at < now() - interval '6 hours')
    and not exists (select 1 from public.reading_sessions s where s.reader_id = p.id
      and s.last_activity_at > now() - interval '20 minutes')
    and (exists (select 1 from public.reader_events e
        left join public.memory_waiting w on w.event_id = e.event_id
        where e.reader_id = p.id and e.author = 'reader' and not e.without_memory
          and e.event_type in ('QUESTION_ASKED', 'REFLECTION_RECORDED', 'ANNOTATION_CREATED',
            'PASSAGE_HIGHLIGHTED', 'PREFERENCE_STATED')
          and e.payload ->> 'preset' is null and e.payload ->> 'scope' is distinct from 'session'
          and w.exhausted is not true
          and not exists (select 1 from public.memory_checkpoints k where k.event_id = e.event_id))
      or exists (select 1 from public.memories m where m.reader_id = p.id and m.status = 'active'
        and m.kind <> 'preference' and m.updated_at > coalesce(d.claimed_at, '-infinity')))
  order by d.claimed_at nulls first, p.id limit least(most, 20)
  on conflict (reader_id) do update set claimed_at = clock_timestamp()
    where t.claimed_at < now() - interval '6 hours'
  returning t.reader_id;
$$;

revoke execute on function app.is_guest(), app.mark_guest_call(), app.guest_spending(),
  app.delete_reader(), app.mark_sample(), app.delete_old_guests(integer)
  from public, anon, authenticated;
grant execute on function app.is_guest(), app.guest_spending(), app.delete_reader(),
  app.mark_sample() to authenticated;
grant execute on function app.delete_old_guests(integer) to companion_service;
