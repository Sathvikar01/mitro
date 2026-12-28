-- Undo of 20261227230000_chat_book.sql. Run it by hand, and only after the old code is live: the
-- new code gives an error without the columns. A code rollback alone needs no database change.
-- Undo the later migrations first. Only the choice of the book for the chat is lost.
begin;
revoke update (about) on public.deliveries from authenticated;
drop policy own_chat_book on public.telegram_links;
revoke update (book_id, chosen_at) on public.telegram_links from authenticated;
alter table public.telegram_links drop column book_id, drop column chosen_at;
delete from supabase_migrations.schema_migrations where version = '20261227230000';
commit;
