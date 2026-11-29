"""H2: a real default PAPER restart durably marks unreplayed outage results.

Only the public exchange peer supplies scenario DATA. The original default
bootstrap, clocks, NativePaperService, entry/risk chain, matching, protection,
Writer and recovery execute unchanged. No snapshot or gap transition is donated.
The planned Linux outage closes one whole minute; it is not a longer journal,
protection or readiness deadline. This is a required acceptance witness, without
xfail/skip-on-missing-producer or a test-only recovery consumer. The approved
PAPER-OUTAGE-INCOMPLETE-EXCLUDE-LEARNING-20261127 decision defers historical
stop catch-up to Phase13; affected results must be durably INCOMPLETE and
excluded from Lab/Learn. Original replay expectations and RED are retained.
"""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.fake_exchange import json_reply
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.service import native_paper_market_peer as crossing
from tests.unit.service import test_default_paper_full_path as default
from tests.unit.service import test_native_paper_inputs as inputs
from tests.unit.service import test_native_paper_order_records as actors
from trader.adapters.paper.venue import PaperVenue
from trader.execution.protection import ProtectionStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_service
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState
from trader_domain.paper_ports import encode_transition
from trader_domain.paper_results import PaperResultBatch, PaperResultQuality, eligible_paper_results
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.venue_models import AlgoStatus, AlgoType

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from decimal import Decimal
    from pathlib import Path
    from types import CodeType

    from tests.unit.binance_read.fake_exchange import Recorded, Reply
    from tests.unit.binance_read.rig import LoopbackRig
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from tests.unit.service.test_native_paper_read_data import _Active
    from trader.store.repos.paper import PaperRepository
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
    from trader.sys.service.paper_service import NativePaperService
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.venue_core import CoreAlgo

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux product acceptance only")
_MINUTE_MS: Final = 60_000
_MINUTE_NS: Final = _MINUTE_MS * NS_PER_MS
_SCENARIO_SECONDS: Final = 2400
_POLL_SECONDS: Final = 0.01
_BAR_CLOSED_MARGIN_MS: Final = 250


@contextmanager
def _external_crossing(monkeypatch: pytest.MonkeyPatch) -> Iterator[crossing._CrossingPeer]:
    """Reuse the existing peer DATA controls for the first consumer lifetime only."""
    controlled = crossing._CrossingPeer()
    frames, depth = actors._declared_native_frame, actors._declared_native_depth_route

    def frame_factory(
        active: _Active,
        books: dict[tuple[str, int], actors._DeclaredNativeBook],
        original: Callable[[str, int, int], str | None],
    ) -> Callable[[str, int, int], str | None]:
        controlled.bind(books["BTCUSDT", 1])
        actual = frames(active, books, original)
        return lambda name, now, counter: controlled.frame(name, actual(name, now, counter))

    def depth_factory(
        initial: InitialInputs,
        books: dict[tuple[str, int], actors._DeclaredNativeBook],
        tags: dict[str, int],
    ) -> Callable[[Recorded], Reply]:
        actual = depth(initial, books, tags)
        return lambda request: controlled.snapshot(request, actual(request))

    with monkeypatch.context() as patch:
        patch.setattr(actors, "_declared_native_frame", frame_factory)
        patch.setattr(actors, "_declared_native_depth_route", depth_factory)
        yield controlled


