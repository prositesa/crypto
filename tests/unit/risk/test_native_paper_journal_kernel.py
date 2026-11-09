"""MODEL JOURNAL crossjoins over original E2/H1 algorithms; never native issuance."""

from dataclasses import replace
from hashlib import sha256
from types import MappingProxyType

import pytest
from pydantic import TypeAdapter

from tests.unit.risk.test_paper_native_issuer import _paper_dispatch_record, _paper_graph_data
from tests.unit.risk.test_reservations import _reserved, _spec
from trader.risk.memory_store import InvalidCommit, _lifecycle, _Root, _transition
from trader.risk.native_paper import (
    NativePaperMachineSnapshot,
    PaperRiskGraph,
    decode_paper_step,
    encode_paper_root,
    prepare_native_paper_journal,
    replay_paper_step,
)
from trader.risk.reservations import Dispatch
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    LocalAction,
    LocalEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationPhase,
)


def _journal_data() -> tuple[_Root, NativePaperMachineSnapshot, DispatchRecord, OrderRecord]:
    # Explicit DATA does not manufacture a retained approval or original actor.
    record = _paper_dispatch_record()
    assert record.quantity is not None
    assert record.client_id is not None
    spec = _spec(
        quantity=record.quantity, intent_id=record.key.intent_id, trade_ref=record.trade_id
    )
    event = ReservationEvent(
        ReservationEventKind.DISPATCH,
        content_hash({"dispatch": record.body(), "reservation": spec.original.reservation_id}),
        OrderBinding(
            record.scope.book, record.instrument, spec.original.trade_ref, record.client_id
        ),
        None,
        record.request_hash,
    )
    original = _paper_graph_data()
    transitioned = _transition(
        _reserved(spec), _lifecycle(Dispatch(spec.original.reservation_id, event))
    )
    assert transitioned.changed
    assert not transitioned.faults
    book = replace(original.books[RiskBook.PAPER], ledger=transitioned.ledger)
    root = replace(original, books=MappingProxyType({RiskBook.PAPER: book}))
    order = OrderRecord(
        record.scope,
        record.instrument,
        record.family,
        record.client_id,
        record.quantity,
        1_000_000,
        None,
        None,
        state=OrderState.CREATED,
    )
    digest = sha256(encode_paper_root(root)).hexdigest()
    machine = NativePaperMachineSnapshot(
        "b" * 64,
        digest,
        ((record.key, canonical_bytes(record.body()).decode("ascii")),),
        (
            (
                record.key,
                canonical_bytes(loads_strict(TypeAdapter(OrderRecord).dump_json(order))).decode(
                    "ascii"
                ),
            ),
        ),
        ((record.key, "CREATED"),),
    )
    return root, machine, record, order


def test_journal_tx2_reuses_original_e2_without_a_financial_step() -> None:
    root, machine, record, order = _journal_data()
    evidence = LocalEvidence(LocalAction.TX2_COMMITTED, 1, 1, record.horizon_local_ns)
    expected, effects = apply_evidence(order, evidence)
    result = prepare_native_paper_journal(
        root, machine, record, evidence, parent=machine.risk_digest
    )
    assert result.applied
    assert result.before is root
    assert result.after is None
    assert result.step is None
    assert result.order == expected
    assert result.order.state is OrderState.SENT
    assert effects == ()
    assert root.books[RiskBook.PAPER].ledger.items[0].phase is ReservationPhase.DISPATCHED


@pytest.mark.parametrize("action", [LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2])
def test_journal_o2_replays_original_terminal_without_a_risk_record(action: LocalAction) -> None:
    root, machine, record, order = _journal_data()
    evidence = LocalEvidence(action, 1)
    result = prepare_native_paper_journal(
        root, machine, record, evidence, parent=machine.risk_digest
    )
    assert result.applied
    assert result.after is not None
    assert result.step is not None
    assert result.order == apply_evidence(order, evidence)[0]
    assert result.order.state is OrderState.REJECTED
    assert result.after.books[RiskBook.PAPER].ledger.items[0].phase is ReservationPhase.RELEASED
    assert root.books[RiskBook.PAPER].ledger.items[0].phase is ReservationPhase.DISPATCHED
    assert result.after.records == root.records
    assert decode_paper_step(result.step).records == ()
    replayed = replay_paper_step(root, result.step, machine.risk_digest)
    assert encode_paper_root(replayed) == encode_paper_root(result.after)
    graph = PaperRiskGraph(encode_paper_root(root))
    graph.check_journal_step(record, order, evidence, result.step)


def test_journal_refuses_a_changed_audited_record_body() -> None:
    root, machine, record, _order = _journal_data()
    changed = replace(record, recv_window_ms=record.recv_window_ms + 1)
    with pytest.raises(InvalidCommit, match="native PAPER journal original TX1 changed"):
        prepare_native_paper_journal(
            root,
            machine,
            changed,
            LocalEvidence(LocalAction.NOT_SENT, 1),
            parent=machine.risk_digest,
        )
    assert machine.dispatch_states == ((record.key, "CREATED"),)


def test_journal_refuses_a_foreign_financial_predecessor() -> None:
    root, machine, record, _order = _journal_data()
    with pytest.raises(InvalidCommit, match="native PAPER original journal inputs required"):
        prepare_native_paper_journal(
            root, machine, record, LocalEvidence(LocalAction.NOT_SENT, 1), parent="f" * 64
        )
    assert root.books[RiskBook.PAPER].ledger.items[0].phase is ReservationPhase.DISPATCHED


def test_journal_replay_cannot_pair_tx2_with_an_o2_financial_release() -> None:
    root, machine, record, order = _journal_data()
    release = prepare_native_paper_journal(
        root, machine, record, LocalEvidence(LocalAction.NOT_SENT, 1), parent=machine.risk_digest
    )
    assert release.step is not None
    graph = PaperRiskGraph(encode_paper_root(root))
    with pytest.raises(InvalidCommit, match="TX2"):
        graph.check_journal_step(
            record,
            order,
            LocalEvidence(LocalAction.TX2_COMMITTED, 1, 1, record.horizon_local_ns),
            release.step,
        )
