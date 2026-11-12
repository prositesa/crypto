"""Native PAPER PRIMARY effect receiver on the REAL Store, Writer and original producers.

The history is the real one of ``test_native_paper_primary_observed``: an actual MANUAL
PRIMARY, sent and ACKED through the original Source, Engine, records and paper.db Writer,
whose NEW receptions leave VERIFY_ORDER debts. The receiver is exercised only at the store
boundary it is released for: a caller-held Writer FULL on the same paper.db owner. No
startup wiring, Source method or recovery step is touched or claimed here.

Two parts, kept apart on purpose:

* PRODUCT: the real debts are VERIFY_ORDER; every one is refused, nothing is written, and
  every debt stays, inside the FULL, after it, and for the original records/Source reader.
* SYNTHETIC (``synthetic_verify_order_discharge``, a test-only stand-in that is never a
  product capability): because no real debt can complete, the durable row, idempotence,
  rollback, conflict and the enumerator are exercised with the stand-in; restoring the
  product table then proves a row that does not re-verify RAISES and is never skipped.

Each control names the mutant of its subject that turns it RED (lesson 81).
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_primary_observed as primary_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.store.test_paper_primary_effect_completion import (
    synthetic_verify_order_discharge,
)
from trader.execution.engine import ExecStatus
from trader.risk.native_paper import encode_paper_root
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.store.repos.paper_risk import (
    PAPER_PRIMARY_EFFECT_COMPLETION_ACTION,
    PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
    PaperPrimaryEffectRefusedError,
)
from trader.sys.service.paper_primary_effects import (
    PaperPrimaryEffectReceipt,
    complete_primary_effects_pending,
)
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import EffectKind, OrderState

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.risk.native_paper import PaperPrimaryEffectDebt
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper import PaperRepository
    from trader.store.repos.paper_risk import PaperRiskPublication, PaperRiskRepository

initial_inputs = system_cases.initial_inputs
__all__ = ["initial_inputs"]

_Debts = tuple["PaperPrimaryEffectDebt", ...]


class _AbortFullError(Exception):
    """Test-only: abort the caller's FULL after the pending completion rows."""


def _current(
    paper: PaperRepository, writer: WriterConnection
) -> tuple[PaperRiskRepository, PaperRiskPublication]:
    """The journal and its replay-verified head, exactly as ``_native_primary_effects``."""
    paper._sync(writer, paper._financial_scopes)
    journal, publication = paper._risk, paper._risk_publication
    assert journal is not None
    assert publication is not None
    return journal, publication


def _identity(debt: PaperPrimaryEffectDebt) -> dict[str, Any]:
    return {
        "publication_id": debt.publication_id,
        "dispatch_key": debt.dispatch_key,
        "saved_sequence": debt.saved_sequence,
        "event_ordinal": debt.event_ordinal,
    }


def _completion_rows(writer: WriterConnection) -> tuple[int, int]:
    outbox = writer.query(
        "SELECT COUNT(*) FROM event_outbox WHERE kind=?", (PAPER_PRIMARY_EFFECT_COMPLETION_KIND,)
    )
    audit = writer.query(
        "SELECT COUNT(*) FROM audit_log WHERE action=?", (PAPER_PRIMARY_EFFECT_COMPLETION_ACTION,)
    )
    assert type(outbox[0][0]) is int
    assert type(audit[0][0]) is int
    return outbox[0][0], audit[0][0]


def _product_refuses_real_debts(
    paper: PaperRepository, writer: WriterConnection, debts: _Debts
) -> None:
    """PRODUCT part. Mutant: discharge VERIFY_ORDER in the table -> every assert here RED."""
    journal, publication = _current(paper, writer)
    assert journal.primary_effects_pending(writer, publication) == debts
    before = paper._fingerprint(writer)
    with pytest.raises(RepositoryError, match="PAPER_PRIMARY_EFFECT_COMPLETION_CALLER_FULL"):
        journal.complete_primary_effect_pending(writer, publication, **_identity(debts[0]))
    with pytest.raises(RepositoryError, match="PAPER_PRIMARY_EFFECT_COMPLETION_CALLER_FULL"):
        complete_primary_effects_pending(journal, writer, publication)
    with writer.transaction():
        with pytest.raises(PaperPrimaryEffectRefusedError) as caught:
            journal.complete_primary_effect_pending(writer, publication, **_identity(debts[0]))
        refusal = caught.value
        assert (refusal.code, refusal.publication_id, refusal.effect_index, refusal.kind) == (
            "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE",
            debts[0].publication_id,
            0,
            EffectKind.VERIFY_ORDER,
        )
        receipt = complete_primary_effects_pending(journal, writer, publication)
        assert receipt.completed == ()
        assert tuple(
            (item.publication_id, item.dispatch_key, item.saved_sequence, item.event_ordinal)
            for item in receipt.refusals
        ) == tuple(
            (debt.publication_id, debt.dispatch_key, debt.saved_sequence, debt.event_ordinal)
            for debt in debts
        )
        assert {(item.kind, item.code) for item in receipt.refusals} == {
            (EffectKind.VERIFY_ORDER, "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE")
        }
        # The enumerator is query-only and legal inside the FULL; the debts are all there.
        assert journal.primary_effects_pending(writer, publication) == debts
    assert _completion_rows(writer) == (0, 0)
    assert paper._fingerprint(writer) == before
    assert journal.primary_effects_pending(writer, publication) == debts


