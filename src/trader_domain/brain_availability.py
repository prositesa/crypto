"""The AI Availability Level (AAL): which brain families are READY now, and what that allows (L0).

"How much AI can the system lean on right now?" GLOSSARY D-13 and 2.4 answer with four levels;
this module computes them from per-provider readiness DATA. It reads no journal, no clock and no
setting: the owner (``trader.agent.brain.availability``) projects core's provider and account
books into ``ProviderReadiness`` rows, the time and the previous view are arguments, and the hold
is the injected ``AalPolicy`` (``ai.aal.recover_hold_s``, 300 s by default, AI_AGENT 13).

THE LEVELS (GLOSSARY 2.4, AI_PROVIDERS 5):

* AI_FULL: at least two distinct external families READY. Entries allowed, full management.
* AI_SINGLE: exactly one external family READY, with or without the local model. Entries
  allowed, full management (a ``RiskLimitSet`` may carry an AAL multiplier; not here).
* AI_LOCAL_ONLY: only the LOCAL family READY (``ollama``, whatever local model it serves: Qwen or
  Llama). No entry, reduce-only management (O-03, PRV-13, PRV-16).
* AI_NONE: no family READY. No entry, ``Guard`` only (O-04); no decision is invented (M§54).

Every brain counts (M§5): an external family is any ``ProviderFamily`` other than LOCAL, so
Claude, ChatGPT (Codex), Gemini (agy), Grok, Copilot, Kimi and Mistral (vibe) each make one. The
reserved API-key adapters (``API_KEY_PROVIDERS``) never count: the user refuses API keys for AI.
A row is one provider, so two accounts of one provider are one provider, and providers count by
family (``FAMILY_OF``), so two providers of one family are one family.

READY (``READY_STATES``) is a provider-book state whose M§80 tile is Connected
(``brain_status.BOOK_DISPLAY``): OK and OK_WARN. QUOTA, SIGN_IN_NEEDED, SIGNING_IN, ERROR, DISABLED,
NOT_INSTALLED, UNAVAILABLE, NEW and CHECKING are not READY.

DOWNGRADE AND RISE (O-01). A view is computed from the rows and the PREVIOUS view. A family counts
now when one of its READY providers

(a) is ELIGIBLE: READY continuously for ``recover_hold_s`` (``as_of - ready_since >= hold``) and
    its READY span was opened by a successful canary (``canary_ok_utc_ns`` is not None); or
(b) was already counted in the previous view and has been READY continuously since before it
    (``ready_since <= previous.as_of_utc_ns``).

So a downgrade applies at once: a provider that is not READY never counts, and one that left READY
between two views has a later ``ready_since`` and must be eligible again. A family adds to the
level only through (a). With no previous view nothing is carried: the first view counts eligible
providers only (fail closed). The previous VIEW, not only its level, is taken: its families and
its time are what (b) needs to see an outage that began and ended between two views.

THE CANARY OF A SPAN. Core's runtime enters OK only through a passed canary: it journals the
PROBE dispatch and CHECKING before it sends every canary, then on the answer the PROBE call record
and, at once, the CHECKING to OK transition (``BrainRuntime._one``, ``receive``, ``_probe``). A
canary answer is therefore never received inside a READY span of the book: the canary of a span is
the one whose verdict opened it, journaled just BEFORE the span's first record (only the journal's
own CHECKPOINT and DAY_ANCHOR can lie between, at a UTC day change). It counts only when it was
dispatched in the context of the account activation in effect, at a generation above 0: the
runtime admits DECISION calls only for such a canary (``_probe``), while an added account's
canary before a switch to it runs at generation 0 in the account's own context
(``_probe_context``) and admits none. A span that began before an event that opens it (the
activation in effect, the provider-wide READY run, the user's ENABLE in effect) has no canary.
``canary_ok_utc_ns`` is that canary's receive time; the owner binds it to the span by journal
order and by the dispatch context. A READY span without such a canary (written by anything else,
or opened before the switch to the account in effect) can keep a family that (b) carries, but
never raises the level.

REFUSALS. Every malformed or inconsistent input is a typed refusal (``AvailabilityRefusedError``
with its ``code``), never a level: a row set that is not one row for every ``ProviderId`` (so no
brain is left out by omission and none is counted twice), a time that is not native UTC
nanoseconds or lies after ``as_of``, a previous view after ``as_of`` or not consistent with
itself, a policy that is not an ``AalPolicy``. ``ai_available`` is True exactly for AI_SINGLE and
AI_FULL and refuses anything that is not a consistent ``AalView``.

Owner document: GLOSSARY.md D-13, 1.11 O-01..O-05 and 2.4 (the AAL table); AI_PROVIDERS.md 5
    (provider states and the AAL) and 12 (provider-layer behaviour by AAL); AI_AGENT.md 13
    (``ai.aal.recover_hold_s`` 300); ARCHITECTURE.md AR-P-09 (``aal_scenarios_pass`` = all,
    ``invented_decisions`` = 0); .cache/p5-design/PLAN.md HO9-05 (the AAL itself is Phase 9);
    master prompt M§5, M§54, M§55.
Filled in: Phase 9 (brain lane, HO9-05), the kernel.

Pure L0: no I/O, no clock read, no setting read, no randomness.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Self

from trader_domain.brain_catalog import API_KEY_PROVIDERS, FAMILY_OF, ProviderFamily, ProviderId
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_records import ProviderBookState
from trader_domain.brain_status import BOOK_DISPLAY, ProviderDisplay
from trader_domain.clock import NS_PER_S


class AalLevel(StrEnum):
    """GLOSSARY 2.4: the AI Availability Level."""

    AI_FULL = "AI_FULL"
    AI_SINGLE = "AI_SINGLE"
    AI_LOCAL_ONLY = "AI_LOCAL_ONLY"
    AI_NONE = "AI_NONE"


class AalManagement(StrEnum):
    """GLOSSARY 2.4, column Management: what may still be done for open positions."""

    FULL = "FULL"
    REDUCE_ONLY = "REDUCE_ONLY"
    GUARD_ONLY = "GUARD_ONLY"


class AvailabilityRefusedError(ValueError):
    """A typed refusal: the input is malformed or inconsistent; ``code`` names the cause."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


