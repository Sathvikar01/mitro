-- Mitro: what remains after a deletion is built again from what the reader still has.
--
-- A deleted statement takes each memory that cites it. Before this, an older version stayed closed
-- although the words that closed it were gone, and the other statements behind the deleted memory
-- were never read again. Now both come back, in the same transaction. What the reader forgot,
-- stopped or corrected never comes back this way. Rows that were closed before
-- 20261229120000 do not say who closed them, so they stay closed.
-- The code before it works with it. It is safe to run it again.
-- A question can stand beside the words that closed a memory, but it never closes one alone.

-- final: no run reads this event again, also not when a memory that came from it is gone.
alter table public.memory_checkpoints add column if not exists final boolean not null default false;
create index if not exists memory_checkpoints_reader on public.memory_checkpoints (reader_id);
create index if not exists memory_checkpoints_memories on public.memory_checkpoints
  using gin (memory_ids);
create index if not exists memories_closers on public.memories using gin (closed_event_ids)
  where closed_by = 'run';

-- A checkpoint that names a missing memory is what a "Forget" left behind until now. An older one
-- has no names. Then a missing memory of its run counts.
update public.memory_checkpoints c set final = true
where not c.final and case when c.memory_ids is null
  then exists (select 1 from public.memory_proposals p
    where p.run_id = c.run_id and p.outcome = 'accepted' and p.memory_id is null)
  else exists (select 1 from unnest(c.memory_ids) as named (id)
    where not exists (select 1 from public.memories m where m.id = named.id)) end;

create or replace function app.check_memory() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  proven integer;
  -- More than one level deep: a trigger of the database does it, after a deletion.
  rebuild boolean := pg_catalog.pg_trigger_depth() > 1;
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
       -- How it was closed is written once, together with the closing. Later the reader can close
       -- what a run closed, and a rebuild can name the closing words of a version that is gone.
       or (new.status = old.status
         and (new.closed_by, new.closed_said_at, new.closed_event_ids)
           is distinct from (old.closed_by, old.closed_said_at, old.closed_event_ids)
         and not coalesce(old.closed_by = 'run'
           and (new.closed_by = 'reader' or (rebuild and new.closed_by = 'run')), false))
       or (new.status <> old.status and old.status <> 'active'
         and (old.status, new.status) <> ('retracted', 'active')
         -- An older version is used again only when nothing replaces it any more.
         and not coalesce(rebuild and new.status = 'active' and old.closed_by = 'run'
           and not exists (select 1 from public.memories m where m.supersedes_id = new.id),
           false)
         and not coalesce(rebuild and new.status = 'retracted' and old.closed_by = 'run'
           and new.closed_by = 'run', false)) then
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

-- Each statement behind a memory: its evidence, its support, and what a checkpoint names it for.
create or replace function app.words_of(ids uuid[])
returns table (memory_id uuid, event_id uuid)
language sql stable security definer set search_path = '' as $$
  select m.id, word from unnest(ids) as i (id)
    join public.memories m on m.id = i.id cross join unnest(m.event_ids) as word
  union
  select s.memory_id, s.event_id from unnest(ids) as i (id)
    join public.memory_support s on s.memory_id = i.id
  union
  select i.id, c.event_id from (select event_id, unnest(memory_ids) as id
      from public.memory_checkpoints where memory_ids && ids) c
    join unnest(ids) as i (id) on i.id = c.id;
$$;

-- Which of these statements stand behind a memory that is still there and that the reader stopped,
-- corrected or replaced. A later version counts for the ones before it.
create or replace function app.ended_by_reader(words uuid[]) returns uuid[]
language sql stable security definer set search_path = '' as $$
  with recursive behind as (
    select w.word, m.id from unnest(words) as w (word)
      join public.memories m on m.event_ids @> array[w.word]
    union
    select s.event_id, s.memory_id from unnest(words) as w (word)
      join public.memory_support s on s.event_id = w.word
    union
    select c.event_id, unnest(c.memory_ids) from unnest(words) as w (word)
      join public.memory_checkpoints c on c.event_id = w.word
  ), versions as (
    select b.word, m.id, m.event_ids, m.status, m.closed_by
    from behind b join public.memories m on m.id = b.id
    union
    select v.word, n.id, n.event_ids, n.status, n.closed_by
    from versions v join public.memories n on n.supersedes_id = v.id
    where v.closed_by = 'run' or n.event_ids @> v.event_ids
  )
  select coalesce(array_agg(distinct v.word), '{}') from versions v
  where v.status <> 'active' and v.closed_by is distinct from 'run'
    and not exists (select 1 from public.memories n
      where n.supersedes_id = v.id and n.event_ids @> v.event_ids);
$$;

-- No run reads these statements again. One without a checkpoint gets one, with the name of the
-- memory that goes. During the deletion of an account there is no reader left to keep it for.
create or replace function app.read_no_more(words uuid[], memory uuid) returns void
language sql security definer set search_path = '' as $$
  insert into public.memory_checkpoints (event_id, reader_id, memory_ids, final)
  select e.event_id, e.reader_id,
    case when memory is not null and not e.without_memory then array[memory] end, true
  from public.reader_events e join public.profiles p on p.id = e.reader_id
  where e.event_id = any (words) and e.event_type <> 'MEMORY_CORRECTED'
  order by e.event_id
  on conflict (event_id) do update set final = true, source_embedding = null;
