-- Mitro: what each passage showed when the model was asked about it, so that no passage is asked
-- about twice. Keys are "situation:passage id:checksum of the question", values are 0, 1 or 2.
-- It holds no text.
-- It only adds. The code before it works with it.
alter table public.connection_checks add column answers jsonb not null default '{}'
  check (jsonb_typeof(answers) = 'object');
