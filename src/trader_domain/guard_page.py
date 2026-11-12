"""The FN28 dead-man page as pure L0 facts, and the Q9 external-heartbeat decision; no I/O.

Owner document: .cache/p17-design/PLAN.md FN28 (the page, its header facts, the "if the router
dies now" table per venue, the outage history, the components and the fixed text), C19 (the same
table in the recovery and daily e-mails) and Q9 (the external heartbeat). The page itself is the
P17 React portal (readme-answers PORTAL-REACT-TS-20261108); this module holds only the facts it
shows. ``trader_domain.guard_view`` holds the router-down table rows.

Every time is supplied integer local milliseconds; this module never reads a clock. ``None``
means UNKNOWN; an empty tuple is a known empty set.

Header facts (``GuardHeader``): the core state, taken from the existing vocabulary
``CoreHealth.service_state`` (STARTING, RUNNING, STOPPING) or ``None`` when the core did not
answer; the heartbeat age as an ``AgeState``; the LIVE state (``live_on``, ``None`` when not
read) with its reason; the last restart class as an ``outage_model.BootClass`` or ``None``.

The external heartbeat (Q9): ``external_heartbeat_due`` says whether the core should GET the
ping URL now. The vault entry ``notify.heartbeat_url``, the GET itself and its SCOPE-NET grant
belong to trader/notify; this decision only reads facts. Recorded decisions and gaps:

* The plan's "while RUNNING or DEGRADED" (Q9; the same pair as FN26's auto-trigger and gate G2)
  is the S11 start-state vocabulary ``trader.recon.recovery.StartState`` (WAITING, RUNNING,
  DEGRADED, HALTED; one state per (book, venue)), which this L0 module cannot import (AR-D-01).
  It is not ``CoreHealth.service_state``: the service sets that to RUNNING once its IPC server
  and brain have started (trader/sys/service/app.py), whatever the S11 states are, so a RUNNING
  service does not exclude an S11 HALTED or WAITING. The decision therefore needs both: the
  service state RUNNING (``PING_CORE_STATES``; STARTING and STOPPING never ping, and DEGRADED is
  not added to the service vocabulary, so it is refused there) AND the caller's
  ``s11_running_or_degraded`` True, i.e. the settled S11 aggregate (``VenueStartReport.state``,
  trader/sys/venues/start.py: WAITING until S11 settles, HALTED when any (book, venue) is
  HALTED) is RUNNING or DEGRADED. False (HALTED or WAITING) and ``None`` (not read) never
  qualify. Recorded gap for the trader/notify owner: the ping composer must read the current
  S11 aggregate and pass it. The ping is the only independent alert path while the mail app
  passwords are revoked (VERIFICATION P17-15), so a ping while HALTED would silence that alarm.
* "With every position VERIFIED" is a statement over the open LIVE positions. A KNOWN empty set
  (a ``RouterDownView`` with no row) satisfies it: no position is unprotected, and a flat account
  must keep pinging, or healthchecks.io would report a dead router whenever he is flat. An
  UNREAD set (``None``) never does: an unread position is never claimed protected.
* The plan sets no freshness bound on the protection read for the ping; the caller passes its
  current ``RouterDownView``. The age of protection is the supervisor's ``protect.watch`` rule.
* A clock that went backwards (the last ping, or the protection read, later than now) is
  refused: the 60 s spacing and the evidence order cannot be judged.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final, get_args

from trader_domain.guard_view import ProtectionState, ProtectionView, RouterDownView
from trader_domain.health_wire import CoreHealth
from trader_domain.outage_model import BootClass, OutageRecord
from trader_domain.portal_view import AgeState
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

GUARD_FIXED_TEXT_AR: Final = (
    "إذا انقطعت الكهرباء أو الإنترنت فالبوابة تتوقف ولا يصلك شيء من الراوتر؛ أوامر "
    "الوقف على Binance تبقى تعمل، ويمكنك رؤيتها في تطبيق Binance. الصمت ليس دليلاً "
    "على السلامة"
)
"""The fixed text of the page (PLAN FN28), byte for byte; it is never composed or translated."""

CORE_SERVICE_STATES: Final[tuple[str, ...]] = get_args(
    CoreHealth.model_fields["service_state"].annotation
)
"""The core states the page accepts: exactly ``CoreHealth.service_state``'s vocabulary."""

