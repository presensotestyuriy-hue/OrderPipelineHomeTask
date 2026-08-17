from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ErrorBody(BaseModel):
    code: str
    msg: str


class SuccessResponse(BaseModel):
    """The one envelope shape every /api/* endpoint returns, success or failure - build via .ok()/.fail()."""

    success: bool
    data: Any | None = None
    error: ErrorBody | None = None

    @classmethod
    def ok(cls, data: Any = None) -> "SuccessResponse":
        return cls(success=True, data=data, error=None)

    @classmethod
    def fail(cls, code: str, msg: str) -> "SuccessResponse":
        return cls(success=False, data=None, error=ErrorBody(code=code, msg=msg))
