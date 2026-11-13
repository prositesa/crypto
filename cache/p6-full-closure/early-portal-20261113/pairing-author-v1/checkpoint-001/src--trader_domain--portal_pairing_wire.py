"""L12 deploy-to-portal operator DATA, never browser authentication.

The local contract is v1 canonical JSON, one length-prefixed frame and EOF.
Only successful private issue/revoke replies exist; refusal closes the channel.
No UID, authenticated flag, browser code, token or Core verb is an input.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from trader_domain.canonical_json import canonical_bytes, loads_strict

FRAME_HEADER_BYTES: Final = 4
MAX_FRAME_BYTES: Final = 1024
MAX_MILLISECONDS: Final = 2**63 - 1
_Digest = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]
_Code = Annotated[str, Field(strict=True, pattern=r"^[A-Z2-7]{8}$")]
_Milliseconds = Annotated[int, Field(strict=True, ge=0, le=MAX_MILLISECONDS)]


class PairingWireError(ValueError):
    """A fixed refusal containing no foreign bytes or private reply material."""

    def __init__(self) -> None:
        super().__init__("PORTAL_PAIRING_FRAME_REFUSED")


class _Closed(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", revalidate_instances="always",
        hide_input_in_errors=True, allow_inf_nan=False,
    )

    @field_validator("v", mode="before", check_fields=False)
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise PairingWireError
        return value


class PairRequest(_Closed):
    v: Literal[1]
    verb: Literal["pair"]


class UnpairRequest(_Closed):
    v: Literal[1]
    verb: Literal["unpair"]
    device_digest: _Digest


class PairReply(_Closed):
    v: Literal[1]
    verb: Literal["pair.result"]
    code: _Code = Field(repr=False)
    issued_ms: _Milliseconds
    expires_ms: _Milliseconds

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.expires_ms < self.issued_ms:
            raise PairingWireError
        return self


class UnpairReply(_Closed):
    v: Literal[1]
    verb: Literal["unpair.result"]
    changed: StrictBool


PairingRequest = PairRequest | UnpairRequest
PairingReply = PairReply | UnpairReply


def payload_size(header: bytes) -> int:
    if type(header) is not bytes or len(header) != FRAME_HEADER_BYTES:
        raise PairingWireError
    size = int.from_bytes(header, "big")
    if not 0 < size <= MAX_FRAME_BYTES:
        raise PairingWireError
    return size


def _body(frame: bytes) -> bytes:
    if type(frame) is not bytes:
        raise PairingWireError
    size = payload_size(frame[:FRAME_HEADER_BYTES])
    if len(frame) != FRAME_HEADER_BYTES + size:
        raise PairingWireError
    return frame[FRAME_HEADER_BYTES:]


def _decode(frame: bytes, kinds: tuple[type[_Closed], ...]) -> _Closed:
    try:
        body = _body(frame)
        value = loads_strict(body)
        if type(value) is not dict or canonical_bytes(value) != body:
            raise PairingWireError
        verb = value.get("verb")
        for kind in kinds:
            if kind.model_fields["verb"].default == verb:
                return kind.model_validate(value, strict=True)
        # Required Literal fields have no default; select using their schema.
        for kind in kinds:
            literal = kind.model_fields["verb"].annotation
            if getattr(literal, "__args__", ()) == (verb,):
                return kind.model_validate(value, strict=True)
    except (ValueError, TypeError):
        raise PairingWireError from None
    raise PairingWireError


def decode_request(frame: bytes) -> PairingRequest:
    native = _decode(frame, (PairRequest, UnpairRequest))
    if type(native) is PairRequest or type(native) is UnpairRequest:
        return native
    raise PairingWireError


def decode_reply(frame: bytes) -> PairingReply:
    native = _decode(frame, (PairReply, UnpairReply))
    if type(native) is PairReply or type(native) is UnpairReply:
        return native
    raise PairingWireError


def _encode(value: _Closed, kinds: tuple[type[_Closed], ...]) -> bytes:
    kind = type(value)
    if kind not in kinds:
        raise PairingWireError
    try:
        native = kind.model_validate(
            {name: getattr(value, name) for name in kind.model_fields}, strict=True,
        )
        body = canonical_bytes(native.model_dump(mode="json", warnings="error"))
        if not 0 < len(body) <= MAX_FRAME_BYTES:
            raise PairingWireError
        return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body
    except (ValueError, TypeError):
        raise PairingWireError from None


def encode_request(value: PairingRequest) -> bytes:
    return _encode(value, (PairRequest, UnpairRequest))


def encode_reply(value: PairingReply) -> bytes:
    return _encode(value, (PairReply, UnpairReply))
