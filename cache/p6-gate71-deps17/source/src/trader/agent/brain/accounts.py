"""B7 account book and the C13 switch rules over the actual Core journal.

"Which accounts does a provider have, which one is active now, and when does a
recorded switch take effect?" Accounts (``acc_`` ids minted once by BrainAdmin on
brain.account.add, with the account's vendor plan since record version2) and their
activations live only in BRAIN_ADMIN records (brain plan B0, C5). This is a
projection: never a second account registry and never a writer.

C13: a BLOCKED switch takes effect at once. Any other reason recorded while the
active account is in QUOTA takes effect only at that account's quota reset or,
with no published reset, at its first later non-QUOTA transition; a later
recorded switch supersedes one still waiting. Pacing ledgers are per PROVIDER and
are never read or reset here. BrainAdmin._activate is the only writer of
ACCOUNT_ACTIVATE (static call-site test); the QUOTA/SIGN_IN handlers have no switch.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final

from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader_domain.brain_ids import ACCOUNT_PREFIX, SIGNIN_SESSION_PREFIX
from trader_domain.brain_records import (
    GENESIS_HASH,
    AdminVerb,
    BrainAdminRecord,
    BrainAdminRecordV2,
    JournalEntry,
    ProviderBookState,
    ProviderStateRecord,
    SwitchReason,
    read_entry,
)
from trader_domain.canonical_json import canonical_sha256, content_id
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from trader_domain.brain_catalog import ProviderId, TermsStatus, VendorPlan

type _Admin = BrainAdminRecord | BrainAdminRecordV2
_ADMIN_TYPES: Final = (BrainAdminRecord, BrainAdminRecordV2)

SWITCH_MIN_NS: Final = 24 * 3600 * NS_PER_S
"""C13: at least 24 h between recorded switches of one provider, except BLOCKED."""
ID_SCHEME_VERSION: Final = 1


@dataclass(frozen=True, slots=True)
class AccountRow:
    provider_id: ProviderId
    account_id: str
    terms_status: TermsStatus | None
    """The register chip of the plan shown at brain.account.add; None: never added."""
    plan: VendorPlan | None
    """The vendor plan journaled with the add; None: a version1 add, written before it was."""
    added_hash: str
    """The record hash of the brain.account.add: the context of a canary before activation."""
    added_utc_ns: int
    removed_utc_ns: int | None


@dataclass(frozen=True, slots=True)
class Activation:
    provider_id: ProviderId
    account_id: str
    reason: SwitchReason
    record_hash: str
    recorded_utc_ns: int
    generation: int
    """1-based recording order among this provider's ACCOUNT_ACTIVATE records."""
    effective_utc_ns: int | None
    """Equal to the record time when immediate; later or None while C13 defers it."""


def account_id_of(provider: ProviderId, tip: str) -> str:
    """``acc_`` content id of the provider and the journal tip it is minted after."""
    return content_id(
        ACCOUNT_PREFIX, {"v": ID_SCHEME_VERSION, "provider": provider.value, "after": tip}
    )


def signin_session_id_of(provider: ProviderId, account_id: str, tip: str) -> str:
    """``sgn_`` content id; no clock reading, counter, uuid or random value enters it."""
    return content_id(
        SIGNIN_SESSION_PREFIX,
        {
            "v": ID_SCHEME_VERSION,
            "provider": provider.value,
            "account": account_id,
            "after": tip,
        },
    )


def _quota(
    states: dict[str | None, ProviderStateRecord], account: str, now: int
) -> tuple[bool, int | None]:
    rows = [states[key] for key in (None, account) if key in states]
    active = [
        row
        for row in rows
        if row.state is ProviderBookState.QUOTA
        and (row.until_utc_ns is None or now < row.until_utc_ns)
    ]
    if not active:
        return False, None
    if any(row.until_utc_ns is None for row in active):
        return True, None
    return True, max(row.until_utc_ns for row in active if row.until_utc_ns is not None)


class _Projection:
    """One forward pass in journal order; journal order is time order (append rule)."""

    def __init__(self) -> None:
        self.accounts: dict[tuple[ProviderId, str], AccountRow] = {}
        self.activations: dict[ProviderId, list[Activation]] = {}
        self.current: dict[ProviderId, Activation] = {}
        self.waiting: dict[ProviderId, tuple[int, str]] = {}
        self.states: dict[ProviderId, dict[str | None, ProviderStateRecord]] = {}

    def state(self, record: ProviderStateRecord) -> None:
        provider = record.provider_id
        rows = self.states.setdefault(provider, {})
        rows[record.account_id] = record
        held = self.waiting.get(provider)
        if held is None:
            return
        index, old = held
        pending = self.activations[provider][index]
        # Only a reset without a published time ends at the first non-QUOTA transition.
        if pending.effective_utc_ns is None and not _quota(rows, old, record.at_utc_ns)[0]:
            self.activations[provider][index] = replace(pending, effective_utc_ns=record.at_utc_ns)

    def account(self, entry: JournalEntry, record: _Admin, provider: ProviderId) -> None:
        key = (provider, _account(record))
        row = self.accounts.get(key)
        if record.verb is AdminVerb.ACCOUNT_ADD:
            if row is not None:
                raise JournalBrokenError
            plan = record.plan if type(record) is BrainAdminRecordV2 else None
            self.accounts[key] = AccountRow(
                provider,
                key[1],
                record.terms_status,
                plan,
                entry.record_hash,
                record.at_utc_ns,
                None,
            )
        else:
            if row is None or row.removed_utc_ns is not None:
                raise JournalBrokenError
            self.accounts[key] = replace(row, removed_utc_ns=record.at_utc_ns)

    def activate(self, entry: JournalEntry, record: _Admin, provider: ProviderId) -> None:
        at, reason = record.at_utc_ns, record.switch_reason
        if reason is None:
            raise JournalBrokenError
        history = self.activations.setdefault(provider, [])
        held = self.waiting.pop(provider, None)
        if held is not None:
            pending = history[held[0]]
            if pending.effective_utc_ns is not None and pending.effective_utc_ns <= at:
                self.current[provider] = pending
        effective: int | None = at
        old = self.current.get(provider)
        if reason is not SwitchReason.BLOCKED and old is not None:
            parked, until = _quota(self.states.get(provider, {}), old.account_id, at)
            if parked:
                effective = until
        activation = Activation(
            provider, _account(record), reason, entry.record_hash, at, len(history) + 1, effective
        )
        history.append(activation)
        if effective == at:
            self.current[provider] = activation
        elif old is not None:
            self.waiting[provider] = (len(history) - 1, old.account_id)


