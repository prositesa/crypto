"""Private test mechanics for exact frames; no application or delivery authority.

Only a trusted in-memory dummy port is used. Original supplied-context ownership
conventions apply: no hostile callback/introspection isolation, immutable-memory
erasure, clock, admission, provider state, journal or production integration.
Nested returned data may contain INTERNAL answer/repair text, not log-safe data.
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import NoReturn

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_context import GroundedContextView, PreparedGroundedContext
from trader_domain.brain_grounding import GroundingContractError
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_wire import (
    FRAME_HEADER_BYTES,
    MAX_FRAME_BYTES,
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallUsage,
    LinkFrame,
    LinkVerb,
    decode_frame,
    encode_frame,
)


@dataclass(frozen=True, slots=True, repr=False)
class GroundedFrameExchange:
    """Private result; a fixed repr does not make nested DTOs safe for logs."""

    inspection: GroundedContextView
    request_frame_sha256: str
    response_frame_sha256: str
    transport_result: BrainCallResult
    checked_output: Parsed | Abstain

    def __repr__(self) -> str:
        del self
        return "GroundedFrameExchange()"


def _refuse(code: str) -> NoReturn:
    raise GroundingContractError(code)


def _existing_code(error: Exception) -> str:
    return (
        GroundingContractError(error.code).code
        if type(error) is GroundingContractError
        else "UNAVAILABLE"
    )


def _exchange_closed(
    prepared: PreparedGroundedContext, exchange_frame: Callable[[bytes], bytes]
) -> tuple[str, GroundedFrameExchange | None]:
    request = view = request_frame = response_frame = decoded = result = checked = method = None
    stage = "INPUT"
    try:
        if type(prepared) is not PreparedGroundedContext or not callable(exchange_frame):
            return "INPUT", None
        stage = "OUTBOUND"
        request = prepared.outbound_request()
        stage = "INSPECTION"
        view = prepared.inspection()
        method = prepared.validate_result
        stage = "ENCODE"
        request_frame = encode_frame(LinkFrame(LinkVerb.CALL_REQUEST, request))
        request_digest = hashlib.sha256(request_frame).hexdigest()
        stage = "PORT"
        response_frame = exchange_frame(request_frame)
        if type(response_frame) is not bytes or len(response_frame) > (
            MAX_FRAME_BYTES + FRAME_HEADER_BYTES
        ):
            return "UNAVAILABLE", None
        response_digest = hashlib.sha256(response_frame).hexdigest()
        stage = "DECODE"
        decoded = decode_frame(response_frame, accept=frozenset({LinkVerb.CALL_RESULT}))
        result = decoded.body
        if type(result) is not BrainCallResult:
            return "UNAVAILABLE", None
        stage = "VALIDATE"
        checked = method(result)
        if type(checked) is not Parsed and type(checked) is not Abstain:
            return "UNAVAILABLE", None
        return "UNAVAILABLE", GroundedFrameExchange(
            view, request_digest, response_digest, result, checked
        )
    except Exception as error:  # noqa: BLE001 -- Discard foreign frames; retain fixed codes only.
        if stage == "PORT":
            fabricated = BrainCallResult(
                request_id=request.request_id,
                outcome=CallOutcome.ABSTAIN,
                reason=BrainReason.TIMEOUT,
                detail_code=None,
                provider_id=ProviderId(view.provider_id),
                account_id=request.account_id,
                model=request.model_id,
                model_reported=None,
                cli_version="1.0.0",
                output_json=None,
                output_sha256=None,
                started_utc_ns=0,
                received_utc_ns=0,
                latency_ms=0,
                usage=CallUsage(
                    input_tokens=None,
                    cached_input_tokens=None,
                    output_tokens=None,
                    reasoning_tokens=None,
                    cost_usd_estimate=None,
                ),
                exit_code=None,
                signal=None,
                stderr_sha256=None,
                quota_until_utc_ns=None,
                lockdown_ok=True,
            )
            return "UNAVAILABLE", GroundedFrameExchange(
                view, request_digest, "0" * 64, fabricated,
                Abstain(BrainReason.TIMEOUT, "fabricated port failure"),
            )
        code = (
            _existing_code(error)
            if stage in {"OUTBOUND", "INSPECTION", "VALIDATE"}
            else "UNAVAILABLE"
        )
        return code, None
    finally:
        del prepared, exchange_frame
        request = view = request_frame = response_frame = decoded = result = checked = method = None


def exchange_prepared_frame_once(
    prepared: PreparedGroundedContext, exchange_frame: Callable[[bytes], bytes]
) -> GroundedFrameExchange:
    """One fake-port exchange; ordinary failures leave only a fixed own exception."""
    code, answer = "UNAVAILABLE", None
    try:
        code, answer = _exchange_closed(prepared, exchange_frame)
    except Exception:  # noqa: BLE001 -- Outer shell clears unexpected checker failures.
        answer = None
    finally:
        del prepared, exchange_frame
    if answer is None:
        _refuse(code)
    return answer
