"""One default PAPER stop: physical FULL, lost adapter reply, cold recovery.

The monitor observes original functions; it does not replace a producer, reply,
clock or journal. The killed child owns both physical writers and its session.
This is PAPER financial recovery, with no LIVE, SafeBox or host-reboot credit.
"""

from __future__ import annotations

import asyncio
import faulthandler
import hashlib
import json
import os
import select
import sys
import threading
from contextlib import asynccontextmanager, contextmanager
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

import pytest  # noqa: E402

from tests.integration.service.test_p5_recorded_outage_recovery import (  # noqa: E402
    _external_crossing,
    _seed_protected_position,
)
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from tests.support.p5_cp4_first_cause import (  # noqa: E402
    capture as _capture_first_cause,
    error_data as _original_error_data,
)
from tests.unit.binance_read.rig import loopback_rig  # noqa: E402
from tests.unit.ctl import test_market_loopback_hub as peer  # noqa: E402
from tests.unit.service import test_default_paper_full_path as default  # noqa: E402
from tests.unit.service import test_native_paper_inputs as inputs  # noqa: E402
from tests.unit.service import test_native_paper_order_records as actors  # noqa: E402
from trader.adapters.paper.venue import PaperVenue  # noqa: E402
from trader.config import ConfigRow, load_settings  # noqa: E402
from trader.config import keys as configuration_keys  # noqa: E402
from trader.config.keys import PROTECT_VERIFY_DEADLINE_MS  # noqa: E402
from trader.config.settings import DEFAULT_VERSION  # noqa: E402
from trader.execution.engine import ExecEngine  # noqa: E402
from trader.execution.protection import ProtectionStatus  # noqa: E402
from trader.store import core_database_settings  # noqa: E402
from trader.store.repos.configuration import NativeConfigurationRepository  # noqa: E402
from trader.store.repos.order_machine import decode_order  # noqa: E402
from trader.store.runtime import ExecutionStoreRuntime  # noqa: E402
from trader.sys.service import paper_financial_source, paper_recovery, paper_service  # noqa: E402
from trader.sys.service.paper_execution import NativePaperExecution  # noqa: E402
from trader.sys.service.paper_protection_records import (  # noqa: E402
    NativePaperProtectionRecords,
)
from trader.sys.service.paper_runtime import NativePaperRuntime  # noqa: E402
from trader_domain.canonical_json import canonical_bytes  # noqa: E402
from trader_domain.clock import NS_PER_MS, SystemClock  # noqa: E402
from trader_domain.exec_ids import DispatchPurpose  # noqa: E402
from trader_domain.exec_machine import OrderState  # noqa: E402
from trader_domain.paper_ports import PaperSaved  # noqa: E402
from trader_domain.risk_intent import RiskBook  # noqa: E402
from trader_domain.venue_models import (  # noqa: E402
    AlgoRequest,
    AlgoStatus,
    AlgoType,
    VenueResult,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from types import CodeType

    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from trader.config import Settings
    from trader.risk.native_paper import NativePaperRiskRepository
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
    from trader_domain.exec_journal import DispatchRecord

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_MAX_TRACE = 16


_TIMING_CODES = {
    NativePaperRuntime.record_restart_results.__code__: "restart_result_metadata",
    NativePaperExecution._start.__code__: "execution_start",
    NativePaperExecution._wait_public_keys.__code__: "execution_public_keys",
    NativePaperExecution._observe_market.__code__: "execution_market",
    paper_financial_source.NativePaperFinancialSource._run_market.__code__: "financial_market",
    paper_financial_source.NativePaperFinancialSource.primary_effect_debts.__code__: "effect_debt_read",  # noqa: E501 -- Exact monitored method identity.
    paper_financial_source.NativePaperFinancialSource._verify_protected_primary_delivery.__code__: "delivery_query",  # noqa: E501 -- Exact monitored method identity.
    paper_financial_source.NativePaperFinancialSource.finish_primary_stage.__code__: "primary_stage_finish",  # noqa: E501 -- Exact monitored method identity.
}


def _emit(document: dict[str, object]) -> None:
    print(json.dumps(document, sort_keys=True), flush=True)  # noqa: T201 -- Child's bounded parent protocol.


def _risk_facts(repository: NativePaperRiskRepository) -> dict[str, object]:
    machine = repository.machine_snapshot()
    book = repository.read(RiskBook.PAPER)
    assert book is not None
    primary = [
        json.loads(raw) for key, raw in machine.orders if key.purpose is DispatchPurpose.PRIMARY
    ]
    orders = [
        decode_order(raw) for key, raw in machine.orders if key.purpose is DispatchPurpose.PRIMARY
    ]
    assert len(orders) == 1
    assert orders[0].state is OrderState.FILLED
    assert orders[0].cumulative_quantity > 0
    holds = [
        {
            "reservation_id": hold.reservation_id,
            "record_hash": hold.record_hash,
            "context_hash": hold.context_hash,
            "release_sha256": hold.release_sha256,
            "paying_pool": {
                "book": hold.paying_pool.book.value,
                "venue": hold.paying_pool.venue.value,
                "segment": hold.paying_pool.segment.value,
                "asset": hold.paying_pool.asset,
            },
            "native_amount": str(hold.native_amount),
        }
        for hold in book.cash_holds
    ]
    retained = [
        {
            "reservation_id": item.spec.original.reservation_id,
            "quantity": str(item.spec.original.quantity),
            "retained": str(item.retained_units),
            "phase": item.phase.value,
        }
        for item in book.ledger.items
        if item.retained_units > 0
    ]
    assert len(holds) == len(retained) == 1
    assert book.cash_holds[0].native_amount > 0
    return {"primary_orders": primary, "cash_holds": holds, "retained": retained}


def _saved_facts(saved: PaperSaved) -> dict[str, object]:
    (engine,) = saved.transition.state.engines
    document = engine.model_dump(mode="json")
    return {
        "quantity": str(engine.quantity),
        "orders": document["orders"],
        "fills": document["fills"],
        "algos": document["algos"],
        "book_update_id": engine.book_update_id,
        "revision": saved.revision,
        "sequence": saved.sequence,
    }


def _primary_facts(source: paper_financial_source.NativePaperFinancialSource) -> dict[str, object]:
    _origin, bound = paper_financial_source._bound(source)
    life = bound.primary
    result: dict[str, object] = {
        "opened": life is not None,
        "delivery": bound.delivery_primary is not None,
        "s9_started": bound.s9_started is not None,
    }
    if life is not None:
        terminal = life.terminal
        result.update(
            {
                "state": life.state,
                "tasks": len(life.tasks),
                "read_queries": len(life.read_queries),
                "errors": [type(error).__name__ for error in life.errors],
                "revoked": life.revoked,
                "census_fresh": life.census_fresh,
                "now_mono_ns": life.clock.monotonic_ns(),
                "deadline_ns": life.deadline_ns,
                "keys": [
                    {
                        "purpose": key.key.purpose.value,
                        "state": key.state,
                        "reason": key.reason,
                        "loan": key.loan is not None,
                        "capture": key.capture is not None,
                        "resources_started": key.resources_started,
                        "resources_closed": key.resources_closed,
                        "query_attempted": key.query_attempted,
                        "confirmation": key.confirmation,
                    }
                    for key in life.keys.values()
                ],
                "terminal": None
                if terminal is None
                else {
                    "state": terminal.state,
                    "census_fresh": terminal.census_fresh,
                    "remaining": [
                        {
                            "saved_sequence": debt.saved_sequence,
                            "event_ordinal": debt.event_ordinal,
                            "purpose": debt.dispatch_key.purpose.value,
                            "kinds": [effect.kind.value for effect in debt.effects],
                        }
                        for debt in terminal.remaining
                    ],
                    "reasons": [
                        {"purpose": key.purpose.value, "reason": reason}
                        for key, reason in terminal.reasons
                    ],
                    "protection_only": terminal.protection_only,
                },
            }
        )
    return result


class _Boundary:
    """One finite observer of the original stop and original cold query/writes."""

    def __init__(
        self,
        directory: Path,
        expected: dict[str, object] | None,
        *,
        cut_state: str,
        book: actors._DeclaredNativeBook,
        controlled: _CrossingPeer,
        clock: SystemClock,
    ) -> None:
        self.directory, self.expected, self.cut_state = directory, expected, cut_state
        self.book, self.controlled, self.clock = book, controlled, clock
        self.timings: list[dict[str, object]] = []
        self.timing_count = 0
        self.market_tasks: list[asyncio.Task[object]] = []
        self.persisted: tuple[PaperVenue, PaperSaved] | None = None
        self.claimed: tuple[NativePaperProtectionRecords, DispatchRecord] | None = None
        self.cold: dict[str, object] | None = None
        self.ready: dict[str, object] | None = None
        self.obligations: dict[str, object] | None = None
        self.primary: dict[str, object] | None = None
        self.observations: list[dict[str, object]] = []
        self.observation_count = 0
        self.startup: dict[str, object] | None = None
        self.trace: list[dict[str, object]] = []
        self.trace_count = 0
        self.adapter_returns = 0

    def timed(self, code: CodeType, event: str) -> None:
        if self.expected is not None:
            self.timing_count += 1
            if len(self.timings) < 32:
                self.timings.append(
                    {
                        "phase": _TIMING_CODES[code],
                        "event": event,
                        "mono_ns": self.clock.monotonic_ns(),
                    }
                )

    def note(self, event: str, **fields: object) -> None:
        self.trace_count += 1
        if len(self.trace) < _MAX_TRACE:
            self.trace.append({"event": event, **fields})

    def started(self, code: CodeType, _offset: int) -> None:  # noqa: C901, PLR0912 -- One finite passive projection of original physical boundaries.
        frame = sys._getframe(1)
        local = frame.f_locals
        if code in _TIMING_CODES:
            self.timed(code, "START")
            if (
                self.expected is not None
                and code is paper_financial_source.NativePaperFinancialSource._run_market.__code__
            ):
                task = asyncio.current_task()
                if task is not None and len(self.market_tasks) < 4:
                    self.market_tasks.append(task)
        elif code is PaperVenue.algo_by_client_id.__code__:
            self.note("QUERY_START", client_id=local["client_id"])
        elif code is paper_financial_source.NativePaperFinancialSource._primary_admit_s9.__code__:
            if self.expected is not None:
                self.primary = _primary_facts(local["self"])
        elif code is paper_recovery._require_closed_obligations.__code__:
            if self.expected is not None:
                observed = local["observed"]
                states = dict(observed.machine.dispatch_states)
                self.obligations = {
                    "pending_effects": len(observed.pending_effects),
                    "pending_effect_types": [
                        type(effect).__name__ for effect in observed.pending_effects[:4]
                    ],
                    "pending_debts": [
                        {
                            "publication_id": debt.publication_id,
                            "saved_sequence": debt.saved_sequence,
                            "event_ordinal": debt.event_ordinal,
                            "purpose": debt.dispatch_key.purpose.value,
                            "kinds": [effect.kind.value for effect in debt.effects],
                        }
                        for debt in observed.pending_effects[:4]
                    ],
                    "unresolved_dispatches": len(observed.unresolved_dispatches),
                    "unresolved": [
                        {"purpose": key.purpose.value, "state": states.get(key)}
                        for key in observed.unresolved_dispatches[:4]
                    ],
                    "cash_holds": len(observed.cash_holds),
                    "pending_predicate": bool(observed.pending_effects),
                    "unresolved_predicate": bool(observed.unresolved_dispatches),
                }
        elif code is paper_service._publish_service_inputs.__code__:
            if self.expected is not None:
                service = local["owner"]
                assert service._staged_inputs is not None
                venue = service._staged_inputs[2]._engine._writes
                assert type(venue) is PaperVenue
                assert venue._saved is not None
                self.ready = _saved_facts(venue._saved)
                self.note("READINESS")
        elif code is ExecEngine.submit_system.__code__:
            request = local["request"]
            if type(request) is AlgoRequest and request.algo_type is AlgoType("STOP_MARKET"):
                self.note("STOP_SUBMIT", client_id=request.client_id)
        else:
            assert code is PaperVenue._response.__code__
            saved = local["saved"]
            assert type(saved) is PaperSaved
            if saved.transition.operation not in {"SUBMIT_ALGO", "SUBMIT_ORDER"}:
                return
            venue = local["self"]
            assert type(venue) is PaperVenue
            self.note(
                "ADAPTER_EFFECT",
                operation=saved.transition.operation,
                client_id=local["snapshot"].client_id,
                mono_ns=venue.market.clock.monotonic_ns(),
                quantity=str(saved.transition.state.engines[0].quantity),
            )
            if self.expected is None and saved.transition.operation == "SUBMIT_ALGO":
                self.persisted = (venue, saved)
                if self.cut_state == "SENT":
                    self.cut(venue, saved)

    def returned(self, code: CodeType, _offset: int, result: object) -> None:  # noqa: C901, PLR0912 -- One finite passive projection of original physical boundaries.
        local = sys._getframe(1).f_locals
        if code in _TIMING_CODES:
            self.timed(code, "RETURN")
        elif code is NativePaperProtectionRecords.claim_sent_async.__code__:
            record = local["record"]
            if record.key.purpose is DispatchPurpose.PROTECT_STOP and result is True:
                self.claimed = (local["self"], record)
        elif code is NativePaperProtectionRecords.__init__.__code__:
            if self.expected is not None:
                actor = local["self"]
                self.cold = _risk_facts(actor._owner.repository)
                records = [
                    actor.record(key)
                    for key in actor.load_keys()
                    if key.purpose is DispatchPurpose.PROTECT_STOP
                ]
                assert len(records) == 1
                record = records[0]
                assert record is not None
                self.cold["stop_client_id"] = record.client_id
                self.cold["dispatch_state"] = actor.dispatch_state(record.key)
                self.cold["dispatch_sha256"] = hashlib.sha256(
                    canonical_bytes(record.body())
                ).hexdigest()
        elif code is NativePaperProtectionRecords.record_outcome.__code__:
            actor, record = local["self"], local["record"]
            if record.key.purpose is DispatchPurpose.PROTECT_STOP:
                assert actor.dispatch_state(record.key) == "OUTCOME"
                self.note(
                    "OUTCOME_FULL", client_id=record.client_id, adapter_returns=self.adapter_returns
                )
                if self.expected is None and self.cut_state == "OUTCOME":
                    assert self.persisted is not None
                    self.cut(*self.persisted)
        elif (
            code
            is paper_financial_source.NativePaperFinancialSource.primary_observation_capture.__code__  # noqa: E501 -- Exact original callback identity.
        ):
            if self.expected is not None:
                self.observation_count += 1
                if len(self.observations) < 8:
                    completed = local["completed"]
                    event = local["event"]
                    self.observations.append(
                        {
                            "saved_sequence": local["received"].saved.sequence,
                            "event_ordinal": local["received"].ordinal,
                            "previous_cumulative": str(local["previous"].cumulative_quantity),
                            "changed_cumulative": str(local["_changed"].cumulative_quantity),
                            "event_cumulative": str(event.cumulative_quantity),
                            "trade_id": event.trade_id,
                            "fill_ids": list(local["fills"]),
                            "progress_fill_ids": sorted(completed.progress.fill_ids),
                            "disposition": "DUPLICATE" if local["duplicate"] else "APPLIED",
                        }
                    )
        elif code is PaperVenue.algo_by_client_id.__code__:
            assert type(result) is VenueResult
            self.note(
                "QUERY_RETURN",
                client_id=local["client_id"],
                outcome=result.outcome.outcome_class.value,
                found=result.snapshot is not None,
            )
        else:
            assert code is PaperVenue.submit_algo.__code__
            self.adapter_returns += 1

    def cut(self, venue: PaperVenue, saved: PaperSaved) -> None:
        assert self.claimed is not None
        actor, record = self.claimed
        assert actor.dispatch_state(record.key) == self.cut_state
        if self.cut_state == "SENT":
            assert self.adapter_returns == 0
        else:
            # Native facade and retained economic worker each return through
            # submit_algo. This cut requires a reply, not a Python-frame census.
            assert self.adapter_returns > 0
        (engine,) = saved.transition.state.engines
        (stop,) = engine.algos
        assert stop.request.client_id == record.client_id
        assert stop.request.algo_type is AlgoType("STOP_MARKET")
        assert stop.status is AlgoStatus.NEW
        assert engine.quantity > 0
        protection = actor._owner.runtime.require_native_protection()
        (cover,) = protection._owner.desk.covers()
        assert cover.trade.first_fill_mono_ns is not None
        assert cover.deadline_mono_ns == cover.trade.protection_deadline_mono_ns
        assert venue.market.clock.monotonic_ns() < cover.deadline_mono_ns
        facts = {
            **_risk_facts(actor._owner.repository),
            "saved": _saved_facts(saved),
            "stop_client_id": record.client_id,
            "dispatch_state": actor.dispatch_state(record.key),
            "dispatch_sha256": hashlib.sha256(canonical_bytes(record.body())).hexdigest(),
            "first_fill_mono_ns": cover.trade.first_fill_mono_ns,
            "protection_deadline_mono_ns": cover.deadline_mono_ns,
            "adapter_returns": self.adapter_returns,
            "placement_depth": cover.depth,
            "peer_book": {"baseline": self.book.baseline, "revision": self.book.revision},
            "peer_crossed": self.controlled.crossed,
        }
        (self.directory / "cp4s-cut.json").write_bytes(canonical_bytes(facts) + b"\n")
        boundary = (
            "PAPER_STOP_FULL_BEFORE_ADAPTER_OUTCOME"
            if self.cut_state == "SENT"
            else "PAPER_OUTCOME_FULL_BEFORE_COVER_CHECKPOINT"
        )
        _emit({"boundary": boundary, "facts": facts})
        print(f"READY {os.getpid()}", flush=True)  # noqa: T201 -- Existing pidfd child protocol.
        readable, _, _ = select.select([sys.stdin], [], [], WAIT_S)
        assert readable, "parent did not physically kill the held child within FJW30"
        raise AssertionError("CP-4s requires SIGKILL; normal release cannot qualify")


@contextmanager
def _observe(boundary: _Boundary) -> Iterator[None]:
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    starts = (
        PaperVenue._response.__code__,
        PaperVenue.algo_by_client_id.__code__,
        ExecEngine.submit_system.__code__,
        paper_service._publish_service_inputs.__code__,
        paper_recovery._require_closed_obligations.__code__,
        paper_financial_source.NativePaperFinancialSource._primary_admit_s9.__code__,
        *_TIMING_CODES,
    )
    returns = (
        NativePaperProtectionRecords.claim_sent_async.__code__,
        NativePaperProtectionRecords.__init__.__code__,
        NativePaperProtectionRecords.record_outcome.__code__,
        paper_financial_source.NativePaperFinancialSource.primary_observation_capture.__code__,
        PaperVenue.algo_by_client_id.__code__,
        PaperVenue.submit_algo.__code__,
        *_TIMING_CODES,
    )
    codes = tuple(dict.fromkeys((*starts, *returns)))
    monitor.use_tool_id(tool, "p5-paper-stop-real-kill")
    previous = {code: monitor.get_local_events(tool, code) for code in codes}
    old_start = monitor.register_callback(tool, monitor.events.PY_START, boundary.started)
    old_return = monitor.register_callback(tool, monitor.events.PY_RETURN, boundary.returned)
    try:
        for code in codes:
            events = (monitor.events.PY_START if code in starts else 0) | (
                monitor.events.PY_RETURN if code in returns else 0
            )
            monitor.set_local_events(tool, code, events)
        yield
    finally:
        for code in codes:
            monitor.set_local_events(tool, code, previous[code])
        monitor.register_callback(tool, monitor.events.PY_START, old_start)
        monitor.register_callback(tool, monitor.events.PY_RETURN, old_return)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


@asynccontextmanager
async def _cold_core(
    directory: Path, clock: SystemClock
) -> AsyncIterator[tuple[Settings, ExecutionStoreRuntime]]:
    """Reopen original Core; read verified config documents, never seed again."""
    base = load_settings(directory / "bootstrap.toml")
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        await asyncio.to_thread(
            store.open_writer,
            core_database_settings(
                base.bootstrap.data_path(), busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            ),
            wait_for_dead_holder=True,
        )
        owner = await asyncio.to_thread(store.startup_call, lambda actual, _writer: actual)
        capture = await asyncio.to_thread(NativeConfigurationRepository(owner).capture)
        assert capture is not None
        settings = load_settings(
            directory / "bootstrap.toml",
            tuple(ConfigRow.model_validate_json(row, strict=True) for row in capture.rows),
        )
        yield settings, store
    finally:
        await asyncio.to_thread(store.close)


def _task_facts(task: asyncio.Task[object] | None) -> dict[str, object] | None:
    if task is None:
        return None
    chain: list[str] = []
    current = task.get_coro()
    for _ in range(16):
        frame = getattr(current, "cr_frame", None)
        if frame is None:
            frame = getattr(current, "gi_frame", None)
        chain.append(
            type(current).__name__ if frame is None else f"{frame.f_code.co_name}:{frame.f_lineno}"
        )
        waiting = getattr(current, "cr_await", None)
        if waiting is None:
            waiting = getattr(current, "gi_yieldfrom", None)
        if waiting is None:
            break
        current = waiting
    return {
        "await_chain": chain,
        "done": task.done(),
        "cancelled": task.cancelled(),
        "cancelling": task.cancelling(),
        "stack": [f"{frame.f_code.co_name}:{frame.f_lineno}" for frame in task.get_stack(limit=4)],
        "error": str(task.exception()) if task.done() and not task.cancelled() else None,
    }


def _startup_facts(owner: ProductionExecutionBootstrap) -> dict[str, object]:
    service = owner._paper_service
    execution = None if service is None else service._execution
    return {
        "deadline_ns": owner._paper_deadline,
        "now_mono_ns": owner._clock.monotonic_ns(),
        "closed": owner.closed_now(),
        "published_ready": owner._paper_ready_runtime is not None,
        "bootstrap": _task_facts(cast("asyncio.Task[object] | None", owner._paper_startup)),
        "service": _task_facts(
            None if service is None else cast("asyncio.Task[object] | None", service._startup)
        ),
        "execution": _task_facts(
            None if execution is None else cast("asyncio.Task[object] | None", execution._startup)
        ),
    }


def _restore_peer(
    exchange: actors._DeclaredNativeExchange,
    controlled: _CrossingPeer,
    expected: dict[str, object],
) -> None:
    """The exchange outlives its consumer; restore only its own external wire DATA."""
    prior = cast("dict[str, object]", expected["peer_book"])
    book = exchange.books["BTCUSDT", 1]
    assert book.baseline == prior["baseline"]
    book.revision = cast("int", prior["revision"])
    assert book.revision >= 0
    crossed = cast("dict[str, list[list[str]]]", expected["peer_crossed"])
    controlled.crossed = {
        side: tuple((price, quantity) for price, quantity in crossed[side])
        for side in ("bids", "asks")
    }


def _select_registered_default_version(verify_default_ms: int) -> None:
    """One code-version default for EVERY genuine registry in this isolated child.

    Keep it until physical process exit, including original failure cleanup.
    No option means no change; no ConfigRow or configuration function is replaced.
    """
    assert verify_default_ms in (10_000, 35_000)
    original = configuration_keys.REGISTERED_KEYS
    name = PROTECT_VERIFY_DEADLINE_MS.name
    assert sum(key.name == name for key in original) == 1
    selected = tuple(
        replace(key, default=replace(key.default, value=verify_default_ms))
        if key.name == name
        else key
        for key in original
    )
    assert all(old is new for old, new in zip(original, selected, strict=True) if old.name != name)
    pytest.MonkeyPatch().setattr(configuration_keys, "REGISTERED_KEYS", selected)


async def _default_version_settings(
    directory: Path,
    settings: Settings,
    store: ExecutionStoreRuntime,
    *,
    verify_default_ms: int,
    recover: bool,
) -> Settings:
    """Record actual absent-row settings; original replay compiles the same defaults."""
    capture = await asyncio.to_thread(NativeConfigurationRepository(store.core_writer).capture)
    assert capture is not None
    rows = tuple(ConfigRow.model_validate_json(raw, strict=True) for raw in capture.rows)
    assert all(row.key != PROTECT_VERIFY_DEADLINE_MS.name for row in rows)
    assert settings.get(PROTECT_VERIFY_DEADLINE_MS) == verify_default_ms
    assert settings.version_of(PROTECT_VERIFY_DEADLINE_MS) == DEFAULT_VERSION
    (
        directory / ("cp4s-default-recover.json" if recover else "cp4s-default-seed.json")
    ).write_bytes(
        canonical_bytes(
            {
                "value": settings.get(PROTECT_VERIFY_DEADLINE_MS),
                "version": settings.version_of(PROTECT_VERIFY_DEADLINE_MS),
                "explicit_rows": 0,
            }
        )
        + b"\n"
    )
    return settings


async def _run(  # noqa: PLR0915 -- One child lifecycle retains its first failure through retirement.
    directory: Path,
    *,
    recover: bool,
    cut_state: str,
    verify_default_ms: int | None = None,
) -> None:
    expected = (
        cast("dict[str, object]", json.loads((directory / "cp4s-cut.json").read_bytes()))
        if recover
        else None
    )
    with (
        pytest.MonkeyPatch.context() as monkeypatch,
        loopback_rig() as rig,
        peer.LoopbackStreams() as streams,
    ):
        assert type(rig.clock) is SystemClock
        peer.serve_rest(rig)
        context = (
            _cold_core(directory, rig.clock)
            if recover
            else inputs._offloop_actual_core(directory, rig.clock)
        )
        async with context as opened:
            settings, store = opened[:2]
            if verify_default_ms is not None:
                settings = await _default_version_settings(
                    directory,
                    settings,
                    store,
                    verify_default_ms=verify_default_ms,
                    recover=recover,
                )
            initial = (rig, streams, settings, store)
            exchange = actors._declared_native_exchange(rig.futures.server_time_ms())
            with default._one_listed_contract(rig), _external_crossing(monkeypatch) as controlled:
                async with default._default_runtime(initial, monkeypatch) as (owner, _):
                    if expected is not None:
                        _restore_peer(exchange, controlled, expected)
                    observed = _Boundary(
                        directory,
                        expected,
                        cut_state=cut_state,
                        book=exchange.books["BTCUSDT", 1],
                        controlled=controlled,
                        clock=rig.clock,
                    )
                    with (
                        default._startup_primary_peer(owner, initial, exchange=exchange),
                        _observe(observed),
                        _capture_first_cause() as first_cause,
                    ):
                        stage = "START_PAPER"
                        try:
                            runtime = await owner.start_paper()
                            observed.startup = _startup_facts(owner)
                            observed.startup["timings"] = observed.timings
                            observed.startup["timing_count"] = observed.timing_count
                            observed.startup["market_tasks"] = [
                                _task_facts(task) for task in observed.market_tasks
                            ]
                            if runtime is None:
                                stacks = directory / "cp4s-stacks.txt"
                                with stacks.open("w", encoding="utf-8") as output:
                                    faulthandler.dump_traceback(file=output, all_threads=True)
                                observed.startup["thread_stacks"] = stacks.read_text(
                                    encoding="utf-8"
                                )[:65536]
                            assert runtime is not None, observed.startup
                            service = owner.paper_service_for_admin()
                            assert service is not None
                            if not recover:
                                stage = "SEED_PROTECTED_POSITION"
                                await _seed_protected_position(
                                    owner, service, controlled, rig.clock
                                )
                                raise AssertionError(  # noqa: TRY301 -- Preserve original boundary failure in child report.
                                    "the actual protective stop never reached CP-4s"
                                )
                            stage = "CHECK_COLD_RECOVERY_PROTECTION"
                            assert expected is not None
                            assert observed.cold is not None
                            assert observed.ready is not None
                            paper = runtime._paper
                            assert paper is not None
                            # Observe original Guard/receiver work; no test recovery consumer.
                            deadline = (
                                rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                            )
                            while True:
                                history = await paper.native_flat_history(deadline_ns=deadline)
                                (saved,) = history.latest
                                assert saved is not None
                                (engine,) = saved.transition.state.engines
                                covers = runtime.require_native_protection()._owner.desk.covers()
                                protected = (
                                    len(covers) == 1
                                    and covers[0].status is ProtectionStatus.VERIFIED
                                )
                                if engine.quantity == 0 or protected:
                                    break
                                assert rig.clock.monotonic_ns() < deadline, (
                                    "original recovery never protected or flattened "
                                    "the retained position"
                                )
                                await asyncio.sleep(0.01)
                            _emit(
                                {
                                    "boundary": "COLD_PAPER_STOP_RECOVERY",
                                    "pid": os.getpid(),
                                    "session": os.getsid(0),
                                    "cold": observed.cold,
                                    "ready": observed.ready,
                                    "startup": observed.startup,
                                    "saved": _saved_facts(saved),
                                    "protected": protected,
                                    "placement_depths": [cover.depth for cover in covers],
                                    **(
                                        {
                                            "protection_windows": [
                                                {
                                                    "first_fill_mono_ns": (
                                                        cover.trade.first_fill_mono_ns
                                                    ),
                                                    "trade_deadline_mono_ns": (
                                                        cover.trade.protection_deadline_mono_ns
                                                    ),
                                                    "cover_deadline_mono_ns": (
                                                        cover.deadline_mono_ns
                                                    ),
                                                    "binding_deadline_mono_ns": (
                                                        cover.binding.trade.protection_deadline_mono_ns
                                                    ),
                                                }
                                                for cover in covers
                                            ]
                                        }
                                        if verify_default_ms is not None
                                        else {}
                                    ),
                                    "cover_algos": [
                                        None
                                        if cover.algo is None
                                        else {
                                            "state": None
                                            if cover.algo.state is None
                                            else cover.algo.state.value,
                                            "algo_id": cover.algo.algo_id,
                                        }
                                        for cover in covers
                                    ],
                                    "trace": observed.trace,
                                    "trace_count": observed.trace_count,
                                }
                            )
                        except BaseException as error:
                            facts = {
                                "original_child_stage": stage,
                                "original_body_error": _original_error_data(error),
                                "system_currentness_at_original_raise": first_cause.snapshot(),
                                "cold": observed.cold,
                                "market_verdict_at_original_raise": _original_market_failure(error),
                                "ready": observed.ready,
                                "obligations": observed.obligations,
                                "primary": observed.primary,
                                "observations": observed.observations,
                                "observation_count": observed.observation_count,
                                "startup": observed.startup,
                                "trace": observed.trace,
                                "trace_count": observed.trace_count,
                            }
                            # A later teardown failure can replace this error.
                            # Parent reads the bounded facts after physical exit.
                            try:
                                (directory / "cp4s-failure.json").write_bytes(
                                    canonical_bytes(facts) + b"\n"
                                )
                            except BaseException as persistence_error:  # noqa: BLE001
                                raise BaseExceptionGroup(
                                    "CP4 original failure and facts persistence",
                                    [error, persistence_error],
                                ) from None
                            BaseException.add_note(
                                error, "P5-CP4S-ACTUAL " + json.dumps(facts, sort_keys=True)
                            )
                            raise


def _original_market_failure(error: BaseException) -> dict[str, object] | None:
    """Copy immutable verdict DATA from the original traceback before fixture cleanup."""
    from trader_domain.market_quality import SymbolVerdict  # noqa: PLC0415 -- Error-only DATA schema.

    try:
        trace = error.__traceback__
        for _ in range(64):
            if trace is None:
                return None
            frame = trace.tb_frame
            if frame.f_code.co_name == "observation" and frame.f_code.co_filename.replace(
                "\\", "/"
            ).endswith("/src/trader/adapters/paper/market.py"):
                local = frame.f_locals
                verdict = local.get("verdict")
                if not isinstance(verdict, SymbolVerdict):
                    return {"status": "UNKNOWN", "line": trace.tb_lineno}
                return {
                    "status": "ORIGINAL_RAISE_DATA",
                    "line": trace.tb_lineno,
                    "now_mono_ns": local.get("now"),
                    "market_max_age_ns": local.get("max_age_ns"),
                    "as_of_mono_ns": verdict.as_of_mono_ns,
                    "state": verdict.state.value,
                    "own_state": verdict.own_state.value,
                    "provisional": verdict.provisional,
                    "excluded": verdict.excluded,
                    "gate_open": verdict.gate_open,
                    "book_judged": verdict.book_judged,
                    "reasons": verdict.reasons,
                    "ntc_codes": tuple(code.value for code in verdict.ntc_codes),
                }
            trace = trace.tb_next
    except Exception as diagnostic_error:  # noqa: BLE001 -- Preserve the subject's original failure.
        return {"status": "UNKNOWN", "diagnostic_error": type(diagnostic_error).__name__}
    return None


def main() -> None:
    directory, mode = Path(sys.argv[1]), sys.argv[2]
    assert len(sys.argv) in (3, 4)
    verify_default_ms = None if len(sys.argv) == 3 else int(sys.argv[3])
    if verify_default_ms is not None:
        _select_registered_default_version(verify_default_ms)
    assert mode in {"kill", "kill-outcome", "recover"}
    assert os.getpid() == os.getsid(0)
    watchdog = threading.Timer(3 * WAIT_S, lambda: os._exit(124))
    watchdog.daemon = True
    watchdog.start()
    try:
        asyncio.run(
            _run(
                directory,
                recover=mode == "recover",
                cut_state="OUTCOME" if mode == "kill-outcome" else "SENT",
                verify_default_ms=verify_default_ms,
            )
        )
    finally:
        watchdog.cancel()
        watchdog.join(WAIT_S)


if __name__ == "__main__":
    main()
