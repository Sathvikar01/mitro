-- Undo of 20261227150000_payment_holds.sql. Run it by hand, only after the old code is live.
begin;
drop function app.hold_payment(uuid, numeric, numeric, uuid, numeric);
drop function app.settle_payment(uuid);
alter table public.paid_starts drop column request_id, drop column hold_inr;
delete from supabase_migrations.schema_migrations where version = '20261227150000';
commit;
