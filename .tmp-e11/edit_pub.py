from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
p = ROOT / "src/trader_domain/exec_publication.py"
s = p.read_text(encoding="utf-8")
rep = [
("from trader_domain.exec_machine import OrderEffect, OrderEvidence, OrderRecord, OrderState\n",
 "from trader_domain.exec_machine import (\n    LocalAction,\n    LocalEvidence,\n    OrderEffect,\n    OrderEvidence,\n    OrderRecord,\n    OrderState,\n)\n"),
("""    after: OrderRecord
    evidence: OrderEvidence
    effects: tuple[OrderEffect, ...]
    ledger_before: ReservationLedger
    ledger_after: ReservationLedger
    reservation_id: str
    order_sha256: str
    cause_event_id: str
""", """    after: OrderRecord
    evidence: OrderEvidence | LocalEvidence
    effects: tuple[OrderEffect, ...]
    ledger_before: ReservationLedger
    ledger_after: ReservationLedger
    reservation_id: str
    order_sha256: str
    cause_event_id: str
"""),
("""            raise ValueError("exact native order outcome kind and disposition required")
        expected = {""", """            raise ValueError("exact native order outcome kind and disposition required")
        if type(self.evidence) is LocalEvidence and (
            self.evidence.action not in NEVER_SENT_ACTIONS
            or self.before.state is not OrderState.CREATED
            or self.kind is not OrderOutcomeKind.REJECTED
        ):
            raise ValueError("local order outcome is only a never-sent CREATED rejection")
        expected = {"""),
("""def _outcome_bytes(data: OrderOutcomeData) -> bytes:
    if type(data) is not OrderOutcomeData:
        raise ValueError("exact native order outcome data required")
    observed = data.evidence.result
""", """def _observed(data: OrderOutcomeData) -> object:
    return data.evidence.result if type(data.evidence) is OrderEvidence else None


def _outcome_bytes(data: OrderOutcomeData) -> bytes:
    if type(data) is not OrderOutcomeData:
        raise ValueError("exact native order outcome data required")
    observed = data.evidence.result if type(data.evidence) is OrderEvidence else None
"""),
("""        original = self._data.evidence.result
        if original is not None:
            target = copied.evidence.result
""", """        if type(copied.evidence) is not type(self._data.evidence):
            raise ValueError("native order outcome evidence kind changed during copy")
        original = self._data.evidence.result if type(self._data.evidence) is OrderEvidence else None
        if original is not None and type(copied.evidence) is OrderEvidence:
            target = copied.evidence.result
"""),
("""            if copied.evidence.result is None or type(copied.evidence.result.outcome) is not type(
                original.outcome
            ):""", """            copied_result = copied.evidence.result if type(copied.evidence) is OrderEvidence else None
            if copied_result is None or type(copied_result.outcome) is not type(original.outcome):"""),
]
for a, b in rep:
    assert s.count(a) == 1, a[:80]
    s = s.replace(a, b)
# remove the helper I do not need
s = s.replace("""def _observed(data: OrderOutcomeData) -> object:
    return data.evidence.result if type(data.evidence) is OrderEvidence else None


""", "")
anchor = "class OutcomeDisposition(StrEnum):"
s = s.replace(anchor, '''NEVER_SENT_ACTIONS: Final = frozenset({LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2})
"""The local facts (O2) that end a CREATED order with no byte handed to the gate."""


''' + anchor, 1)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
