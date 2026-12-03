"""E11 composition of genuine prepared risk data and actual atomic Store publication.

This is the native TX1 bridge, not an ExecEngine, sender or LIVE admission source.
A dispatch record is supplied by the existing planned request producer. No token,
verified exchange report, registry/profile/read fact or permission is minted here.
"""

from trader.risk.engine import RiskEngine
from trader.risk.memory_store import CashBudgetRejected, InvalidCommit, Stale
from trader.risk.prepared import EntryCommitted, PreparedEntry
from trader.store.journal_db import key_text
from trader.store.repos.base import load_row
from trader.store.repos.execution import IntentRepository
from trader.store.repos.models import DispatchRow
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderRecord
from trader_domain.risk_records import content_hash
from trader_domain.risk_reservations import OrderBinding, ReservationEvent, ReservationEventKind


class NativeEntryPublication:
    """Bind the actual risk engine, recovered financial owner and SAME Store writer."""

    def __init__(
        self, engine: RiskEngine, financial: DurableRiskPublication, intents: IntentRepository
    ) -> None:
        if (
            type(engine) is not RiskEngine
            or type(financial) is not DurableRiskPublication
            or type(intents) is not IntentRepository
            or engine._repository is not financial.repository  # noqa: SLF001 - original native owner/lease pins
            or intents.owner is not financial.repository._store._writer  # noqa: SLF001 - original native owner/lease pins
        ):
            raise InvalidCommit("native TX1 requires the same actual risk and Store owners")
        financial.repository._store._check()  # noqa: SLF001 - original native owner/lease pins
        self._engine = engine
        self._repository = financial.repository
        self._intents = intents
        self._writer = intents.owner

    def _check(self, prepared: PreparedEntry) -> None:
        if (
            self._engine._repository is not self._repository  # noqa: SLF001 - original native owner/lease pins
            or self._intents.owner is not self._writer
            or self._repository._store._writer is not self._writer  # noqa: SLF001 - original native owner/lease pins
        ):
            raise InvalidCommit("native TX1 original owner changed")
        if type(prepared) is not PreparedEntry:
            raise InvalidCommit("native TX1 requires the actual prepared entry")
        prepared._check(self._repository)  # noqa: SLF001 - original native owner/lease pins

    def retained(self, prepared: PreparedEntry, key: DispatchKey) -> DispatchRecord | None:
        """Return only actual committed dispatch data for a retry, never send authority."""
        self._check(prepared)
        if type(key) is not DispatchKey or key.intent_id != prepared.intent.intent_id:
            raise InvalidCommit("native TX1 retry belongs to another intent")
        row = self._writer.call(
            lambda writer: load_row(writer, DispatchRow, (key_text(key),), self._writer.clock)
        )
        self._check(prepared)
        if row is None:
            return None
        record = DispatchRecord.from_body(loads_strict(row.record_json.encode("ascii")))
        if record.key != key:
            raise InvalidCommit("native TX1 retained dispatch identity changed")
        return record

    def commit(
        self,
        prepared: PreparedEntry,
        record: DispatchRecord | None,
        order: OrderRecord | None = None,
    ) -> EntryCommitted | Stale | CashBudgetRejected:
        """No SQL await or generic callback: invoke the actual fixed native publication."""
        self._check(prepared)
        answer = prepared.answer
        event = None
        if answer.approval is not None:
            answer.approval.verify()
            if type(record) is not DispatchRecord or record.client_id is None:
                raise InvalidCommit("native TX1 approved entry requires its real dispatch record")
            spec = prepared.reservation_spec
            if spec is None:
                raise InvalidCommit("native TX1 lost its actual original reservation")
            original = spec.original
            event = ReservationEvent(
                ReservationEventKind.DISPATCH,
                content_hash(
                    {"dispatch": record.body(), "reservation": answer.approval.reservation_id}
                ),
                OrderBinding(original.book, original.key, original.trade_ref, record.client_id),
                None,
                record.request_hash,
            )
        elif record is not None:
            raise InvalidCommit("native TX1 cannot dispatch a rejected decision")
        return self._repository.commit_entry(prepared, record, event, order=order)
