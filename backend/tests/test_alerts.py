"""The records of server errors, and the public list of problems that the alerts read."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from unittest import mock

import psycopg
import pytest
from fastapi.testclient import TestClient

from mitro import api


@pytest.fixture(autouse=True)
def clean(sql: Any) -> Iterator[None]:
    for _ in range(2):
        sql("delete from server_errors")
        sql("delete from model_calls")
        if _ == 0:
            yield


@pytest.fixture
def client(app_client: TestClient) -> TestClient:
    """Gives the answer that a browser gets. The usual client raises the error of the server."""
    app_client._transport.raise_server_exceptions = False  # type: ignore[attr-defined]
    return app_client


def problems(client: TestClient) -> list[str]:
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    return response.json()["problems"]


def call(sql: Any, status: str, code: str | None = None, cost: float = 0, ago: str = "0") -> None:
    sql(
        "insert into model_calls (request_id, service, model, status, error_code, latency_ms,"
        " cost_inr, created_at) values (gen_random_uuid(), 'chat', 'm', %s, %s, 1, %s,"
        " now() - %s::interval)", status, code, cost, ago)  # fmt: skip


def test_nothing_is_wrong(app_client: TestClient) -> None:
    assert problems(app_client) == []


def test_a_crash_is_recorded_without_the_path(client: TestClient, reader: Any, sql: Any) -> None:
    broken = mock.Mock(side_effect=RuntimeError("the words of a reader"))
    with mock.patch.object(client.app.state.db, "reader_tx", broken):  # type: ignore[attr-defined]
        response = client.get(f"/api/v1/books/{reader.id}", headers=reader.headers)
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "server_error"
    assert "words of a reader" not in response.text
    rows = sql("select route, kind from server_errors")
    assert [(r["route"], r["kind"]) for r in rows] == [
        ("GET /api/v1/books/{book_id}", "RuntimeError")
    ]
    assert problems(client) == ["server_errors"]
    sql("update server_errors set created_at = now() - interval '2 hours'")
    assert problems(client) == []


def test_the_reader_gets_an_answer_when_the_record_fails(client: TestClient, reader: Any) -> None:
    db = client.app.state.db  # type: ignore[attr-defined]
    down = mock.Mock(side_effect=psycopg.OperationalError("down"))
    with mock.patch.object(db, "reader_tx", down), mock.patch.object(db, "service_tx", down):
        response = client.get("/api/v1/me", headers=reader.headers)
    assert response.json()["error"]["code"] == "server_error"


def test_one_bug_cannot_fill_the_table(sql: Any) -> None:
    sql("select app.record_server_error('GET /x', 'KeyError') from generate_series(1, 250)")
    assert sql("select count(*) as n from server_errors")[0]["n"] == 200


def test_an_empty_balance_stays_a_problem_until_a_call_works(
    app_client: TestClient, sql: Any
) -> None:
    call(sql, "error", "insufficient_quota_error", ago="9 hours")
    assert problems(app_client) == ["ai_no_credit"]
    call(sql, "ok")
    assert problems(app_client) == []


def test_only_many_failures_of_the_ai_are_a_problem(app_client: TestClient, sql: Any) -> None:
    for _ in range(2):
        call(sql, "error", "timeout")
    assert problems(app_client) == []
    call(sql, "error", "timeout")
    assert problems(app_client) == ["ai_failing"]
    for _ in range(4):
        call(sql, "ok")
    assert problems(app_client) == []


def test_the_daily_limit_is_near(app_client: TestClient, sql: Any) -> None:
    limit = app_client.app.state.settings.daily_spend_limit_inr  # type: ignore[attr-defined]
    call(sql, "ok", cost=limit * 0.8)
    assert problems(app_client) == []
    call(sql, "ok", cost=limit * 0.15)
    assert problems(app_client) == ["ai_daily_limit_near"]


@pytest.mark.parametrize("role", ["anon", "authenticated", "companion_service"])
def test_no_role_reads_the_records(sql: Any, role: str) -> None:
    allowed = sql("select has_table_privilege(%s, 'public.server_errors', 'select') as yes", role)
    assert allowed[0]["yes"] is False


def test_the_route_is_in_the_api() -> None:
    assert any(getattr(r, "path", "") == "/api/v1/status" for r in api.router.routes)
