-- Mitro: more than one source for one memory.
--
-- When the reader says the same thing in two sessions, there is one memory. The statement that was
-- read later is a support of it. It is not part of the evidence that the sentence was made from, so
-- its deletion takes away only its own link.
-- The code before it works with it.

create table public.memory_support (
  memory_id uuid not null references public.memories (id) on delete cascade,
  event_id uuid not null references public.reader_events (event_id) on delete cascade,
  reader_id uuid not null references public.profiles (id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (memory_id, event_id)
);
create index memory_support_event on public.memory_support (event_id);
create index memory_support_reader on public.memory_support (reader_id);

alter table public.memory_support enable row level security;
revoke all on public.memory_support from anon, authenticated;
grant select on public.memory_support to authenticated;
create policy own_memory_support_read on public.memory_support for select to authenticated
  using (reader_id = (select auth.uid()));
grant insert on public.memory_support to memory_writer;
-- Only words of the reader support a memory, and only one that is in use.
create policy write_memory_support on public.memory_support for insert to memory_writer with check (
  reader_id = (select auth.uid())
  and exists (select 1 from public.memories m
    where m.id = memory_id and m.reader_id = (select auth.uid()) and m.status = 'active')
  and exists (select 1 from public.reader_events e
    where e.event_id = memory_support.event_id and e.reader_id = (select auth.uid())
      and e.event_type in ('QUESTION_ASKED', 'REFLECTION_RECORDED', 'ANNOTATION_CREATED',
        'PREFERENCE_STATED')
      and e.payload ->> 'preset' is null));

-- A memory goes with the evidence that its sentence was made from. What else supports it is then
-- read again, and must prove a memory of its own. After "Stop using" or a correction it is not.
create or replace function app.forget_deleted_evidence() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  delete from public.memory_checkpoints c
  using public.memory_support s, public.memories m, gone g
  where m.reader_id = g.reader_id and m.event_ids @> array[g.event_id] and m.status = 'active'
    and s.memory_id = m.id and c.event_id = s.event_id and c.reader_id = g.reader_id;
  delete from public.memories m using gone g
  where m.reader_id = g.reader_id and m.event_ids @> array[g.event_id];
  return null;
end;
$$;