class AccountBook:
    """Immutable projection of one consistent native journal prefix."""

    __slots__ = ("_accounts", "_activations", "_entries")

    def __init__(self, entries: tuple[JournalEntry, ...]) -> None:
        if type(entries) is not tuple or any(type(e) is not JournalEntry for e in entries):
            raise JournalBrokenError
        self._entries = entries
        projection = _Projection()
        for entry in entries:
            record = entry.record
            if isinstance(record, ProviderStateRecord):
                projection.state(record)
            elif (
                isinstance(record, _ADMIN_TYPES)
                and type(record) in _ADMIN_TYPES
                and record.provider_id is not None
            ):
                if record.verb in {AdminVerb.ACCOUNT_ADD, AdminVerb.ACCOUNT_REMOVE}:
                    projection.account(entry, record, record.provider_id)
                elif record.verb is AdminVerb.ACCOUNT_ACTIVATE:
                    projection.activate(entry, record, record.provider_id)
        self._accounts = dict(
            sorted(projection.accounts.items(), key=lambda kv: (kv[0][0].value, kv[0][1]))
        )
        self._activations = {
            provider: tuple(rows) for provider, rows in projection.activations.items()
        }

    @classmethod
    def of(cls, journal: BrainJournal) -> AccountBook:
        """Fresh native validation of the actual owner's replay (class dispatch only)."""
        if type(journal) is not BrainJournal:
            raise JournalBrokenError
        return cls(tuple(read_entry(entry.line()) for entry in BrainJournal.replay(journal)))

    def with_record(self, record: BrainAdminRecord | BrainAdminRecordV2) -> AccountBook:
        """The projection after appending ``record`` (pure; nothing is written)."""
        tip = self._entries[-1].record_hash if self._entries else GENESIS_HASH
        return AccountBook((*self._entries, JournalEntry.seal(tip, record)))

    def accounts(self, provider: ProviderId) -> tuple[AccountRow, ...]:
        return tuple(row for (owner, _), row in self._accounts.items() if owner is provider)

    def account(self, provider: ProviderId, account_id: str) -> AccountRow | None:
        return self._accounts.get((provider, account_id))

    def activations(self, provider: ProviderId) -> tuple[Activation, ...]:
        return self._activations.get(provider, ())

    def last_recorded(self, provider: ProviderId) -> Activation | None:
        history = self._activations.get(provider, ())
        return history[-1] if history else None

    def current(self, provider: ProviderId, now: int) -> Activation | None:
        """The activation in effect at ``now``; a superseded waiting switch never applies."""
        return self._at(provider, now)[0]

    def waiting(self, provider: ProviderId, now: int) -> Activation | None:
        """The recorded switch C13 still defers at ``now``, if any."""
        return self._at(provider, now)[1]

    def _at(self, provider: ProviderId, now: int) -> tuple[Activation | None, Activation | None]:
        active: Activation | None = None
        pending: Activation | None = None
        for activation in self._activations.get(provider, ()):
            if activation.recorded_utc_ns > now:
                break
            if (
                pending is not None
                and pending.effective_utc_ns is not None
                and pending.effective_utc_ns <= activation.recorded_utc_ns
            ):
                active = pending
            pending = None
            if activation.effective_utc_ns == activation.recorded_utc_ns:
                active = activation
            else:
                pending = activation
        if (
            pending is not None
            and pending.effective_utc_ns is not None
            and pending.effective_utc_ns <= now
        ):
            return pending, None
        return active, pending

    def digest(self) -> str:
        """Canonical SHA-256 of accounts and activations; journal hashes stay out."""
        return canonical_sha256(
            {
                "accounts": tuple(
                    (
                        row.provider_id.value,
                        row.account_id,
                        None if row.terms_status is None else row.terms_status.value,
                        None if row.plan is None else row.plan.value,
                        row.added_utc_ns,
                        row.removed_utc_ns,
                    )
                    for row in self._accounts.values()
                ),
                "activations": tuple(
                    (
                        a.provider_id.value,
                        a.account_id,
                        a.reason.value,
                        a.recorded_utc_ns,
                        a.generation,
                        a.effective_utc_ns,
                    )
                    for provider in sorted(self._activations, key=lambda p: p.value)
                    for a in self._activations[provider]
                ),
            }
        )


def _account(record: _Admin) -> str:
    if record.account_id is None:
        raise JournalBrokenError
    return record.account_id
