from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from mitro.alerts import record_server_error


class ApiError(Exception):
    """An expected failure. `code` is for the client, `message` is for the reader."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_found(what: str) -> ApiError:
    # The same answer for "does not exist" and "belongs to another reader".
    return ApiError(404, "not_found", f"{what} was not found.")


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, error: ApiError) -> JSONResponse:
        return JSONResponse({"error": {"code": error.code, "message": error.message}}, error.status)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        fields = [
            {"field": ".".join(str(p) for p in e["loc"][1:]), "problem": e["msg"]}
            for e in error.errors()
        ]
        return JSONResponse(
            {
                "error": {
                    "code": "invalid_request",
                    "message": "The request is not valid.",
                    "fields": fields,
                }
            },
            422,
        )

    # Starlette raises the error again after this answer, so the log of Vercel keeps the traceback.
    @app.exception_handler(Exception)
    async def _broken(request: Request, error: Exception) -> JSONResponse:
        # The pattern of the route, never the path: a path can hold the id of a reader's book.
        route = getattr(request.scope.get("route"), "path", "unknown")
        await record_server_error(request.app.state.db, f"{request.method} {route}", error)
        message = "Something went wrong. Try again."
        return JSONResponse({"error": {"code": "server_error", "message": message}}, 500)
