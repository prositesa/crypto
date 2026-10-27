"""Value objects of the seam: request, response, deadlines and settings (AR-D-06).

"A request plus deadlines in, a response or a fault out." Nothing here knows an endpoint.

Phase 5 E7 appends the three approved writing methods as data. Empty target
allow-lists are the default; wire.prepare_request refuses an unlisted write
before I/O. A request object is not permission to trade. Kept sessions remain reads.
"""

import re
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from trader.adapters.base.transport.constants import (
    DEFAULT_USER_AGENT,
    LOOPBACK_HOSTS,
    MAX_CONCURRENT_REQUESTS_CEILING,
    MAX_DEADLINE_MS,
    MAX_HEADER_NAME_CHARS,
    MAX_HEADER_VALUE_CHARS,
    MAX_HEADERS,
    MAX_PARAM_NAME_CHARS,
    MAX_PARAM_VALUE_CHARS,
    MAX_QUERY_PARAMS,
    MAX_RESPONSE_BYTES_CEILING,
    MAX_STATUS,
    MAX_TARGET_CHARS,
    MIN_STATUS,
    RESERVED_REQUEST_HEADERS,
    SCHEME_HTTP,
)
from trader.adapters.base.transport.encoding import encode_query, normalize_origin, split_origin
from trader.adapters.base.transport.secret import Secret

_PATH: Final = re.compile(r"^/[A-Za-z0-9._~!$&'()*+,;=:@%/-]*$")
_PARAM_NAME: Final = re.compile(r"^[A-Za-z0-9_.-]+$")
_HEADER_NAME: Final = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")
_HEADER_VALUE: Final = re.compile(r"^[\x20-\x7e\t]*$")

_STRICT: Final = ConfigDict(frozen=True, extra="forbid", strict=True, arbitrary_types_allowed=True)


def _validated_path(value: str) -> str:
    if not _PATH.fullmatch(value) or ".." in value.split("/"):
        raise ValueError("path must start with / and hold only unreserved or %-encoded text")
    return value


class HttpMethod(StrEnum):
    """Append-only methods; E7 target checks precede all write I/O."""

    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    DELETE = "DELETE"


class Deadlines(BaseModel):
    """The time budget of one request, in milliseconds (GL 0.5: durations carry their unit).

    ``connect_ms`` bounds DNS, TCP and TLS together with each single wait inside them;
    ``write_ms`` each wait while the request is written (the key ``exec.http.write_timeout_ms``,
    EXECUTION.md section 13); ``read_ms`` each wait for the next piece of the response; and
    ``total_ms`` the whole request from the call of ``send`` to the last body byte, whatever the
    individual waits did. There are no defaults: a caller without a deadline is a bug.
    """

    model_config = _STRICT

    connect_ms: int = Field(gt=0, le=MAX_DEADLINE_MS)
    write_ms: int = Field(gt=0, le=MAX_DEADLINE_MS)
    read_ms: int = Field(gt=0, le=MAX_DEADLINE_MS)
    total_ms: int = Field(gt=0, le=MAX_DEADLINE_MS)


