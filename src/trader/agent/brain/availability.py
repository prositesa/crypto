"""Core's AAL owner: the journal's provider and account books read as AI availability (HO9-05).

"Which brains are READY now, by core's own record?" ``AvailabilityBook`` replays the actual held
``BrainJournal`` and turns it into one ``ProviderReadiness`` row per ``ProviderId`` for the pure
kernel ``trader_domain.brain_availability``, which gives the ``AalView``. It consumes the existing
projections and copies none of them: ``ProviderBook`` (providers_state) for each key's native state
history, ``AccountBook`` (accounts) for the account in effect, and the PROBE ``AiCallRecord`` whose
verdict opened a READY span.

A provider's row at ``now``:

* NOT READY when ``routable`` is given and leaves it out; when no account is in effect
  (``AccountBook.current``) or that account was removed; when the account's last state is not
  READY (QUOTA, SIGN_IN_NEEDED, ERROR, DISABLED, NOT_INSTALLED, ...); or when a provider-wide row
  (account None) exists and its last state is not READY. No writer emits a provider-wide row
  today; if one appears it can only take readiness away (fail closed).
* otherwise READY since the latest of: the first record of the account's trailing READY run, the
  time that account took effect, and the first record of the provider-wide READY run (if any).
* its canary is the receive time of the PROBE call journaled IMMEDIATELY before the first record
  of that READY run, for the same provider and account, with an OK outcome. When a canary passes
  the runtime journals exactly that pair (the PROBE call, then the transition to OK) and nothing
  between them (``BrainRuntime.receive`` and ``_probe``). A PROBE answer anywhere else proves
  nothing by itself (the echo verdict is the transition), so no other record counts.

One journal prefix: the journal is replayed before and after the two projections are built and
must not have moved (it is append-only, so an equal length and tip mean every replay in between
saw that prefix), and each key's state records in that prefix must be exactly the native history
``ProviderBook`` returned. Read only: no append, no timer, no setting (the policy is injected); the
injected clock is read once per call.

HAND-OVER TO ROOT'S OPERATING READER (not wired here). ``OperatingFacts`` (risk_inputs) holds
``ai_available: StrictBool | None`` and ``as_of_utc_ns``. The risk engine refuses an entry unless
``ai_available is True`` (``RiskCode.AI_UNAVAILABLE``, risk_evaluate ``system``) and treats facts
older than ``operating_max_age_ns`` as CALC_FAILURE; settlement reads ``no_brain`` from the same
field. The reader is expected to:

1. call ``view(previous, routable=...)`` once and set both ``ai_available = ai_available(view)``
   and ``as_of_utc_ns = view.as_of_utc_ns`` from that one view;
2. set ``ai_available = None`` (not known, read as failing) on any ``AvailabilityRefusedError``;
3. keep the returned view as the ``previous`` of its next call (one reader, calls in order) and
   call again often enough that ``as_of_utc_ns`` stays within ``operating_max_age_ns``;
4. pass ``routable``: the providers the runtime can route now. Without it a view is the journal's
   history alone, and after a restart the book still says OK while the runtime holds no canary
   yet. ``BrainRuntime.forecast_routes`` also leaves out a provider whose forecast cadence has not
   elapsed; a set taken from it shows a paced brain as not READY (a downgrade at once, fail
   closed) that counts again at the next view without a new hold, since its journal span is
   unchanged.

Owner document: .cache/brain-design/PLAN.md task B7 (provider book, account book, journal);
    GLOSSARY.md D-13, O-01..O-05 and 2.4; AI_PROVIDERS.md 5 and 12; AI_AGENT.md 13
    (``ai.aal.recover_hold_s``); ARCHITECTURE.md AR-P-09; .cache/p5-design/PLAN.md HO9-05;
    master prompt M§5, M§54, M§55.
Filled in: Phase 9 (brain lane, HO9-05), the owner; the OperatingFacts wiring is Root's.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader_domain.brain_availability import (
    DEFAULT_AAL_POLICY,
    READY_STATES,
    AalPolicy,
    AalView,
    AvailabilityRefusedError,
    ProviderReadiness,
    aal_view,
)
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_records import (
    AiCallRecord,
    ChainError,
    JournalEntry,
    ProviderStateRecord,
    read_entry,
)
from trader_domain.brain_wire import CallOutcome, CallPurpose

if TYPE_CHECKING:
    from trader.agent.brain.accounts import AccountBook
    from trader.agent.brain.journal import BrainJournal
    from trader.agent.brain.providers_state import ProviderBook
    from trader_domain.clock import Clock

type _Key = tuple[ProviderId, str | None]
type _History = tuple[ProviderStateRecord, ...]


def _routable(value: object) -> frozenset[ProviderId] | None:
    if value is None:
        return None
    if type(value) is not frozenset or any(type(item) is not ProviderId for item in value):
        raise AvailabilityRefusedError("AAL_ROUTABLE_REFUSED")
    return value


def _tip(entries: tuple[JournalEntry, ...]) -> tuple[int, str | None]:
    """The length and last hash of a prefix: equal for two replays of one append-only prefix."""
    return len(entries), (entries[-1].record_hash if entries else None)


def _span_start(history: _History) -> int | None:
    """The index of the first record of the trailing READY run; None when the last is not READY."""
    start = len(history)
    while start and history[start - 1].state in READY_STATES:
        start -= 1
    return None if start == len(history) else start


class _Reading:
    """One consistent journal prefix and the two projections built from it, at ``now``."""

    __slots__ = ("_accounts", "_book", "_entries", "_now", "_positions")

    def __init__(
        self,
        entries: tuple[JournalEntry, ...],
        book: ProviderBook,
        accounts: AccountBook,
        now: int,
    ) -> None:
        self._entries, self._book, self._accounts, self._now = entries, book, accounts, now
        positions: dict[_Key, list[int]] = {}
        for index, entry in enumerate(entries):
            record = entry.record
            if type(record) is ProviderStateRecord:
                positions.setdefault((record.provider_id, record.account_id), []).append(index)
        self._positions = positions

    def row(
        self, provider: ProviderId, routable: frozenset[ProviderId] | None
    ) -> ProviderReadiness:
        if routable is not None and provider not in routable:
            return ProviderReadiness(provider, ready=False)
        span = self._span(provider)
        if span is None:
            return ProviderReadiness(provider, ready=False)
        since, canary = span
        return ProviderReadiness(
            provider, ready=True, ready_since_utc_ns=since, canary_ok_utc_ns=canary
        )

    def _span(self, provider: ProviderId) -> tuple[int, int | None] | None:
        """The start of the provider's READY span and its canary; None when it is not READY."""
        activation = self._accounts.current(provider, self._now)
        effective = None if activation is None else activation.effective_utc_ns
        if activation is None or effective is None:
            return None
        account = activation.account_id
        added = self._accounts.account(provider, account)
        if added is None or added.removed_utc_ns is not None:
            return None
        history = self._book.history(provider, account)
        start = _span_start(history)
        provider_since = self._provider_wide_since(provider)
        if start is None or provider_since is None:
            return None
        opening = history[start]
        ready_since = max(opening.at_utc_ns, effective, provider_since)
        position = self._position((provider, account), history, start)
        return ready_since, self._canary(position, provider, account)

    def _provider_wide_since(self, provider: ProviderId) -> int | None:
        """0 without a provider-wide row; the start of its READY run; None when it is not READY."""
        wide = self._book.history(provider, None)
        if not wide:
            return 0
        start = _span_start(wide)
        return None if start is None else wide[start].at_utc_ns

    def _position(self, key: _Key, history: _History, index: int) -> int:
        """The journal position of ``history[index]``; the prefix must hold exactly ``history``."""
        positions = self._positions.get(key, [])
        if tuple(self._entries[at].record for at in positions) != history:
            raise AvailabilityRefusedError("AAL_JOURNAL_MOVED")
        return positions[index]

    def _canary(self, position: int, provider: ProviderId, account: str) -> int | None:
        """The receive time of the passed canary journaled just before ``position``, else None."""
        if position == 0:
            return None
        record = read_entry(self._entries[position - 1].line()).record
        if (
            type(record) is AiCallRecord
            and record.purpose is CallPurpose.PROBE
            and record.result.outcome is CallOutcome.OK
            and record.result.provider_id is provider
            and record.result.account_id == account
        ):
            return record.result.received_utc_ns
        return None


