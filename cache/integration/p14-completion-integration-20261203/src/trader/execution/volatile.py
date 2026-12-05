"""Explicit memory-only last safety sink: no durability or sending authority."""

import threading
from collections.abc import Iterable

from trader.execution.ejournal import copied, copied_key, safety_record, same_record
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_journal import (
    DispatchRecord,
    JournalConflictError,
    JournalEvidence,
    JournalSource,
    note_payload,
)


class VolatileJournal:
    name: JournalSource = "VOLATILE"

    def __init__(self) -> None:
        self._records: dict[DispatchKey, DispatchRecord] = {}
        self._sent: set[DispatchKey] = set()
        self._notes: list[tuple[DispatchKey, bytes]] = []
        self._mutex = threading.RLock()

    def reserve(self, record: DispatchRecord) -> None:
        record = copied(record)
        if record.journal_source != self.name or not safety_record(record):
            raise JournalConflictError("VOLATILE_SAFETY_RECORD_REQUIRED")
        with self._mutex:
            old = self._records.get(record.key)
            if old is not None:
                if not same_record(old, record):
                    raise JournalConflictError("JOURNAL_KEY_CONFLICT")
                return
            if record.client_id is not None and any(
                item.client_id == record.client_id for item in self._records.values()
            ):
                raise JournalConflictError("JOURNAL_CLIENT_CONFLICT")
            self._records[record.key] = record

    def mark_sent(self, key: DispatchKey) -> None:
        key = copied_key(key)
        with self._mutex:
            if key not in self._records:
                raise JournalConflictError("JOURNAL_UNRESERVED_KEY")
            self._sent.add(key)

    def claim_sent(self, record: DispatchRecord) -> bool:
        """Exclusive in-memory CAS; this boot only (a volatile sink survives no restart)."""
        record = copied(record)
        if record.journal_source != self.name or not safety_record(record):
            raise JournalConflictError("VOLATILE_SAFETY_RECORD_REQUIRED")
        with self._mutex:
            old = self._records.get(record.key)
            if old is None:
                raise JournalConflictError("JOURNAL_UNRESERVED_KEY")
            if not same_record(old, record):
                raise JournalConflictError("JOURNAL_KEY_CONFLICT")
            if record.key in self._sent:
                return False
            self._sent.add(record.key)
            return True

    def handed(self, key: DispatchKey) -> bool:
        key = copied_key(key)
        with self._mutex:
            return key in self._sent

    def note(self, key: DispatchKey, evidence: JournalEvidence) -> None:
        payload = note_payload(key, evidence)
        with self._mutex:
            if key not in self._records:
                raise JournalConflictError("JOURNAL_UNRESERVED_KEY")
            if (key, payload) not in self._notes:
                self._notes.append((key, payload))

    def load_keys(self) -> Iterable[DispatchKey]:
        with self._mutex:
            return frozenset(self._records)
