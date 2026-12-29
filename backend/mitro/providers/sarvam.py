"""What the chat and the embeddings of Sarvam share: the client and the meaning of its errors."""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import SecretStr

from mitro.providers.base import ErrorCode

NAME = "sarvam"


def client(
    base_url: str, key: SecretStr, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    headers = {"api-subscription-key": key.get_secret_value()}
    return httpx.AsyncClient(base_url=base_url, headers=headers, transport=transport)


def classify(status: int, body: Any) -> ErrorCode | None:
    """An empty balance can look like a rate limit, but a second try cannot help."""
    error = body.get("error") if isinstance(body, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    return "rejected" if code == "insufficient_quota_error" else None
