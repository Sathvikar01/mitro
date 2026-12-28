-- Undoes 20261228180000_memory_support.sql. Run it only after the older code is live.
-- The links to the later statements go. The memories and the statements stay.
create or replace function app.forget_deleted_evidence() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  delete from public.memories m using gone g
  where m.reader_id = g.reader_id and m.event_ids @> array[g.event_id];
  return null;
end;
$$;
drop table public.memory_support;
delete from supabase_migrations.schema_migrations where version = '20261228180000';
