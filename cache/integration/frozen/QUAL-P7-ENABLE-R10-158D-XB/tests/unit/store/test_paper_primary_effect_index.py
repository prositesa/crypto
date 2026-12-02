"""R6 S0b: original Writer replay positions; no new effect-discharge capability.

The nonempty history comes from the genuine native PRIMARY/ACKED producer. Only
its V1 completion rows use the already-labelled SYNTHETIC VERIFY_ORDER stand-in.
The marker is an audited DATA checkpoint surrogate, never a protection checkpoint.
No test claims filled/protected recovery or the absent QUERY/V2 producer.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import AsyncExitStack
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.test_paper_native_inputs import native_source
from tests.unit.service import test_native_paper_market_refresh as market_cases
from tests.unit.service import test_native_paper_primary_effect_receiver as receiver_cases
from tests.unit.service import test_native_paper_primary_observed as observed_cases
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
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import SystemClock
from trader_domain.paper_financial import decode_financial
from trader_domain.paper_ports import PaperTransition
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
        # Entering a replay without an event does not expose cached predecessor debt.
        with journal.replay_primary_effects(writer, paper._after):
            assert str(journal._effect_index_state) == "REPLAYING"
            assert journal._consuming_event is None
            with pytest.raises(
                RepositoryConflictError, match="PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED"
            ):
                journal._replaying_effects_pending(writer)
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
    async with AsyncExitStack() as stack:
        # Defer the first zero-fill ACK QUERY only during the genuine submit.
        with observed_cases._defer_zero_fill_primary_query(monkeypatch):
            actual = await stack.enter_async_context(
                market_cases._actual_primary(inputs, monkeypatch)
            )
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


def test_unbound_replay_budget_stops_before_the_next_original_event(
    tmp_path: Path,
) -> None:
    """No bound journal may be assumed for cancellation of original outbox DATA."""
    owner = WriterThread(
        paper_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        SystemClock(),
    )
    try:
        paper = PaperRepository(owner)

        def exercise(writer: WriterConnection) -> None:
            for _ in range(3):
                _marker(paper, writer)
            events = read_events(writer, after=0, limit=MAX_EVENT_BATCH)
            assert len(events) == 3
            assert paper._risk is None
            error = _BudgetCutError("second original event")
            fired = False

            def budget() -> None:
                nonlocal fired
                frame = _frame(PaperRepository._consume.__code__)
                if frame is not None and frame.f_locals.get("event") == events[1]:
                    fired = True
                    raise error

            with pytest.raises(_BudgetCutError) as caught, writer.read_budget(budget):
                paper._sync(writer, ())
            assert fired
            assert caught.value is error
            assert paper._after == events[0].sequence
            assert paper._trust is None
            paper._sync(writer, ())
            assert paper._after == events[-1].sequence
            assert read_events(writer, after=0, limit=MAX_EVENT_BATCH) == events

        owner.call(exercise, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    finally:
        owner.close()


@pytest.mark.parametrize("point", ["latest", "search", "terminal"])
def test_rebuild_budget_covers_original_ram_only_paths(
    original_paper: PaperRepository, point: str
) -> None:
    """Actual audited PUBLIC DATA chain, not a native economic permission/READY proof."""
    paper = original_paper
    cut = decode_financial(native_source().cut_json.encode("ascii"))
    state = cut.states[0]
    genesis = PaperTransition(
        format_version=1,
        scope=state.scope,
        operation_id="PUBLIC-BUDGET-GENESIS",
        operation="GENESIS",
        input_digest="0" * 64,
        expected_revision=0,
        utc_ns=cut.inputs.utc_ns,
        state=state,
        orders=(),
        fills=(),
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )

    def exercise(writer: WriterConnection) -> None:
        for revision in range(12):
            transition = (
                genesis
                if revision == 0
                else PaperTransition.model_validate(
                    {
                        **{name: getattr(genesis, name) for name in PaperTransition.model_fields},
                        "operation": "MARKET",
                        "operation_id": f"PUBLIC-BUDGET-{revision}",
                        "expected_revision": revision,
                        "utc_ns": genesis.utc_ns + revision,
                    },
                    strict=True,
                )
            )
            with writer.transaction():
                paper._commit_pending(writer, transition)
        paper._sync(writer, (state.scope,))
        assert len(paper._chains) == 1
        chain = next(iter(paper._chains.values()))
        count = len(chain.revisions)
        assert count == 12
        start = {"latest": count - 1, "terminal": 0}.get(point)
        if start is None:
            start = next(i for i, row in enumerate(chain.revisions[:-1]) if not row.checkpoint)
        stop = start + 1 if point == "search" else count
        expected = paper._rebuild(writer, chain, start, stop)
        error = _BudgetCutError(point)
        fired = False

        def budget() -> None:
            nonlocal fired
            frame = _frame(PaperRepository._rebuild.__code__)
            if frame is None:
                return
            values = frame.f_locals
            reached = (
                (point == "latest" and "first" not in values)
                or (point == "search" and "first" in values and "audit" not in values)
                or (point == "terminal" and values.get("index") == count - 1)
            )
            if reached:
                fired = True
                raise error

        with pytest.raises(_BudgetCutError) as caught, writer.read_budget(budget):
            paper._rebuild(writer, chain, start, stop)
        assert fired
        assert caught.value is error
        assert paper._rebuild(writer, chain, start, stop) == expected
        assert len(chain.revisions) == count

    paper.owner.call(exercise, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@pytest.mark.parametrize("target", ["first", "middle", "last", "absent"])
def test_observed_ancestry_budget_scans_past_earlier_candidate_and_retries(
    original_paper: PaperRepository, target: str
) -> None:
    """Audited PUBLIC history plus MODEL selector DATA; no native reception/READY grant.

    Removing the per-revision check cannot stop at the second revision. Returning
    the first match early also misses that cut in the first-target case.
    """
    paper = original_paper
    cut = decode_financial(native_source().cut_json.encode("ascii"))
    state = cut.states[0]
    _root, machine, record, order = observed_cases._model_sent_prefix()
    assert record.scope == state.scope
    _evidence, origin_text = observed_cases._model_received_scalar(
        machine, record, order, order.quantity, order.quantity, 0
    )
    origin = loads_strict(origin_text.encode("ascii"))
    assert isinstance(origin, dict)
    genesis = PaperTransition(
        format_version=1,
        scope=state.scope,
        operation_id="PUBLIC-SELECTOR-GENESIS",
        operation="GENESIS",
        input_digest="0" * 64,
        expected_revision=0,
        utc_ns=cut.inputs.utc_ns,
        state=state,
        orders=(),
        fills=(),
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )

    def exercise(writer: WriterConnection) -> None:
        for revision in range(3):
            transition = (
                genesis
                if revision == 0
                else PaperTransition.model_validate(
                    {
                        **{name: getattr(genesis, name) for name in PaperTransition.model_fields},
                        "operation": "MARKET",
                        "operation_id": f"PUBLIC-SELECTOR-{revision}",
                        "expected_revision": revision,
                        "utc_ns": genesis.utc_ns + revision,
                    },
                    strict=True,
                )
            )
            with writer.transaction():
                paper._commit_pending(writer, transition)
        paper._sync(writer, (state.scope,))
        chain = next(iter(paper._chains.values()))
        assert len(chain.revisions) == 3
        index = {"first": 0, "middle": 1, "last": 2}.get(target)
        selected = None if index is None else paper._saved_at(writer, chain, index)
        event_id = "0" * 64 if selected is None else selected.event_id
        payload = {
            "plan_origin_json": canonical_bytes(origin | {"transition_event_id": event_id}).decode(
                "ascii"
            )
        }
        before = read_events(writer, after=0, limit=MAX_EVENT_BATCH)
        error = _BudgetCutError("second ancestry revision")
        fired = False

        def budget() -> None:
            nonlocal fired
            frame = _frame(PaperRepository._primary_observed_saved.__code__)
            if frame is not None and frame.f_locals.get("index") == 1:
                fired = True
                raise error

        with pytest.raises(_BudgetCutError) as caught, writer.read_budget(budget):
            paper._primary_observed_saved(writer, payload)
        assert fired
        assert caught.value is error
        if selected is None:
            with pytest.raises(
                AuditIntegrityError, match="PAPER_PRIMARY_OBSERVED_TRANSITION_ANCESTRY_REQUIRED"
            ):
                paper._primary_observed_saved(writer, payload)
        else:
            assert paper._primary_observed_saved(writer, payload) == selected
        assert read_events(writer, after=0, limit=MAX_EVENT_BATCH) == before
        assert len(chain.revisions) == 3

    paper.owner.call(exercise, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert PAPER_RISK_EVENT_KIND == "PAPER_RISK_PUBLICATION_V2"
