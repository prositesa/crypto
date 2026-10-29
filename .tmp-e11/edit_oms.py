from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
p = ROOT / "src/trader/execution/oms.py"
s = p.read_text(encoding="utf-8")
rep = [
("""from trader_domain.exec_machine import (
    EffectKind,
    EvidenceSource,
    OrderEffect,
""", """from trader_domain.exec_machine import (
    EffectKind,
    EvidenceSource,
    LocalEvidence,
    OrderEffect,
"""),
("""from trader_domain.exec_publication import (
    FillDisposition,
""", """from trader_domain.exec_publication import (
    NEVER_SENT_ACTIONS,
    FillDisposition,
"""),
("from trader_domain.risk_ports import AuditWriteError\n",
 "from trader_domain.outcomes import OutcomeClass\nfrom trader_domain.risk_ports import AuditWriteError\n"),
# fill publisher closes the dispatch on FILLED
("""        insert_pending(writer, fill_row, fill_sequence)
        replace_pending(writer, row, previous, self._owner.clock, context, "OMS_ORDER_FILLED")
        keep_pending(writer, self._owner, ledger, snapshot.revision)
""", """        insert_pending(writer, fill_row, fill_sequence)
        replace_pending(writer, row, previous, self._owner.clock, context, "OMS_ORDER_FILLED")
        if request.updated.state is OrderState.FILLED:
            self._journal.close_pending(
                writer,
                request.key,
                state="OUTCOME",
                outcome_class=None,
                exchange_id=request.updated.order_id,
            )
        keep_pending(writer, self._owner, ledger, snapshot.revision)
"""),
# prepare_order_outcome accepts the never-sent local fact
("""    def prepare_order_outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> PreparedOrderOutcome:
        \"\"\"Read native terminal/UNKNOWN facts; unseen fills need their actual producer.\"\"\"
        self.verify_native_owner()
        if (
            type(key) is not DispatchKey
            or type(order) is not OrderRecord
            or type(evidence) is not OrderEvidence
        ):
            raise TypeError("native dispatch, order and evidence values required")
        updated, effects = apply_evidence(order, evidence)
""", """    def prepare_order_outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> PreparedOrderOutcome:
        \"\"\"Read native terminal/UNKNOWN facts; unseen fills need their actual producer.

        A LocalEvidence NOT_SENT or RESTART_NO_TX2 on a CREATED order is O2: the order ends
        REJECTED(NOT_SENT), its dispatch row closes NOT_SENT and the whole reservation is
        released in the same FULL financial transaction.
        \"\"\"
        self.verify_native_owner()
        if (
            type(key) is not DispatchKey
            or type(order) is not OrderRecord
            or type(evidence) not in {OrderEvidence, LocalEvidence}
        ):
            raise TypeError("native dispatch, order and evidence values required")
        if type(evidence) is LocalEvidence and (
            evidence.action not in NEVER_SENT_ACTIONS or order.state is not OrderState.CREATED
        ):
            raise OmsEffectError(())
        updated, effects = apply_evidence(order, evidence)
"""),
# dispatch close in the outcome transaction
("""        context = AuditContext(previous.origin, "execution.oms.outcome", previous.book)
        replace_pending(
            writer, row, previous, self._owner.clock, context, "OMS_ORDER_OUTCOME_STATE"
        )
        keep_pending(writer, self._owner, step.ledger, ledger.revision)
""", """        context = AuditContext(previous.origin, "execution.oms.outcome", previous.book)
        replace_pending(
            writer, row, previous, self._owner.clock, context, "OMS_ORDER_OUTCOME_STATE"
        )
        _close_dispatch(self._journal, writer, data.key, data.evidence, updated, data.kind)
        keep_pending(writer, self._owner, step.ledger, ledger.revision)
"""),
]
for a, b in rep:
    assert s.count(a) == 1, a[:90]
    s = s.replace(a, b)
anchor = "def _identity(row: OrderRow, order: OrderRecord, key: DispatchKey) -> bool:\n"
add = '''def _close_dispatch(
    journal: DbJournal,
    writer: WriterConnection,
    key: DispatchKey,
    evidence: OrderEvidence | LocalEvidence,
    order: OrderRecord,
    kind: OrderOutcomeKind,
) -> None:
    """Close the dispatch row with its order's terminal outcome; UNKNOWN keeps it SENT."""
    if kind is OrderOutcomeKind.UNKNOWN:
        return
    if type(evidence) is LocalEvidence:
        journal.close_pending(
            writer, key, state="NOT_SENT", outcome_class=OutcomeClass.NOT_SENT.value, exchange_id=None
        )
        return
    result = evidence.result if type(evidence) is OrderEvidence else None
    journal.close_pending(
        writer,
        key,
        state="OUTCOME",
        outcome_class=None if result is None else result.outcome.outcome_class.value,
        exchange_id=order.order_id,
    )


'''
assert s.count(anchor) == 1
s = s.replace(anchor, add + anchor)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
