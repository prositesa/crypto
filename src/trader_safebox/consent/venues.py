"""The durable venue switch of each venue (task SI7, CA-02; readme :161).

Owner document: .cache/si-design/PLAN.md task SI7 ("venue_switch as a durable per-venue record
    {state STARTED|STOPPED, reason NOT_CONNECTED|HIS_STOP|HUMAN_ONLY_TRIP|null, actor, ts}"),
    4.4 (the venue.stop row: never HALT, never voids the lva_) and 4.8 (START only on the
    safe-box page; no START is needed after a first key connect or after GO LIVE).

The record lives in the hash-chained ledger: each transition is one row (VENUE_SWITCH, or the
SI5 VENUE_STOP row of his STOP), so a restart replays exactly the switches he left and the chain
attests each one. The rules:
- the first value of every venue is STOPPED/NOT_CONNECTED;
- his STOP (any peer the matrix lets send venue.stop) sets STOPPED/HIS_STOP; never HALT;
- START (web.sock only) clears HIS_STOP and HUMAN_ONLY_TRIP on a venue with an active key; it
  never touches HALT;
- key.activate of a FIRST connect that passed the full check (sbweb only) sets STARTED with actor
  HUMAN_SAFEBOX_CONNECT, from STOPPED/NOT_CONNECTED; a renewal and an account change keep the
  record, so his STOP survives a renewal;
- GO LIVE sets STARTED only on a venue with an active key and a STOPPED/NOT_CONNECTED record; it
  never clears HIS_STOP or HUMAN_ONLY_TRIP.
"""

import threading
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_safebox.ledger import Ledger, LedgerKind, LedgerTransaction, LedgerTx
from trader_safebox.wire import Venue, VenueSwitchState

ALL_VENUES: Final = "ALL"
WEB_PEER: Final = "sbweb"
ACTOR_CONNECT: Final = "HUMAN_SAFEBOX_CONNECT"
ACTOR_GO_LIVE: Final = "HUMAN_GO_LIVE"
ACTOR_START: Final = "HUMAN_SAFEBOX_START"


class SwitchReason(StrEnum):
    NOT_CONNECTED = "NOT_CONNECTED"
    HIS_STOP = "HIS_STOP"
    HUMAN_ONLY_TRIP = "HUMAN_ONLY_TRIP"


class SwitchPeerError(ValueError):
    """A switch act from a peer that may not send it (START and key.activate: sbweb only)."""


@dataclass(frozen=True, slots=True)
class SwitchRecord:
    state: VenueSwitchState
    reason: SwitchReason | None
    actor: str
    seq: int


FIRST: Final = SwitchRecord(VenueSwitchState.STOPPED, SwitchReason.NOT_CONNECTED, "SYSTEM", 0)


def targets(target: str) -> tuple[Venue, ...]:
    """``ALL`` or one venue name (a ValueError for anything else)."""
    return tuple(Venue) if target == ALL_VENUES else (Venue(target),)


