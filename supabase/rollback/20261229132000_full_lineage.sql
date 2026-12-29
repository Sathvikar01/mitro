-- Undoes 20261229132000_full_lineage.sql. Run it only after the older code is live.
-- A memory with more than 40 sources keeps them all. Then the wider limit stays too.
do $$
begin
  if exists (select 1 from public.memories where cardinality(event_ids) > 40) then
    raise notice 'a memory has more than 40 sources, so the limit of 400 stays';
  else
    alter table public.memories drop constraint memories_event_ids_check;
    alter table public.memories add constraint memories_event_ids_check
      check (cardinality(event_ids) between 1 and 40);
  end if;
end;
$$;
delete from supabase_migrations.schema_migrations where version = '20261229132000';
