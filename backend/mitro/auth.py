"""Verify Supabase access tokens locally with the project's public signing keys."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool

from mitro.db import Connection
from mitro.errors import ApiError
from mitro.events import without_memory

_bearer = HTTPBearer(auto_error=False)


class TokenVerifier:
    def __init__(self, supabase_url: str) -> None:
        self.issuer = f"{supabase_url.rstrip('/')}/auth/v1"
        self.keys = jwt.PyJWKClient(f"{self.issuer}/.well-known/jwks.json", lifespan=3600)

    def verify(self, token: str) -> UUID:
        key = self.keys.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["ES256", "RS256"],
            audience="authenticated",
            issuer=self.issuer,
            # A server clock that is one second slow must not refuse a new token. Only the expiry
            # limits a token, so the time of issue is not checked.
            options={"require": ["exp", "sub", "aud", "iss"], "verify_iat": False},
        )
        # A guest has the same role. What a guest may do is a question for the database: `is_guest`.
        if claims.get("role") != "authenticated":
            raise jwt.InvalidTokenError("not a signed-in reader")
        return UUID(claims["sub"])


async def current_reader(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> UUID:
    # The open page says it too: the session can fail to start, or the reader can delete it.
    without_memory.set(request.headers.get("x-mitro-memory") == "off")
    if credentials is None:
        raise ApiError(401, "not_signed_in", "Sign in to continue.")
    try:
        return await run_in_threadpool(request.app.state.verifier.verify, credentials.credentials)
    except jwt.PyJWKClientConnectionError as error:
        raise ApiError(503, "auth_unavailable", "Sign-in cannot be checked now.") from error
    except (jwt.PyJWTError, ValueError) as error:
        raise ApiError(401, "session_expired", "Your sign-in has ended. Sign in again.") from error


async def is_guest(conn: Connection) -> bool:
    """Does the reader of this transaction read without an account?

    The database says it, and not the token: a token is up to an hour old, so it still says "guest"
    after the reader made an account."""
    row = await (await conn.execute("select app.is_guest() as guest")).fetchone()
    return bool(row and row["guest"])


async def need_account(conn: Connection, message: str) -> None:
    if await is_guest(conn):
        raise ApiError(403, "account_needed", message)


Reader = Annotated[UUID, Depends(current_reader)]
