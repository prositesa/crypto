"""Original decoder/broker capture DATA, without a native financial acceptance claim."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING

from tests.unit.paper import Inputs, profile
from tests.unit.paper.test_feed import BTC, native_rig
from trader.adapters.paper.feed import PaperTradeUnavailable
from trader.marketdata.paper_capture import CaptureReadError, RawPaperCapture

if TYPE_CHECKING:
    from trader.marketdata.events import NativeData
    from trader_domain.paper_capture import CapturedMarketInputs


def _captured(inputs: Inputs) -> CapturedMarketInputs:
    return (
        inputs.symbol(BTC.symbol),
        inputs.book(BTC.symbol, None),
        inputs.latest(BTC),
        inputs.verdict(BTC.symbol),
    )


def test_original_capture_is_carried_before_queue_and_never_reads_latest_at_consumption() -> None:
    async def check() -> None:
        with native_rig() as rig:
            inputs = Inputs(profile(), rig.world.clock)
            captured: list[RawPaperCapture] = []

            def capture(raw: NativeData) -> RawPaperCapture:
                result = RawPaperCapture(
                    raw, MappingProxyType({BTC: _captured(inputs)}), MappingProxyType({}), ()
                )
                captured.append(result)
                return result

            rig.publisher.set_paper_capture(capture)
            original = rig.trade()
            inputs.mark = Decimal(200)
            inputs.publish(new_book=True)
            result = await rig.read()
            assert result.paper_capture is captured[0]
            assert result.paper_capture_error is None
            assert result.data is not None
            assert result.data.origin.frame is original
            assert result.trade is not None
            assert result.trade.quantity == Decimal("0.125")
            snapshot = result.captured_inputs()[BTC][0]
            assert snapshot is not None
            assert snapshot.mark is not None
            assert snapshot.mark.mark == 100
            latest = inputs.symbol(BTC.symbol)
            assert latest is not None
            assert latest.mark is not None
            assert latest.mark.mark == 200
            assert result.captured_inputs() is captured[0].inputs

    asyncio.run(check())


def test_missing_capture_is_explicit_empty_without_erasing_the_raw_duplicate_identity() -> None:
    async def check() -> None:
        with native_rig() as rig:
            original = rig.trade()
            result = await rig.read()
            assert result.trade is not None
            assert result.trade.sequence == 40
            assert result.data is not None
            assert result.data.origin.frame is original
            assert result.paper_capture is None
            assert result.paper_capture_error is None
            assert result.captured_inputs() == {}
            assert result.unavailable == ()
            assert not rig.subscription.incomplete_keys()

    asyncio.run(check())


def test_capture_callback_error_preserves_original_raw_and_error_without_a_fake_gap() -> None:
    async def check() -> None:
        with native_rig() as rig:
            failure = ValueError("declared capture read failed")

            def capture(raw: NativeData) -> RawPaperCapture:
                del raw
                raise failure

            rig.publisher.set_paper_capture(capture)
            first = rig.trade()
            result = await rig.read()
            assert result.paper_capture is None
            assert result.paper_capture_error is failure
            assert result.captured_inputs() == {}
            assert result.trade is not None
            assert result.data is not None
            assert result.data.origin.frame is first
            assert result.gap is None
            assert not rig.subscription.incomplete_keys()
            rig.publisher.set_paper_capture(None)
            rig.trade(41, sequence=2)
            following = await rig.read()
            assert following.trade is not None
            assert following.trade.sequence == 41
            assert following.gap is None
            assert not rig.subscription.incomplete_keys()

    asyncio.run(check())


def test_per_key_audit_read_error_remains_visible_and_preserves_known_capture_operands() -> None:
    async def check() -> None:
        with native_rig() as rig:
            inputs = Inputs(profile(), rig.world.clock)
            expected = _captured(inputs)
            failure = ValueError("optional original mark audit join unavailable")

            def capture(raw: NativeData) -> RawPaperCapture:
                return RawPaperCapture(
                    raw,
                    MappingProxyType({BTC: expected}),
                    MappingProxyType({}),
                    (CaptureReadError(BTC, "mark_origin", failure),),
                )

            rig.publisher.set_paper_capture(capture)
            rig.trade()
            result = await rig.read()
            assert result.paper_capture is not None
            assert result.paper_capture.errors[0].error is failure
            assert result.captured_inputs()[BTC] == expected
            assert result.trade is not None
            assert not rig.subscription.incomplete_keys()

    asyncio.run(check())


def test_rpi_only_raw_capture_does_not_match_and_does_not_manufacture_a_later_gap() -> None:
    async def check() -> None:
        with native_rig() as rig:
            inputs = Inputs(profile(), rig.world.clock)

            def capture(raw: NativeData) -> RawPaperCapture:
                return RawPaperCapture(
                    raw, MappingProxyType({BTC: _captured(inputs)}), MappingProxyType({}), ()
                )

            rig.publisher.set_paper_capture(capture)
            rig.trade(normal_quantity="0")
            empty = await rig.read()
            assert empty.paper_capture is not None
            assert empty.trade is None
            assert empty.unavailable == (PaperTradeUnavailable.NO_NORMAL_VOLUME,)
            rig.trade(41, sequence=2)
            original = await rig.read()
            assert original.trade is not None
            assert original.trade.sequence == 41
            assert original.paper_capture is not None
            assert original.gap is None
            assert not rig.subscription.incomplete_keys()

    asyncio.run(check())
