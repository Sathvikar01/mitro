-- Mitro: what is wrong with the live app, for the alerts of the owner (docs/api.md, `GET /status`).
-- A row holds the pattern of a route and the class of the error. It never holds a reader or their words.
-- The code before it works with it.

create table public.server_errors (
  id bigint generated always as identity primary key,
  route text not null check (char_length(route) <= 200),
  kind text not null check (char_length(kind) <= 100),
  created_at timestamptz not null default now()
);
create index server_errors_time on public.server_errors (created_at);
alter table public.server_errors enable row level security;
revoke all on public.server_errors from anon, authenticated, memory_writer;

-- One bug that fails each request must not fill the database: at most 200 rows in one hour.
create function app.record_server_error(route text, kind text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  delete from public.server_errors e where e.created_at < now() - interval '14 days';
  if (select count(*) from public.server_errors e
      where e.created_at > now() - interval '1 hour') < 200 then
    insert into public.server_errors (route, kind) values (left(route, 200), left(kind, 100));
  end if;
end;
$$;

-- `last_code` is the result of the newest paid call, so an empty balance stays a problem at night,
-- when nobody asks. NULL: that call worked, or there is none.
create function app.live_problems() returns table
  (server_errors bigint, ai_calls bigint, ai_failed bigint, last_code text, spent_inr numeric)
language sql stable security definer set search_path = '' as $$
  select
    (select count(*) from public.server_errors e where e.created_at > now() - interval '1 hour'),
    (select count(*) from public.model_calls m where m.created_at > now() - interval '1 hour'),
    (select count(*) from public.model_calls m
      where m.created_at > now() - interval '1 hour' and m.status = 'error'),
    (select m.error_code from public.model_calls m
      where m.created_at > now() - interval '7 days' order by m.created_at desc limit 1),
    (select coalesce(sum(m.cost_inr), 0) from public.model_calls m
      where m.created_at > now() - interval '1 day');
$$;

revoke all on function app.record_server_error(text, text), app.live_problems()
  from public, anon, authenticated;
grant execute on function app.record_server_error(text, text), app.live_problems()
  to companion_service;
