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
from typing import TYPE_CHECKING, Final, cast

from trader.agent.brain.duration_projection import DurationProjection
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader_domain.brain_ids import ACCOUNT_PREFIX, SIGNIN_SESSION_PREFIX
from trader_domain.brain_records import (
    GENESIS_HASH,
    AccountOperationRecordV1,
    AdminVerb,
    BrainAdminRecord,
    BrainAdminRecordV2,
    JournalEntry,
    ProviderBookState,
    ProviderStateRecord,
    SwitchReason,
    read_entry,
    verify_chain,
)
from trader_domain.canonical_json import canonical_sha256, content_id
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from trader_domain.brain_catalog import ProviderId, TermsStatus, VendorPlan
    from trader_domain.brain_records import RecordedClockObservationV1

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


def _abort_if_requested(abort: Callable[[], None] | None) -> None:
    if abort is not None:
        abort()  # Return values confer no proof and never skip a validation.


def _checked_rows[T](rows: Iterable[T], abort: Callable[[], None] | None) -> Iterator[T]:
    if abort is None:
        return iter(rows)
    return _aborting_rows(rows, abort)


def _aborting_rows[T](rows: Iterable[T], abort: Callable[[], None]) -> Iterator[T]:
    for row in rows:
        abort()
        yield row
        abort()


def _retry_native_prefix(
    entries: tuple[JournalEntry, ...], abort: Callable[[], None]
) -> tuple[JournalEntry, ...] | None:
    """Same full chain validation with aborts OUTSIDE parse-error handling."""
    native: list[JournalEntry] = []
    expected = GENESIS_HASH
    _abort_if_requested(abort)
    for position, source in enumerate(_checked_rows(entries, abort)):
        try:
            raw = source.line()
        except (ValueError, TypeError):
            return None
        _abort_if_requested(abort)
        try:
            entry = read_entry(raw, position=position)
        except (ValueError, TypeError):
            return None
        _abort_if_requested(abort)
        if entry.prev_hash != expected:
            return None
        native.append(entry)
        expected = entry.record_hash
    _abort_if_requested(abort)
    return tuple(native)


def _remove_retry_completion(  # noqa: C901, PLR0911, PLR0912 -- Complete ordered prefix/lineage refusal, no supplied approval flag.
    entries: tuple[JournalEntry, ...],
    provider: ProviderId,
    account: str,
    added_hash: str,
    *,
    abort: Callable[[], None] | None = None,
) -> JournalEntry | None:
    """Pure prefix-derived eligibility, never a supplied ready/result DTO.

    The live writer calls fresh AccountBook.of(actualJournal). A retry is consumed
    by its new HUMAN record; another needs that attempt's own native completion.
    """
    if abort is None:
        try:
            native = verify_chain(tuple(entry.line() for entry in entries))
        except (ValueError, TypeError):
            return None
    else:
        checked = _retry_native_prefix(entries, abort)
        if checked is None:
            return None
        native = checked
    by_hash = {
        entry.record_hash: (index, entry)
        for index, entry in enumerate(_checked_rows(native, abort))
    }
    additions = by_hash.get(added_hash)
    if additions is None:
        return None
    add_index, addition = additions
    if (
        not isinstance(addition.record, _ADMIN_TYPES)
        or type(addition.record) not in _ADMIN_TYPES
        or addition.record.verb is not AdminVerb.ACCOUNT_ADD
    ):
        return None
    if (addition.record.provider_id, addition.record.account_id) != (provider, account):
        return None
    humans = [
        (index, entry)
        for index, entry in enumerate(_checked_rows(native, abort))
        if isinstance(entry.record, _ADMIN_TYPES)
        and type(entry.record) in _ADMIN_TYPES
        and (entry.record.provider_id, entry.record.account_id) == (provider, account)
    ]
    if not humans:
        return None
    human_index, human = humans[-1]
    if not isinstance(human.record, _ADMIN_TYPES):
        return None
    if human.record.verb is not AdminVerb.ACCOUNT_REMOVE or add_index >= human_index:
        return None
    operations = [
        (index, entry)
        for index, entry in enumerate(_checked_rows(native, abort))
        if isinstance(entry.record, AccountOperationRecordV1)
        and type(entry.record) is AccountOperationRecordV1
        and (entry.record.provider_id, entry.record.account_id) == (provider, account)
        and index > human_index
    ]
    if not operations:
        return None
    terminal_index, terminal = operations[-1]
    record = terminal.record
    if not isinstance(record, AccountOperationRecordV1):
        return None
    if tuple(
        cast("AccountOperationRecordV1", entry.record).stage
        for _, entry in _checked_rows(operations, abort)
    ) != (
        "INTENT",
        "PUBLISHED",
        "DISPATCH_CLAIMED",
        "TERMINAL",
    ):
        return None
    if any(
        cast("AccountOperationRecordV1", entry.record).operation_id != record.operation_id
        or cast("AccountOperationRecordV1", entry.record).admin_record_hash != human.record_hash
        for _, entry in _checked_rows(operations, abort)
    ):
        return None
    result, request = record.result, record.request
    if (
        record.stage != "TERMINAL"
        or result is None
        or request is None
        or record.purpose != "REMOVE"
        or record.admin_record_hash != human.record_hash
        or record.account_add_record_hash != added_hash
        or result.cleanup != "NOT_STARTED"
        or result.effect != "NONE_PROVEN"
        or result.disposition not in {"REFUSED", "CANCELLED"}
        or result.phases
        or result.root_claim_id is not None
        or result.root_claim_sha256 is not None
        or result.home_outcome != "UNCHANGED"
    ):
        return None
    anchors = [
        by_hash.get(digest)
        for digest in (
            request.intent_record_hash,
            request.publication_record_hash,
            result.core_dispatch_claim_sha256,
        )
    ]
    if any(item is None for item in anchors):
        return None
    intent_item, publication_item, claim_item = anchors
    if intent_item is None or publication_item is None or claim_item is None:
        return None
    intent_index, intent = intent_item
    publication_index, publication = publication_item
    claim_index, claim = claim_item
    if not human_index < intent_index < publication_index < claim_index < terminal_index:
        return None
    expected_id = canonical_sha256(
        {
            "format": "brain.account-operation.id.v1",
            "purpose": "REMOVE",
            "provider_id": provider.value,
            "account_id": account,
            "request_id": record.request_id,
            "admin_record_hash": human.record_hash,
            "account_add_record_hash": added_hash,
        }
    )
    if request.operation_id != record.operation_id or record.operation_id != expected_id:
        return None
    expected_stages = ("INTENT", "PUBLISHED", "DISPATCH_CLAIMED")
    for entry, stage in zip((intent, publication, claim), expected_stages, strict=True):
        part = entry.record
        if type(part) is not AccountOperationRecordV1 or part.stage != stage:
            return None
        if any(
            getattr(part, key) != getattr(record, key)
            for key in (
                "provider_id",
                "account_id",
                "purpose",
                "request_id",
                "operation_id",
                "admin_record_hash",
                "account_add_record_hash",
            )
        ):
            return None
    debit = claim.record
    published = publication.record
    if not isinstance(debit, AccountOperationRecordV1) or not isinstance(
        published, AccountOperationRecordV1
    ):
        return None
    if (
        debit.request != request
        or debit.previous_operation_record_hash != publication.record_hash
        or published.previous_operation_record_hash != intent.record_hash
        or record.previous_operation_record_hash != claim.record_hash
        or published.context_sha256 != request.context_sha256
        or published.start_nonce != request.start_nonce
        or any(
            getattr(part.record, key) != getattr(record, key)
            for part in (publication, claim)
            for key in ("budget_policy_sha256", "installation_sha256")
        )
    ):
        return None
    # Full result/request correlation is also enforced by the native record codec;
    # revalidate above through verify_chain instead of trusting model instances.
    _abort_if_requested(abort)
    return terminal