@dataclass(frozen=True, slots=True)
class _RecordedOutage:
    processed_ns: int
    open_ms: int
    stop_ms: int
    symbol: str
    stop_client: str
    stop_trigger: Decimal
    contract: tuple[object, ...]
    mark: tuple[object, ...]

    @classmethod
    def after(cls, saved: PaperSaved, stop: CoreAlgo) -> _RecordedOutage:
        (engine,) = saved.transition.state.engines
        assert engine.frame is not None
        assert engine.quantity > 0
        assert stop.request.close_position or stop.request.reduce_only
        assert stop.request.client_id is not None
        trigger = stop.request.trigger_price
        assert trigger is not None
        assert engine.frame.mark_price > trigger
        # The saved cut may be inside a minute. Replay covers the next WHOLE bar
        # only; neither this DATA nor PaperGapRange claims partial-minute coverage.
        first = (engine.last_time_ns // _MINUTE_NS + 1) * _MINUTE_MS
        opening = max(engine.frame.contract_price, engine.frame.mark_price)
        low = trigger - 2 * engine.profile.price_tick
        assert low > 0
        high = opening + 2 * engine.profile.price_tick
        volume = engine.quantity * 4
        close_ms = first + _MINUTE_MS - 1
        values = tuple(format(value, "f") for value in (opening, high, low, opening))
        return cls(
            engine.last_time_ns,
            first,
            first + _MINUTE_MS,
            engine.profile.key.symbol,
            stop.request.client_id,
            trigger,
            (first, *values, format(volume, "f"), close_ms, "1000", 4, "0", "0", "0"),
            (first, *values, None, close_ms, None, None, None, None, None),
        )

    def note(self) -> str:
        return json.dumps(
            {
                "processed_ns": self.processed_ns,
                "whole_bar_open_ms": self.open_ms,
                "whole_bar_stop_ms": self.stop_ms,
                "stop_trigger": str(self.stop_trigger),
                "recorded_contract": self.contract,
                "recorded_mark": self.mark,
                "partial_minute_coverage": "NOT_CLAIMED",
            },
            sort_keys=True,
        )


@contextmanager
def _recorded_rest(
    rig: LoopbackRig, recorded: _RecordedOutage
) -> Iterator[list[tuple[str, str, int, int]]]:
    """Overlay only historical peer bytes; current public ticks remain above the stop."""
    paths = ("/fapi/v1/klines", "/fapi/v1/markPriceKlines")
    previous = {path: rig.futures.routes.get(path) for path in paths}
    supplied: list[tuple[str, str, int, int]] = []

    def route(message: Recorded) -> Reply:
        assert message.method == "GET"
        query = message.query
        if query.get("symbol") == recorded.symbol and query.get("interval") == "1m":
            end = int(query.get("endTime", str(rig.futures.server_time_ms())))
            # Every page that covers the recorded whole bar gets the same fixed
            # row. Background warmup uses its normal original route otherwise.
            if recorded.open_ms <= end < recorded.stop_ms + _MINUTE_MS:
                limit = int(query["limit"])
                old = previous[message.path]
                response = None if old is None else old(message)
                rows = [] if response is None else json.loads(response.body)
                assert isinstance(rows, list)
                replacement = recorded.contract if message.path == paths[0] else recorded.mark
                rows = [row for row in rows if row[0] != recorded.open_ms]
                rows.append(list(replacement))
                rows.sort(key=lambda row: row[0])
                rows = [row for row in rows if row[0] <= end][-limit:]
                supplied.append((message.path, query["symbol"], end, limit))
                return json_reply(rows)
        original = previous[message.path]
        assert original is not None, "unrelated history request needs its original peer route"
        return original(message)

    for path in paths:
        rig.futures.route(path, route)
    try:
        yield supplied
    finally:
        for path, original in previous.items():
            if original is None:
                rig.futures.routes.pop(path, None)
            else:
                rig.futures.route(path, original)


@contextmanager
def _at_readiness(parent: ProductionExecutionBootstrap) -> Iterator[list[PaperSaved]]:
    """Copy the actual installed Saved at the real pre-readiness publication.

    This observer neither calls a Writer nor changes a product return/exception.
    PaperVenue installs this object only after its original Store commit.
    """
    code = paper_service._publish_service_inputs.__code__
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(tools) if owner is None)
    observed: list[PaperSaved] = []

    def entered(actual: CodeType, _offset: int) -> None:
        assert actual is code
        service = parent.paper_service_for_admin()
        assert service is not None
        staged = service._staged_inputs
        assert staged is not None
        venue = staged[2]._engine._writes
        assert type(venue) is PaperVenue
        saved = venue._saved
        assert saved is not None
        observed.append(saved)

    monitor.use_tool_id(tool, "p5-recorded-outage-pre-readiness")
    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    local = monitor.get_local_events(tool, code)
    monitor.set_local_events(tool, code, monitor.events.PY_START)
    try:
        yield observed
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


