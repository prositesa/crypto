"""R6 S0b: original Writer replay positions; no new effect-discharge capability.

The nonempty history comes from the genuine native PRIMARY/ACKED producer. Only
its V1 completion rows use the already-labelled SYNTHETIC VERIFY_ORDER stand-in.
The marker is an audited DATA checkpoint surrogate, never a protection checkpoint.
No test claims filled/protected recovery or the absent QUERY/V2 producer.
"""

from __future__ import annotations

import asyncio
import sys
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_market_refresh as market_cases
from tests.unit.service import test_native_paper_primary_effect_receiver as receiver_cases
from tests.unit.store.test_paper_primary_effect_completion import synthetic_verify_order_discharge
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import paper_database_settings
from trader.store.repos.base import RepositoryConflictError, outbox_pending
from trader.store.repos.events import MAX_EVENT_BATCH, read_events
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_risk import (
    PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
    PAPER_RISK_EVENT_KIND,
    PaperRiskEvent,
    PaperRiskRepository,
    check_primary_effect_completion,
    primary_effect_debt,
)
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import SystemClock
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import CodeType, FrameType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.risk.native_paper import PaperPrimaryEffectDebt
    from trader.store.connection import WriterConnection
    from trader.store.repos.events import OutboxEvent

initial_inputs = market_cases.initial_inputs
__all__ = ["initial_inputs"]

_MARKER = "S0B_SYNTHETIC_CHECKPOINT"
_CONTEXT = AuditContext("SYSTEM", "paper.risk", RiskBook.PAPER)


class _BudgetCutError(Exception):
    """A causal failure in the actual Writer read budget, not a fake Writer."""


@pytest.fixture
def original_paper(tmp_path: Path) -> Iterator[PaperRepository]:
    owner = WriterThread(
        paper_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        SystemClock(),
    )
    try:
        paper = PaperRepository(owner)
        paper.bind_native_risk(PaperRiskRepository(owner))
        yield paper
    finally:
        owner.close()


def _marker(paper: PaperRepository, writer: WriterConnection) -> str:
    payload = {"synthetic_checkpoint": "S0b historical position only"}
    with writer.transaction():
        audit = AuditLog(writer, paper.owner.clock).append_pending(_MARKER, payload, _CONTEXT)
        return outbox_pending(writer, paper.owner.clock, _CONTEXT, _MARKER, payload, audit.sequence)


def _frame(code: CodeType) -> FrameType | None:
    frame: FrameType | None = sys._getframe(1)
    while frame is not None:
        if frame.f_code is code:
            return frame
        frame = frame.f_back
    return None


def _assert_untrusted(paper: PaperRepository, journal: PaperRiskRepository) -> None:
    assert paper._trust is None
    assert journal._effect_index_state == "UNTRUSTED"
    assert journal._consuming_sequence is None
    with pytest.raises(RepositoryConflictError, match="PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED"):
        paper.owner.call(journal._replaying_effects_pending)


