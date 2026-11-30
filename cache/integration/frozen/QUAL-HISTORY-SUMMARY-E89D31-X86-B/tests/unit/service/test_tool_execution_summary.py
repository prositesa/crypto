"""Versioned display projection DATA; these replies grant no trading authority."""

import asyncio
from dataclasses import replace
from decimal import Decimal, Inexact, localcontext
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.support import make_intent
from tests.unit.service.test_tool_sock import NoDispatch, frame
from trader.execution.engine import ExecStatus, ExecutionReport
from trader.execution.summary import ChildExecutionSummary, FeeTotal, unavailable_summary
from trader.sys.service.tool_intake import ToolIntake, ToolSubmission, reply_of
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.tool_wire import (
    MAX_TOOL_FEE_ASSETS,
    ToolReply,
    ToolReplyV2,
    ToolWireError,
    decode_reply,
    decode_request,
    encode_reply,
)
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap


def report(segment: ContractVenue, symbol: str) -> ExecutionReport:
    summary = replace(
        unavailable_summary(
            "summary-intent", RiskBook.PAPER, InstrumentKey(segment, symbol), "UNSET"
        ),
        requested_quantity=Decimal(2),
        confirmed_filled_quantity=Decimal(2),
        remaining_quantity=Decimal(0),
        completion_fraction=Decimal(1),
        weighted_average_price=Decimal("100.125"),
        fees=(FeeTotal("USDT", Decimal("0.02")), FeeTotal("USDC", Decimal("-0.01"))),
        fees_complete=True,
        children=(
            ChildExecutionSummary(
                client_id="child",
                order_id="order",
                state="FILLED",
                ordered_quantity=Decimal(2),
                recorded_cumulative_quantity=Decimal(2),
                confirmed_filled_quantity=Decimal(2),
                fill_history_complete=True,
            ),
        ),
        incomplete_reasons=(),
        audit_sequence=7,
        read_error_type=None,
    )
    return ExecutionReport("summary-intent", ExecStatus.RECORDED, summary=summary)


@pytest.mark.parametrize(
    ("segment", "symbol"),
    [
        (ContractVenue.USD_M, "BTCUSDT"),
        (ContractVenue.BYBIT_LINEAR, "BTCUSDT"),
        (ContractVenue.OKX_SWAP, "BTC-USDT-SWAP"),
        (ContractVenue.KRAKEN_PF, "PF_XBTUSD"),
    ],
)
def test_v2_transports_native_totals_and_actual_fee_assets_for_every_venue(
    segment: ContractVenue, symbol: str
) -> None:
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        reply = reply_of("request", ToolSubmission(None, report(segment, symbol)), version=2)
        decoded = decode_reply(encode_reply(reply))
    assert isinstance(decoded, ToolReplyV2)
    assert decoded.execution is not None
    summary = decoded.execution.summary
    assert summary is not None
    assert summary.segment is segment
    assert summary.symbol == symbol
    assert summary.confirmed_filled_quantity == "2"
    assert summary.weighted_average_price == "100.125"
    assert [(fee.asset, fee.amount) for fee in summary.fees] == [
        ("USDT", "0.02"),
        ("USDC", "-0.01"),
    ]
    assert summary.child_count == 1
    assert summary.fee_convention == "COST_POSITIVE"
    assert summary.audit_sequence == 7


def test_v1_reply_keeps_its_exact_old_bytes_even_with_an_internal_summary() -> None:
    reply = reply_of("request", ToolSubmission(None, report(ContractVenue.USD_M, "BTCUSDT")))
    expected = (
        b'{"v":1,"request_id":"request","error":null,"risk":null,"execution":'
        b'{"intent_id":"summary-intent","status":"RECORDED","client_id":null,'
        b'"order_state":null,"code":null}}'
    )
    assert isinstance(reply, ToolReply)
    assert encode_reply(reply) == len(expected).to_bytes(4, "big") + expected
    assert decode_reply(encode_reply(reply)) == reply


def test_v2_does_not_promote_an_unknown_send_outcome() -> None:
    original = replace(report(ContractVenue.USD_M, "BTCUSDT"), status=ExecStatus.UNKNOWN_OUTCOME)
    reply = reply_of("request", ToolSubmission(None, original), version=2)
    assert reply.execution is not None
    assert reply.execution.status == "UNKNOWN_OUTCOME"


def test_display_cap_reports_omitted_fee_assets_instead_of_claiming_complete_fees() -> None:
    assert MAX_TOOL_FEE_ASSETS == 64
    original = report(ContractVenue.USD_M, "BTCUSDT")
    assert original.summary is not None
    summary = replace(
        original.summary,
        fees=tuple(FeeTotal(f"ASSET{n}", Decimal(1)) for n in range(MAX_TOOL_FEE_ASSETS + 1)),
    )
    reply = reply_of("request", ToolSubmission(None, replace(original, summary=summary)), version=2)
    assert isinstance(reply, ToolReplyV2)
    assert reply.execution is not None
    assert reply.execution.summary is not None
    decoded = decode_reply(encode_reply(reply))
    assert isinstance(decoded, ToolReplyV2)
    assert decoded.execution is not None
    assert decoded.execution.summary is not None
    assert len(decoded.execution.summary.fees) == MAX_TOOL_FEE_ASSETS
    assert decoded.execution.summary.omitted_fee_assets == 1
    assert not decoded.execution.summary.fees_complete
    assert "FEE_DETAILS_TRUNCATED" in decoded.execution.summary.incomplete_reasons


@pytest.mark.parametrize("attack", ["numeric-money", "authority-field", "duplicate", "nan"])
def test_v2_summary_still_has_a_closed_exact_money_schema(attack: str) -> None:
    reply = reply_of(
        "request", ToolSubmission(None, report(ContractVenue.USD_M, "BTCUSDT")), version=2
    )
    body = encode_reply(reply)[4:].decode("utf-8")
    if attack == "numeric-money":
        body = body.replace('"confirmed_filled_quantity":"2"', '"confirmed_filled_quantity":2')
    elif attack == "authority-field":
        body = body.replace('"summary":{', '"summary":{"allow_live":true,')
    elif attack == "duplicate":
        body = body.replace('"v":2', '"v":2,"v":2', 1)
    else:
        body = body.replace('"weighted_average_price":"100.125"', '"weighted_average_price":"NaN"')
    encoded = body.encode("utf-8")
    with pytest.raises(ToolWireError, match="BAD_REPLY"):
        decode_reply(len(encoded).to_bytes(4, "big") + encoded)


def test_v2_is_only_a_report_version_and_cannot_enable_live_dispatch() -> None:
    async def scenario() -> None:
        backend = NoDispatch()
        intake = ToolIntake(
            cast("ProductionExecutionBootstrap", backend),
            ManualClock(1),
            maximum_per_minute=10,
            report_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        request = decode_request(frame(make_intent(book="LIVE"), v=2))
        assert request.version == 2
        reply = await intake.handle(request)
        assert isinstance(reply, ToolReplyV2)
        assert reply.execution is not None
        assert reply.execution.code == "NTC.LIVE_NOT_AUTHORIZED"
        assert reply.execution.summary is None
        assert backend.calls == 0

    asyncio.run(scenario())
