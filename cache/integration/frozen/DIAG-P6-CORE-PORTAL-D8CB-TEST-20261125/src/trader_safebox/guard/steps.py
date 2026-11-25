"""The climb ladders of G17: the pace, the scope of a reset and the RESET FLOOR.

Owner document: .cache/si-design/PLAN.md section 4.5 (G17 CLIMB PACE: the four ladders, the
    7-day pace per (venue, ladder), the scope of a reset (readme :168, P4 AMENDMENT 7; QR-13,
    CA-12, ADV-09) and the RESET FLOOR (QR2-05); B3's steps "at the higher of the steps in force
    and the steps in force just before v's last reset"; "Clock" PLAT-20) and task SI1 (the public
    name LadderState "keyed by (venue, ladder), with up, down, reset(scope) and the RESET FLOOR
    (k, RESET_PENDING)"; data/ladders.json).
Filled in: task SI1 of the SAFE BOX plan (the pure guard kernel).

The risk-per-trade, daily-loss and drawdown ladders are kept per venue; the fast ladder is
global. Up: at most one step per (venue, ladder) per 7 days, measured on the exchange-corrected
clock, refused while |local - exchange| > 1 s, while a stored time lies in the future, and while
the ladder is RESET_PENDING (GuardCode.CLIMB_STEP). Down: one step at once. A reset sets the
risk-per-trade and fast ladders to their start at once and the daily and drawdown ladders to the
reset floor k (the lowest step with k - loss >= one step width, at least the start, never above
the step in force before the reset), at the venue's fresh read; while k is above the start the
ladder is RESET_PENDING and k may only fall. A reset therefore never makes D_v or H_v <= 0 by
itself and never fires a latch or B2 (G-P11).

Pure: no I/O, no clock read, no import outside the standard library and this package.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_safebox.codes import GuardCode
from trader_safebox.guard.money import GuardInputError, nonnegative, unit_share, whole
from trader_safebox.guard.staleness import CorrectedClock
from trader_safebox.wire import Ladder, LadderScope, Venue

NS_PER_SECOND: Final = 1_000_000_000
LADDERS_FORMAT: Final = 1
VENUE_LADDERS: Final = (Ladder.RISK_PER_TRADE, Ladder.DAILY_LOSS, Ladder.DRAWDOWN)
FLOOR_LADDERS: Final = (Ladder.DAILY_LOSS, Ladder.DRAWDOWN)
"""G17: the ladders the RESET FLOOR applies to (the others reset to their start at once)."""

type Scope = Venue | LadderScope
type Key = tuple[Scope, Ladder]


class StopScope(StrEnum):
    """What a stop resets (G17). VENUE: v's three ladders (v's daily or drawdown latch, or a
    core stop with Trip.scope VENUE(v)); FAST: the fast ladder (the fast latch); EVERYWHERE:
    every ladder on every venue (the total latch, SBOX_UNSTABLE, a core stop with scope AGGREGATE
    or GLOBAL, and any human-only stop)."""

    VENUE = "VENUE"
    FAST = "FAST"
    EVERYWHERE = "EVERYWHERE"


@dataclass(frozen=True, slots=True, kw_only=True)
class LadderSpec:
    """One ladder: its steps from the start up, and the reset floor's step width (or None)."""

    ladder: Ladder
    steps: tuple[Decimal, ...]
    floor_width: Decimal | None

    def __post_init__(self) -> None:
        values = [unit_share(step, "ladder step") for step in self.steps]
        if not values or values != sorted(set(values)):
            raise GuardInputError("a ladder's steps rise strictly")
        if (self.floor_width is None) == (self.ladder in FLOOR_LADDERS):
            raise GuardInputError("only the daily and drawdown ladders carry a floor width")


@dataclass(frozen=True, slots=True, kw_only=True)
class LadderSpecs:
    """The four ladders and the climb pace (data/ladders.json)."""

    ladders: Mapping[Ladder, LadderSpec]
    pace_ns: int

    def __post_init__(self) -> None:
        if set(self.ladders) != set(Ladder):
            raise GuardInputError("the ladder table holds exactly the four ladders")
        whole(self.pace_ns, "pace_ns", 1)


def _strict_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise GuardInputError("a key occurs twice")
    return result


def _decimal_text(value: object, name: str) -> Decimal:
    if not isinstance(value, str):
        raise GuardInputError(f"{name} is a decimal string")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise GuardInputError(f"{name} is not a decimal") from None
    nonnegative(number, name)
    return number


def strict_json(document: bytes) -> dict[str, object]:
    """A JSON object read strictly: UTF-8, no duplicate key, no float, no NaN."""
    try:
        loaded = json.loads(
            document.decode("utf-8"),
            object_pairs_hook=_strict_object,
            parse_float=_refuse,
            parse_constant=_refuse,
        )
    except (UnicodeDecodeError, ValueError) as exc:
        raise GuardInputError(f"not strict JSON: {type(exc).__name__}") from None
    if not isinstance(loaded, dict):
        raise GuardInputError("the document is a JSON object")
    return loaded


