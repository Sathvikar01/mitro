-- Undo 20261229145000_living_memory.sql. Turn the schedule off first: the newer code asks for these.
-- The reviews across books go, together with their suggestions. The answers of the reader to a
-- suggestion ("not right") are lost.
drop function app.claim_dreams(integer);
drop table public.dream_turns;
alter table public.companion_settings drop column dreams_enabled;
drop table public.memory_moments;
drop policy answer_memory_suggestions on public.memory_suggestions;
alter table public.memory_suggestions drop column seen_at, drop column dismissed_at;
delete from public.memory_reviews where book_id is null;

drop policy write_memory_suggestion_sources on public.memory_suggestion_sources;
create policy write_memory_suggestion_sources on public.memory_suggestion_sources
  for insert to memory_writer with check (
    reader_id = (select auth.uid())
    and exists (select 1 from public.memory_suggestions s
      join public.memory_reviews r on r.id = s.review_id
      join public.memories m on m.id = memory_id and m.book_id = r.book_id
      where s.id = suggestion_id and s.reader_id = (select auth.uid())
        and m.reader_id = (select auth.uid()) and m.status = 'active'
        and (m.event_ids @> array[memory_suggestion_sources.event_id]
          or exists (select 1 from public.memory_support p
            where p.memory_id = m.id and p.event_id = memory_suggestion_sources.event_id)))
    and exists (select 1 from public.reader_events e
      where e.event_id = memory_suggestion_sources.event_id and e.reader_id = (select auth.uid())
        and e.author = 'reader' and not e.without_memory));

drop policy write_memory_reviews on public.memory_reviews;
create policy write_memory_reviews on public.memory_reviews for insert to memory_writer
  with check (reader_id = (select auth.uid()) and app.can_read_book(book_id));
alter table public.memory_reviews alter column book_id set not null;
delete from supabase_migrations.schema_migrations where version = '20261229145000';