class AccountBook:
    """Immutable projection of one consistent native journal prefix."""

    __slots__ = ("_accounts", "_activations", "_entries")

    def __init__(
        self, entries: tuple[JournalEntry, ...], *, abort: Callable[[], None] | None = None
    ) -> None:
        _abort_if_requested(abort)
        if type(entries) is not tuple or any(
            type(e) is not JournalEntry for e in _checked_rows(entries, abort)
        ):
            raise JournalBrokenError
        self._entries = entries
        projection = _Projection()
        for index, entry in enumerate(_checked_rows(entries, abort)):
            record = entry.record
            if isinstance(record, ProviderStateRecord):
                projection.state(record)
            elif (
                isinstance(record, _ADMIN_TYPES)
                and type(record) in _ADMIN_TYPES
                and record.provider_id is not None
            ):
                if record.verb in {AdminVerb.ACCOUNT_ADD, AdminVerb.ACCOUNT_REMOVE}:
                    existing = projection.accounts.get((record.provider_id, _account(record)))
                    if (
                        record.verb is AdminVerb.ACCOUNT_REMOVE
                        and existing is not None
                        and existing.removed_utc_ns is not None
                        and _remove_retry_completion(
                            entries[:index],
                            record.provider_id,
                            existing.account_id,
                            existing.added_hash,
                            abort=abort,
                        )
                        is not None
                    ):
                        # Immutable tombstone/history; new HUMAN consumes prior eligibility.
                        continue
                    projection.account(entry, record, record.provider_id)
                elif record.verb is AdminVerb.ACCOUNT_ACTIVATE:
                    projection.activate(entry, record, record.provider_id)
        self._accounts = dict(
            sorted(
                _checked_rows(projection.accounts.items(), abort),
                key=lambda kv: (kv[0][0].value, kv[0][1]),
            )
        )
        self._activations = {
            provider: tuple(_checked_rows(rows, abort))
            for provider, rows in _checked_rows(projection.activations.items(), abort)
        }
        _abort_if_requested(abort)

    @classmethod
    def of(cls, journal: BrainJournal, *, abort: Callable[[], None] | None = None) -> AccountBook:
        """Fresh full native replay; callbacks only abort, never replace any check."""
        if abort is None:
            if type(journal) is not BrainJournal:
                raise JournalBrokenError
            return cls(tuple(read_entry(entry.line()) for entry in BrainJournal.replay(journal)))
        _abort_if_requested(abort)
        if type(journal) is not BrainJournal:
            raise JournalBrokenError
        snapshot = BrainJournal.replay(journal)
        _abort_if_requested(abort)
        entries: list[JournalEntry] = []
        for source in _checked_rows(snapshot, abort):
            raw = source.line()
            _abort_if_requested(abort)
            entry = read_entry(raw)
            _abort_if_requested(abort)
            entries.append(entry)
        result = cls(tuple(entries), abort=abort)
        _abort_if_requested(abort)
        return result

    def with_record(self, record: BrainAdminRecord | BrainAdminRecordV2) -> AccountBook:
        """The projection after appending ``record`` (pure; nothing is written)."""
        tip = self._entries[-1].record_hash if self._entries else GENESIS_HASH
        return AccountBook((*self._entries, JournalEntry.seal(tip, record)))

    def accounts(self, provider: ProviderId) -> tuple[AccountRow, ...]:
        return tuple(row for (owner, _), row in self._accounts.items() if owner is provider)

    def account(self, provider: ProviderId, account_id: str) -> AccountRow | None:
        return self._accounts.get((provider, account_id))

    def remove_retry_completion(self, provider: ProviderId, account: str) -> JournalEntry | None:
        """Read the narrow actual-prefix fact; this DATA is not actuation authority."""
        row = self.account(provider, account)
        if row is None or row.removed_utc_ns is None:
            return None
        return _remove_retry_completion(self._entries, provider, account, row.added_hash)

    def activations(self, provider: ProviderId) -> tuple[Activation, ...]:
        return self._activations.get(provider, ())

    def last_recorded(self, provider: ProviderId) -> Activation | None:
        history = self._activations.get(provider, ())
        return history[-1] if history else None

    def live_current(
        self,
        provider: ProviderId,
        observation: RecordedClockObservationV1 | None = None,
    ) -> Activation | None:
        """Physical current selection, not a historical as-of or readiness grant.

        An external QUOTA UTC label is not a proved reset axis. Waiting C13
        requests with an unknown reset wait for an actual non-QUOTA transition.
        A published reset does not mature from an early clear or a moving wall;
        it still needs its original proved reset axis. BLOCKED
        remains immediate. Historical current/_at are deliberately unchanged.
        """
        if observation is not None:
            DurationProjection(self._entries, observation)
        originals = {
            activation.record_hash: activation for activation in self._activations.get(provider, ())
        }
        current: Activation | None = None
        waiting: Activation | None = None
        old_account: str | None = None
        published_reset = False
        states: dict[str | None, ProviderStateRecord] = {}

        def parked(account: str) -> bool:
            return any(
                state.state is ProviderBookState.QUOTA
                for key, state in states.items()
                if key in {None, account}
            )

        for entry in self._entries:
            record = entry.record
            if isinstance(record, ProviderStateRecord) and record.provider_id is provider:
                states[record.account_id] = record
                if (
                    waiting is not None
                    and old_account is not None
                    and not published_reset
                    and not parked(old_account)
                ):
                    current = replace(waiting, effective_utc_ns=record.at_utc_ns)
                    waiting, old_account = None, None
            elif (
                isinstance(record, _ADMIN_TYPES)
                and record.provider_id is provider
                and record.verb is AdminVerb.ACCOUNT_ACTIVATE
            ):
                activation = originals.get(entry.record_hash)
                if activation is None:
                    raise JournalBrokenError
                # A later HUMAN request supersedes any still-pending switch.
                waiting, old_account = None, None
                published_reset = False
                if (
                    record.switch_reason is SwitchReason.BLOCKED
                    or current is None
                    or not parked(current.account_id)
                ):
                    current = replace(activation, effective_utc_ns=record.at_utc_ns)
                else:
                    waiting, old_account = activation, current.account_id
                    quotas = [
                        state
                        for key, state in states.items()
                        if key in {None, current.account_id}
                        and state.state is ProviderBookState.QUOTA
                    ]
                    published_reset = all(state.until_utc_ns is not None for state in quotas)
        if current is not None:
            row = self.account(provider, current.account_id)
            if row is None or row.removed_utc_ns is not None:
                return None
        return current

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

    def digest(self, *, abort: Callable[[], None] | None = None) -> str:
        """Canonical SHA-256 of accounts and activations; journal hashes stay out."""
        _abort_if_requested(abort)
        result = canonical_sha256(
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
                    for row in _checked_rows(self._accounts.values(), abort)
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
                    for provider in _checked_rows(
                        sorted(self._activations, key=lambda p: p.value), abort
                    )
                    for a in _checked_rows(self._activations[provider], abort)
                ),
            }
        )
        _abort_if_requested(abort)
        return result


def _account(record: _Admin) -> str:
    if record.account_id is None:
        raise JournalBrokenError
    return record.account_id
