"""Causal original QUERY lifetime controls, runtime pending Linux qualification.

The loopback exchange peer supplies synthetic market DATA. P4, records/engine,
Source, kernel boot, NativeWork, Writer transaction, markers and debt are the
original producers. Observation changes no original callable or registry.
"""

from __future__ import annotations

import ast
import asyncio
import copy
import inspect
import subprocess
import sys
import textwrap
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from types import CellType, CodeType
from typing import TYPE_CHECKING, cast

import pytest
from pydantic import TypeAdapter

from tests.unit.service import test_native_paper_primary_observed as primary_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.adapters.paper.venue import PaperVenue
from trader.execution.engine import ExecStatus
from trader.risk import native_paper
from trader.risk.memory_store import InvalidCommit
from trader.store.audit_db import AuditLog
from trader.store.repos import paper as paper_module
from trader.store.repos.base import RepositoryError
from trader.store.repos.paper import PaperRepository
from trader.sys.service import paper_financial_source as source_module
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import (
    ReservationEvent,
    ReservationEventKind,
    ReservationItem,
    mark_unknown,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from types import FunctionType, ModuleType

    from tests.unit.service.test_native_paper_initial_state import InitialCase, InitialInputs
    from trader.execution.engine import ExecEngine
    from trader_domain.clock import Clock

initial_inputs = system_cases.initial_inputs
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
) -> AsyncIterator[_GenuineQuery]:
    async with (
        read_cases._active_case(initial_inputs, monkeypatch) as active,
        system_cases._actual_setting_chain(active, initial_inputs, observe_cost=False) as actual,
    ):
        deadline = await primary_cases._prepare_original_primary_for_source_error(actual)
        report = await actual.engine.submit(actual.original.intent, deadline_ns=deadline)
        assert report.status is ExecStatus.RECORDED, (report.status, report.code)
        assert report.order_state is OrderState.ACKED
        key = DispatchKey(actual.original.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        receiver = source_module.NativePaperPrimaryReceiver(active.case.runtime)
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
        async with _genuine_query(initial_inputs, monkeypatch) as query:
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
            assert terminal.state == "HELD"

    asyncio.run(scenario())


def test_genuine_final_census_refuses_donated_reservation_roles_and_original_unknown_math(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _genuine_query(initial_inputs, monkeypatch) as query:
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
            assert type(item) is ReservationItem
            assert item.binding is not None
            cloned = copy.copy(item)
            assert cloned == item
            assert cloned is not item
            # Pure MODEL UNKNOWN data is never assigned to the native ROOT or SQL.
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
            assert paper_module._primary_unknown_reservation(unknown.ledger, record, order)
            leased = source_module._economic_store_method(case.paper, "_native_primary_stage_debts")
            for donated_role in (
                "supplier",
                "item_class",
                "phase_class",
                "globals",
                "type",
                "vars",
                "any",
                "dict",
                "zip",
                "list",
                "sys",
                "RepositoryError",
                "FunctionType",
                "tuple",
                "guard",
                "closed_supplier",
                "native_tuple",
                "native_len",
                "native_InvalidCommit",
                "native_Fraction",
                "native_RiskBook",
                "native__primary_reservation",
            ):
                calls: list[bool] = []

                def donated(
                    *_args: object, _calls: list[bool] = calls, **_kwargs: object
                ) -> object:
                    _calls.append(True)
                    return item

                target: ModuleType
                if donated_role.startswith("native_"):
                    target, name = native_paper, donated_role.removeprefix("native_")
                else:
                    target = paper_module
                    name = {
                        "supplier": "_primary_reservation",
                        "item_class": "ReservationItem",
                        "phase_class": "ReservationPhase",
                        "guard": "_primary_reservation_originals",
                        "closed_supplier": "_primary_unknown_reservation",
                    }.get(donated_role, donated_role)
                with monkeypatch.context() as changed:
                    changed.setattr(target, name, donated, raising=False)
                    with pytest.raises(
                        RepositoryError,
                        match="PAPER_PRIMARY_QUERY_ORIGINAL_RESERVATION_SUPPLIER_REQUIRED",
                    ):
                        await case.paper.owner.run(
                            lambda writer: leased(case.paper, writer, deadline_ns=query.deadline_ns)
                        )
                assert calls == [], donated_role
                assert paper_module._primary_unknown_reservation(unknown.ledger, record, order)
            debts, unknown_keys = await case.paper.owner.run(
                lambda writer: case.paper._native_primary_stage_debts(
                    writer, deadline_ns=query.deadline_ns
                )
            )
            assert debts
            assert unknown_keys == ()
            assert case.owner._capture_root() is root
            assert root.books[RiskBook.PAPER].ledger is ledger
            assert await physical_census(case) == before
            assert (await query.receiver.finish()).state == "HELD"

    asyncio.run(scenario())


def test_query_cold_import_preserves_original_runtime_metadata_and_rejects_boot_role_donation() -> (
    None
):
    """A fresh Linux process exercises defining EOFs, no Runtime is fabricated."""
    source_root = Path(inspect.getfile(PaperRepository)).parents[3]
    code = """
import sys
sys.path.insert(0, sys.argv[1])
from trader.risk import native_paper as native
from trader.risk.memory_store import InvalidCommit
from trader.sys.service import paper_runtime as runtime
from trader.sys.service.paper_primary_effects import NativePaperPrimaryReceiver
from trader.sys.service import paper_financial_source as source
metadata = runtime._NATIVE_PAPER_PREPARATION_METADATA
metadata.check()
assert NativePaperPrimaryReceiver is source.NativePaperPrimaryReceiver
assert metadata.query_boot is runtime._NATIVE_QUERY_BOOT_ROLES
assert metadata.system_worker is not None
assert native._operating_runtime_operations()[0] is type(metadata)
getter = runtime._REQUIRE_NATIVE_QUERY_BOOT
defaults = getter.__defaults__
getter.__defaults__ = (object(),)
try:
    try:
        metadata.check()
    except InvalidCommit:
        pass
    else:
        raise AssertionError('copied/donated boot role defaults were trusted')
finally:
    getter.__defaults__ = defaults
metadata.check()
assert native._operating_runtime_operations()[0] is type(metadata)
print('COLD_QUERY_METADATA_OK')
"""
    completed = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(source_root)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "COLD_QUERY_METADATA_OK"


def _query_registry_cells() -> tuple[CellType, ...]:
    methods = (
        native_paper.NativePaperRiskRepository.commit_primary_query_async,
        native_paper.NativePaperRiskRepository.release_primary_query_disposition,
        native_paper._query_disposition_cell,
    )
    cells = tuple(
        cell
        for method in methods
        for name, cell in zip(method.__code__.co_freevars, method.__closure__ or (), strict=True)
        if name == "dispositions"
    )
    assert len(cells) == len(methods)
    assert len({id(cell) for cell in cells}) == len(methods)
    registry = cells[0].cell_contents
    assert type(registry) is dict
    assert all(cell.cell_contents is registry for cell in cells)
    assert not hasattr(native_paper, "_QUERY_DISPOSITIONS")
    assert not hasattr(native_paper, "_QUERY_DISPOSITION_REGISTRY_ORIGINAL")
    assert all(
        not hasattr(native_paper, name)
        for name in (
            "_make_native_query_commit",
            "_make_native_query_release",
            "_make_native_query_cell",
            "_complete_native_query_dispositions",
        )
    )
    return cells


def _refuse_copied_query_registry(
    query: _GenuineQuery,
    work: native_paper.NativePaperWork,
    captured: native_paper._NativePaperQueryInput,
    cells: tuple[CellType, ...],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = cells[0].cell_contents
    calls: list[bool] = []

    def donated_check(*_args: object, **_kwargs: object) -> None:
        calls.append(True)

    for cell in cells:
        with monkeypatch.context() as changed:
            changed.setitem(object.__getattribute__(work, "__dict__"), "check", donated_check)
            cell.cell_contents = dict(registry)
            try:
                with pytest.raises(
                    InvalidCommit,
                    match="PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_OPERATION_REQUIRED",
                ):
                    query.case.owner.primary_query_disposition(captured.lease)
                with pytest.raises(
                    RepositoryError,
                    match="PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_OPERATION_REQUIRED",
                ):
                    paper_module._native_query_disposition_writer(work, captured)
            finally:
                cell.cell_contents = registry
        assert calls == []
        assert "check" not in object.__getattribute__(work, "__dict__")
        assert (
            paper_module._native_query_disposition_writer(work, captured)
            is registry[captured.lease]
        )


@contextmanager
def _original_query_registry_controls(
    query: _GenuineQuery, monkeypatch: pytest.MonkeyPatch
) -> Iterator[list[object]]:
    method = PaperRepository._publish_native_primary_query
    cells = _query_registry_cells()
    registry = cells[0].cell_contents
    before = tuple(sys.monitoring.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(before) if owner is None)
    observed: list[object] = []

    def started(code: CodeType, _offset: int) -> None:
        assert code is method.__code__
        frame = sys._getframe(1)
        assert frame.f_locals["self"] is query.case.paper
        work, captured = frame.f_locals["work"], frame.f_locals["captured"]
        assert type(work) is native_paper.NativePaperWork
        assert type(captured) is native_paper.native_paper_query_input_type()
        handle = captured.lease
        cell = registry[handle]
        assert cell.work is work
        assert work in query.case.owner._works
        assert not observed
        observed.append(handle)
        with pytest.raises(InvalidCommit, match="PAPER_PRIMARY_QUERY_PHYSICAL_REAP_REQUIRED"):
            query.case.owner.release_primary_query_disposition(handle)
        assert registry[handle] is cell
        assert work in query.case.owner._works
        _refuse_copied_query_registry(query, work, captured, cells, monkeypatch)
        for legacy in ("_QUERY_DISPOSITIONS", "_QUERY_DISPOSITION_REGISTRY_ORIGINAL"):
            with monkeypatch.context() as changed:
                changed.setattr(native_paper, legacy, {}, raising=False)
                disposition = query.case.owner.primary_query_disposition(handle)
                assert disposition is not None
                assert disposition.markers == ()
                assert disposition.work_created
                assert registry[handle] is cell
        assert all(item.cell_contents is registry for item in cells)

    sys.monitoring.use_tool_id(tool, "genuine-private-query-registry")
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
    async def scenario() -> None:
        async with _genuine_query(initial_inputs, monkeypatch) as query:
            registry = _query_registry_cells()[0].cell_contents
            with _original_query_registry_controls(query, monkeypatch) as observed:
                await query.receiver.verify(query.key)
            assert len(observed) == 1
            assert not query.case.owner._works
            assert query.case.runtime._primary_physical_reaped()
            assert (await query.receiver.finish()).state == "HELD"
            assert observed[0] not in registry

    asyncio.run(scenario())



@pytest.mark.parametrize(
    "mutation", ["canonical_cell", "declare_cell", "canonical_code", "declare_code"]
)
def test_flat_source_declaration_private_cells_reject_donation_before_original_use(
    mutation: str,
) -> None:
    """Actual cold defining modules retain one original module-only declaration list."""
    source_root = Path(inspect.getfile(PaperRepository)).parents[3]
    code = """
import sys
from types import FunctionType
sys.path.insert(0, sys.argv[1])
from trader.risk import native_paper as native
from trader.risk.memory_store import InvalidCommit
from trader.store.repos import paper
from trader.store.repos.base import RepositoryError
from trader.sys.service import paper_financial_source as source
issuer = paper._NATIVE_PAPER_ISSUER
canonical = paper._NATIVE_FLAT_PORTS_CANONICAL
declare = paper._DECLARE_NATIVE_FLAT_SOURCE
ports = source._NATIVE_FLAT_SOURCE_PORTS
assert type(canonical) is FunctionType and type(declare) is FunctionType
assert len(ports) == 5
assert not hasattr(paper, '_NATIVE_FLAT_PORTS_ISSUED')
for name in ('_make_native_flat_ports_canonical', '_make_native_flat_declaration_factory',
             '_complete_native_flat_source_declaration'):
    assert not hasattr(paper, name)
def issued_cell(operation):
    cells = [cell for name, cell in zip(operation.__code__.co_freevars,
             operation.__closure__ or (), strict=True) if name == 'issued']
    assert len(cells) == 1
    return cells[0]
canonical_cell, declaration_cell = issued_cell(canonical), issued_cell(declare)
issued = canonical_cell.cell_contents
assert type(issued) is list and declaration_cell.cell_contents is issued
assert canonical_cell is not declaration_cell
assert any(row[0] is ports for row in issued)
paper._COLD_FLAT_DONOR_HITS = []
issuer.canonical(current=False)
canonical(ports)
def donors(first, second):
    def one(*args, **kwargs):
        _ = first
        _COLD_FLAT_DONOR_HITS.append('one')
    def two(*args, **kwargs):
        _ = first, second
        _COLD_FLAT_DONOR_HITS.append('two')
    return one, two
mutation = __SUBJECT__
operation = canonical if mutation.startswith('canonical') else declare
cell = canonical_cell if mutation.startswith('canonical') else declaration_cell
original_code = operation.__code__
if mutation.endswith('_cell'):
    cell.cell_contents = list(issued)
else:
    donor = donors(object(), object())[len(operation.__closure__ or ()) - 1]
    assert len(donor.__code__.co_freevars) == len(operation.__closure__ or ())
    operation.__code__ = donor.__code__
try:
    try:
        issuer.canonical(current=False)
        operation(*(ports,) if operation is canonical else ())
    except InvalidCommit:
        pass
    else:
        raise AssertionError('copied declaration cell or donated operation was trusted')
finally:
    operation.__code__ = original_code
    cell.cell_contents = issued
assert paper._COLD_FLAT_DONOR_HITS == []
issuer.canonical(current=False)
canonical(ports)
copied = tuple.__new__(type(ports), tuple(ports))
assert copied == ports and copied is not ports
witness = next(row for row in issued if row[0] is ports)
paper._NATIVE_FLAT_PORTS_ISSUED = [(copied, *witness[1:])]
try:
    issuer.canonical(current=False)
    canonical(ports)
    try:
        canonical(copied)
    except RepositoryError as error:
        assert str(error) == 'PAPER_NATIVE_FLAT_CANONICAL_SOURCE_REQUIRED'
    else:
        raise AssertionError('a copied ports object and legacy global minted a declaration')
finally:
    del paper._NATIVE_FLAT_PORTS_ISSUED
try:
    declare()
except RepositoryError as error:
    assert str(error) == 'PAPER_NATIVE_FLAT_SOURCE_DECLARATION_REFUSED'
else:
    raise AssertionError('the original one-use Source declaration was repeated')
assert len(issued) == 1 and issued[0][0] is ports
assert paper._COLD_FLAT_DONOR_HITS == []
del paper._COLD_FLAT_DONOR_HITS
issuer.canonical(current=False)
canonical(ports)
print('FLAT_DECLARATION_METADATA_OK')
""".replace("__SUBJECT__", repr(mutation))
    completed = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(source_root)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "FLAT_DECLARATION_METADATA_OK"
