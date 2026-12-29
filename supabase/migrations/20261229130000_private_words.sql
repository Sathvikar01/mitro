-- Mitro: the database itself refuses words that the reader wrote without memory.
--
-- The code already leaves them out. Now a mistake in new code cannot turn private words into a
-- memory. The rules hold for each role, with the one exception below. Old rows are not changed.
-- The code before it works with it. It is safe to run it again.

-- An event of a session without memory always has the mark. A correction of a memory is about
-- memory itself, so it counts everywhere.
create or replace function app.mark_private_event() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if not new.without_memory and new.event_type <> 'MEMORY_CORRECTED' and exists (
    select 1 from public.reading_sessions s where s.id = new.session_id and s.without_memory)
  then
    new.without_memory := true;
  end if;
  return new;
end;
$$;
drop trigger if exists reader_events_private on public.reader_events;
create trigger reader_events_private before insert on public.reader_events
  for each row execute function app.mark_private_event();

-- An event never changes, so its mark stays. The mark of the session stays too.
create or replace function app.keep_private_session() returns trigger
language plpgsql set search_path = '' as $$
begin
  raise exception 'a session without memory stays without memory' using errcode = 'check_violation';
end;
$$;
drop trigger if exists reading_sessions_private on public.reading_sessions;
create trigger reading_sessions_private before update on public.reading_sessions
  for each row when (old.without_memory and not new.without_memory)
  execute function app.keep_private_session();

-- Each named event must be of this reader and not private. One that does not exist is left to the
-- foreign keys. The answer about a row of another reader is the same as that of the row rules.
create or replace function app.refuse_words(reader uuid, words uuid[]) returns void
language plpgsql stable security definer set search_path = '' as $$
begin
  if exists (select 1 from public.reader_events e
    where e.event_id = any (words) and e.reader_id <> reader) then
    raise exception 'these words are not of this reader' using errcode = 'insufficient_privilege';
  end if;
  if exists (select 1 from public.reader_events e
    where e.event_id = any (words) and e.without_memory) then
    raise exception 'words without memory cannot be used here' using errcode = 'check_violation';
  end if;
end;
$$;

create or replace function app.refuse_private_words() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  added uuid[];
  moved boolean := false;  -- To another statement or reader. Then all of it counts as new.
begin
  if tg_table_name = 'memories' then
    perform app.refuse_words(new.reader_id, new.event_ids);
    return new;
  end if;
  if tg_table_name = 'memory_checkpoints' then
    added := new.memory_ids;
    if tg_op = 'UPDATE' then
      moved := (new.event_id, new.reader_id) is distinct from (old.event_id, old.reader_id);
      if not moved then
        added := array(select unnest(new.memory_ids) except select unnest(old.memory_ids));
      end if;
    end if;
    if exists (select 1 from public.memories m
      where m.id = any (added) and m.reader_id <> new.reader_id) then
      raise exception 'this memory is not of this reader' using errcode = 'insufficient_privilege';
    end if;
    -- A checkpoint may say that private words were passed over. It may name nothing made from them.
    if cardinality(added) > 0 or (new.source_embedding is not null
      and (tg_op = 'INSERT' or moved or old.source_embedding is null)) then
      perform app.refuse_words(new.reader_id, array[new.event_id]);
    end if;
    return new;
  end if;
  -- A row that ties one memory to one statement.
  if exists (select 1 from public.memories m
    where m.id = new.memory_id and m.reader_id <> new.reader_id) then
    raise exception 'this memory is not of this reader' using errcode = 'insufficient_privilege';
  end if;
  perform app.refuse_words(new.reader_id, array[new.event_id]);
  return new;
end;
$$;
drop trigger if exists memories_private on public.memories;
create trigger memories_private before insert on public.memories
  for each row execute function app.refuse_private_words();
drop trigger if exists memory_support_private on public.memory_support;
create trigger memory_support_private before insert or update on public.memory_support
  for each row execute function app.refuse_private_words();
drop trigger if exists memory_checkpoints_private on public.memory_checkpoints;
create trigger memory_checkpoints_private
  before insert or update on public.memory_checkpoints
  for each row execute function app.refuse_private_words();

-- The words that closed a memory are statements of the same reader, and not private.
create or replace function app.check_closing_words() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  proven integer;
begin
  -- The lock makes a deletion of these words wait for this closing, or the closing for it.
  select count(*) into proven from (
    select 1 from public.reader_events e
    where e.event_id = any (new.closed_event_ids) and e.reader_id = new.reader_id
      and e.event_type in ('QUESTION_ASKED', 'REFLECTION_RECORDED', 'ANNOTATION_CREATED',
        'PASSAGE_HIGHLIGHTED', 'PREFERENCE_STATED')
      and e.payload ->> 'preset' is null and not e.without_memory
    for key share
  ) as closing;
  if proven <> (select count(distinct word) from unnest(new.closed_event_ids) as word) then
    raise exception 'the words that close this memory are not valid'
      using errcode = 'check_violation';
  end if;
  return new;
end;
$$;
drop trigger if exists memories_closing on public.memories;
create trigger memories_closing before update of status on public.memories
  for each row when (old.status = 'active' and new.closed_event_ids is not null)
  execute function app.check_closing_words();

revoke execute on function app.mark_private_event(), app.keep_private_session(),
  app.refuse_words(uuid, uuid[]), app.refuse_private_words(), app.check_closing_words()
  from public, anon, authenticated;

-- A model call never has a negative price. NaN is larger than every number, so it needs its own
-- rule. An old row that breaks the rule stays, and the rule then counts for new rows only.
alter table public.model_calls drop constraint if exists model_calls_cost;
alter table public.model_calls add constraint model_calls_cost
  check (cost_inr >= 0 and cost_inr <> 'NaN'::numeric) not valid;
do $$
begin
  if not exists (select 1 from public.model_calls where cost_inr < 0 or cost_inr = 'NaN') then
    alter table public.model_calls validate constraint model_calls_cost;
  end if;
end;
$$;
