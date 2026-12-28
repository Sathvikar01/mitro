-- Mitro: a reader connects two pages of the Journal and says how they belong together.
--
-- Only a request of the reader makes a link. The two pages stay as they are, and deleting one of them
-- deletes the link. A hidden pair is one that the reader did not want when Mitro showed it.
-- The code before it works with it.

create table public.memory_links (
  id uuid primary key default gen_random_uuid(),
  reader_id uuid not null references public.profiles (id) on delete cascade,
  one uuid not null references public.memories (id) on delete cascade,
  two uuid not null references public.memories (id) on delete cascade,
  relation text not null check (relation in ('same', 'different', 'own')),
  name text check (char_length(name) between 1 and 60),
  created_at timestamptz not null default now(),
  unique (one, two),
  check (one < two),
  check ((relation = 'own') = (name is not null))
);
create index memory_links_two on public.memory_links (two);
create index memory_links_reader on public.memory_links (reader_id);

create table public.memory_link_hides (
  one uuid not null references public.memories (id) on delete cascade,
  two uuid not null references public.memories (id) on delete cascade,
  reader_id uuid not null references public.profiles (id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (one, two),
  check (one < two)
);
create index memory_link_hides_two on public.memory_link_hides (two);
create index memory_link_hides_reader on public.memory_link_hides (reader_id);

do $$
declare
  name text;
begin
  foreach name in array array['memory_links', 'memory_link_hides'] loop
    execute format('alter table public.%I enable row level security', name);
    execute format('revoke all on public.%I from anon, authenticated', name);
    execute format('grant select on public.%I to authenticated', name);
    execute format('create policy %I on public.%I for select to authenticated'
      ' using (reader_id = (select auth.uid()))', 'own_' || name || '_read', name);
    execute format('grant insert, delete on public.%I to memory_writer', name);
    -- Both ends are pages of this reader. A wish about the answers is not a page.
    execute format('create policy %I on public.%I for insert to memory_writer with check ('
      ' reader_id = (select auth.uid()) and 2 = (select count(*) from public.memories m'
      '  where m.id in (one, two) and m.reader_id = (select auth.uid())'
      '   and m.kind <> ''preference''))', 'write_' || name, name);
    execute format('create policy %I on public.%I for delete to memory_writer'
      ' using (reader_id = (select auth.uid()))', 'remove_' || name, name);
  end loop;
end;
$$;