class VenueSwitches:
    """Every venue's switch record, replayed from the ledger (thread safe)."""

    def __init__(self, ledger: Ledger) -> None:
        self._lock = threading.Lock()
        self._records = dict.fromkeys(Venue, FIRST)
        for seq, kind, fields in ledger.timeline((LedgerKind.VENUE_STOP, LedgerKind.VENUE_SWITCH)):
            hit = targets(str(fields.get("venue")))
            if kind == LedgerKind.VENUE_STOP:
                record = SwitchRecord(
                    VenueSwitchState.STOPPED, SwitchReason.HIS_STOP, str(fields.get("actor")), seq
                )
            else:
                reason = str(fields.get("reason") or "")
                record = SwitchRecord(
                    VenueSwitchState(str(fields.get("state"))),
                    SwitchReason(reason) if reason else None,
                    str(fields.get("actor")),
                    seq,
                )
            for venue in hit:
                self._records[venue] = record

    def record(self, venue: Venue) -> SwitchRecord:
        with self._lock:
            return self._records[venue]

    def state(self, venue: Venue) -> VenueSwitchState:
        return self.record(venue).state

    def _set(
        self,
        tx: LedgerTx | LedgerTransaction,
        venue: Venue,
        state: VenueSwitchState,
        reason: SwitchReason | None,
        *,
        actor: str,
        verb: str,
    ) -> list[tuple[Venue, SwitchRecord]]:
        seq = tx.record(
            LedgerKind.VENUE_SWITCH,
            {
                "venue": venue.value,
                "state": state.value,
                "reason": "" if reason is None else reason.value,
                "actor": actor,
                "verb": verb,
            },
        )
        return [(venue, SwitchRecord(state, reason, actor, seq))]

    def apply(self, changes: Iterable[tuple[Venue, SwitchRecord]]) -> None:
        """The records of a committed transaction."""
        with self._lock:
            for venue, record in changes:
                self._records[venue] = record

    def stop(
        self, tx: LedgerTx, target: str, *, actor: str, peer: str, verb: str
    ) -> list[tuple[Venue, SwitchRecord]]:
        """His STOP: STOPPED/HIS_STOP on ``target`` (one SI5 VENUE_STOP row); never HALT."""
        hit = targets(target)
        seq = tx.record(
            LedgerKind.VENUE_STOP, {"venue": target, "actor": actor, "peer": peer, "verb": verb}
        )
        record = SwitchRecord(VenueSwitchState.STOPPED, SwitchReason.HIS_STOP, actor, seq)
        return [(venue, record) for venue in hit]

    def start(
        self, tx: LedgerTx, target: str, *, peer: str, active: Collection[Venue]
    ) -> list[tuple[Venue, SwitchRecord]]:
        """His START on the safe-box page: clears HIS_STOP and HUMAN_ONLY_TRIP where a key is
        active. NOT_CONNECTED stays (no key); HALT is not its business."""
        if peer != WEB_PEER:
            raise SwitchPeerError("START only through web.sock")
        changes: list[tuple[Venue, SwitchRecord]] = []
        for venue in targets(target):
            record = self.record(venue)
            if (
                record.state is VenueSwitchState.STOPPED
                and venue in active
                and record.reason
                in (
                    SwitchReason.HIS_STOP,
                    SwitchReason.HUMAN_ONLY_TRIP,
                )
            ):
                changes += self._set(
                    tx, venue, VenueSwitchState.STARTED, None, actor=ACTOR_START, verb="start"
                )
        return changes

    def key_activated(
        self, tx: LedgerTx | LedgerTransaction, venue: Venue, *, first: bool, peer: str
    ) -> list[tuple[Venue, SwitchRecord]]:
        """key.activate after the full check: a FIRST connect starts a NOT_CONNECTED venue; a
        renewal (``first`` False) keeps whatever record he left."""
        if peer != WEB_PEER:
            raise SwitchPeerError("key.activate only through web.sock")
        record = self.record(venue)
        if not first or record.reason is not SwitchReason.NOT_CONNECTED:
            return []
        return self._set(
            tx, venue, VenueSwitchState.STARTED, None, actor=ACTOR_CONNECT, verb="key.activate"
        )

    def trip(self, tx: LedgerTx, venue: Venue, *, actor: str) -> list[tuple[Venue, SwitchRecord]]:
        """A human-only stop on ``venue`` (only his START clears it)."""
        return self._set(
            tx,
            venue,
            VenueSwitchState.STOPPED,
            SwitchReason.HUMAN_ONLY_TRIP,
            actor=actor,
            verb="trip",
        )

    def go_live(self, tx: LedgerTx, active: Collection[Venue]) -> list[tuple[Venue, SwitchRecord]]:
        """GO LIVE: STARTED on each venue with an active key and a STOPPED/NOT_CONNECTED record."""
        changes: list[tuple[Venue, SwitchRecord]] = []
        for venue in Venue:
            record = self.record(venue)
            if venue in active and record.reason is SwitchReason.NOT_CONNECTED:
                changes += self._set(
                    tx, venue, VenueSwitchState.STARTED, None, actor=ACTOR_GO_LIVE, verb="golive"
                )
        return changes