$$;

create or replace function app.forget_deleted_evidence() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  said uuid[];
  dead uuid[];
  -- One entry for each deleted version: its id, the newest deleted version of its chain, how that
  -- chain ended, and the version before it when that one stays.
  ids uuid[];
  tips uuid[];
  ends text[];
  roots uuid[];
  closed uuid[];
  again uuid[];
  ended uuid[];
begin
  select array_agg(g.event_id) into said from gone g;
  -- Of the choices of the answer language only the newest makes a memory. When it goes, the one
  -- before it is read again, but not when the reader ended the memory of the deleted one.
  delete from public.memory_checkpoints c using (
    select distinct on (g.reader_id) e.event_id, e.created_at, g.event_id as later
    from gone g join public.reader_events e on e.reader_id = g.reader_id
    where g.event_type = 'PREFERENCE_STATED' and g.payload ->> 'preference' = 'answer_language'
      and not g.without_memory and e.event_type = g.event_type and not e.without_memory
      and e.payload ->> 'preference' = 'answer_language' and e.created_at < g.created_at
    order by g.reader_id, e.created_at desc, g.created_at desc) before
  where c.event_id = before.event_id and not c.final
    and not exists (select 1 from public.reader_events n join public.reader_events e
      on e.event_id = before.event_id and n.reader_id = e.reader_id
      where n.event_type = 'PREFERENCE_STATED' and not n.without_memory
        and n.payload ->> 'preference' = 'answer_language' and n.created_at > e.created_at)
    and not exists (select 1 from public.memories m where m.event_ids @> array[before.event_id])
    and cardinality(app.ended_by_reader(array[before.later])) = 0;

  select array_agg(d.id) into dead from (
    select m.id from public.memories m where m.event_ids && said order by m.id for update) d;
  if said is null or (dead is null and not exists (select 1 from public.memories m
    where m.closed_by = 'run' and m.closed_event_ids && said)) then
    return null;
  end if;

  -- One question for all closing words. One for each version is slow.
  ended := app.ended_by_reader(array(select distinct word from public.memories m
    cross join unnest(m.closed_event_ids) as word where m.id = any (dead)));

  -- live: in use, or closed only by words that are gone. held: other words of the reader still
  -- close it. over: the reader ended it. lost: a newer version stays, or the reader ended what a
  -- run made of the closing words later, so nothing comes back.
  -- A replaced version whose newer version went in an earlier deletion was in use until then.
  with recursive versions as (
    select m.id, m.supersedes_id, m.event_ids, m.id as tip,
      case when m.status = 'active' then 'live'
        when m.closed_by is distinct from 'run' then 'over'
        when exists (select 1 from public.reader_events e
            where e.event_id = any (m.closed_event_ids)
              and e.event_type in ('REFLECTION_RECORDED', 'ANNOTATION_CREATED',
                'PREFERENCE_STATED'))
          and (m.status = 'retracted'
            or exists (select 1 from public.memories n where n.supersedes_id = m.id)) then 'held'
        when exists (select 1 from public.memories n where n.supersedes_id = m.id)
          or m.closed_event_ids && ended then 'lost'
        else 'live' end as fate
    from public.memories m where m.id = any (dead) and not exists (
      select 1 from public.memories n where n.supersedes_id = m.id and n.id = any (dead))
    union all
    -- A newer version with all the sources of the older one goes on from it. A correction does not.
    select m.id, m.supersedes_id, m.event_ids, v.tip,
      case when m.status = 'superseded' and (m.closed_by = 'run' or v.event_ids @> m.event_ids)
        then v.fate else 'over' end
    from versions v join public.memories m on m.id = v.supersedes_id where m.id = any (dead)
  )
  select array_agg(v.id order by v.id), array_agg(v.tip order by v.id),
    array_agg(v.fate order by v.id),
    array_agg(case when v.supersedes_id = any (dead) then null else v.supersedes_id end
      order by v.id)
  into ids, tips, ends, roots from versions v;

  -- The version before a chain that the reader ended is ended by the reader too.
  update public.memories m
  set closed_by = 'reader', closed_said_at = null, closed_event_ids = null,
    updated_at = clock_timestamp()
  from unnest(ends, roots) as v (fate, root)
  where m.id = v.root and m.closed_by = 'run' and v.fate in ('over', 'lost');
  -- Words that closed the newest version, and that are still there, close the older one too. When
  -- they took the newest version back, the older one is taken back.
  update public.memories m
  set status = case when t.status = 'retracted' then t.status else m.status end,
    closed_event_ids = array(select e.event_id from public.reader_events e
      where e.event_id = any (m.closed_event_ids || t.closed_event_ids) order by e.event_id),
    closed_said_at = greatest(m.closed_said_at, t.closed_said_at)
  from unnest(tips, ends, roots) as v (tip, fate, root)
    join public.memories t on t.id = v.tip
  where m.id = v.root and m.closed_by = 'run' and v.fate = 'held';

  select array_agg(distinct w.event_id) into closed from app.words_of(
    array(select v.id from unnest(ids, ends) as v (id, fate) where v.fate = 'over')) w;
  -- The reader ended something that was made from the words that replaced this version.
  update public.memories m
  set closed_by = 'reader', closed_said_at = null, closed_event_ids = null,
    updated_at = clock_timestamp()
  where m.status = 'superseded' and m.closed_by = 'run' and m.closed_event_ids && closed
    and m.id <> all (coalesce(dead, '{}'))
    and not exists (select 1 from public.memories n where n.supersedes_id = m.id);

  -- What the older version of the same chain already says needs no second reading.
  select array_agg(distinct w.event_id) into again
  from app.words_of(
      array(select v.id from unnest(ids, ends) as v (id, fate) where v.fate = 'live')) w
    join unnest(ids, tips) as v (id, tip) on v.id = w.memory_id
  where not exists (select 1 from unnest(tips, roots) as r (tip, root)
    join app.words_of(array(select x from unnest(roots) as x where x is not null)) k
      on k.memory_id = r.root
    where r.tip = v.tip and k.event_id = w.event_id);

  delete from public.memories m where m.id = any (dead);
  perform app.read_no_more(closed, null);

  -- An older version that only the deleted words closed is in use again, unless another memory
  -- in use already says it.
  update public.memories m set status = 'active', updated_at = clock_timestamp()
  where m.status <> 'active' and m.closed_by = 'run'
    and (m.closed_event_ids && said or m.id = any (roots))
    and not exists (select 1 from public.reader_events e
      where e.event_id = any (m.closed_event_ids)
        and e.event_type in ('REFLECTION_RECORDED', 'ANNOTATION_CREATED', 'PREFERENCE_STATED'))
    and not exists (select 1 from public.memories n where n.supersedes_id = m.id)
    and not exists (select 1 from public.memories o where o.reader_id = m.reader_id
      and o.status = 'active' and o.kind = m.kind and lower(o.text) = lower(m.text)
      and o.book_id is not distinct from m.book_id);

  -- The other statements behind a memory in use are read again, and must prove a memory of their
  -- own. Not when the reader stopped or corrected another memory that came from them.
  ended := app.ended_by_reader(again);
  delete from public.memory_checkpoints c
  where c.event_id = any (again) and not c.final and c.event_id <> all (ended);
  return null;
