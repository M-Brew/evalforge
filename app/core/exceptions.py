"""
Application errors and the API's error contract.

Services raise these instead of returning messages or relying on
string matching. A handler registered in app.main turns each one
into the same JSON structure:

    {"error": {"code": "EXPERIMENT_NOT_FOUND", "message": "..."}}

Subclasses set a default ``code``; a more specific subclass (for
example ``ExperimentNotFoundError``) only overrides that code, so
callers can catch the broad type (``NotFoundError``) or the
specific one.
"""

from typing import Any


class ApplicationError(Exception):
    code: str = "APPLICATION_ERROR"
    status_code: int = 400

    def __init__(
        self,
        message: str,
        code: str | None = None,
        status_code: int | None = None,
        details: Any = None,
    ):
        super().__init__(message)
        self.message = message
        self.code = code or type(self).code
        self.status_code = status_code or type(self).status_code
        self.details = details


class NotFoundError(ApplicationError):
    code = "RESOURCE_NOT_FOUND"
    status_code = 404


class ConflictError(ApplicationError):
    code = "RESOURCE_CONFLICT"
    status_code = 409


class ValidationError(ApplicationError):
    code = "VALIDATION_ERROR"
    status_code = 422


class AuthenticationError(ApplicationError):
    code = "NOT_AUTHENTICATED"
    status_code = 401


class PermissionDeniedError(ApplicationError):
    code = "PERMISSION_DENIED"
    status_code = 403


class ServiceUnavailableError(ApplicationError):
    code = "SERVICE_UNAVAILABLE"
    status_code = 503


def error_body(
    code: str,
    message: str,
    details: Any = None,
) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}

    if details is not None:
        error["details"] = details

    return {"error": error}
