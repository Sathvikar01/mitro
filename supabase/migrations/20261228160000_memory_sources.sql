-- Mitro: which statements each memory came from, so that a deletion hides only those.
--
-- After the deletion of a memory, the app hid every statement of the same run, because no link was
-- left. A checkpoint now names the memories that its statement supplied. Null means "not known", and
-- then the whole run stays hidden as before. The names go away together with the statement.
-- The code before it works with it.

alter table public.memory_checkpoints add column memory_ids uuid[];

-- The older runs of which every memory is still there. A statement that closed a memory is not in the
-- evidence of that memory, and the evidence of a memory ends at 40, so those runs stay unknown.
with known as (
  select r.id from public.memory_runs r
  where not exists (
    select 1 from public.memory_proposals p
    left join public.memories m on m.id = p.memory_id
    where p.run_id = r.id and p.outcome = 'accepted'
      and (p.action not in ('add', 'update') or m.id is null or cardinality(m.event_ids) >= 40))
)
update public.memory_checkpoints c set memory_ids = array(
  select p.memory_id from public.memory_proposals p
  join public.memories m on m.id = p.memory_id
  where p.run_id = c.run_id and p.outcome = 'accepted' and m.event_ids @> array[c.event_id])
from known where known.id = c.run_id;
