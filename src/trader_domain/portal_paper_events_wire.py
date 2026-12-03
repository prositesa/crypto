"""Closed PAPER subscription selectors and metadata on original AccountUpdate.

No financial values, Store, Clock or authority are created here. The original
Core owner subscribes to actual changes before constructing the sequence-zero ACK.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from trader_domain import admin_wire
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError, frame_length
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope

PAPER_ACCOUNT_EVENTS_VERSION: Final = 2
_NATIVE_MAX: Final = 2**63 - 1
_METADATA_FIELDS: Final = ("book", "venue_id", "segment", "generation")
_RequestId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
]


class PaperAccountSubscribeV2(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", allow_inf_nan=False)

    v: Literal[2]
    request_id: _RequestId
    verb: Literal["account.subscribe"]
    book: Literal["PAPER"]
    scope: VenueScope

    @field_validator("v", mode="before")
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != PAPER_ACCOUNT_EVENTS_VERSION:
            raise ValueError("native PAPER subscription version two required")
        return value

    @model_validator(mode="after")
    def paper_scope(self) -> Self:
        if self.scope.book is not RiskBook.PAPER:
            raise ValueError("PAPER subscription scope required")
        return self


_REQUEST: Final = TypeAdapter(PaperAccountSubscribeV2)


def _native(value: int) -> None:
    if type(value) is not int or not 0 <= value <= _NATIVE_MAX:
        raise WireError("invalid PAPER account metadata integer")


def encode_paper_subscribe(request: PaperAccountSubscribeV2) -> bytes:
    body = canonical_bytes(request.model_dump(mode="json"))
    if not 0 < len(body) <= MAX_FRAME_BYTES:
        raise WireError("PAPER subscription exceeds native frame")
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def decode_paper_subscribe(frame: bytes) -> PaperAccountSubscribeV2:
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    body = frame[FRAME_HEADER_BYTES:]
    if len(body) != size:
        raise WireError("PAPER subscription frame length differs")
    try:
        if canonical_bytes(loads_strict(body)) != body:
            raise WireError("PAPER subscription is not canonical")
        request = _REQUEST.validate_json(body, strict=True)
        if encode_paper_subscribe(request) != frame:
            raise WireError("PAPER subscription fields are not canonical")
    except (CanonicalJsonError, ValidationError, ValueError, TypeError):
        raise WireError("invalid PAPER subscription frame") from None
    return request


def paper_change_update(
    request: PaperAccountSubscribeV2, *, seq: int, as_of_utc_ns: int, generation: int
) -> admin_wire.AccountUpdate:
    """Sequence zero is the subscribed-before-ACK watermark; later rows invalidate reads."""
    _native(seq)
    _native(as_of_utc_ns)
    _native(generation)
    return admin_wire.AccountUpdate(
        v=1,
        request_id=request.request_id,
        verb="account.update",
        seq=seq,
        as_of_utc_ns=as_of_utc_ns,
        rows=(
            (
                ("book", "PAPER"),
                ("venue_id", request.scope.venue_id.value),
                ("segment", request.scope.segment.value),
                ("generation", generation),
            ),
        ),
    )


def paper_heartbeat_update(
    request: PaperAccountSubscribeV2, *, seq: int, as_of_utc_ns: int
) -> admin_wire.AccountUpdate:
    """A later empty-row heartbeat has no financial or source-freshness meaning."""
    _native(seq)
    _native(as_of_utc_ns)
    if seq == 0:
        raise WireError("PAPER subscription ACK requires scope metadata")
    return admin_wire.AccountUpdate(
        v=1,
        request_id=request.request_id,
        verb="account.update",
        seq=seq,
        as_of_utc_ns=as_of_utc_ns,
        rows=(),
    )


def paper_update_generation(
    request: PaperAccountSubscribeV2, update: admin_wire.AccountUpdate, *, expected_seq: int
) -> int | None:
    """Validate only the one scoped metadata row or a later heartbeat, never a balance."""
    _native(expected_seq)
    _native(update.seq)
    _native(update.as_of_utc_ns)
    if update.request_id != request.request_id or update.seq != expected_seq:
        raise WireError("PAPER account metadata binding differs")
    if not update.rows:
        if expected_seq == 0:
            raise WireError("PAPER subscription ACK requires scope metadata")
        return None
    if len(update.rows) != 1 or tuple(name for name, _ in update.rows[0]) != _METADATA_FIELDS:
        raise WireError("PAPER account metadata fields differ")
    row = update.rows[0]
    book, venue, segment, generation = (value for _, value in row)
    if (
        book != "PAPER"
        or venue != request.scope.venue_id.value
        or segment != request.scope.segment.value
    ):
        raise WireError("PAPER account metadata scope differs")
    if type(generation) is not int:
        raise WireError("invalid PAPER account metadata integer")
    _native(generation)
    return generation


def decode_paper_update(
    frame: bytes, request: PaperAccountSubscribeV2, *, expected_seq: int
) -> admin_wire.AccountUpdate:
    """Use the unchanged original AccountUpdate codec and request-bound gapless sequence."""
    update = admin_wire.decode_reply(frame)
    if not isinstance(update, admin_wire.AccountUpdate):
        raise WireError("PAPER account update required")
    paper_update_generation(request, update, expected_seq=expected_seq)
    return update