async def _seed_protected_position(  # noqa: PLR0915 -- Keep independent functional phases, original horizons and failure timing together.
    owner: ProductionExecutionBootstrap,
    service: NativePaperService,
    controlled: crossing._CrossingPeer,
    clock: SystemClock,
) -> PaperRepository:
    document = plain_object(on_book(entry_case(), RiskBook.PAPER)[0])
    document["created_utc_ns"] = clock.now_utc_ns()
    document["sizing"] = {"basis": "RISK_FRACTION", "value": "0.0003"}
    document["time_in_force"] = "GTC"
    intent = TradeIntent.model_validate_json(canonical_bytes(document), strict=True)
    wait_ns = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    settings_started = clock.monotonic_ns()
    settings = await owner.prepare_paper_settings(intent, deadline_ns=settings_started + wait_ns)
    assert settings.verdict is SettingsVerdict.READY
    settings_finished = clock.monotonic_ns()
    # Settings returned. Submit is a new public action with its own FJW30;
    # neither action's nested reads or original product deadlines are renewed.
    result = await owner.submit_paper(intent, deadline_ns=settings_finished + wait_ns)
    assert result.code is None
    assert result.order_state is OrderState.ACKED
    submit_finished = clock.monotonic_ns()
    execution = service._execution
    runtime = service.runtime
    assert execution is not None
    assert runtime is not None
    paper = runtime._paper
    assert paper is not None
    initial = await paper.native_flat_history(deadline_ns=submit_finished + wait_ns)
    capture_finished = clock.monotonic_ns()
    (saved,) = initial.latest
    assert saved is not None
    (engine,) = saved.transition.state.engines
    primary = next(row for row in engine.orders if row.request.client_id == result.client_id)
    limit = primary.request.price
    assert limit is not None
    controlled.arm(limit, engine.profile.price_tick)
    dispatch = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    observation_started = clock.monotonic_ns()
    observation_deadline = observation_started + wait_ns
    # This observes the original production market/receiver/Guard tasks only.
    # The product's first-fill protection deadline remains unchanged.
    while True:
        assert clock.monotonic_ns() < observation_deadline, (
            "the real public crossing did not become protected within its observation FJW30"
        )
        record = execution._records.order(dispatch)
        covers = runtime.require_native_protection()._owner.desk.covers()
        if (
            record is not None
            and record.state is OrderState.FILLED
            and len(covers) == 1
            and covers[0].status is ProtectionStatus.VERIFIED
        ):
            break
        await asyncio.sleep(_POLL_SECONDS)
    protected = clock.monotonic_ns()
    # A separate readonly operation starts AFTER FILLED/VERIFIED. Give it FJW30,
    # once; preserve this exact horizon for every read while observing closure.
    effects_deadline = protected + wait_ns
    timing = {
        "settings_ms": (settings_finished - settings_started) / NS_PER_MS,
        "submit_ms": (submit_finished - settings_finished) / NS_PER_MS,
        "saved_read_ms": (capture_finished - submit_finished) / NS_PER_MS,
        "protection_observation_ms": (protected - observation_started) / NS_PER_MS,
        "old_shared_deadline_remaining_ms": (settings_started + wait_ns - protected) / NS_PER_MS,
        "effects_window_ms": FUNCTIONAL_JOURNAL_WAIT_MS,
    }
    print("P5-SEED-EFFECT-READ-START " + json.dumps(timing, sort_keys=True))  # noqa: T201 -- One bounded real phase timing; no IDs/payloads or performance claim.
    effects_started = clock.monotonic_ns()
    while True:
        assert clock.monotonic_ns() < effects_deadline, (
            "actual effect closure exceeded its original observation FJW30",
            timing,
        )
        read_started = clock.monotonic_ns()
        try:
            pending = await execution._records.pending_primary_effects(deadline_ns=effects_deadline)
        except BaseException as error:
            failed = clock.monotonic_ns()
            note = {
                **timing,
                "read_started_remaining_ms": (effects_deadline - read_started) / NS_PER_MS,
                "this_read_elapsed_ms": (failed - read_started) / NS_PER_MS,
                "effects_phase_elapsed_ms": (failed - effects_started) / NS_PER_MS,
                "read_failed_remaining_ms": (effects_deadline - failed) / NS_PER_MS,
            }
            BaseException.add_note(
                error, "P5-SEED-EFFECT-READ-FAIL " + json.dumps(note, sort_keys=True)
            )
            raise
        if not pending:
            return paper
        await asyncio.sleep(_POLL_SECONDS)


