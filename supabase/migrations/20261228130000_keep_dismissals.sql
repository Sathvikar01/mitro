-- Mitro: a removed connection stays removed when its memory is deleted.
--
-- The row of a dismissed connection is the only record of that decision. It could name a memory, and
-- the deletion of the memory took the row with it. Then the same two passages could come back. Now
-- the row lets go of the memory and of the reader's words first. A shown connection still goes away.

create function app.keep_dismissals() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  update public.connections set note = null, memory_id = null
    where memory_id = old.id and status = 'dismissed';
  return old;
end;
$$;
create trigger memories_keep_dismissals before delete on public.memories
  for each row execute function app.keep_dismissals();
revoke execute on function app.keep_dismissals() from public, anon, authenticated;