def _identity_refusals(
    journal: PaperRiskRepository,
    writer: WriterConnection,
    publication: PaperRiskPublication,
    debt: PaperPrimaryEffectDebt,
) -> None:
    """One identity field changed at a time from the complete valid request.

    Mutant: delete one comparison of the re-derived identity -> its case goes RED.
    """
    other = DispatchKey(debt.dispatch_key.intent_id, DispatchPurpose.PRIMARY, 1, 0)
    assert other != debt.dispatch_key
    for field, wrong in (
        ("dispatch_key", other),
        ("saved_sequence", debt.saved_sequence + 1),
        ("event_ordinal", debt.event_ordinal + 1),
    ):
        with pytest.raises(RepositoryConflictError, match="EFFECT_DEBT_IDENTITY_CHANGED"):
            journal.complete_primary_effect_pending(
                writer, publication, **(_identity(debt) | {field: wrong})
            )
    for field, malformed in (
        ("publication_id", "not-a-digest"),
        ("saved_sequence", True),
        ("event_ordinal", "0"),
        ("dispatch_key", (debt.dispatch_key.intent_id, "PRIMARY", 0, 0)),
    ):
        with pytest.raises(RepositoryError, match="PAPER_PRIMARY_EFFECT_DEBT_IDENTITY_REQUIRED"):
            journal.complete_primary_effect_pending(
                writer, publication, **(_identity(debt) | {field: malformed})
            )
    with pytest.raises(AuditIntegrityError, match="PAPER_RISK_REFERENCED_EVENT_MISSING"):
        journal.complete_primary_effect_pending(
            writer, publication, **(_identity(debt) | {"publication_id": "0" * 64})
        )
    # A real publication that owes nothing (the verified head's own parent chain start).
    genesis = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind='PAPER_RISK_PUBLICATION_V2' "
        "ORDER BY seq LIMIT 1"
    )[0][0]
    with pytest.raises(RepositoryConflictError, match="EFFECT_DEBT_IDENTITY_CHANGED"):
        journal.complete_primary_effect_pending(
            writer, publication, **(_identity(debt) | {"publication_id": genesis})
        )


def _aborted_full(
    journal: PaperRiskRepository,
    writer: WriterConnection,
    publication: PaperRiskPublication,
    debts: _Debts,
) -> None:
    with writer.transaction():
        aborted = complete_primary_effects_pending(journal, writer, publication)
        assert tuple(item[0] for item in aborted.completed) == tuple(
            debt.publication_id for debt in debts
        )
        assert aborted.refusals == ()
        assert journal.primary_effects_pending(writer, publication) == ()
        raise _AbortFullError


def _synthetic_rollback_then_completion(
    paper: PaperRepository, writer: WriterConnection, debts: _Debts
) -> PaperPrimaryEffectReceipt:
    """SYNTHETIC part (stand-in active in the caller).

    Mutants: write the row outside the caller's FULL -> the rollback asserts go RED; drop
    the existing-row lookup -> the idempotence row counts go RED; let the enumerator ignore
    completions -> the empty-tuple asserts go RED; let it drop every debt -> the
    last-debt-first asserts go RED.
    """
    journal, publication = _current(paper, writer)
    with pytest.raises(_AbortFullError):
        _aborted_full(journal, writer, publication, debts)
    # ROLLBACK: no row survives and every debt is owed again.
    assert _completion_rows(writer) == (0, 0)
    assert journal.primary_effects_pending(writer, publication) == debts

    with writer.transaction():
        _identity_refusals(journal, writer, publication, debts[-1])
        # No completion order is required: the LAST debt completes while earlier ones stay.
        last = journal.complete_primary_effect_pending(writer, publication, **_identity(debts[-1]))
        assert journal.primary_effects_pending(writer, publication) == debts[:-1]
        receipt = complete_primary_effects_pending(journal, writer, publication)
        assert receipt.refusals == ()
        assert tuple(item[0] for item in receipt.completed) == tuple(
            debt.publication_id for debt in debts[:-1]
        )
        assert journal.primary_effects_pending(writer, publication) == ()
    assert _completion_rows(writer) == (len(debts), len(debts))
    assert journal.primary_effects_pending(writer, publication) == ()

    # Idempotent retry by exact debt identity: the same row ids, no new outbox/audit row.
    with writer.transaction():
        again = tuple(
            journal.complete_primary_effect_pending(writer, publication, **_identity(debt))
            for debt in debts
        )
        assert again == (*(item[1] for item in receipt.completed), last)
        # A request that conflicts with the completed debt's identity is refused.
        with pytest.raises(RepositoryConflictError, match="EFFECT_DEBT_IDENTITY_CHANGED"):
            journal.complete_primary_effect_pending(
                writer,
                publication,
                **(_identity(debts[0]) | {"event_ordinal": debts[0].event_ordinal + 1}),
            )
        assert complete_primary_effects_pending(journal, writer, publication) == (
            PaperPrimaryEffectReceipt((), ())
        )
    assert _completion_rows(writer) == (len(debts), len(debts))
    return PaperPrimaryEffectReceipt((*receipt.completed, (debts[-1].publication_id, last)), ())