def test_default_paper_marks_unreplayed_outage_and_excludes_affected_results(  # noqa: PLR0915 -- One complete default outage/restart chronology.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Preserve the same complete recovery witness.
        async with asyncio.timeout(_SCENARIO_SECONDS):
            with loopback_rig() as rig, peer.LoopbackStreams() as streams:
                assert type(rig.clock) is SystemClock
                peer.serve_rest(rig)
                async with inputs._offloop_actual_core(tmp_path, rig.clock) as (
                    settings,
                    store,
                    _core,
                ):
                    initial: InitialInputs = (rig, streams, settings, store)
                    exchange = actors._declared_native_exchange(rig.futures.server_time_ms())
                    with (
                        default._one_listed_contract(rig),
                        _external_crossing(monkeypatch) as controlled,
                    ):
                        async with default._default_runtime(initial, monkeypatch) as (owner, _):
                            with default._startup_primary_peer(owner, initial, exchange=exchange):
                                runtime = await owner.start_paper()
                                assert runtime is not None
                                service = owner.paper_service_for_admin()
                                assert service is not None
                                paper = await _seed_protected_position(
                                    owner, service, controlled, rig.clock
                                )
                                original_book = runtime.require_started_repository().read(
                                    RiskBook.PAPER
                                )
                                assert original_book is not None
                                # Stop every consumer before choosing the actual durable cut.
                                await owner.quiesce_tool_books()
                                before = await paper.native_flat_history()
                    (saved,) = before.latest
                    assert saved is not None
                    assert before.financial is not None
                    (engine,) = saved.transition.state.engines
                    stop = next(
                        row
                        for row in engine.algos
                        if row.request.algo_type is AlgoType("STOP_MARKET")
                        and row.status is AlgoStatus.NEW
                    )
                    recorded = _RecordedOutage.after(saved, stop)
                    home = settings.bootstrap.data_path()
                    files = tuple(home / name for name in ("core.db", "paper.db"))
                    identities = tuple((path.stat().st_dev, path.stat().st_ino) for path in files)
                    # No Core/Source/Writer runs during the planned outage.
                    await asyncio.to_thread(store.close)
                    wake_ns = (recorded.stop_ms + _BAR_CLOSED_MARGIN_MS) * NS_PER_MS
                    outage_ns = wake_ns - rig.clock.now_utc_ns()
                    assert 0 < outage_ns < 2 * _MINUTE_NS + NS_PER_S
                    await asyncio.sleep(outage_ns / NS_PER_S)
                    assert rig.clock.now_utc_ns() >= recorded.stop_ms * NS_PER_MS
                    reopened = ExecutionStoreRuntime(
                        rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                    )
                    try:
                        await asyncio.to_thread(
                            reopened.open_writer,
                            core_database_settings(
                                home, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                            ),
                            wait_for_dead_holder=True,
                        )
                        restart_initial: InitialInputs = (rig, streams, settings, reopened)
                        with default._one_listed_contract(rig):
                            async with default._default_runtime(restart_initial, monkeypatch) as (
                                restart,
                                _,
                            ):
                                # The retained peer context installs its old history route;
                                # this inner context overlays ONLY the historical outage DATA.
                                with (
                                    default._startup_primary_peer(
                                        restart, restart_initial, exchange=exchange
                                    ),
                                    _recorded_rest(rig, recorded) as supplied,
                                    _at_readiness(restart) as ready,
                                ):
                                    try:
                                        restored = await restart.start_paper()
                                        assert restored is not None, (
                                            "outage replay never reached readiness"
                                        )
                                        assert len(ready) == 1
                                        (at_ready,) = ready
                                        (replayed,) = at_ready.transition.state.engines
                                        # Historical replay is deferred, not fabricated. The
                                        # real pre-outage position and native stop survive.
                                        assert replayed.quantity == engine.quantity
                                        assert replayed.fills == engine.fills
                                        retained_stop = next(
                                            row
                                            for row in replayed.algos
                                            if row.request.client_id == recorded.stop_client
                                        )
                                        assert retained_stop.status is AlgoStatus.NEW
                                        assert retained_stop.child_order_id is None
                                        assert (
                                            retained_stop.request.trigger_price
                                            == recorded.stop_trigger
                                        )
                                        assert (
                                            retained_stop.request.close_position
                                            or retained_stop.request.reduce_only
                                        )
                                        recovered_book = restored.require_started_repository().read(
                                            RiskBook.PAPER
                                        )
                                        assert recovered_book is not None
                                        assert recovered_book.ledger == original_book.ledger
                                        assert recovered_book.cash_holds == original_book.cash_holds
                                        actual_paper = restored._paper
                                        assert actual_paper is not None
                                        current = await actual_paper.native_flat_history()
                                        assert current.financial is not None
                                        durable = await asyncio.to_thread(
                                            actual_paper.batches,
                                            saved.transition.scope,
                                            # No replay transition is required by the
                                            # approved deferral: READY may retain this cut.
                                            after=saved.sequence - 1,
                                            limit=256,
                                        )
                                        assert at_ready.sequence >= saved.sequence
                                        assert any(
                                            row.sequence == at_ready.sequence
                                            and encode_transition(row.transition)
                                            == encode_transition(at_ready.transition)
                                            for row in durable
                                        ), {
                                            "ready_sequence": at_ready.sequence,
                                            "seed_sequence": saved.sequence,
                                            "durable_sequences": tuple(
                                                row.sequence for row in durable
                                            ),
                                        }
                                        # Export the actual verified cuts; their shared
                                        # eligibility barrier excludes every affected result.
                                        exported = await asyncio.to_thread(
                                            actual_paper.result_batches,
                                            saved.transition.scope,
                                            after=saved.sequence - 1,
                                            limit=256,
                                        )
                                        incomplete = tuple(
                                            row
                                            for row in exported
                                            if row.quality is PaperResultQuality.INCOMPLETE
                                        )
                                        assert incomplete
                                        ready_results = tuple(
                                            row
                                            for row in incomplete
                                            if row.saved.event_id == at_ready.event_id
                                        )
                                        assert len(ready_results) == 1
                                        (ready_result,) = ready_results
                                        assert any(
                                            gap.key == engine.profile.key
                                            and gap.processed_utc_ns == engine.last_time_ns
                                            and gap.restart_utc_ns >= wake_ns
                                            and gap.saved_event_id == saved.event_id
                                            for gap in ready_result.unreplayed_gaps
                                        ), {
                                            "seed_event": saved.event_id,
                                            "seed_processed_ns": engine.last_time_ns,
                                            "wake_ns": wake_ns,
                                            "actual_gaps": tuple(
                                                gap.model_dump(mode="json")
                                                for gap in ready_result.unreplayed_gaps
                                            ),
                                        }
                                        assert eligible_paper_results(incomplete) == ()
                                        eligible = await asyncio.to_thread(
                                            actual_paper.learning_batches,
                                            saved.transition.scope,
                                            after=saved.sequence - 1,
                                            limit=256,
                                        )
                                        assert all(row not in eligible for row in incomplete)
                                        assert all(
                                            row.quality is PaperResultQuality.COMPLETE
                                            and row.coverage_complete
                                            and not row.unreplayed_gaps
                                            for row in eligible
                                        )
                                        decoded = PaperResultBatch.model_validate_json(
                                            ready_result.model_dump_json(), strict=True
                                        )
                                        assert eligible_paper_results((decoded,)) == ()
                                        assert not any(
                                            row.transition.operation == "GAP_REPLAY"
                                            for row in durable
                                        )
                                        await actual_paper.owner.run(
                                            lambda writer: AuditLog(writer, rig.clock).verify()
                                        )
                                        assert await actual_paper.owner.run(
                                            lambda writer: writer.query("PRAGMA synchronous")
                                        ) == [(2,)]
                                    except Exception as error:
                                        error.add_note(
                                            "H2-RECORDED-PAPER-KLINES " + recorded.note()
                                        )
                                        error.add_note("actual recorded GETs=" + repr(supplied))
                                        raise
                    finally:
                        await asyncio.to_thread(reopened.close)
                    assert (
                        tuple((path.stat().st_dev, path.stat().st_ino) for path in files)
                        == identities
                    )

    asyncio.run(scenario())
