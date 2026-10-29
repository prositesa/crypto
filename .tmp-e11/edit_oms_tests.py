from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
p = ROOT / "tests/unit/execution/test_native_oms_outcome.py"
s = p.read_text(encoding="utf-8")
rep = [
    (
        "from trader.execution.oms import OMS, OmsConflictError\n",
        "from trader.execution.oms import OMS, OmsConflictError, OmsEffectError\n",
    ),
    (
        "from trader.store.repos.risk_publication import RiskPublicationRepository\n",
        "from trader.store.journal_db import key_text\n"
        "from trader.store.repos.base import load_row\n"
        "from trader.store.repos.models import DispatchRow\n"
        "from trader.store.repos.risk_publication import RiskPublicationRepository\n",
    ),
    (
        "from trader_domain.exec_machine import EffectKind, EvidenceSource, OrderEvidence, OrderState\n",
        "from trader_domain.exec_machine import (\n    EffectKind,\n    EvidenceSource,\n"
        "    LocalAction,\n    LocalEvidence,\n    OrderEvidence,\n    OrderState,\n)\n",
    ),
]
for a, b in rep:
    assert s.count(a) == 1, a
    s = s.replace(a, b)
anchor = "def classified_evidence(current: NativeFillRig, outcome: OutcomeClass) -> OrderEvidence:\n"
add = '''@contextmanager
def native_created_rig(tmp_path: Path) -> Iterator[NativeFillRig]:
    """Real native TX1 only: the order is CREATED and no tx2 was ever committed."""
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        entry = publication(risk)

        async def commit() -> EntryCommitted:
            async with risk.engine.prepare_entry(risk.world.intents[0]) as prepared:
                result = entry.commit(prepared, dispatch_data(prepared))
                assert isinstance(result, EntryCommitted)
                return result

        accepted = asyncio.run(commit())
        record = accepted.dispatch
        assert record is not None
        assert record.quantity is not None
        assert record.client_id is not None
        journal = risk.runtime.journal
        oms = OMS(journal)
        created = order(
            OrderState.CREATED,
            quantity=record.quantity,
            client_id=record.client_id,
            scope=record.scope,
            key=record.instrument,
            family=record.family,
        )
        snapshot = risk.durable.repository.read(RiskBook.LIVE)
        assert snapshot is not None
        current = FillRig(risk.runtime, journal, oms, record, created, snapshot.ledger)
        yield NativeFillRig(risk, current, NativeOmsPublication(oms, risk.durable))


def dispatch_row(current: NativeFillRig) -> DispatchRow:
    key = key_text(current.fill.dispatch.key)
    clock = current.fill.journal.clock
    row = current.fill.journal.owner.call(
        lambda writer: load_row(writer, DispatchRow, (key,), clock)
    )
    assert row is not None
    return row


'''
assert s.count(anchor) == 1
s = s.replace(anchor, add + anchor)
s += '''

@pytest.mark.parametrize("action", [LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2])
def test_never_sent_created_order_is_rejected_and_releases_its_reservation_atomically(
    tmp_path: Path, action: LocalAction
) -> None:
    """O2: a CREATED order that never reached tx2 ends REJECTED(NOT_SENT) in one FULL
    transaction with its dispatch row, the reservation release, audit and outbox."""
    with native_created_rig(tmp_path) as current:
        before = decode_state(current.risk.durable.repository.financial_snapshot())
        count = financial_count(current)
        assert dispatch_row(current).state == "CREATED"
        assert current.fill.order.state is OrderState.CREATED
        assert before.books[0].ledger.items[0].retained_units == Fraction(
            current.fill.order.quantity
        )
        fact = LocalEvidence(action, 11_000_000_000)
        result = current.publisher.outcome(current.fill.dispatch.key, current.fill.order, fact)
        assert result.order.state is OrderState.REJECTED
        assert not result.duplicate
        assert tuple(effect.kind for effect in result.effects) == (
            EffectKind.INTENT_FAILED,
            EffectKind.RELEASE_RESERVATION,
        )
        item = result.ledger.items[0]
        assert item.phase is ReservationPhase.RELEASED
        assert item.retained_units == 0
        assert item.known_filled_units == 0
        after = decode_state(current.risk.durable.repository.financial_snapshot())
        assert after == replace(
            before,
            books=(
                replace(
                    before.books[0], revision=before.books[0].revision + 1, ledger=result.ledger
                ),
            ),
        )
        assert financial_count(current) == count + 1
        row = dispatch_row(current)
        assert (row.state, row.outcome_class, row.exchange_id) == ("NOT_SENT", "NOT_SENT", None)
        assert row.sent_utc_ns is None
        stored = stored_order(current.fill)
        assert stored.state == "REJECTED"
        assert stored.terminal_unfilled_qty == current.fill.order.quantity
        assert outbox(current.fill)[-1].kind == "ORDER_REJECTED"
        assert fill_count(current.fill) == 0
        assert_current(current)
        again = current.publisher.outcome(current.fill.dispatch.key, current.fill.order, fact)
        assert again.duplicate
        assert again.order == result.order
        assert again.effects == result.effects
        assert financial_count(current) == count + 1
        assert current.fill.journal.claim_sent(current.fill.dispatch) is False
        assert dispatch_row(current).state == "NOT_SENT"


@pytest.mark.parametrize(
    "action",
    [LocalAction.TX2_COMMITTED, LocalAction.CANCEL_SENT, LocalAction.RESTART_UNRESOLVED],
)
def test_only_never_sent_local_facts_can_publish_a_created_outcome(
    tmp_path: Path, action: LocalAction
) -> None:
    with native_created_rig(tmp_path) as current:
        count = financial_count(current)
        with pytest.raises(OmsEffectError):
            current.publisher.outcome(
                current.fill.dispatch.key,
                current.fill.order,
                LocalEvidence(action, 11_000_000_000),
            )
        assert financial_count(current) == count
        assert dispatch_row(current).state == "CREATED"
        assert stored_order(current.fill).state == "CREATED"


def test_never_sent_fact_cannot_reject_an_order_already_handed_to_the_gate(
    tmp_path: Path,
) -> None:
    with native_sent_rig(tmp_path) as current:
        count = financial_count(current)
        with pytest.raises(OmsEffectError):
            current.publisher.outcome(
                current.fill.dispatch.key,
                current.fill.order,
                LocalEvidence(LocalAction.NOT_SENT, 11_000_000_000),
            )
        assert financial_count(current) == count
        assert dispatch_row(current).state == "SENT"


@pytest.mark.parametrize(
    ("outcome", "state", "dispatch"),
    [
        (OutcomeClass.REJECTED, OrderState.REJECTED, ("OUTCOME", "REJECTED")),
        (OutcomeClass.NOT_SENT, OrderState.REJECTED, ("OUTCOME", "NOT_SENT")),
        (OutcomeClass.INDETERMINATE, OrderState.UNKNOWN, ("SENT", None)),
    ],
)
def test_terminal_outcome_closes_the_sent_dispatch_and_unknown_keeps_it_open(
    tmp_path: Path, outcome: OutcomeClass, state: OrderState, dispatch: tuple[str, str | None]
) -> None:
    with native_sent_rig(tmp_path) as current:
        evidence = classified_evidence(current, outcome)
        result = current.publisher.outcome(current.fill.dispatch.key, current.fill.order, evidence)
        assert result.order.state is state
        row = dispatch_row(current)
        assert (row.state, row.outcome_class) == dispatch
        assert row.exchange_id is None


@pytest.mark.parametrize("complete", [False, True])
def test_final_fill_closes_the_dispatch_with_the_exchange_order_id(
    tmp_path: Path, *, complete: bool
) -> None:
    with native_fill_rig(tmp_path) as current:
        evidence = (
            fill_evidence(current.fill, OrderStatus.FILLED, current.fill.order.quantity)
            if complete
            else partial(current)
        )
        result = current.publisher.fill(current.fill.dispatch.key, current.fill.order, evidence)
        row = dispatch_row(current)
        if complete:
            assert result.order.state is OrderState.FILLED
            assert result.order.order_id is not None
            assert (row.state, row.outcome_class, row.exchange_id) == (
                "OUTCOME",
                None,
                result.order.order_id,
            )
        else:
            assert (row.state, row.outcome_class, row.exchange_id) == ("SENT", None, None)
'''
p.write_text(s, encoding="utf-8", newline="\n")

