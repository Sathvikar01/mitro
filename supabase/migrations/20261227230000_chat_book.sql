-- Mitro: a reader can choose the book that the chat is about.
--
-- Rules this file enforces:
--   * only a book that the reader can read can be chosen;
--   * a reader still cannot make or move a link. Only the webhook can do that;
--   * "Delete all history" can also clear what the sent messages were about.
-- It only adds. The code before it works with it, and uses the book that was read last.

alter table public.telegram_links
  add column book_id uuid references public.books (id) on delete set null,
  -- The choice holds until the reader reads another book after this moment.
  add column chosen_at timestamptz;
grant update (book_id, chosen_at) on public.telegram_links to authenticated;
create policy own_chat_book on public.telegram_links as restrictive for update to authenticated
  using (true) with check (book_id is null or app.can_read_book(book_id));

-- The day and the kind of a message stay, so that a day never gets two messages.
grant update (about) on public.deliveries to authenticated;