end;
$$;

-- "Forget": a memory is deleted directly, and not because its evidence went. The statements behind
-- it stay in History, and no run reads them again. The mark holds none of the forgotten words.
create or replace function app.forget_words() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  perform app.read_no_more(array(select w.event_id from app.words_of(array[old.id]) w), old.id);
  return old;
end;
$$;
drop trigger if exists memories_forget_words on public.memories;
create trigger memories_forget_words before delete on public.memories
  for each row when (pg_catalog.pg_trigger_depth() = 0) execute function app.forget_words();

-- An older version that stays when the newer one is forgotten is ended by the reader too.
create or replace function app.end_older_versions() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  update public.memories m
  set closed_by = 'reader', closed_said_at = null, closed_event_ids = null,
    updated_at = clock_timestamp()
  where m.status = 'superseded' and m.closed_by = 'run'
    and (m.id in (select r.supersedes_id from removed r)
      or m.closed_event_ids && array(select unnest(r.event_ids) from removed r))
    and not exists (select 1 from public.memories n where n.supersedes_id = m.id);
  return null;
end;
$$;
drop trigger if exists memories_end_older on public.memories;
create trigger memories_end_older after delete on public.memories
  referencing old table as removed for each statement
  when (pg_catalog.pg_trigger_depth() = 0) execute function app.end_older_versions();

-- One change at a time for each reader, as in memory/writer.py. A deletion takes this lock before
-- it locks a row, so it and a run or a correction wait for each other in one order.
create or replace function app.lock_memories() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  reader uuid;
begin
  if tg_level = 'ROW' then
    reader := old.id;  -- An account.
  else
    reader := auth.uid();
  end if;
  if reader is not null then
    perform pg_catalog.pg_advisory_xact_lock(
      pg_catalog.hashtextextended('memories:' || reader::text, 0));
  end if;
  if tg_level = 'ROW' then
    return old;
  end if;
  return null;
end;
$$;
drop trigger if exists reader_events_lock on public.reader_events;
create trigger reader_events_lock before delete on public.reader_events
  for each statement execute function app.lock_memories();
drop trigger if exists books_lock on public.books;
create trigger books_lock before delete on public.books
  for each statement execute function app.lock_memories();
drop trigger if exists on_auth_user_deleted on auth.users;
create trigger on_auth_user_deleted before delete on auth.users
  for each row execute function app.lock_memories();

revoke execute on function app.words_of(uuid[]), app.ended_by_reader(uuid[]),
  app.read_no_more(uuid[], uuid), app.forget_words(), app.end_older_versions(), app.lock_memories()
  from public, anon, authenticated;
