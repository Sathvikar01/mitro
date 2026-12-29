-- First turn off the anonymous sign-in and deploy the code from before. The guests who are there stay
-- as accounts that this code refuses. Delete them with:
--   delete from auth.users where is_anonymous;
drop trigger if exists model_calls_guest on public.model_calls;
drop function if exists app.delete_old_guests(integer);
drop function if exists app.mark_sample();
drop function if exists app.delete_reader();
drop function if exists app.guest_spending();
drop function if exists app.mark_guest_call();
drop function if exists app.is_guest();
alter table public.model_calls drop column if exists by_guest;

-- The function of 20261229145000_living_memory.sql again.
create or replace function app.claim_dreams(most integer) returns table (reader uuid)
language sql security definer set search_path = '' as $$
  insert into public.dream_turns as t (reader_id)
  select p.id from public.profiles p
  left join public.dream_turns d on d.reader_id = p.id
  left join public.companion_settings c on c.reader_id = p.id
  where coalesce(c.dreams_enabled, true)
    and (d.claimed_at is null or d.claimed_at < now() - interval '6 hours')
    and not exists (select 1 from public.reading_sessions s where s.reader_id = p.id
      and s.last_activity_at > now() - interval '20 minutes')
    and (exists (select 1 from public.reader_events e
        left join public.memory_waiting w on w.event_id = e.event_id
        where e.reader_id = p.id and e.author = 'reader' and not e.without_memory
          and e.event_type in ('QUESTION_ASKED', 'REFLECTION_RECORDED', 'ANNOTATION_CREATED',
            'PASSAGE_HIGHLIGHTED', 'PREFERENCE_STATED')
          and e.payload ->> 'preset' is null and e.payload ->> 'scope' is distinct from 'session'
          and w.exhausted is not true
          and not exists (select 1 from public.memory_checkpoints k where k.event_id = e.event_id))
      or exists (select 1 from public.memories m where m.reader_id = p.id and m.status = 'active'
        and m.kind <> 'preference' and m.updated_at > coalesce(d.claimed_at, '-infinity')))
  order by d.claimed_at nulls first, p.id limit least(most, 20)
  on conflict (reader_id) do update set claimed_at = clock_timestamp()
    where t.claimed_at < now() - interval '6 hours'
  returning t.reader_id;
$$;
