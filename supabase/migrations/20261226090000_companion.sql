-- Serene Reads, Phases 3 and 4: daily briefings, plans, Telegram and links between books.
--
-- Rules this file enforces:
--   * each row is visible only to its reader;
--   * a briefing or a connection that uses a memory goes away when the memory is deleted,
--     corrected or taken back;
--   * nothing is sent without `push_enabled`, which is off until the reader turns it on;
--   * one scheduled message for each reader, channel and local day;
--   * work without a signed-in reader (the schedule, the Telegram webhook) can only call the
--     functions of the role companion_service. It cannot read a table.

do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'companion_service') then
    create role companion_service noinherit nologin;
  end if;
exception when duplicate_object or unique_violation then null;
end $$;
grant companion_service to serene_api;
grant usage on schema app to companion_service;

create table public.companion_settings (
  reader_id uuid primary key references public.profiles (id) on delete cascade,
  push_enabled boolean not null default false,
  -- No message in the night.
  brief_at time not null default '08:00' check (brief_at between '05:00' and '22:00'),
  timezone text not null default 'Asia/Kolkata' check (char_length(timezone) between 3 and 60),
  daily_minutes integer not null default 15 check (daily_minutes between 5 and 180),
  updated_at timestamptz not null default now()
);

create table public.briefings (
  id uuid primary key default gen_random_uuid(),
  reader_id uuid not null references public.profiles (id) on delete cascade,
  book_id uuid not null references public.books (id) on delete cascade,
  local_date date not null,
  language text not null check (language in ('en', 'kn', 'hi')),
  current_seq integer not null check (current_seq >= 1),
  furthest_seq integer not null check (furthest_seq >= 1),
  -- [{kind, text, evidence}]. Each sentence stands next to what proves it.
  parts jsonb not null check (jsonb_typeof(parts) = 'array' and pg_column_size(parts) < 32768),
  memory_id uuid references public.memories (id) on delete cascade,
  prompt_version text,
  audio bytea check (octet_length(audio) < 2000000),
  audio_seconds numeric(6, 2),
  created_at timestamptz not null default now(),
  unique (reader_id, book_id, local_date, current_seq, language)
);
create index briefings_memory on public.briefings (memory_id);

create table public.reading_plans (
  reader_id uuid not null references public.profiles (id) on delete cascade,
  book_id uuid not null references public.books (id) on delete cascade,
  local_date date not null,
  minutes integer not null check (minutes between 1 and 600),
  from_seq integer not null check (from_seq >= 1),
  to_seq integer not null,
  words integer not null check (words >= 0),
  created_at timestamptz not null default now(),
  primary key (reader_id, book_id, local_date),
  check (to_seq >= from_seq)
);

create table public.connections (
  id uuid primary key default gen_random_uuid(),
  reader_id uuid not null references public.profiles (id) on delete cascade,
  passage_a uuid not null references public.passages (id) on delete cascade,
  passage_b uuid not null references public.passages (id) on delete cascade,
  quote_a text not null check (char_length(quote_a) between 8 and 1000),
  quote_b text not null check (char_length(quote_b) between 8 and 1000),
  -- An idea of the model. It is never shown as a fact of a book.
  idea text not null check (char_length(idea) between 8 and 600),
  note text check (char_length(note) between 1 and 600),
  memory_id uuid references public.memories (id) on delete cascade,
  language text not null check (language in ('en', 'kn', 'hi')),
  prompt_version text not null,
  status text not null default 'active' check (status in ('active', 'dismissed')),
  created_at timestamptz not null default now(),
  unique (reader_id, passage_a, passage_b),
  check ((note is null) = (memory_id is null))
);
create index connections_memory on public.connections (memory_id);

-- When the links were last looked for, and how much was read then. The same state is not paid twice.
create table public.connection_checks (
  reader_id uuid primary key references public.profiles (id) on delete cascade,
  state text not null,
  checked_at timestamptz not null default now()
);

-- Cost is saved after a call, so many requests at the same moment would all pass the limit. Each one
-- is counted here before it starts.
create table public.paid_starts (
  reader_id uuid not null references public.profiles (id) on delete cascade,
  started_at timestamptz not null
);
create index paid_starts_reader on public.paid_starts (reader_id);
create function app.count_paid_start() returns integer
language plpgsql security definer set search_path = '' as $$
declare
  me uuid := auth.uid();
  recent integer;
begin
  if me is null then
    raise exception 'no reader';
  end if;
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(me::text, 0));
  delete from public.paid_starts
    where reader_id = me and started_at < clock_timestamp() - interval '1 minute';
  insert into public.paid_starts values (me, clock_timestamp());
  select count(*) into recent from public.paid_starts where reader_id = me;
  return recent;
end;
$$;