class HttpRequest(BaseModel):
    """One request: an origin, a path, an ordered query and extra headers.

    Query values and header values may be ``Secret``; they are unwrapped only when the bytes are
    written. ``repr`` and ``describe`` never show a value, only parameter and header NAMES.
    """

    model_config = _STRICT

    origin: str
    path: str
    query: tuple[tuple[str, str | Secret], ...] = ()
    headers: tuple[tuple[str, str | Secret], ...] = ()
    method: HttpMethod = HttpMethod.GET
    max_response_bytes: int | None = Field(default=None, gt=0, le=MAX_RESPONSE_BYTES_CEILING)

    @field_validator("origin")
    @classmethod
    def _origin(cls, value: str) -> str:
        return normalize_origin(value)

    @field_validator("path")
    @classmethod
    def _path(cls, value: str) -> str:
        return _validated_path(value)

    @field_validator("query")
    @classmethod
    def _query(
        cls, value: tuple[tuple[str, str | Secret], ...]
    ) -> tuple[tuple[str, str | Secret], ...]:
        if len(value) > MAX_QUERY_PARAMS:
            raise ValueError("too many query parameters")
        for name, content in value:
            if not name or len(name) > MAX_PARAM_NAME_CHARS or not _PARAM_NAME.fullmatch(name):
                raise ValueError("query parameter name is empty, too long or has odd characters")
            text = content.reveal() if isinstance(content, Secret) else content
            if len(text) > MAX_PARAM_VALUE_CHARS:
                raise ValueError("query parameter value is too long")
            try:
                text.encode("utf-8")
            except UnicodeEncodeError:
                raise ValueError("query parameter value has no UTF-8 form") from None
        return value

    @field_validator("headers")
    @classmethod
    def _headers(
        cls, value: tuple[tuple[str, str | Secret], ...]
    ) -> tuple[tuple[str, str | Secret], ...]:
        if len(value) > MAX_HEADERS:
            raise ValueError("too many headers")
        seen: set[str] = set()
        for name, content in value:
            lowered = name.lower()
            if not name or len(name) > MAX_HEADER_NAME_CHARS or not _HEADER_NAME.fullmatch(name):
                raise ValueError("header name is empty, too long or not a token")
            if lowered in RESERVED_REQUEST_HEADERS:
                raise ValueError(f"header {lowered} is set by the transport only")
            if lowered in seen:
                raise ValueError(f"header {lowered} is given twice")
            seen.add(lowered)
            text = content.reveal() if isinstance(content, Secret) else content
            if len(text) > MAX_HEADER_VALUE_CHARS or not _HEADER_VALUE.fullmatch(text):
                raise ValueError("header value is too long or holds a control or non-ASCII char")
        return value

    @model_validator(mode="after")
    def _target_length(self) -> Self:
        if len(self.target()) > MAX_TARGET_CHARS:
            raise ValueError("request target is too long")
        return self

    def target(self) -> str:
        """``path[?query]`` exactly as written on the request line. HOLDS SECRETS: never log it."""
        if not self.query:
            return self.path
        pairs = [
            (name, content.reveal() if isinstance(content, Secret) else content)
            for name, content in self.query
        ]
        return f"{self.path}?{encode_query(pairs)}"

    def describe(self) -> str:
        """``GET origin/path params=[names]``: safe for a log line or an exception text."""
        names = ",".join(name for name, _ in self.query)
        return f"{self.method.value} {self.origin}{self.path} params=[{names}]"

    def with_query(self, query: Sequence[tuple[str, str | Secret]]) -> "HttpRequest":
        """A copy with ``query`` replacing the query (validated again)."""
        return HttpRequest(
            origin=self.origin,
            path=self.path,
            query=tuple(query),
            headers=self.headers,
            method=self.method,
            max_response_bytes=self.max_response_bytes,
        )

    def with_headers(self, headers: Sequence[tuple[str, str | Secret]]) -> "HttpRequest":
        """A copy with ``headers`` replacing the headers (validated again)."""
        return HttpRequest(
            origin=self.origin,
            path=self.path,
            query=self.query,
            headers=tuple(headers),
            method=self.method,
            max_response_bytes=self.max_response_bytes,
        )

    def __repr__(self) -> str:
        """The description; no query value and no header value."""
        return f"HttpRequest({self.describe()} headers=[{','.join(n for n, _ in self.headers)}])"

    __str__ = __repr__


class HttpResponse(BaseModel):
    """A complete response. Any status is a response: 4XX, 418, 429 and 5XX are not faults."""

    model_config = _STRICT

    status: int = Field(ge=MIN_STATUS, le=MAX_STATUS)
    reason: str
    http_version: str
    headers: tuple[tuple[str, str], ...]
    body: bytes = Field(repr=False)
    elapsed_ms: int = Field(ge=0)
    body_available_mono_ns: int | None = Field(default=None, exclude_if=lambda value: value is None)

    def header(self, name: str) -> str | None:
        """The first value of header ``name`` (case-insensitive), or None."""
        values = self.header_values(name)
        return values[0] if values else None

    def header_values(self, name: str) -> tuple[str, ...]:
        """Every value of header ``name`` (case-insensitive), in the order received."""
        lowered = name.lower()
        return tuple(value for key, value in self.headers if key.lower() == lowered)

    def __repr__(self) -> str:
        """Status and body size only: the body can hold account data (SECURITY.md class S2)."""
        return f"HttpResponse(status={self.status}, body_bytes={len(self.body)})"

    __str__ = __repr__


