"""Real native v1 refusal plus original FM2 receipt custody and capture lifetime controls.

The receipt control uses the existing explicit synthetic PAPER profile and its
actual PaperRepository/FULL/reopen fixture. It does not qualify native FM2.
"""

from __future__ import annotations

import asyncio
import json
import threading
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field, replace
from decimal import Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING, Never, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.paper import Inputs, order, profile, rig
from tests.unit.paper.test_feed import BTC, NativeRig, native_rig, paper_scope
from tests.unit.paper.test_gap_reconstruction import horizon, original_rig
from tests.unit.paper.test_market import captured_inputs, captured_model
from tests.unit.service import test_native_paper_initial_state as initial_cases
from tests.unit.service import test_native_paper_market_refresh as market_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.config.keys import PAPER_QUEUE_AHEAD_FACTOR
from trader.marketdata.feeds import FeedClosedError, FeedPolicy
from trader.marketdata.ingest import FrameIngest, IngestSource, LinkCounters
from trader.marketdata.paper_capture import RawPaperCapture
from trader.risk.inputs import OwnedInstruments
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialUnavailableError,
    _economic_bound,
    load_native_flat_financial_source,
)
from trader.sys.service.paper_trade import (
    PaperCaptureCallback,
    PaperCaptureLimits,
    PaperTradeCapture,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.clock_service import ClockOffsetSnapshotReader
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.market_models import StreamHost
from trader_domain.paper_ports import encode_transition
from trader_domain.paper_queue import QueuePolicy
from trader_domain.stream_seam import StreamFrame
from trader_domain.venue_core import CoreTrade
from trader_domain.venue_ports import DispatchToken

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Collection
    from concurrent.futures import Future
    from pathlib import Path

    from tests.unit.paper import Rig
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.adapters.paper.feed import PaperTradeObservation
    from trader.adapters.paper.market import CapturedMarketInputs
    from trader.adapters.paper.venue import PaperVenue
    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.config.settings import Settings
    from trader.marketdata.events import EventSubscription, MarketEventKind, NativeData
    from trader.marketdata.paper_capture import BookOrigin
    from trader.risk.inputs import AuthoritySource
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper import _Chain
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.paper_financial_source import (
        NativePaperFinancialSource,
        _EconomicBinding,
        _EconomicOutcome,
    )
    from trader_domain.order_book import BookView
    from trader_domain.paper_ports import PaperSaved, PaperState
    from trader_domain.venue_models import VenueScope
    from trader_domain.venue_profile import VenueProfile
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
                    match=r"^PAPER_NATIVE_FM2_PROFILE_REQUIRED$",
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


def test_existing_foreign_capture_is_preserved_and_failed_constructor_closes_only_its_queue() -> (
    None
):
    with native_rig() as native:
        hub = _CaptureHub(native)

        def foreign(raw: NativeData) -> RawPaperCapture:
            return RawPaperCapture(raw, MappingProxyType({}), MappingProxyType({}), ())

        assert native.publisher.compare_paper_capture(None, foreign)
        try:
            with pytest.raises(RuntimeError, match=r"^PAPER_CAPTURE_HOOK_ALREADY_OWNED$"):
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
            with pytest.raises(RuntimeError, match=r"^PAPER_CAPTURE_HOOK_OWNERSHIP_CHANGED$"):
                resource.close()
            assert not resource.closed
            assert native.broker.subscriptions == 1
            assert not native.subscription.closed
        finally:
            assert native.publisher.compare_paper_capture(foreign, None)


def test_resource_close_wakes_actual_pending_read_and_cancelling_a_read_does_not_retire_owner() -> (
    None
):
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
                closed_before = bool(resource.closed)
                assert not closed_before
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
                closed_after = bool(resource.closed)
                assert closed_after
                assert native.broker.subscriptions == 1
            finally:
                try:
                    if not resource.closed:
                        resource.close()
                finally:
                    if pending is not None and not pending.done():
                        pending.cancel()
                        with suppress(asyncio.CancelledError):
                            await pending

    asyncio.run(check())


@dataclass
class _ReadQueueHold:
    release: threading.Event = field(default_factory=threading.Event)
    retired: threading.Event = field(default_factory=threading.Event)


@asynccontextmanager
async def _held_original_writer(owner: WriterThread) -> AsyncIterator[_ReadQueueHold]:
    """Block the real original queue only for this declared functional fault."""
    loop = asyncio.get_running_loop()
    entered = asyncio.Event()
    hold = _ReadQueueHold()

    def block(writer: WriterConnection) -> None:
        assert writer.query("SELECT 1") == [(1,)]
        loop.call_soon_threadsafe(entered.set)
        try:
            if not hold.release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                raise TimeoutError("declared original Writer blocker was not released")
        finally:
            hold.retired.set()

    job = asyncio.create_task(owner.run(block))
    try:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await entered.wait()
        yield hold
    finally:
        hold.release.set()
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await asyncio.shield(job)


def _observe_read_admission(owner: WriterThread, monkeypatch: pytest.MonkeyPatch) -> asyncio.Event:
    admitted = asyncio.Event()
    original = owner._submit_work

    def submit[T](operation: Callable[[WriterConnection], T]) -> Future[T]:
        future = original(operation)
        admitted.set()
        return future

    monkeypatch.setattr(owner, "_submit_work", submit)
    return admitted


async def _original_saved(r: Rig) -> PaperSaved:
    saved = await r.venue.refresh()
    assert saved.transition.operation == "MARKET"
    return saved


def test_expired_receipt_read_in_actual_writer_queue_never_blocks_loop_or_enters_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def check() -> None:
        with original_rig(tmp_path / "queued-receipt") as r:
            saved = await _original_saved(r)
            before = encode_transition(saved.transition)
            deadline = horizon(r)
            lookups: list[str] = []
            original = r.repo.operation

            def operation(scope: VenueScope, operation_id: str) -> PaperSaved | None:
                lookups.append(operation_id)
                return original(scope, operation_id)

            monkeypatch.setattr(r.repo, "operation", operation)
            async with _held_original_writer(r.owner) as hold:
                admitted = _observe_read_admission(r.owner, monkeypatch)
                pending = asyncio.create_task(
                    r.repo.operation_with_deadline(
                        r.settings.scope, saved.transition.operation_id, deadline_ns=deadline
                    )
                )
                try:
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await admitted.wait()
                        heartbeat = asyncio.Event()
                        asyncio.get_running_loop().call_soon(heartbeat.set)
                        await heartbeat.wait()
                        assert not hold.retired.is_set()
                        assert lookups == []
                        r.clock.advance_ns(deadline - r.clock.monotonic_ns())
                        hold.release.set()
                        with pytest.raises(
                            TimeoutError, match=r"^PAPER_OPERATION_ORIGINAL_READ_DEADLINE_EXPIRED$"
                        ):
                            await pending
                finally:
                    hold.release.set()
                    if not pending.done():
                        pending.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await pending
            assert lookups == []
            recovered = await r.repo.operation_with_deadline(
                r.settings.scope, saved.transition.operation_id, deadline_ns=horizon(r)
            )
            assert recovered is not None
            assert encode_transition(recovered.transition) == before
            assert recovered.revision == saved.revision
            assert recovered.audit_sequence == saved.audit_sequence

    asyncio.run(check())


def test_real_sqlite_progress_interrupts_expired_receipt_read_and_preserves_the_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def check() -> None:
        with original_rig(tmp_path / "receipt-progress") as r:
            saved = await _original_saved(r)
            before = encode_transition(saved.transition)
            deadline = horizon(r)
            executed: list[int] = []
            expire = False
            original = r.repo._saved_at

            def step() -> int:
                executed.append(1)
                if expire and r.clock.monotonic_ns() < deadline:
                    r.clock.advance_ns(deadline - r.clock.monotonic_ns())
                return 0

            await r.owner.run(
                lambda writer: writer._connection().create_function("receipt_test_step", 0, step)
            )

            def saved_at(writer: WriterConnection, chain: _Chain, index: int) -> PaperSaved:
                writer.query(
                    "WITH RECURSIVE numbers(n) AS (SELECT 0 UNION ALL "
                    "SELECT n+1 FROM numbers WHERE n<10000) "
                    "SELECT sum(n+receipt_test_step()) FROM numbers"
                )
                return original(writer, chain, index)

            monkeypatch.setattr(r.repo, "_saved_at", saved_at)
            healthy = await r.repo.operation_with_deadline(
                r.settings.scope, saved.transition.operation_id, deadline_ns=deadline
            )
            assert healthy == saved
            assert executed
            executed.clear()
            expire = True
            with pytest.raises(
                TimeoutError, match=r"^PAPER_OPERATION_ORIGINAL_READ_DEADLINE_EXPIRED$"
            ):
                await r.repo.operation_with_deadline(
                    r.settings.scope, saved.transition.operation_id, deadline_ns=deadline
                )
            assert executed
            # An independent caller gets its own H; the failed read's H was never renewed.
            recovered = await r.repo.operation_with_deadline(
                r.settings.scope, saved.transition.operation_id, deadline_ns=horizon(r)
            )
            assert recovered is not None
            assert encode_transition(recovered.transition) == before
            assert recovered.audit_sequence == saved.audit_sequence

    asyncio.run(check())


def test_child_receipt_read_narrows_actual_parent_budget_and_restores_it_after_expiry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def check() -> None:
        with original_rig(tmp_path / "receipt-parent") as r:
            saved = await _original_saved(r)
            deadline = horizon(r)
            parent_deadline = deadline + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            restored: list[tuple[int]] = []
            original_run, original_saved = r.owner.run, r.repo._saved_at

            def saved_at(writer: WriterConnection, chain: _Chain, index: int) -> PaperSaved:
                r.clock.advance_ns(deadline - r.clock.monotonic_ns())
                writer.check_read_budget()
                return original_saved(writer, chain, index)

            def parent_check() -> None:
                if r.clock.monotonic_ns() >= parent_deadline:
                    raise TimeoutError("declared original parent expired")

            async def run[T](operation: Callable[[WriterConnection], T]) -> T:
                def envelope(writer: WriterConnection) -> T:
                    with writer.read_budget(parent_check):
                        parent = writer._active_read_budget()
                        try:
                            return operation(writer)
                        except TimeoutError:
                            assert writer._active_read_budget() is parent
                            assert writer.query("SELECT 19") == [(19,)]
                            restored.append((19,))
                            raise

                return await original_run(envelope)

            monkeypatch.setattr(r.repo, "_saved_at", saved_at)
            monkeypatch.setattr(r.owner, "run", run)
            with pytest.raises(
                TimeoutError, match=r"^PAPER_OPERATION_ORIGINAL_READ_DEADLINE_EXPIRED$"
            ):
                await r.repo.operation_with_deadline(
                    r.settings.scope, saved.transition.operation_id, deadline_ns=deadline
                )
            assert restored == [(19,)]

    asyncio.run(check())


@pytest.mark.parametrize("fail_read", [False, True])
def test_cancelled_queued_receipt_read_awaits_same_real_job_and_keeps_its_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fail_read: bool
) -> None:
    async def check() -> None:
        with original_rig(tmp_path / "receipt-cancel") as r:
            saved = await _original_saved(r)
            deadline = horizon(r)
            failure = ValueError("declared original receipt read failure")
            lookups: list[str] = []
            original = r.repo.operation

            def operation(scope: VenueScope, operation_id: str) -> PaperSaved | None:
                lookups.append(operation_id)
                if fail_read:
                    raise failure
                return original(scope, operation_id)

            monkeypatch.setattr(r.repo, "operation", operation)
            async with _held_original_writer(r.owner) as hold:
                admitted = _observe_read_admission(r.owner, monkeypatch)
                pending = asyncio.create_task(
                    r.repo.operation_with_deadline(
                        r.settings.scope, saved.transition.operation_id, deadline_ns=deadline
                    )
                )
                try:
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await admitted.wait()
                        pending.cancel()
                        observed = asyncio.Event()
                        asyncio.get_running_loop().call_soon(observed.set)
                        await observed.wait()
                        assert lookups == []
                        assert not hold.retired.is_set()
                        hold.release.set()
                        if fail_read:
                            with pytest.raises(BaseExceptionGroup) as caught:
                                await pending
                            assert any(
                                isinstance(error, asyncio.CancelledError)
                                for error in caught.value.exceptions
                            )
                            assert failure in caught.value.exceptions
                        else:
                            with pytest.raises(asyncio.CancelledError):
                                await pending
                finally:
                    hold.release.set()
                    if not pending.done():
                        pending.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await pending
            assert lookups == [saved.transition.operation_id]
            monkeypatch.setattr(r.repo, "operation", original)
            recovered = await r.repo.operation_with_deadline(
                r.settings.scope, saved.transition.operation_id, deadline_ns=horizon(r)
            )
            assert recovered == saved

    asyncio.run(check())


