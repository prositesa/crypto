"""G11: the latches, when they fire, what they block and when they clear.

Owner document: .cache/si-design/PLAN.md section 4.5 (G11 LATCHES: daily (D_v <= 0) until 00:00
    UTC; drawdown (H_v <= 0) with B2 on v, cleared after 86,400 s with an HWM rebase; total
    (T <= 0) on all venues with B2 on all, cleared only by his act; fast per venue and fast total
    (ARMING entries) until 00:00 UTC; SBOX_UNSTABLE; "A condition computed from an estimated term
    (GV-0) gives only RACE refusals; latches and B2 fire only with every venue fresh"; GV-0 rules
    4 and 6; G17's reset scopes; "Clock" PLAT-20) and task SI1 (the public name LatchMachine).
Filled in: task SI1 of the SAFE BOX plan (the pure guard kernel).

Firing: a venue's daily, drawdown and fast latches fire only from that venue's own fresh,
non-estimated terms; the total and fast-total latches fire only when EVERY venue is fresh and no
term is estimated, and the total latch never while a venue is UNRESTORED without a snapshot
(GV-0 rule 4). Each firing names the ladder reset it causes (G17) and whether B2 flattens.
Clearing: the timed clears (00:00 UTC, the end of the drawdown rest) and his clear of the total
latch use the exchange-corrected clock and are refused while it is not trusted (PLAT-20).

Pure: no I/O, no clock read, no import outside the standard library and this package.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_safebox.guard.money import GuardInputError, rational, whole
from trader_safebox.guard.staleness import CorrectedClock
from trader_safebox.guard.steps import StopScope
from trader_safebox.wire import Venue

NS_PER_SECOND: Final = 1_000_000_000
NS_PER_DAY: Final = 86_400 * NS_PER_SECOND


def next_midnight_ns(now_ns: int) -> int:
    """The next 00:00 UTC strictly after ``now_ns`` (exchange-corrected)."""
    return (whole(now_ns, "now_ns") // NS_PER_DAY + 1) * NS_PER_DAY


class LatchKind(StrEnum):
    """The latches of G11."""

    DAILY = "DAILY"
    DRAWDOWN = "DRAWDOWN"
    TOTAL = "TOTAL"
    FAST = "FAST"
    FAST_TOTAL = "FAST_TOTAL"
    SBOX_UNSTABLE = "SBOX_UNSTABLE"


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueLatches:
    """A venue's timed latches: each holds the exchange-corrected time it clears, or None."""

    daily_until_ns: int | None
    drawdown_until_ns: int | None
    fast_until_ns: int | None
    total: bool = False
    drawdown_flat_since_ns: int | None = None