def _refuse(text: str) -> object:
    raise GuardInputError(f"a JSON number {text[:16]!r} is refused: decimals are strings")


def parse_ladders(document: bytes) -> LadderSpecs:
    """data/ladders.json: {"format": 1, "pace_s": int, "ladders": {name: {"steps": [decimal
    strings], "floor_width": decimal string or null}}}; any other shape is refused."""
    loaded = strict_json(document)
    if set(loaded) != {"format", "document", "pace_s", "ladders"}:
        raise GuardInputError("ladders.json holds format, document, pace_s and ladders")
    if loaded["format"] != LADDERS_FORMAT:
        raise GuardInputError("unknown ladders.json format")
    table = loaded["ladders"]
    if not isinstance(table, dict):
        raise GuardInputError("ladders is an object")
    specs: dict[Ladder, LadderSpec] = {}
    for name, body in table.items():
        if not isinstance(body, dict) or set(body) != {"steps", "floor_width"}:
            raise GuardInputError(f"ladder {name!r} holds steps and floor_width")
        steps = body["steps"]
        if not isinstance(steps, list):
            raise GuardInputError(f"ladder {name!r} steps is a list")
        width = body["floor_width"]
        specs[Ladder(name)] = LadderSpec(
            ladder=Ladder(name),
            steps=tuple(_decimal_text(step, f"{name} step") for step in steps),
            floor_width=None if width is None else _decimal_text(width, f"{name} width"),
        )
    return LadderSpecs(
        ladders=MappingProxyType(specs),
        pace_ns=whole(loaded["pace_s"], "pace_s", 1) * NS_PER_SECOND,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueLoss:
    """A venue's losses at its fresh read, as fractions: the day loss max(0, E^day - E) / E^day
    and the drawdown 1 - E / (HWM_g x U_g)."""

    day_loss: Decimal
    drawdown: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class LadderEntry:
    """One (scope, ladder): the index in force, the pace anchor, RESET_PENDING, the index in force
    just before the last reset, and a reset that waits for the venue's first fresh read."""

    index: int
    last_up_ns: int | None
    pending: bool
    before_reset: int | None
    deferred: bool


_START: Final = LadderEntry(
    index=0, last_up_ns=None, pending=False, before_reset=None, deferred=False
)


def _started(entry: LadderEntry, now_ns: int) -> LadderEntry:
    """A ladder reset to its start at once (risk per trade, fast): the 7-day pace starts now."""
    return LadderEntry(
        index=0, last_up_ns=now_ns, pending=False, before_reset=entry.index, deferred=False
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class LadderState:
    """Every ladder of every connected venue, plus the global fast ladder (immutable)."""

    specs: LadderSpecs
    entries: Mapping[Key, LadderEntry]

    @classmethod
    def start(cls, specs: LadderSpecs, venues: tuple[Venue, ...]) -> "LadderState":
        """Every ladder at its start (a newly activated venue starts at the start)."""
        entries: dict[Key, LadderEntry] = {(LadderScope.GLOBAL, Ladder.FAST): _START}
        for venue in venues:
            entries.update({(venue, ladder): _START for ladder in VENUE_LADDERS})
        return cls(specs=specs, entries=MappingProxyType(entries))

    def _entry(self, scope: Scope, ladder: Ladder) -> LadderEntry:
        if (ladder is Ladder.FAST) != (scope is LadderScope.GLOBAL):
            raise GuardInputError("the fast ladder is GLOBAL and every other ladder per venue")
        entry = self.entries.get((scope, ladder))
        if entry is None:
            raise GuardInputError(f"no ladder {ladder} for {scope}")
        return entry

    def _with(self, changes: Mapping[Key, LadderEntry]) -> "LadderState":
        return replace(self, entries=MappingProxyType({**self.entries, **changes}))

    def step(self, scope: Scope, ladder: Ladder) -> Decimal:
        """The step in force (the reset floor k while RESET_PENDING)."""
        return self.specs.ladders[ladder].steps[self._entry(scope, ladder).index]

    def is_pending(self, scope: Scope, ladder: Ladder) -> bool:
        """True while the ladder is RESET_PENDING."""
        return self._entry(scope, ladder).pending

    def activate(self, venue: Venue) -> "LadderState":
        """A newly activated venue: its three ladders at the start."""
        return self._with({(venue, ladder): _START for ladder in VENUE_LADDERS})

    def up(
        self, scope: Scope, ladder: Ladder, clock: CorrectedClock
    ) -> tuple["LadderState", GuardCode | None]:
        """step.request: one step up, or CLIMB_STEP (pace, RESET_PENDING, top, clock)."""
        entry = self._entry(scope, ladder)
        now = clock.now_ns
        top = len(self.specs.ladders[ladder].steps) - 1
        refused = (
            not clock.trusted(entry.last_up_ns)
            or entry.pending
            or entry.deferred
            or entry.index >= top
            or (entry.last_up_ns is not None and now - entry.last_up_ns < self.specs.pace_ns)
        )
        if refused:
            return self, GuardCode.CLIMB_STEP
        raised = replace(entry, index=entry.index + 1, last_up_ns=now)
        return self._with({(scope, ladder): raised}), None

    def down(self, scope: Scope, ladder: Ladder) -> "LadderState":
        """step.lower: one step down at once (never below the start)."""
        entry = self._entry(scope, ladder)
        if entry.index == 0:
            return self
        lowered = replace(entry, index=entry.index - 1, pending=entry.pending and entry.index > 1)
        return self._with({(scope, ladder): lowered})

    def reset(
        self,
        scope: StopScope,
        venue: Venue | None,
        losses: Mapping[Venue, VenueLoss | None],
        now_ns: int,
    ) -> "LadderState":
        """Apply a stop's ladder reset. ``losses`` holds each venue's losses at its fresh read, or
        None for a stale or UNRESTORED venue (its floor part then waits for its first fresh
        read). A reset on one venue never changes another venue's steps."""
        if scope is StopScope.VENUE and venue is None:
            raise GuardInputError("a VENUE stop names its venue")
        changes: dict[Key, LadderEntry] = {}
        if scope is not StopScope.VENUE:
            fast = (LadderScope.GLOBAL, Ladder.FAST)
            changes[fast] = _started(self._entry(*fast), now_ns)
        venues: list[Venue] = []
        if scope is StopScope.VENUE and venue is not None:
            venues = [venue]
        elif scope is StopScope.EVERYWHERE:
            venues = sorted({key[0] for key in self.entries if isinstance(key[0], Venue)})
        for each in venues:
            per_trade = (each, Ladder.RISK_PER_TRADE)
            changes[per_trade] = _started(self._entry(*per_trade), now_ns)
            for ladder in FLOOR_LADDERS:
                entry = self._entry(each, ladder)
                changes[(each, ladder)] = replace(entry, before_reset=entry.index, deferred=True)
        state = self._with(changes)
        for each in venues:
            loss = losses.get(each)
            if loss is not None:
                state = state.fresh_read(each, loss, now_ns)
        return state

    def _floor(self, ladder: Ladder, loss: Decimal, ceiling: int) -> int:
        """k: the lowest step with k - loss >= one step width; at least the start and never above
        the step in force before the reset (index ``ceiling``)."""
        spec = self.specs.ladders[ladder]
        width = Fraction(spec.floor_width or 0)
        lost = Fraction(loss)
        for index, step in enumerate(spec.steps[: ceiling + 1]):
            if Fraction(step) - lost >= width:
                return index
        return ceiling

    def fresh_read(self, venue: Venue, loss: VenueLoss, now_ns: int) -> "LadderState":
        """At v's fresh read: a deferred reset takes effect; a RESET_PENDING k is recomputed and may
        only fall; reaching the start ends RESET_PENDING and starts the 7-day pace."""
        changes: dict[Key, LadderEntry] = {}
        for ladder, lost in ((Ladder.DAILY_LOSS, loss.day_loss), (Ladder.DRAWDOWN, loss.drawdown)):
            entry = self._entry(venue, ladder)
            if not (entry.deferred or entry.pending):
                continue
            ceiling = entry.index if entry.pending else (entry.before_reset or 0)
            k = min(ceiling, self._floor(ladder, lost, ceiling))
            at_start = k == 0
            changes[(venue, ladder)] = replace(
                entry,
                index=k,
                pending=not at_start,
                deferred=False,
                last_up_ns=now_ns if at_start else entry.last_up_ns,
            )
        return self._with(changes)

    def midnight(self, now_ns: int) -> "LadderState":
        """00:00 UTC brings every RESET_PENDING daily ladder to its start."""
        changes = {
            key: replace(entry, index=0, pending=False, last_up_ns=now_ns)
            for key, entry in self.entries.items()
            if key[1] is Ladder.DAILY_LOSS and entry.pending
        }
        return self._with(changes)

    def b3_steps(self, venue: Venue, *, pre_reset_open: bool) -> tuple[Decimal, Decimal]:
        """(daily, drawdown) B3 judges with: the higher of the steps in force and those in force
        just before v's last reset, while any position open at that reset is still open."""
        result: list[Decimal] = []
        for ladder in FLOOR_LADDERS:
            entry = self._entry(venue, ladder)
            index = entry.index
            if pre_reset_open and entry.before_reset is not None:
                index = max(index, entry.before_reset)
            result.append(self.specs.ladders[ladder].steps[index])
        return result[0], result[1]
