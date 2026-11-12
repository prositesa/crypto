"""Core's AAL owner: the journal's provider and account books read as AI availability (HO9-05).

"Which brains are READY now, by core's own record?" ``AvailabilityBook`` replays the actual held
``BrainJournal`` and turns it into one ``ProviderReadiness`` row per ``ProviderId`` for the pure
kernel ``trader_domain.brain_availability``, which gives the ``AalView``. It consumes the existing
projections and copies none of them: ``ProviderBook`` (providers_state) for each key's native state
history, ``AccountBook`` (accounts) for the account in effect, and the PROBE ``AiCallRecord`` with
its ``AiDispatchRecord`` for the canary that opened a READY span.

A provider's row at ``now``:

* NOT READY when the required ``routable`` set leaves it out; when the user's latest
  ``brain.provider.enable``/``brain.provider.disable`` record for it is a DISABLE, or there is
  none; when no account is in effect (``AccountBook.current``) or that account was removed; when
  the account's last state is not READY (QUOTA, SIGN_IN_NEEDED, ERROR, DISABLED, NOT_INSTALLED,
  ...); or when a provider-wide row (account None) exists and its last state is not READY. No
  writer emits a provider-wide row today; if one appears it can only take readiness away (fail
  closed).
* otherwise READY since the latest of: the first record of the account's trailing READY run, the
  time that account took effect, the first record of the provider-wide READY run (if any) and the
  time of the user's ENABLE in effect.
* its canary is the receive time of the PROBE call journaled IMMEDIATELY before the first record
  of that READY run, for the same provider and account, with an OK outcome. When a canary passes
  the runtime journals exactly that pair (the PROBE call, then the transition to OK) and nothing
  between them (``BrainRuntime.receive`` and ``_probe``); only the journal's own CHECKPOINT and
  DAY_ANCHOR can fall between, when the transition is the first record of a new UTC day
  (``BrainJournal.append`` and ``_day_for``), and they are skipped. A PROBE answer anywhere else
  proves nothing by itself (the echo verdict is the transition), so no other record counts.
* that canary counts only in the context of the activation in effect: its ``AiDispatchRecord``
  (joined by ``request_id``) carries ``context_generation`` above 0 and a ``context_ref`` of
  ``"core:"`` and the first 59 characters of the ``record_hash`` of the ``Activation`` in effect
  (``BrainRuntime._prepare`` builds it so). The runtime holds the same rule: ``_probe`` admits
  DECISION calls only for a canary dispatched at a generation above 0, and ``_probe_context``
  canaries an added account in its own context (its brain.account.add, generation 0) before a C13
  switch to it. Such a canary turns the account OK but admits no DECISION call, so it raises
  nothing here: after the switch the account needs a canary of the new activation.
* a READY run whose first record comes before an event that opens the span has no canary: the
  ACCOUNT_ACTIVATE record of the activation in effect, the first record of the provider-wide READY
  run and the user's ENABLE in effect. Its answer predates them.

THE USER'S SWITCH. ``brain.provider.disable`` writes no provider-book row: BrainAdmin journals a
BRAIN_ADMIN record and then sets ``provider.<id>.enabled`` (brain_admin ``_changes`` and
``_write_request``); only the runtime's own policy path writes a DISABLED row. So the book alone
would show a user-disabled provider as still OK. The owner reads the switch from the same journal
prefix instead: the latest PROVIDER_ENABLE or PROVIDER_DISABLE record per provider decides, and
a provider without one is not enabled (``provider.<id>.enabled`` defaults to False, GL 2.5;
BrainAdmin journals the record BEFORE the setting takes effect, and the budget's cadence reads
the same ENABLE record). A DISABLE takes the provider away at once; a re-enable starts a new
READY span that needs a canary after it and the full hold. A DISABLE that names no provider (no
writer makes one) takes every provider away. A provider enabled only by an installer's base
setting, with no journaled ENABLE, reads not READY: fail closed (hand-over item 6).

One journal prefix: the journal is replayed before and after the provider book is built and must
not have moved (it is append-only, so an equal length and tip mean every replay in between saw
that prefix); the account book is built from that same held prefix, with no second replay; and
each key's state records in that prefix must be exactly the native history ``ProviderBook``
returned, read once per key and call. Read only: no append, no timer, no setting (the policy is
injected); the injected clock is read once per call.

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
4. pass ``routable``, REQUIRED (no default; None is ``AAL_ROUTABLE_REFUSED``): the providers the
   runtime could route a call to now, which is ``BrainRuntime.routable()``. The journal alone
   over-states: a closed or broken runtime routes nothing, and after a restart the book still says
   OK while the runtime holds no canary yet. ``routable`` must never depend on cadence or budget
   pacing. ``BrainRuntime.routable()`` is the set of providers that
   ``BrainRuntime.decision_routes(role)``, the per-provider DECISION admission predicate, seats
   for at least one of the FORECASTER, BULL, BEAR, RISK and FINAL roles. A provider has a route
   for a role exactly when the runtime is available (not closed or broken), a charter owner is
   present, it is enabled, installation does not hold it, its runner has a live session, its
   status exchange completed with ``installed``, ``version_ok`` and ``signed_in`` for the account
   in effect, the configured model of the role's group (forecaster, advisor or final) is accepted
   (``model_accepted``), the local model only in a LOCAL_ROLES role, the runtime holds a canary of
   that account and model in the current activation's context, no account operation is in
   progress for it (``check_account_operation_idle``), its book state is not DISABLED,
   UNAVAILABLE or NOT_INSTALLED and no ERROR cooldown is in force (``_eligible_state``), and that
   account's activation is the one in effect. ``BrainRuntime.forecast_routes`` is NOT that set:
   it also drops every provider whose forecast cadence has not elapsed since its last DECISION
   dispatch, so right after each cycle it is empty, the view would be AI_NONE and every AI entry
   refused (``RiskCode.AI_UNAVAILABLE`` in risk_evaluate ``system``, ``no_brain`` in settlement).
   No route is an admission receipt: submit and the budget recheck every fact before the durable
   debit. The user's DISABLE needs no ``routable``: the owner reads it from the journal itself
   (above);
5. expect a drop after every settings write: any BrainAdmin settings write calls
   ``BrainRuntime.configure``, which clears every canary, and each new canary journals CHECKING
   first. That ends the READY run and restarts the span, so the AAL can drop, even to AI_NONE,
   until the new canary has passed and ``ai.aal.recover_hold_s`` has elapsed after it;
6. know that a provider without a journaled ENABLE stays not READY, and that
   ``brain.provider.enable`` cannot repair it while ``provider.<id>.enabled`` is already true:
   BrainAdmin ``_write_request`` writes no record when the settings digest is unchanged. That is a
   BrainAdmin follow-up for the Phase 7 lane, not this module.

Owner document: .cache/brain-design/PLAN.md task B7 (provider book, account book, journal);
    GLOSSARY.md D-13, O-01..O-05 and 2.4; AI_PROVIDERS.md 5 and 12; AI_AGENT.md 13
    (``ai.aal.recover_hold_s``); ARCHITECTURE.md AR-P-09; .cache/p5-design/PLAN.md HO9-05;
    master prompt M§5, M§54, M§55.
Filled in: Phase 9 (brain lane, HO9-05), the owner; the OperatingFacts wiring is Root's.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final, NamedTuple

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
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    BrainAdminRecord,
    ChainError,
    JournalEntry,
    ProviderStateRecord,
    RecordKind,
    read_entry,
)
from trader_domain.brain_wire import CallOutcome, CallPurpose

if TYPE_CHECKING:
    from trader.agent.brain.accounts import AccountBook, Activation
    from trader.agent.brain.journal import BrainJournal
    from trader.agent.brain.providers_state import ProviderBook
    from trader_domain.clock import Clock

type _Key = tuple[ProviderId, str | None]
type _History = tuple[ProviderStateRecord, ...]

_SWITCHES: Final = frozenset({AdminVerb.PROVIDER_ENABLE, AdminVerb.PROVIDER_DISABLE})
"""The verbs that set ``provider.<id>.enabled``; a version2 BRAIN_ADMIN only adds an account."""

_JOURNAL_OWNED: Final = frozenset({RecordKind.CHECKPOINT, RecordKind.DAY_ANCHOR})
"""The journal's own records: ``BrainJournal.append`` writes them first when a UTC day begins."""


