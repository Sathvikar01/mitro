"""Database access. Every reader query runs as that reader, so row level security applies.

`reader_tx` starts a transaction, switches to the `authenticated` role and sets the JWT claims
that `auth.uid()` reads. Both settings are transaction-local, which is safe with the Supabase
transaction pooler: the next transaction on the same connection starts clean.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool

Connection = AsyncConnection[DictRow]


class Database:
    def __init__(self, url: str) -> None:
        self.pool: AsyncConnectionPool[Connection] = AsyncConnectionPool(
            url,
            min_size=0,
            max_size=8,
            max_idle=60,
            timeout=10,
            open=False,
            check=AsyncConnectionPool.check_connection,
            # The transaction pooler does not keep prepared statements.
            kwargs={"row_factory": dict_row, "prepare_threshold": None, "autocommit": False},
        )

    @asynccontextmanager
    async def reader_tx(self, reader_id: UUID) -> AsyncIterator[Connection]:
        claims = json.dumps({"sub": str(reader_id), "role": "authenticated"})
        async with self.pool.connection() as conn, conn.transaction():
            await conn.execute(
                "select set_config('role', 'authenticated', true),"
                " set_config('request.jwt.claims', %s, true),"
                " set_config('request.jwt.claim.sub', %s, true)",
                (claims, str(reader_id)),
            )
            yield conn
