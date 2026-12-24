"""Try to reach one reader's data as another reader, on the deployed app and the hosted database.

    python -m scripts.isolation_check https://serene-reads.vercel.app

It makes two synthetic accounts and deletes them. It needs the same environment as live_check.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import uuid
from datetime import UTC, datetime

import httpx

from scripts.live_check import ENV, ROOT, create_account, delete_account, owner_sql

BOOK = "Title: Private Book\n\nCHAPTER ONE\n\nOnly the owner may read this line {mark}.\n"
TABLES = ("reader_events", "highlights", "books", "model_calls", "profiles")


async def main(target: str) -> bool:
    api, rest = f"{target}/api/v1", f"{ENV['SUPABASE_URL']}/rest/v1"
    public, secret = os.environ["SUPABASE_PUBLISHABLE_KEY"], os.environ["SUPABASE_SECRET_KEY"]
    results: list[dict[str, object]] = []

    def note(name: str, got: int, allowed: tuple[int, ...]) -> None:
        results.append({"check": name, "status": got, "passed": got in allowed})
        print("PASS" if got in allowed else "FAIL", got, name)

    async with httpx.AsyncClient(timeout=60) as http:
        owner, token = await create_account(http, secret, public)
        other, other_token = await create_account(http, secret, public)
        try:
            owner_sql("update profiles set is_synthetic = true where id = any(%s)", [owner, other])
            a = {"authorization": f"Bearer {token}"}
            b = {"authorization": f"Bearer {other_token}"}
            text = BOOK.format(mark=uuid.uuid4().hex).encode()
            files = {"file": ("private.txt", text)}
            made = await http.post(f"{api}/books", headers=a, files=files)
            note("owner imports a book", made.status_code, (201,))
            book = made.json()["book"]["id"]
            chapter = (await http.get(f"{api}/books/{book}/chapters/1", headers=a)).json()
            passage, highlight = chapter["passages"][1]["id"], str(uuid.uuid4())
            mark = {"id": highlight, "passage_id": passage, "start_offset": 0, "end_offset": 8}
            kept = await http.post(f"{api}/books/{book}/highlights", headers=a, json=mark)
            note("owner highlights a passage", kept.status_code, (201,))

            for name, headers in (("no token", {}), ("bad token", {"authorization": "Bearer x"})):
                got = await http.get(f"{api}/books", headers=headers)
                note(f"{name}: list books", got.status_code, (401,))
            session = {"session_id": str(uuid.uuid4())}
            for method, path, body in (
                ("GET", f"/books/{book}", None),
                ("GET", f"/books/{book}/chapters/1", None),
                ("GET", f"/books/{book}/search?q=owner", None),
                ("POST", f"/books/{book}/sessions", session),
                ("POST", f"/books/{book}/highlights", {**mark, "id": str(uuid.uuid4())}),
                ("PATCH", f"/highlights/{highlight}", {"note": "changed by another reader"}),
                ("DELETE", f"/highlights/{highlight}", None),
                ("DELETE", f"/books/{book}", None),
            ):
                got = await http.request(method, api + path, headers=b, json=body)
                shown = path.replace(book, "<book>").replace(highlight, "<highlight>")
                note(f"other reader: {method} {shown}", got.status_code, (404,))

            # The REST API of Supabase is off. It let a reader write events with any author.
            key = {**a, "apikey": public}
            for table in TABLES:
                got = await http.get(f"{rest}/{table}?select=*&limit=1", headers=key)
                note(f"Supabase REST: read {table}", got.status_code, (401, 403, 404, 503))
            forged = {
                "reader_id": owner,
                "book_id": book,
                "event_type": "EXPLANATION_GENERATED",
                "author": "model",
                "payload": {"answer": "forged"},
                "idempotency_key": "forged",
            }
            got = await http.post(f"{rest}/reader_events", headers=key, json=forged)
            note("Supabase REST: write a forged event", got.status_code, (401, 403, 404, 503))
        finally:
            delete_account(owner)
            delete_account(other)
    passed = sum(bool(r["passed"]) for r in results)
    report = {
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "passed": passed,
        "total": len(results),
        "results": results,
    }
    path = ROOT / "docs/reports/isolation-deployed.json"
    path.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(f"{passed}/{len(results)} passed")
    return passed == len(results)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(0 if asyncio.run(main(sys.argv[1].rstrip("/"))) else 1)
