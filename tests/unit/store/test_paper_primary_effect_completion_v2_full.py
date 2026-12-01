"""Actual QUERY/FULL E2 bookkeeping; no synthetic Source, delivery or index.

Monitoring observes or interrupts the original Writer. These SQL/replay controls
grant no S9 ACTIVE, protection or phase acceptance.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_query_lifecycle as query_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from tests.unit.service.test_native_paper_primary_observed import _model_sent_prefix
from tests.unit.store import test_paper_primary_effect_completion as model_cases
from trader.risk.native_paper import NativePaperWork, encode_paper_root
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.base import RepositoryConflictError, outbox_pending
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_risk import (
    PAPER_PRIMARY_EFFECT_COMPLETION_ACTION,
    PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
    PAPER_PRIMARY_EFFECT_COMPLETION_V2_ACTION,
    PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
    PAPER_RISK_EVENT_KIND,
    PaperPrimaryEffectCompletionV2,
    PaperRiskEvent,
    PaperRiskRepository,
    derive_primary_effect_completion,
    derive_primary_effect_completion_v2,
)
from trader.sys.service.paper_financial_source import (
    NativePaperPrimaryNotSentError,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_machine import EffectKind
from trader_domain.paper_financial import encode_financial

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType, FrameType

    from tests.unit.service.test_native_paper_initial_state import InitialCase, InitialInputs
    from trader.risk.native_paper import NativePaperMachineSnapshot, PaperPrimaryEffectDebt
    from trader.store.repos.events import OutboxEvent
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.paper_ports import PaperSaved

initial_inputs = system_cases.initial_inputs
__all__ = ["initial_inputs"]


class _OriginalFullAbortError(Exception):
    """Exact interruption at an original body/budget boundary, never a receipt."""


@dataclass(frozen=True)
class _ColdData:
    saved: PaperSaved
    financial: bytes
    root: bytes
    machine: NativePaperMachineSnapshot
    key: DispatchKey
    query_id: str
    rows: tuple[OutboxEvent, ...]
    physical: tuple[
        object,
        tuple[tuple[object, ...], ...],
        tuple[tuple[object, ...], ...],
        tuple[tuple[object, ...], ...],
    ]


def _frame(code: CodeType) -> FrameType | None:
    frame: FrameType | None = sys._getframe(1)
    while frame is not None:
        if frame.f_code is code:
            return frame
        frame = frame.f_back
    return None


@dataclass
class _FullObservation:
    case: InitialCase
    mode: str
    key: DispatchKey
    error: _OriginalFullAbortError = field(default_factory=_OriginalFullAbortError)
    rows: tuple[tuple[str, str], ...] = ()
    query_id: str | None = None
    delivery: NativePaperWork | None = None
    interrupted: bool = False
    checked: bool = False

    def returned(self, code: CodeType, _offset: int, result: object) -> None:
        frame = _frame(code)
        assert frame is not None
        journal, writer = frame.f_locals["self"], frame.f_locals["writer"]
        data, check = frame.f_locals["data"], frame.f_locals["read_check"]
        producer = _frame(PaperRepository._complete_primary_effects_with_query.__code__)
        assert producer is not None
        delivery = producer.f_locals["delivery"]
        assert type(delivery) is NativePaperWork
        assert journal is self.case.paper._risk
        assert type(journal) is PaperRiskRepository
        assert writer.transaction_active
        assert writer._read_budget_token is None
        assert type(result) is tuple
        assert result
        self.rows, self.delivery = result, delivery
        with writer.read_budget(check):
            assert journal._query_completion_data(writer) is None
            assert journal._query_full is None
            # The normal method's finally retired its overlay before returning, while the
            # actual Writer transaction and one-use producer delivery remain active.
            assert data.query.dispatch_key == self.key
            self.query_id = data.query.event.event_id
            assert journal.verified_queries(writer, self.key) == ()
            assert journal._effect_index_state == "COMPLETE"
            assert journal._effect_index_after < data.query.event.sequence
            indexed = dict(journal._effect_index)
            assert all(indexed[publication][2] is None for publication, _row in self.rows)
            assert journal._effect_index == indexed
            assert writer.query(
                "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq DESC LIMIT 1",
                (PAPER_RISK_EVENT_KIND,),
            ) == [(self.query_id,)]
            for publication, row_id in self.rows:
                row = journal._event(writer, row_id)
                assert row.kind == PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND
                assert row.sequence > data.query.event.sequence
                value = PaperPrimaryEffectCompletionV2.from_bytes(canonical_bytes(row.payload))
                assert value.publication_id == publication
        with pytest.raises(
            RepositoryConflictError,
            match=r"^PAPER_PRIMARY_QUERY_UNISSUED_OR_USED_COMPLETION_DELIVERY$",
        ):
            self.case.paper._complete_primary_effects_with_query(writer, delivery)
        self.checked = True
        if self.mode == "body_rollback":
            self.interrupted = True
            raise self.error

    def budget(self, _code: CodeType, _offset: int) -> None:
        if self.mode != "budget_cut" or self.interrupted:
            return
        frame = _frame(PaperRiskRepository._complete_primary_effects_with_query_pending.__code__)
        if frame is None or "row_id" not in frame.f_locals:
            return
        writer = frame.f_locals["writer"]
        assert writer.transaction_active
        assert writer._read_budget_token is not None
        self.interrupted = True
        raise self.error


@contextmanager
def _observe_full(observation: _FullObservation) -> Iterator[None]:

    code = PaperRiskRepository._complete_primary_effects_with_query_pending.__code__
    budget = WriterConnection.check_read_budget.__code__

    def started(actual: CodeType, offset: int) -> None:
        assert actual is budget
        observation.budget(actual, offset)

    before = tuple(sys.monitoring.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(before) if owner is None)
    sys.monitoring.use_tool_id(tool, "actual-query-v2-full")
    try:
        sys.monitoring.register_callback(
            tool, sys.monitoring.events.PY_RETURN, observation.returned
        )
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_RETURN)
        sys.monitoring.set_local_events(tool, budget, sys.monitoring.events.PY_START)
        yield
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.set_local_events(tool, budget, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == before


def _assert_committed(
    case: InitialCase, seen: _FullObservation, writer: WriterConnection, deadline: int
) -> tuple[OutboxEvent, ...]:
    journal = case.paper._risk
    assert journal is not None
    assert seen.query_id is not None
    assert seen.delivery is not None
    with writer.read_budget(case.paper._primary_read_check(writer, deadline)):
        case.paper._sync(writer, case.paper._financial_scopes)
        assert journal._effect_index_state == "COMPLETE"
        queries = journal.verified_queries(writer, seen.key)
        assert len(queries) == 1
        assert queries[0].event.event_id == seen.query_id
        current = journal._publication
        assert current is not None
        assert current.event_id == seen.query_id
        pending = journal.primary_effects_pending(writer, current)
        assert not {debt.publication_id for debt in pending} & {
            publication for publication, _row in seen.rows
        }
        result = tuple(journal._event(writer, row_id) for _publication, row_id in seen.rows)
        assert all(
            journal._effect_index[publication][2] is not None for publication, _ in seen.rows
        )
        assert journal._query_completion_data(writer) is None
        assert not case.paper._primary_query_deliveries
        with pytest.raises(
            RepositoryConflictError,
            match=r"^PAPER_PRIMARY_QUERY_UNISSUED_OR_USED_COMPLETION_DELIVERY$",
        ):
            case.paper._complete_primary_effects_with_query(writer, seen.delivery)
        return result


def _duplicate_refuses(
    case: InitialCase, writer: WriterConnection, row: OutboxEvent, deadline: int
) -> None:
    journal = case.paper._risk
    assert journal is not None
    assert journal._publication is not None
    before = dict(journal._effect_index), journal._effect_index_after
    abort = _OriginalFullAbortError()
    with pytest.raises(_OriginalFullAbortError) as caught:
        _insert_duplicate(case, writer, row, deadline, abort)
    assert caught.value is abort
    assert (journal._effect_index, journal._effect_index_after) == before


def _insert_duplicate(
    case: InitialCase,
    writer: WriterConnection,
    row: OutboxEvent,
    deadline: int,
    abort: _OriginalFullAbortError,
) -> None:
    journal = case.paper._risk
    assert journal is not None
    assert journal._publication is not None
    with writer.transaction():
        audit = AuditLog(writer, case.paper.owner.clock).append_pending(
            PAPER_PRIMARY_EFFECT_COMPLETION_V2_ACTION, row.payload, journal.context
        )
        outbox_pending(
            writer,
            case.paper.owner.clock,
            journal.context,
            PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
            row.payload,
            audit.sequence,
        )
        with writer.read_budget(case.paper._primary_read_check(writer, deadline)):
            head = journal._event(writer, journal._publication.event_id)
            with pytest.raises(
                AuditIntegrityError, match=r"^PAPER_PRIMARY_EFFECT_COMPLETION_DUPLICATED$"
            ):
                journal._primary_effect_completions(writer, head)
        raise abort


@pytest.mark.parametrize("mode", ["commit", "body_rollback", "budget_cut"])
def test_actual_query_v2_same_full_visibility_rollback_and_retirement(  # noqa: PLR0915 -- Preserve actual rollback/commit/physical census and cold-reopen oracles together.
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)

    async def scenario() -> _ColdData | None:
        async with query_cases._genuine_query(
            initial_inputs, monkeypatch, defer_zero_fill_ack=True
        ) as query:
            case, deadline, key = query.case, query.deadline_ns, query.key
            debts = await _pending(case, deadline)
            assert any(
                effect.kind is EffectKind.VERIFY_ORDER for debt in debts for effect in debt.effects
            )
            before = await physical_census(case)
            seen = _FullObservation(case, mode, key)
            with _observe_full(seen):
                if mode == "commit":
                    await query.receiver.verify(key)
                else:
                    with pytest.raises(NativePaperPrimaryNotSentError) as caught:
                        await query.receiver.verify(key)
                    assert caught.value.original is seen.error
                    disposition = caught.value.disposition
                    assert disposition is not None
                    assert disposition.body_error is seen.error
                    assert disposition.markers == ("ENTERED", "ROLLED_BACK")
            assert not case.paper._primary_query_deliveries
            assert case.paper._risk is not None
            assert case.paper._risk._query_full is None
            if mode != "commit":
                assert seen.interrupted
                assert await physical_census(case) == before
                assert await _pending(case, deadline) == debts
                assert case.runtime._primary_physical_reaped()
                assert not case.owner._works
                assert case.runtime._failure is seen.error
                case.close_error = seen.error
                return None
            assert seen.checked
            assert not seen.interrupted
            rows = await case.paper.owner.run(
                lambda writer: _assert_committed(case, seen, writer, deadline)
            )
            assert rows
            physical = await physical_census(case)
            await case.paper.owner.run(
                lambda writer: _duplicate_refuses(case, writer, rows[0], deadline)
            )
            await case.paper.owner.run(
                lambda writer: _mixed_model_versions(case, writer, rows[0], deadline)
            )
            assert await physical_census(case) == physical
            terminal = await query.receiver.finish()
            assert terminal.census_fresh
            assert terminal.reasons == ()
            assert terminal.remaining == ()
            assert terminal.state == "READY"  # Original QUERY completed every eligible ACK debt.
            history = await case.paper.native_flat_history()
            assert len(history.latest) == 1
            assert history.latest[0] is not None
            assert history.financial is not None
            assert seen.query_id is not None
            assert history.latest[0].transition.operation == "SUBMIT_ORDER"
            return _ColdData(
                history.latest[0],
                encode_financial(history.financial),
                encode_paper_root(case.owner._capture_root()),
                case.owner.machine_snapshot(),
                key,
                seen.query_id,
                rows,
                physical,
            )

    committed = asyncio.run(scenario())
    if committed is not None:
        _cold_reopen(initial_inputs, monkeypatch, committed)


async def _pending(case: InitialCase, deadline: int) -> tuple[PaperPrimaryEffectDebt, ...]:
    def read(writer: WriterConnection) -> tuple[PaperPrimaryEffectDebt, ...]:
        with writer.read_budget(case.paper._primary_read_check(writer, deadline)):
            case.paper._sync(writer, case.paper._financial_scopes)
            journal = case.paper._risk
            assert journal is not None
            assert journal._publication is not None
            return journal.primary_effects_pending(writer, journal._publication)

    return await case.paper.owner.run(read)


def _cold_reopen(
    initial: InitialInputs, monkeypatch: pytest.MonkeyPatch, committed: _ColdData
) -> None:
    with system_cases._same_actual_sqlite_store(initial) as restored:

        async def scenario() -> None:
            async with system_cases._reopen_actual_economic_case(
                restored,
                monkeypatch,
                expected_saved=committed.saved,
                expected_operation="SUBMIT_ORDER",
            ) as case:
                history = await case.paper.native_flat_history()
                assert history.latest == (committed.saved,)
                assert history.financial is not None
                assert encode_financial(history.financial) == committed.financial
                assert encode_paper_root(case.owner._capture_root()) == committed.root
                assert case.owner.machine_snapshot() == committed.machine
                physical = await physical_census(case)
                assert physical[1:] == committed.physical[1:]
                # Original open_paper appends SQLITE_STARTUP_GRADE; its new AuditHead
                # is deliberately not mistaken for the old prefix's AuditHead.
                deadline = (
                    case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                )
                await case.paper.owner.run(
                    lambda writer: _cold_rows(case, writer, committed, deadline)
                )

        asyncio.run(scenario())


def _cold_rows(
    case: InitialCase, writer: WriterConnection, committed: _ColdData, deadline: int
) -> None:
    with writer.read_budget(case.paper._primary_read_check(writer, deadline)):
        journal = case.paper._risk
        assert journal is not None
        assert journal._effect_index_state == "COMPLETE"
        queries = journal.verified_queries(writer, committed.key)
        assert len(queries) == 1
        assert queries[0].event.event_id == committed.query_id
        assert (
            tuple(journal._event(writer, row.event_id) for row in committed.rows) == committed.rows
        )
        for row in committed.rows:
            publication_id = row.payload["publication_id"]
            assert type(publication_id) is str
            assert journal._effect_index[publication_id][2] is not None


def _mixed_model_versions(
    case: InitialCase, writer: WriterConnection, real_row: OutboxEvent, deadline: int
) -> None:
    """MODEL SQL joins one H1/V1 debt to the actual distinct E2/V2 debt domain.

    No MODEL row is replayed or trusted as native history; every insertion rolls
    back. A valid same-publication cross-version duplicate is unreachable because
    the original V2 rule refuses observed all-H1; test that exact refusal too.
    """
    journal = case.paper._risk
    assert journal is not None
    value, _coordinates = model_cases._product_completion(_model_sent_prefix())
    abort = _OriginalFullAbortError()
    with pytest.raises(_OriginalFullAbortError) as caught:
        _insert_mixed_model(case, writer, real_row, deadline, value, abort)
    assert caught.value is abort


def _insert_mixed_model(
    case: InitialCase,
    writer: WriterConnection,
    real_row: OutboxEvent,
    deadline: int,
    value: PaperRiskEvent,
    abort: _OriginalFullAbortError,
) -> None:
    journal = case.paper._risk
    assert journal is not None
    owner = case.paper.owner
    indexed = dict(journal._effect_index), journal._effect_index_after
    with writer.transaction():
        payload = loads_strict(value.to_bytes())
        anchor = AuditLog(writer, owner.clock).append_pending(
            "PAPER_RISK_PUBLICATION", payload, journal.context
        )
        publication = outbox_pending(
            writer, owner.clock, journal.context, PAPER_RISK_EVENT_KIND, payload, anchor.sequence
        )
        debt = journal._event(writer, publication)
        v1 = derive_primary_effect_completion(publication, debt.audit_sequence, value)
        payload = loads_strict(v1.to_bytes())
        anchor = AuditLog(writer, owner.clock).append_pending(
            PAPER_PRIMARY_EFFECT_COMPLETION_ACTION, payload, journal.context
        )
        row_id = outbox_pending(
            writer,
            owner.clock,
            journal.context,
            PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
            payload,
            anchor.sequence,
        )
        with writer.read_budget(case.paper._primary_read_check(writer, deadline)):
            verified = journal._primary_effect_completions(writer, debt)
            assert verified[publication][0].event_id == row_id
            assert verified[publication][1] == v1
            genuine_id = real_row.payload["publication_id"]
            assert type(genuine_id) is str
            assert verified[genuine_id][0] == real_row
            with pytest.raises(
                AuditIntegrityError, match=r"^PAPER_PRIMARY_EFFECT_OBSERVED_V1_REQUIRED$"
            ):
                derive_primary_effect_completion_v2(
                    publication, debt.audit_sequence, value, debt=debt, queries=(), protection=None
                )
        assert (journal._effect_index, journal._effect_index_after) == indexed
        raise abort
