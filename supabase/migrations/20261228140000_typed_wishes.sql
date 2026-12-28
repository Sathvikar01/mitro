-- Mitro: a wish that the reader typed stays a wish after each correction.
--
-- A correction is a new version with the correction as its only evidence. So a query of the evidence
-- did not find the typed wish any more. The new column goes from version to version, and it does not
-- depend on old versions or events that the reader can delete.
-- The code before it works with it.

alter table public.memories add column typed boolean not null default false;

alter table public.memories disable trigger user;
with recursive chain as (
  select m.id from public.memories m
  where exists (select 1 from public.reader_events e
    where e.event_id = any (m.event_ids) and e.event_type = 'PREFERENCE_STATED')
  union
  select m.id from public.memories m join chain on m.supersedes_id = chain.id
)
update public.memories m set typed = true from chain where m.id = chain.id;
alter table public.memories enable trigger user;
