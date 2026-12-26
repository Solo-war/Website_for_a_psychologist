from __future__ import annotations

import logging
from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Класс: доменное исключение приложения для ошибок API.

    Отвечает за перенос HTTP-статуса, машиночитаемого кода ошибки и сообщения
    для формирования ответа в едином JSON-формате.
    """

    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(message)


def error_response(
    status_code: int,
    code: str,
    message: str,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Формирует JSONResponse в едином формате ошибки контракта API."""
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Регистрирует единые обработчики исключений в приложении FastAPI."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        # Запоздалый ответ 401 не должен сбрасывать cookie, выданную последующим входом.
        return error_response(exc.status_code, exc.code, exc.message)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        status_code_map = {
            404: ("NOT_FOUND", "Not Found", "Ресурс не найден."),
            405: ("METHOD_NOT_ALLOWED", "Method Not Allowed", "Метод не разрешён."),
        }
        mapped = status_code_map.get(exc.status_code)
        if mapped is not None:
            code, default_detail, localized_message = mapped
            message = (
                localized_message
                if not exc.detail or exc.detail == default_detail
                else str(exc.detail)
            )
        else:
            code = f"HTTP_{exc.status_code}"
            message = str(exc.detail) if exc.detail else "Ошибка запроса."
        return error_response(exc.status_code, code, message, headers=exc.headers)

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