PING_CORE_STATES: Final = frozenset({"RUNNING"})
"""The service states that allow the external heartbeat; Q9's S11 RUNNING-or-DEGRADED condition
is the separate ``s11_running_or_degraded`` input of ``external_heartbeat_due`` (see above)."""

EXTERNAL_HEARTBEAT_INTERVAL_MS: Final = 60_000
"""Q9: the core GETs the ping URL every 60 s."""


def _ms(value: object, name: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a non-negative integer timestamp")
    return value


def _text(value: object, name: str) -> None:
    if type(value) is not str or not value.strip():
        raise ValueError(f"{name} must be non-empty text")


def _core_state(value: object) -> str | None:
    """A ``CoreHealth.service_state`` value, or ``None`` (UNKNOWN: the core did not answer)."""
    if value is None:
        return None
    if type(value) is not str or value not in CORE_SERVICE_STATES:
        raise ValueError("core_state must be a CoreHealth service_state or None (unknown)")
    return value


def _check_age(value: object, name: str) -> None:
    if value is not None and type(value) is not AgeState:
        raise TypeError(f"{name} must be an AgeState or None")


def _native_tuple(value: object, name: str) -> None:
    if type(value) is not tuple:
        raise TypeError(f"{name} must be a native tuple")


# ---------------------------------------------------------------------------------------------
# the header
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class GuardHeader:
    """The page header facts.

    A known ``core_state`` comes with its ``heartbeat`` age (a state without its age is a number
    without its age, law 6); an unknown core state may still show the last heartbeat's age.
    ``live_reason`` says why LIVE is not on: it is required while LIVE is off or unknown, and a
    LIVE that is on carries none.
    """

    core_state: str | None
    heartbeat: AgeState | None
    live_on: bool | None
    live_reason: str | None
    last_restart: BootClass | None

    def __post_init__(self) -> None:
        state = _core_state(self.core_state)
        _check_age(self.heartbeat, "heartbeat")
        if state is not None and self.heartbeat is None:
            raise ValueError("a known core state needs its heartbeat age")
        if self.live_on is not None and type(self.live_on) is not bool:
            raise TypeError("live_on must be a native bool or None (unknown)")
        if self.live_on is True:
            if self.live_reason is not None:
                raise ValueError("LIVE on carries no reason")
        else:
            _text(self.live_reason, "live_reason")
        if self.last_restart is not None and type(self.last_restart) is not BootClass:
            raise TypeError("last_restart must be a BootClass or None (unknown)")


# ---------------------------------------------------------------------------------------------
# the router-down table, per venue (P17 AMENDMENT 2)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class VenueGroup:
    """One venue's (one account's) rows of the router-down table, in the view's row order."""

    venue: VenueId
    rows: tuple[ProtectionView, ...]

    def __post_init__(self) -> None:
        if type(self.venue) is not VenueId:
            raise TypeError("a native venue id is required")
        _native_tuple(self.rows, "rows")
        if not self.rows:
            raise ValueError("a venue group holds at least one row")
        if any(type(row) is not ProtectionView for row in self.rows):
            raise TypeError("every venue group row must be a ProtectionView")
        if any(row.venue is not self.venue for row in self.rows):
            raise ValueError("a venue group holds that venue's rows only")
        instruments = [row.instrument for row in self.rows]
        if len(set(instruments)) != len(instruments):
            raise ValueError("duplicate instrument rows in a venue group")

    @property
    def verified_count(self) -> int:
        return sum(row.state is ProtectionState.VERIFIED for row in self.rows)

    @property
    def unprotected_count(self) -> int:
        """This venue's positions that are not VERIFIED (PENDING, MISSING or UNKNOWN)."""
        return len(self.rows) - self.verified_count


def group_by_venue(view: RouterDownView) -> tuple[VenueGroup, ...]:
    """The rows of ONE view per venue, in the fixed ``VenueId`` member order.

    A venue without an open position has no group; both Binance segments are one account.
    """
    if type(view) is not RouterDownView:
        raise TypeError("venue groups come from one RouterDownView")
    groups: list[VenueGroup] = []
    for venue in VenueId:
        rows = tuple(row for row in view.rows if row.venue is venue)
        if rows:
            groups.append(VenueGroup(venue, rows))
    return tuple(groups)


# ---------------------------------------------------------------------------------------------
# the outage history
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OutageRow:
    """One outage history row, read from its FN24/FN25 record; ``None`` is UNKNOWN.

    ``duration_ms`` is the outage itself (the window), never the recovery. ``live_protected``
    says whether every LIVE after-position was VERIFIED (the LIVE resume predicate); it is
    UNKNOWN when the after-positions were not read.
    """

    record: OutageRecord

    def __post_init__(self) -> None:
        if type(self.record) is not OutageRecord:
            raise TypeError("an outage row is read from an OutageRecord")

    @property
    def boot_class(self) -> BootClass:
        return self.record.boot_class

    @property
    def start_ms(self) -> int:
        return self.record.window.start_ms

    @property
    def end_ms(self) -> int:
        return self.record.window.end_ms

    @property
    def duration_ms(self) -> int:
        return self.record.window.duration_ms

    @property
    def protected_ms(self) -> int | None:
        return self.record.protected_ms

    @property
    def recovered_ms(self) -> int | None:
        return self.record.recovered_ms

    @property
    def live_protected(self) -> bool | None:
        if self.record.positions_after is None:
            return None
        return self.record.protected_in(RiskBook.LIVE)


# ---------------------------------------------------------------------------------------------
# the components
# ---------------------------------------------------------------------------------------------


class GuardComponent(StrEnum):
    """The closed set of components the page lists, in its fixed order (PLAN FN28)."""

    RECORDER = "RECORDER"
    ARCHIVE = "ARCHIVE"
    BRAINS = "BRAINS"
    DISK = "DISK"
    CLOCK = "CLOCK"
    DRILLS = "DRILLS"


class ComponentState(StrEnum):
    """A component's last observed state; anything but OK is not OK."""

    OK = "OK"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True, kw_only=True)
