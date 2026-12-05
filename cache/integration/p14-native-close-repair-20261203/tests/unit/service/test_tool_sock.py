"""E18 transport grammar, shared quota and the pre-dispatch LIVE/origin refusal."""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.risk.support import make_intent
from trader.sys.service.tool_intake import ToolIntake, ToolQuota
from trader_domain.clock import ManualClock
from trader_domain.risk_records import plain_object
from trader_domain.tool_wire import ToolErrorCode, ToolWireError, decode_request

if TYPE_CHECKING:
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
    from trader_domain.risk_intent import TradeIntent


def frame(intent: TradeIntent, **changes: object) -> bytes:
    document: dict[str, object] = {
        "v": 1,
        "verb": "intent.submit",
        "request_id": "tool-1",
        "intent": plain_object(intent),
    }
    document.update(changes)
    body = json.dumps(document, separators=(",", ":")).encode()
    return len(body).to_bytes(4, "big") + body


def raw_frame(text: str) -> bytes:
    body = text.encode()
    return len(body).to_bytes(4, "big") + body


def test_nested_intent_preserves_exact_original_money_and_authority_fields() -> None:
    intent = make_intent()
    decoded = decode_request(frame(intent))
    assert decoded.intent == intent
    assert decoded.intent.sizing == intent.sizing
    assert decoded.intent.authority_ref == intent.authority_ref
    assert decoded.intent.authority_scope == intent.authority_scope


@pytest.mark.parametrize(
    "attack",
    [
        "outer_duplicate",
        "nested_duplicate",
        "unknown",
        "number_money",
        "nan",
        "infinity",
        "bool_version",
        "float_version",
        "text_intent",
        "trailing",
    ],
)
def test_closed_nested_json_refuses_before_admission(attack: str) -> None:
    encoded = frame(make_intent())[4:].decode()
    if attack == "outer_duplicate":
        encoded = encoded.replace('"v":1', '"v":1,"v":1', 1)
    elif attack == "nested_duplicate":
        encoded = encoded.replace('"book":"PAPER"', '"book":"PAPER","book":"LIVE"', 1)
    elif attack == "unknown":
        encoded = encoded.replace('"intent":{', '"intent":{"is_manual":true,', 1)
    elif attack in ("number_money", "nan", "infinity"):
        document = plain_object(make_intent())
        sizing = document["sizing"]
        assert isinstance(sizing, dict)
        old = json.dumps(sizing["value"])
        value = {"number_money": "0.003", "nan": "NaN", "infinity": "Infinity"}[attack]
        encoded = encoded.replace('"value":' + old, '"value":' + value, 1)
    elif attack == "bool_version":
        encoded = encoded.replace('"v":1', '"v":true', 1)
    elif attack == "float_version":
        encoded = encoded.replace('"v":1', '"v":1.0', 1)
    elif attack == "text_intent":
        external = json.loads(encoded)
        external["intent"] = json.dumps(external["intent"])
        encoded = json.dumps(external, separators=(",", ":"))
    else:
        encoded += "{}"
    with pytest.raises(ToolWireError, match="BAD_REQUEST"):
        decode_request(raw_frame(encoded))


def test_quota_is_one_service_window_and_exact_60s_releases_old_slots() -> None:
    clock = ManualClock(1)
    quota = ToolQuota(clock, 10)
    assert [quota.take() for _ in range(11)] == [True] * 10 + [False]
    clock.advance_ns(59_999_999_999)
    assert not quota.take()
    clock.advance_ns(1)
    assert quota.take()


class NoDispatch:
    calls = 0

    async def submit_tool(self, _intent: TradeIntent, *, deadline_ns: int) -> object:
        del deadline_ns
        self.calls += 1
        raise AssertionError("the rejected caller reached dispatch")


def test_live_is_typed_ntc_refusal_and_non_ai_cannot_bypass_authority() -> None:
    async def scenario() -> None:
        backend = NoDispatch()
        intake = ToolIntake(
            cast("ProductionExecutionBootstrap", backend),
            ManualClock(1),
            maximum_per_minute=10,
            report_wait_ms=1000,
        )
        live = make_intent(book="LIVE")
        reply = await intake.handle(decode_request(frame(live)))
        assert reply.error is None
        assert reply.risk is None
        assert reply.execution is not None
        assert reply.execution.status == "REFUSED"
        assert reply.execution.code == "NTC.LIVE_NOT_AUTHORIZED"
        manual = make_intent(
            origin="MANUAL",
            authority_ref=None,
            authority_kind=None,
            authority_valid_until_utc_ns=None,
            authority_scope=None,
        )
        rejected = await intake.handle(decode_request(frame(manual)))
        assert rejected.error is ToolErrorCode.ORIGIN_REQUIRED
        assert rejected.execution is None
        assert backend.calls == 0

    asyncio.run(scenario())
