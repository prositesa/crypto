"""HALT, the venue switch, his SI freeze, trigger R3 and the SBOX_UNSTABLE latch (task SI5).

Owner document: .cache/si-design/PLAN.md 4.4 (the halt and venue.stop rows of sbox.sock, web.sock's
    protective actions, rule 6 SBOX_UNSTABLE, PC2-04, PC2-22) and 4.5 ("Risk-reducing requests ...
    are NEVER refused because of latches, authority, staleness, HALT or the canary").

- halt: immediate, risk-reducing; sbox records the actor, the source peer and the source verb
  (ledger HALT, an URGENT kind: the mailer of SI7 sends the HALT e-mail naming the source with the
  fixed line ``HALT_MAIL_LINE``). HALT clears only by his GO LIVE press on the safe-box page
  (SI7/SI8), so nothing here clears it. A HALT from core or the portal inside the watch window of
  a release that changed the halt path is also rollback trigger S1 (``halt_path_watched``).
- venue.stop {v or ALL}: venue_switch STOPPED (ledger VENUE_STOP); never HALT; never voids lva_;
  cleared by his start {v} (SI8).
- si.freeze: HUMAN_FREEZE, passed to sbgk over gk.sock (sbgk's own task); release.rollback_parent:
  trigger R3, published as release_suspect in sbox's status answer (trader-release polls it).
- ``LatchGuard`` wraps the guard: a request the guard classifies RISK_INCREASING (admitted, or
  refused only for LIVE_OFF) is refused GUARD.HALT, GUARD.VENUE_STOPPED or GUARD.LATCHED (the
  SBOX_UNSTABLE latch, all venues, until its until_ns); risk-reducing requests pass untouched and
  a categorical refusal of the guard keeps its own code. ``latched`` is that one rule; gate/verbs.py
  ``LatchMoveGuard`` applies it to the whole move of gate.replace_stop, whose steps never reach
  the guard (G14 (6)), so a move that loosens a stop is refused by the same latches.
All state is restored from the ledger at start (``Stops.load``), so a restart never forgets a
HALT or a STOPPED venue.

SI7: with ``book`` (consent/live.py ``Consent``, composed by sbx) HALT, the venue switches and
their receipts are his consent book's: HALT voids the lva_ and only his GO LIVE clears it, and
each venue's switch is the durable SI7 record (first value STOPPED/NOT_CONNECTED). Without a book
(the SI5 rehearsals) the switch defaults to STARTED as before, and HALT still clears only on a
LIVE_GO row of his.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, Protocol

from trader_safebox import venues, wire
from trader_safebox.codes import GuardCode
from trader_safebox.consent.halt import halted_from
from trader_safebox.gate.server import Guard
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.vault.clock import Clock
from trader_safebox.wire import GateEffect, Venue, VenueSwitchState

HALT_MAIL_LINE: Final = "إن لم تضغط STOP أنت، اضغط GO LIVE في صفحة الصندوق"
"""PC2-22: the fixed line of every HALT e-mail (the template constant the mailer uses)."""
ALL_VENUES: Final = "ALL"
FORWARDED_HALT: Final = frozenset({"live.stop", "emergency.stop"})
"""Core may send halt only when it forwards one of these presses of his (4.4 halt row)."""
FORWARDED_VENUE_STOP: Final = frozenset({"venue.stop"})
"""Core may send venue.stop only when it forwards his core.sock venue.stop (4.4)."""
S1_HALT_SOURCES: Final = frozenset({"core", "portal"})


class SwitchBook(Protocol):
    """SI7's consent book as Stops uses it (consent/live.py ``Consent``)."""

    @property
    def halted(self) -> bool: ...

    def switch_state(self, venue: Venue) -> VenueSwitchState: ...

    def halt(self, *, actor: str, peer: str, verb: str) -> None: ...

    def venue_stop(self, target: str, *, actor: str, peer: str, verb: str) -> None: ...


@dataclass(frozen=True, slots=True)
class ReleaseSuspect:
    release_id: str
    trigger: str
    at_ns: int