class HttpTarget(BaseModel):
    """One exact origin/method/path tuple; no wildcard, query or authority claim."""

    model_config = _STRICT
    origin: str
    method: HttpMethod
    path: str

    @field_validator("origin")
    @classmethod
    def _origin(cls, value: str) -> str:
        return normalize_origin(value)

    @field_validator("path")
    @classmethod
    def _path(cls, value: str) -> str:
        if "*" in value or "%" in value:
            raise ValueError("literal unencoded target path required")
        return _validated_path(value)

    @field_validator("method")
    @classmethod
    def _writing_only(cls, value: HttpMethod) -> HttpMethod:
        if value is HttpMethod.GET:
            raise ValueError("a write target must name a writing method")
        return value

    @property
    def identity(self) -> tuple[str, HttpMethod, str]:
        return self.origin, self.method, self.path


def native_model_fields(value: BaseModel, expected: type[BaseModel]) -> dict[str, object]:
    """Native envelope plus Python mapping; never JSON-normalize unchecked inputs."""
    if type(value) is not expected:
        raise ValueError("native transport model kind required")
    private = value.__pydantic_private__
    if value.__pydantic_extra__ is not None or not (
        private is None or (type(private) is dict and not private)
    ):
        raise ValueError("transport model carries foreign state")
    data = value.__dict__
    names = value.__pydantic_fields_set__
    if (
        type(data) is not dict
        or set(data) != set(expected.model_fields)
        or type(names) is not set
        or not names <= set(expected.model_fields)
        or any(type(name) is not str for name in names)
    ):
        raise ValueError("transport model fields refused")
    return dict(data)


class TransportSettings(BaseModel):
    """What a transport is allowed to do. Every field is configuration, none has a hidden default
    that weakens a rule.

    ``allowed_origins`` is the only set of origins a request may name (an exchange REST base from
    the configuration, BX-CFG-01, the spot host of ``apiRestrictions``, BX-SEC-05, and the COIN-M
    host of the flatness read, BX-ACC-01); a request for any other origin is refused, so a
    tampered configuration or a bug cannot send a signed request to a foreign host.
    ``trust_anchor_file`` replaces the system trust store with the CA certificates in that PEM
    file (tests, pinning); None means the system store.
    ``allow_plaintext_loopback`` lets ``http://127.0.0.1`` and ``http://localhost`` origins exist
    (the loopback fault-injecting server, AR-D-06); any other plaintext origin is always refused.
    """

    model_config = _STRICT

    allowed_origins: frozenset[str] = Field(min_length=1)
    write_targets: tuple[HttpTarget, ...] = ()
    stream_session_targets: tuple[HttpTarget, ...] = ()
    max_response_bytes: int = Field(gt=0, le=MAX_RESPONSE_BYTES_CEILING)
    max_concurrent_requests: int = Field(gt=0, le=MAX_CONCURRENT_REQUESTS_CEILING)
    trust_anchor_file: Path | None = None
    allow_plaintext_loopback: bool = False
    user_agent: str = Field(
        default=DEFAULT_USER_AGENT, min_length=1, max_length=MAX_HEADER_VALUE_CHARS
    )

    @field_validator("write_targets", "stream_session_targets", mode="before")
    @classmethod
    def _native_targets(cls, value: object) -> tuple[HttpTarget, ...]:
        if type(value) is not tuple:
            raise ValueError("native immutable target set required")
        result = []
        for target in value:
            if type(target) is not HttpTarget:
                raise ValueError("native target kind required")
            result.append(
                HttpTarget.model_validate(native_model_fields(target, HttpTarget), strict=True)
            )
        return tuple(result)

    @field_validator("allowed_origins")
    @classmethod
    def _origins(cls, value: frozenset[str]) -> frozenset[str]:
        return frozenset(normalize_origin(item) for item in value)

    @field_validator("user_agent")
    @classmethod
    def _user_agent(cls, value: str) -> str:
        if not _HEADER_VALUE.fullmatch(value):
            raise ValueError("user agent holds a control or non-ASCII character")
        return value

    @model_validator(mode="after")
    def _plaintext_only_on_loopback(self) -> Self:
        targets = (*self.write_targets, *self.stream_session_targets)
        if len({target.identity for target in targets}) != len(targets):
            raise ValueError("targets must be unique within and across categories")
        for target in targets:
            if target.origin not in self.allowed_origins:
                raise ValueError("target origin is outside the allowed origins")
        for origin in self.allowed_origins:
            scheme, host, _ = split_origin(origin)
            if scheme == SCHEME_HTTP and not (
                self.allow_plaintext_loopback and host in LOOPBACK_HOSTS
            ):
                raise ValueError("a plaintext origin is allowed only on loopback in tests")
        return self