def test_actual_completed_read_arriving_after_original_h_is_not_admitted_as_current(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def check() -> None:
        with original_rig(tmp_path / "receipt-late-read") as r:
            saved = await _original_saved(r)
            deadline = horizon(r)
            original_run = r.owner.run
            delivered: list[object] = []

            async def late[T](operation: Callable[[WriterConnection], T]) -> T:
                result = await original_run(operation)
                delivered.append(result)
                if r.clock.monotonic_ns() < deadline:
                    r.clock.advance_ns(deadline - r.clock.monotonic_ns())
                return result

            monkeypatch.setattr(r.owner, "run", late)
            with pytest.raises(
                TimeoutError, match=r"^PAPER_OPERATION_ORIGINAL_READ_DEADLINE_EXPIRED$"
            ):
                await r.repo.operation_with_deadline(
                    r.settings.scope, saved.transition.operation_id, deadline_ns=deadline
                )
            assert delivered == [saved]
            monkeypatch.setattr(r.owner, "run", original_run)
            assert (
                await r.repo.operation_with_deadline(
                    r.settings.scope, saved.transition.operation_id, deadline_ns=horizon(r)
                )
                == saved
            )

    asyncio.run(check())


async def _prepare_inner_trade(
    r: Rig,
) -> tuple[VenueProfile, PaperSaved, bytes, CapturedMarketInputs, CoreTrade]:
    """Return completed immutable setup DATA; the parent retains all physical owners."""
    configured = captured_model(r, "BASE")
    request = order(configured, price="100")
    response = await r.venue.submit_order(
        DispatchToken(request.dispatch_key), request, deadline_ns=horizon(r)
    )
    assert response.snapshot is not None
    assert response.snapshot.executed_quantity == 0
    # Keep the actual installed predecessor rather than guessing an ID.
    saved = r.venue._saved
    assert saved is not None
    before = encode_transition(saved.transition)
    actual_capture = captured_inputs(r)
    trade = CoreTrade(
        1, r.clock.now_utc_ns(), Decimal(99), Decimal(1), Side.SELL, "inner-h:1"
    )
    return configured, saved, before, actual_capture, trade


def test_inner_trade_receipt_uses_async_original_h_and_expiry_cannot_book_the_print(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise the adapter branch on explicit synthetic FM2 and the real Store.

    Native Source factory/custody acceptance remains dependent on its genuine
    original v2 producer; no native profile guard is replaced here.
    """

    async def check() -> None:
        with original_rig(tmp_path / "inner-trade-receipt") as r:
            configured, saved, before, actual_capture, trade = await _prepare_inner_trade(r)
            deadline = horizon(r)
            original_load = r.venue._load
            hold_manager = _held_original_writer(r.owner)
            hold_box: list[_ReadQueueHold] = []
            admission_box: list[asyncio.Event] = []
            loaded = asyncio.Event()

            async def load_then_hold_queue() -> PaperState | None:
                state = await original_load()
                hold_box.append(await hold_manager.__aenter__())
                admission_box.append(_observe_read_admission(r.owner, monkeypatch))
                loaded.set()
                return state

            monkeypatch.setattr(r.venue, "_load", load_then_hold_queue)
            pending = asyncio.create_task(
                r.venue.observe_trade(
                    configured.key,
                    trade,
                    captured={configured.key: actual_capture},
                    deadline_ns=deadline,
                )
            )
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await loaded.wait()
                    await admission_box[0].wait()
                    assert not hold_box[0].retired.is_set()
                    r.clock.advance_ns(deadline - r.clock.monotonic_ns())
                    hold_box[0].release.set()
                    with pytest.raises(
                        TimeoutError, match=r"^PAPER_OPERATION_ORIGINAL_READ_DEADLINE_EXPIRED$"
                    ):
                        await pending
            finally:
                if hold_box:
                    hold_box[0].release.set()
                try:
                    if not pending.done():
                        pending.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await pending
                finally:
                    if hold_box:
                        await hold_manager.__aexit__(None, None, None)
            assert not r.venue._lock.locked()
            current = r.venue._saved
            assert current is saved
            assert encode_transition(current.transition) == before
            assert current.transition.state.engines[0].quantity == 0
            assert current.transition.state.engines[0].fills == ()
            assert (
                current.transition.state.engines[0].wallet
                == saved.transition.state.engines[0].wallet
            )

    asyncio.run(check())


@asynccontextmanager
async def _actual_v2_source(
    inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[system_cases._ActualSettingChain]:
    """Supply only explicit source policies to the original physical constructor.

    The actual Source still loads its original Core loan, seed, policy, native
    filters, fees, RTT and same H. No profile, owner flag or guard is supplied.
    """
    original = load_native_flat_financial_source

    def load(
        settings: Settings,
        store: ExecutionStoreRuntime,
        market: BinanceMarketSource,
        keys: tuple[InstrumentKey, ...],
        *,
        deadline_ns: int,
        authorities: AuthoritySource | None = None,
    ) -> NativePaperFinancialSource:
        instruments = OwnedInstruments(market._controller)
        policies: list[tuple[InstrumentKey, QueuePolicy]] = []
        for key in keys:
            spec = instruments.instrument(key)
            assert spec is not None
            policies.append(
                (key, QueuePolicy("BASE", settings.get(PAPER_QUEUE_AHEAD_FACTOR), spec.step))
            )
        return original(
            settings,
            store,
            market,
            keys,
            deadline_ns=deadline_ns,
            authorities=authorities,
            queue_policies=tuple(policies),
        )

    with monkeypatch.context() as patch:
        patch.setattr(initial_cases, "load_native_flat_financial_source", load)
        async with market_cases._actual_never_primary_flat(inputs, patch) as actual:
            yield actual


def test_actual_native_v2_source_constructs_original_core_full_and_uses_bound_native_hub(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def check() -> None:
        async with _actual_v2_source(initial_inputs, monkeypatch) as actual:
            case = actual.original.active.case
            venue = actual.original.plans._owned().venue
            assert venue.settings.fill_model_version == 2
            assert all(row.maker_queue is not None for row in venue.settings.profiles)
            history = await case.paper.native_flat_history()
            assert history.latest
            saved = history.latest[0]
            assert saved is not None
            assert saved.transition.state.format_version == 2
            assert saved.transition.state.fill_model_version == 2
            assert all(
                row.profile.maker_queue is not None for row in saved.transition.state.engines
            )
            native_hub = actual.original.plans._owned().hub
            initial_hub = case.public_source._hub_required()
            assert native_hub is not initial_hub

            def foreign(raw: NativeData) -> RawPaperCapture:
                return RawPaperCapture(raw, MappingProxyType({}), MappingProxyType({}), ())

            assert initial_hub.compare_paper_capture(None, foreign)
            capture = None
            try:
                capture = case.financial.paper_trade_feed(
                    case.runtime,
                    expected_host=StreamHost.FSTREAM,
                    max_keys=50,
                    maxlen=32,
                    policy=FeedPolicy.NEVER_DROP_MARK_INCOMPLETE,
                )
                closed_before = bool(capture.closed)
                assert not closed_before
                # Correct construction must not replace the bootstrap hub's hook.
                assert not initial_hub.compare_paper_capture(None, None)
                assert not native_hub.compare_paper_capture(None, None)
            finally:
                try:
                    if capture is not None:
                        capture.close()
                finally:
                    assert initial_hub.compare_paper_capture(foreign, None)
            assert native_hub.compare_paper_capture(None, None)
            assert capture is not None
            closed_after = bool(capture.closed)
            assert closed_after
            assert venue._saved is saved
            assert not case.owner.machine_snapshot().orders

    asyncio.run(check())


def test_native_source_requires_one_base_policy_for_each_actual_key_before_resources(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def check() -> None:
        async with _actual_v2_source(initial_inputs, monkeypatch) as actual:
            case = actual.original.active.case
            venue = actual.original.plans._owned().venue
            profile = venue.settings.profiles[0]
            base = profile.maker_queue
            assert base is not None
            before = await physical_census(case)
            source_settings, store = initial_inputs[2], initial_inputs[3]
            original = load_native_flat_financial_source
            # Empty, duplicate and STRESS primary selections are actual typed
            # policies; none may replace the original supported BASE source.
            for supplied in (
                (),
                ((profile.key, base), (profile.key, base)),
                ((profile.key, QueuePolicy("STRESS", base.ahead_factor, base.quantity_step)),),
            ):
                with pytest.raises(
                    NativePaperFinancialUnavailableError,
                    match=r"^PAPER_NATIVE_BASE_POLICY_PER_INSTRUMENT_REQUIRED$",
                ):
                    original(
                        source_settings,
                        store,
                        case.public_source,
                        (profile.key,),
                        deadline_ns=market_cases._deadline(actual),
                        queue_policies=supplied,
                    )
            assert await physical_census(case) == before
            assert venue._saved is not None
            assert venue.settings.fill_model_version == 2

    asyncio.run(check())


@dataclass
class _NativeSourcePrints:
    """Explicit synthetic RAW input through the original same-hub producer.

    Source/Core/clock/physical FULL custody is genuine. This fixture supplies
    declared print DATA, not a measured Binance stream or transport receipt.
    """

    actual: system_cases._ActualSettingChain
    capture: PaperTradeCapture
    ingest: FrameIngest
    source: IngestSource
    sequence: int = 0
    aggregate_id: int = 40

    async def next(self) -> PaperTradeObservation:
        deadline_ns = market_cases._deadline(self.actual)
        case = self.actual.original.active.case
        planning = self.actual.original.plans._owned()
        hub, venue = planning.hub, planning.venue
        configured = venue.settings.profiles[0]
        book = hub.view.book(configured.key.symbol, None)
        assert book is not None
        assert book.bids
        assert isinstance(case.clock.service, ClockOffsetSnapshotReader)
        event_ns = case.clock.exchange_time.corrected_utc_ns()
        quantity = format(configured.quantity_step, "f")
        text = json.dumps(
            {
                "stream": f"{configured.key.symbol.lower()}@aggTrade",
                "data": {
                    "e": "aggTrade",
                    "s": configured.key.symbol,
                    "E": event_ns // NS_PER_MS,
                    "T": event_ns // NS_PER_MS,
                    "a": self.aggregate_id,
                    "p": format(book.bids[0][0], "f"),
                    "q": quantity,
                    "nq": quantity,
                    "f": 10,
                    "l": 10,
                    "m": True,
                },
            }
        )
        self.sequence += 1
        frame = StreamFrame(
            text,
            case.paper.owner.clock.monotonic_ns(),
            case.paper.owner.clock.now_utc_ns(),
            self.sequence,
            len(text.encode("utf-8")),
        )
        expected = self.aggregate_id
        self.aggregate_id += 1
        self.ingest.handle(frame, self.source)
        while True:
            # Consume this same finite queue; unrelated original RAW notifications
            # may precede the print. Waiting is on its original broker, not a spin.
            result = await self.capture.read(deadline_ns=deadline_ns)
            if result is not None:
                assert result.data is not None
                assert result.data.origin.frame is frame
                assert result.trade is not None, result.unavailable
                assert result.trade.sequence == expected
                assert result.unavailable == ()
                assert result.paper_capture_error is None
                assert result.paper_capture is not None
                return result


@asynccontextmanager
async def _native_source_prints(
    actual: system_cases._ActualSettingChain,
) -> AsyncIterator[_NativeSourcePrints]:
    case = actual.original.active.case
    await actor_cases._resume_declared_peer(actual.original)
    planning = actual.original.plans._owned()
    capture = case.financial.paper_trade_feed(
        case.runtime,
        expected_host=StreamHost.FSTREAM,
        max_keys=50,
        maxlen=32,
        policy=FeedPolicy.NEVER_DROP_MARK_INCOMPLETE,
    )
    try:
        # Reuse the installed original producer and its same broker/keeper. The
        # explicit test ingest creates no hub, queue, clock estimator or book.
        ingest = FrameIngest(BinanceStreamDecoder(), planning.hub._store)
        ingest.set_native_sink(planning.hub._native_events)
        source = IngestSource(
            "p13-explicit-synthetic-raw",
            1,
            f"{planning.venue.settings.profiles[0].key.symbol.lower()}@aggTrade",
            frozenset(),
            LinkCounters(),
            host=StreamHost.FSTREAM,
        )
        yield _NativeSourcePrints(actual, capture, ingest, source)
    finally:
        capture.close()


async def _create_actual_setting_without_send(actual: system_cases._ActualSettingChain) -> None:
    original = actual.original
    intake = await original.intake.evaluate(
        original.intent,
        actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
    )
    assert intake.answer is not None, intake.refusal
    assert intake.answer.approval is not None, intake.answer.verdict.reason_codes
    intake.answer.approval.verify()
    with (
        system_cases._stop_before_actual_system_handoff(),
        pytest.raises(system_cases._BeforeActualSystemSendError),
    ):
        await actual.coordinator.prepare(
            original.intent, deadline_ns=market_cases._deadline(actual)
        )
    key = DispatchKey(original.intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
    assert actual.records.dispatch_state(key) == "CREATED"
    assert actual.records.order(key) is None
    assert not original.active.case.owner.machine_snapshot().orders


def test_actual_native_saved_print_replays_after_created_setting_but_new_print_still_refuses(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The route predicate follows the actual bounded completed-receipt lookup.

    No profile/scope/clock guard or setting acknowledgement is manufactured.
    The original Kernel and actual TX1 produce the changed CREATED history.
    """

    async def check() -> None:
        async with _actual_v2_source(initial_inputs, monkeypatch) as actual:
            case = actual.original.active.case
            venue = actual.original.plans._owned().venue
            async with _native_source_prints(actual) as prints:
                first = await prints.next()
                saved = await case.financial.observe_market_trade(
                    case.runtime, first, deadline_ns=market_cases._deadline(actual)
                )
                assert saved.transition.state.fill_model_version == 2
                assert saved.transition.state.engines[0].trade_sequence == 40
                assert saved.transition.state.engines[0].quantity == 0
                original_bytes = encode_transition(saved.transition)
                await _create_actual_setting_without_send(actual)
                current = venue._saved
                assert current is not None
                assert current == saved
                later = await prints.next()
                calls: list[str] = []

                async def no_new_operation(*_args: object, **_kwargs: object) -> Never:
                    calls.append("new funding/capture/market operation")
                    raise AssertionError("completed duplicate requested a new market operation")

                def no_install(*_args: object, **_kwargs: object) -> Never:
                    calls.append("install")
                    raise AssertionError("completed duplicate reinstalled old economic state")

                with monkeypatch.context() as patch:
                    patch.setattr(case.financial, "_new_market_operation", no_new_operation)
                    patch.setattr(venue, "_install", no_install)
                    duplicate = await case.financial.observe_market_trade(
                        case.runtime, first, deadline_ns=market_cases._deadline(actual)
                    )
                    assert duplicate == saved
                    assert encode_transition(duplicate.transition) == original_bytes
                    assert duplicate.audit_sequence == saved.audit_sequence
                    assert venue._saved is current
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match=r"^PAPER_SETTINGS_MARKET_CONFIRMED_LEVERAGE_ONLY_REQUIRED$",
                    ):
                        await case.financial.observe_market_trade(
                            case.runtime, later, deadline_ns=market_cases._deadline(actual)
                        )
                assert calls == []
                history = await case.paper.native_flat_history()
                latest = history.latest[0]
                assert latest is not None
                assert latest == saved
                assert encode_transition(latest.transition) == original_bytes
                assert venue._saved is current

    asyncio.run(check())


def _assert_native_pending_debt(
    economic: _EconomicBinding, venue: PaperVenue, before: PaperSaved, hold: _ReadQueueHold
) -> None:
    assert economic.market_pending
    assert venue._saved is before
    assert not hold.retired.is_set()


def _assert_native_read_retired(
    economic: _EconomicBinding, venue: PaperVenue, before: PaperSaved, before_bytes: bytes
) -> None:
    assert not economic.market_pending
    assert not economic.operations
    assert not economic.issued
    assert not economic.failures
    assert venue._saved is before
    assert encode_transition(before.transition) == before_bytes


@pytest.mark.parametrize("interrupt", ["cancel", "close"])
def test_actual_native_pending_owns_queued_receipt_until_cancel_or_source_close_settles(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, interrupt: str
) -> None:
    """The actual new trade route retains the same read and physical barrier.

    This is not a flat-route proxy: the explicit original v2 Source and actual
    RAW reader produce the trade accepted by its real MarketPending.
    """

    async def check() -> None:
        async with _actual_v2_source(initial_inputs, monkeypatch) as actual:
            case = actual.original.active.case
            venue = actual.original.plans._owned().venue
            async with _native_source_prints(actual) as prints:
                observation = await prints.next()
                before = venue._saved
                assert before is not None
                before_bytes = encode_transition(before.transition)
                _origin, binding = _economic_bound(case.financial)
                economic = binding.economic
                assert economic is not None
                async with _held_original_writer(case.paper.owner) as hold:
                    admitted = _observe_read_admission(case.paper.owner, monkeypatch)
                    observer = asyncio.create_task(
                        case.financial.observe_market_trade(
                            case.runtime,
                            observation,
                            deadline_ns=market_cases._deadline(actual),
                        )
                    )
                    retained = None
                    try:
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            await admitted.wait()
                            assert len(economic.market_pending) == 1
                            retained = next(iter(economic.market_pending))
                            if interrupt == "cancel":
                                observer.cancel()
                                with pytest.raises(asyncio.CancelledError):
                                    await observer
                            else:
                                case.financial.close()
                                assert prints.capture.closed
                            _assert_native_pending_debt(economic, venue, before, hold)
                            hold.release.set()
                            # This await, not done()/liveness metadata, proves the
                            # original read and original physical retirement finished.
                            outcome = cast("_EconomicOutcome", await asyncio.shield(retained))
                            assert outcome.error is not None
                            if interrupt == "close":
                                with pytest.raises(
                                    NativePaperFinancialUnavailableError,
                                    match=r"^PAPER_FINANCIAL_SOURCE_CLOSED$",
                                ):
                                    await observer
                            _assert_native_read_retired(economic, venue, before, before_bytes)
                    finally:
                        hold.release.set()
                        if not observer.done():
                            observer.cancel()
                            with suppress(asyncio.CancelledError):
                                await observer
                        if retained is not None and not retained.done():
                            await asyncio.shield(retained)
                assert venue._saved is before
                assert encode_transition(before.transition) == before_bytes

    asyncio.run(check())