class Stops:
    """The HALT latch, the venue switches, his SI freeze and trigger R3 (thread safe)."""

    def __init__(
        self,
        ledger: Ledger,
        clock: Clock,
        *,
        halt_path_watched: Callable[[], bool] = lambda: False,
        book: SwitchBook | None = None,
    ) -> None:
        self._ledger = ledger
        self._book = book
        self._clock = clock
        self._watched = halt_path_watched
        self._lock = threading.Lock()
        self._halted = False
        self._stopped: set[Venue] = set()
        self._frozen = False
        self._suspect: ReleaseSuspect | None = None
        self.load()

    def load(self) -> None:
        """Restore every state from the ledger rows (HALT holds until a newer LIVE_GO of his)."""
        halted = halted_from(self._ledger)
        stopped: set[Venue] = set()
        for _at, fields in self._ledger.rows(LedgerKind.VENUE_STOP):
            name = fields.get("venue")
            stopped |= set(Venue) if name == ALL_VENUES else {Venue(str(name))}
        frozen = bool(self._ledger.rows(LedgerKind.HUMAN_FREEZE))
        suspects = self._ledger.rows(LedgerKind.ROLLBACK_R3)
        suspect = None
        if suspects:
            at_ns, fields = suspects[-1]
            suspect = ReleaseSuspect(str(fields.get("release_id")), "R3", at_ns)
        with self._lock:
            self._halted, self._stopped, self._frozen, self._suspect = (
                halted, stopped, frozen, suspect,
            )  # fmt: skip

    @property
    def halted(self) -> bool:
        if self._book is not None:
            return self._book.halted
        with self._lock:
            return self._halted

    @property
    def frozen(self) -> bool:
        with self._lock:
            return self._frozen

    @property
    def release_suspect(self) -> ReleaseSuspect | None:
        with self._lock:
            return self._suspect

    def switch(self, venue: Venue) -> VenueSwitchState:
        if self._book is not None:
            return self._book.switch_state(venue)
        with self._lock:
            return VenueSwitchState.STOPPED if venue in self._stopped else VenueSwitchState.STARTED

    def halt(self, *, actor: str, peer: str, verb: str) -> None:
        """HALT now; the ledger row first (it is the durable state), then the latch."""
        if self._book is not None:
            self._book.halt(actor=actor, peer=peer, verb=verb)  # its row, the void lva_, the mail
            return
        self._ledger.record(LedgerKind.HALT, {"actor": actor, "peer": peer, "verb": verb})
        with self._lock:
            self._halted = True
        if peer in S1_HALT_SOURCES and self._watched():
            self._ledger.record(LedgerKind.ROLLBACK_S1, {"trigger": "HALT_IN_WATCH"})

    def venue_stop(self, target: str, *, actor: str, peer: str, verb: str) -> None:
        if self._book is not None:
            self._book.venue_stop(target, actor=actor, peer=peer, verb=verb)
            return
        venues_hit = set(Venue) if target == ALL_VENUES else {Venue(target)}
        self._ledger.record(
            LedgerKind.VENUE_STOP, {"venue": target, "actor": actor, "peer": peer, "verb": verb}
        )
        with self._lock:
            self._stopped |= venues_hit

    def freeze(self, *, actor: str) -> None:
        self._ledger.record(LedgerKind.HUMAN_FREEZE, {"actor": actor})
        with self._lock:
            self._frozen = True

    def rollback_parent(self, release_id: str, *, actor: str) -> None:
        self._ledger.record(LedgerKind.ROLLBACK_R3, {"release_id": release_id, "actor": actor})
        with self._lock:
            self._suspect = ReleaseSuspect(release_id, "R3", self._clock.now_utc_ns())


class UnstableLatch:
    """SBOX_UNSTABLE (4.4 rule 6) as read at start: active while now < until_ns."""

    def __init__(self, until_ns: int | None, clock: Clock) -> None:
        self._until = until_ns
        self._clock = clock

    def active(self) -> bool:
        return self._until is not None and self._clock.now_utc_ns() < self._until


class LatchGuard:
    """The guard with HALT, the venue switch and SBOX_UNSTABLE in front of risk increases."""

    def __init__(self, inner: Guard, stops: Stops, unstable: UnstableLatch) -> None:
        self._inner = inner
        self._stops = stops
        self._unstable = unstable

    def decide(
        self, request: wire.WriteRequest, canonical: venues.CanonicalRequest
    ) -> tuple[GateEffect, GuardCode | None]:
        effect, code = self._inner.decide(request, canonical)
        return effect, latched(effect, code, request.venue, self._stops, self._unstable)


def latched(
    effect: GateEffect,
    code: GuardCode | None,
    venue: Venue,
    stops: Stops,
    unstable: UnstableLatch,
) -> GuardCode | None:
    """The guard's code after HALT, the venue switch and SBOX_UNSTABLE (4.4, 4.5).

    A RISK_REDUCING decision and a categorical refusal keep their code; anything else (admitted,
    or refused only for LIVE_OFF) is refused by the first latch that is set."""
    if effect is GateEffect.RISK_REDUCING or code not in (None, GuardCode.LIVE_OFF):
        return code
    if stops.halted:
        return GuardCode.HALT
    if stops.switch(venue) is VenueSwitchState.STOPPED:
        return GuardCode.VENUE_STOPPED
    if unstable.active():
        return GuardCode.LATCHED
    return code
