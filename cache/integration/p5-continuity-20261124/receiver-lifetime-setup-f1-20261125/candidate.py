"""Original Receiver query scope; no seeded loan, borrowed Task or completed debt.

The genuine path qualifies one read and its physical budget only. Setup failures
remain failures; this module does not assert stage READY or full recovery.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from threading import Event as ThreadEvent
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.service import test_native_paper_primary_observed as primary_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from trader.adapters.paper.venue import PaperVenue
from trader.execution.engine import ExecStatus
from trader.risk import native_paper
from trader.risk.memory_store import InvalidCommit
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND, PaperRiskEvent
from trader.sys.service import paper_financial_source as source_module
from trader.sys.service import paper_protection_source as defining_reads
from trader.sys.service.paper_financial_source import NativePaperFinancialUnavailableError
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import EffectKind, OrderState
from trader_domain.paper_ports import encode_transition
from trader_domain.venue_models import VenueResult

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType, FrameType

    from tests.unit.service.test_native_paper_initial_state import InitialCase, InitialInputs
    from trader.risk.native_paper import NativePaperMachineSnapshot
    from trader.store.connection import WriterConnection
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource
    from trader_domain.paper_ports import PaperSaved

initial_inputs = system_cases.initial_inputs
__all__ = ["initial_inputs"]


def test_receiver_reads_refuses_a_foreign_source() -> None:
    source = cast("NativePaperFinancialSource", object())
    with pytest.raises(
        NativePaperFinancialUnavailableError,
        match=r"^PAPER_FINANCIAL_ORIGINAL_CONSTRUCTOR_REQUIRED$",
    ):
        defining_reads.receiver_reads(source, object())
    # No process-global inventory remains; the genuine receiver controls below inspect
    # the actual lifecycle map before, during and after its issued read.


@dataclass
class _ReceiverObservation:
    source: NativePaperFinancialSource
    loans: list[object] = field(default_factory=list)
    scopes: list[defining_reads._ReceiverQuery] = field(default_factory=list)
    budgets: list[bool] = field(default_factory=list)
    results: list[object] = field(default_factory=list)
    captures: list[object] = field(default_factory=list)
    dispositions: list[native_paper.PaperPrimaryQueryDisposition] = field(default_factory=list)

    def capture(self, frame: FrameType) -> None:
        captured = frame.f_locals["captured"]
        if self.captures:
            return
        assert (
            native_paper._check_native_paper_query(
                captured, caller=frame.f_locals["caller"], current=frame.f_locals["current"]
            )
            is captured
        )
        self.captures.append(captured)

    def disposition(self, frame: FrameType) -> None:
        key = frame.f_locals["key"]
        observed = key.lifecycle.repository.primary_query_disposition(key)
        assert observed is not None
        assert observed.work_created
        assert observed.body_error is None
        assert observed.markers == ("ENTERED", "BODY_DONE", "COMMITTED", "RECEIPT")
        self.dispositions.append(observed)

    def start(self, code: CodeType, frame: FrameType) -> None:
        venue = frame.f_locals["self"]
        assert code is PaperVenue.order_by_client_id.__code__
        scope = defining_reads.query_current(self.source, venue)
        assert type(scope) is defining_reads._ReceiverQuery
        loan, _key = source_module.NativePaperFinancialSource._require_primary_read_loan(
            self.source, scope.loan
        )
        assert scope.source is self.source
        assert scope.reads == 1
        assert loan.venue is venue
        assert loan.method == "order_by_client_id"
        queries = _key.lifecycle.read_queries
        assert loan.lifecycle() is _key.lifecycle
        assert scope.queries is queries
        assert queries.get(loan) is scope
        duplicate = defining_reads.receiver_reads(self.source, loan)._binding
        assert type(duplicate) is defining_reads._ReceiverQuery
        with pytest.raises(InvalidCommit, match=r"^PAPER_PRIMARY_QUERY_ONE_ACTIVE_READ_REQUIRED$"):
            defining_reads._query_enter(duplicate)
        assert queries.get(loan) is scope
        assert scope.reads == 1
        assert duplicate.reads == 0
        assert not duplicate.used
        assert duplicate.queries is None
        self.loans.append(loan)
        self.scopes.append(scope)

    def latest(self, code: CodeType, frame: FrameType) -> None:
        assert code is PaperRepository.latest.__code__
        if not self.loans:
            return
        queries = self.scopes[-1].queries
        scope = None if queries is None else queries.get(self.loans[-1])
        if scope is None:
            return
        loan, _key = source_module.NativePaperFinancialSource._require_primary_read_loan(
            self.source, scope.loan
        )
        paper = frame.f_locals["self"]
        assert type(paper) is PaperRepository
        assert paper is loan.paper()
        writer = paper.owner._writer
        assert writer is not None
        assert paper.owner.audit_connection_is_owned(writer)
        self.budgets.append(writer._read_budget_token is not None)
        assert self.budgets[-1]

    def returned(self, code: CodeType, _offset: int, value: object) -> None:
        assert code is PaperVenue.order_by_client_id.__code__
        assert len(self.loans) == 1
        loan, _key = source_module.NativePaperFinancialSource._require_primary_read_loan(
            self.source, self.loans[0]
        )
        assert defining_reads.query_current(self.source, loan.venue) is self.scopes[0]
        assert type(value) is VenueResult
        self.results.append(value)


@contextmanager
def _observe_receiver_read(source: NativePaperFinancialSource) -> Iterator[_ReceiverObservation]:
    order, latest = PaperVenue.order_by_client_id, PaperRepository.latest
    query_check = native_paper._check_native_paper_query
    verified = source_module.NativePaperFinancialSource._primary_key_current_after_verified
    before = tuple(sys.monitoring.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(before) if owner is None)
    seen = _ReceiverObservation(source)

    def started(code: CodeType, _offset: int) -> None:
        frame = sys._getframe(1)
        if code is order.__code__:
            seen.start(code, frame)
        elif code is query_check.__code__:
            seen.capture(frame)
        elif code is verified.__code__:
            seen.disposition(frame)
        else:
            assert code is latest.__code__
            seen.latest(code, frame)

    sys.monitoring.use_tool_id(tool, "genuine-receiver-query-read-scope")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, seen.returned)
        sys.monitoring.set_local_events(
            tool, order.__code__, sys.monitoring.events.PY_START | sys.monitoring.events.PY_RETURN
        )
        sys.monitoring.set_local_events(tool, latest.__code__, sys.monitoring.events.PY_START)
        sys.monitoring.set_local_events(tool, query_check.__code__, sys.monitoring.events.PY_START)
        sys.monitoring.set_local_events(tool, verified.__code__, sys.monitoring.events.PY_START)
        yield seen
    finally:
        sys.monitoring.set_local_events(tool, order.__code__, 0)
        sys.monitoring.set_local_events(tool, latest.__code__, 0)
        sys.monitoring.set_local_events(tool, query_check.__code__, 0)
        sys.monitoring.set_local_events(tool, verified.__code__, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)
        assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == before
        assert PaperVenue.order_by_client_id is order
        assert PaperRepository.latest is latest
        assert native_paper._check_native_paper_query is query_check


def test_genuine_receiver_query_uses_one_active_read_and_original_writer_budget(  # noqa: PLR0915 -- Exact leased genuine Source/FULL/accounting lifecycle.
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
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
        OrderRecord,
    )
    from trader_domain.paper_financial import encode_financial  # noqa: PLC0415 -- Exact two-function lease.

    type DebtRows = tuple[tuple[native_paper.PaperPrimaryEffectDebt, OutboxEvent], ...]

    async def scenario() -> None:  # noqa: PLR0915 -- Keep original cause/receipt/census and one real lifecycle together.
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            system_cases._actual_setting_chain(active, initial_inputs) as actual,
            system_cases._live_setting_peer(actual),
        ):
            await primary_cases._prepare_original_primary_for_source_error(actual)
            report, deadline = await primary_cases._submit_primary_after_setting_as_production(
                actual
            )
            assert report.status is ExecStatus.RECORDED, (report.status, report.code)
            assert report.order_state is OrderState.ACKED
            key = DispatchKey(actual.original.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            case = active.case
            source = active.case.financial
            machine = active.case.owner.machine_snapshot()
            record = actual.records.record(key)
            assert record is not None
            saved = await active.case.paper.owner.run(
                lambda _writer: active.case.paper.latest(record.scope)
            )
            assert saved is not None
            debts = await actual.records.pending_primary_effects(deadline_ns=deadline)
            assert any(
                effect.kind is EffectKind.VERIFY_ORDER for debt in debts for effect in debt.effects
            )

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
            assert tuple(debt for debt, _event in pre_rows) == debts
            receiver = source_module.NativePaperPrimaryReceiver(active.case.runtime)
            keys = await receiver.open(deadline_ns=deadline)
            assert key in keys
            _origin, bound = source_module._bound(source)
            life = bound.primary
            assert life is not None
            assert not life.read_queries
            with pytest.raises(InvalidCommit, match=r"^PAPER_PROTECTION_PRIMARY_RECEIVER_ACTIVE$"):
                defining_reads._require_receiver_idle(source)
            with _observe_receiver_read(source) as seen:
                await receiver.verify(key)
            assert len(seen.loans) == len(seen.results) == len(seen.scopes) == 1
            assert seen.budgets
            assert all(seen.budgets)
            assert len(seen.captures) == len(seen.dispositions) == 1
            assert not life.read_queries
            assert all(scope.queries is None for scope in seen.scopes)
            assert not active.case.owner._works
            assert not active.case.paper._native_journal_sources
            await _assert_actual_query_publication(
                active.case, key, saved, machine, actual.engine._boot_id, deadline
            )
            completed = await case.paper.owner.run(check_committed_effects)
            expected_pending = tuple(debt for debt in debts if debt.publication_id not in completed)
            assert (
                await actual.records.pending_primary_effects(deadline_ns=deadline)
                == expected_pending
            )
            terminal = await receiver.finish()
            assert terminal.state == "HELD"
            assert terminal.remaining == expected_pending
            defining_reads._require_receiver_idle(source)

    asyncio.run(scenario())


async def _assert_actual_query_publication(
    case: InitialCase,
    key: DispatchKey,
    served: PaperSaved,
    before: NativePaperMachineSnapshot,
    boot_id: str,
    deadline_ns: int,
) -> None:
    def read(writer: WriterConnection) -> None:
        with writer.read_budget(case.paper._primary_read_check(writer, deadline_ns)):
            case.paper._sync(writer, case.paper._financial_scopes)
            journal = case.paper._risk
            assert journal is not None
            queries = journal.verified_queries(writer, key)
            assert len(queries) == 1
            query = queries[0]
            assert query.dispatch_key == key
            assert query.event.sequence > served.sequence
            assert canonical_bytes(query.event.payload) == query.payload_json
            value = PaperRiskEvent.from_bytes(query.payload_json)
            assert value.plan_origin_json is not None
            origin = native_paper._primary_query_data(value.plan_origin_json)
            assert origin["head_publication_id"] == before.publication_id
            assert origin["served_event_id"] == served.event_id
            assert origin["served_audit_sequence"] == served.audit_sequence
            assert origin["served_sequence"] == served.sequence
            assert origin["served_revision"] == served.revision
            assert (
                origin["served_transition_sha256"]
                == sha256(encode_transition(served.transition)).hexdigest()
            )
            assert origin["observed_boot_id"] == boot_id
            assert origin["dispatch_json"] == dict(before.dispatches)[key]
            current = case.owner.machine_snapshot()
            assert current.publication_id == query.event.event_id
            assert value.parent_publication_id == before.publication_id
            assert (
                value.order_previous_sha256
                == sha256(dict(before.orders)[key].encode("ascii")).hexdigest()
            )
            assert value.order_json == dict(current.orders)[key]
            assert current.dispatches == before.dispatches
            assert current.dispatch_states == before.dispatch_states
            entry_rows = writer.query(
                "SELECT payload_json FROM event_outbox WHERE kind=? "
                "AND json_extract(payload_json,'$.operation')='ENTRY' "
                "AND json_extract(payload_json,'$.dispatch_json')=? ORDER BY seq DESC LIMIT 1",
                (PAPER_RISK_EVENT_KIND, value.dispatch_json),
            )
            assert len(entry_rows) == 1
            assert type(entry_rows[0][0]) is str
            entry = PaperRiskEvent.from_bytes(entry_rows[0][0].encode("ascii"))
            assert entry.plan_origin_json is not None
            for absent_or_alternate in (None, entry.plan_origin_json):
                changed = value.model_copy(update={"plan_origin_json": absent_or_alternate})
                with pytest.raises(
                    AuditIntegrityError, match="PAPER_PRIMARY_QUERY_ORIGINAL_ORIGIN_REQUIRED"
                ):
                    journal._check_journal_binding(changed, query_served=served)

    await case.paper.owner.run(read)


@dataclass
class _OwnedReceiverRead:
    source: NativePaperFinancialSource
    paper: PaperRepository
    loop: asyncio.AbstractEventLoop
    entered: asyncio.Event = field(default_factory=asyncio.Event)
    quiescing: asyncio.Event = field(default_factory=asyncio.Event)
    release: ThreadEvent = field(default_factory=ThreadEvent)
    key: source_module._PrimaryKey | None = None
    scope: defining_reads._ReceiverQuery | None = None
    read_error: BaseException | None = None
    held: bool = False

    def capture(self, frame: FrameType) -> None:
        assert self.scope is None
        venue = frame.f_locals["self"]
        scope = defining_reads.query_current(self.source, venue)
        assert type(scope) is defining_reads._ReceiverQuery
        loan, key = self.source._require_primary_read_loan(scope.loan)
        assert loan.task() is asyncio.current_task() is key.task
        assert loan.lifecycle() is key.lifecycle
        assert loan.paper() is self.paper
        assert key.loan is loan
        assert scope.queries is key.lifecycle.read_queries
        assert scope.queries.get(loan) is scope
        self.key, self.scope = key, scope

    def hold_writer(self, frame: FrameType) -> None:
        if self.scope is None or self.held:
            return
        assert frame.f_locals["self"] is self.paper
        writer = self.paper.owner._writer
        assert writer is not None
        assert self.paper.owner.audit_connection_is_owned(writer)
        assert writer._read_budget_token is not None
        self.held = True
        self.loop.call_soon_threadsafe(self.entered.set)
        assert self.release.wait(read_cases.FUNCTIONAL_SECONDS), "owned read release unavailable"

    def retiring(self, frame: FrameType) -> None:
        if frame.f_locals["scope"] is not self.scope:
            return
        assert self.read_error is None
        error = frame.f_locals["error"]
        assert isinstance(error, BaseException)
        assert self.scope is not None
        assert self.scope.queries is not None
        assert self.scope.queries.get(self.scope.loan) is self.scope
        assert self.scope.reads == 1
        self.read_error = error

    def assert_retired(self) -> None:
        key, scope = self.key, self.scope
        assert key is not None
        assert scope is not None
        assert not key.lifecycle.read_queries
        assert scope.queries is None
        assert scope.reads == 0
        assert key.loan is None
        assert key.resources_closed
        assert not key.lifecycle.tasks


@contextmanager
def _hold_owned_receiver_read(
    source: NativePaperFinancialSource, paper: PaperRepository
) -> Iterator[_OwnedReceiverRead]:
    """Hold the real Writer read, not its caller or an injected VenueReads stand-in."""
    original = (
        PaperVenue.order_by_client_id,
        PaperRepository.latest,
        defining_reads._query_scope_closed,
        source_module.NativePaperFinancialSource._quiesce_primary_stage,
    )
    before = tuple(sys.monitoring.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(before) if owner is None)
    seen = _OwnedReceiverRead(source, paper, asyncio.get_running_loop())

    def started(code: CodeType, _offset: int) -> None:
        frame = sys._getframe(1)
        if code is original[0].__code__:
            seen.capture(frame)
        elif code is original[1].__code__:
            seen.hold_writer(frame)
        elif code is original[2].__code__:
            seen.retiring(frame)
        else:
            assert code is original[3].__code__
            assert frame.f_locals["self"] is source
            seen.quiescing.set()

    sys.monitoring.use_tool_id(tool, "genuine-receiver-owned-read-lifetime")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        for method in original:
            sys.monitoring.set_local_events(tool, method.__code__, sys.monitoring.events.PY_START)
        yield seen
    finally:
        seen.release.set()
        for method in original:
            sys.monitoring.set_local_events(tool, method.__code__, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == before
        assert original == (
            PaperVenue.order_by_client_id,
            PaperRepository.latest,
            defining_reads._query_scope_closed,
            source_module.NativePaperFinancialSource._quiesce_primary_stage,
        )


@pytest.mark.parametrize("withdrawal", ["observer-cancel", "source-close", "quiesce"])
def test_genuine_receiver_owned_read_lifetime(  # noqa: PLR0915 -- Keep one actual loan's observer, Writer and retirement observations together.
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, withdrawal: str
) -> None:
    """Real revocation retains physical custody and retires the captured map once."""
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)

    async def scenario() -> None:  # noqa: PLR0915 -- One actual issued-loan lifetime, including failure/retirement observations.
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            system_cases._actual_setting_chain(active, initial_inputs) as actual,
            system_cases._live_setting_peer(actual),
        ):
            await primary_cases._prepare_original_primary_for_source_error(actual)
            report, deadline = await primary_cases._submit_primary_after_setting_as_production(actual)
            assert report.status is ExecStatus.RECORDED, (report.status, report.code)
            assert report.order_state is OrderState.ACKED
            dispatch = DispatchKey(actual.original.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            case = active.case
            source = case.financial
            receiver = source_module.NativePaperPrimaryReceiver(case.runtime)

            async def observe() -> None:
                # open and verify share the actual observer Task required by the Source.
                await receiver.open(deadline_ns=deadline)
                await receiver.verify(dispatch)

            with _hold_owned_receiver_read(source, case.paper) as seen:
                observer = asyncio.create_task(observe())
                quiescence: asyncio.Task[None] | None = None
                try:
                    await read_cases._stage(
                        case, seen.entered, cast("asyncio.Task[object]", observer)
                    )
                    key, scope = seen.key, seen.scope
                    assert key is not None
                    assert scope is not None
                    loan, life, owned = key.loan, key.lifecycle, key.task
                    assert loan is not None
                    assert owned is not None
                    assert owned is not observer
                    assert loan.task() is owned
                    assert life.caller is observer
                    assert life.tasks == {owned}
                    assert scope.queries is life.read_queries
                    assert life.read_queries.get(loan) is scope
                    assert scope.reads == 1
                    assert not owned.done()
                    assert key.resources_started
                    assert not key.resources_closed
                    origin, binding = source_module._bound(source)
                    assert binding.primary is life

                    # Observe real admission failures before revoking the live Source.
                    assert source.primary_stage_active()
                    with pytest.raises(
                        InvalidCommit, match=r"^PAPER_PROTECTION_PRIMARY_RECEIVER_ACTIVE$"
                    ):
                        defining_reads._require_receiver_idle(source)
                    assert source.primary_stage_protection_only() is None
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match=r"^PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED$",
                    ):
                        source._primary_admit_s9()
                    another = source_module.NativePaperPrimaryReceiver(case.runtime)
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match=r"^PAPER_PRIMARY_STAGE_ORIGINAL_OPEN_REQUIRED$",
                    ):
                        await another.open(deadline_ns=deadline)
                    assert binding.primary is life
                    assert life.terminal is None

                    if withdrawal == "observer-cancel":
                        observer.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await asyncio.wait_for(
                                asyncio.shield(observer), read_cases.FUNCTIONAL_SECONDS
                            )
                    elif withdrawal == "source-close":
                        source.close()
                        assert origin.closed[0]
                        assert origin.bound == [binding]
                    else:
                        assert withdrawal == "quiesce"
                        quiescence = asyncio.create_task(source.quiesce_economic())
                        await read_cases._stage(
                            case, seen.quiescing, cast("asyncio.Task[object]", quiescence)
                        )
                        assert not quiescence.done()
                    assert life.revoked
                    assert key.revoked
                    assert not owned.done()
                    assert life.tasks == {owned}
                    assert life.read_queries.get(loan) is scope
                    assert scope.queries is life.read_queries
                    assert scope.reads == 1
                    assert key.loan is loan
                    assert not key.resources_closed
                    assert binding.primary is life

                    seen.release.set()
                    outcome = await asyncio.wait_for(
                        asyncio.shield(owned), read_cases.FUNCTIONAL_SECONDS
                    )
                    assert isinstance(outcome, source_module._EconomicOutcome)
                    observed = await asyncio.wait_for(
                        asyncio.gather(observer, return_exceptions=True),
                        read_cases.FUNCTIONAL_SECONDS,
                    )
                    assert seen.read_error is not None
                    assert isinstance(seen.read_error, NativePaperFinancialUnavailableError)
                    expected_error = (
                        "PAPER_FINANCIAL_SOURCE_CLOSED"
                        if withdrawal == "source-close"
                        else "PAPER_PRIMARY_READ_LOAN_CHANGED"
                    )
                    assert str(seen.read_error) == expected_error
                    assert outcome.error is seen.read_error
                    assert not any(
                        note.startswith("PAPER_PRIMARY_QUERY_ACTIVE_SCOPE_RETIREMENT:")
                        for note in getattr(seen.read_error, "__notes__", ())
                    )
                    if withdrawal == "observer-cancel":
                        assert isinstance(observed[0], asyncio.CancelledError)
                    else:
                        assert observed[0] is seen.read_error
                    seen.assert_retired()
                    assert not case.owner._works
                    assert life.terminal is None
                    assert life.errors
                    assert life.errors[0] is seen.read_error
                    if quiescence is not None:
                        await asyncio.wait_for(
                            asyncio.shield(quiescence), read_cases.FUNCTIONAL_SECONDS
                        )
                        assert quiescence.done()
                finally:
                    # Join the actual observer/owned worker even if an earlier assertion fails.
                    seen.release.set()
                    tasks: list[asyncio.Task[object]] = [cast("asyncio.Task[object]", observer)]
                    if seen.key is not None and seen.key.task is not None:
                        tasks.append(seen.key.task)
                    if quiescence is not None:
                        tasks.append(cast("asyncio.Task[object]", quiescence))
                    await asyncio.wait_for(
                        asyncio.gather(
                            *(asyncio.shield(task) for task in tasks), return_exceptions=True
                        ),
                        read_cases.FUNCTIONAL_SECONDS,
                    )

    asyncio.run(scenario())
