"""Real native v1 refusal plus original FM2 receipt custody and capture lifetime controls.

The receipt control uses the existing explicit synthetic PAPER profile and its
actual PaperRepository/FULL/reopen fixture. It does not qualify native FM2.
"""

from __future__ import annotations

import asyncio
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Never

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.paper import Inputs, order, profile, rig
from tests.unit.paper.test_feed import BTC, NativeRig, native_rig, paper_scope
from tests.unit.paper.test_market import captured_inputs, captured_model
from tests.unit.service import test_native_paper_market_refresh as market_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.marketdata.events import EventSubscription, MarketEventKind, NativeData
from trader.marketdata.feeds import FeedClosedError, FeedPolicy
from trader.marketdata.paper_capture import RawPaperCapture
from trader.sys.service.paper_financial_source import NativePaperFinancialUnavailableError
from trader.sys.service.paper_trade import (
    PaperCaptureCallback,
    PaperCaptureLimits,
    PaperTradeCapture,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import Side
from trader_domain.market_models import StreamHost
from trader_domain.paper_ports import encode_transition
from trader_domain.venue_core import CoreTrade
from trader_domain.venue_ports import DispatchToken

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.marketdata.paper_capture import BookOrigin
    from trader_domain.order_book import BookView
    from trader_domain.venues import InstrumentKey

initial_inputs = market_cases.initial_inputs
__all__ = ["initial_inputs"]


def test_actual_native_v1_factory_refuses_before_subscribe_or_foreign_hook_change(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def check() -> None:
        async with market_cases._actual_never_primary_flat(initial_inputs, monkeypatch) as actual:
            case = actual.original.active.case
            venue = actual.original.plans._owned().venue
            assert venue.settings.fill_model_version == 1
            assert all(row.maker_queue is None for row in venue.settings.profiles)
            hub = case.public_source._hub_required()
            before = await physical_census(case)
            saved = venue._saved

            def foreign(raw: NativeData) -> RawPaperCapture:
                return RawPaperCapture(raw, MappingProxyType({}), MappingProxyType({}), ())

            assert hub.compare_paper_capture(None, foreign)
            try:
                with pytest.raises(
                    NativePaperFinancialUnavailableError,
                    match="^PAPER_NATIVE_FM2_PROFILE_REQUIRED$",
                ):
                    case.financial.paper_trade_feed(
                        case.runtime,
                        expected_host=StreamHost.FSTREAM,
                        max_keys=50,
                        maxlen=32,
                        policy=FeedPolicy.NEVER_DROP_MARK_INCOMPLETE,
                    )
                assert venue._saved is saved
                assert await physical_census(case) == before
                assert not case.owner._works
            finally:
                # This succeeds only if the valid original foreign hook was preserved.
                assert hub.compare_paper_capture(foreign, None)

    asyncio.run(check())


def test_original_trade_receipt_survives_restart_without_new_capture_clock_or_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def check() -> None:
        with rig(tmp_path / "trade-receipt", rtt_ms=0.0) as r:
            configured = captured_model(r, "BASE")
            request = order(configured, price="100")
            response = await r.venue.submit_order(
                DispatchToken(request.dispatch_key),
                request,
                deadline_ns=r.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
            )
            assert response.snapshot is not None
            assert response.snapshot.executed_quantity == 0
            original_capture = captured_inputs(r)
            trade = CoreTrade(
                1, r.clock.now_utc_ns(), Decimal(99), Decimal(1), Side.SELL, "receipt:1"
            )
            saved = await r.venue.observe_trade(
                configured.key, trade, captured={configured.key: original_capture}
            )
            assert saved.transition.state.engines[0].quantity == 1
            assert len(saved.transition.state.engines[0].fills) == 1
            first_bytes = encode_transition(saved.transition)
            r.restart()
            current = r.repo.latest(r.settings.scope)
            assert current is not None
            assert encode_transition(current.transition) == first_bytes
            r.clock.advance_ns(NS_PER_MS)

            def forbidden(*_args: object, **_kwargs: object) -> Never:
                raise AssertionError("completed receipt requested current capture/clock")

            with monkeypatch.context() as patch:
                patch.setattr(r.market, "capture_clock", forbidden)
                for name in ("symbol", "book", "verdict", "latest"):
                    patch.setattr(r.inputs, name, forbidden)
                receipt = r.venue.trade_receipt(configured.key, replace(trade))
                assert receipt is not None
                assert receipt == current
                assert encode_transition(receipt.transition) == first_bytes
                assert r.venue._saved is current
                assert receipt.revision == saved.revision
                assert receipt.audit_sequence == saved.audit_sequence
                with pytest.raises(ValueError, match="trade identity changed its original input"):
                    r.venue.trade_receipt(configured.key, replace(trade, price=Decimal(98)))
                assert r.repo.latest(r.settings.scope) is current
                assert encode_transition(current.transition) == first_bytes

    asyncio.run(check())


@dataclass
class _CaptureHub:
    """Delegate to the actual original broker/publisher; no replacement queue."""

    rig: NativeRig
    swaps: list[tuple[PaperCaptureCallback | None, PaperCaptureCallback | None]] = field(
        default_factory=list
    )

    def compare_paper_capture(
        self,
        expected: PaperCaptureCallback | None,
        replacement: PaperCaptureCallback | None,
    ) -> bool:
        result = self.rig.publisher.compare_paper_capture(expected, replacement)
        self.swaps.append((expected, replacement))
        return result

    def paper_book_origin(self, key: InstrumentKey, book: BookView) -> BookOrigin | None:
        # This fixture has no original keeper depth receipt. Never invent one.
        del key, book
        return None

    def subscribe_events(
        self,
        kinds: Collection[MarketEventKind],
        symbols: Collection[str] | None,
        maxlen: int,
        policy: FeedPolicy,
    ) -> EventSubscription:
        return self.rig.broker.subscribe(kinds, symbols, maxlen, policy)


def _capture_resource(hub: _CaptureHub) -> PaperTradeCapture:
    original = hub.rig
    return PaperTradeCapture(
        hub,
        original.world.view,
        Inputs(profile(), original.world.clock),
        lambda: (BTC,),
        paper_scope(),
        original.world.clock,
        PaperCaptureLimits(
            expected_host=StreamHost.FSTREAM,
            max_age_ns=1_000_000_000,
            max_keys=1,
            maxlen=4,
            policy=FeedPolicy.NEVER_DROP_MARK_INCOMPLETE,
        ),
    )


def test_capture_resource_reads_same_raw_and_retires_only_its_hook_and_subscription() -> None:
    async def check() -> None:
        with native_rig() as native:
            hub = _CaptureHub(native)
            resource = _capture_resource(hub)
            assert native.broker.subscriptions == 2
            try:
                frame = native.trade()
                result = await resource.read(deadline_ns=native.deadline_ns)
                assert result is not None
                assert result.data is not None
                assert result.data.origin.frame is frame
                assert result.trade is not None
                assert result.paper_capture is not None
                assert result.paper_capture.raw == result.data
                # Missing keeper receipt remains unavailable; BBO is never upgraded.
                assert result.captured_inputs()[BTC][1] is None
                assert len(hub.swaps) == 1
                assert hub.swaps[0][0] is None
                assert hub.swaps[0][1] is not None
            finally:
                resource.close()
            assert resource.closed
            assert native.broker.subscriptions == 1
            assert not native.subscription.closed
            assert len(hub.swaps) == 2
            assert hub.swaps[1][0] is hub.swaps[0][1]
            assert hub.swaps[1][1] is None
            resource.close()
            assert len(hub.swaps) == 2
            assert (await native.read()).data is not None

    asyncio.run(check())


def test_existing_foreign_capture_is_preserved_and_failed_constructor_closes_only_its_queue() -> None:
    with native_rig() as native:
        hub = _CaptureHub(native)

        def foreign(raw: NativeData) -> RawPaperCapture:
            return RawPaperCapture(raw, MappingProxyType({}), MappingProxyType({}), ())

        assert native.publisher.compare_paper_capture(None, foreign)
        try:
            with pytest.raises(RuntimeError, match="^PAPER_CAPTURE_HOOK_ALREADY_OWNED$"):
                _capture_resource(hub)
            assert native.broker.subscriptions == 1
            assert not native.subscription.closed
        finally:
            assert native.publisher.compare_paper_capture(foreign, None)


def test_resource_close_never_detaches_a_later_foreign_owner() -> None:
    with native_rig() as native:
        hub = _CaptureHub(native)
        resource = _capture_resource(hub)
        original = hub.swaps[0][1]
        assert original is not None

        def foreign(raw: NativeData) -> RawPaperCapture:
            return RawPaperCapture(raw, MappingProxyType({}), MappingProxyType({}), ())

        assert native.publisher.compare_paper_capture(original, foreign)
        try:
            with pytest.raises(RuntimeError, match="^PAPER_CAPTURE_HOOK_OWNERSHIP_CHANGED$"):
                resource.close()
            assert not resource.closed
            assert native.broker.subscriptions == 1
            assert not native.subscription.closed
        finally:
            assert native.publisher.compare_paper_capture(foreign, None)


def test_resource_close_wakes_actual_pending_read_and_cancelling_a_read_does_not_retire_owner() -> None:
    async def check() -> None:
        with native_rig() as native:
            hub = _CaptureHub(native)
            resource = _capture_resource(hub)
            ready = asyncio.Event()

            async def read() -> object:
                ready.set()
                return await resource.read(deadline_ns=native.deadline_ns)

            pending: asyncio.Task[object] | None = None
            try:
                pending = asyncio.create_task(read())
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await ready.wait()
                    assert not pending.done()
                    pending.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await pending
                assert not resource.closed
                assert native.broker.subscriptions == 2
                native.trade()
                assert await resource.read(deadline_ns=native.deadline_ns) is not None
                ready.clear()
                pending = asyncio.create_task(read())
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await ready.wait()
                    assert not pending.done()
                    resource.close()
                    with pytest.raises(FeedClosedError):
                        await pending
                assert resource.closed
                assert native.broker.subscriptions == 1
            finally:
                try:
                    if not resource.closed:
                        resource.close()
                finally:
                    if pending is not None and not pending.done():
                        pending.cancel()
                        try:
                            await pending
                        except asyncio.CancelledError:
                            pass

    asyncio.run(check())
