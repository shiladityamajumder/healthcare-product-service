"""Request-scoped correlation and trusted identity context."""

from __future__ import annotations

import uuid
from contextvars import ContextVar, Token
from dataclasses import dataclass


_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
_correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)
_api_version: ContextVar[str] = ContextVar("api_version", default="v1")
_identity: ContextVar["RequestIdentity | None"] = ContextVar("request_identity", default=None)


@dataclass(frozen=True, slots=True)
class RequestIdentity:
    """Gateway-supplied identity used only for auditing and observability."""

    user_id: uuid.UUID | None
    role: str | None


@dataclass(frozen=True, slots=True)
class ContextTokens:
    request_id: Token[str | None]
    correlation_id: Token[str | None]
    api_version: Token[str]
    identity: Token[RequestIdentity | None]


def set_request_context(
    *, request_id: str, correlation_id: str, api_version: str, identity: RequestIdentity
) -> ContextTokens:
    return ContextTokens(
        request_id=_request_id.set(request_id),
        correlation_id=_correlation_id.set(correlation_id),
        api_version=_api_version.set(api_version),
        identity=_identity.set(identity),
    )


def reset_request_context(tokens: ContextTokens) -> None:
    _request_id.reset(tokens.request_id)
    _correlation_id.reset(tokens.correlation_id)
    _api_version.reset(tokens.api_version)
    _identity.reset(tokens.identity)


def get_request_id() -> str | None:
    return _request_id.get()


def get_correlation_id() -> str | None:
    return _correlation_id.get()


def get_api_version() -> str:
    return _api_version.get()


def get_request_identity() -> RequestIdentity:
    return _identity.get() or RequestIdentity(user_id=None, role=None)
