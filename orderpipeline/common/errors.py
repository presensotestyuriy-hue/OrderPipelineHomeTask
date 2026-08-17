from __future__ import annotations

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from orderpipeline.common.response import SuccessResponse

logger = logging.getLogger(__name__)


class AppError(Exception):
    """base class for errors we turn into a JSON envelope"""

    status_code = HTTPStatus.INTERNAL_SERVER_ERROR
    code = "internal_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class InvalidRequestError(AppError):
    status_code = HTTPStatus.BAD_REQUEST
    code = "invalid_request"


class OrderNotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "order_not_found"


class OrderNotCancellableError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "order_not_cancellable"


class OrderNotAdvanceableError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "order_not_advanceable"


_HTTP_STATUS_CODES = {404: "not_found", 405: "method_not_allowed", 422: "invalid_request"}


def _fail(code: str, msg: str) -> dict:
    return SuccessResponse.fail(code, msg).model_dump()


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content=_fail(exc.code, exc.message))

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError):
        msg = "; ".join(f"{'.'.join(str(p) for p in e['loc'] if p != 'body')}: {e['msg']}" for e in exc.errors())
        return JSONResponse(status_code=HTTPStatus.BAD_REQUEST, content=_fail("invalid_request", msg))

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException):
        code = _HTTP_STATUS_CODES.get(exc.status_code, f"http_{exc.status_code}")
        return JSONResponse(status_code=exc.status_code, content=_fail(code, str(exc.detail)))

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception):
        logger.exception("Unhandled exception")
        return JSONResponse(
            status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
            content=_fail("internal_error", "An unexpected error occurred"),
        )