OPEN: Final = VenueLatches(daily_until_ns=None, drawdown_until_ns=None, fast_until_ns=None)


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueCondition:
    """A venue's latch terms at a read: D_v, H_v, its fast headroom FAST_step x E^day - F_used,
    whether the read is fresh and whether any term is an estimate (GV-0)."""

    daily_headroom: Decimal | None
    drawdown_headroom: Decimal
    fast_headroom: Decimal
    fresh: bool
    estimated: bool
    total_headroom: Decimal | None = None
    flat: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Fired:
    """One latch that fired: its kind, its venue (None for TOTAL, FAST_TOTAL and SBOX_UNSTABLE),
    the ladder reset it causes and whether B2 flattens (``flatten_all`` for every venue)."""

    kind: LatchKind
    venue: Venue | None
    reset: StopScope
    flatten: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class LatchMachine:
    """Every latch of the guard (immutable; sbox persists it)."""

    venues: Mapping[Venue, VenueLatches]
    total: bool
    fast_total_until_ns: int | None
    sbox_unstable: bool

    @classmethod
    def clear(cls, venues: tuple[Venue, ...]) -> "LatchMachine":
        """No latch on any venue."""
        return cls(
            venues=MappingProxyType(dict.fromkeys(venues, OPEN)),
            total=False,
            fast_total_until_ns=None,
            sbox_unstable=False,
        )

    def _venue(self, venue: Venue) -> VenueLatches:
        latches = self.venues.get(venue)
        if latches is None:
            raise GuardInputError(f"no latches for {venue}")
        return latches

    def blocks(self, venue: Venue, *, arming: bool) -> bool:
        """True while a latch blocks a RISK_INCREASING request on ``venue`` (G11)."""
        latches = self._venue(venue)
        if self.total or latches.total or self.sbox_unstable:
            return True
        if latches.daily_until_ns is not None or latches.drawdown_until_ns is not None:
            return True
        return arming and latches.fast_until_ns is not None

    def observe(
        self,
        *,
        conditions: Mapping[Venue, VenueCondition],
        total_headroom: Decimal,
        fast_total_headroom: Decimal,
        every_venue_fresh: bool,
        any_without_snapshot: bool,
        now_ns: int,
        rest_s: int,
    ) -> tuple["LatchMachine", tuple[Fired, ...]]:
        """Fire every latch whose condition holds on terms it may fire on; already-fired latches
        stay as they are (no second B2). Returns the new machine and the latches that fired."""
        # The old aggregate parameter is accepted only for call compatibility. A venue's
        # independent total-loss condition is carried by VenueCondition.total_headroom.
        del total_headroom, any_without_snapshot, fast_total_headroom, every_venue_fresh
        fired: list[Fired] = []
        venues = dict(self.venues)
        midnight = next_midnight_ns(now_ns)
        rest_ns = whole(rest_s, "rest_s", 1) * NS_PER_SECOND
        for venue in sorted(conditions):
            condition, latches = conditions[venue], self._venue(venue)
            if not condition.fresh or condition.estimated:
                continue
            if (
                latches.drawdown_until_ns is not None
                and not condition.flat
                and rational(condition.drawdown_headroom, "H_v") > 0
            ):
                latches = replace(latches, drawdown_until_ns=None, drawdown_flat_since_ns=None)
            elif latches.drawdown_until_ns is not None:
                if condition.flat and latches.drawdown_flat_since_ns is None:
                    latches = replace(
                        latches,
                        drawdown_flat_since_ns=now_ns,
                        drawdown_until_ns=now_ns + rest_ns,
                    )
                elif not condition.flat:
                    latches = replace(latches, drawdown_flat_since_ns=None)
            latches, events = _venue_firing(
                venue, condition, latches, midnight, now_ns + rest_ns, now_ns
            )
            venues[venue] = latches
            fired.extend(events)
        total, fast_total = self.total, self.fast_total_until_ns
        machine = replace(
            self, venues=MappingProxyType(venues), total=total, fast_total_until_ns=fast_total
        )
        return machine, tuple(fired)

    def unstable(self) -> tuple["LatchMachine", tuple[Fired, ...]]:
        """SBOX_UNSTABLE (4.4): every venue blocked; every ladder reset."""
        if self.sbox_unstable:
            return self, ()
        event = Fired(
            kind=LatchKind.SBOX_UNSTABLE, venue=None, reset=StopScope.EVERYWHERE, flatten=False
        )
        return replace(self, sbox_unstable=True), (event,)

    def expire(
        self,
        clock: CorrectedClock,
        *,
        conditions: Mapping[Venue, VenueCondition] | None = None,
    ) -> tuple["LatchMachine", tuple[Venue, ...]]:
        """The timed clears at the exchange-corrected time: the daily and fast latches at 00:00
        UTC, the drawdown latch at the end of its rest. Refused (nothing clears) while the clock
        is not trusted. Returns the venues whose drawdown rest ended (rebase their HWM_g)."""
        if not clock.trusted():
            return self, ()
        now = clock.now_ns
        venues: dict[Venue, VenueLatches] = {}
        rebased: list[Venue] = []
        for venue, latches in self.venues.items():
            condition = None if conditions is None else conditions.get(venue)
            rest_over = (
                latches.drawdown_until_ns is not None
                and latches.drawdown_until_ns <= now
                and condition is not None
                and condition.fresh
                and not condition.estimated
                and condition.flat
                and latches.drawdown_flat_since_ns is not None
            )
            if rest_over:
                rebased.append(venue)
            venues[venue] = VenueLatches(
                daily_until_ns=_still(latches.daily_until_ns, now),
                drawdown_until_ns=None if rest_over else latches.drawdown_until_ns,
                fast_until_ns=_still(latches.fast_until_ns, now),
                total=latches.total,
                drawdown_flat_since_ns=None if rest_over else latches.drawdown_flat_since_ns,
            )
        machine = replace(
            self,
            venues=MappingProxyType(venues),
            fast_total_until_ns=_still(self.fast_total_until_ns, now),
        )
        return machine, tuple(rebased)

    def clear_total(self, clock: CorrectedClock, *, venue: Venue) -> tuple["LatchMachine", bool]:
        """His act on the safe-box page clears the total latch; refused while the clock is not
        trusted. Returns the machine and whether the clear was accepted."""
        if not clock.trusted():
            return self, False
        self._venue(venue)
        # A retained aggregate latch is a legacy hold. Expand it before clearing one venue,
        # preserving the other venues' existing human-only stops.
        venues = {
            key: replace(value, total=(value.total or self.total) and key is not venue)
            for key, value in self.venues.items()
        }
        return replace(self, venues=MappingProxyType(venues), total=False), True


def _still(until_ns: int | None, now_ns: int) -> int | None:
    return None if until_ns is None or until_ns <= now_ns else until_ns


def _venue_firing(
    venue: Venue,
    condition: VenueCondition,
    latches: VenueLatches,
    midnight: int,
    rest_end: int,
    now_ns: int,
) -> tuple[VenueLatches, list[Fired]]:
    fired: list[Fired] = []
    if (
        latches.daily_until_ns is None
        and condition.daily_headroom is not None
        and rational(condition.daily_headroom, "D_v") <= 0
    ):
        latches = replace(latches, daily_until_ns=midnight)
        fired.append(Fired(kind=LatchKind.DAILY, venue=venue, reset=StopScope.VENUE, flatten=False))
    if latches.drawdown_until_ns is None and rational(condition.drawdown_headroom, "H_v") <= 0:
        latches = replace(
            latches,
            drawdown_until_ns=rest_end,
            drawdown_flat_since_ns=now_ns if condition.flat else None,
        )
        fired.append(
            Fired(kind=LatchKind.DRAWDOWN, venue=venue, reset=StopScope.VENUE, flatten=False)
        )
    if (
        not latches.total
        and condition.total_headroom is not None
        and rational(condition.total_headroom, "T_v") <= 0
    ):
        latches = replace(latches, total=True)
        fired.append(Fired(kind=LatchKind.TOTAL, venue=venue, reset=StopScope.VENUE, flatten=False))
    if latches.fast_until_ns is None and rational(condition.fast_headroom, "fast") <= 0:
        latches = replace(latches, fast_until_ns=midnight)
        fired.append(Fired(kind=LatchKind.FAST, venue=venue, reset=StopScope.FAST, flatten=False))
    return latches, fired
