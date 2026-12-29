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