def test_original_empty_replay_guard_is_not_an_outside_cache(
    original_paper: PaperRepository,
) -> None:
    """Mutant: allow REPLAYING reads after the row scope -> outside refusal fails."""
    paper = original_paper

    def exercise(writer: WriterConnection) -> None:
        paper._sync(writer, ())
        journal = paper._risk
        assert journal is not None
        assert journal._effect_index_state == "COMPLETE"
        assert journal._effect_index == {}
        assert journal._consuming_sequence is None
        with pytest.raises(RepositoryConflictError, match="PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED"):
            journal._replaying_effects_pending(writer)
        # A real Writer/journal alone cannot donate an original _consume frame.
        with (
            pytest.raises(RepositoryConflictError, match="PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED"),
            journal.replay_primary_effects(writer, paper._after),
        ):
            pytest.fail("direct replay-context entry must not expose the index")
        assert journal._effect_index_state == "COMPLETE"
        assert journal._consuming_sequence is None
        # Reset is an original operation, never a fabricated publication or authority.
        journal.reset_replay(writer)
        assert str(journal._effect_index_state) == "EMPTY"
        assert journal._effect_index_after == 0
        assert journal._effect_index == {}
        assert journal._consuming_sequence is None

    paper.owner.call(exercise, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@pytest.mark.parametrize("point", ["row", "terminal", "sync"])
def test_original_budget_failure_clears_guard_and_requires_reset(
    original_paper: PaperRepository, point: str
) -> None:
    """Mutants: omit either failure invalidation, guard cleanup, or reset -> RED."""
    paper = original_paper
    code = {
        "row": PaperRiskRepository._finish_effect_event.__code__,
        "terminal": PaperRiskRepository._complete_effect_replay.__code__,
        "sync": PaperRepository._fingerprint.__code__,
    }[point]

    def exercise(writer: WriterConnection) -> None:
        paper._sync(writer, ())
        journal = paper._risk
        assert journal is not None
        _marker(paper, writer)
        error = _BudgetCutError(point)
        fired = False

        def budget() -> None:
            nonlocal fired
            if _frame(code) is not None:
                fired = True
                raise error

        with pytest.raises(_BudgetCutError) as caught, writer.read_budget(budget):
            paper._sync(writer, ())
        assert fired
        assert caught.value is error
        _assert_untrusted(paper, journal)
        # The original sync performs the required original reset; no state flag is donated.
        paper._sync(writer, ())
        assert journal._effect_index_state == "COMPLETE"
        assert journal._consuming_sequence is None
        assert journal._effect_index_after == paper._after

    paper.owner.call(exercise, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def _prefix_oracle(
    writer: WriterConnection, journal: PaperRiskRepository, sequence: int
) -> tuple[PaperPrimaryEffectDebt, ...]:
    """Independent actual durable prefix scan, not the new index implementation."""
    rows: list[OutboxEvent] = []
    after = 0
    reached = False
    while not reached:
        batch = read_events(writer, after=after, limit=MAX_EVENT_BATCH)
        if not batch:
            break
        for row in batch:
            writer.check_read_budget()
            if row.sequence >= sequence:
                reached = True
                break
            rows.append(row)
        after = batch[-1].sequence
    writer.check_read_budget()
    by_id = {row.event_id: row for row in rows}
    debts = []
    completed: set[str] = set()
    head = 0
    for row in rows:
        if row.kind == PAPER_RISK_EVENT_KIND:
            head = row.sequence
            debt = primary_effect_debt(
                row.event_id, PaperRiskEvent.from_bytes(canonical_bytes(row.payload))
            )
            if debt is not None:
                debts.append(debt)
        elif row.kind == PAPER_PRIMARY_EFFECT_COMPLETION_KIND:
            publication_id = row.payload["publication_id"]
            assert isinstance(publication_id, str)
            anchor = writer.query(
                "SELECT action,book,component,database_name,actor,risk_record_hash "
                "FROM audit_log WHERE seq=?",
                (row.audit_sequence,),
            )
            assert len(anchor) == 1
            value = check_primary_effect_completion(
                row,
                by_id[publication_id],
                anchor[0],
                AuditLog(writer, journal.owner.clock).payload(row.audit_sequence),
                head_sequence=head,
            )
            assert value.publication_id not in completed
            completed.add(value.publication_id)
    return tuple(debt for debt in debts if debt.publication_id not in completed)


def _observe_actual_replay(
    paper: PaperRepository, writer: WriterConnection, marker_id: str
) -> tuple[tuple[int, tuple[PaperPrimaryEffectDebt, ...]], ...]:
    journal = paper._risk
    assert journal is not None
    observed: list[tuple[int, tuple[PaperPrimaryEffectDebt, ...]]] = []
    busy = False
    marker_seen = False

    def budget() -> None:
        nonlocal busy, marker_seen
        frame = _frame(PaperRiskRepository._finish_effect_event.__code__)
        if busy or frame is None or "entry" not in frame.f_locals:
            return
        event = cast("OutboxEvent", frame.f_locals["event"])
        current = journal._publication
        if current is None:
            return
        busy = True
        try:
            expected = _prefix_oracle(writer, journal, event.sequence)
            actual = journal.primary_effects_pending(writer, current)
            assert actual == expected
            observed.append((event.sequence, actual))
            if event.event_id == marker_id:
                marker_seen = True
                assert actual, "later synthetic completions must not erase this historical debt"
        finally:
            busy = False

    paper._trust = None  # Request original FULL replay, never alter the index/publication.
    with writer.read_budget(budget):
        paper._sync(writer, paper._financial_scopes)
    assert marker_seen
    assert observed
    assert any(debts for _, debts in observed)
    assert any(not debts for _, debts in observed)
    assert journal._effect_index_state == "COMPLETE"
    assert journal._consuming_sequence is None
    return tuple(observed)


def _nonempty_row_atomicity(
    paper: PaperRepository, writer: WriterConnection, row_kind: str
) -> None:
    """Mutant: apply the row before its last budget check -> partial index differs."""
    journal = paper._risk
    assert journal is not None
    error = _BudgetCutError("nonempty row")
    before: dict[str, object] | None = None
    before_after: int | None = None

    def budget() -> None:
        nonlocal before, before_after
        entering = _frame(PaperRiskRepository._enter_effect_event.__code__)
        if entering is not None:
            # Capture before the original row body, independently of the update under test.
            before = dict(journal._effect_index)
            before_after = journal._effect_index_after
        frame = _frame(PaperRiskRepository._finish_effect_event.__code__)
        if frame is not None and frame.f_locals.get("entry") is not None:
            event = cast("OutboxEvent", frame.f_locals["event"])
            if event.kind == row_kind:
                raise error

    paper._trust = None
    with pytest.raises(_BudgetCutError) as caught, writer.read_budget(budget):
        paper._sync(writer, paper._financial_scopes)
    assert caught.value is error
    assert before is not None
    assert journal._effect_index == before
    assert journal._effect_index_after == before_after
    _assert_untrusted(paper, journal)
    paper._sync(writer, paper._financial_scopes)
    assert journal._effect_index_state == "COMPLETE"


def _synthetic_completions(
    paper: PaperRepository, writer: WriterConnection, debts: tuple[PaperPrimaryEffectDebt, ...]
) -> None:
    """Only setup for the NEW replay regression; old rollback/idempotence tests stay unchanged."""
    journal, current = receiver_cases._current(paper, writer)
    with writer.transaction():
        for debt in debts:
            journal.complete_primary_effect_pending(
                writer, current, **receiver_cases._identity(debt)
            )


async def _actual_prefix_scenario(inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch) -> None:
    async with market_cases._actual_primary(inputs, monkeypatch) as actual:
        paper = actual.original.active.case.paper
        debts = await actual.records.pending_primary_effects(
            deadline_ns=market_cases._deadline(actual)
        )
        assert debts
        marker_id = await paper.owner.run(lambda writer: _marker(paper, writer))
        with synthetic_verify_order_discharge(monkeypatch):
            # Original writer, original FULL, explicitly synthetic discharge rule only.
            await paper.owner.run(
                lambda writer: receiver_cases._synthetic_rollback_then_completion(
                    paper, writer, debts
                )
            )
            await paper.owner.run(lambda writer: _observe_actual_replay(paper, writer, marker_id))
            for kind in (PAPER_RISK_EVENT_KIND, PAPER_PRIMARY_EFFECT_COMPLETION_KIND):

                def check(writer: WriterConnection, selected_kind: str = kind) -> None:
                    _nonempty_row_atomicity(paper, writer, selected_kind)

                await paper.owner.run(check)

        def refuse_after_restoring_product(writer: WriterConnection) -> None:
            # The original COMPLETE enumerator must re-verify existing rows without a write.
            receiver_cases._product_refuses_unverifiable_rows(paper, writer, debts)
            paper._trust = None
            with pytest.raises(
                AuditIntegrityError, match="PAPER_PRIMARY_EFFECT_COMPLETION_UNVERIFIED"
            ):
                paper._sync(writer, paper._financial_scopes)
            journal = paper._risk
            assert journal is not None
            _assert_untrusted(paper, journal)

        await paper.owner.run(refuse_after_restoring_product)
    # Reaching this line requires the genuine fixture's original quiescence/teardown.


def test_genuine_primary_prefix_hides_later_synthetic_completions_and_rejects_them_after_restore(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutants: whole-head replay read, partial row update, cached COMPLETE -> RED."""
    asyncio.run(_actual_prefix_scenario(initial_inputs, monkeypatch))
