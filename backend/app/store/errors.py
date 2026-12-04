"""Structured ErrorObject helpers matching Part 4 E6."""

from __future__ import annotations

from typing import Any

from app.models.enums import ErrorCode


class BuildCycleError(Exception):
    """Domain error carrying a canonical ErrorObject payload."""

    def __init__(
        self,
        error_code: ErrorCode,
        message: str,
        retryable: bool = False,
        tool: str | None = None,
        field_errors: list[dict[str, Any]] | None = None,
        what_could_not_be_determined: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.retryable = retryable
        self.tool = tool
        self.field_errors = field_errors or []
        self.what_could_not_be_determined = what_could_not_be_determined or []

    def to_error_object(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "error_code": self.error_code.value,
            "message": self.message,
            "retryable": self.retryable,
        }
        if self.tool is not None:
            payload["tool"] = self.tool
        if self.field_errors:
            payload["field_errors"] = self.field_errors
        if self.what_could_not_be_determined:
            payload["what_could_not_be_determined"] = self.what_could_not_be_determined
        return payload
