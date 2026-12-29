-- A disposable index of reader words. The checkpoint already owns the source event,
-- has reader RLS and cascades on deletion. Existing rows use the unindexed path.
alter table public.memory_checkpoints add column source_embedding extensions.vector(768);

-- Forget also covers supporting evidence and deletions caused by a lost source.
-- The checkpoint itself must survive so dreaming cannot restore a forgotten fact.
create function app.clear_source_vectors() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  update public.memory_checkpoints c set source_embedding = null
    from removed m where c.reader_id = m.reader_id and c.source_embedding is not null
      and (m.id = any(c.memory_ids) or c.event_id = any(m.event_ids));
  return null;
end;
$$;
revoke all on function app.clear_source_vectors() from public;
create trigger clear_source_vectors after delete on public.memories
  referencing old table as removed for each statement execute function app.clear_source_vectors();