class ComponentRow:
    """One component, its state and the age of that observation.

    OK and FAILED were observed, so they carry their ``age``; FAILED and UNKNOWN say why in
    ``reason``; UNKNOWN may carry the age of its last attempt, or none when never observed.
    """

    component: GuardComponent
    state: ComponentState
    age: AgeState | None
    reason: str | None = None

    def __post_init__(self) -> None:
        if type(self.component) is not GuardComponent:
            raise TypeError("a native guard component is required")
        if type(self.state) is not ComponentState:
            raise TypeError("a native component state is required")
        _check_age(self.age, "age")
        if self.state is not ComponentState.UNKNOWN and self.age is None:
            raise ValueError("an observed component state needs its age")
        if self.state is ComponentState.OK:
            if self.reason is not None:
                raise ValueError("an OK component carries no reason")
        else:
            _text(self.reason, "reason")


# ---------------------------------------------------------------------------------------------
# the page
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class GuardPage:
    """Every fact of the page at the local instant ``as_of_ms``.

    Every age on the page (the heartbeat and each component) is taken at ``as_of_ms``. Facts
    are never refused for being later than the page: a clock step shows as a FUTURE age, so the
    page still renders when the clock is wrong. The outage history keeps the given order; one
    window is listed once.
    """

    as_of_ms: int
    header: GuardHeader
    router_down: RouterDownView
    outages: tuple[OutageRecord, ...]
    components: tuple[ComponentRow, ...]

    def __post_init__(self) -> None:
        _ms(self.as_of_ms, "as_of_ms")
        if type(self.header) is not GuardHeader:
            raise TypeError("the page header must be a GuardHeader")
        if type(self.router_down) is not RouterDownView:
            raise TypeError("the router-down table must be one RouterDownView")
        self._check_outages()
        self._check_components()
        self._check_ages()

    def _check_outages(self) -> None:
        _native_tuple(self.outages, "outages")
        if any(type(record) is not OutageRecord for record in self.outages):
            raise TypeError("every outage must be an OutageRecord")
        windows = [(record.window.start_ms, record.window.end_ms) for record in self.outages]
        if len(set(windows)) != len(windows):
            raise ValueError("an outage window is listed twice")

    def _check_components(self) -> None:
        _native_tuple(self.components, "components")
        if any(type(row) is not ComponentRow for row in self.components):
            raise TypeError("every component must be a ComponentRow")
        if tuple(row.component for row in self.components) != tuple(GuardComponent):
            raise ValueError("the page lists every component exactly once, in the fixed order")

    def _check_ages(self) -> None:
        ages = (self.header.heartbeat, *(row.age for row in self.components))
        for age in ages:
            if age is not None and age.as_of_ms + age.age_ms != self.as_of_ms:
                raise ValueError("every age on the page is taken at the page's own instant")

    @property
    def fixed_text(self) -> str:
        return GUARD_FIXED_TEXT_AR

    @property
    def venue_groups(self) -> tuple[VenueGroup, ...]:
        return group_by_venue(self.router_down)

    @property
    def outage_rows(self) -> tuple[OutageRow, ...]:
        return tuple(OutageRow(record) for record in self.outages)


