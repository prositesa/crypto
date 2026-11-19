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
* HOSTILE ROWS (``_hostile_rows``): one fact at a time is forged or mutated from a valid
  stand-in completion inside an aborted FULL, and each raises the FIRST refusal the real
  producers reach, from the enumerator and from the write (named separately where the two
  paths differ, read from the source order); the debt tuple never shortens.

NOT POSITIVE ACCEPTANCE (review round 1, finding 7): every real-Writer completion here is
made under the synthetic stand-in, which replaces the discharge subject itself. No product
reservation discharge rule runs on the real Writer, because the original STREAM producer
emits no reservation-only debt at this base (measured in the store test). A no-patch
real-Writer positive, with its rollback and idempotence oracles, is an OPEN requirement:
it needs Root's VERIFY_ORDER decision or a released producer path that yields a fully
dischargeable debt. Until then this piece is HOLD on that missing positive, and every
stand-in row here stays UNQUALIFIED synthetic evidence.

Not producible on this rig (measured, ``_actual_primary_scenario``): the original history
reaches ACKED with ``fills == ()`` and ``cumulative_quantity == 0``, so no real PROTECT_FILL
or terminal (RELEASE_UNFILLED) reception exists here; those rules are covered on the
original E2/H1 calculation in ``tests/unit/store/test_paper_primary_effect_completion.py``.

Each control names the mutant of its subject that turns it RED (lesson 81).
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import sqlite3
import sys
import threading
from contextlib import contextmanager
from copy import copy
from dataclasses import replace
from types import MappingProxyType, MethodType, ModuleType
from typing import TYPE_CHECKING, Any
from weakref import ReferenceType

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.ctl import test_market_loopback_hub as loopback_peer
from tests.unit.service import test_native_paper_fresh_bootstrap as bootstrap_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_primary_observed as primary_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from tests.unit.store.test_paper_primary_effect_completion import (
    synthetic_verify_order_discharge,
)
from trader.execution.engine import ExecStatus
from trader.risk import clock_source as clock_input_source
from trader.risk import engine as risk_engine
from trader.risk import memory_store as clock_owner
from trader.risk import native_paper as native_work
from trader.risk.engine import RiskEngine
from trader.risk.inputs import MarketQuote, NativeStageA, RiskCollector
from trader.risk.memory_store import CashBudgetRejected, Committed, InvalidCommit, Stale, _Root
from trader.risk.native_paper import (
    NativePaperWork,
    NativePaperWorkKind,
    PaperDecisionCalculation,
    PaperExpiryCalculation,
    encode_paper_root,
)
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.repos import risk as risk_repo
from trader.store.repos.base import RepositoryConflictError, RepositoryError, outbox_pending
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_risk import (
    PAPER_PRIMARY_EFFECT_COMPLETION_ACTION,
    PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
    PAPER_RISK_EVENT_KIND,
    PaperPrimaryEffectRefusedError,
    PaperRiskEvent,
    derive_primary_effect_completion,
)
from trader.sys.service import paper_funding as funding_source
from trader.sys.service.paper_primary_effects import (
    PaperPrimaryEffectReceipt,
    complete_primary_effects_pending,
)
from trader_domain import clock as domain_clock
from trader_domain import market_quality as quality_data
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock_service import ClockRefreshResult
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import EffectKind, OrderState
from trader_domain.market_models import HubQuoteStatistics24hRead
from trader_domain.risk_ceilings import PaperNativeGuardFacts
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import AccountState, PaperAccountState
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import canonical_json
from trader_domain.risk_verdict import GateReport, VerdictDecision
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping
    from types import CodeType, FrameType
    from typing import Literal

    from tests.unit.service.test_native_paper_initial_state import InitialCase, InitialInputs
    from trader.risk.native_paper import PaperPrimaryEffectDebt
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_risk import PaperRiskPublication, PaperRiskRepository
    from trader_domain.risk_ports import GateAnswer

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


class _EnumeratorBudgetCutError(Exception):
    """Interrupt only an explicit checkpoint in the original enumerator."""


def _assert_enumerator_budget_cut(
    paper: PaperRepository,
    writer: WriterConnection,
    expected: _Debts,
    phase: Literal["event_rows", "listed", "completed", "remaining", "completion_rows"],
) -> None:
    """Cut one original loop, then require the full same result without any writes.

    The event-row call uses genuine debts. The other calls use the existing,
    explicitly SYNTHETIC completion DATA and do not qualify a discharge rule.
    Removing the named loop's checkpoint must make its expected cut fail: SQL
    budget callbacks have a different immediate caller and cannot satisfy it.
    """
    journal, publication = _current(paper, writer)
    assert journal.primary_effects_pending(writer, publication) == expected
    before = paper._fingerprint(writer)
    error = _EnumeratorBudgetCutError(phase)
    fired = False

    def budget() -> None:
        nonlocal fired
        frame = sys._getframe(2)
        local = frame.f_locals
        hit = False
        if frame.f_code is type(journal).primary_effects_pending.__code__:
            if phase == "event_rows":
                hit = "row" in local and "completed" not in local
            elif phase == "listed":
                hit = "listed" in local and "publication_id" not in local
            elif phase == "completed":
                hit = "publication_id" in local and "pending" not in local
            elif phase == "remaining":
                hit = "pending" in local
        elif frame.f_code is type(journal)._primary_effect_completions.__code__:
            hit = phase == "completion_rows" and "row" in local
        if hit:
            fired = True
            raise error

    with pytest.raises(_EnumeratorBudgetCutError) as caught, writer.read_budget(budget):
        journal.primary_effects_pending(writer, publication)
    assert fired
    assert caught.value is error
    assert journal.primary_effects_pending(writer, publication) == expected
    assert journal._publication is publication
    assert paper._fingerprint(writer) == before


def _product_refuses_real_debts(
    paper: PaperRepository, writer: WriterConnection, debts: _Debts
) -> None:
    """PRODUCT part. Mutant: discharge VERIFY_ORDER in the table -> every assert here RED."""
    journal, publication = _current(paper, writer)
    assert journal.primary_effects_pending(writer, publication) == debts
    _assert_enumerator_budget_cut(paper, writer, debts, "event_rows")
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
        _assert_enumerator_budget_cut(paper, writer, debts[:-1], "listed")
        _assert_enumerator_budget_cut(paper, writer, debts[:-1], "completed")
        _assert_enumerator_budget_cut(paper, writer, debts[:-1], "remaining")
        _assert_enumerator_budget_cut(paper, writer, debts[:-1], "completion_rows")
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


_PAPER = RiskBook.PAPER
_SYSTEM = AuditContext("SYSTEM", "paper.risk", _PAPER)


def _forge(  # noqa: PLR0913 - one explicit hostile fact per keyword
    journal: PaperRiskRepository,
    writer: WriterConnection,
    debt: PaperPrimaryEffectDebt,
    *,
    action: str = PAPER_PRIMARY_EFFECT_COMPLETION_ACTION,
    context: AuditContext = _SYSTEM,
    risk_record_hash: str | None = None,
    payload_change: dict[str, object] | None = None,
    audit_change: dict[str, object] | None = None,
) -> str:
    """Append ONE completion row through the original audit/outbox helpers.

    The payload is the stand-in derivation of ``debt``'s own publication, changed only by
    the named hostile fact. Test-only; the product write is never bypassed elsewhere.
    """
    origin = journal._event(writer, debt.publication_id)
    value = PaperRiskEvent.from_bytes(canonical_bytes(origin.payload))
    derived = derive_primary_effect_completion(origin.event_id, origin.audit_sequence, value)
    payload = loads_strict(derived.to_bytes())
    assert isinstance(payload, dict)
    payload |= payload_change or {}
    audit = AuditLog(writer, journal.owner.clock).append_pending(
        action, payload | (audit_change or {}), context, risk_record_hash=risk_record_hash
    )
    return outbox_pending(
        writer,
        journal.owner.clock,
        context,
        PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
        payload,
        audit.sequence,
    )


def _event_of_other_kind(writer: WriterConnection) -> str:
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind NOT IN (?,?) ORDER BY seq LIMIT 1",
        (PAPER_RISK_EVENT_KIND, PAPER_PRIMARY_EFFECT_COMPLETION_KIND),
    )
    assert len(rows) == 1
    assert type(rows[0][0]) is str
    return rows[0][0]


def _first_publication_without_debt(writer: WriterConnection, debts: _Debts) -> str:
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq", (PAPER_RISK_EVENT_KIND,)
    )
    owed = {debt.publication_id for debt in debts}
    found = [row[0] for row in rows if type(row[0]) is str and row[0] not in owed]
    assert found
    return found[0]


def _mutate_in_place(
    journal: PaperRiskRepository, writer: WriterConnection, debt: PaperPrimaryEffectDebt
) -> None:
    """Lesson 62: prove the append-only trigger refuses, then the E4 media-fault pattern.

    The outbox row's payload, hash and id are changed coherently (so the original outbox
    reader accepts the row) while its audit row keeps the original payload; the exact
    captured trigger definition is restored inside the same FULL.
    """
    event_id = _forge(journal, writer, debt)
    schema = writer.query(
        "SELECT sql FROM sqlite_master WHERE type='trigger' AND name='event_outbox_no_update'"
    )
    assert len(schema) == 1
    definition = schema[0][0]
    assert type(definition) is str
    row = journal._event(writer, event_id)
    rows = loads_strict(str(row.payload["discharges_json"]).encode("ascii"))
    assert isinstance(rows, list)
    first = rows[0]
    assert isinstance(first, dict)
    changed = canonical_bytes([first | {"units": "1/1"}, *rows[1:]]).decode("ascii")
    forged = row.payload | {"discharges_json": changed}
    body = canonical_json(forged)
    digest = hashlib.sha256(body.encode("ascii")).hexdigest()
    new_id = hashlib.sha256(
        canonical_json(
            {"kind": row.kind, "audit_seq": row.audit_sequence, "payload_hash": digest}
        ).encode("ascii")
    ).hexdigest()
    statement = "UPDATE event_outbox SET payload_json=?, payload_hash=?, event_id=? WHERE seq=?"
    with pytest.raises(sqlite3.IntegrityError, match="append-only row"):
        writer.execute(statement, (body, digest, new_id, row.sequence))
    # WriterAuthorizer (src/trader/store/authorizer.py) denies only audit_log UPDATE/DELETE,
    # DETACH, foreign ATTACH, forbidden functions and guarded PRAGMAs: trigger DDL is allowed,
    # as in the same pattern on the paper Writer in tests/unit/paper/test_financial_restart.py.
    writer.execute("DROP TRIGGER event_outbox_no_update")
    try:
        writer.execute(statement, (body, digest, new_id, row.sequence))
    finally:
        writer.execute(definition)
    restored = writer.query(
        "SELECT sql FROM sqlite_master WHERE type='trigger' AND name='event_outbox_no_update'"
    )
    assert restored == [(definition,)]
    # The audit row keeps the original payload, so the ORIGINAL outbox reader refuses the
    # coherently changed row first (events.py read_events), before any completion check.
    assert writer.query("SELECT payload_json FROM event_outbox WHERE seq=?", (row.sequence,)) == [
        (body,)
    ]
    assert forged != row.payload
    with pytest.raises(AuditIntegrityError, match=r"^OUTBOX_AUDIT_BINDING_CHANGED$"):
        journal._event(writer, new_id)


def _forge_risk_record(
    journal: PaperRiskRepository, writer: WriterConnection, debt: PaperPrimaryEffectDebt
) -> None:
    """A completion audit row that names a risk record hash: ONE owner column changed.

    ``audit_log.risk_record_hash`` is UNIQUE (0002_paper.sql), so the value is fresh and
    asserted absent; ``risk._head`` then returns it, which the write path's earlier
    ``check_complete`` refuses (``_head`` reads the latest non-null hash, risk.py).
    """
    forged = hashlib.sha256(b"test-only forged completion risk record").hexdigest()
    assert writer.query("SELECT COUNT(*) FROM audit_log WHERE risk_record_hash=?", (forged,)) == [
        (0,)
    ]
    assert risk_repo._head(writer) != forged
    _forge(journal, writer, debt, risk_record_hash=forged)
    assert risk_repo._head(writer) == forged


_HostileCase = tuple[str, "Callable[[PaperRiskRepository, WriterConnection], None]", str, str]


def _hostile_cases(debts: _Debts) -> tuple[_HostileCase, ...]:
    """(name, forge, enumerator code, write code). Each forge changes ONE fact.

    The codes are the FIRST refusal each real path reaches, read from the producers'
    order (golden rule 5): the enumerator reads every completion row through the original
    outbox reader (``read_events``) and then the shared pure check; the write runs
    ``check_complete`` before it reads any completion row.

    Mutants, each turning its case RED (the forged row would verify, so the enumerator
    returns a shortened tuple and the write returns instead of raising):
    owner/action|actor|component|book -> drop the exact audit owner tuple check in
    ``check_primary_effect_completion`` (both paths RED);
    owner/risk-record -> the same mutant turns the ENUMERATOR RED; on the write path that
    owner column is masked by the earlier ``check_complete``
    (PAPER_NATIVE_UNPUBLISHED_RISK_HISTORY), an equivalent mutant there (lesson 46), so the
    write asserts that actual first refusal;
    audit-payload, in-place -> NOT the ``audit_payload != row.payload`` join: on the DB path
    the original reader refuses first with OUTBOX_AUDIT_BINDING_CHANGED, so that join is an
    equivalent guard here and its live control is the pure DATA replay test in
    tests/unit/store/test_paper_primary_effect_completion.py; the mutant that turns these
    two cases RED is dropping the audit binding in ``read_events`` (outside this piece);
    duplicate -> drop the DUPLICATED check in ``check_primary_effect_completions``;
    non-debt -> catch and skip an unverified row instead of raising;
    other-kind -> drop the ``debt.kind`` check (the row then raises UNVERIFIED instead).
    """
    debt = debts[-1]
    owner = "PAPER_PRIMARY_EFFECT_COMPLETION_AUDIT_OWNER_CHANGED"
    binding = r"^OUTBOX_AUDIT_BINDING_CHANGED$"

    def forged(**change: Any) -> Callable[[PaperRiskRepository, WriterConnection], None]:
        def forge(journal: PaperRiskRepository, writer: WriterConnection) -> None:
            _forge(journal, writer, debt, **change)

        return forge

    def in_place(journal: PaperRiskRepository, writer: WriterConnection) -> None:
        _mutate_in_place(journal, writer, debt)

    def risk_record(journal: PaperRiskRepository, writer: WriterConnection) -> None:
        _forge_risk_record(journal, writer, debt)

    def twice(journal: PaperRiskRepository, writer: WriterConnection) -> None:
        _forge(journal, writer, debt)
        _forge(journal, writer, debt)

    def non_debt(journal: PaperRiskRepository, writer: WriterConnection) -> None:
        change: dict[str, object] = {
            "publication_id": _first_publication_without_debt(writer, debts)
        }
        _forge(journal, writer, debt, payload_change=change)

    def other_kind(journal: PaperRiskRepository, writer: WriterConnection) -> None:
        change: dict[str, object] = {"publication_id": _event_of_other_kind(writer)}
        _forge(journal, writer, debt, payload_change=change)

    duplicated = "PAPER_PRIMARY_EFFECT_COMPLETION_DUPLICATED"
    unverified = "PAPER_PRIMARY_EFFECT_COMPLETION_UNVERIFIED"
    outbox = "PAPER_PRIMARY_EFFECT_COMPLETION_OUTBOX_CHANGED"
    return (
        ("owner/action", forged(action="PAPER_PRIMARY_EFFECT_COMPLETION_FORGED"), owner, owner),
        (
            "owner/actor",
            forged(context=AuditContext("HUMAN", "paper.risk", _PAPER)),
            owner,
            owner,
        ),
        (
            "owner/component",
            forged(context=AuditContext("SYSTEM", "paper.x", _PAPER)),
            owner,
            owner,
        ),
        ("owner/book", forged(context=AuditContext("SYSTEM", "paper.risk")), owner, owner),
        ("owner/risk-record", risk_record, owner, "PAPER_NATIVE_UNPUBLISHED_RISK_HISTORY"),
        (
            "audit-payload",
            forged(audit_change={"saved_sequence": debt.saved_sequence + 1}),
            binding,
            binding,
        ),
        ("in-place", in_place, binding, binding),
        ("duplicate", twice, duplicated, duplicated),
        ("non-debt", non_debt, unverified, unverified),
        ("other-kind", other_kind, outbox, outbox),
    )