p = ROOT / "tests/unit/execution/test_ownership_supplier.py"
s = p.read_text(encoding="utf-8")
a = "from tests.unit.execution.test_native_oms_outcome import native_fill_rig\n"
assert s.count(a) == 1
s = s.replace(
    a,
    "from tests.unit.execution.test_native_oms_outcome import native_created_rig, native_fill_rig\n",
)
a = "from trader_domain.exec_machine import OrderState\n"
assert s.count(a) == 1
s = s.replace(a, "from trader_domain.exec_machine import LocalAction, LocalEvidence, OrderState\n")
anchor = (
    '@pytest.mark.parametrize("owner_origin", [IntentOrigin.AI, IntentOrigin.MANUAL])\n'
    "def test_actual_system_reduce_record_uses_entry_trade_lineage_not_an_invented_owner(\n"
)
assert s.count(anchor) == 1
add = '''def test_never_sent_outcome_frees_the_symbol_and_the_reserved_money(tmp_path: Path) -> None:
    """O2: before the NOT_SENT outcome the CREATED order and its held reservation occupy the
    symbol; after it nothing does, with no restart recovery needed."""
    with native_created_rig(tmp_path) as rig:
        intent = rig.risk.world.intents[0]
        balance(rig.risk.runtime, intent)
        source = StoreOccupiedInstruments(
            rig.risk.runtime.intents, rig.risk.durable, book_terms=rig.risk.world.policy.book_terms
        )
        assert source.occupied(intent).owner(intent.instrument_key) is intent.origin
        fact = LocalEvidence(LocalAction.NOT_SENT, 11_000_000_000)
        result = rig.publisher.outcome(rig.fill.dispatch.key, rig.fill.order, fact)
        assert result.order.state is OrderState.REJECTED
        assert source.occupied(intent).owner(intent.instrument_key) is None


'''
s = s.replace(anchor, add + anchor)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
