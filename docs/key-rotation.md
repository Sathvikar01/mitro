# Replace the old Supabase keys

State on 2026-12-26. **Only step 2 is open: the owner of the Supabase project must do it.** The old `anon` key
still works (tested: HTTP 200). A new secret key exists, so step 1 is done.

## What happened

The old `service_role` key was printed once, on 2026-12-25 at 00:51 UTC, in the output of a Supabase CLI
command in a coding session. So it is in a local session transcript, and it was in the context of the AI model
of that session. In phase 2 it was used again for the live checks, only as a shell variable.

| Place | Result of the search |
| --- | --- |
| All commits of all branches | 0 keys. `.env` and `.env.local` were never committed |
| JavaScript of the live site | 0 keys |
| Environment names of the Vercel project | No admin key |
| Reports and logs of the live checks | 0 keys |
| Local session transcripts | **1 transcript has the `service_role` and the `anon` key** |

There is no sign that another person used it. That was not proved: the project has no log for it that
was examined.

## What the key can do

It can list, make and delete accounts through the Auth API (tested: HTTP 200). The REST API of the
project is closed (tested: HTTP 503), so it cannot read memories there. Treat it as compromised.

## Steps

1. Supabase dashboard, project, **Settings, API keys**. Make a new **secret key** (`sb_secret_...`) for the
   live checks. Do not print it with the CLI. Set it in the shell as `SUPABASE_SECRET_KEY`.
2. On the tab for legacy keys, choose **Disable legacy API keys**. This stops `anon` and `service_role`.
3. No deployment change is necessary. The app uses the publishable key, and it checks sign-ins with
   the public ES256 key of the project. Do not rotate the signing key: that would sign out every reader.
4. Check: sign in on the live site, then run `uv run python -m scripts.memory_check <site>` in `backend/`.
   A request with the old key must give 401.
5. Delete the old transcript from `~/.claude/projects` when you do not need it.