def _hostile_full(
    journal: PaperRiskRepository,
    writer: WriterConnection,
    publication: PaperRiskPublication,
    other: PaperPrimaryEffectDebt,
    case: _HostileCase,
) -> None:
    """ONE hostile fact inside one FULL that is always aborted (rolled back)."""
    name, forge, enumerator_code, write_code = case
    with writer.transaction():
        forge(journal, writer)
        with pytest.raises(AuditIntegrityError, match=enumerator_code):
            journal.primary_effects_pending(writer, publication)
        with pytest.raises(AuditIntegrityError, match=write_code):
            journal.complete_primary_effect_pending(writer, publication, **_identity(other))
        raise _AbortFullError(name)


def _hostile_rows(paper: PaperRepository, writer: WriterConnection, debts: _Debts) -> None:
    """SYNTHETIC rows (stand-in active), each case in its own aborted FULL.

    Every case raises its first real refusal from ``primary_effects_pending`` and from
    ``complete_primary_effect_pending`` (for another debt identity); after the abort no row
    survives, the trigger definition is the captured one and every debt is still owed.
    """
    journal, publication = _current(paper, writer)
    trigger = writer.query(
        "SELECT sql FROM sqlite_master WHERE type='trigger' AND name='event_outbox_no_update'"
    )
    assert len(trigger) == 1
    for case in _hostile_cases(debts):
        name = case[0]
        with pytest.raises(_AbortFullError, match=name):
            _hostile_full(journal, writer, publication, debts[0], case)
        assert _completion_rows(writer) == (0, 0), name
        assert journal.primary_effects_pending(writer, publication) == debts, name
        assert (
            writer.query(
                "SELECT sql FROM sqlite_master WHERE type='trigger' "
                "AND name='event_outbox_no_update'"
            )
            == trigger
        ), name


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
            await paper.owner.run(lambda writer: _hostile_rows(paper, writer, debts))
            assert await actual.records.pending_primary_effects(deadline_ns=deadline()) == debts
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
    with (
        _observe_original_lifetime_refusal(),
        _observe_original_evaluate_fault(),
        _observe_original_stale_refusal(),
    ):
        asyncio.run(_receiver_scenario(initial_inputs, monkeypatch))