class AvailabilityBook:
    """The AAL of core's own journal (the module docstring). Read only.

    Raises:
        AvailabilityRefusedError: ``AAL_OWNER_REQUIRED`` when ``journal`` is not exactly the
            Core ``BrainJournal`` or ``policy`` is not an ``AalPolicy``.
    """

    __slots__ = ("_clock", "_journal", "_policy")

    def __init__(
        self, journal: BrainJournal, clock: Clock, *, policy: AalPolicy = DEFAULT_AAL_POLICY
    ) -> None:
        from trader.agent.brain.journal import BrainJournal as _Journal  # noqa: PLC0415

        if type(journal) is not _Journal or type(policy) is not AalPolicy:
            raise AvailabilityRefusedError("AAL_OWNER_REQUIRED")
        self._journal, self._clock, self._policy = journal, clock, policy

    def readiness(
        self, *, routable: frozenset[ProviderId] | None = None
    ) -> tuple[ProviderReadiness, ...]:
        """One row per ``ProviderId``, in its order, at the clock's now.

        Raises:
            AvailabilityRefusedError: the journal is broken or moved, the clock or ``routable``
                is malformed.
        """
        allowed = _routable(routable)
        return self._rows(self._now(), allowed)

    def view(
        self, previous: AalView | None = None, *, routable: frozenset[ProviderId] | None = None
    ) -> AalView:
        """The AAL at the clock's now (``brain_availability.aal_view``).

        Raises:
            AvailabilityRefusedError: as ``readiness``, or the kernel refused an input.
        """
        allowed = _routable(routable)
        now = self._now()
        rows = self._rows(now, allowed)
        return aal_view(rows, previous=previous, as_of_utc_ns=now, policy=self._policy)

    def _now(self) -> int:
        now: object = self._clock.now_utc_ns()
        if type(now) is not int or not 0 <= now <= MAX_INT64:
            raise AvailabilityRefusedError("AAL_TIME_REFUSED")
        return now

    def _rows(
        self, now: int, routable: frozenset[ProviderId] | None
    ) -> tuple[ProviderReadiness, ...]:
        from trader.agent.brain.accounts import AccountBook as _Accounts  # noqa: PLC0415
        from trader.agent.brain.journal import BrainJournal as _Journal  # noqa: PLC0415
        from trader.agent.brain.journal import JournalBrokenError  # noqa: PLC0415
        from trader.agent.brain.providers_state import ProviderBook as _Book  # noqa: PLC0415

        try:
            before = _Journal.replay(self._journal)
            book = _Book(self._journal)
            accounts = _Accounts.of(self._journal)
            after = _Journal.replay(self._journal)
        except (JournalBrokenError, ChainError):
            raise AvailabilityRefusedError("AAL_JOURNAL_BROKEN") from None
        if _tip(after) != _tip(before):
            raise AvailabilityRefusedError("AAL_JOURNAL_MOVED")
        reading = _Reading(before, book, accounts, now)
        try:
            rows = tuple(reading.row(provider, routable) for provider in ProviderId)
        except (JournalBrokenError, ChainError):
            raise AvailabilityRefusedError("AAL_JOURNAL_BROKEN") from None
        return rows
