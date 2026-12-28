-- Mitro: a reader can pin a few wishes about the answers. A pinned one goes into every answer.
--
-- Only a request of the reader writes here. No run pins a wish, changes a pinned one or takes it back.
-- The code before it works with it.

create table public.memory_pins (
  memory_id uuid primary key references public.memories (id) on delete cascade,
  reader_id uuid not null references public.profiles (id) on delete cascade,
  -- The order that the reader chose. The first one counts more.
  place smallint not null check (place between 1 and 3),
  created_at timestamptz not null default now(),
  constraint memory_pins_place unique (reader_id, place) deferrable initially deferred
);

alter table public.memory_pins enable row level security;
revoke all on public.memory_pins from anon, authenticated;
grant select on public.memory_pins to authenticated;
create policy own_memory_pins_read on public.memory_pins for select to authenticated
  using (reader_id = (select auth.uid()));
grant insert, delete on public.memory_pins to memory_writer;
create policy write_memory_pins on public.memory_pins for insert to memory_writer with check (
  reader_id = (select auth.uid())
  and exists (select 1 from public.memories m
    where m.id = memory_id and m.reader_id = (select auth.uid()) and m.status = 'active'
      and m.kind = 'preference'));
create policy remove_memory_pins on public.memory_pins for delete to memory_writer
  using (reader_id = (select auth.uid()));
