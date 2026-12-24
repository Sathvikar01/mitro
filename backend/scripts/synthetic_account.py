"""Make or delete one synthetic account for browser checks.

    python -m scripts.synthetic_account create          # prints {"id", "email", "password"}
    python -m scripts.synthetic_account delete <id>

The account is marked is_synthetic, so its rows never count as real reader history.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

import httpx

from scripts.live_check import delete_account, new_account, owner_sql


async def create() -> None:
    async with httpx.AsyncClient(timeout=30) as http:
        user_id, email, password = await new_account(http, os.environ["SUPABASE_SECRET_KEY"])
    owner_sql("update profiles set is_synthetic = true where id = %s", user_id)
    print(json.dumps({"id": user_id, "email": email, "password": password}))


if __name__ == "__main__":
    if sys.argv[1:] == ["create"]:
        asyncio.run(create())
    elif len(sys.argv) == 3 and sys.argv[1] == "delete":
        found = owner_sql("select is_synthetic from profiles where id = %s", sys.argv[2])
        if found != [(True,)]:
            sys.exit("This is not a synthetic account. Nothing was deleted.")
        delete_account(sys.argv[2])
    else:
        sys.exit(__doc__)