-- Telegram ------------------------------------------------------------------------------------
create table public.telegram_links (
  reader_id uuid primary key references public.profiles (id) on delete cascade,
  chat_id bigint not null unique,
  linked_at timestamptz not null default now()
);
create table public.telegram_codes (
  reader_id uuid primary key references public.profiles (id) on delete cascade,
  code_hash text not null unique check (code_hash ~ '^[0-9a-f]{64}$'),
  expires_at timestamptz not null,
  chat_id bigint unique  -- The chat that opened the link and has not confirmed yet.
);
create table public.telegram_updates (
  update_id bigint primary key,
  received_at timestamptz not null default now()
);
create table public.deliveries (
  id uuid primary key default gen_random_uuid(),
  reader_id uuid not null references public.profiles (id) on delete cascade,
  channel text not null check (channel in ('telegram')),
  local_date date not null,
  -- 'unknown' means that Telegram did not confirm. It is never sent again: silence is better than
  -- a second message.
  status text not null default 'claimed'
    check (status in ('claimed', 'sent', 'failed', 'unknown', 'skipped')),
  attempts integer not null default 1,
  error_code text check (error_code ~ '^[a-z0-9_]{2,60}$'),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (reader_id, channel, local_date)
);

-- A memory that is not in use any more must not live on in a briefing or a connection.
create function app.forget_closed_memory() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  delete from public.briefings where memory_id = new.id;
  delete from public.connections where memory_id = new.id and status = 'active';
  update public.connections set note = null, memory_id = null where memory_id = new.id;
  return null;
end;
$$;
create trigger memories_closed after update of status on public.memories
  for each row when (old.status = 'active' and new.status <> 'active')
  execute function app.forget_closed_memory();

-- The other side of the race: the memory was closed while the model was writing. Then nothing is
-- saved. The lock makes a correction wait until the new row is there for the trigger above.
create function app.need_active_memory() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  perform 1 from public.memories
    where id = new.memory_id and reader_id = new.reader_id and status = 'active' for share;
  return case when found then new end;
end;
$$;
create trigger briefings_memory before insert on public.briefings
  for each row when (new.memory_id is not null) execute function app.need_active_memory();
create trigger connections_memory before insert on public.connections
  for each row when (new.memory_id is not null) execute function app.need_active_memory();

-- Functions for work without a signed-in reader ---------------------------------------------------
create function app.telegram_seen(target bigint) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  delete from public.telegram_updates where received_at < now() - interval '3 days';
  insert into public.telegram_updates (update_id) values (target) on conflict do nothing;
  return not found;
end;
$$;

-- A link that someone else sent must not move a chat into their account. So Start only shows the
-- account, and the person confirms it. A chat of another reader stays theirs until /stop.
create function app.telegram_open(code text, chat bigint) returns text
language plpgsql security definer set search_path = '' as $$
declare
  owner uuid;
begin
  select c.reader_id into owner from public.telegram_codes c
    where c.code_hash = code and c.expires_at > now();
  if owner is null then
    return null;
  end if;
  if exists (select 1 from public.telegram_links l
    where l.chat_id = chat and l.reader_id <> owner) then
    return 'taken';
  end if;
  update public.telegram_codes c set chat_id = null where c.chat_id = chat;
  update public.telegram_codes c set chat_id = chat where c.reader_id = owner;
  return (select left(split_part(u.email, '@', 1), 2) || '•••@' || split_part(u.email, '@', 2)
    from auth.users u where u.id = owner);
end;
$$;

-- The code works once and for ten minutes. A chat belongs to one reader.
create function app.telegram_confirm(chat bigint) returns uuid
language plpgsql security definer set search_path = '' as $$
declare
  owner uuid;
begin
  delete from public.telegram_codes c
    where c.chat_id = chat and c.expires_at > now() returning c.reader_id into owner;
  if owner is null or exists (select 1 from public.telegram_links l
    where l.chat_id = chat and l.reader_id <> owner) then
    return null;
  end if;
  insert into public.telegram_links (reader_id, chat_id) values (owner, chat)
    on conflict (reader_id) do update set chat_id = excluded.chat_id, linked_at = now();
  insert into public.companion_settings (reader_id, push_enabled) values (owner, true)
    on conflict (reader_id) do update set push_enabled = true, updated_at = now();
  return owner;
end;
$$;

create function app.telegram_reader(chat bigint) returns uuid
language sql stable security definer set search_path = '' as $$
  select l.reader_id from public.telegram_links l where l.chat_id = chat;
$$;

create function app.telegram_stop(chat bigint) returns boolean
language plpgsql security definer set search_path = '' as $$
declare
  owner uuid;
begin
  delete from public.telegram_links l where l.chat_id = chat returning l.reader_id into owner;
  update public.companion_settings s set push_enabled = false, updated_at = now()
    where s.reader_id = owner;
  return owner is not null;
end;
$$;