def _synthetic_survives_full_replay(
    paper: PaperRepository, writer: WriterConnection, debts: _Debts
) -> None:
    """A full replay (the fingerprint changed) re-verifies every row and stays idempotent."""
    journal, publication = _current(paper, writer)
    assert journal.primary_effects_pending(writer, publication) == ()
    with writer.transaction():
        assert complete_primary_effects_pending(journal, writer, publication) == (
            PaperPrimaryEffectReceipt((), ())
        )
    assert _completion_rows(writer) == (len(debts), len(debts))


def _product_refuses_unverifiable_rows(
    paper: PaperRepository, writer: WriterConnection, debts: _Debts
) -> None:
    """PRODUCT table restored: the committed synthetic rows no longer re-verify.

    They RAISE in the enumerator and refuse a further write; they never shorten or empty
    the tuple. Mutant: skip a row that fails verification -> both raises go RED.
    """
    journal, publication = _current(paper, writer)
    with pytest.raises(AuditIntegrityError, match="PAPER_PRIMARY_EFFECT_COMPLETION_UNVERIFIED"):
        journal.primary_effects_pending(writer, publication)
    with (
        writer.transaction(),
        pytest.raises(AuditIntegrityError, match="PAPER_PRIMARY_EFFECT_COMPLETION_UNVERIFIED"),
    ):
        journal.complete_primary_effect_pending(writer, publication, **_identity(debts[0]))
    assert _completion_rows(writer) == (len(debts), len(debts))


async def _receiver_scenario(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with (
        read_cases._active_case(initial_inputs, monkeypatch) as active,
        system_cases._actual_setting_chain(active, initial_inputs) as actual,
    ):
        original, case = actual.original, active.case
        paper = case.paper

        def deadline() -> int:
            return paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000

        # The original producers, in the order of ``_actual_primary_scenario``.
        intake = await original.intake.evaluate(
            original.intent,
            actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
        )
        assert intake.answer is not None, ("BEFORE_PRIMARY_P4", intake.refusal)
        approval = intake.answer.approval
        assert approval is not None, ("BEFORE_PRIMARY_APPROVAL", intake.answer.verdict)
        approval.verify()
        await primary_cases._complete_original_setting_with_identity_oracles(actual, deadline())
        report = await actual.engine.submit(original.intent, deadline_ns=deadline())
        assert report.status is ExecStatus.RECORDED, (report.status, report.code)
        assert report.order_state is OrderState.ACKED
        debts = await actual.records.pending_primary_effects(deadline_ns=deadline())
        assert debts, "the real NEW receptions must leave VERIFY_ORDER debts"
        assert all(debt.effects for debt in debts)
        assert {effect.kind for debt in debts for effect in debt.effects} == {
            EffectKind.VERIFY_ORDER
        }
        machine = case.owner.machine_snapshot()
        root = encode_paper_root(case.owner._capture_root())

        await paper.owner.run(lambda writer: _product_refuses_real_debts(paper, writer, debts))
        assert await actual.records.pending_primary_effects(deadline_ns=deadline()) == debts
        assert case.owner.machine_snapshot() is machine

        with synthetic_verify_order_discharge(monkeypatch):
            receipt = await paper.owner.run(
                lambda writer: _synthetic_rollback_then_completion(paper, writer, debts)
            )
            assert {item[0] for item in receipt.completed} == {
                debt.publication_id for debt in debts
            }
            await paper.owner.run(
                lambda writer: _synthetic_survives_full_replay(paper, writer, debts)
            )
            # The ORIGINAL committed reader (records -> Source -> _native_primary_effects)
            # sees the same answer with no edit of its own: nothing is owed.
            assert await actual.records.pending_primary_effects(deadline_ns=deadline()) == ()
            # A completion is DATA about a debt: no machine, publication or risk root moved.
            assert case.owner.machine_snapshot() is machine
            assert encode_paper_root(case.owner._capture_root()) == root

        await paper.owner.run(
            lambda writer: _product_refuses_unverifiable_rows(paper, writer, debts)
        )
        assert case.owner.machine_snapshot() is machine
        assert encode_paper_root(case.owner._capture_root()) == root


def test_actual_primary_debts_are_refused_and_synthetic_completion_is_durable_and_reverified(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(_receiver_scenario(initial_inputs, monkeypatch))
