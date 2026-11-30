"""B2: actual signed-read/decoder paths, wire values DATA; no exchange calls or authority.

Primary contracts: bybit-exchange.github.io/docs/v5/account/account-info,
/v5/position and /v5/websocket/private/position. WS UNKNOWN is interim;
positive current WS producer/freshness composition is a REQUIRED later goal.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.adapters.bybit.test_signed_reads import DEADLINE, position_row, recon
from tests.unit.adapters.bybit.test_user_stream import decode, frame
from tests.unit.adapters.bybit.test_user_stream import position_row as stream_row
from tests.unit.adapters.read_support import LoopbackReader, bybit_list
from trader.adapters.base.user_stream import DecodedKind
from trader.adapters.bybit.key_reads import BybitKeyReads
from trader_domain.exchange_models import MarginType
from trader_domain.outcomes import OutcomeClass
from trader_domain.user_events import AccountEvent

if TYPE_CHECKING:
    from collections.abc import Mapping


def reader_for(info: object, *, trade_mode: object = 0) -> LoopbackReader:
    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        if target == "/v5/account/info":
            assert params == {}
            return 200, {"retCode": 0, "result": info}
        assert target == "/v5/position/list"
        symbol = "BTCPERP" if params["settleCoin"] == "USDC" else "BTCUSDT"
        return 200, bybit_list([position_row(symbol=symbol, tradeMode=trade_mode)])

    return LoopbackReader(handler)


@pytest.mark.parametrize("status", [3, 4, 5, 6])
@pytest.mark.parametrize(
    ("mode", "deprecated", "expected"),
    [("ISOLATED_MARGIN", 0, MarginType.ISOLATED), ("REGULAR_MARGIN", 1, MarginType.CROSSED)],
)
def test_unified_rest_margin_comes_from_actual_account_read_not_deprecated_position_mode(
    status: int,
    mode: str,
    deprecated: int,
    expected: MarginType,
) -> None:
    reader = reader_for({"unifiedMarginStatus": status, "marginMode": mode}, trade_mode=deprecated)
    result = asyncio.run(recon(reader).positions(None, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert {row.key.symbol for row in result.snapshot} == {"BTCUSDT", "BTCPERP"}
    assert {row.margin_type for row in result.snapshot} == {expected}
    assert [call.target for call in reader.calls] == [
        "/v5/account/info",
        "/v5/position/list",
        "/v5/position/list",
    ]
    assert [call.params["settleCoin"] for call in reader.calls[1:]] == ["USDT", "USDC"]
    assert len({call.request_id for call in reader.calls}) == 3  # Same native SignedReads sequence.
    assert not reader.refused


@pytest.mark.parametrize(
    "info",
    [
        {},
        {"unifiedMarginStatus": 5},
        {"marginMode": "ISOLATED_MARGIN"},
        {"unifiedMarginStatus": 1, "marginMode": "REGULAR_MARGIN"},
        {"unifiedMarginStatus": 5, "marginMode": "PORTFOLIO_MARGIN"},
        {"unifiedMarginStatus": 7, "marginMode": "ISOLATED_MARGIN"},
        {"unifiedMarginStatus": True, "marginMode": "ISOLATED_MARGIN"},
        {"unifiedMarginStatus": 5, "marginMode": 0},
    ],
)
def test_unknown_classic_portfolio_or_malformed_account_never_defaults_to_cross(
    info: object,
) -> None:
    reader = reader_for(info)
    result = asyncio.run(recon(reader).positions(None, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert [call.target for call in reader.calls] == ["/v5/account/info"]


def test_failed_actual_account_read_does_not_publish_a_position_snapshot() -> None:
    def handler(target: str, _params: Mapping[str, str]) -> tuple[int, object]:
        if target == "/v5/account/info":
            return 503, {"retCode": 10016}
        return 200, bybit_list([position_row(tradeMode=0)])

    reader = LoopbackReader(handler)
    assert asyncio.run(recon(reader).positions(None, deadline_ns=DEADLINE)).snapshot is None
    assert [call.target for call in reader.calls] == ["/v5/account/info"]


def test_repeated_rest_reads_refresh_the_actual_account_mode_without_cached_default() -> None:
    modes = iter(["ISOLATED_MARGIN", "REGULAR_MARGIN"])

    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        if target == "/v5/account/info":
            return 200, {
                "retCode": 0,
                "result": {"unifiedMarginStatus": 5, "marginMode": next(modes)},
            }
        symbol = "BTCPERP" if params["settleCoin"] == "USDC" else "BTCUSDT"
        return 200, bybit_list([position_row(symbol=symbol, tradeMode=0)])

    reader = LoopbackReader(handler)
    reads = recon(reader)

    async def case() -> None:
        first = await reads.positions(None, deadline_ns=DEADLINE)
        second = await reads.positions(None, deadline_ns=DEADLINE)
        assert first.snapshot is not None
        assert second.snapshot is not None
        assert {row.key.symbol for row in first.snapshot} == {"BTCUSDT", "BTCPERP"}
        assert {row.key.symbol for row in second.snapshot} == {"BTCUSDT", "BTCPERP"}
        assert {row.margin_type for row in first.snapshot} == {MarginType.ISOLATED}
        assert {row.margin_type for row in second.snapshot} == {MarginType.CROSSED}

    asyncio.run(case())
    assert len(reader.calls) == 6


@pytest.mark.parametrize("deprecated", [0, 1, None, True, "0"])
def test_stream_without_current_account_facts_never_guesses_mode_or_isolated_wallet(
    deprecated: object,
) -> None:
    verdict = decode(
        frame(
            "position",
            stream_row(
                tradeMode=deprecated,
                positionBalance="999",
                positionIM="24",
                positionIMByMp="24",
            ),
        )
    )
    assert verdict.kind is DecodedKind.EVENT
    (event,) = verdict.events
    assert isinstance(event, AccountEvent)
    assert event.positions is not None
    (position,) = event.positions
    assert position.margin_type is MarginType.UNKNOWN
    assert position.isolated_wallet is None  # Initial margin is not a proven wallet balance.


def test_reusable_actual_account_producer_reports_unread_position_indices_as_unknown() -> None:
    reader = reader_for({"unifiedMarginStatus": 5, "marginMode": "ISOLATED_MARGIN"})
    outcome, facts = asyncio.run(BybitKeyReads(reader).margin_facts(deadline_ns=DEADLINE))
    assert outcome.outcome_class is OutcomeClass.ACCEPTED
    assert facts is not None
    assert facts.unified_margin_status == 5
    assert facts.margin_mode == "ISOLATED_MARGIN"
    assert facts.position_indices is None
    assert [call.target for call in reader.calls] == ["/v5/account/info"]
