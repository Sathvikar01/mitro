-- Mitro: a reader can save the exact words of a note or a reflection as a memory of its book.
-- Such a memory has `typed`, like a wish. The checkpoint of the event names it, so a run does not make
-- a second memory of the same words, and the words stay hidden when the reader deletes the memory.
-- The code before it works with it.

grant update (memory_ids) on public.memory_checkpoints to memory_writer;
create policy name_memory_checkpoints on public.memory_checkpoints for update to memory_writer
  using (reader_id = (select auth.uid())) with check (reader_id = (select auth.uid()));
