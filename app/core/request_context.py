"""
The current request ID, available to code that has no access to
the request object (services, logging).

A ContextVar is per request: FastAPI runs each request in its own
context, including sync endpoints run in the thread pool.
"""

import re
import uuid
from contextvars import ContextVar

REQUEST_ID_HEADER = "X-Request-ID"

# Accepted from clients: letters, digits and - _ . : up to 128
# characters. Anything else is replaced with a generated ID, so a
# client cannot inject newlines or huge values into logs.
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._:\-]{1,128}$")

request_id_var: ContextVar[str | None] = ContextVar(
    "request_id",
    default=None,
)


def resolve_request_id(supplied: str | None) -> str:
    if supplied and _VALID_REQUEST_ID.fullmatch(supplied):
        return supplied

    return str(uuid.uuid4())


def get_request_id() -> str | None:
    return request_id_var.get()
