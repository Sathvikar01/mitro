"""HTTP routes of the living memory. docs/living-memory.md is the contract with the web app."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from mitro.auth import Reader
from mitro.memory import insights, moments

router = APIRouter(prefix="/api/v1")


class SeenBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[UUID] = Field(max_length=100)


class PlaceBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seq: int = Field(ge=1, le=2_000_000_000)
    session_id: UUID


@router.get("/insights")
async def read_insights(request: Request, reader: Reader) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await insights.all_insights(conn, reader)


@router.post("/insights/seen", status_code=204)
async def see_insights(request: Request, reader: Reader, body: SeenBody) -> None:
    async with request.app.state.db.reader_tx(reader) as conn:
        await insights.mark_seen(conn, reader, body.ids)


@router.post("/insights/{insight_id}/dismissal", status_code=204)
async def dismiss_insight(request: Request, reader: Reader, insight_id: UUID) -> None:
    async with request.app.state.db.reader_tx(reader) as conn:
        await insights.dismiss(conn, reader, insight_id)


@router.post("/books/{book_id}/moments")
async def find_moment(
    request: Request, reader: Reader, book_id: UUID, body: PlaceBody
) -> dict[str, Any]:
    """An earlier thought that belongs to the page that the reader has just reached, or null."""
    state = request.app.state
    return {
        "moment": await moments.find(
            state.db, state.sarvam, reader, book_id, body.seq, body.session_id
        )
    }


@router.post("/moments/{moment_id}/dismissal", status_code=204)
async def dismiss_moment(request: Request, reader: Reader, moment_id: UUID) -> None:
    async with request.app.state.db.reader_tx(reader) as conn:
        await moments.dismiss(conn, reader, moment_id)