-- The readers whose hour has come. The insert is the claim: a second run finds nothing.
-- A reader who read in the last three hours needs no reminder. After four messages without any
-- reading, the messages stop until the reader comes back.
create function app.claim_deliveries(most integer)
returns table (delivery_id uuid, reader uuid, chat bigint, day date)
language plpgsql security definer set search_path = '' as $$
begin
  return query
  -- One bad time zone must not stop the others, so it is removed before any time is computed.
  with known as materialized (
    select z.name from pg_catalog.pg_timezone_names z
  ), wanted as materialized (
    select s.reader_id, s.brief_at, l.chat_id, now() at time zone s.timezone as here
    from public.companion_settings s
    join public.telegram_links l on l.reader_id = s.reader_id
    join known on known.name = s.timezone
    where s.push_enabled
  ), due as (
    select w.reader_id, w.chat_id, w.here::date as today
    from wanted w
    join lateral (
      select max(p.updated_at) as last_read from public.reading_progress p
      where p.reader_id = w.reader_id
    ) as r on true
    where w.here::time >= w.brief_at
      and w.here < w.here::date + w.brief_at + interval '2 hours'
      and r.last_read < now() - interval '3 hours'
      and exists (select 1 from public.reading_progress p
        where p.reader_id = w.reader_id and p.completed_at is null)
      and not exists (select 1 from public.deliveries d where d.reader_id = w.reader_id
        and d.channel = 'telegram' and d.local_date = w.here::date
        and not (d.status = 'failed' and d.attempts < 3))
      and (select count(*) from public.deliveries d where d.reader_id = w.reader_id
        and d.status in ('sent', 'unknown') and d.created_at > r.last_read) < 4
    order by w.here - (w.here::date + w.brief_at) desc, w.reader_id
    limit most
  ), claimed as (
    insert into public.deliveries as d (reader_id, channel, local_date)
    select due.reader_id, 'telegram', due.today from due
    on conflict (reader_id, channel, local_date) do update
      set status = 'claimed', attempts = d.attempts + 1, updated_at = now()
      where d.status = 'failed' and d.attempts < 3
    returning d.id, d.reader_id, d.local_date
  )
  select c.id, c.reader_id, due.chat_id, c.local_date from claimed c join due using (reader_id);
end;
$$;

-- Asked again just before the message leaves: the reader can stop while it is being made.
create function app.may_send(target uuid, chat bigint) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.deliveries d
    join public.telegram_links l on l.reader_id = d.reader_id and l.chat_id = chat
    join public.companion_settings s on s.reader_id = d.reader_id and s.push_enabled
    where d.id = target and d.status = 'claimed');
$$;

create function app.finish_delivery(target uuid, result text, code text) returns void
language sql security definer set search_path = '' as $$
  update public.deliveries set status = result, error_code = code, updated_at = now()
  where id = target and status = 'claimed';
$$;

-- Access ---------------------------------------------------------------------------------------
do $$
declare
  name text;
begin
  foreach name in array array['companion_settings', 'briefings', 'reading_plans', 'connections',
    'connection_checks', 'telegram_links', 'telegram_codes', 'telegram_updates', 'deliveries', 'paid_starts'] loop
    execute format('alter table public.%I enable row level security', name);
    execute format('revoke all on public.%I from anon, authenticated', name);
    if name not in ('telegram_updates', 'paid_starts') then
      execute format('create policy %I on public.%I for all to authenticated'
        ' using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()))',
        'own_' || name, name);
    end if;
  end loop;
end $$;
grant select, insert, update on public.companion_settings to authenticated;
grant select, insert, update, delete on public.reading_plans, public.connection_checks
  to authenticated;
grant select, insert, delete on public.briefings, public.connections to authenticated;
grant update (audio, audio_seconds) on public.briefings to authenticated;
grant update (status) on public.connections to authenticated;
-- A reader can end a link and ask for a code. Only the webhook can make a link.
grant select, delete on public.telegram_links to authenticated;
grant select, delete, insert (reader_id, code_hash, expires_at), update (code_hash, expires_at)
  on public.telegram_codes to authenticated;
grant select on public.deliveries to authenticated;

-- A foreign key does not look at the owner, so these policies do.
create policy own_briefing_sources on public.briefings as restrictive for insert to authenticated
  with check (app.can_read_book(book_id) and (memory_id is null or exists (
    select 1 from public.memories m where m.id = memory_id and m.reader_id = (select auth.uid())
      and m.status = 'active')));
create policy own_plan_sources on public.reading_plans as restrictive for insert to authenticated
  with check (app.can_read_book(book_id));
-- Both passages must be in what the reader has read.
create policy own_connection_sources on public.connections as restrictive for insert to authenticated
  with check (
    (select count(*) from public.passages p join public.reading_progress r
      on r.book_id = p.book_id and r.reader_id = (select auth.uid()) and p.seq <= r.furthest_seq
      where p.id in (passage_a, passage_b)) = 2
    and (memory_id is null or exists (select 1 from public.memories m
      where m.id = memory_id and m.reader_id = (select auth.uid()) and m.status = 'active')));

revoke execute on all functions in schema app from public, anon;
revoke execute on function app.forget_closed_memory(), app.need_active_memory()
  from authenticated;
grant execute on function app.count_paid_start() to authenticated;
grant execute on function app.telegram_seen(bigint), app.telegram_open(text, bigint),
  app.telegram_confirm(bigint), app.may_send(uuid, bigint),
  app.telegram_reader(bigint), app.telegram_stop(bigint), app.claim_deliveries(integer),
  app.finish_delivery(uuid, text, text) to companion_service;
