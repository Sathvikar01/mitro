-- Serene Reads, Phase 1: reading foundation.
--
-- Rules this file enforces (the API enforces them first; this is the second lock):
--   * every reader-owned row is visible only to its reader (row level security);
--   * a shared demonstration book has owner_id NULL and is read-only for readers;
--   * passages are immutable source text: readers cannot change them;
--   * reader_events is append-only: a reader may insert, read and delete own events,
--     never update them;
--   * event_type decides the author, so model output cannot be stored as reader speech.

create extension if not exists vector with schema extensions;

create schema if not exists app;
grant usage on schema app to authenticated;

-- Profiles ---------------------------------------------------------------------
create table public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  display_name text check (char_length(display_name) between 1 and 80),
  answer_language text not null default 'en' check (answer_language in ('en', 'kn', 'hi')),
  -- Test and automation accounts. Phase 2 must ignore every row that belongs to one.
  is_synthetic boolean not null default false,
  -- Set only when the reader agrees that their history may feed the Phase 2 memory work.
  history_consent_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Books ------------------------------------------------------------------------
create table public.books (
  id uuid primary key,
  owner_id uuid references public.profiles (id) on delete cascade,
  title text not null check (char_length(title) between 1 and 500),
  author text check (char_length(author) <= 300),
  language text not null default 'en',
  format text not null check (format in ('epub', 'pdf', 'txt')),
  -- sha256 of the uploaded bytes, and of the normalised text. The second one identifies
  -- the edition: the same text in a different container has the same edition_hash.
  file_hash text not null check (file_hash ~ '^[0-9a-f]{64}$'),
  edition_hash text not null check (edition_hash ~ '^[0-9a-f]{64}$'),
  edition_label text,
  source_identifier text,
  rights_note text,
  chapter_count integer not null check (chapter_count > 0),
  passage_count integer not null check (passage_count > 0),
  word_count integer not null check (word_count > 0),
  created_at timestamptz not null default now()
);
create unique index books_owner_edition on public.books (owner_id, edition_hash) nulls not distinct;

create table public.chapters (
  id uuid primary key,
  book_id uuid not null references public.books (id) on delete cascade,
  ordinal integer not null check (ordinal >= 1),
  title text not null,
  first_seq integer not null check (first_seq >= 1),
  last_seq integer not null,
  source_location jsonb not null default '{}'::jsonb,
  check (last_seq >= first_seq),
  unique (book_id, ordinal),
  unique (id, book_id)
);

create table public.passages (
  id uuid primary key,
  book_id uuid not null,
  chapter_id uuid not null,
  -- Position in the whole book, from 1. Every spoiler rule compares this number.
  seq integer not null check (seq >= 1),
  ordinal integer not null check (ordinal >= 1),
  -- Same for every reader of the same edition: <edition 12>/c<chapter>/p<ordinal>/<text 8>.
  stable_key text not null,
  kind text not null default 'text' check (kind in ('text', 'heading', 'verse', 'break')),
  content text not null check (char_length(content) between 1 and 6000),
  text_hash text not null check (text_hash ~ '^[0-9a-f]{64}$'),
  source_location jsonb not null default '{}'::jsonb,
  search tsvector generated always as (to_tsvector('english', content)) stored,
  embedding extensions.vector (768),
  foreign key (book_id) references public.books (id) on delete cascade,
  foreign key (chapter_id, book_id) references public.chapters (id, book_id) on delete cascade,
  unique (book_id, seq),
  unique (id, book_id)
);
create index passages_search on public.passages using gin (search);
create index passages_chapter on public.passages (chapter_id, seq);

-- Reading ----------------------------------------------------------------------
create table public.reading_sessions (
  id uuid primary key,
  reader_id uuid not null references public.profiles (id) on delete cascade,
  book_id uuid not null references public.books (id) on delete cascade,
  started_at timestamptz not null default now(),
  last_activity_at timestamptz not null default now(),
  ended_at timestamptz,
  end_reason text check (end_reason in ('closed', 'inactive')),
  start_seq integer not null check (start_seq >= 1),
  end_seq integer check (end_seq >= 1),
  check ((ended_at is null) = (end_reason is null)),
  check (ended_at is null or ended_at >= started_at)
);
create index reading_sessions_reader on public.reading_sessions (reader_id, started_at desc);