# ---------------------------------------------------------------------------------------------
# the external heartbeat (Q9)
# ---------------------------------------------------------------------------------------------


def _all_verified(view: RouterDownView) -> bool:
    """Every open LIVE position VERIFIED; a known empty set is (see the module docstring)."""
    return all(row.state is ProtectionState.VERIFIED for row in view.rows)


def external_heartbeat_due(
    *,
    core_state: str | None,
    s11_running_or_degraded: bool | None,
    router_down: RouterDownView | None,
    last_ping_ms: int | None,
    now_ms: int,
) -> bool:
    """Whether the core should ping the external heartbeat now.

    True only while the service state allows it (``core_state``, a ``CoreHealth.service_state``
    in ``PING_CORE_STATES``), the S11 state allows it (``s11_running_or_degraded`` is True: the
    caller's settled S11 aggregate ``trader.recon.recovery.StartState`` is RUNNING or DEGRADED;
    False for HALTED or WAITING and ``None`` for unread never qualify), every open LIVE position
    is VERIFIED (``router_down``; ``None`` is an unread set and never qualifies) and at least
    ``EXTERNAL_HEARTBEAT_INTERVAL_MS`` passed since the last ping (``None``: never pinged). A
    RUNNING service alone does not exclude an S11 HALTED or WAITING (module docstring).

    Raises:
        ValueError: a core state outside ``CoreHealth.service_state``, a bad time, or a clock
            that went backwards (the last ping or the protection read later than ``now_ms``).
        TypeError: ``s11_running_or_degraded`` is neither a native bool nor ``None``, or
            ``router_down`` is neither a ``RouterDownView`` nor ``None``.
    """
    state = _core_state(core_state)
    now = _ms(now_ms, "now_ms")
    last = None if last_ping_ms is None else _ms(last_ping_ms, "last_ping_ms")
    if s11_running_or_degraded is not None and type(s11_running_or_degraded) is not bool:
        raise TypeError("s11_running_or_degraded must be a native bool or None (unread)")
    if router_down is not None and type(router_down) is not RouterDownView:
        raise TypeError("router_down must be a RouterDownView or None (unread)")
    if last is not None and now < last:
        raise ValueError("the clock went backwards since the last ping")
    if router_down is not None and now < router_down.as_of_ms:
        raise ValueError("the clock went backwards since the protection read")
    if state not in PING_CORE_STATES:
        return False
    if s11_running_or_degraded is not True:
        return False
    if router_down is None or not _all_verified(router_down):
        return False
    return last is None or now - last >= EXTERNAL_HEARTBEAT_INTERVAL_MS
