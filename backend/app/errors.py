from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.config import settings

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Predictable domain/API error rendered in unified JSON format."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(message)


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    """Build a JSONResponse matching the contract error envelope."""
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register unified exception handlers on the FastAPI application."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        response = error_response(exc.status_code, exc.code, exc.message)
        if (
            exc.status_code == 401
            and exc.code == "UNAUTHENTICATED"
            and settings.COOKIE_NAME in request.cookies
        ):
            response.delete_cookie(
                key=settings.COOKIE_NAME,
                path="/",
                httponly=True,
                samesite="lax",
                secure=settings.COOKIE_SECURE,
            )
        return response

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = "; ".join(
            f"{'.'.join(str(part) for part in err.get('loc', ()))}: {err.get('msg', 'Invalid value')}"
            for err in exc.errors()
        )
        message = f"Некорректные входные данные: {details}" if details else "Некорректные входные данные."
        return error_response(422, "VALIDATION_ERROR", message)

    @app.exception_handler(OperationalError)
    async def handle_db_operational_error(
        _request: Request, exc: OperationalError
    ) -> JSONResponse:
        logger.exception("Database operational error: %s", exc)
        return error_response(503, "DATABASE_UNAVAILABLE", "База данных недоступна.")

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server error: %s", exc)
        return error_response(500, "INTERNAL_ERROR", "Внутренняя ошибка сервера.")
