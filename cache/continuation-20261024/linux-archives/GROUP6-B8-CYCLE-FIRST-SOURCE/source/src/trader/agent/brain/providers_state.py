"""Recorded provider state from Core's journal (.cache/brain-design/PLAN.md C4, B7).

This is the one derived provider-state table, not a second account registry. It
retains native per-key transition history and materializes the last native row.
The supplied BrainJournal is the actual held durable owner, not a caller's
mapping, status DTO, readiness flag or substitute replay port.

Recorded OK/OK_WARN is historical journal evidence only. No API here admits a
call, activates an account, authenticates a report, collects identity or creates
a live transition. Those require the real Core/L8/release/canary/account owners.
The digest below covers this provider-state table only, not every later B7 table.
"""

from collections.abc import Mapping
from types import MappingProxyType

from pydantic import TypeAdapter

from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import AccountId
from trader_domain.brain_records import (
    RECORD_PAIRS,
    JournalEntry,
    JournalRecord,
    ProviderStateRecord,
    RecordKind,
    verify_chain,
)
from trader_domain.canonical_json import canonical_sha256

_AccountKey = tuple[ProviderId, AccountId | None]
_Histories = Mapping[_AccountKey, tuple[ProviderStateRecord, ...]]
_ACCOUNT = TypeAdapter(AccountId)


def _native_line(entry: object) -> bytes:
    if type(entry) is not JournalEntry or not isinstance(entry.record, JournalRecord):
        raise JournalBrokenError
    record = entry.record
    if (
        type(record.kind) is not RecordKind
        or type(record.v) is not int
        or type(record) is not RECORD_PAIRS.get((record.kind, record.v))
    ):
        raise JournalBrokenError
    return entry.line()


def _project(
    entries: tuple[JournalEntry, ...],
) -> dict[_AccountKey, tuple[ProviderStateRecord, ...]]:
    """Check native linkage and declared previous states, never infer missing history."""
    if type(entries) is not tuple:
        raise JournalBrokenError
    try:
        native = verify_chain(tuple(_native_line(entry) for entry in entries))
    except (TypeError, ValueError):
        raise JournalBrokenError from None
    histories: dict[_AccountKey, list[ProviderStateRecord]] = {}
    for entry in native:
        record = entry.record
        if not isinstance(record, ProviderStateRecord):
            continue
        key = record.provider_id, record.account_id
        previous = histories.get(key)
        expected = previous[-1].state if previous else None
        if record.previous is not expected:
            raise JournalBrokenError
        histories.setdefault(key, []).append(record)
    return {key: tuple(history) for key, history in histories.items()}


def _snapshot(histories: _Histories) -> tuple[ProviderStateRecord, ...]:
    keys = sorted(histories, key=lambda key: (key[0].value, key[1] or ""))
    return tuple(histories[key][-1] for key in keys)


def provider_state_digest(entries: tuple[JournalEntry, ...]) -> str:
    """Hash sorted native last-record bodies with the existing canonical SHA-256.

    Journal checkpoints pass only the prefix BEFORE their own record. Boundary
    and unrelated records are not provider-state rows. This function grants no
    readiness or origin authority and introduces no record/hash envelope.
    """
    return canonical_sha256(tuple(record.body() for record in _snapshot(_project(entries))))


def _key(provider_id: ProviderId, account_id: AccountId | None) -> _AccountKey:
    if type(provider_id) is not ProviderId:
        raise TypeError("a native provider/account key is required")
    if account_id is None:
        return provider_id, None
    try:
        native = _ACCOUNT.validate_python(account_id, strict=True)
    except ValueError:
        raise TypeError("a native provider/account key is required") from None
    return provider_id, native


class ProviderBook:
    """Immutable historical projections over an actual held Core journal.

    rebuild publishes a complete new projection atomically. On a broken source
    or inconsistent replay, this instance refuses every view; it cannot serve a
    partially rebuilt or stale snapshot as current evidence. Previously returned
    frozen tuples remain snapshots of their explicitly earlier accepted prefix.
    """

    __slots__ = ("_broken", "_histories", "_journal")

    def __init__(self, journal: BrainJournal) -> None:
        if type(journal) is not BrainJournal:
            raise TypeError("an actual Core BrainJournal is required")
        self._journal = journal
        self._histories: _Histories = MappingProxyType({})
        self._broken = False
        self.rebuild()

    def rebuild(self) -> None:
        """Re-read the native owner and atomically publish its entire consistent prefix."""
        if self._broken:
            raise JournalBrokenError
        try:
            histories = _project(BrainJournal.replay(self._journal))
        except JournalBrokenError:
            self._broken = True
            raise
        self._histories = MappingProxyType(histories)

    def state_record(
        self, provider_id: ProviderId, account_id: AccountId | None
    ) -> ProviderStateRecord | None:
        """The last accepted durable native row, never a live readiness verdict."""
        self._healthy()
        history = self._histories.get(_key(provider_id, account_id), ())
        return history[-1] if history else None

    def history(
        self, provider_id: ProviderId, account_id: AccountId | None
    ) -> tuple[ProviderStateRecord, ...]:
        """All native transitions of exactly this key; no guessed row for unknown accounts."""
        self._healthy()
        return self._histories.get(_key(provider_id, account_id), ())

    def snapshot(self) -> tuple[ProviderStateRecord, ...]:
        """Deterministically ordered last native rows of the last completed rebuild."""
        self._healthy()
        return _snapshot(self._histories)

    def _healthy(self) -> None:
        if self._broken:
            raise JournalBrokenError
        try:
            # Class dispatch cannot be replaced by an instance-supplied replay callable.
            BrainJournal.replay(self._journal)
        except JournalBrokenError:
            self._broken = True
            raise