create table public.reading_progress (
  reader_id uuid not null references public.profiles (id) on delete cascade,
  book_id uuid not null references public.books (id) on delete cascade,
  current_passage_id uuid not null,
  current_seq integer not null check (current_seq >= 1),
  -- The spoiler boundary. It never moves back on its own and never moves on a jump.
  furthest_seq integer not null check (furthest_seq >= 1),
  completed_at timestamptz,
  updated_at timestamptz not null default now(),
  primary key (reader_id, book_id),
  foreign key (current_passage_id, book_id) references public.passages (id, book_id) on delete cascade
);

create table public.highlights (
  id uuid primary key,
  reader_id uuid not null references public.profiles (id) on delete cascade,
  book_id uuid not null,
  passage_id uuid not null,
  start_offset integer not null check (start_offset >= 0),
  end_offset integer not null,
  quote text not null check (char_length(quote) between 1 and 6000),
  note text check (char_length(note) between 1 and 4000),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (end_offset > start_offset),
  foreign key (passage_id, book_id) references public.passages (id, book_id) on delete cascade
);
create index highlights_reader_book on public.highlights (reader_id, book_id);

-- Events -----------------------------------------------------------------------
create table public.reader_events (
  event_id uuid primary key default gen_random_uuid(),
  reader_id uuid not null references public.profiles (id) on delete cascade,
  book_id uuid references public.books (id) on delete cascade,
  passage_id uuid references public.passages (id) on delete cascade,
  session_id uuid references public.reading_sessions (id) on delete set null,
  event_type text not null,
  -- Who produced the words or the fact in the payload.
  author text not null check (author in ('reader', 'model', 'system')),
  payload jsonb not null check (jsonb_typeof(payload) = 'object' and pg_column_size(payload) < 32768),
  created_at timestamptz not null default now(),
  schema_version integer not null default 1 check (schema_version >= 1),
  idempotency_key text not null check (char_length(idempotency_key) between 8 and 200),
  unique (reader_id, idempotency_key),
  constraint reader_events_type_author check (
    (author = 'reader' and event_type in (
      'BOOK_IMPORTED', 'PASSAGE_HIGHLIGHTED', 'ANNOTATION_CREATED', 'QUESTION_ASKED',
      'TRANSCRIPT_CORRECTED', 'REFLECTION_RECORDED', 'PREFERENCE_STATED'))
    or (author = 'model' and event_type in ('VOICE_TRANSCRIBED', 'EXPLANATION_GENERATED'))
    or (author = 'system' and event_type in (
      'READING_SESSION_STARTED', 'READING_SESSION_ENDED', 'READING_POSITION_UPDATED'))
  )
);
create index reader_events_timeline on public.reader_events (reader_id, created_at desc, event_id);
create index reader_events_book on public.reader_events (reader_id, book_id, created_at desc);

create function app.reject_event_update() returns trigger language plpgsql as $$
begin
  -- The session link may be cleared when a session row is deleted. Nothing else may change.
  if to_jsonb(new) - 'session_id' = to_jsonb(old) - 'session_id' and new.session_id is null then
    return new;
  end if;
  raise exception 'reader_events is append-only' using errcode = 'insufficient_privilege';
end;
$$;
create trigger reader_events_append_only before update on public.reader_events
  for each row execute function app.reject_event_update();

-- Model call ledger --------------------------------------------------------------
-- Operational telemetry: cost, latency, retries, errors. It holds no reader text, so it
-- is not reader history and Phase 2 must not read it as evidence.
create table public.model_calls (
  id uuid primary key default gen_random_uuid(),
  reader_id uuid references public.profiles (id) on delete set null,
  request_id uuid not null,
  service text not null check (service in ('chat', 'stt', 'tts', 'translate', 'embedding')),
  model text not null,
  prompt_version text,
  attempt integer not null default 1 check (attempt >= 1),
  status text not null check (status in ('ok', 'invalid_output', 'error')),
  error_code text,
  latency_ms integer not null check (latency_ms >= 0),
  input_tokens integer,
  cached_tokens integer,
  output_tokens integer,
  characters integer,
  audio_seconds numeric(8, 2),
  cost_inr numeric(12, 6) not null default 0,
  created_at timestamptz not null default now()
);
create index model_calls_reader on public.model_calls (reader_id, created_at desc);