@contextmanager
def _observe_original_lifetime_refusal() -> Iterator[None]:
    """Finite DATA at the original failing branch; no changed guard, task or root.

    LINE is local to the one original check code. Only the exact refusal line
    reads ephemeral locals, retaining booleans and fixed labels, never frames.
    This is failure diagnosis, not performance or acceptance evidence.
    """
    original = NativePaperWork.check
    code = original.__code__
    source, first = inspect.getsourcelines(original)
    matches = [
        first + index
        for index, line in enumerate(source)
        if 'raise InvalidCommit("native PAPER operation lifetime/root/task changed")' in line
    ]
    assert len(matches) == 1
    target_line = matches[0]
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    rows: list[dict[str, object]] = []
    observation_failed = False
    overflow = False

    def observed(actual: CodeType, line: int) -> None:
        nonlocal observation_failed, overflow
        if actual is not code or line != target_line:
            return
        if len(rows) >= 8:
            overflow = True
            return
        try:
            local = sys._getframe(1).f_locals
            work, owner = local["self"], local["self"]._owner
            accounted = work._accounted_root
            expected = work._before if accounted is None else accounted
            current = local.get("current")
            result = (
                parent.f_locals.get("result")
                if (parent := sys._getframe(1).f_back) is not None
                else None
            )
            kind = next(
                label
                for value, label in (
                    (NativePaperWorkKind.READ, "READ"),
                    (NativePaperWorkKind.DECISION, "DECISION"),
                    (NativePaperWorkKind.EXPIRY, "EXPIRY"),
                    (NativePaperWorkKind.STATE, "STATE"),
                    (NativePaperWorkKind.ENTRY, "ENTRY"),
                    (NativePaperWorkKind.JOURNAL, "JOURNAL"),
                    (NativePaperWorkKind.SYSTEM, "SYSTEM"),
                )
                if work._kind is value
            )
            rows.append(
                {
                    "kind": kind,
                    "exact_work": type(work) is NativePaperWork,
                    "consumed": work._consumed is True,
                    "owner_closed": owner._closed is True,
                    "same_backend": owner._store is work._backend,
                    "same_configuration": owner._configuration is work._config,
                    "same_clock": owner._store._clock is work._clock,
                    "same_controller": owner._clock_controller is work._controller,
                    "same_controller_clock": work._controller._clock is work._clock,
                    "accounted": accounted is not None,
                    "physical_commit_present": work._physical_commit is not None,
                    "caller_result_is_expiry": type(result) is PaperExpiryCalculation,
                    "caller_expiry_has_no_successor": result.after is None
                    if type(result) is PaperExpiryCalculation
                    else None,
                    "caller_expiry_has_no_step": result.step is None
                    if type(result) is PaperExpiryCalculation
                    else None,
                    "caller": local["caller"],
                    "same_task": asyncio.current_task() is work._task if local["caller"] else None,
                    "current_was_read": "current" in local,
                    "same_root": current is expected,
                    "same_head": current.head == expected.head if current is not None else None,
                    "same_root_fields": {
                        name: getattr(current, name) is getattr(expected, name)
                        for name in ("books", "receipts", "contexts", "records", "clock", "market")
                    }
                    if current is not None
                    else None,
                    "same_market_fields": {
                        name: getattr(current.market, name) is getattr(expected.market, name)
                        for name in ("governing", "observations", "fences", "native_quality")
                    }
                    if current is not None
                    and current.market is not None
                    and expected.market is not None
                    else None,
                    "same_market_observation_fields": {
                        name: getattr(current.market.observations, name)
                        is getattr(expected.market.observations, name)
                        for name in (
                            "source",
                            "quality_policy",
                            "book_policy",
                            "listings",
                            "schedule",
                            "instruments",
                            "connections",
                            "books",
                            "series",
                            "watched",
                            "quality",
                            "legacy_verdicts",
                            "legacy_global",
                            "last_invalidation",
                            "store_epoch",
                            "series_source",
                            "risk_listings",
                        )
                    }
                    if current is not None
                    and current.market is not None
                    and expected.market is not None
                    else None,
                }
            )
        except Exception:  # noqa: BLE001 -- Observation must not replace the original rejection.
            observation_failed = True

    monitor.use_tool_id(tool, "original-paper-lifetime-refusal")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.get_local_events(tool, code) == 0
        assert monitor.register_callback(tool, monitor.events.LINE, observed) is None
        monitor.set_local_events(tool, code, monitor.events.LINE)
        yield
    finally:
        subject_error = sys.exception()
        try:
            monitor.set_local_events(tool, code, 0)
            monitor.register_callback(tool, monitor.events.LINE, None)
            assert monitor.get_events(tool) == 0
            assert monitor.get_local_events(tool, code) == 0
            monitor.free_tool_id(tool)
            assert tuple(monitor.get_tool(index) for index in range(6)) == before
            sys.stdout.write(
                "ORIGINAL_WORK_LIFETIME "
                + json.dumps(
                    {
                        "rows": rows,
                        "observation_failed": observation_failed,
                        "overflow": overflow,
                        "retired": True,
                        "scope": "DIAGNOSTIC_NOT_PERFORMANCE_OR_ACCEPTANCE",
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        except Exception:  # Preserve the exact scenario failure on output/retirement failure.
            if subject_error is None:
                raise


def test_genuine_noop_expiry_keeps_ledger_without_issuing_native_work(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Removing the original-math preflight makes the actual issue count nonzero."""

    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            snapshot = case.owner.read(RiskBook.PAPER)
            assert snapshot is not None
            assert not snapshot.ledger.items
            census = await physical_census(case)
            digest = case.owner._digest
            original = NativePaperWork.__init__
            code = original.__code__
            monitor = sys.monitoring
            tools = tuple(monitor.get_tool(index) for index in range(6))
            tool = next(index for index, name in enumerate(tools) if name is None)
            calls = 0

            def entered(actual: CodeType, _offset: int) -> None:
                nonlocal calls
                assert actual is code
                calls += 1

            monitor.use_tool_id(tool, "genuine-noop-expiry-native-work")
            try:
                assert monitor.get_events(tool) == 0
                assert monitor.get_local_events(tool, code) == 0
                assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
                monitor.set_local_events(tool, code, monitor.events.PY_START)
                assert await case.owner.expire_due_async(RiskBook.PAPER) is None
            finally:
                monitor.set_local_events(tool, code, 0)
                monitor.register_callback(tool, monitor.events.PY_START, None)
                monitor.free_tool_id(tool)
                assert NativePaperWork.__init__ is original
                assert tuple(monitor.get_tool(index) for index in range(6)) == tools
            assert calls == 0
            assert not case.owner._closed
            assert not case.owner._works
            assert not case.owner._expiry_cuts
            current = case.owner.read(RiskBook.PAPER)
            assert current is not None
            assert current.stamp == snapshot.stamp
            assert current.ledger == snapshot.ledger
            assert case.owner._digest == digest
            source = await case.owner.capture_source_async(current.stamp)
            assert source.reservation_ledger == snapshot.ledger
            assert await physical_census(case) == census

    asyncio.run(scenario())


def _retire_stale_monitor(
    tool: int, code: CodeType, before: tuple[str | None, ...], original: Callable[..., object]
) -> None:
    monitor = sys.monitoring
    monitor.set_local_events(tool, code, 0)
    monitor.register_callback(tool, monitor.events.PY_START, None)
    monitor.register_callback(tool, monitor.events.PY_RETURN, None)
    monitor.free_tool_id(tool)
    assert PaperRepository._publish_native_decision is original
    assert tuple(monitor.get_tool(index) for index in range(6)) == before


@contextmanager
def _genuine_decision_stale_gates() -> Iterator[
    tuple[
        asyncio.Event,
        threading.Event,
        asyncio.Event,
        threading.Event,
        asyncio.Event,
        threading.Event,
        list[NativePaperWork],
        list[tuple[NativePaperWork, object]],
    ]
]:
    """Observe original first DECISION entry, its no-FULL return, then original FULL."""
    original = PaperRepository._publish_native_decision
    code, monitor = original.__code__, sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    loop = asyncio.get_running_loop()
    entered, stale_returned, full_returned = asyncio.Event(), asyncio.Event(), asyncio.Event()
    start, stale, full = threading.Event(), threading.Event(), threading.Event()
    selected: list[NativePaperWork] = []
    returns: list[tuple[NativePaperWork, object]] = []

    def started(actual: CodeType, _offset: int) -> None:
        assert actual is code
        work = sys._getframe(1).f_locals["work"]
        if (
            type(work) is NativePaperWork
            and work._kind is NativePaperWorkKind.DECISION
            and not selected
        ):
            selected.append(work)
            loop.call_soon_threadsafe(entered.set)
            assert start.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), (
                "bounded original entry gate expired"
            )

    def returned(actual: CodeType, _offset: int, value: object) -> None:
        assert actual is code
        work = sys._getframe(1).f_locals["work"]
        if type(work) is not NativePaperWork or work._kind is not NativePaperWorkKind.DECISION:
            return
        assert len(returns) < 8, "bounded original decision return census exceeded"
        returns.append((work, value))
        if selected and work is selected[0]:
            loop.call_soon_threadsafe(stale_returned.set)
            assert stale.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), (
                "bounded original Stale gate expired"
            )
        elif (
            type(value) is PaperDecisionCalculation
            and value.after is not None
            and not full.is_set()
        ):
            loop.call_soon_threadsafe(full_returned.set)
            assert full.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), (
                "bounded original FULL gate expired"
            )

    monitor.use_tool_id(tool, "genuine-prewrite-stale-and-current-full")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.get_local_events(tool, code) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield entered, start, stale_returned, stale, full_returned, full, selected, returns
    finally:
        subject_error = sys.exception()
        start.set()
        stale.set()
        full.set()
        try:
            _retire_stale_monitor(tool, code, before, original)
        except Exception:
            if subject_error is None:
                raise


def _actual_stale_financial_refusals(
    work: NativePaperWork, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, current = work._owner, work._owner._capture_root()
    changes = (
        replace(current, head="f" * 64 if current.head != "f" * 64 else "e" * 64),
        replace(current, books=MappingProxyType(dict(current.books))),
        replace(current, receipts=MappingProxyType(dict(current.receipts))),
        replace(current, contexts=MappingProxyType(dict(current.contexts))),
        replace(current, records=(*current.records, b"unissued-record")),
        replace(current, clock=replace(current.clock)),
    )
    for changed in changes:
        with monkeypatch.context() as patch:
            patch.setattr(owner, "_root", changed)
            with pytest.raises(InvalidCommit) as rejected:
                work.check_prewrite()
            assert type(rejected.value) is InvalidCommit
        assert work.check_prewrite() is True


def _actual_clock_publication_data_refusals(work: NativePaperWork) -> None:
    controller, owner = (work._controller, work._owner)
    current = owner._capture_root()
    require = clock_owner._require_owned_clock_publication
    own = object.__getattribute__(controller, "__dict__")
    origin = own["_publication_origin"]
    copied = MethodType(origin.__func__, origin.__self__)
    assert require(controller, owner, current.clock) is True
    assert require(controller, owner, replace(current.clock)) is False
    assert (
        require(controller, owner, replace(current.clock, snapshot=replace(current.clock.snapshot)))
        is False
    )
    with pytest.raises(InvalidCommit):
        require(controller, object(), current.clock)
    assert type(origin) is MethodType
    with pytest.raises(InvalidCommit, match="not a callable operation"):
        origin()
    assert copied is not origin
    with pytest.raises(InvalidCommit):
        require(copy(controller), owner, current.clock)
    if current.clock is not work._before.clock:
        assert require(controller, owner, work._before.clock) is False
    registry = inspect.getclosurevars(require).nonlocals["records"]
    row = registry[controller]
    assert len(row) == 2
    assert type(row[0]) is ReferenceType
    assert row[0]() is origin
    assert row[1] is current.clock


async def _advance_genuine_stale_metadata(
    actual: system_cases._ActualSettingChain,
    case: InitialCase,
    work: NativePaperWork,
    metadata_change: str,
    monkeypatch: pytest.MonkeyPatch,
    *,
    negative_controls: bool = True,
) -> None:
    if metadata_change == "quality":
        _advance_original_decision_quality(actual, work)
    else:
        await _advance_original_decision_clock(
            case, metadata_change, monkeypatch, work, negative_controls=negative_controls
        )
    current, before = (case.owner._capture_root(), work._before)
    assert current is not before
    assert current.head == before.head
    assert (current.clock is before.clock) is (metadata_change == "quality")
    assert all(
        getattr(current, name) is getattr(before, name)
        for name in ("books", "receipts", "contexts", "records")
    )


async def _restore_invalidated_clock_before_recollection(
    case: InitialCase, work: NativePaperWork, result: PaperDecisionCalculation, metadata_change: str
) -> None:
    if metadata_change == "invalidate":
        calibrated = await case.clock.service.calibrate_adapter()
        assert calibrated.usable_for_signing
        assert work.check_returned(result, caller=False) is True


def _actual_clock_prober_refusals(work: NativePaperWork, monkeypatch: pytest.MonkeyPatch) -> None:
    prober = object.__getattribute__(work._controller, "__dict__")["_prober"]
    own = object.__getattribute__(prober, "__dict__")
    calls: list[str] = []

    class Donor:
        def __getattribute__(self, name: str) -> object:
            calls.append(name)
            raise AssertionError("donated prober Clock/getter executed")

    for name in ("_clock", "_policy", "probe_once_async", "_probe_start"):
        with monkeypatch.context() as patch:
            patch.setitem(own, name, Donor())
            with pytest.raises(InvalidCommit):
                work.check_prewrite()
        assert work.check_prewrite() is True
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, clock_owner.__name__, ModuleType(clock_owner.__name__))
        with pytest.raises(InvalidCommit):
            work.check_prewrite()
    assert work.check_prewrite() is True
    assert calls == []


def _actual_clock_publication_refusals(
    work: NativePaperWork, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An actual original Work rejects copied/foreign/donated provenance before getters."""
    _actual_clock_publication_data_refusals(work)
    _actual_clock_prober_refusals(work, monkeypatch)
    controller, owner = (work._controller, work._owner)
    current = owner._capture_root()
    require = clock_owner._require_owned_clock_publication
    own = object.__getattribute__(controller, "__dict__")
    origin = own["_publication_origin"]
    copied = MethodType(origin.__func__, origin.__self__)
    calls: list[str] = []

    class Donor:
        def __getattribute__(self, name: str) -> object:
            calls.append(name)
            raise AssertionError("donated Clock provenance getter executed")

    def donated(*_args: object, **_kwargs: object) -> bool:
        calls.append("call")
        raise AssertionError("donated Clock provenance operation executed")

    for value in (copied, Donor()):
        with monkeypatch.context() as patch:
            patch.setitem(own, "_publication_origin", value)
            with pytest.raises(InvalidCommit):
                work.check_prewrite()
            with pytest.raises(InvalidCommit):
                require(controller, owner, current.clock)
        assert own["_publication_origin"] is origin
        assert work.check_prewrite() is True
    for name in ("_repository", "_source", "_clock", "_time_source", "_policy", "_prober"):
        with monkeypatch.context() as patch:
            patch.setitem(own, name, Donor())
            with pytest.raises(InvalidCommit):
                work.check_prewrite()
        assert work.check_prewrite() is True
    for name in ("probe_once", "invalidate", "capture"):
        assert name not in own
        with monkeypatch.context() as patch:
            patch.setitem(own, name, donated)
            with pytest.raises(InvalidCommit):
                work.check_prewrite()
        assert name not in own
        assert work.check_prewrite() is True
    targets = (
        (clock_owner, "_require_owned_clock_publication"),
        (native_work, "_require_owned_clock_publication"),
        (type(controller), "probe_once"),
        (clock_owner, "_new_clock_snapshot"),
    )
    for target, name in targets:
        with monkeypatch.context() as patch:
            patch.setattr(target, name, donated)
            with pytest.raises(InvalidCommit):
                work.check_prewrite()
        assert work.check_prewrite() is True
    with monkeypatch.context() as patch:
        patch.setattr(type(current.clock), "snapshot", property(lambda _value: donated()))
        with pytest.raises(InvalidCommit):
            work.check_prewrite()
    assert work.check_prewrite() is True
    assert calls == []


async def _actual_original_supplier_callback_controls(
    case: InitialCase, work: NativePaperWork, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Compatible Clock/provider own-method donors cannot bypass direct controller probing."""
    controller = case.owner.clock_source()
    before = case.owner._capture_root()
    calls: list[str] = []
    targets = (
        (controller._clock, ("monotonic_ns", "now_utc_ns", "now_utc")),
        (controller._time_source, ("server_time_ms",)),
    )
    for supplier, names in targets:
        own = object.__getattribute__(supplier, "__dict__")
        for name in names:
            original = getattr(supplier, name)

            def donated(
                *args: Any, _name: str = name, _original: Any = original, **kwargs: Any
            ) -> Any:
                calls.append(_name)
                return _original(*args, **kwargs)

            with monkeypatch.context() as patch:
                patch.setitem(own, name, donated)
                with pytest.raises(InvalidCommit):
                    work.check_prewrite()
                with pytest.raises(InvalidCommit):
                    await controller.probe_once()
            assert calls == []
            assert case.owner._capture_root() is before
            assert name not in own
    assert work._physical_commit is None


@contextmanager
def _global_control_events(tool: int, events: int) -> Iterator[None]:
    """Only the leased test tool observes non-local events; restore its exact mask."""
    monitor = sys.monitoring
    before = monitor.get_events(tool)
    try:
        monitor.set_events(tool, before | events)
        yield
    finally:
        subject_error = sys.exception()
        try:
            monitor.set_events(tool, before)
            assert monitor.get_events(tool) == before
        except Exception as cleanup:
            if subject_error is None:
                raise
            subject_error.add_note("STALE_CONTROL_GLOBAL_MASK_SECONDARY:" + type(cleanup).__name__)


@contextmanager
def _damage_clock_after_actual_source_await(
    controller: clock_owner.OwnedClockController, monkeypatch: pytest.MonkeyPatch
) -> Iterator[dict[str, Any]]:
    """Hostile test mutation at the actual source return, retired after the actual refusal."""
    callback = controller._time_source.server_time_ms
    assert type(callback) is MethodType
    original = callback.__func__
    checker = clock_owner._require_owned_clock_callbacks
    code, check_code, monitor = original.__code__, checker.__code__, sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(before) if value is None)
    own = object.__getattribute__(controller._clock, "__dict__")
    saved = controller._clock.now_utc_ns
    calls: list[str] = []
    facts: dict[str, Any] = {"returned": False, "refused": False, "calls": calls}

    def donated() -> int:
        calls.append("clock")
        return saved()

    with monkeypatch.context() as patch:

        def returned(actual: CodeType, _offset: int, _value: object) -> None:
            if actual is code and not facts["returned"]:
                facts["returned"] = True
                patch.setitem(own, "now_utc_ns", donated)

        def raised(actual: CodeType, _offset: int, error: BaseException) -> None:
            if actual is check_code and facts["returned"] and type(error) is InvalidCommit:
                facts["refused"] = True
                # The real original guard has already refused. Restore before
                # original physical cleanup, keeping that exact error intact.
                patch.undo()

        monitor.use_tool_id(tool, "clock-source-after-await-donor0")
        try:
            assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
            assert monitor.register_callback(tool, monitor.events.RAISE, raised) is None
            monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
            with _global_control_events(tool, monitor.events.RAISE):
                yield facts
        finally:
            monitor.set_local_events(tool, code, 0)
            assert monitor.get_local_events(tool, check_code) == 0
            monitor.register_callback(tool, monitor.events.PY_RETURN, None)
            monitor.register_callback(tool, monitor.events.RAISE, None)
            monitor.free_tool_id(tool)
            patch.undo()
            assert type(controller._time_source).server_time_ms is original
            assert clock_owner._require_owned_clock_callbacks is checker
            assert tuple(monitor.get_tool(index) for index in range(6)) == before


async def _actual_after_await_clock_callback_refusal(
    case: InitialCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = case.owner._capture_root()
    with (
        _damage_clock_after_actual_source_await(case.owner.clock_source(), monkeypatch) as facts,
        pytest.raises(InvalidCommit),
    ):
        await case.clock.service.refresh_once()
    assert facts == {"returned": True, "refused": True, "calls": []}
    assert case.owner._capture_root() is before


async def _actual_provider_sync_cofactor_refusals(
    case: InitialCase, work: NativePaperWork, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same genuine provider rejects nested callback and copied-origin donors before use."""
    controller = case.owner.clock_source()
    provider = case.clock._provider
    assert provider is controller._time_source
    own = object.__getattribute__(provider, "__dict__")
    binding = own["_provider_binding"]
    assert type(binding) is MethodType
    carrier_values = binding.__self__
    assert type(carrier_values) is tuple
    _owner, sync, metered, market, client, _clock, _window, transport, *_remaining = carrier_values
    before = case.owner._capture_root()
    original_server = type(provider).server_time_ms
    calls: list[str] = []
    targets = (
        (provider, ("server_time_ms", "begin", "activate", "end")),
        (sync, ("server_time_ms",)),
        (metered, ("fetch_server_time", "_note")),
        (market, ("fetch_server_time", "_get", "_whole")),
        (client, ("get", "_send", "_interpret")),
        (transport, ("send",)),
    )
    for target, names in targets:
        target_own = object.__getattribute__(target, "__dict__")
        for name in names:
            assert name not in target_own
            original = getattr(target, name)

            def donated(
                *args: Any, _name: str = name, _original: Any = original, **kwargs: Any
            ) -> Any:
                calls.append(_name)
                return _original(*args, **kwargs)

            with monkeypatch.context() as patch:
                patch.setitem(target_own, name, donated)
                with pytest.raises(InvalidCommit):
                    await original_server(provider)
            assert name not in target_own
            assert calls == []
            assert case.owner._capture_root() is before
    for name in ("_provider_origin", "_provider_binding"):
        origin = own[name]
        assert type(origin) is MethodType
        copied = MethodType(origin.__func__, origin.__self__)
        assert copied is not origin
        with monkeypatch.context() as patch:
            patch.setitem(own, name, copied)
            with pytest.raises(InvalidCommit):
                await original_server(provider)
        assert own[name] is origin
        assert case.owner._capture_root() is before
    with pytest.raises(InvalidCommit):
        await original_server(copy(provider))
    assert case.owner._capture_root() is before
    assert calls == []
    assert work._physical_commit is None


def _retire_actual_calibration_monitor(tool: int, code: CodeType, check_code: CodeType) -> None:
    monitor = sys.monitoring
    monitor.set_local_events(tool, code, 0)
    assert monitor.get_local_events(tool, check_code) == 0
    monitor.register_callback(tool, monitor.events.PY_START, None)
    monitor.register_callback(tool, monitor.events.RAISE, None)
    monitor.free_tool_id(tool)


@contextmanager
def _damage_original_calibration_probe(
    case: InitialCase, monkeypatch: pytest.MonkeyPatch
) -> Iterator[dict[str, Any]]:
    """A real original local factory produces the probe; hostile controls never nominate one."""
    provider = case.clock._provider
    original = type(provider).activate
    checker = clock_owner._require_owned_clock_callbacks
    code, check_code, monitor = (original.__code__, checker.__code__, sys.monitoring)
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next((index for index, value in enumerate(before) if value is None))
    calls: list[str] = []
    facts: dict[str, Any] = {"entered": False, "refused": False, "foreign": 0, "calls": calls}
    with monkeypatch.context() as patch:

        def entered(actual: CodeType, _offset: int) -> None:
            assert actual is code
            frame = sys._getframe(1)
            if facts["entered"] or frame.f_locals["self_value"] is not provider:
                return
            probe = frame.f_locals["probe"]
            assert probe is not None
            facts["entered"] = True
            foreign: Any
            for foreign in (copy(probe), object()):
                with pytest.raises(InvalidCommit):
                    original(provider, foreign)
                facts["foreign"] += 1
            own = object.__getattribute__(probe, "__dict__")
            saved = own["_read_time"]

            def donated() -> Any:
                calls.append("read_time")
                return saved()

            patch.setitem(own, "_read_time", donated)

        def raised(actual: CodeType, _offset: int, failure: BaseException) -> None:
            if actual is check_code and facts["entered"] and (type(failure) is InvalidCommit):
                facts["refused"] = True
                patch.undo()

        monitor.use_tool_id(tool, "actual-calibration-probe-origin-donor0")
        try:
            assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
            assert monitor.register_callback(tool, monitor.events.RAISE, raised) is None
            monitor.set_local_events(tool, code, monitor.events.PY_START)
            with _global_control_events(tool, monitor.events.RAISE):
                yield facts
        finally:
            subject_error = sys.exception()
            try:
                _retire_actual_calibration_monitor(tool, code, check_code)
                patch.undo()
                assert type(provider).activate is original
                assert clock_owner._require_owned_clock_callbacks is checker
                assert tuple(monitor.get_tool(index) for index in range(6)) == before
            except Exception:
                if subject_error is None:
                    raise


async def _actual_provider_probe_cofactor_refusal(
    case: InitialCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = case.owner._capture_root()
    provider = case.clock._provider
    own = object.__getattribute__(provider, "__dict__")
    origin = own["_provider_origin"]
    assert type(origin) is MethodType
    carrier_values = origin.__self__
    assert type(carrier_values) is tuple
    context, reading, active, _services = carrier_values
    assert context.get() is None
    assert reading.get() is False
    assert not active
    with (
        _damage_original_calibration_probe(case, monkeypatch) as facts,
        pytest.raises(InvalidCommit),
    ):
        await case.clock.service.calibrate_adapter()
    assert facts == {"entered": True, "refused": True, "foreign": 2, "calls": []}
    assert case.owner._capture_root() is before
    assert context.get() is None
    assert reading.get() is False
    assert not active


async def _actual_provider_service_cofactor_refusals(
    case: InitialCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the constructor's actual service and dispatch can reach its local probe factory."""
    service = case.clock._service._original
    original = type(service).calibrate_adapter
    own = object.__getattribute__(service, "__dict__")
    before = case.owner._capture_root()
    calls: list[str] = []
    for name in ("_read_time", "_open_session", "_round", "estimate"):
        assert name not in own
        saved = getattr(service, name)

        def donated(*args: Any, _name: str = name, _saved: Any = saved, **kwargs: Any) -> Any:
            calls.append(_name)
            return _saved(*args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setitem(own, name, donated)
            with pytest.raises(InvalidCommit):
                await original(service)
        assert name not in own
        assert calls == []
        assert case.owner._capture_root() is before
    origin = own["_provider_service_origin"]
    assert type(origin) is MethodType
    copied = MethodType(origin.__func__, origin.__self__)
    with monkeypatch.context() as patch:
        patch.setitem(own, "_provider_service_origin", copied)
        with pytest.raises(InvalidCommit):
            await original(service)
    assert own["_provider_service_origin"] is origin
    with pytest.raises(InvalidCommit):
        await original(copy(service))
    assert calls == []
    assert case.owner._capture_root() is before


async def _actual_clock_copy_policy_operand_refusals(
    case: InitialCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual copied views and policy operations cannot donate a valid-looking result."""
    controller = case.owner.clock_source()
    before = case.owner._capture_root()
    source_module = clock_input_source
    domain = vars(domain_clock)
    policy_base = domain["ClockOffsetPolicy"].__mro__[1]
    descriptor = vars(policy_base)["model_fields"]
    fields = descriptor.fget
    calls: list[str] = []
    targets = (
        (source_module, "_copy_clock_snapshot", vars(source_module)["_copy_clock_snapshot"], False),
        (source_module, "_copy_clock_view", vars(source_module)["_copy_clock_view"], False),
        (policy_base, "model_dump", vars(policy_base)["model_dump"], False),
        (policy_base, "model_validate", vars(policy_base)["model_validate"].__func__, True),
        (descriptor, "fget", fields.__func__, True),
    )
    for target, name, original, as_classmethod in targets:

        def donated(*args: Any, _name: str = name, _original: Any = original, **kwargs: Any) -> Any:
            calls.append(_name)
            return _original(*args, **kwargs)

        replacement = classmethod(donated) if as_classmethod else donated
        with monkeypatch.context() as patch:
            patch.setattr(target, name, replacement)
            with pytest.raises(InvalidCommit):
                await controller.probe_once()
        assert calls == []
        assert case.owner._capture_root() is before


@contextmanager
def _session_control_monitor(
    label: str,
    callbacks: tuple[tuple[int, Any], ...],
    events: tuple[tuple[Any, int], ...],
    extra_events: list[tuple[Any, int]] | None = None,
) -> Iterator[int]:
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next((index for index, value in enumerate(before) if value is None))
    monitor.use_tool_id(tool, label)
    try:
        for event, callback in callbacks:
            assert monitor.register_callback(tool, event, callback) is None
        nonlocal_mask = monitor.events.RAISE | monitor.events.PY_UNWIND
        global_events = 0
        for code, mask in events:
            assert monitor.get_local_events(tool, code) == 0
            global_events |= mask & nonlocal_mask
            if local := mask & ~nonlocal_mask:
                monitor.set_local_events(tool, code, local)
        with _global_control_events(tool, global_events):
            yield tool
    finally:
        subject_error = sys.exception()
        try:
            for code, _mask in (*events, *(extra_events or ())):
                monitor.set_local_events(tool, code, 0)
            for event, _callback in callbacks:
                monitor.register_callback(tool, event, None)
            monitor.free_tool_id(tool)
            assert tuple(monitor.get_tool(index) for index in range(6)) == before
        except Exception:
            if subject_error is None:
                raise


def _session_loan_constructor_donor(self: Any, bundle: Any, original: Any) -> None:
    """Compatible DATA mutation; this function never receives original authority."""
    self._bundle = bundle
    self._original = original
    self._closed = False


async def _actual_session_constructor_code_refusal(
    case: InitialCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    source: Any = sys.modules["trader.sys.service.paper_clock"]
    constructor, guard = (source._SessionLoan.__init__, source._require_original_clock_class)
    saved, donor = (constructor.__code__, _session_loan_constructor_donor.__code__)
    guard_code, monitor = (guard.__code__, sys.monitoring)
    before = case.owner._capture_root()
    calls: list[str] = []
    refused: list[BaseException] = []
    with monkeypatch.context() as patch:

        def entered(actual: CodeType, _offset: int) -> None:
            assert actual is donor
            calls.append("constructor")

        def raised(actual: CodeType, _offset: int, failure: BaseException) -> None:
            if actual is guard_code and type(failure) is RuntimeError:
                refused.append(failure)
                patch.undo()

        with _session_control_monitor(
            "defining-session-constructor-donor0",
            ((monitor.events.PY_START, entered), (monitor.events.RAISE, raised)),
            ((donor, monitor.events.PY_START), (guard_code, monitor.events.RAISE)),
        ):
            patch.setattr(constructor, "__code__", donor)
            with pytest.raises(
                RuntimeError, match=r"^PAPER_CLOCK_ORIGINAL_SESSION_METHOD_REQUIRED$"
            ) as captured:
                await case.clock.service.calibrate_adapter()
            assert refused == [captured.value]
    assert calls == []
    assert constructor.__code__ is saved
    assert case.owner._capture_root() is before


def _session_after_send_returned(values: tuple[Any, ...]) -> Any:
    (
        mode,
        loans,
        facts,
        calls,
        patch,
        primary,
        _provider,
        send_code,
        close_code,
        _check_code,
        _activate_code,
        donor_type,
    ) = values

    def returned(actual: CodeType, _offset: int, _value: object) -> None:
        if actual is send_code and (not facts["sent"]):
            loan = sys._getframe(1).f_locals["self"]
            loans.append(loan)
            own = object.__getattribute__(loan, "__dict__")
            facts["sent"] = True
            if mode == "link":
                patch.setitem(own, "_original", donor_type())
            else:
                saved = loan.send

                def donated(*args: Any, **kwargs: Any) -> Any:
                    calls.append("send")
                    return saved(*args, **kwargs)

                assert "send" not in own
                patch.setitem(own, "send", donated)
            if mode == "read_error":
                raise primary
        elif actual is close_code and loans:
            assert sys._getframe(1).f_locals["self"] is loans[0]
            assert object.__getattribute__(loans[0], "__dict__")["_closed"] is True
            facts["closed"] = True

    return returned


def _session_after_send_checks(values: tuple[Any, ...]) -> tuple[Any, Any]:
    (
        mode,
        loans,
        facts,
        _calls,
        patch,
        primary,
        provider,
        _send_code,
        close_code,
        check_code,
        activate_code,
        _donor_type,
    ) = values

    def raised(actual: CodeType, _offset: int, failure: BaseException) -> None:
        if actual is check_code and facts["sent"] and (type(failure) is InvalidCommit):
            facts["refused"] = True
            if mode == "link":
                patch.undo()

    def entered(actual: CodeType, _offset: int) -> None:
        frame = sys._getframe(1)
        if actual is activate_code and facts["sent"] and (mode == "read_error"):
            origin = object.__getattribute__(provider, "__dict__")["_provider_origin"]
            carrier_values = origin.__self__
            assert type(carrier_values) is tuple
            context, _reading, active, _services = carrier_values
            row = active[id(context.get())]
            facts["latched"] = (
                row["read_failure"] is primary and type(row["refusal"]) is InvalidCommit
            )
        elif actual is close_code and loans:
            assert frame.f_locals["self"] is loans[0]
            if mode != "link":
                assert "send" in object.__getattribute__(loans[0], "__dict__")
            facts["close_entered"] = True
            patch.undo()

    return (raised, entered)


@contextmanager
def _damage_actual_session_after_send(
    case: InitialCase, monkeypatch: pytest.MonkeyPatch, mode: str
) -> Iterator[dict[str, Any]]:
    """Mutate after the SAME actual warm-up send; retain the exact physical close."""
    assert mode in {"send", "link", "read_error"}
    source: Any = sys.modules["trader.sys.service.paper_clock"]
    send, close = (source._SessionLoan.send, source._SessionLoan.aclose)
    provider = case.clock._provider
    activate = type(provider).activate
    calibrate = type(case.clock._service._original).calibrate_adapter
    check = inspect.getclosurevars(calibrate).nonlocals["session_current"]
    namespace = type(case.clock._raw_client)._send.__globals__
    primary = namespace["ExchangeReadError"](
        "server_time",
        namespace["local_outcome"](
            namespace["OutcomeClass"].REJECTED, namespace["RULE_REQUEST_REFUSED"]
        ),
    )
    send_code, close_code = (send.__code__, close.__code__)
    check_code, activate_code, monitor = (check.__code__, activate.__code__, sys.monitoring)
    calls: list[str] = []
    loans: list[Any] = []
    facts: dict[str, Any] = {
        "sent": False,
        "refused": False,
        "close_entered": False,
        "closed": False,
        "latched": False,
        "calls": calls,
        "primary": primary,
    }

    class Donor:
        def __getattribute__(self, name: str) -> object:
            calls.append(name)
            raise AssertionError("changed actual session link was consumed")

    with monkeypatch.context() as patch:
        callback_values = (
            mode,
            loans,
            facts,
            calls,
            patch,
            primary,
            provider,
            send_code,
            close_code,
            check_code,
            activate_code,
            Donor,
        )
        returned = _session_after_send_returned(callback_values)
        raised, entered = _session_after_send_checks(callback_values)
        with _session_control_monitor(
            "actual-session-postawait-primary-and-close",
            (
                (monitor.events.PY_RETURN, returned),
                (monitor.events.PY_START, entered),
                (monitor.events.RAISE, raised),
            ),
            (
                (send_code, monitor.events.PY_RETURN),
                (close_code, monitor.events.PY_START | monitor.events.PY_RETURN),
                (activate_code, monitor.events.PY_START),
                (check_code, monitor.events.RAISE),
            ),
        ):
            yield facts
    assert source._SessionLoan.send is send
    assert source._SessionLoan.aclose is close
    assert type(provider).activate is activate


async def _actual_session_postawait_refusals(
    case: InitialCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = case.owner._capture_root()
    provider = case.clock._provider
    origin = object.__getattribute__(provider, "__dict__")["_provider_origin"]
    carrier_values = origin.__self__
    assert type(carrier_values) is tuple
    context, reading, active, _services = carrier_values
    for mode in ("send", "link", "read_error"):
        with _damage_actual_session_after_send(case, monkeypatch, mode) as facts:
            if mode == "read_error":
                with pytest.raises(type(facts["primary"])) as captured:
                    await case.clock.service.calibrate_adapter()
                assert captured.value is facts["primary"]
            else:
                with pytest.raises(InvalidCommit):
                    await case.clock.service.calibrate_adapter()
        assert facts["sent"]
        assert facts["refused"]
        assert facts["close_entered"]
        assert facts["closed"]
        assert facts["latched"] is (mode == "read_error")
        assert facts["calls"] == []
        assert case.owner._capture_root() is before
        assert context.get() is None
        assert reading.get() is False
        assert not active


async def _actual_session_bundle_after_innerawait_refusal(
    case: InitialCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bundle-link donor at the actual INNER send return is refused inside Source."""
    source: Any = sys.modules["trader.sys.service.paper_clock"]
    send, close = (source._SessionLoan.send, source._SessionLoan.aclose)
    send_code, close_code, monitor = (send.__code__, close.__code__, sys.monitoring)
    before = case.owner._capture_root()
    calls: list[str] = []
    loans: list[Any] = []
    inner: list[Any] = []
    added: list[tuple[Any, int]] = []
    tool_ref: list[int] = []
    facts: dict[str, Any] = {"inner_returned": False, "refused": None, "closed": False}

    class Donor:
        def __getattribute__(self, name: str) -> object:
            calls.append(name)
            raise AssertionError("changed actual session bundle getter executed")

    with monkeypatch.context() as patch:

        def entered(actual: CodeType, _offset: int) -> None:
            assert actual is send_code
            if loans:
                return
            loan = sys._getframe(1).f_locals["self"]
            own = object.__getattribute__(loan, "__dict__")
            physical = own["_original"]
            code = type(physical).send.__code__
            loans.append(loan)
            inner.append(physical)
            added.append((code, monitor.events.PY_RETURN))
            assert monitor.get_local_events(tool_ref[0], code) == 0
            monitor.set_local_events(tool_ref[0], code, monitor.events.PY_RETURN)

        def returned(actual: CodeType, _offset: int, _value: object) -> None:
            if added and actual is added[0][0] and (not facts["inner_returned"]):
                assert sys._getframe(1).f_locals["self"] is inner[0]
                facts["inner_returned"] = True
                patch.setitem(object.__getattribute__(loans[0], "__dict__"), "_bundle", Donor())
            elif actual is close_code and loans:
                assert sys._getframe(1).f_locals["self"] is loans[0]
                assert object.__getattribute__(loans[0], "__dict__")["_closed"] is True
                facts["closed"] = True

        def unwound(actual: CodeType, _offset: int, failure: BaseException) -> None:
            if actual is not send_code:
                return
            if facts["inner_returned"] and isinstance(failure, RuntimeError):
                facts["refused"] = failure
                patch.undo()

        with _session_control_monitor(
            "actual-session-innerawait-bundle-donor0",
            (
                (monitor.events.PY_START, entered),
                (monitor.events.PY_RETURN, returned),
                (monitor.events.PY_UNWIND, unwound),
            ),
            (
                (send_code, monitor.events.PY_START | monitor.events.PY_UNWIND),
                (close_code, monitor.events.PY_RETURN),
            ),
            added,
        ) as tool:
            tool_ref.append(tool)
            with pytest.raises(RuntimeError) as captured:
                await case.clock.service.calibrate_adapter()
            assert facts["refused"] is captured.value
    assert facts["inner_returned"]
    assert facts["closed"]
    assert calls == []
    assert case.owner._capture_root() is before


async def _actual_original_probe_operand_controls(
    case: InitialCase, work: NativePaperWork, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Compatible supplier donors must be refused before the real original probe calls them."""
    await _actual_original_supplier_callback_controls(case, work, monkeypatch)
    await _actual_after_await_clock_callback_refusal(case, monkeypatch)
    await _actual_provider_sync_cofactor_refusals(case, work, monkeypatch)
    await _actual_provider_service_cofactor_refusals(case, monkeypatch)
    await _actual_provider_probe_cofactor_refusal(case, monkeypatch)
    await _actual_clock_copy_policy_operand_refusals(case, monkeypatch)
    await _actual_session_constructor_code_refusal(case, monkeypatch)
    await _actual_session_postawait_refusals(case, monkeypatch)
    await _actual_session_bundle_after_innerawait_refusal(case, monkeypatch)
    before = case.owner._capture_root()
    calls: list[str] = []
    for name in ("_ProbeStart", "OffsetSample", "_offset_allowance_ns"):
        original = getattr(domain_clock, name)

        def donated(*args: Any, _name: str = name, _original: Any = original, **kwargs: Any) -> Any:
            calls.append(_name)
            return _original(*args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(domain_clock, name, donated)
            with pytest.raises(InvalidCommit):
                await case.clock.service.refresh_once()
        assert calls == []
        assert case.owner._capture_root() is before
    assert await case.clock.service.refresh_once() is ClockRefreshResult.INSTALLED
    assert case.owner._capture_root().clock is not before.clock


async def _advance_original_decision_clock(
    case: InitialCase,
    mode: str,
    monkeypatch: pytest.MonkeyPatch,
    work: NativePaperWork,
    *,
    negative_controls: bool = True,
) -> None:
    """Only the actual bound Clock service may produce a successor observation."""
    before = case.owner._capture_root()
    if mode == "probe":
        if negative_controls:
            await _actual_original_probe_operand_controls(case, work, monkeypatch)
        else:
            assert await case.clock.service.refresh_once() is ClockRefreshResult.INSTALLED
    else:
        assert mode == "invalidate"
        case.clock.service.invalidate()
    current = case.owner._capture_root()
    assert current.clock is not before.clock
    assert current.clock.source is before.clock.source
    assert current.clock.snapshot.invalidated is (mode == "invalidate")
    assert current.head == before.head
    assert all(
        getattr(current, name) is getattr(before, name)
        for name in ("books", "receipts", "contexts", "records", "market")
    )
    assert (
        clock_owner._require_owned_clock_publication(
            case.owner.clock_source(), case.owner, current.clock
        )
        is True
    )


def _actual_stale_signal_donor_controls(
    work: NativePaperWork, monkeypatch: pytest.MonkeyPatch
) -> None:
    current = work._owner._capture_root()
    calls: list[str] = []
    own = object.__getattribute__(work, "__dict__")
    assert "check" not in own
    assert "_check_lifetime" not in own

    def donated_check(_work: NativePaperWork, *, caller: bool) -> None:
        calls.append("caller" if caller else "worker")
        raise native_work._NativePaperMetadataStale(_work, current)

    with monkeypatch.context() as patch:
        patch.setattr(NativePaperWork, "check", donated_check)
        with pytest.raises(InvalidCommit, match="ORIGINAL_EXECUTION_OPERATIONS_REQUIRED"):
            work.check_prewrite()
    assert calls == []
    with monkeypatch.context() as patch:
        patch.setitem(own, "check", donated_check)
        with pytest.raises(InvalidCommit, match="original work operation shadowed"):
            native_work.NativePaperWork.check_prewrite(work)
    assert calls == []
    assert "check" not in own
    with monkeypatch.context() as patch:
        patch.setitem(own, "_check_lifetime", donated_check)
        with pytest.raises(InvalidCommit, match="original work operation shadowed"):
            NativePaperWork.check(work, caller=False)
        with pytest.raises(InvalidCommit, match="original work operation shadowed"):
            NativePaperWork.stale_decision(work)
    assert calls == []
    assert "check" not in own
    assert "_check_lifetime" not in own
    assert work.check_prewrite() is True


def _actual_stale_work_refusal_controls(
    work: NativePaperWork, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Transient DATA donors on the SAME issued work; no seeded return/receipt registry."""
    owner, before = work._owner, work._before
    current = owner._capture_root()
    assert current is not before
    with pytest.raises(InvalidCommit) as original:
        work.check(caller=False)
    assert type(original.value) is native_work._NativePaperMetadataStale
    assert original.value.work is work
    assert original.value.capture is work._capture
    assert work.check_prewrite() is True
    _actual_stale_signal_donor_controls(work, monkeypatch)
    with pytest.raises(InvalidCommit, match="lifetime/root/task changed"):
        work.check(caller=True)
    fake = PaperDecisionCalculation(
        before, None, Stale(owner._current(current, RiskBook.PAPER)), None
    )
    # Merely constructing the exact signal and Stale DATA grants no completed return.
    donated = native_work._NativePaperMetadataStale(work, current)
    assert donated is not original.value
    with pytest.raises(RepositoryError, match="ACTUAL_WRITER_RETURN_REQUIRED"):
        work.check_returned(fake, caller=False)
    with monkeypatch.context() as patch:
        patch.setattr(work, "_physical_result", fake)
        with pytest.raises(InvalidCommit):
            work.check(caller=False)
        with pytest.raises(InvalidCommit, match="original pre-write metadata refusal required"):
            work.check_prewrite()
        with pytest.raises(RepositoryError, match="ACTUAL_WRITER_RETURN_REQUIRED"):
            work.check_returned(fake, caller=False)
    _actual_stale_financial_refusals(work, monkeypatch)
    with monkeypatch.context() as patch:
        patch.setattr(owner, "_closed", True)
        with pytest.raises(InvalidCommit, match="lifetime/root/task changed"):
            work.check_prewrite()
    with monkeypatch.context() as patch:
        patch.setattr(work, "_accounted_root", before)
        with pytest.raises(InvalidCommit) as rejected:
            work.check_prewrite()
        assert type(rejected.value) is InvalidCommit
    assert work._physical_result is None
    assert work._physical_commit is None
    assert work._accounted_root is None
    assert work.check_prewrite() is True


def _actual_no_effect_stale_return(
    case: InitialCase, work: NativePaperWork, pair: tuple[NativePaperWork, object]
) -> PaperDecisionCalculation:
    paper, before = case.paper, work._before
    returned_work, result = pair
    assert returned_work is work
    assert type(result) is PaperDecisionCalculation
    assert type(result.result) is Stale
    assert result.before is before
    assert result.after is None
    assert result.step is None
    assert work._physical_result is result
    assert paper._native_returns.get(work) is result
    assert work._physical_commit is None
    assert work._accounted_root is None
    assert work not in paper._native_commits
    # Even an authentic no-effect return does NOT authorize the old write guard.
    with pytest.raises(InvalidCommit) as refused:
        work.check(caller=False)
    assert type(refused.value) is native_work._NativePaperMetadataStale
    assert work.check_returned(result, caller=False) is True
    assert not case.owner._closed
    return result


def _actual_recollected_full_return(
    case: InitialCase,
    work: NativePaperWork,
    prior: PaperDecisionCalculation,
    pair: tuple[NativePaperWork, object],
) -> None:
    paper = case.paper
    current_work, current_result = pair
    assert current_work is not work
    assert type(current_result) is PaperDecisionCalculation
    assert current_result.after is not None
    assert current_result.step is not None
    receipt = current_work._physical_commit
    assert type(receipt) is native_work.NativePaperPhysicalCommit
    assert receipt.calculation is current_result
    assert current_work._accounted_root is not None
    current_work._backend.verify_physical(current_work, receipt)
    fake = PaperDecisionCalculation(current_work._before, None, prior.result, None)
    with pytest.raises(RepositoryError, match="ACTUAL_WRITER_RETURN_REQUIRED"):
        current_work.check_returned(fake, caller=False)
    assert work._consumed
    assert work not in case.owner._works
    assert work not in paper._native_returns
    assert work not in paper._native_commits
    # A valid current Clock publication cannot revive the retired Work.
    with pytest.raises(InvalidCommit):
        work.check_prewrite()
    with pytest.raises(InvalidCommit):
        work.stale_decision()


def _advance_original_decision_quality(
    actual: system_cases._ActualSettingChain, work: NativePaperWork
) -> None:
    """Run the same legacy quality producer already owned by this manual chain."""
    source = actual.original.plans._owned().market
    hub = source._hub_required()
    before = work._before
    assert before.market is not None
    controller = work._owner.market_source()
    assert source._controller is controller
    assert controller._owner is source
    assert before.market.observations.source is before.clock.source
    assert hub._store._source_operations._sink is source
    publisher = hub._publisher
    passes = publisher.passes
    result = publisher.run_pass()
    assert publisher.passes == passes + 1
    assert result.as_of_mono_ns > 0
    current = work._owner._capture_root()
    assert current.market is not None
    assert controller._owner is source
    assert current.market.observations.source is before.market.observations.source
    assert current.market.observations.quality is not before.market.observations.quality
    assert current.market.native_quality is before.market.native_quality


@contextmanager
def _preserve_stale_control_error(errors: list[BaseException]) -> Iterator[None]:
    """Keep the subject's exact error even when original fixture retirement also fails."""
    try:
        yield
    except BaseException as cleanup:
        if errors and cleanup is not errors[0]:
            original = errors[0]
            original.add_note("STALE_CONTROL_FIXTURE_CLEANUP_SECONDARY:" + type(cleanup).__name__)
            raise original from cleanup
        raise


async def _join_stale_subject(
    subject: asyncio.Task[object], original: BaseException | None
) -> None:
    """Join the real subject after all three gates release; never replace its caller error."""
    try:
        await subject
    except BaseException as cleanup:
        if original is None:
            raise
        if cleanup is not original:
            original.add_note("STALE_CONTROL_SUBJECT_CLEANUP_SECONDARY:" + type(cleanup).__name__)


class _OriginalReturnCause:
    """Bounded original-return DATA; identity flags never grant product authority."""

    def __init__(self, expected: tuple[object, object, object]) -> None:
        self.expected: tuple[object, object, object] | None = expected
        self.lookup = asyncio.current_task
        self.task = self._actual_task()
        self.quote_owner: object | None = None
        self.quote_collector: object | None = None
        risk, intent, _repository = expected
        self.quote_key = intent.instrument_key if type(intent) is TradeIntent else None
        if type(risk) is RiskEngine:
            collector = risk._source
            if type(collector) is RiskCollector:
                self.quote_collector = collector
                venue = collector._venues.get(VenueId.BINANCE)
                self.quote_owner = None if venue is None else venue.quotes
        self.quote_caller = RiskCollector._instrument.__code__
        self.functions = (
            RiskEngine._decide,
            RiskEngine._commit,
            native_work.NativePaperRiskRepository._capture_root,
            actor_cases._NativeHubReads.quote,
        )
        self.codes = tuple(function.__code__ for function in self.functions)
        self.callers = (
            RiskEngine._increase.__code__,
            RiskEngine._settle.__code__,
            RiskEngine._record.__code__,
        )
        self.callback = self.returned
        self.exception_callback = self.handled
        self.exception_definitions = tuple(
            (function, function.__code__)
            for function in (type(self).handled, type(self)._handled_detail)
        )
        self.global_mask: int | None = None
        self.exception_registered = False
        self.global_restored = False
        self.rows: list[dict[str, object]] = []
        self.masks: list[tuple[CodeType, int]] = []
        self.unknown, self.overflow, self.retired = False, False, False
        self.monitor: ModuleType | None = None

    def _actual_task(self) -> object | None:
        try:
            return self.lookup()
        except Exception:  # noqa: BLE001 -- Metadata errors cannot replace the original result.
            return None

    @staticmethod
    def _intent_id_equal(actual: object, expected: object) -> bool | None:
        if type(actual) is not TradeIntent or type(expected) is not TradeIntent:
            return None
        first, second = actual.intent_id, expected.intent_id
        if type(first) is not str or type(second) is not str:
            return None
        return first == second

    def _association(self, frame: FrameType, role: str) -> dict[str, object]:
        assert self.expected is not None
        risk, intent, repository = self.expected
        parent = frame.f_back
        local = frame.f_locals
        actual_intent = local.get("original")
        caller = "UNKNOWN"
        if parent is not None:
            caller = next(
                (
                    label
                    for code, label in zip(
                        self.callers, ("increase", "settle", "record"), strict=True
                    )
                    if parent.f_code is code
                ),
                "OTHER",
            )
        if role == "COMMIT":
            actual_intent = None
            if parent is not None and parent.f_code is self.callers[1]:
                actual_intent = parent.f_locals.get("original")
            elif parent is not None and parent.f_code is self.callers[2]:
                actual_intent = parent.f_locals.get("intent")
        task = self._actual_task()
        flags: dict[str, object] = {
            "same_risk": local.get("self") is risk,
            "same_repository": None
            if "repository" not in local
            else local["repository"] is repository,
            "expected_input_object_is": actual_intent is intent,
            "validated_intent_id_equal": self._intent_id_equal(actual_intent, intent),
            "actual_task_is_held": None if task is None or self.task is None else task is self.task,
            "parent_role": caller,
            "parent_increase_original_is": parent.f_locals.get("original") is actual_intent
            if parent is not None and parent.f_code is self.callers[0]
            else None,
        }
        flags["associated"] = all(
            flags[key] is True
            for key in (
                "same_risk",
                "same_repository",
                "validated_intent_id_equal",
                "actual_task_is_held",
            )
        )
        return flags

    @staticmethod
    def _decide_kind(value: object) -> str:
        if type(value) is risk_engine._Unit:
            return "UNIT"
        if type(value) is risk_engine._Plain:
            return "PLAIN"
        return "RETRY" if type(value) is risk_engine._Retry else "UNKNOWN"

    @staticmethod
    def _commit_kind(value: object) -> str:
        if type(value) is Committed:
            return "COMMITTED"
        if type(value) is Stale:
            return "STALE"
        return "CASH_BUDGET_REJECTED" if type(value) is CashBudgetRejected else "UNKNOWN"

    @staticmethod
    def _root_flags(value: object, before: object) -> dict[str, object]:
        if type(value) is not _Root or type(before) is not _Root:
            return {"root_data_unknown": True}
        return {
            "root_data_unknown": False,
            "same_root": value is before,
            "identity": {
                "head": value.head is before.head,
                "books": value.books is before.books,
                "receipts": value.receipts is before.receipts,
                "contexts": value.contexts is before.contexts,
                "records": value.records is before.records,
                "clock": value.clock is before.clock,
                "market": value.market is before.market,
            },
            "head_equal": value.head == before.head
            if type(value.head) is str and type(before.head) is str
            else None,
        }

    @staticmethod
    def _quote_point(
        local: dict[str, object], receiver: actor_cases._NativeHubReads
    ) -> dict[str, object]:
        now, mono, reading = local.get("now"), local.get("mono"), local.get("reading")
        if not (
            type(now) is int and type(mono) is int and type(reading) is HubQuoteStatistics24hRead
        ):
            return {"point_locals_complete": False}
        maximum = receiver.statistics_max_age_ns
        event_age = now - reading.observation.statistics.close_ms * domain_clock.NS_PER_MS
        receipt_age = mono - reading.observation.body_available_mono_ns
        return {
            "point_locals_complete": True,
            "original_max_age_ns": maximum,
            "signed_event_age_ns": event_age,
            "signed_receipt_age_ns": receipt_age,
            "event_in_limit": 0 <= event_age <= maximum,
            "receipt_in_limit": 0 <= receipt_age <= maximum,
        }

    def _record_quote(self, frame: FrameType, offset: int, value: object) -> None:
        local, parent = frame.f_locals, frame.f_back
        receiver, key = local.get("self"), local.get("key")
        if receiver is not self.quote_owner or type(receiver) is not actor_cases._NativeHubReads:
            return
        if type(key) is not InstrumentKey or self.quote_key is None or key != self.quote_key:
            return
        same_collector = (
            parent is not None
            and parent.f_code is self.quote_caller
            and parent.f_locals.get("self") is self.quote_collector
        )
        task = self._actual_task()
        held = task is not None and task is self.task
        row: dict[str, object] = {
            "role": "QUOTE",
            "return_site": frame.f_lineno,
            "offset": offset,
            "same_quote_owner": True,
            "same_collector": same_collector,
            "validated_key_equal": True,
            "actual_task_is_held": held,
            "associated": same_collector and held,
            "observed_present": type(local.get("observed")) is MarketQuote,
            "cache_present": type(local.get("reading")) is HubQuoteStatistics24hRead,
            "returned_quote_present": type(value) is MarketQuote,
        }
        row.update(self._quote_point(local, receiver))
        if type(value) is MarketQuote:
            row.update(
                {
                    "returned_volume_present": value.volume is not None,
                    "returned_last_price_present": value.last_price is not None,
                    "returned_last_price_as_of_ns": value.last_price_as_of_utc_ns,
                }
            )
        self.rows.append(row)
        self.unknown |= not same_collector or not held

    @staticmethod
    def _calc_age(now: object, at: object, maximum: object) -> dict[str, object]:
        if not (
            type(now) is int
            and type(at) is int
            and type(maximum) is int
            and 0 <= maximum < (1 << 63)
            and -(1 << 63) <= now - at < (1 << 63)
        ):
            return {
                "point_values_complete": False,
                "signed_age_ns": None,
                "maximum_ns": maximum
                if type(maximum) is int and 0 <= maximum < (1 << 63)
                else None,
                "in_limit": None,
            }
        age = now - at
        return {
            "point_values_complete": True,
            "signed_age_ns": age,
            "maximum_ns": maximum,
            "in_limit": 0 <= age <= maximum,
        }

    @staticmethod
    def _calc_gate_data(value: object) -> dict[str, object]:
        if type(value) is risk_engine._Unit or type(value) is risk_engine._Plain:
            answer = value.answer
        else:
            return {"decision_data_unknown": True}
        verdict = answer.verdict
        projected: tuple[object, ...] = (verdict.gates,)
        gates = projected[0]
        result: dict[str, object] = {
            "decision_data_unknown": False,
            "gate_report_present": gates is not None,
            "limit_set_hash_present": verdict.limit_set_hash is not None,
            "policy_hash_present": verdict.policy_hash is not None,
            "derived_hash_present": verdict.derived_hash is not None,
        }
        if gates is None:
            return result
        if type(gates) is not GateReport:
            return {**result, "decision_data_unknown": True}
        codes, notes = gates.codes, gates.notes
        if len(codes) > 32 or any(type(code) is not RiskCode for code in codes):
            return {**result, "decision_data_unknown": True}
        invalid_note = "INVALID_RISK_INPUTS: fault identity hash; raw snapshot is invalid"
        note_codes = {
            invalid_note: "INVALID_RISK_INPUTS",
            "gate policy: UNKNOWN": "GATE_POLICY_UNKNOWN",
            "gate inputs or policy: INVALID": "GATE_INPUTS_OR_POLICY_INVALID",
            "gate policy or dependency: INVALID": "GATE_POLICY_OR_DEPENDENCY_INVALID",
            "guard source: UNKNOWN": "GUARD_SOURCE_UNKNOWN",
            "guard facts: PAPER": "GUARD_FACTS_PAPER",
            "guard facts: PAPER (sbox unavailable)": "GUARD_PAPER_SBOX_UNAVAILABLE",
            "market integrity: INACTIVE (explicit HUMAN policy)": "INTEGRITY_EXPLICITLY_INACTIVE",
        }
        # GateReport.open is exactly not codes; no computed property is invoked.
        return {
            **result,
            "gate_open": not codes,
            "gate_codes": tuple(code.value for code in codes),
            "gate_note_codes": tuple(note_codes[note] for note in notes[:32] if note in note_codes),
            "gate_notes_overflow": len(notes) > 32,
            "unclassified_note_count": sum(note not in note_codes for note in notes[:32]),
        }

    @staticmethod
    def _calc_accounts(packet: risk_engine.PreviewPacket) -> dict[str, object]:
        rows: tuple[object, ...] = packet.inputs.accounts
        policy = packet.policy
        if policy is None:
            return {"account_data_unknown": True}
        maximum = policy.book_terms.max_account_age_ns
        output: list[dict[str, object]] = []
        for account in rows[:8]:
            if type(account) is not AccountState and type(account) is not PaperAccountState:
                return {"account_data_unknown": True}
            output.append(
                {
                    "venue": account.venue_id.value,
                    **_OriginalReturnCause._calc_age(
                        packet.inputs.now_utc_ns, account.as_of_utc_ns, maximum
                    ),
                }
            )
        return {
            "account_data_unknown": False,
            "account_rows": output,
            "accounts_overflow": len(rows) > 8,
        }

    def _packet_calc(self, frame: FrameType, value: object) -> dict[str, object]:
        try:
            return self._packet_calc_data(frame, value)
        except Exception:  # noqa: BLE001 -- New DATA must preserve the original row and exception.
            return {"packet_calc_unknown": True}

    def _packet_calc_data(self, frame: FrameType, value: object) -> dict[str, object]:
        result = self._calc_gate_data(value)
        packet = frame.f_locals.get("packet")
        if type(packet) is not risk_engine.PreviewPacket:
            return {**result, "packet_calc_unknown": True}
        policy = packet.policy
        result.update(
            {
                "packet_calc_unknown": False,
                "packet_limits_present": packet.limits is not None,
                "packet_policy_present": policy is not None,
                "packet_derived_present": packet.derived is not None,
                "stage_a_present": packet.stage_a is not None,
                "stage_a_exact": type(packet.stage_a) is NativeStageA,
            }
        )
        if policy is None:
            return result
        guard = policy.guard
        result.update(
            {
                "policy_gate_present": policy.gate_policy is not None,
                "policy_gate_codes": tuple(code.value for code in policy.gate_codes[:32]),
                "policy_gate_codes_overflow": len(policy.gate_codes) > 32,
                "guard_present": guard is not None,
                "native_paper_guard_exact": type(guard) is PaperNativeGuardFacts,
                "guard_age": self._calc_age(
                    packet.inputs.now_utc_ns,
                    guard.as_of_ns if type(guard) is PaperNativeGuardFacts else None,
                    policy.max_guard_age_ns,
                ),
                **self._calc_accounts(packet),
            }
        )
        return result

    def _packet_market(self, frame: FrameType) -> dict[str, object]:
        packet = frame.f_locals.get("packet")
        if type(packet) is not risk_engine.PreviewPacket or packet.policy is None:
            return {"packet_market_unknown": True}
        market = next(
            (value for value in packet.inputs.markets if value.key == self.quote_key), None
        )
        if market is None:
            return {"packet_market_unknown": True}
        now, maximum = packet.inputs.now_utc_ns, packet.policy.book_terms.max_price_age_ns
        liquidity = market.liquidity
        volume, depth, top = liquidity.volume, liquidity.depth, liquidity.top
        return {
            "packet_market_unknown": False,
            "now_utc_ns": now,
            "max_price_age_ns": maximum,
            "liquidity_source": liquidity.source.value,
            "volume_present": volume is not None,
            "depth_present": depth is not None,
            "top_present": top is not None,
            "volume_signed_age_ns": None if volume is None else now - volume.as_of_utc_ns,
            "depth_signed_age_ns": None if depth is None else now - depth.as_of_utc_ns,
            "top_signed_age_ns": None if top is None else now - top.as_of_utc_ns,
            "mark_signed_age_ns": None if market.mark is None else now - market.mark.as_of_utc_ns,
            "last_price_present": market.last_price is not None,
            "last_price_signed_age_ns": None
            if market.last_price_as_of_utc_ns is None
            else now - market.last_price_as_of_utc_ns,
            "symbol_quality_state": market.quality.state.value,
            "symbol_quality_codes": tuple(code.value for code in market.quality.ntc_codes),
            "symbol_quality_signed_age_ns": now - market.quality.as_of_utc_ns,
            "global_quality_state": packet.inputs.global_quality.state.value,
            "global_quality_signed_age_ns": now - packet.inputs.global_quality.as_of_utc_ns,
        }

    def _record(self, frame: FrameType, role: str, offset: int, value: object) -> None:
        if self.expected is None:
            self.unknown = True
            return
        parent = frame.f_back
        selected = frame
        if role == "ROOT":
            if (
                parent is None
                or parent.f_code is not self.codes[0]
                or frame.f_locals.get("self") is not self.expected[2]
            ):
                return
            selected = parent
        row = self._association(selected, role)
        row.update({"role": role, "return_site": frame.f_lineno, "offset": offset})
        if role == "ROOT":
            row["comparison_site"] = selected.f_lineno
            row.update(self._root_flags(value, selected.f_locals.get("root")))
        else:
            row["kind"] = self._decide_kind(value) if role == "DECIDE" else self._commit_kind(value)
        if role == "DECIDE" and row["associated"] is True:
            row["packet_market"] = self._packet_market(frame)
            row["packet_calc"] = self._packet_calc(frame, value)
        self.rows.append(row)
        self.unknown |= (
            row.get("kind") == "UNKNOWN"
            or row.get("root_data_unknown") is True
            or any(
                row[key] is None
                for key in ("same_repository", "validated_intent_id_equal", "actual_task_is_held")
            )
        )
        if role == "DECIDE" and row["associated"] is True:
            _observe_original_decision_step(value)

    def returned(self, actual: CodeType, offset: int, value: object) -> None:
        if len(self.rows) >= 24:
            self.overflow = True
            return
        try:
            role = next(
                (
                    label
                    for code, label in zip(
                        self.codes, ("DECIDE", "COMMIT", "ROOT", "QUOTE"), strict=True
                    )
                    if actual is code
                ),
                None,
            )
            if role == "QUOTE":
                self._record_quote(sys._getframe(1), offset, value)
            elif role is not None:
                self._record(sys._getframe(1), role, offset, value)
        except Exception:  # noqa: BLE001 -- Observation cannot change the original return/failure.
            self.unknown = True

    @staticmethod
    def _handled_detail(error: BaseException) -> dict[str, object]:
        kind = type(error)
        module, name = (
            type.__getattribute__(kind, "__module__"),
            type.__getattribute__(kind, "__qualname__"),
        )
        trace = BaseException.__dict__["__traceback__"].__get__(error, kind)
        frames: list[tuple[str, str, int]] = []
        while trace is not None and len(frames) < 16:
            code = trace.tb_frame.f_code
            frames.append(
                (
                    code.co_filename.replace("\\", "/").rsplit("/", 1)[-1][:96],
                    code.co_name[:96],
                    trace.tb_lineno,
                )
            )
            trace = trace.tb_next
        return {
            "exception_type": (
                module[:64] if type(module) is str else "UNKNOWN",
                name[:64] if type(name) is str else "UNKNOWN",
            ),
            "trace_code_lines": frames,
            "trace_overflow": trace is not None,
            "exception_data_unknown": type(module) is not str or type(name) is not str,
        }

    def handled(self, actual: CodeType, offset: int, error: BaseException) -> None:
        # EXCEPTION_HANDLED is global-only; reject all unrelated Code before any data.
        if actual is not self.codes[0]:
            return
        if len(self.rows) >= 24:
            self.overflow = True
            return
        try:
            frame = sys._getframe(1)
            if self.expected is None or frame.f_code is not actual:
                self.unknown = True
                return
            row = self._association(frame, "DECIDE")
            row.update({"role": "DECIDE_HANDLED", "return_site": frame.f_lineno, "offset": offset})
            if row["associated"] is True:
                stage = frame.f_locals.get("stage")
                row["stage"] = (
                    stage
                    if type(stage) is str and stage in ("snapshot", "collection", "binding")
                    else "UNKNOWN"
                )
                row.update(self._handled_detail(error))
            else:
                row["exception_data_unknown"] = True
            self.rows.append(row)
            self.unknown |= row["exception_data_unknown"] is True or row.get("stage") == "UNKNOWN"
        except Exception:  # noqa: BLE001 -- Metadata must preserve the handled original exception.
            self.unknown = True

    def arm(self, tool: int, monitor: ModuleType) -> None:
        self.monitor = monitor
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, self.callback) is None
        for code in self.codes:
            mask = monitor.get_local_events(tool, code)
            assert mask in (0, monitor.events.PY_START)
            self.masks.append((code, mask))
            monitor.set_local_events(tool, code, mask | monitor.events.PY_RETURN)
        self.global_mask = monitor.get_events(tool)
        assert self.global_mask == 0
        assert (
            monitor.register_callback(
                tool, monitor.events.EXCEPTION_HANDLED, self.exception_callback
            )
            is None
        )
        self.exception_registered = True
        monitor.set_events(tool, self.global_mask | monitor.events.EXCEPTION_HANDLED)

    def clear(self, tool: int) -> None:
        assert self.monitor is not None
        try:
            if self.global_mask is not None:
                self.monitor.set_events(tool, self.global_mask)
                self.global_restored = self.monitor.get_events(tool) == self.global_mask
            if self.exception_registered:
                previous = self.monitor.register_callback(
                    tool, self.monitor.events.EXCEPTION_HANDLED, None
                )
                self.exception_registered = False
                self.unknown |= previous is not self.exception_callback
        except Exception:  # noqa: BLE001 -- Continue original local cleanup and retain first error.
            self.unknown = True
        for code, mask in self.masks:
            self.monitor.set_local_events(tool, code, mask)
        assert (
            self.monitor.register_callback(tool, self.monitor.events.PY_RETURN, None)
            is self.callback
        )

    def finish(self, tool: int) -> None:
        assert self.monitor is not None
        current = (
            RiskEngine._decide,
            RiskEngine._commit,
            native_work.NativePaperRiskRepository._capture_root,
            actor_cases._NativeHubReads.quote,
        )
        assert all(
            actual is held and actual.__code__ is code
            for actual, held, code in zip(current, self.functions, self.codes, strict=True)
        )
        assert all(self.monitor.get_local_events(tool, code) == 0 for code in self.codes)
        assert asyncio.current_task is self.lookup
        assert RiskCollector._instrument.__code__ is self.quote_caller
        assert self.monitor.get_events(tool) == self.global_mask
        assert self.global_restored
        assert not self.exception_registered
        assert all(
            actual is held and actual.__code__ is code
            for actual, (held, code) in zip(
                (type(self).handled, type(self)._handled_detail),
                self.exception_definitions,
                strict=True,
            )
        )
        self.retired = True
        self.emit()

    def emit(self) -> None:
        try:
            sys.stdout.write(
                "ORIGINAL_RETURN_CAUSE "
                + json.dumps(
                    {
                        "rows": self.rows,
                        "unknown": self.unknown,
                        "overflow": self.overflow,
                        "retired": self.retired,
                        "caller_task_held": self.task is not None,
                        "handled_global_mask_restored": self.global_restored,
                        "handled_event_scope": "GLOBAL_EXACT_CODE_ASSOCIATED_DATA_ONLY",
                        "handled_event_overhead": "UNQUALIFIED_NOT_PERFORMANCE_OR_CURE",
                        "scope": "DIAGNOSTIC_NOT_AUTHORITY_OR_ACCEPTANCE",
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        except Exception:  # noqa: BLE001 -- Output cannot replace the first original failure.
            self.unknown = True
        finally:
            self.expected, self.task = None, None
            self.quote_owner, self.quote_collector, self.quote_key = None, None, None


def _make_return_cause(
    expected: tuple[object, object, object] | None,
) -> _OriginalReturnCause | None:
    return None if expected is None else _OriginalReturnCause(expected)


class _OriginalPreparationTimeline:
    """Relative test DATA only; one held Clock callback supplies no product authority."""

    def __init__(self, read: Callable[[], int], scope: str) -> None:
        self._read, self._held_read = read, read
        self.scope = scope
        self.started: int | None = None
        self.rows: list[tuple[str, int | None]] = []
        self.unknown, self.overflow = False, False
        self.observer_retired: bool | None = None
        self.definitions: tuple[object, object] | None = None

    def elapsed(self, value: object) -> int | None:
        if type(value) is not int or self.started is None:
            return None
        delta = value - self.started
        return delta if -(1 << 63) <= delta < (1 << 63) else None

    def point(self, label: str, value: object) -> None:
        if len(self.rows) >= 24:
            self.overflow = True
            return
        if self.started is None and type(value) is int:
            self.started = value
        delta = self.elapsed(value)
        self.unknown |= delta is None
        self.rows.append((label, delta))

    def mark(self, label: str) -> None:
        try:
            self.point(label, self._read())
        except Exception:  # noqa: BLE001 -- Diagnostic must preserve the original operation.
            self.unknown = True

    def emit(self) -> None:
        try:
            sys.stdout.write(
                "ORIGINAL_PREPARATION_TIMELINE "
                + json.dumps(
                    {
                        "scope": self.scope,
                        "relative_ns": self.rows,
                        "unknown": self.unknown,
                        "overflow": self.overflow,
                        "bound_callable_retained": self._read is self._held_read,
                        "observer_retired": self.observer_retired,
                        "qualification": "DIAGNOSTIC_CLOCK_READ_OVERHEAD_UNQUALIFIED",
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        except Exception:  # noqa: BLE001 -- Output must preserve the first original failure.
            return


@contextmanager
def _original_preparation_timeline(
    read: Callable[[], int], *, scope: str
) -> Iterator[_OriginalPreparationTimeline]:
    timeline = _OriginalPreparationTimeline(read, scope)
    timeline.mark("preparation_enter")
    try:
        yield timeline
    finally:
        timeline.mark("preparation_exit")
        timeline.emit()


def _mark_preparation(timeline: _OriginalPreparationTimeline | None, label: str) -> None:
    if timeline is not None:
        timeline.mark(label)


def _preparation_codes(
    timeline: _OriginalPreparationTimeline | None,
) -> tuple[tuple[CodeType, str], ...]:
    if timeline is None:
        return ()
    decide, capture = RiskEngine._decide, funding_source.NativePaperFunding.capture
    timeline.definitions = (decide, capture)
    return ((decide.__code__, "original_decide_enter"), (capture.__code__, "funding_capture_enter"))


def _record_preparation_entry(
    timeline: _OriginalPreparationTimeline | None,
    codes: tuple[tuple[CodeType, str], ...],
    actual: CodeType,
) -> bool:
    if timeline is not None:
        for held, label in codes:
            if actual is held:
                timeline.mark(label)
                return True
    return False


def _arm_preparation_codes(
    timeline: _OriginalPreparationTimeline | None,
    tool: int,
    codes: tuple[tuple[CodeType, str], ...],
    *,
    monitor: ModuleType,
    fault_code: CodeType,
    returns: _OriginalReturnCause | None = None,
) -> None:
    monitor.set_local_events(tool, fault_code, monitor.events.PY_START)
    for held, _label in codes:
        assert sys.monitoring.get_local_events(tool, held) == 0
        sys.monitoring.set_local_events(tool, held, sys.monitoring.events.PY_START)
    _mark_preparation(timeline, "fault_observer_armed")
    if returns is not None:
        returns.arm(tool, monitor)


def _clear_preparation_codes(
    tool: int,
    codes: tuple[tuple[CodeType, str], ...],
    *,
    monitor: ModuleType,
    fault_code: CodeType,
    returns: _OriginalReturnCause | None = None,
) -> None:
    if returns is not None:
        returns.clear(tool)
    for held, _label in codes:
        sys.monitoring.set_local_events(tool, held, 0)
    monitor.set_local_events(tool, fault_code, 0)


def _finish_preparation_observer(
    timeline: _OriginalPreparationTimeline | None,
    tool: int,
    codes: tuple[tuple[CodeType, str], ...],
    *,
    returns: _OriginalReturnCause | None = None,
) -> None:
    if returns is not None:
        returns.finish(tool)
    if timeline is None:
        return
    assert timeline.definitions is not None
    assert RiskEngine._decide is timeline.definitions[0]
    assert funding_source.NativePaperFunding.capture is timeline.definitions[1]
    assert RiskEngine._decide.__code__ is codes[0][0]
    assert funding_source.NativePaperFunding.capture.__code__ is codes[1][0]
    assert all(sys.monitoring.get_local_events(tool, held) == 0 for held, _ in codes)
    timeline.observer_retired = True


async def _refresh_actual_manual_statistics(
    reads: actor_cases._NativeHubReads,
    key: InstrumentKey,
    case: InitialCase,
    *,
    before_top: int | None = None,
) -> None:
    await reads.refresh_statistics(key)
    await actor_cases._refresh_actual_manual_depth(reads, key)
    reads.hub._publisher.run_pass()
    assert not case.owner._works
    if before_top is not None:
        assert _actual_manual_top_gate_ready(reads, key, before_top)


def _actual_manual_top_reception(reads: actor_cases._NativeHubReads, key: InstrumentKey) -> int:
    snapshot = reads.hub.view.symbol(key.symbol)
    assert snapshot is not None
    assert snapshot.top is not None
    received = snapshot.top_received_mono_ns
    assert received is not None
    return received


def _actual_manual_top_gate_ready(
    reads: actor_cases._NativeHubReads, key: InstrumentKey, before: int
) -> bool:
    snapshot = reads.hub.view.symbol(key.symbol)
    return (
        snapshot is not None
        and snapshot.top is not None
        and snapshot.top_received_mono_ns is not None
        and snapshot.top_received_mono_ns > before
        and reads.hub.view.verdict(key.symbol).gate_open
    )


def _actual_manual_quality_input(row: quality_data.InputVerdict) -> dict[str, object]:
    keys = {
        "age_ms",
        "bad",
        "counted",
        "cover_age_ms",
        "deadline_ms",
        "deviation_cbps",
        "excess_ms",
        "frames",
        "lag_p95_ms",
        "lag_plus_uncertainty_ms",
        "limit_ms",
        "local_update_id",
        "loop_p99_ms",
        "minimum",
        "mismatch_streak",
        "proof_age_ms",
        "proof_pending",
        "rate_milli",
        "reconnects",
        "rest_update_id",
        "resyncs",
        "rtt_fapi_ms",
        "rtt_dapi_ms",
        "samples",
        "scored",
        "silence_ms",
        "storm_n",
        "verify_age_ms",
        "waited_ms",
    }
    evidence = tuple(
        (name, value)
        for name, value in row.evidence[:16]
        if type(name) is str
        and name in keys
        and type(value) is int
        and -(1 << 63) <= value < 1 << 63
    )
    return {
        "kind": row.kind.value,
        "state": row.state.value,
        "status": row.status.value,
        "reasons": tuple(reason.value for reason in row.reasons[:16]),
        "evidence": evidence,
        "complete": len(row.reasons) <= 16 and len(evidence) == len(row.evidence),
    }


def _actual_manual_symbol_quality(verdict: quality_data.SymbolVerdict) -> dict[str, object]:
    return {
        "state": verdict.state.value,
        "own_state": verdict.own_state.value,
        "gate_open": verdict.gate_open,
        "excluded": verdict.excluded,
        "provisional": verdict.provisional,
        "book_judged": verdict.book_judged,
        "reasons": tuple(reason.value for reason in verdict.reasons[:16]),
        "codes": tuple(code.value for code in verdict.ntc_codes[:6]),
        "inputs": tuple(_actual_manual_quality_input(row) for row in verdict.inputs[:6]),
        "complete": len(verdict.reasons) <= 16
        and len(verdict.ntc_codes) <= 6
        and len(verdict.inputs) <= 6,
    }


def _actual_manual_global_quality(verdict: quality_data.GlobalVerdict) -> dict[str, object]:
    return {
        "state": verdict.state.value,
        "allows_entries": verdict.allows_entries,
        "clock_state": None if verdict.clock_state is None else verdict.clock_state.value,
        "rest_state": verdict.rest_state.value,
        "reasons": tuple(reason.value for reason in verdict.reasons[:16]),
        "codes": tuple(code.value for code in verdict.ntc_codes[:6]),
        "inputs": tuple(_actual_manual_quality_input(row) for row in verdict.inputs[:6]),
        "connections": tuple(
            (row.connection_id[:96], _actual_manual_quality_input(row.verdict))
            for row in verdict.connections[:8]
        ),
        "complete": len(verdict.reasons) <= 16
        and len(verdict.ntc_codes) <= 6
        and len(verdict.inputs) <= 6
        and len(verdict.connections) <= 8,
    }


def _actual_manual_top_gate_failure(
    reads: actor_cases._NativeHubReads, key: InstrumentKey, before: int
) -> str:
    detail: dict[str, object] = {"data_unknown": True}
    try:
        snapshot = reads.hub.view.symbol(key.symbol)
        verdict = reads.hub.view.verdict(key.symbol)
        paired = reads.hub._store._published_quality_values()
        detail = {
            "data_unknown": False,
            "hub_running": reads.hub.running,
            "hub_live_tasks": reads.hub.live_tasks,
            "snapshot_present": snapshot is not None,
            "top_present": snapshot is not None and snapshot.top is not None,
            "top_receipt_present": snapshot is not None
            and snapshot.top_received_mono_ns is not None,
            "top_receipt_advanced": snapshot is not None
            and snapshot.top_received_mono_ns is not None
            and snapshot.top_received_mono_ns > before,
            "symbol": _actual_manual_symbol_quality(verdict),
            "same_published_symbol": paired[0].get(key.symbol) is verdict,
            "same_published_pass": paired[1].as_of_mono_ns == verdict.as_of_mono_ns,
            "global": _actual_manual_global_quality(paired[1]),
            "scope": "ASSERT_FAILURE_DATA_ONLY_NOT_AUTHORITY_OR_PERFORMANCE",
        }
    except Exception:  # noqa: BLE001 -- Metadata cannot replace the original bounded setup failure.
        detail["data_unknown"] = True
    return "no fresh actual manual top and open gate: " + json.dumps(detail, sort_keys=True)


async def _wait_actual_manual_top_gate(
    reads: actor_cases._NativeHubReads, key: InstrumentKey, deadline: int
) -> int:
    before = _actual_manual_top_reception(reads, key)
    while not _actual_manual_top_gate_ready(reads, key, before):
        assert reads.clock.monotonic_ns() < deadline, _actual_manual_top_gate_failure(
            reads, key, before
        )
        await asyncio.sleep(0.02)
    return before


async def _fresh_actual_manual_funding(
    actual: system_cases._ActualSettingChain,
    case: InitialCase,
    *,
    timeline: _OriginalPreparationTimeline | None = None,
) -> None:
    """Refresh this manual collector's real stream reception before any selected Work."""
    original = actual.original
    collector = original.risk._source
    assert type(collector) is RiskCollector
    reads = collector._venues[VenueId.BINANCE].funding
    assert type(reads) is actor_cases._NativeHubReads
    source = original.plans._owned().market
    hub = source._hub_required()
    assert reads.hub is hub
    assert hub._store._source_operations._sink is source
    assert source._controller is case.owner.market_source()
    assert source._controller._owner is source
    funding, key = reads.native_funding, original.intent.instrument_key
    funding.require_source(source, (key,))
    assert key == bootstrap_cases.BTC
    assert not case.owner._works
    assert case.peer_quiet[0] is True
    assert case.peer_emitting[0] is False
    before = bootstrap_cases._actual_native_mark(source)[1]
    clock = case.paper.owner.clock
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * domain_clock.NS_PER_MS
    last: funding_source.PaperFundingUnavailableError | None = None
    try:
        case.peer_quiet[0], case.peer_emitting[0] = False, True
        before_top = await _wait_actual_manual_top_gate(reads, key, deadline)
        while clock.monotonic_ns() < deadline:
            try:
                _mark_preparation(timeline, "refresh_enter")
                await funding.refresh(
                    key, deadline_ns=deadline, max_age_ns=3 * domain_clock.NS_PER_S
                )
                _mark_preparation(timeline, "refresh_return")
            except funding_source.PaperFundingUnavailableError as failure:
                last = failure
            else:
                if bootstrap_cases._actual_native_mark(source)[
                    1
                ] > before and _actual_manual_top_gate_ready(reads, key, before_top):
                    break
            await asyncio.sleep(0.02)
        else:
            raise AssertionError("no fresh actual manual funding reception") from last
    finally:
        case.peer_quiet[0], case.peer_emitting[0] = True, False
    await asyncio.sleep(2 * loopback_peer.PUSH_EVERY_S)
    stable = bootstrap_cases._actual_native_mark(source)
    await asyncio.sleep(loopback_peer.PUSH_EVERY_S)
    assert bootstrap_cases._actual_native_mark(source) == stable
    assert stable[1] > before
    cut = funding.capture(max_age_ns=3 * domain_clock.NS_PER_S)
    funding.validate(cut, max_age_ns=3 * domain_clock.NS_PER_S)
    assert not case.owner._works
    await _refresh_actual_manual_statistics(reads, key, case, before_top=before_top)
    _mark_preparation(timeline, "fresh_validation_return")


# Remedy V: a QUALITY pass or an owned Clock probe is a non-restricting refresh,
# accepted by the closed volatile predicate (test_genuine_decision_accepts_volatile_
# refresh_in_every_write_window). Only the restricting invalidation stays Stale.
@pytest.mark.parametrize("metadata_change", ["invalidate"])
def test_genuine_prewrite_metadata_stale_has_no_full_retires_and_recollects_current_decision(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, metadata_change: str
) -> None:
    """Removing no-effect normalization closes the real owner at first stale root."""

    async def scenario() -> None:
        errors: list[BaseException] = []
        with _preserve_stale_control_error(errors):
            async with (
                read_cases._active_case(initial_inputs, monkeypatch) as active,
                system_cases._actual_setting_chain(
                    active, initial_inputs, observe_cost=False
                ) as actual,
            ):
                case, original = (active.case, actual.original)
                with _original_preparation_timeline(
                    case.paper.owner.clock.monotonic_ns, scope="GENUINE_PREWRITE"
                ) as timeline:
                    census = await physical_census(case)
                    await _fresh_actual_manual_funding(actual, case, timeline=timeline)
                    timeline.mark("fresh_helper_return")
                    with (
                        _observe_original_evaluate_fault(timeline=timeline),
                        _genuine_decision_stale_gates() as gates,
                    ):
                        (
                            entered,
                            start,
                            stale_returned,
                            stale,
                            full_returned,
                            full,
                            selected,
                            returns,
                        ) = gates
                        timeline.mark("gates_armed")
                        timeline.mark("before_intake_task")
                        subject = asyncio.create_task(
                            original.intake.evaluate(
                                original.intent,
                                actor_cases._ActualPaperOccupancy(actual.records).occupied(
                                    original.intent
                                ),
                            )
                        )
                        try:
                            await read_cases._stage(case, entered, subject)
                            (work,) = selected
                            assert case.owner._works[work] is work._capture
                            assert work._task is subject
                            assert work._physical_commit is None
                            await _advance_genuine_stale_metadata(
                                actual,
                                case,
                                work,
                                metadata_change,
                                monkeypatch,
                                negative_controls=False,
                            )
                            start.set()
                            await read_cases._stage(case, stale_returned, subject)
                            result = _actual_no_effect_stale_return(case, work, returns[0])
                            assert await physical_census(case) == census
                            await _restore_invalidated_clock_before_recollection(
                                case, work, result, metadata_change
                            )
                            stale.set()
                            await read_cases._stage(case, full_returned, subject)
                            _actual_recollected_full_return(case, work, result, returns[-1])
                            full.set()
                            intake = await subject
                            assert intake.answer is not None
                            assert intake.answer.approval is not None, intake.answer.verdict
                            intake.answer.approval.verify()
                            assert not case.owner._closed
                            assert case.runtime.repository is case.owner
                            assert not case.owner._works
                            assert not case.runtime._job.uncollected
                            assert await case.paper.owner.run(
                                lambda writer: not writer.transaction_active
                            )
                        except BaseException as error:
                            errors.append(error)
                            raise
                        finally:
                            start.set()
                            stale.set()
                            full.set()
                            await _join_stale_subject(subject, errors[0] if errors else None)

    asyncio.run(scenario())


def _observe_original_decision_step(step: object) -> None:
    """Bounded actual-return DATA only; never a decision, retry or approval producer."""
    row: dict[str, object] = {"kind": "UNKNOWN", "data_unknown": True}
    try:
        answer: GateAnswer | None = None
        if type(step) is risk_engine._Unit:
            row = {"kind": "UNIT", "data_unknown": False}
            answer = step.answer
        elif type(step) is risk_engine._Plain:
            row = {"kind": "PLAIN", "data_unknown": False}
            answer = step.answer
        elif type(step) is risk_engine._Retry:
            row = {"kind": "RETRY", "data_unknown": False}
        if answer is not None:
            verdict, reasons = answer.verdict, answer.verdict.reason_codes
            row["approval_present"] = answer.approval is not None
            row["protection_approval_present"] = answer.protection_approval is not None
            if (
                type(verdict.decision) is not VerdictDecision
                or type(verdict.decision.value) is not str
                or len(verdict.decision.value) > 64
                or type(reasons) is not tuple
                or len(reasons) > 32
                or any(
                    type(code) is not RiskCode
                    or type(code.value) is not str
                    or len(code.value) > 64
                    for code in reasons
                )
            ):
                row["data_unknown"] = True
            else:
                row["decision"] = verdict.decision.value
                row["reason_codes"] = tuple(code.value for code in reasons)
    except Exception:  # noqa: BLE001 -- Diagnostic failure must preserve original behavior.
        row = {"kind": "UNKNOWN", "data_unknown": True}
    try:
        sys.stdout.write("ORIGINAL_DECISION_STEP " + json.dumps(row, sort_keys=True) + "\n")
    except Exception:  # noqa: BLE001 -- Unavailable output must preserve the original failure.
        return


async def _one_original_decision_commit(
    actual: system_cases._ActualSettingChain, case: InitialCase
) -> Stale:
    """One genuine approved unit and commit; no post-matrix collection or invented retry."""
    original = actual.original
    assert original.risk._repository is case.owner
    async with original.risk._repository.admission(original.intent.book):
        step = await original.risk._decide(original.intent)
        _observe_original_decision_step(step)
        if type(step) is not risk_engine._Unit:
            raise AssertionError("original single decision did not produce a unit")
        if step.answer.approval is None:
            raise AssertionError("original single decision was not approved")
        outcome = await original.risk._commit(case.owner, step.unit)
        if type(outcome) is not Stale:
            raise AssertionError("original metadata-only commit did not return Stale")
        return outcome


def _actual_negative_work_retired(case: InitialCase, work: NativePaperWork) -> None:
    """Observe the same original retirement; no registry or completed-result DATA is seeded."""
    assert work._consumed
    assert work not in case.owner._works
    assert work not in case.paper._native_returns
    assert work not in case.paper._native_commits
    assert work._physical_commit is None
    assert work._accounted_root is None
    with pytest.raises(InvalidCommit):
        work.check_prewrite()
    with pytest.raises(InvalidCommit):
        work.stale_decision()
    assert not case.owner._closed
    assert case.runtime.repository is case.owner
    assert not case.runtime._job.uncollected


@pytest.mark.parametrize("metadata_change", ["invalidate"])
def test_genuine_stale_refusal_matrix_retires_without_recollection(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, metadata_change: str
) -> None:
    """All original negative families use a fresh genuine context and no aged second collect."""

    async def scenario() -> None:
        errors: list[BaseException] = []
        with _preserve_stale_control_error(errors):
            async with (
                read_cases._active_case(initial_inputs, monkeypatch) as active,
                system_cases._actual_setting_chain(
                    active, initial_inputs, observe_cost=False
                ) as actual,
            ):
                case = active.case
                with _original_preparation_timeline(
                    case.paper.owner.clock.monotonic_ns, scope="GENUINE_NEGATIVE"
                ) as timeline:
                    census = await physical_census(case)
                    await _fresh_actual_manual_funding(actual, case, timeline=timeline)
                    timeline.mark("fresh_helper_return")
                    with (
                        _observe_original_evaluate_fault(timeline=timeline),
                        _genuine_decision_stale_gates() as gates,
                    ):
                        (
                            entered,
                            start,
                            stale_returned,
                            stale,
                            _full_returned,
                            full,
                            selected,
                            returns,
                        ) = gates
                        timeline.mark("gates_armed")
                        timeline.mark("before_negative_task")
                        subject = asyncio.create_task(_one_original_decision_commit(actual, case))
                        try:
                            await read_cases._stage(case, entered, subject)
                            (work,) = selected
                            assert case.owner._works[work] is work._capture
                            assert work._task is subject
                            assert work._physical_commit is None
                            await _advance_genuine_stale_metadata(
                                actual, case, work, metadata_change, monkeypatch
                            )
                            _actual_stale_work_refusal_controls(work, monkeypatch)
                            _actual_clock_publication_refusals(work, monkeypatch)
                            start.set()
                            await read_cases._stage(case, stale_returned, subject)
                            result = _actual_no_effect_stale_return(case, work, returns[0])
                            assert await physical_census(case) == census
                            await _restore_invalidated_clock_before_recollection(
                                case, work, result, metadata_change
                            )
                            stale.set()
                            assert await subject is result.result
                            _actual_negative_work_retired(case, work)
                            assert await physical_census(case) == census
                            assert await case.paper.owner.run(
                                lambda writer: not writer.transaction_active
                            )
                        except BaseException as error:
                            errors.append(error)
                            raise
                        finally:
                            start.set()
                            stale.set()
                            full.set()
                            await _join_stale_subject(subject, errors[0] if errors else None)

    asyncio.run(scenario())


class _VolatileWindows:
    """Hold the first DECISION at three actual windows; observe only, never replace.

    prewrite: original _publish_native_decision entry, before its pre-write check.
    committed: _account_physical entry, after the FULL COMMIT, before accounting.
    accounted: _account_physical return, before the caller's post-FULL check.
    """

    def __init__(self) -> None:
        self.publish = PaperRepository._publish_native_decision
        self.account = native_work.NativePaperRiskRepository._account_physical
        self.decide = RiskEngine._decide
        self.loop = asyncio.get_running_loop()
        self.reached = {name: asyncio.Event() for name in ("prewrite", "committed", "accounted")}
        self.release = {name: threading.Event() for name in self.reached}
        self.selected: list[NativePaperWork] = []
        self.returns: list[tuple[NativePaperWork, object]] = []
        self.decisions: list[int] = []

    def _hold(self, name: str) -> None:
        if self.reached[name].is_set():
            return
        self.loop.call_soon_threadsafe(self.reached[name].set)
        assert self.release[name].wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), f"bounded {name} gate"

    def started(self, actual: CodeType, _offset: int) -> None:
        if actual is self.decide.__code__:
            self.decisions.append(len(self.decisions))
            return
        work = sys._getframe(1).f_locals["work"]
        if type(work) is not NativePaperWork or work._kind is not NativePaperWorkKind.DECISION:
            return
        if actual is self.publish.__code__ and not self.selected:
            self.selected.append(work)
        if self.selected and work is self.selected[0]:
            self._hold("prewrite" if actual is self.publish.__code__ else "committed")

    def returned(self, actual: CodeType, _offset: int, value: object) -> None:
        work = sys._getframe(1).f_locals["work"]
        if type(work) is not NativePaperWork or work._kind is not NativePaperWorkKind.DECISION:
            return
        if actual is self.publish.__code__:
            assert len(self.returns) < 8, "bounded original decision return census exceeded"
            self.returns.append((work, value))
        elif self.selected and work is self.selected[0]:
            self._hold("accounted")


@contextmanager
def _genuine_decision_volatile_gates() -> Iterator[_VolatileWindows]:
    windows = _VolatileWindows()
    codes = (windows.publish.__code__, windows.account.__code__)
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    events = monitor.events
    monitor.use_tool_id(tool, "genuine-decision-volatile-windows")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, events.PY_START, windows.started) is None
        assert monitor.register_callback(tool, events.PY_RETURN, windows.returned) is None
        for code in codes:
            monitor.set_local_events(tool, code, events.PY_START | events.PY_RETURN)
        monitor.set_local_events(tool, windows.decide.__code__, events.PY_START)
        yield windows
    finally:
        subject_error = sys.exception()
        for event in windows.release.values():
            event.set()
        try:
            for code in (*codes, windows.decide.__code__):
                monitor.set_local_events(tool, code, 0)
            monitor.register_callback(tool, events.PY_START, None)
            monitor.register_callback(tool, events.PY_RETURN, None)
            monitor.free_tool_id(tool)
            assert PaperRepository._publish_native_decision is windows.publish
            assert native_work.NativePaperRiskRepository._account_physical is windows.account
            assert RiskEngine._decide is windows.decide
            assert tuple(monitor.get_tool(index) for index in range(6)) == before
        except Exception:
            if subject_error is None:
                raise


async def _advance_genuine_refresh(
    chain: actor_cases._ControlledManualChain, case: InitialCase
) -> None:
    """One original legacy QUALITY pass and one owned Clock probe; no financial change.

    The emitting peer and the 1 Hz publisher may win the probe's whole-Root CAS; the
    original STALE is retried within the functional bound and never counted.
    """
    source = chain.plans._owned().market
    hub = source._hub_required()
    assert hub._store._source_operations._sink is source
    assert source._controller is case.owner.market_source()
    before = case.owner._capture_root()
    passes = hub._publisher.passes
    hub._publisher.run_pass()
    assert hub._publisher.passes >= passes + 1
    clock = case.paper.owner.clock
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * domain_clock.NS_PER_MS
    while (await case.clock.service.refresh_once()) is not ClockRefreshResult.INSTALLED:
        assert clock.monotonic_ns() < deadline, "no owned Clock probe installed"
        await asyncio.sleep(0.01)
    current = case.owner._capture_root()
    assert current.market is not before.market
    assert current.clock is not before.clock
    assert current.head == before.head
    assert all(
        getattr(current, name) is getattr(before, name)
        for name in ("books", "receipts", "contexts", "records")
    )


async def _one_accepted_volatile_full(
    case: InitialCase, windows: _VolatileWindows, intake: object, prior: tuple[Any, ...]
) -> None:
    """One collection, one FULL consumed by its caller; the accounted children retained."""
    answer = getattr(intake, "answer", None)
    assert answer is not None
    assert answer.approval is not None, answer.verdict
    answer.approval.verify()
    assert windows.decisions == [0], "one collection, no Retry"
    (work,) = windows.selected
    assert [pair[0] for pair in windows.returns] == [work]
    result = windows.returns[0][1]
    assert type(result) is PaperDecisionCalculation
    assert result.after is not None
    assert type(result.result) is Committed
    accounted, current = work._accounted_root, case.owner._capture_root()
    assert accounted is not None
    assert work._accounted_lineage is not None
    assert work._accounted_lineage.root is accounted
    assert all(
        getattr(current, name) is getattr(accounted, name)
        for name in ("books", "receipts", "contexts", "records")
    )
    assert current.clock is not accounted.clock
    assert current.market is not accounted.market
    assert work._consumed
    assert not case.owner._closed
    assert case.runtime.repository is case.owner
    assert not case.owner._works
    assert not case.runtime._job.uncollected
    after = await physical_census(case)
    added = [row for row in after[1] if row not in prior[1]]
    assert [row[1] for row in added] == [PAPER_RISK_EVENT_KIND]


def _lifetime_precedes_volatile_acceptance(
    work: NativePaperWork, monkeypatch: pytest.MonkeyPatch
) -> None:
    """N3: with a V-accepted successor present, every lifetime refusal still wins (G8 first)."""
    current = work._owner._capture_root()
    assert current is not work._accounted_root
    work.check(caller=False)  # The V successor alone is accepted after the FULL.
    deadline = work._deadline_ns
    assert type(deadline) is int
    clock = work._controller._clock
    for patched, value, message in (
        (work._owner, ("_closed", True), "lifetime/root/task changed"),
        (work._owner, ("_clock_controller", object()), "lifetime/root/task changed"),
        (work, ("_consumed", True), "lifetime/root/task changed"),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(patched, *value)
            with pytest.raises(InvalidCommit, match=message):
                work.check(caller=False)
    with monkeypatch.context() as patch:
        patch.setattr(clock, "monotonic_ns", lambda: deadline)
        with pytest.raises(InvalidCommit, match="original observation horizon expired"):
            work.check(caller=False)
    work.check(caller=False)


def test_genuine_decision_accepts_volatile_refresh_in_every_write_window(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A QUALITY pass and an owned Clock probe in each window never revoke or Stale.

    Removing V from the pre-write check makes the first return a no-effect Stale;
    removing it from G7 or the post-FULL check revokes the runtime.
    """

    async def scenario() -> None:
        errors: list[BaseException] = []
        with _preserve_stale_control_error(errors):
            async with (
                read_cases._active_case(initial_inputs, monkeypatch) as active,
                actor_cases._controlled_manual_chain(
                    active, initial_inputs, observe_cost=False, emitting=True
                ) as chain,
            ):
                case = active.case
                prior = await physical_census(case)
                with _genuine_decision_volatile_gates() as windows:
                    reached, release = windows.reached, windows.release
                    selected = windows.selected
                    subject = asyncio.create_task(
                        chain.intake.evaluate(
                            chain.intent,
                            actor_cases._ActualPaperOccupancy(chain.records).occupied(chain.intent),
                        )
                    )
                    try:
                        for window in ("prewrite", "committed", "accounted"):
                            await read_cases._stage(case, reached[window], subject)
                            (work,) = selected
                            assert work._task is subject
                            assert (work._accounted_root is None) is (window != "accounted")
                            await _advance_genuine_refresh(chain, case)
                            if window == "accounted":
                                _lifetime_precedes_volatile_acceptance(work, monkeypatch)
                            release[window].set()
                        intake = await subject
                    except BaseException as error:
                        errors.append(error)
                        raise
                    finally:
                        for event in release.values():
                            event.set()
                        await _join_stale_subject(subject, errors[0] if errors else None)
                await _one_accepted_volatile_full(case, windows, intake, prior)

    asyncio.run(scenario())


def test_stale_control_preserves_original_error_through_subject_and_fixture_cleanup() -> None:
    """Harness-only error DATA: a cleanup failure cannot make the first exception disappear."""
    first = RuntimeError("original stale-control failure")
    subject_error = RuntimeError("subject cleanup failure")
    fixture_error = RuntimeError("fixture cleanup failure")

    async def cleanup_subject() -> None:
        raise subject_error

    async def original_failure() -> None:
        raise first

    async def scenario() -> None:
        errors: list[BaseException] = []
        subject = asyncio.create_task(cleanup_subject())

        async def exercise() -> None:
            with _preserve_stale_control_error(errors):
                try:
                    try:
                        await original_failure()
                    except BaseException as error:
                        errors.append(error)
                        raise
                    finally:
                        await _join_stale_subject(subject, errors[0])
                finally:
                    raise fixture_error

        with pytest.raises(RuntimeError) as caught:
            await exercise()
        assert caught.value is first
        assert caught.value.__cause__ is fixture_error
        assert subject.done()
        assert not subject.cancelled()
        assert subject.exception() is subject_error
        assert first.__notes__ == [
            "STALE_CONTROL_SUBJECT_CLEANUP_SECONDARY:RuntimeError",
            "STALE_CONTROL_FIXTURE_CLEANUP_SECONDARY:RuntimeError",
        ]

    asyncio.run(scenario())


@contextmanager
def _observe_original_evaluate_fault(
    *,
    timeline: _OriginalPreparationTimeline | None = None,
    expected: tuple[object, object, object] | None = None,
) -> Iterator[None]:
    """Bounded exception type/code DATA at the actual fail-closed risk boundary."""
    original = RiskEngine._evaluate_fault
    code, monitor = original.__code__, sys.monitoring
    forecast = funding_source._forecast
    funding_code, timing_codes, returns = (
        forecast.__code__,
        _preparation_codes(timeline),
        _make_return_cause(expected),
    )
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    rows: list[dict[str, object]] = []
    observation_failed = overflow = False

    def entered(actual: CodeType, _offset: int) -> None:
        nonlocal observation_failed, overflow
        if _record_preparation_entry(timeline, timing_codes, actual) or actual is not code:
            return
        if len(rows) >= 8:
            overflow = True
            return
        try:
            error = sys.exception()
            trace = None if error is None else error.__traceback__
            frames: list[tuple[str, str, int]] = []
            funding_pair: dict[str, object] | None = None
            while trace is not None and len(frames) < 16:
                frame_code = trace.tb_frame.f_code
                if frame_code is funding_code:
                    funding_pair = _original_funding_pair_facts(
                        trace.tb_frame.f_locals, timeline=timeline
                    )
                frames.append((frame_code.co_filename, frame_code.co_name, trace.tb_lineno))
                trace = trace.tb_next
            rows.append(
                {
                    "stage": sys._getframe(1).f_locals["stage"],
                    "exception_type": None
                    if error is None
                    else (type(error).__module__, type(error).__qualname__),
                    "trace_code_lines": frames,
                    "trace_overflow": trace is not None,
                    "funding_pair_predicates": funding_pair,
                }
            )
        except Exception:  # noqa: BLE001 -- Diagnostic must preserve the original refusal.
            observation_failed = True

    monitor.use_tool_id(tool, "original-paper-evaluate-fault")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.get_local_events(tool, code) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        _arm_preparation_codes(
            timeline, tool, timing_codes, monitor=monitor, fault_code=code, returns=returns
        )
        yield
    finally:
        subject_error = sys.exception()
        try:
            _clear_preparation_codes(
                tool, timing_codes, monitor=monitor, fault_code=code, returns=returns
            )
            monitor.register_callback(tool, monitor.events.PY_START, None)
            monitor.free_tool_id(tool)
            assert RiskEngine._evaluate_fault is original
            assert funding_source._forecast is forecast
            _finish_preparation_observer(timeline, tool, timing_codes, returns=returns)
            assert tuple(monitor.get_tool(index) for index in range(6)) == before
            sys.stdout.write(
                "ORIGINAL_EVALUATE_FAULT "
                + json.dumps(
                    {
                        "rows": rows,
                        "observation_failed": observation_failed,
                        "overflow": overflow,
                        "retired": True,
                        "scope": "DIAGNOSTIC_NOT_PERFORMANCE_OR_ACCEPTANCE",
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        except Exception:  # Preserve the exact original scenario failure.
            if subject_error is None:
                raise


def _original_writer_body(code: CodeType) -> CodeType:
    writers = [
        value
        for value in code.co_consts
        if isinstance(value, type(code)) and value.co_name == "publish"
    ]
    assert len(writers) == 1
    return writers[0]


@contextmanager
def _observe_original_stale_refusal() -> Iterator[None]:
    """Freeze only clause booleans at the actual original no-effect guard raise."""
    original = NativePaperWork.stale_decision
    code, monitor = original.__code__, sys.monitoring
    store_publisher = PaperRepository._publish_native_decision
    writer_code = _original_writer_body(store_publisher.__code__)
    source, first = inspect.getsourcelines(original)
    lines = [
        first + index
        for index, line in enumerate(source)
        if 'raise InvalidCommit("native PAPER unchanged pre-write metadata refusal required")'
        in line
    ]
    assert len(lines) == 1
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    rows: list[dict[str, object]] = []
    observation_failed = overflow = False

    def reached(actual: CodeType, line: int) -> None:
        nonlocal observation_failed, overflow
        if actual is not code or line != lines[0]:
            return
        if len(rows) >= 8:
            overflow = True
            return
        try:
            local = sys._getframe(1).f_locals
            work, current = local["self"], local["current"]
            parent = sys._getframe(1).f_back
            parent_original = parent is not None and parent.f_code is writer_code
            outer = (
                parent.f_locals.get("prewrite_stale")
                if parent is not None and parent.f_code is writer_code
                else None
            )
            parent_work = (
                parent.f_locals.get("work")
                if parent is not None and parent.f_code is writer_code
                else None
            )
            captured = work._capture
            prior = captured.before
            rows.append(
                {
                    "exact_work": type(work) is NativePaperWork,
                    "outer_prewrite_stale": outer if type(outer) is bool else None,
                    "parent_is_original_writer_publish": parent_original,
                    "parent_work_is_same": parent_work is work,
                    "exact_current_root": type(current) is _Root,
                    "exact_prior_root": type(prior) is _Root,
                    "current_head_exact_str": type(current.head) is str
                    if type(current) is _Root
                    else None,
                    "prior_head_exact_str": type(prior.head) is str
                    if type(prior) is _Root
                    else None,
                    "decision": captured.kind is NativePaperWorkKind.DECISION,
                    "has_deadline": captured.deadline_ns is not None,
                    "has_accounted_root": work._accounted_root is not None,
                    "has_physical_commit": work._physical_commit is not None,
                    "has_physical_result": work._physical_result is not None,
                    "has_publication": work._publication is not None,
                    "has_cut": work._cut is not None,
                    "consumed": work._consumed,
                    "owner_closed": work._owner._closed,
                    "same_root": current is prior,
                    "same_root_type": type(current) is type(prior),
                    "same_head": current.head == prior.head
                    if type(current) is _Root
                    and type(prior) is _Root
                    and type(current.head) is str
                    and type(prior.head) is str
                    else None,
                    "same_root_fields": {
                        name: getattr(current, name) is getattr(prior, name)
                        for name in ("books", "receipts", "contexts", "records", "clock", "market")
                    }
                    if type(current) is _Root and type(prior) is _Root
                    else None,
                }
            )
        except Exception:  # noqa: BLE001 -- Preserve the original actual guard exception.
            observation_failed = True

    monitor.use_tool_id(tool, "original-paper-stale-refusal")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.get_local_events(tool, code) == 0
        assert monitor.register_callback(tool, monitor.events.LINE, reached) is None
        monitor.set_local_events(tool, code, monitor.events.LINE)
        yield
    finally:
        subject_error = sys.exception()
        try:
            monitor.set_local_events(tool, code, 0)
            monitor.register_callback(tool, monitor.events.LINE, None)
            monitor.free_tool_id(tool)
            assert NativePaperWork.stale_decision is original
            assert PaperRepository._publish_native_decision is store_publisher
            assert tuple(monitor.get_tool(index) for index in range(6)) == before
            sys.stdout.write(
                "ORIGINAL_STALE_REFUSAL "
                + json.dumps(
                    {
                        "rows": rows,
                        "observation_failed": observation_failed,
                        "overflow": overflow,
                        "retired": True,
                        "scope": "DIAGNOSTIC_NOT_PERFORMANCE_OR_ACCEPTANCE",
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        except Exception:  # Preserve the exact original scenario failure.
            if subject_error is None:
                raise


def _bounded_relative_age_ns(value: object) -> int | None:
    """Relative selected-local diagnostic only; never read a Clock or print an epoch."""
    if type(value) is int and -(1 << 63) <= value < (1 << 63):
        return value
    return None


def _original_funding_pair_facts(
    local: Mapping[str, Any],
    *,
    timeline: _OriginalPreparationTimeline | None = None,
) -> dict[str, object]:
    """Predicates from immutable locals of the original failed forecast, no fresh read."""
    if not all(
        name in local
        for name in (
            "rows",
            "mark",
            "point",
            "history",
            "observation",
            "key",
            "max_age_ns",
            "received",
        )
    ):
        return {"original_pair_locals_complete": False}
    rows, mark, point = local["rows"], local["mark"], local["point"]
    history, observation = local["history"], local["observation"]
    key, age, received = local["key"], local["max_age_ns"], local["received"]
    facts: dict[str, object] = {
        "original_pair_locals_complete": True,
        "two_rows": len(rows) == 2,
        "history_ordered": rows[0].funding_time_ms < rows[1].funding_time_ms
        if len(rows) == 2
        else None,
        "regular_rates_only": all(row.rate_type in (None, "Regular") for row in rows),
        "next_funding_matches": history.next_funding_ms == mark.next_funding_ms,
        "funding_interval_matches": mark.next_funding_ms - rows[1].funding_time_ms
        == rows[1].funding_time_ms - rows[0].funding_time_ms
        if len(rows) == 2
        else None,
        "event_in_current_interval": rows[1].funding_time_ms <= mark.event_ms < mark.next_funding_ms
        if len(rows) == 2
        else None,
        "settlement_after_original_point": mark.next_funding_ms * 1_000_000 > point.utc_ns,
        "original_receipt_age_in_limit": 0 <= point.mono_ns - received <= age,
        "original_event_age_in_limit": 0 <= point.utc_ns - mark.event_ms * 1_000_000 <= age,
        "original_signed_receipt_age_ns": _bounded_relative_age_ns(point.mono_ns - received),
        "original_signed_event_age_ns": _bounded_relative_age_ns(
            point.utc_ns - mark.event_ms * 1_000_000
        ),
        "original_max_age_ns": _bounded_relative_age_ns(age),
        "original_body_page_point_order": observation.body_available_mono_ns
        <= observation.page_accepted_mono_ns
        <= point.mono_ns,
        "request_symbol_matches": observation.page.request.symbol == key.symbol,
        "request_venue_matches": observation.page.request.venue is key.segment,
    }
    if timeline is not None:
        timeline.point("original_forecast_point", point.mono_ns)
    return facts


def test_native_paper_primary_effect_receiver_pins_its_subject_constants() -> None:
    assert PAPER_RISK_EVENT_KIND == "PAPER_RISK_PUBLICATION_V2"
    assert domain_clock.NS_PER_MS == 1000000
