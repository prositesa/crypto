"""E18's only TOOL verb and its bounded structured response (no authority verb)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError

from trader_domain.exec_machine import OrderState
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, frame_length
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import (
    MAX_INTENT_JSON_CHARS,
    IntentSchemaError,
    TradeIntent,
    parse_intent_value,
)
from trader_domain.risk_verdict import VerdictDecision

MAX_ENVELOPE_FIELDS = 4


class ToolWireError(ValueError):
    """A closed schema/size/encoding error; input and raw exceptions never escape."""


class ToolErrorCode(StrEnum):
    BAD_REQUEST = "TOOL.BAD_REQUEST"
    ORIGIN_REQUIRED = "TOOL.AI_ORIGIN_REQUIRED"
    ACTION_REFUSED = "TOOL.ACTION_REFUSED"
    BOOK_REFUSED = "TOOL.BOOK_REFUSED"
    RATE_LIMITED = "TOOL.INTAKE_RATE_LIMITED"
    UNAVAILABLE = "TOOL.UNAVAILABLE"


class _Wire(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _Envelope(_Wire):
    v: Literal[1]
    verb: Literal["intent.submit"]
    request_id: Annotated[
        StrictStr, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")
    ]
    intent: dict[str, object]


@dataclass(frozen=True, slots=True)
class ToolRequest:
    request_id: str
    intent: TradeIntent


class ToolRisk(_Wire):
    decision: VerdictDecision
    reason_codes: tuple[RiskCode, ...]
    verdict_hash: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]


class ToolExecStatus(StrEnum):
    REFUSED = "REFUSED"
    DUPLICATE = "DUPLICATE"
    NOT_SENT = "NOT_SENT"
    UNKNOWN_OUTCOME = "UNKNOWN_OUTCOME"
    RECORDED = "RECORDED"


class ToolExecution(_Wire):
    intent_id: StrictStr
    status: ToolExecStatus
    client_id: StrictStr | None
    order_state: OrderState | None
    code: RiskCode | None


class ToolReply(_Wire):
    v: Literal[1] = 1
    request_id: StrictStr | None
    error: ToolErrorCode | None
    risk: ToolRisk | None
    execution: ToolExecution | None


def _constant(_text: str) -> object:
    raise ToolWireError("BAD_REQUEST")


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ToolWireError("BAD_REQUEST")
        result[key] = value
    return result


def _document(text: str) -> dict[str, object]:  # noqa: C901 -- Keep one-pass JSON duplicates, intent-span and framing bounds together.
    """Decode each envelope value once and retain the original intent span bound."""
    decoder = json.JSONDecoder(
        parse_float=Decimal, parse_constant=_constant, object_pairs_hook=_pairs
    )
    index = 0

    def space(at: int) -> int:
        while at < len(text) and text[at] in " \t\r\n":
            at += 1
        return at

    index = space(index)
    if index >= len(text) or text[index] != "{":
        raise ToolWireError("BAD_REQUEST")
    index += 1
    result: dict[str, object] = {}
    while True:
        index = space(index)
        if index < len(text) and text[index] == "}":
            index = space(index + 1)
            if index != len(text):
                raise ToolWireError("BAD_REQUEST")
            return result
        key, index = decoder.raw_decode(text, index)
        if not isinstance(key, str) or key in result or len(result) >= MAX_ENVELOPE_FIELDS:
            raise ToolWireError("BAD_REQUEST")
        index = space(index)
        if index >= len(text) or text[index] != ":":
            raise ToolWireError("BAD_REQUEST")
        start = space(index + 1)
        value, index = decoder.raw_decode(text, start)
        if key == "intent" and index - start > MAX_INTENT_JSON_CHARS:
            raise ToolWireError("BAD_REQUEST")
        result[key] = value
        index = space(index)
        if index >= len(text):
            raise ToolWireError("BAD_REQUEST")
        if text[index] == "}":
            continue
        if text[index] != ",":
            raise ToolWireError("BAD_REQUEST")
        index = space(index + 1)
        if index >= len(text) or text[index] == "}":
            raise ToolWireError("BAD_REQUEST")


def decode_request(frame: bytes) -> ToolRequest:
    try:
        size = frame_length(frame[:FRAME_HEADER_BYTES])
        if len(frame) != size + FRAME_HEADER_BYTES:
            raise ToolWireError("BAD_REQUEST")
        document = _document(frame[FRAME_HEADER_BYTES:].decode("utf-8"))
        if type(document.get("v")) is not int:
            raise ToolWireError("BAD_REQUEST")
        envelope = _Envelope.model_validate(document)
        return ToolRequest(envelope.request_id, parse_intent_value(envelope.intent))
    except (ValueError, UnicodeError, RecursionError, ValidationError, IntentSchemaError):
        raise ToolWireError("BAD_REQUEST") from None


def encode_reply(reply: ToolReply) -> bytes:
    body = reply.model_dump_json().encode("utf-8")
    if not 0 < len(body) <= MAX_FRAME_BYTES:
        raise ToolWireError("BAD_REPLY")
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def decode_reply(frame: bytes) -> ToolReply:
    try:
        size = frame_length(frame[:FRAME_HEADER_BYTES])
        if len(frame) != size + FRAME_HEADER_BYTES:
            raise ToolWireError("BAD_REPLY")
        return ToolReply.model_validate_json(frame[FRAME_HEADER_BYTES:])
    except ValueError:
        raise ToolWireError("BAD_REPLY") from None