-- New accounts get a profile ------------------------------------------------------
create function app.handle_new_user() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id, display_name)
  values (new.id, nullif(left(trim(coalesce(new.raw_user_meta_data ->> 'display_name', '')), 80), ''));
  return new;
end;
$$;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function app.handle_new_user();

-- Row level security ----------------------------------------------------------------
create function app.can_read_book(target uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.books b
    where b.id = target and (b.owner_id is null or b.owner_id = (select auth.uid()))
  );
$$;

alter table public.profiles enable row level security;
alter table public.books enable row level security;
alter table public.chapters enable row level security;
alter table public.passages enable row level security;
alter table public.reading_sessions enable row level security;
alter table public.reading_progress enable row level security;
alter table public.highlights enable row level security;
alter table public.reader_events enable row level security;
alter table public.model_calls enable row level security;

-- Supabase grants broad defaults on public. Remove them, then grant what the API needs.
revoke all on all tables in schema public from anon, authenticated;

grant select on public.profiles to authenticated;
grant update (display_name, answer_language, history_consent_at, updated_at) on public.profiles to authenticated;
create policy own_profile_read on public.profiles for select to authenticated using (id = (select auth.uid()));
create policy own_profile_update on public.profiles for update to authenticated
  using (id = (select auth.uid())) with check (id = (select auth.uid()));

grant select, insert, delete on public.books to authenticated;
create policy readable_books on public.books for select to authenticated
  using (owner_id is null or owner_id = (select auth.uid()));
create policy import_own_books on public.books for insert to authenticated with check (owner_id = (select auth.uid()));
create policy delete_own_books on public.books for delete to authenticated using (owner_id = (select auth.uid()));

grant select, insert on public.chapters, public.passages to authenticated;
create policy readable_chapters on public.chapters for select to authenticated using (app.can_read_book(book_id));
create policy import_own_chapters on public.chapters for insert to authenticated with check (
  exists (select 1 from public.books b where b.id = book_id and b.owner_id = (select auth.uid())));
create policy readable_passages on public.passages for select to authenticated using (app.can_read_book(book_id));
create policy import_own_passages on public.passages for insert to authenticated with check (
  exists (select 1 from public.books b where b.id = book_id and b.owner_id = (select auth.uid())));

grant select, insert, update, delete on public.reading_sessions, public.reading_progress, public.highlights to authenticated;
create policy own_sessions on public.reading_sessions for all to authenticated
  using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()) and app.can_read_book(book_id));
create policy own_progress on public.reading_progress for all to authenticated
  using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()) and app.can_read_book(book_id));
create policy own_highlights on public.highlights for all to authenticated
  using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()) and app.can_read_book(book_id));

grant select, insert, delete on public.reader_events to authenticated;
create policy own_events_read on public.reader_events for select to authenticated using (reader_id = (select auth.uid()));
create policy own_events_delete on public.reader_events for delete to authenticated using (reader_id = (select auth.uid()));
create policy own_events_insert on public.reader_events for insert to authenticated with check (
  reader_id = (select auth.uid()) and (book_id is null or app.can_read_book(book_id)));

grant select, insert on public.model_calls to authenticated;
create policy own_calls_read on public.model_calls for select to authenticated using (reader_id = (select auth.uid()));
create policy own_calls_insert on public.model_calls for insert to authenticated with check (reader_id = (select auth.uid()));

-- The whole project shares one Sarvam account. The API stops paid calls when this passes a cap.
-- It returns one number and no reader data.
create function app.spend_today_inr() returns numeric
language sql stable security definer set search_path = '' as $$
  select coalesce(sum(cost_inr), 0) from public.model_calls where created_at > now() - interval '1 day';
$$;
create index model_calls_recent on public.model_calls (created_at);

revoke execute on all functions in schema app from public, anon;
grant execute on function app.spend_today_inr() to authenticated;
grant execute on function app.can_read_book(uuid) to authenticated;
revoke execute on function app.handle_new_user() from public, anon, authenticated;

-- API login role ---------------------------------------------------------------------
-- The backend signs in as this role. It owns nothing and can only become `authenticated`,
-- so a query that forgets the reader context reads nothing instead of everything.
-- scripts/setup_database.py sets its password and allows login.
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'serene_api') then
    create role serene_api noinherit nologin;
  end if;
exception when duplicate_object or unique_violation then null;
end $$;
grant authenticated to serene_api;
