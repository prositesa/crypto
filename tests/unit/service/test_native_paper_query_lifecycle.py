"""Causal original QUERY lifetime controls, runtime pending Linux qualification.

The loopback exchange peer supplies synthetic market DATA. P4, records/engine,
Source, kernel boot, NativeWork, Writer transaction, markers and debt are the
original producers. Delivery holds delegate original operations; no native DATA
or registry is seeded.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
import sys
import textwrap
from contextlib import asynccontextmanager, contextmanager, nullcontext
from dataclasses import dataclass, field
from threading import Event
from types import CodeType
from typing import TYPE_CHECKING, cast

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import native_paper_market_peer as market_peer
from tests.unit.service import test_native_paper_market_refresh as market_cases
from tests.unit.service import test_native_paper_primary_observed as primary_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.adapters.paper.venue import PaperVenue
from trader.execution.engine import ExecStatus
from trader.risk import native_paper
from trader.risk.memory_store import InvalidCommit
from trader.store.audit_db import AuditLog
from trader.store.repos.paper import PaperRepository
from trader.sys.service import paper_financial_source as source_module
from trader.sys.service import paper_protection_source as defining_reads
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import EffectKind, OrderRecord, OrderState
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import (
    ReservationEvent,
    ReservationEventKind,
    ReservationItem,
    ReservationPhase,
    mark_unknown,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from types import FunctionType

    from tests.unit.service.test_native_paper_initial_state import InitialCase, InitialInputs
    from trader.execution.engine import ExecEngine
    from trader.store import connection
    from trader_domain.clock import Clock
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.venue_models import VenueOrder, VenueResult, VenueScope
    from trader_domain.venues import InstrumentKey

initial_inputs = system_cases.initial_inputs
crossing_peer = market_peer.crossing_peer
__all__ = ["initial_inputs"]


@dataclass(frozen=True)
class _GenuineQuery:
    case: InitialCase
    engine: ExecEngine
    receiver: source_module.NativePaperPrimaryReceiver
    key: DispatchKey
    deadline_ns: int


@asynccontextmanager
async def _genuine_query(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    *,
    open_stage: bool = True,
    defer_zero_fill_ack: bool = False,
) -> AsyncIterator[_GenuineQuery]:
    async with (
        read_cases._active_case(initial_inputs, monkeypatch) as active,
        system_cases._actual_setting_chain(active, initial_inputs, observe_cost=False) as actual,
        system_cases._live_setting_peer(actual),
    ):
        await primary_cases._prepare_original_primary_for_source_error(actual)
        injection = (
            primary_cases._defer_zero_fill_primary_query(monkeypatch)
            if defer_zero_fill_ack
            else nullcontext()
        )
        with injection:
            (
                report,
                _primary_deadline,
            ) = await primary_cases._submit_primary_after_setting_as_production(actual)
        assert report.status is ExecStatus.RECORDED, (report.status, report.code)
        assert report.order_state is OrderState.ACKED
        key = DispatchKey(actual.original.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        if defer_zero_fill_ack:
            debts = await actual.records.pending_primary_effects(deadline_ns=_primary_deadline)
            assert any(
                debt.dispatch_key == key
                and any(effect.kind is EffectKind.VERIFY_ORDER for effect in debt.effects)
                for debt in debts
            ), "the deferred original ACK debt must survive the completed PRIMARY"
            assert not active.case.owner._works
        receiver = source_module.NativePaperPrimaryReceiver(active.case.runtime)
        # This independent READ lifecycle starts after the completed PRIMARY request.
        # One functional deadline covers open, every query and finish without renewal.
        deadline = (
            active.case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        )
        if open_stage:
            assert key in await receiver.open(deadline_ns=deadline)
        yield _GenuineQuery(active.case, actual.engine, receiver, key, deadline)


class _AbortActualQueryError(Exception):
    """A control exception at an observed original physical statement."""


def _publish_line(phase: str) -> tuple[CodeType, int]:
    method = PaperRepository._publish_native_primary_query
    source, start = inspect.getsourcelines(method)
    tree = ast.parse(textwrap.dedent("".join(source)))
    outer = tree.body[0]
    assert isinstance(outer, ast.FunctionDef)
    publish = next(
        node for node in outer.body if isinstance(node, ast.FunctionDef) and node.name == "publish"
    )
    code = next(
        value
        for value in method.__code__.co_consts
        if isinstance(value, CodeType) and value.co_name == "publish"
    )
    syncs = [
        node
        for node in ast.walk(publish)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "_sync"
    ]
    assert len(syncs) == 2
    if phase in {"post_commit", "trust_fallback"}:
        return code, start + max(node.lineno for node in syncs) - 1
    full = next(
        node
        for node in ast.walk(publish)
        if isinstance(node, ast.With)
        and any(
            isinstance(item.context_expr, ast.Call)
            and isinstance(item.context_expr.func, ast.Attribute)
            and item.context_expr.func.attr == "transaction"
            for item in node.items
        )
    )
    inside = full.body[1]
    assert isinstance(inside, ast.Try)
    return code, start + inside.body[0].lineno - 1


@contextmanager
def _original_line_cause(phase: str, failure: BaseException) -> Iterator[list[tuple[str, ...]]]:
    code, target = _publish_line(phase)
    method = PaperRepository._publish_native_primary_query
    before = tuple(sys.monitoring.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(before) if owner is None)
    observed: list[tuple[str, ...]] = []

    def line(actual: CodeType, number: int) -> None:
        assert actual is code
        if number != target or observed:
            return
        frame = sys._getframe(1)
        cell, writer = frame.f_locals["disposition"], frame.f_locals["writer"]
        with cell.lock:
            markers = cell.markers
        observed.append(markers)
        if phase == "in_body":
            assert markers == ("ENTERED",)
            assert writer.transaction_active
            raise failure
        assert markers == ("ENTERED", "BODY_DONE", "COMMITTED")
        assert not writer.transaction_active
        if phase == "trust_fallback":
            # Hostile cache invalidation carries no financial/journal authority.
            # It must force the actual original replay under the existing budget.
            frame.f_locals["self"]._trust = None
        else:
            raise failure

    sys.monitoring.use_tool_id(tool, "genuine-query-full-cause")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, line)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.LINE)
        yield observed
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, None)
        sys.monitoring.free_tool_id(tool)
        assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == before
        assert PaperRepository._publish_native_primary_query is method


@pytest.mark.parametrize("phase", ["in_body", "post_commit"])
def test_genuine_query_failure_uses_actual_rollback_or_committed_receipt(  # noqa: PLR0915 -- Exact leased genuine Source/FULL/accounting lifecycle.
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    phase: str,
) -> None:
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)
    from pydantic import TypeAdapter  # noqa: PLC0415 -- Imports confined to the two leased test functions.

    from trader.store.repos.events import OutboxEvent  # noqa: PLC0415 -- Exact two-function lease.
    from trader.store.repos.paper_risk import (  # noqa: PLC0415 -- Exact two-function lease.
        PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
        PaperPrimaryEffectCompletionV2,
        PaperPrimaryEffectRefusedError,
        PaperRiskEvent,
        VerifiedPrimaryQuery,
        derive_primary_effect_completion_v2,
    )
    from trader_domain.canonical_json import canonical_bytes  # noqa: PLC0415 -- Exact two-function lease.
    from trader_domain.exec_machine import (  # noqa: PLC0415 -- Exact two-function lease.
        EffectKind,
    )
    from trader_domain.paper_financial import encode_financial  # noqa: PLC0415 -- Exact two-function lease.

    if TYPE_CHECKING:
        from trader.store.connection import WriterConnection  # noqa: PLC0415 -- Exact two-function lease.

    type DebtRows = tuple[tuple[native_paper.PaperPrimaryEffectDebt, OutboxEvent], ...]

    async def scenario() -> None:  # noqa: PLR0915 -- Keep original cause/receipt/census and one real lifecycle together.
        async with _genuine_query(initial_inputs, monkeypatch, defer_zero_fill_ack=True) as query:
            case, key, deadline = query.case, query.key, query.deadline_ns

            def read_pre_query(writer: WriterConnection) -> tuple[DebtRows, bytes, int]:
                with writer.read_budget(case.paper._primary_read_check(writer, deadline)):
                    case.paper._sync(writer, case.paper._financial_scopes)
                    journal, cut = case.paper._risk, case.paper._financial_cut
                    assert journal is not None
                    assert cut is not None
                    current = journal._publication
                    assert current is not None
                    assert journal.verified_queries(writer, key) == ()
                    pending = journal.primary_effects_pending(writer, current)
                    tail = writer.query("SELECT max(seq) FROM event_outbox")[0][0]
                    assert type(tail) is int
                    rows = tuple(
                        (debt, journal._event(writer, debt.publication_id)) for debt in pending
                    )
                    return rows, encode_financial(cut), tail

            def check_committed_effects(writer: WriterConnection) -> frozenset[str]:
                with writer.read_budget(case.paper._primary_read_check(writer, deadline)):
                    case.paper._sync(writer, case.paper._financial_scopes)
                    journal, cut = case.paper._risk, case.paper._financial_cut
                    assert journal is not None
                    assert cut is not None
                    assert encode_financial(cut) == pre_financial
                    queries = journal.verified_queries(writer, key)
                    assert len(queries) == 1
                    actual_query = queries[0]
                    value = PaperRiskEvent.from_bytes(actual_query.payload_json)
                    assert value.plan_origin_json is not None
                    origin = native_paper._primary_query_data(value.plan_origin_json)
                    assert (
                        origin["effects_json"] == "[]"
                    )  # This original ACKED read creates no new debt.
                    assert value.order_json is not None
                    order = TypeAdapter(OrderRecord).validate_json(value.order_json, strict=True)
                    assert order.state is OrderState.ACKED
                    expected = expected_completions(queries)
                    added: list[OutboxEvent] = []
                    for raw in writer.query(
                        "SELECT event_id FROM event_outbox WHERE seq>? ORDER BY seq", (pre_tail,)
                    ):
                        assert type(raw[0]) is str
                        added.append(journal._event(writer, raw[0]))
                    assert len(added) == 1 + len(expected)
                    assert added[0] == actual_query.event
                    observed: dict[str, PaperPrimaryEffectCompletionV2] = {}
                    for row in added[1:]:
                        assert row.kind == PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND
                        completion = PaperPrimaryEffectCompletionV2.from_bytes(
                            canonical_bytes(row.payload)
                        )
                        assert completion.publication_id not in observed
                        observed[completion.publication_id] = completion
                    assert observed == expected
                    return frozenset(expected)

            def expected_completions(
                queries: tuple[VerifiedPrimaryQuery, ...],
            ) -> dict[str, PaperPrimaryEffectCompletionV2]:
                # Expected IDs come from BEFORE the write, with original own-H1 STEP/Q math.
                # No completion count, completed-index verdict or after-pending set feeds it.
                supported = {
                    EffectKind.RELEASE_RESERVATION,
                    EffectKind.RELEASE_UNFILLED,
                    EffectKind.KEEP_RESERVATION,
                    EffectKind.VERIFY_ORDER,
                    EffectKind.FREEZE_ENTRY,
                }
                expected: dict[str, PaperPrimaryEffectCompletionV2] = {}
                for debt, event in pre_rows:
                    if debt.dispatch_key != key or any(
                        effect.kind not in supported for effect in debt.effects
                    ):
                        continue
                    try:
                        value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
                        completion = derive_primary_effect_completion_v2(
                            event.event_id,
                            event.audit_sequence,
                            value,
                            debt=event,
                            queries=queries,
                            protection=None,
                        )
                    except PaperPrimaryEffectRefusedError:
                        continue  # Unsupported own H1 facts retain the WHOLE original debt.
                    expected[debt.publication_id] = completion
                assert (
                    expected
                )  # Genuine eligible predebt must not silently become an empty oracle.
                return expected

            pre_rows, pre_financial, pre_tail = await case.paper.owner.run(read_pre_query)
            before = await physical_census(query.case)
            failure = _AbortActualQueryError(phase)
            expected = (
                source_module.NativePaperPrimaryNotSentError
                if phase == "in_body"
                else source_module.NativePaperPrimaryCommittedThenRefusedError
            )
            with (
                _original_line_cause(phase, failure) as observed,
                pytest.raises(expected) as refused,
            ):
                await query.receiver.verify(query.key)
            assert observed
            assert refused.value.original is failure
            disposition = refused.value.disposition
            assert disposition is not None
            if phase == "in_body":
                assert disposition.markers == ("ENTERED", "ROLLED_BACK")
                assert disposition.body_error is failure
                assert await physical_census(query.case) == before
            else:
                assert disposition.markers == ("ENTERED", "BODY_DONE", "COMMITTED", "RECEIPT")
                assert disposition.body_error is None
                after = await physical_census(query.case)
                assert after[2:] == before[2:]
                completed = await case.paper.owner.run(check_committed_effects)
                assert after[1][: len(before[1])] == before[1]
                assert len(after[1]) == len(before[1]) + 1 + len(completed)
            assert query.case.runtime._primary_physical_reaped()
            assert not query.case.owner._works
            assert query.case.runtime._failure is failure
            query.case.close_error = failure

    asyncio.run(scenario())


@contextmanager
def _count_reads_and_full_replays() -> Iterator[tuple[list[bool], list[bool]]]:
    read, replay = PaperVenue.order_by_client_id, AuditLog.verify
    before = tuple(sys.monitoring.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(before) if owner is None)
    reads: list[bool] = []
    budgets: list[bool] = []

    def started(code: CodeType, _offset: int) -> None:
        if code is read.__code__:
            reads.append(True)
        else:
            assert code is replay.__code__
            audit = sys._getframe(1).f_locals["self"]
            budgets.append(audit.handle._read_budget_token is not None)

    sys.monitoring.use_tool_id(tool, "genuine-query-read-and-fallback")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        for method in (read, replay):
            sys.monitoring.set_local_events(tool, method.__code__, sys.monitoring.events.PY_START)
        yield reads, budgets
    finally:
        for method in (read, replay):
            sys.monitoring.set_local_events(tool, method.__code__, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == before


def test_genuine_engine_boot_mutation_refuses_before_read_or_full(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)

    async def scenario() -> None:
        async with _genuine_query(initial_inputs, monkeypatch) as query:
            before = await physical_census(query.case)
            boot = query.engine._boot_id
            query.engine._boot_id = (
                "ffffffff-ffff-ffff-ffff-ffffffffffff"
                if boot != "ffffffff-ffff-ffff-ffff-ffffffffffff"
                else "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"
            )
            try:
                with (
                    _count_reads_and_full_replays() as (reads, _budgets),
                    pytest.raises(InvalidCommit, match="PAPER_RECORDS_ENGINE_BINDING_CHANGED"),
                ):
                    await query.receiver.verify(query.key)
            finally:
                query.engine._boot_id = boot
            assert reads == []
            assert await physical_census(query.case) == before

    asyncio.run(scenario())


def _wait_for_original_deadline(clock: Clock, deadline_ns: int) -> None:
    while (remaining := deadline_ns - clock.monotonic_ns()) > 0:
        Event().wait(min(remaining / 1_000_000_000, 0.05))


def test_genuine_open_budget_cut_stops_reads_with_unfresh_held_terminal(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)

    async def scenario() -> None:
        async with _genuine_query(initial_inputs, monkeypatch, open_stage=False) as query:
            before = await physical_census(query.case)
            code = PaperRepository._primary_read_check.__code__
            inventory = tuple(sys.monitoring.get_tool(index) for index in range(6))
            tool = next(index for index, owner in enumerate(inventory) if owner is None)
            observed: list[bool] = []

            def returned(actual: CodeType, _offset: int, _value: object) -> None:
                assert actual is code
                if not observed:
                    observed.append(True)
                    _wait_for_original_deadline(query.case.paper.owner.clock, query.deadline_ns)

            sys.monitoring.use_tool_id(tool, "genuine-query-owned-open-budget-cut")
            try:
                sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
                sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_RETURN)
                with _count_reads_and_full_replays() as (reads, _budgets):
                    keys = await query.receiver.open(deadline_ns=query.deadline_ns)
            finally:
                sys.monitoring.set_local_events(tool, code, 0)
                sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
                sys.monitoring.free_tool_id(tool)
                assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == inventory
            assert observed == [True]
            assert keys == ()
            assert reads == []
            assert await physical_census(query.case) == before
            terminal = await query.receiver.finish()
            assert terminal.state == "HELD"
            assert not terminal.census_fresh
            assert not query.case.owner._works

    asyncio.run(scenario())


def test_genuine_expired_horizon_issues_no_read_or_native_work(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)

    async def scenario() -> None:
        async with _genuine_query(initial_inputs, monkeypatch) as query:
            before = await physical_census(query.case)
            clock = query.case.paper.owner.clock
            await asyncio.sleep(max(0, (query.deadline_ns - clock.monotonic_ns()) / 1_000_000_000))
            with _count_reads_and_full_replays() as (reads, _budgets):
                await query.receiver.verify(query.key)
            assert reads == []
            assert not query.case.owner._works
            assert await physical_census(query.case) == before
            terminal = await query.receiver.finish()
            assert terminal.state == "HELD"
            assert not terminal.census_fresh
            assert (query.key, "HORIZON_NOT_SENT") in terminal.reasons

    asyncio.run(scenario())


def test_genuine_finish_delivery_after_horizon_never_claims_fresh_census(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)

    async def scenario() -> None:
        async with _genuine_query(initial_inputs, monkeypatch) as query:
            code = cast("FunctionType", PaperRepository._native_primary_stage_debts).__code__
            before = tuple(sys.monitoring.get_tool(index) for index in range(6))
            tool = next(index for index, owner in enumerate(before) if owner is None)
            observed: list[bool] = []
            loop = asyncio.get_running_loop()

            def returned(actual: CodeType, _offset: int, _value: object) -> None:
                assert actual is code
                observed.append(True)
                loop.call_soon_threadsafe(
                    _wait_for_original_deadline, query.case.paper.owner.clock, query.deadline_ns
                )

            sys.monitoring.use_tool_id(tool, "genuine-query-late-finish-delivery")
            try:
                sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
                sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_RETURN)
                terminal = await query.receiver.finish()
            finally:
                sys.monitoring.set_local_events(tool, code, 0)
                sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
                sys.monitoring.free_tool_id(tool)
                assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == before
            assert observed == [True]
            assert terminal.state == "HELD"
            assert not terminal.census_fresh

    asyncio.run(scenario())


def test_hostile_trust_cache_invalidation_requires_actual_budgeted_full_replay(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)

    async def scenario() -> None:
        async with _genuine_query(initial_inputs, monkeypatch) as query:
            with (
                _count_reads_and_full_replays() as (reads, budgets),
                _original_line_cause(
                    "trust_fallback", _AbortActualQueryError("unused")
                ) as observed,
            ):
                await query.receiver.verify(query.key)
            assert observed == [("ENTERED", "BODY_DONE", "COMMITTED")]
            assert reads == [True]
            assert budgets
            assert all(budgets)
            assert not query.case.owner._works
            terminal = await query.receiver.finish()
            assert terminal.census_fresh
            assert terminal.reasons == ()
            assert terminal.remaining == ()
            assert terminal.state == "READY"

    asyncio.run(scenario())


def test_genuine_final_census_preserves_unknown_reservation_math_and_actual_debts(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)

    async def scenario() -> None:
        async with _genuine_query(initial_inputs, monkeypatch, defer_zero_fill_ack=True) as query:
            case = query.case
            before = await physical_census(case)
            machine = case.owner.machine_snapshot()
            root = case.owner._capture_root()
            ledger = root.books[RiskBook.PAPER].ledger
            record = DispatchRecord.from_body(
                loads_strict(dict(machine.dispatches)[query.key].encode("ascii"))
            )
            order = TypeAdapter(OrderRecord).validate_json(
                dict(machine.orders)[query.key], strict=True
            )
            item = native_paper._primary_reservation(ledger, record, order)
            assert isinstance(item, ReservationItem)
            assert item.binding is not None
            # Exercise UNKNOWN financial math without publishing a fabricated Root.
            unknown = mark_unknown(
                ledger,
                item.spec.original.reservation_id,
                ReservationEvent(
                    ReservationEventKind.UNKNOWN,
                    "d" * 64,
                    item.binding,
                    None,
                    "e" * 64,
                ),
            )
            assert not unknown.faults
            unknown_item = native_paper._primary_reservation(unknown.ledger, record, order)
            assert isinstance(unknown_item, ReservationItem)
            assert unknown_item.phase is ReservationPhase.UNKNOWN
            assert unknown_item.spec.original == item.spec.original
            assert unknown_item.binding == item.binding
            debts, unknown_keys = await case.paper.owner.run(
                lambda writer: case.paper._native_primary_stage_debts(
                    writer, deadline_ns=query.deadline_ns
                )
            )
            assert debts
            assert unknown_keys == ()
            current = case.owner._capture_root()
            assert current.head == root.head
            assert current.books == root.books
            assert current.receipts == root.receipts
            assert current.contexts == root.contexts
            assert current.records == root.records
            assert current.books[RiskBook.PAPER].ledger == ledger
            assert await physical_census(case) == before
            assert (await query.receiver.finish()).state == "HELD"

    asyncio.run(scenario())


@contextmanager
def _query_lifetime_controls(query: _GenuineQuery) -> Iterator[list[object]]:
    method = PaperRepository._publish_native_primary_query
    repository = query.case.owner
    before = tuple(sys.monitoring.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(before) if owner is None)
    observed: list[object] = []

    def started(code: CodeType, _offset: int) -> None:
        assert code is method.__code__
        frame = sys._getframe(1)
        assert frame.f_locals["self"] is query.case.paper
        work, captured = frame.f_locals["work"], frame.f_locals["captured"]
        assert isinstance(work, native_paper.NativePaperWork)
        assert isinstance(captured, native_paper.native_paper_query_input_type())
        handle = captured.lease
        cell = repository._query_dispositions[handle]
        assert cell.captured is captured
        assert cell.work is work
        assert work in repository._works
        assert not observed
        observed.append(handle)
        with pytest.raises(InvalidCommit, match="PAPER_PRIMARY_QUERY_PHYSICAL_REAP_REQUIRED"):
            repository.release_primary_query_disposition(handle)
        assert repository._query_dispositions[handle] is cell
        assert work in repository._works
        disposition = repository.primary_query_disposition(handle)
        assert disposition is not None
        assert disposition.markers == ()
        assert disposition.work_created
        assert native_paper.native_paper_query_disposition_writer(work, captured) is cell

    sys.monitoring.use_tool_id(tool, "query-physical-debt-lifetime")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.set_local_events(tool, method.__code__, sys.monitoring.events.PY_START)
        yield observed
    finally:
        sys.monitoring.set_local_events(tool, method.__code__, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == before
        assert PaperRepository._publish_native_primary_query is method


def test_genuine_query_private_registry_keeps_debt_until_original_physical_reap(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)

    async def scenario() -> None:
        async with _genuine_query(initial_inputs, monkeypatch) as query:
            registry = query.case.owner._query_dispositions
            with _query_lifetime_controls(query) as observed:
                await query.receiver.verify(query.key)
            assert len(observed) == 1
            assert not query.case.owner._works
            # This successful work is consumed; the reusable Runtime itself remains live.
            assert not query.case.runtime._job.pending
            assert not query.case.runtime._job.uncollected
            assert not query.case.runtime._closed
            terminal = await query.receiver.finish()
            assert terminal.census_fresh
            assert terminal.reasons == ()
            assert terminal.remaining == ()
            assert terminal.state == "READY"
            assert observed[0] not in registry

    asyncio.run(scenario())


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert RiskBook.PAPER.value == "PAPER"


@pytest.fixture
def delivery_inputs(initial_inputs: InitialInputs) -> InitialInputs:
    # Original audited gate inputs are prepared OFF LOOP; the protection cap stays unchanged.
    return system_cases._functional_system_source_error_inputs(initial_inputs)


@dataclass
class _DeliveryGate:
    entered: asyncio.Event = field(default_factory=asyncio.Event)
    release: asyncio.Event = field(default_factory=asyncio.Event)
    joining: asyncio.Event = field(default_factory=asyncio.Event)
    life: source_module._PrimaryLifecycle | None = None
    loan: source_module._PrimaryReadLoan | None = None
    arguments: tuple[source_module._PrimaryCompletion, DispatchKey, str] | None = None

    async def hold(
        self,
        life: source_module._PrimaryLifecycle,
        loan: source_module._PrimaryReadLoan | None = None,
    ) -> None:
        self.life, self.loan = life, loan
        self.entered.set()
        await self.release.wait()


@contextmanager
def _hold_delivery(
    actual: system_cases._ActualSettingChain, monkeypatch: pytest.MonkeyPatch, point: str
) -> Iterator[_DeliveryGate]:
    source = actual.original.active.case.financial
    _origin, binding = source_module._economic_bound(source)
    startup, s9 = binding.primary, binding.s9_started
    gate = _DeliveryGate()
    factory, bridge = (
        source._primary_delivery_query_stage,
        source._verify_protected_primary_delivery,
    )
    opener, join = source._open_primary_stage_owned, source._join_primary_query_lifecycle
    read = defining_reads.ProtectionReads.order_by_client_id

    def opened(
        completed: source_module._PrimaryCompletion,
    ) -> tuple[source_module._PrimaryLifecycle, source_module._RuntimeBinding]:
        life, actual_binding = factory(completed)
        assert actual_binding.primary is startup
        assert actual_binding.s9_started is s9
        with pytest.raises(
            source_module.NativePaperFinancialUnavailableError,
            match=r"^PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED$",
        ):
            source._primary_admit_s9()
        assert actual_binding.s9_started is s9
        return life, actual_binding

    async def observed(
        completed: source_module._PrimaryCompletion, key: DispatchKey, publication: str
    ) -> None:
        gate.arguments = completed, key, publication
        await bridge(completed, key, publication)

    async def held_open(
        life: source_module._PrimaryLifecycle, ready: asyncio.Event
    ) -> source_module._EconomicOutcome:
        if point == "opener" and binding.delivery_primary is life:
            await gate.hold(life)
        return await opener(life, ready)

    async def held_read(
        reads: defining_reads.ProtectionReads,
        key: InstrumentKey,
        client_id: str,
        *,
        deadline_ns: int,
    ) -> VenueResult[VenueOrder]:
        scope = reads._binding
        if (
            point == "read"
            and isinstance(scope, defining_reads._ReceiverQuery)
            and scope.source is source
        ):
            loan, held = source._require_primary_read_loan(scope.loan)
            if binding.delivery_primary is held.lifecycle:
                await gate.hold(held.lifecycle, loan)
        return await read(reads, key, client_id, deadline_ns=deadline_ns)

    async def joined(life: source_module._PrimaryLifecycle) -> None:
        if life is gate.life:
            gate.joining.set()
        await join(life)

    with monkeypatch.context() as patch:
        patch.setattr(source, "_primary_delivery_query_stage", opened)
        patch.setattr(source, "_verify_protected_primary_delivery", observed)
        patch.setattr(source, "_open_primary_stage_owned", held_open)
        patch.setattr(source, "_join_primary_query_lifecycle", joined)
        patch.setattr(defining_reads.ProtectionReads, "order_by_client_id", held_read)
        try:
            yield gate
        finally:
            gate.release.set()


@dataclass
class _RunningDelivery:
    actual: system_cases._ActualSettingChain
    gate: _DeliveryGate
    task: asyncio.Task[PaperSaved]
    binding: source_module._RuntimeBinding
    startup: source_module._PrimaryLifecycle | None
    s9: source_module.PaperPrimaryStageTerminal | None
    cursor: tuple[int, int] | None
    scope: VenueScope

    async def finish(self) -> PaperSaved | BaseException:
        self.gate.release.set()
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            result = await asyncio.gather(asyncio.shield(self.task), return_exceptions=True)
        return result[0]


async def _delivery_cursor(
    actual: system_cases._ActualSettingChain, scope: VenueScope
) -> tuple[int, int] | None:
    case = actual.original.active.case
    return await case.paper.owner.run(lambda _writer: case.paper.cursor(scope))


async def _delivery_debts(
    actual: system_cases._ActualSettingChain,
) -> tuple[native_paper.PaperPrimaryEffectDebt, ...]:
    case = actual.original.active.case
    deadline = case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000

    def read(
        writer: connection.WriterConnection,
    ) -> tuple[native_paper.PaperPrimaryEffectDebt, ...]:
        journal, current = case.paper._risk, case.paper._risk_publication
        assert journal is not None
        assert current is not None
        with writer.read_budget(case.paper._primary_read_check(writer, deadline)):
            return journal.primary_effects_pending(writer, current)

    return await case.paper.owner.run(read)


@asynccontextmanager
async def _running_delivery(
    inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    peer: market_peer._CrossingPeer,
    point: str,
) -> AsyncIterator[_RunningDelivery]:
    async with market_cases._actual_primary(inputs, monkeypatch, observe_cost=False) as actual:
        case = actual.original.active.case
        await market_peer._cross_for_next_market(actual, peer)
        case.runtime.require_native_protection()
        _origin, binding = source_module._economic_bound(case.financial)
        scope = actual.original.plans._owned().venue.scope
        startup, s9, cursor = (
            binding.primary,
            binding.s9_started,
            await _delivery_cursor(actual, scope),
        )
        with _hold_delivery(actual, monkeypatch, point) as gate:
            task = asyncio.create_task(
                case.financial.refresh_market(
                    case.runtime, deadline_ns=market_cases._deadline(actual)
                )
            )
            running = _RunningDelivery(actual, gate, task, binding, startup, s9, cursor, scope)
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await gate.entered.wait()
                yield running
            finally:
                await running.finish()


def _assert_delivery_reaped(life: source_module._PrimaryLifecycle) -> None:
    assert not life.tasks
    assert all(key.loan is None and key.capture is None for key in life.keys.values())
    assert all(not key.resources_started or key.resources_closed for key in life.keys.values())


async def _delivery_ready_case(
    inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, peer: market_peer._CrossingPeer
) -> None:
    async with _running_delivery(inputs, monkeypatch, peer, "opener") as run:
        life = run.gate.life
        assert life is not None
        assert run.binding.delivery_primary is life
        assert not life.revoked
        result = await run.finish()
        assert not isinstance(result, BaseException), result
        assert life.state == "READY"
        _assert_delivery_reaped(life)
        _origin, binding = source_module._economic_bound(run.actual.original.active.case.financial)
        assert binding.delivery_primary is None
        assert binding.primary is run.startup
        assert binding.s9_started is run.s9


def test_active_delivery_ready_retires_without_supplying_startup_or_s9(
    delivery_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    asyncio.run(_delivery_ready_case(delivery_inputs, monkeypatch, crossing_peer))


async def _delivery_busy_case(
    inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, peer: market_peer._CrossingPeer
) -> None:
    async with _running_delivery(inputs, monkeypatch, peer, "read") as run:
        source = run.actual.original.active.case.financial
        life, loan, args = run.gate.life, run.gate.loan, run.gate.arguments
        assert life is not None
        assert loan is not None
        assert args is not None
        receiver = source_module.NativePaperPrimaryReceiver(run.actual.original.active.case.runtime)
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            with pytest.raises(
                source_module.NativePaperFinancialUnavailableError,
                match=r"^PAPER_PRIMARY_STAGE_ORIGINAL_OPEN_REQUIRED$",
            ):
                await receiver.open(deadline_ns=market_cases._deadline(run.actual))
            with pytest.raises(
                source_module.NativePaperFinancialUnavailableError,
                match=r"^PAPER_PRIMARY_RETAINED_DELIVERY_TASK_REQUIRED$",
            ):
                await source._verify_protected_primary_delivery(*args)
        assert not life.revoked
        assert not run.gate.joining.is_set()
        assert not run.task.done()
        assert any(key.loan is loan for key in life.keys.values())
        assert run.binding.delivery_primary is life
        assert run.binding.primary is run.startup
        assert run.binding.s9_started is run.s9
        result = await run.finish()
        assert not isinstance(result, BaseException), result
        _assert_delivery_reaped(life)


def test_busy_delivery_admission_preserves_the_other_actual_read_loan(
    delivery_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    asyncio.run(_delivery_busy_case(delivery_inputs, monkeypatch, crossing_peer))


async def _delivery_cancel_case(
    inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, peer: market_peer._CrossingPeer
) -> None:
    async with _running_delivery(inputs, monkeypatch, peer, "opener") as run:
        life = run.gate.life
        assert life is not None
        life.caller.cancel()
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await run.gate.joining.wait()
        assert not life.caller.done()
        assert not run.task.done()
        assert run.binding.delivery_primary is life
        result = await run.finish()
        assert isinstance(result, asyncio.CancelledError)
        assert life.state == "FAULTED"
        assert life.revoked
        _assert_delivery_reaped(life)
        assert run.binding.delivery_primary is life
        assert await _delivery_cursor(run.actual, run.scope) == run.cursor
        debts = await _delivery_debts(run.actual)
        assert any(
            effect.kind is EffectKind.PROTECT_FILL for debt in debts for effect in debt.effects
        )


def test_cancelled_delivery_caller_joins_its_real_opener_and_keeps_debt(
    delivery_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    asyncio.run(_delivery_cancel_case(delivery_inputs, monkeypatch, crossing_peer))


async def _delivery_close_case(
    inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, peer: market_peer._CrossingPeer
) -> None:
    async with _running_delivery(inputs, monkeypatch, peer, "read") as run:
        source = run.actual.original.active.case.financial
        life, loan = run.gate.life, run.gate.loan
        assert life is not None
        assert loan is not None
        source.close()
        quiesce = asyncio.create_task(source.quiesce_economic())
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await run.gate.joining.wait()
            assert not quiesce.done()
            assert not run.task.done()
            assert any(key.loan is loan for key in life.keys.values())
            assert life.revoked
            result = await run.finish()
            assert isinstance(result, source_module.NativePaperFinancialUnavailableError), result
            assert result.args == ("PAPER_FINANCIAL_SOURCE_CLOSED",)
        finally:
            run.gate.release.set()
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await asyncio.shield(quiesce)
        assert life.state == "FAULTED"
        _assert_delivery_reaped(life)
        assert run.binding.delivery_primary is life
        assert await _delivery_cursor(run.actual, run.scope) == run.cursor
        debts = await _delivery_debts(run.actual)
        assert any(
            effect.kind is EffectKind.PROTECT_FILL for debt in debts for effect in debt.effects
        )


def test_source_close_joins_the_real_delivery_read_loan_without_clearing_debt(
    delivery_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    asyncio.run(_delivery_close_case(delivery_inputs, monkeypatch, crossing_peer))