class _Canary(NamedTuple):
    """A passed canary journaled just before a READY run, and the dispatch it answered."""

    received_utc_ns: int
    dispatch: AiDispatchRecord


def _routable(value: object) -> frozenset[ProviderId]:
    """The runtime's routable set, required: a missing set is refused, never every provider."""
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


def _context_ref(activation: Activation) -> str:
    """The dispatch context of a call in ``activation``, as ``BrainRuntime._prepare`` writes it:
    ``"core:"`` and the first 59 characters of the activation's record hash."""
    return "core:" + activation.record_hash[:59]


class _Reading:
    """One consistent journal prefix and the two projections built from it, at ``now``."""

    __slots__ = (
        "_accounts",
        "_admin",
        "_book",
        "_dispatches",
        "_enabled",
        "_entries",
        "_now",
        "_positions",
    )

    def __init__(
        self,
        entries: tuple[JournalEntry, ...],
        book: ProviderBook,
        accounts: AccountBook,
        now: int,
    ) -> None:
        self._entries, self._book, self._accounts, self._now = entries, book, accounts, now
        positions: dict[_Key, list[int]] = {}
        admin: dict[str, int] = {}
        dispatches: dict[str, AiDispatchRecord] = {}
        switches: dict[ProviderId, tuple[int, int] | None] = {}
        for index, entry in enumerate(entries):
            record = entry.record
            if type(record) is ProviderStateRecord:
                positions.setdefault((record.provider_id, record.account_id), []).append(index)
            elif type(record) is AiDispatchRecord:
                # A request is dispatched once (the budget refuses a repeated request id).
                dispatches.setdefault(record.request_id, record)
            elif record.kind is RecordKind.BRAIN_ADMIN:
                admin[entry.record_hash] = index
            if type(record) is BrainAdminRecord and record.verb in _SWITCHES:
                # The latest switch per provider: an ENABLE's position and time, a DISABLE None.
                on = (index, record.at_utc_ns) if record.verb is AdminVerb.PROVIDER_ENABLE else None
                named = tuple(ProviderId) if record.provider_id is None else (record.provider_id,)
                for provider in named:
                    switches[provider] = on
        self._positions, self._admin, self._dispatches = positions, admin, dispatches
        self._enabled = {key: value for key, value in switches.items() if value is not None}

    def row(self, provider: ProviderId, routable: frozenset[ProviderId]) -> ProviderReadiness:
        if provider not in routable:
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
        enabled = self._enabled.get(provider)
        if enabled is None:
            return None
        enable_position, enabled_utc_ns = enabled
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
        wide = None if start is None else self._provider_wide(provider)
        if start is None or wide is None:
            return None
        provider_since, wide_position = wide
        opening = history[start]
        ready_since = max(opening.at_utc_ns, effective, provider_since, enabled_utc_ns)
        position = self._position((provider, account), history, start)
        canary = self._canary(position, provider, account)
        # The canary of this span (the module docstring): the READY run began after every event
        # that opens the span, and the canary was dispatched in the activation in effect.
        # The switched and generation clauses are defence in depth, implied by the context
        # check (up to a 59-character record-hash prefix collision): a dispatch whose context
        # names this activation's record hash was made after that record, so after its switch,
        # and a generation-0 canary carries its brain.account.add hash instead.
        if canary is None or (
            position < max(wide_position, enable_position)
            or position < self._switched(activation)
            or canary.dispatch.context_ref != _context_ref(activation)
            or canary.dispatch.context_generation <= 0
        ):
            return ready_since, None
        return ready_since, canary.received_utc_ns

    def _provider_wide(self, provider: ProviderId) -> tuple[int, int] | None:
        """The start of the provider-wide READY run and its journal position; (0, -1) without a
        provider-wide row; None when its last state is not READY."""
        wide = self._book.history(provider, None)
        if not wide:
            return 0, -1
        start = _span_start(wide)
        if start is None:
            return None
        return wide[start].at_utc_ns, self._position((provider, None), wide, start)

    def _position(self, key: _Key, history: _History, index: int) -> int:
        """The journal position of ``history[index]``; the prefix must hold exactly ``history``."""
        positions = self._positions.get(key, [])
        if tuple(self._entries[at].record for at in positions) != history:
            raise AvailabilityRefusedError("AAL_JOURNAL_MOVED")
        return positions[index]

    def _switched(self, activation: Activation) -> int:
        """The journal position of the ACCOUNT_ACTIVATE record of ``activation``."""
        position = self._admin.get(activation.record_hash)
        if position is None:
            raise AvailabilityRefusedError("AAL_JOURNAL_MOVED")
        return position

    def _canary(self, position: int, provider: ProviderId, account: str) -> _Canary | None:
        """The passed canary journaled just before ``position`` and its dispatch, else None.

        The journal's own CHECKPOINT and DAY_ANCHOR records are skipped: ``BrainJournal.append``
        writes them before the transition when the verdict falls on a new UTC day.
        """
        before = position - 1
        while before >= 0 and self._entries[before].record.kind in _JOURNAL_OWNED:
            before -= 1
        if before < 0:
            return None
        record = read_entry(self._entries[before].line()).record
        if (
            type(record) is AiCallRecord
            and record.purpose is CallPurpose.PROBE
            and record.result.outcome is CallOutcome.OK
            and record.result.provider_id is provider
            and record.result.account_id == account
        ):
            dispatch = self._dispatches.get(record.request_id)
            return None if dispatch is None else _Canary(record.result.received_utc_ns, dispatch)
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

    def readiness(self, *, routable: frozenset[ProviderId]) -> tuple[ProviderReadiness, ...]:
        """One row per ``ProviderId``, in its order, at the clock's now.

        ``routable`` is required: the providers the runtime can route now (the module docstring).

        Raises:
            AvailabilityRefusedError: the journal is broken or moved, the clock or ``routable``
                is malformed or missing.
        """
        allowed = _routable(routable)
        return self._rows(self._now(), allowed)

    def view(self, previous: AalView | None = None, *, routable: frozenset[ProviderId]) -> AalView:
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

    def _rows(self, now: int, routable: frozenset[ProviderId]) -> tuple[ProviderReadiness, ...]:
        from trader.agent.brain.accounts import AccountBook as _Accounts  # noqa: PLC0415
        from trader.agent.brain.journal import BrainJournal as _Journal  # noqa: PLC0415
        from trader.agent.brain.journal import JournalBrokenError  # noqa: PLC0415
        from trader.agent.brain.providers_state import ProviderBook as _Book  # noqa: PLC0415

        try:
            before = _Journal.replay(self._journal)
            book = _Book(self._journal)
            accounts = _Accounts(before)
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