READY_STATES: Final[frozenset[ProviderBookState]] = frozenset(
    state for state, shown in BOOK_DISPLAY.items() if shown is ProviderDisplay.CONNECTED
)
"""The provider-book states that are READY: the tile is Connected (OK, OK_WARN)."""

ENTRY_LEVELS: Final[frozenset[AalLevel]] = frozenset({AalLevel.AI_FULL, AalLevel.AI_SINGLE})
"""GLOSSARY 2.4 and the entry gate: a new entry needs AI_SINGLE or AI_FULL."""

MANAGEMENT_OF: Final[Mapping[AalLevel, AalManagement]] = MappingProxyType(
    {
        AalLevel.AI_FULL: AalManagement.FULL,
        AalLevel.AI_SINGLE: AalManagement.FULL,
        AalLevel.AI_LOCAL_ONLY: AalManagement.REDUCE_ONLY,
        AalLevel.AI_NONE: AalManagement.GUARD_ONLY,
    }
)
"""GLOSSARY 2.4, column Management, for every level."""

FULL_FAMILIES: Final = 2
"""GLOSSARY 2.4: AI_FULL is at least two distinct external families READY."""

DEFAULT_RECOVER_HOLD_S: Final = 300
"""AI_AGENT.md 13: ``ai.aal.recover_hold_s`` 300 (class H; AI reach NEVER)."""

MAX_RECOVER_HOLD_S: Final = MAX_INT64 // NS_PER_S
"""The largest hold whose nanoseconds still fit a native 64-bit time."""


