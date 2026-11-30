"""E18 intent.submit: legacy v1, or v2 with display-only execution totals."""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, ValidationError

from trader_domain.contract_family import ContractVenue, QuantityUnit
from trader_domain.exec_machine import OrderState
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, frame_length
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import (
    MAX_INTENT_JSON_CHARS,
    IntentSchemaError,
    RiskBook,
    TradeIntent,
    parse_intent_value,
)
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import VenueId

MAX_ENVELOPE_FIELDS = 4
MAX_TOOL_FEE_ASSETS = 64
"""Bound display details; omitted currencies are counted, never converted or hidden."""
SUMMARY_REPLY_VERSION = 2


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
    v: Literal[1, 2]
    verb: Literal["intent.submit"]
    request_id: Annotated[
        StrictStr, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")
    ]
    intent: dict[str, object]


@dataclass(frozen=True, slots=True)
class ToolRequest:
    request_id: str
    intent: TradeIntent
    version: Literal[1, 2] = 1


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


DisplayDecimal = Annotated[
    StrictStr,
    Field(max_length=256, pattern=r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:E[+-]?[0-9]+)?$"),
]


class ToolFee(_Wire):
    asset: Annotated[StrictStr, Field(min_length=1, max_length=64)]
    amount: DisplayDecimal


class ToolExecutionSummary(_Wire):
    """Display-only quantities in native units and fees in their actual assets."""

    book: RiskBook
    venue_id: VenueId
    segment: ContractVenue
    symbol: Annotated[StrictStr, Field(min_length=1, max_length=128)]
    quantity_unit: QuantityUnit
    requested_quantity: DisplayDecimal | None
    confirmed_filled_quantity: DisplayDecimal | None
    remaining_quantity: DisplayDecimal | None
    completion_fraction: DisplayDecimal | None
    weighted_average_price: DisplayDecimal | None
    fees: Annotated[tuple[ToolFee, ...], Field(max_length=MAX_TOOL_FEE_ASSETS)]
    fees_complete: StrictBool
    fee_convention: Literal["COST_POSITIVE"] = "COST_POSITIVE"
    omitted_fee_assets: Annotated[StrictInt, Field(ge=0)]
    child_count: Annotated[StrictInt, Field(ge=0)]
    incomplete_reasons: tuple[Annotated[StrictStr, Field(max_length=128)], ...]
    audit_sequence: Annotated[StrictInt, Field(ge=0)] | None
    read_error_type: Annotated[StrictStr, Field(max_length=128)] | None


class ToolExecutionV2(ToolExecution):
    summary: ToolExecutionSummary | None


class ToolReplyV2(_Wire):
    v: Literal[2] = 2
    request_id: StrictStr | None
    error: ToolErrorCode | None
    risk: ToolRisk | None
    execution: ToolExecutionV2 | None


type ToolResponse = ToolReply | ToolReplyV2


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
        return ToolRequest(envelope.request_id, parse_intent_value(envelope.intent), envelope.v)
    except (ValueError, UnicodeError, RecursionError, ValidationError, IntentSchemaError):
        raise ToolWireError("BAD_REQUEST") from None


def encode_reply(reply: ToolResponse) -> bytes:
    body = reply.model_dump_json().encode("utf-8")
    if not 0 < len(body) <= MAX_FRAME_BYTES:
        raise ToolWireError("BAD_REPLY")
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def decode_reply(frame: bytes) -> ToolResponse:
    try:
        size = frame_length(frame[:FRAME_HEADER_BYTES])
        if len(frame) != size + FRAME_HEADER_BYTES:
            raise ToolWireError("BAD_REPLY")
        body = frame[FRAME_HEADER_BYTES:]
        document = json.loads(
            body.decode("utf-8"),
            parse_float=Decimal,
            parse_constant=_constant,
            object_pairs_hook=_pairs,
        )
        if not isinstance(document, dict) or type(document.get("v")) is not int:
            raise ToolWireError("BAD_REPLY")
        if document["v"] == SUMMARY_REPLY_VERSION:
            return ToolReplyV2.model_validate_json(body)
        return ToolReply.model_validate_json(body)
    except (ValueError, RecursionError):
        raise ToolWireError("BAD_REPLY") from None
