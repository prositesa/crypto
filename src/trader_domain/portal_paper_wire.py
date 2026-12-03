"""Closed PAPER account READ transport over the existing account.snapshot permission.

Only the original public projection bytes cross this boundary. The payload ceiling
is a transport allocation; the Core caller still supplies its separate source budget.
This module creates no Store, clock, peer authority, financial DTO or calculation.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from typing import Annotated, Final, Literal, Self, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from trader_domain.canonical_json import (
    CanonicalJsonError,
    canonical_bytes,
    canonical_sha256,
    loads_strict,
)
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError, frame_length
from trader_domain.paper_account_read import decode_paper_account_cut
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import Sha256Hex
from trader_domain.venue_models import VenueScope

PAPER_ACCOUNT_PAGE_MAX: Final = 64
PAPER_ACCOUNT_WIRE_VERSION: Final = 2
_MIN_BASE64URL_CHARS: Final = 2
_SQL63 = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]
_RequestId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
]
_Base64Url = Annotated[
    str,
    StringConstraints(strict=True, pattern=r"^[A-Za-z0-9_-]+$", max_length=MAX_FRAME_BYTES),
]
PaperAccountRefusalCode = Literal[
    "BAD_REQUEST", "CURSOR_CHANGED", "LIMIT", "SOURCE_UNAVAILABLE", "PEER_REFUSED"
]
_PAGE_FIELDS: Final = frozenset(
    {
        "schema",
        "book",
        "cut",
        "initialized",
        "after_sequence",
        "next_sequence",
        "has_more",
        "balances",
        "positions",
        "orders",
        "fills",
        "results",
        "source_bytes",
        "source_budget_basis",
    }
)
_SCOPES: Final = TypeAdapter(tuple[VenueScope, ...])


class _Closed(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", allow_inf_nan=False)


class PaperScopesQueryV2(_Closed):
    kind: Literal["SCOPES"]


class PaperPageQueryV2(_Closed):
    kind: Literal["PAGE"]
    scope: VenueScope
    after_sequence: _SQL63
    limit: Annotated[int, Field(strict=True, ge=1, le=PAPER_ACCOUNT_PAGE_MAX)]
    expected_cut_sha256: Sha256Hex | None

    @model_validator(mode="after")
    def paper_scope(self) -> Self:
        if self.scope.book is not RiskBook.PAPER:
            raise ValueError("PAPER account scope required")
        return self


PaperAccountQueryV2 = Annotated[PaperScopesQueryV2 | PaperPageQueryV2, Field(discriminator="kind")]


def _query_sha256(query: PaperAccountQueryV2) -> str:
    return canonical_sha256(
        {
            "v": 2,
            "verb": "account.snapshot",
            "book": "PAPER",
            "query": query.model_dump(mode="json"),
        }
    )


class _Wire(_Closed):
    v: Literal[2]

    @field_validator("v", mode="before")
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != PAPER_ACCOUNT_WIRE_VERSION:
            raise ValueError("native PAPER account version two required")
        return value


class PaperAccountRequestV2(_Wire):
    request_id: _RequestId
    verb: Literal["account.snapshot"]
    book: Literal["PAPER"]
    query: PaperAccountQueryV2

    def query_sha256(self) -> str:
        return _query_sha256(self.query)


class PaperAccountReplyV2(_Wire):
    request_id: _RequestId
    verb: Literal["account.snapshot"]
    book: Literal["PAPER"]
    query: PaperAccountQueryV2
    query_sha256: Sha256Hex
    cut_sha256: Sha256Hex | None
    body_base64url: _Base64Url
    body_sha256: Sha256Hex

    @model_validator(mode="after")
    def exact_projection(self) -> Self:
        if self.query_sha256 != _query_sha256(self.query):
            raise ValueError("PAPER account query hash differs")
        if isinstance(self.query, PaperScopesQueryV2):
            if self.cut_sha256 is not None:
                raise ValueError("scope discovery has no financial cut")
        elif self.cut_sha256 is None or (
            self.query.expected_cut_sha256 is not None
            and self.cut_sha256 != self.query.expected_cut_sha256
        ):
            raise ValueError("PAPER account cut differs")
        request = PaperAccountRequestV2(
            v=2, request_id=self.request_id, verb="account.snapshot", book="PAPER", query=self.query
        )
        body = _body_bytes(self.body_base64url, max_bytes=paper_payload_max_bytes(request))
        if hashlib.sha256(body).hexdigest() != self.body_sha256:
            raise ValueError("PAPER account body hash differs")
        _validate_body(self.query, body, cut_sha256=self.cut_sha256)
        return self


class PaperAccountRefusedV2(_Wire):
    request_id: _RequestId
    verb: Literal["refused"]
    book: Literal["PAPER"]
    query_sha256: Sha256Hex
    code: PaperAccountRefusalCode


PaperAccountResponseV2 = PaperAccountReplyV2 | PaperAccountRefusedV2
_REQUEST: Final = TypeAdapter(PaperAccountRequestV2)
_RESPONSE: Final[TypeAdapter[PaperAccountResponseV2]] = TypeAdapter(
    Annotated[PaperAccountResponseV2, Field(discriminator="verb")]
)


def _reply_document(request: PaperAccountRequestV2) -> dict[str, object]:
    return {
        "v": 2,
        "request_id": request.request_id,
        "verb": "account.snapshot",
        "book": "PAPER",
        "query": request.query.model_dump(mode="json"),
        "query_sha256": request.query_sha256(),
        "cut_sha256": None if isinstance(request.query, PaperScopesQueryV2) else "0" * 64,
        "body_base64url": "",
        "body_sha256": "0" * 64,
    }


def paper_payload_max_bytes(request: PaperAccountRequestV2) -> int:
    """Native payload ceiling BEFORE producer allocation; never a source-read grant."""
    remaining = MAX_FRAME_BYTES - len(canonical_bytes(_reply_document(request)))
    if remaining < _MIN_BASE64URL_CHARS:
        raise WireError("PAPER account metadata exceeds frame")
    groups, remainder = divmod(remaining, 4)
    return groups * 3 + (remainder - 1 if remainder >= _MIN_BASE64URL_CHARS else 0)


def _body_bytes(text: str, *, max_bytes: int) -> bytes:
    groups, remainder = divmod(max_bytes, 3)
    encoded_limit = groups * 4 + (remainder + 1 if remainder else 0)
    if len(text) > encoded_limit:
        raise ValueError("PAPER account body exceeds native allocation")
    try:
        body = base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("PAPER account body encoding refused") from None
    if len(body) > max_bytes or base64.urlsafe_b64encode(body).rstrip(b"=").decode("ascii") != text:
        raise ValueError("PAPER account body encoding refused")
    return body


def _validate_body(query: PaperAccountQueryV2, body: bytes, *, cut_sha256: str | None) -> None:
    parsed = loads_strict(body)
    if canonical_bytes(parsed) != body or type(parsed) is not dict:
        raise ValueError("canonical public PAPER projection required")
    document = cast("dict[str, object]", parsed)
    if isinstance(query, PaperScopesQueryV2):
        if set(document) != {"schema", "book", "scopes"} or (
            document["schema"] != "paper.account.scopes.v1" or document["book"] != "PAPER"
        ):
            raise ValueError("PAPER scope projection differs")
        scopes = _SCOPES.validate_json(canonical_bytes(document["scopes"]), strict=True)
        identities = tuple((scope.book, scope.venue_id, scope.segment) for scope in scopes)
        if any(scope.book is not RiskBook.PAPER for scope in scopes) or len(set(identities)) != len(
            scopes
        ):
            raise ValueError("PAPER scope projection differs")
    else:
        if set(document) != _PAGE_FIELDS or (
            document["schema"] != "paper.account.page.v1"
            or document["book"] != "PAPER"
            or type(document["after_sequence"]) is not int
            or document["after_sequence"] != query.after_sequence
        ):
            raise ValueError("PAPER page projection differs")
        if cut_sha256 is None:
            raise ValueError("PAPER page cut digest required")
        cut = decode_paper_account_cut(document["cut"], expected_sha256=cut_sha256)
        if cut.venue_id != query.scope.venue_id.value or cut.segment != query.scope.segment.value:
            raise ValueError("PAPER page scope differs")


def make_paper_account_reply(
    request: PaperAccountRequestV2, body: bytes, *, cut_sha256: str | None
) -> PaperAccountReplyV2:
    """Wrap ONLY original public canonical bytes, after an independent native byte ceiling."""
    if type(body) is not bytes or len(body) > paper_payload_max_bytes(request):
        raise WireError("PAPER account body exceeds native allocation")
    return PaperAccountReplyV2(
        v=2,
        request_id=request.request_id,
        verb="account.snapshot",
        book="PAPER",
        query=request.query,
        query_sha256=request.query_sha256(),
        cut_sha256=cut_sha256,
        body_base64url=base64.urlsafe_b64encode(body).rstrip(b"=").decode("ascii"),
        body_sha256=hashlib.sha256(body).hexdigest(),
    )


def paper_reply_body(reply: PaperAccountReplyV2) -> bytes:
    request = PaperAccountRequestV2(
        v=2, request_id=reply.request_id, verb="account.snapshot", book="PAPER", query=reply.query
    )
    return _body_bytes(reply.body_base64url, max_bytes=paper_payload_max_bytes(request))


def _pack(value: _Wire) -> bytes:
    body = canonical_bytes(value.model_dump(mode="json"))
    if not 0 < len(body) <= MAX_FRAME_BYTES:
        raise WireError("PAPER account frame size refused")
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def _decode[T: _Wire](frame: bytes, adapter: TypeAdapter[T]) -> T:
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    body = frame[FRAME_HEADER_BYTES:]
    if len(body) != size:
        raise WireError("PAPER account frame length differs")
    try:
        if canonical_bytes(loads_strict(body)) != body:
            raise WireError("noncanonical PAPER account frame")
        parsed = adapter.validate_json(body, strict=True)
        if _pack(parsed) != frame:
            raise WireError("noncanonical PAPER account fields")
    except (CanonicalJsonError, ValidationError, ValueError, TypeError):
        raise WireError("invalid PAPER account frame") from None
    else:
        return parsed


def encode_paper_account_request(value: PaperAccountRequestV2) -> bytes:
    return _pack(value)


def decode_paper_account_request(frame: bytes) -> PaperAccountRequestV2:
    return _decode(frame, _REQUEST)


def encode_paper_account_reply(value: PaperAccountResponseV2) -> bytes:
    return _pack(value)


def decode_paper_account_reply(frame: bytes) -> PaperAccountResponseV2:
    return _decode(frame, _RESPONSE)


def validate_paper_account_response(
    request: PaperAccountRequestV2, reply: PaperAccountResponseV2
) -> None:
    if (
        reply.request_id != request.request_id
        or reply.query_sha256 != request.query_sha256()
        or (isinstance(reply, PaperAccountReplyV2) and reply.query != request.query)
    ):
        raise WireError("PAPER account response belongs to another request")