def _whole(value: object, high: int, code: str) -> int:
    if type(value) is not int or not 0 <= value <= high:
        raise AvailabilityRefusedError(code)
    return value


def _families(value: object) -> frozenset[ProviderFamily]:
    if type(value) is not frozenset or any(type(item) is not ProviderFamily for item in value):
        raise AvailabilityRefusedError("AAL_VIEW_REFUSED")
    return value


def level_of(families: frozenset[ProviderFamily]) -> AalLevel:
    """The level of a set of counted families (GLOSSARY 2.4).

    Raises:
        AvailabilityRefusedError: ``families`` is not a frozenset of ``ProviderFamily``.
    """
    external = _families(families) - {ProviderFamily.LOCAL}
    if len(external) >= FULL_FAMILIES:
        return AalLevel.AI_FULL
    if external:
        return AalLevel.AI_SINGLE
    if ProviderFamily.LOCAL in families:
        return AalLevel.AI_LOCAL_ONLY
    return AalLevel.AI_NONE


@dataclass(frozen=True, slots=True)
class AalPolicy:
    """The injected AAL setting (``ai.aal.recover_hold_s``); this module reads no config.

    Raises:
        AvailabilityRefusedError: the hold is not a whole number of seconds in range.
    """

    recover_hold_s: int = DEFAULT_RECOVER_HOLD_S

    def __post_init__(self) -> None:
        _whole(self.recover_hold_s, MAX_RECOVER_HOLD_S, "AAL_POLICY_REFUSED")


DEFAULT_AAL_POLICY: Final = AalPolicy()


@dataclass(frozen=True, slots=True)
class ProviderReadiness:
    """One provider now: READY or not, since when, and the canary that opened its READY span.

    ``ready_since_utc_ns`` is the start of the current continuous READY span (None when not
    READY); ``canary_ok_utc_ns`` is when the successful canary whose verdict opened that span, in
    the context of the account activation in effect, was received (None: the span has no such
    canary; always None when not READY).

    Raises:
        AvailabilityRefusedError: a field is not of its type, or a provider that is not READY
            names a span or a canary.
    """

    provider_id: ProviderId
    ready: bool
    ready_since_utc_ns: int | None = None
    canary_ok_utc_ns: int | None = None

    def __post_init__(self) -> None:
        _check_row(self)


def _check_row(row: object) -> ProviderReadiness:
    code = "AAL_READINESS_REFUSED"
    if type(row) is not ProviderReadiness:
        raise AvailabilityRefusedError(code)
    if type(row.provider_id) is not ProviderId or type(row.ready) is not bool:
        raise AvailabilityRefusedError(code)
    if row.ready:
        _whole(row.ready_since_utc_ns, MAX_INT64, code)
        if row.canary_ok_utc_ns is not None:
            _whole(row.canary_ok_utc_ns, MAX_INT64, code)
    elif row.ready_since_utc_ns is not None or row.canary_ok_utc_ns is not None:
        raise AvailabilityRefusedError(code)
    return row


@dataclass(frozen=True, slots=True)
class AalView:
    """The AAL at ``as_of_utc_ns``: the level, the families that count, and what they allow.

    Raises:
        AvailabilityRefusedError: the fields are not of their types or not consistent (the level
            is not the level of the families, or entries/management are not the level's).
    """

    level: AalLevel
    ready_families: frozenset[ProviderFamily]
    entries_allowed: bool
    management: AalManagement
    as_of_utc_ns: int

    def __post_init__(self) -> None:
        _check_view(self)

    @classmethod
    def of(cls, ready_families: frozenset[ProviderFamily], *, as_of_utc_ns: int) -> Self:
        """The consistent view of ``ready_families`` at ``as_of_utc_ns``."""
        level = level_of(ready_families)
        return cls(level, ready_families, level in ENTRY_LEVELS, MANAGEMENT_OF[level], as_of_utc_ns)


