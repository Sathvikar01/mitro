drop trigger clear_source_vectors on public.memories;
drop function app.clear_source_vectors();
alter table public.memory_checkpoints drop column source_embedding;
delete from supabase_migrations.schema_migrations where version = '20261229000000';
