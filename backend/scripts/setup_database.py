"""Give the API its own database login. Run once after `supabase db push`.

Reads SUPABASE_DB_PASSWORD, SUPABASE_PROJECT_REF and SUPABASE_POOLER_HOST from .env and adds
DATABASE_URL (role serene_api, transaction pooler) and ADMIN_DATABASE_URL (role postgres).
"""

from __future__ import annotations

import secrets
from pathlib import Path
from urllib.parse import quote

import psycopg
from psycopg import sql

ENV = Path(__file__).resolve().parents[2] / ".env"


def main() -> None:
    lines = ENV.read_text().splitlines()
    env = dict(line.split("=", 1) for line in lines if "=" in line)
    ref, host = env["SUPABASE_PROJECT_REF"], env["SUPABASE_POOLER_HOST"]
    owner = quote(env["SUPABASE_DB_PASSWORD"], safe="")
    admin = f"postgresql://postgres.{ref}:{owner}@{host}:5432/postgres"
    password = secrets.token_urlsafe(32)
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(
            sql.SQL("alter role serene_api login password {}").format(sql.Literal(password))
        )
    api = f"postgresql://serene_api.{ref}:{password}@{host}:6543/postgres"
    kept = [x for x in lines if not x.startswith(("DATABASE_URL=", "ADMIN_DATABASE_URL="))]
    ENV.write_text("\n".join([*kept, f"DATABASE_URL={api}", f"ADMIN_DATABASE_URL={admin}"]) + "\n")
    print("serene_api can sign in; .env has both database addresses")


if __name__ == "__main__":
    main()