def _check_view(view: object) -> AalView:
    code = "AAL_VIEW_REFUSED"
    if type(view) is not AalView or type(view.level) is not AalLevel:
        raise AvailabilityRefusedError(code)
    if view.level is not level_of(view.ready_families):
        raise AvailabilityRefusedError(code)
    if view.entries_allowed is not (view.level in ENTRY_LEVELS):
        raise AvailabilityRefusedError(code)
    if view.management is not MANAGEMENT_OF[view.level]:
        raise AvailabilityRefusedError(code)
    _whole(view.as_of_utc_ns, MAX_INT64, code)
    return view


def _census(readiness: Sequence[ProviderReadiness], as_of: int) -> tuple[ProviderReadiness, ...]:
    """The rows, checked: exactly one for every ``ProviderId``, none of a time after ``as_of``."""
    given: object = readiness
    if type(given) not in (tuple, list):
        raise AvailabilityRefusedError("AAL_READINESS_REFUSED")
    by_provider: dict[ProviderId, ProviderReadiness] = {}
    for item in readiness:
        row = _check_row(item)
        if row.provider_id in by_provider:
            raise AvailabilityRefusedError("AAL_READINESS_INCOMPLETE")
        by_provider[row.provider_id] = row
        times = (row.ready_since_utc_ns, row.canary_ok_utc_ns)
        if any(time is not None and time > as_of for time in times):
            raise AvailabilityRefusedError("AAL_READINESS_FUTURE")
    if set(by_provider) != set(ProviderId):
        raise AvailabilityRefusedError("AAL_READINESS_INCOMPLETE")
    return tuple(by_provider.values())


def _counts(row: ProviderReadiness, previous: AalView | None, as_of: int, hold_ns: int) -> bool:
    """True when ``row``'s family counts now: eligible, or carried from the previous view."""
    since = row.ready_since_utc_ns
    if not row.ready or since is None or row.provider_id in API_KEY_PROVIDERS:
        return False
    if as_of - since >= hold_ns and row.canary_ok_utc_ns is not None:
        return True
    return (
        previous is not None
        and FAMILY_OF[row.provider_id] in previous.ready_families
        and since <= previous.as_of_utc_ns
    )


def aal_view(
    readiness: Sequence[ProviderReadiness],
    *,
    previous: AalView | None,
    as_of_utc_ns: int,
    policy: AalPolicy = DEFAULT_AAL_POLICY,
) -> AalView:
    """The AAL at ``as_of_utc_ns`` from one row per provider and the previous view.

    The order of the rows does not matter. ``previous`` is the view this caller computed last
    (None: none yet, so nothing is carried).

    Raises:
        AvailabilityRefusedError: an input is malformed or inconsistent (the module docstring).
    """
    as_of = _whole(as_of_utc_ns, MAX_INT64, "AAL_TIME_REFUSED")
    if type(policy) is not AalPolicy:
        raise AvailabilityRefusedError("AAL_POLICY_REFUSED")
    hold_ns = _whole(policy.recover_hold_s, MAX_RECOVER_HOLD_S, "AAL_POLICY_REFUSED") * NS_PER_S
    if previous is not None:
        _check_view(previous)
        if previous.as_of_utc_ns > as_of:
            raise AvailabilityRefusedError("AAL_TIME_BACKWARDS")
    rows = _census(readiness, as_of)
    families = frozenset(
        FAMILY_OF[row.provider_id] for row in rows if _counts(row, previous, as_of, hold_ns)
    )
    return AalView.of(families, as_of_utc_ns=as_of)


def ai_available(view: AalView) -> bool:
    """``OperatingFacts.ai_available``: True exactly for AI_SINGLE and AI_FULL.

    Raises:
        AvailabilityRefusedError: ``view`` is not a consistent ``AalView`` (never True).
    """
    checked = _check_view(view)
    return checked.level in ENTRY_LEVELS
