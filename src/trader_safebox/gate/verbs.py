"""The generic sbox.sock verbs of task SI5: write.status, gate.read, gate.replace_stop, halt,
venue.stop and status (tls.portal_leaf is gate/portal.py).

Owner document: .cache/si-design/PLAN.md 4.4 (the sbox.sock table; admission rule 3; PLAT-13;
    ATK-02, ATK-05; PC2-22), 4.5 (G14 (6), G18 lanes, the fail-closed table) and task SI5.

Each handler gets the admitted lease (its matrix role is the kernel's, or PA-2's bound peer id;
never a field of the body) and the decoded payload object, and returns the answer payload, or
None: the connection then closes with no answer (a payload outside the verb's closed schema).
Every payload is a closed schema: exactly the named keys, of the named types.

- write.status {client_id, tx2_boot_id}: NEVER_SENT, SENT {status, body} or UNKNOWN from the
  journal's PLACEMENT rows (an AMEND or CANCEL row under the same client id never replaces the
  placement's answer); NEVER_SENT only when tx2_boot_id is the current kernel boot id.
- gate.read {request_id, venue, segment, read_id | path, params}: sbox builds the request itself
  (``venues.build_read``: GET with the params in the query; only an exact READ row keeps its own
  method). A read_id naming a WRITE row (or any other allow-list refusal) is REFUSED
  GUARD.ALLOWLIST with zero bytes, recorded SUSPECT and GUARD_DISAGREE (an e-mail); so is a
  parameter the venue's SI4 signer adds to the query itself (Binance timestamp, recvWindow and
  signature, compared case-folded), before anything is built or signed (H3). Costed and capped by
  G18's CORE lane, checked and held as one ``WeightBook.reserve`` until the read leaves (racing
  reads cannot both pass the last share); at most 4 reads in flight per peer; the answer is a
  GateOutcome.
- gate.replace_stop {request_id, venue, cancel_client_id, new_stop}: new_stop is a gate.write
  request (its envelope inside). The ``MoveGuard`` decides the whole move once (G14 (6): until
  SI6 the stub refuses every move it cannot prove, GUARD.LIVE_OFF), behind ``LatchMoveGuard``:
  a move it does not decide RISK_REDUCING is refused GUARD.HALT, GUARD.VENUE_STOPPED or
  GUARD.LATCHED like any risk increase (stops.py ``latched``); then sbox places new_stop
  FIRST and cancels the old stop only after the placement is acknowledged (Kraken: sendStatus
  placed in sbox's own signed answer, else REPLACE_UNVERIFIED and nothing is cancelled). Both
  steps cost the BACKSTOP lane of G18 and run under the ONE per-position protection lock that
  B1 and B4 also take (QR2-08; a move that finds it held is refused GUARD.RATE, race). When
  the venue answers place-first with its pinned two-stops refusal (the U8 code, pinned as data
  by SI6's ``ReplaceBridge``), Binance runs the zero-gap BRIDGE and other venues cancel first
  (Kraken's branch stays OFF, RS-KR); either places new_stop once more under its own client id,
  the one re-placement gate.write's used-once rule (H1-D1) admits: the gate itself reads the
  answer with the same pinned data (sbx composes the shell as its ``TwoStopsRefusal``), only
  while the journal's last row of the id is that refusal, and once. Any other refused
  placement answers NOT_MOVED and both stops stay. SI6's B1 hears how every move ended before
  the lock is released.
- halt and venue.stop: portal, deploy and root directly; core only when it forwards one of his
  presses (payload {"source_verb"}: live.stop or emergency.stop for halt, venue.stop for
  venue.stop). Recorded with the actor, the source peer and the source verb (stops.py).
- status: the status word, HALT and release_suspect (trader-release polls it every 5 s).
"""

import json
import re
import threading
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final, Protocol, cast

from trader_safebox import venues, wire
from trader_safebox.codes import GuardCode
from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.gate.clock import CLOCK_HOLD_MS, ClockError, ClockVerdict, ExchangeClocks
from trader_safebox.gate.journal import BOOT_ID, Journal, JournalError, WriteKey
from trader_safebox.gate.server import (
    PLACEMENT_ROWS,
    RESPONSE_BODY_CAP_BYTES,
    Delivered,
    Events,
    GateWrite,
    Undelivered,
    fault,
    not_ready,
    refused,
)
from trader_safebox.gate.stops import (
    ALL_VENUES,
    FORWARDED_HALT,
    FORWARDED_VENUE_STOP,
    Stops,
    UnstableLatch,
    latched,
)
from trader_safebox.gate.weight import WeightBook, WeightEvent, WeightReservation
from trader_safebox.guard.backstops import MAX_GAP_NS, ProtectionLocks, replace_holder
from trader_safebox.guard.rules import Lane
from trader_safebox.vault.clock import Clock, SystemClock
from trader_safebox.venues.common import AllowlistDataError, AllowlistRefusedError, Kind
from trader_safebox.wire import FaultPhase, GateEffect, GateOutcomeKind, NotReadyReason, Venue

VerbHandler = Callable[[AcceptedConnection, Mapping[str, object]], Mapping[str, object] | None]

READS_IN_FLIGHT: Final = 4
"""ATK-02, ATK-05: at most 4 gate.read frames in flight per peer."""
READ_BUSY_RETRY_MS: Final = 100
_STATUS_SYMBOL_MAX: Final = 64  # Existing exchange-symbol contract (GL 0.5).
MAX_PARAMS: Final = 32
SIGNER_PARAMS: Final[Mapping[Venue, frozenset[str]]] = MappingProxyType(
    {Venue.BINANCE: frozenset({"timestamp", "recvwindow", "signature"})}
)
"""The query names a venue's SI4 signer adds itself (sign/binance.py; Bybit, OKX and Kraken sign
in headers), case-folded: a gate.read carrying one is refused before it is built (H3)."""
_REQUEST_ID: Final = re.compile(r"[A-Za-z0-9_.:-]{1,64}", re.ASCII)
_RELEASE_ID: Final = re.compile(r"[A-Za-z0-9_.:-]{1,64}", re.ASCII)
_NS_PER_MS: Final = 1_000_000
_OK_LOW: Final = 200
_OK_HIGH: Final = 300
CANCEL_FOR: Final = {
    "BN-UM-ALGO-NEW": ("BN-UM-ALGO-CANCEL", "symbol", "clientAlgoId"),
    "BN-CM-ALGO-NEW": ("BN-CM-ALGO-CANCEL", "symbol", "clientAlgoId"),
    "BN-UM-ORDER-NEW": ("BN-UM-ORDER-CANCEL", "symbol", "origClientOrderId"),
    "BN-CM-ORDER-NEW": ("BN-CM-ORDER-CANCEL", "symbol", "origClientOrderId"),
    "BY-ORDER-CREATE": ("BY-ORDER-CANCEL", "symbol", "orderLinkId"),
    "OK-ALGO": ("OK-CANCEL-ALGOS", "instId", "algoClOrdId"),
    "OK-ORDER": ("OK-CANCEL", "instId", "clOrdId"),
    "KR-W1": ("KR-W3", "", "cliOrdId"),
}
"""The cancel row of a stop placed by each placement row, with its symbol and client-id
parameter names (Kraken's cancelorder carries no symbol: the journal key supplies it)."""


def _exact(payload: Mapping[str, object], required: frozenset[str]) -> bool:
    return set(payload) == required


def _str_map(value: object) -> dict[str, str] | None:
    if not isinstance(value, dict) or len(value) > MAX_PARAMS:
        return None
    items = cast("dict[object, object]", value)
    if any(type(key) is not str or type(item) is not str for key, item in items.items()):
        return None
    return cast("dict[str, str]", items)


def _signer_param(venue: Venue, params: Mapping[str, str]) -> bool:
    """True when ``params`` name a parameter the venue's signer adds itself (any case)."""
    reserved = SIGNER_PARAMS.get(venue, frozenset())
    return any(name.casefold() in reserved for name in params)


def _venue(value: object) -> Venue | None:
    if type(value) is not str:
        return None
    try:
        return Venue(value)
    except ValueError:
        return None


def outcome_payload(outcome: wire.GateOutcome) -> dict[str, object]:
    """A GateOutcome as the plain answer object (the same canonical form as a gate.write reply)."""
    return cast("dict[str, object]", json.loads(wire.encode(outcome)))


def _sent_2xx(outcome: wire.GateOutcome) -> bool:
    return (
        outcome.outcome is GateOutcomeKind.SENT
        and outcome.sent is not None
        and _OK_LOW <= outcome.sent.status < _OK_HIGH
    )


# ---------------------------------------------------------------------------------------------
# write.status
# ---------------------------------------------------------------------------------------------


class WriteStatus:
    """write.status {client_id, tx2_boot_id} from the journal's placement rows (PLAT-13)."""

    def __init__(self, journal: Journal) -> None:
        self._journal = journal

    def __call__(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        del lease
        client_id, boot = payload.get("client_id"), payload.get("tx2_boot_id")
        legacy = _exact(payload, frozenset({"client_id", "tx2_boot_id"}))
        scoped = _exact(
            payload, frozenset({"client_id", "tx2_boot_id", "venue", "segment", "symbol"})
        )
        if (
            not (legacy or scoped)
            or type(client_id) is not str
            or venues.OWN_CLIENT_ID_RE.fullmatch(client_id) is None
            or type(boot) is not str
            or BOOT_ID.fullmatch(boot) is None
        ):
            return None
        key = None
        if scoped:
            venue = _venue(payload.get("venue"))
            segment, symbol = payload.get("segment"), payload.get("symbol")
            if (
                venue is None
                or type(segment) is not str
                or segment not in venues.table(venue).segments
                or type(symbol) is not str
                or not 0 < len(symbol) <= _STATUS_SYMBOL_MAX
                or symbol != symbol.upper()
                or any(not char.isprintable() or char.isspace() for char in symbol)
            ):
                return None
            key = WriteKey(venue.value, segment, symbol, client_id)
        try:
            answer = (
                self._journal.status(client_id, boot)
                if key is None
                else self._journal.status_scoped(key, boot)
            )
        except JournalError:
            answer = None
        response: dict[str, object] = {
            "body": None if answer is None else answer.body,
            "client_id": client_id,
            "kind": "UNKNOWN" if answer is None else answer.kind.value,
            "status": None if answer is None else answer.status,
        }
        if key is not None:
            response.update(venue=key.venue, segment=key.segment, symbol=key.symbol)
        return response


# ---------------------------------------------------------------------------------------------
# gate.read
# ---------------------------------------------------------------------------------------------


class Reader(Protocol):
    """What gate.read needs of the read pool (senders.SignedReader)."""

    def ready(self, venue: Venue) -> bool: ...

    def read(
        self, venue: Venue, request: venues.CanonicalRequest, *, sign_basis_ms: int
    ) -> Delivered | Undelivered: ...


class CustodySource(Protocol):
    """Nonsecret observations from the existing native key owner only."""

    def custody_inventory(self) -> Mapping[str, str]: ...


class GateRead:
    """gate.read: GET only (exact READ rows excepted), costed and capped by G18's CORE lane."""

    def __init__(
        self,
        *,
        clocks: ExchangeClocks,
        weights: WeightBook,
        reader: Reader,
        events: Events,
        clock: Clock,
        in_flight: int = READS_IN_FLIGHT,
        custody: CustodySource | None = None,
    ) -> None:
        self._clocks = clocks
        self._weights = weights
        self._reader = reader
        self._events = events
        self._clock = clock
        self._custody = custody
        self._cap = in_flight
        self._lock = threading.Lock()
        self._busy: dict[str, int] = {}

    def _now_ms(self) -> int:
        return self._clock.monotonic_ns() // _NS_PER_MS

    def _record(self, venue: Venue, found: tuple[WeightEvent, ...]) -> None:
        for event in found:
            self._events.record(event.value, {"venue": venue.value})

    def __call__(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        request_id, segment = payload.get("request_id"), payload.get("segment")
        venue = _venue(payload.get("venue"))
        params = _str_map(payload.get("params"))
        target_key = "read_id" if "read_id" in payload else "path"
        target = payload.get(target_key)
        if (
            not _exact(payload, frozenset({"request_id", "venue", "segment", target_key, "params"}))
            or type(request_id) is not str
            or _REQUEST_ID.fullmatch(request_id) is None
            or venue is None
            or type(segment) is not str
            or type(target) is not str
            or params is None
            or (target_key == "path") != target.startswith("/")
        ):
            return None
        role = lease.role
        with self._lock:
            if self._busy.get(role, 0) >= self._cap:
                return outcome_payload(refused(request_id, GuardCode.RATE, READ_BUSY_RETRY_MS))
            self._busy[role] = self._busy.get(role, 0) + 1
        try:
            if target == "CORE-CUSTODY-V1":
                if (
                    target_key != "read_id"
                    or role != "core"
                    or venue is not Venue.BINANCE
                    or segment != "USD_M"
                    or params
                ):
                    return None
                return self._custody_payload(request_id)
            return outcome_payload(self._read(request_id, venue, segment, target, params, role))
        finally:
            with self._lock:
                self._busy[role] -= 1

    def _custody_payload(self, request_id: str) -> Mapping[str, object]:
        """A local metadata answer, never an exchange SENT or a signing result."""
        states = {venue.value: "UNKNOWN" for venue in Venue}
        observed: Mapping[str, str] | None = None
        if self._custody is not None:
            try:
                observed = self._custody.custody_inventory()
            except Exception:  # noqa: BLE001 -- Unavailable native metadata cannot prove absence; no private detail crosses.
                observed = None
        if (
            isinstance(observed, Mapping)
            and set(observed) == set(states)
            and all(
                type(state) is str and state in {"CONFIGURED", "ABSENT", "UNKNOWN"}
                for state in observed.values()
            )
        ):
            states.update(observed)
        return {
            "kind": "custody.inventory",
            "version": 1,
            "request_id": request_id,
            "venues": [{"venue": venue.value, "state": states[venue.value]} for venue in Venue],
        }

    def _read(
        self,
        request_id: str,
        venue: Venue,
        segment: str,
        target: str,
        params: Mapping[str, str],
        role: str,
    ) -> wire.GateOutcome:
        canonical: venues.CanonicalRequest | None = None
        if not _signer_param(venue, params):
            try:
                canonical = venues.build_read(venue, segment, target, params)
            except (AllowlistRefusedError, AllowlistDataError):
                canonical = None
        if canonical is None or canonical.kind is not Kind.READ:
            # Categorical: a release that asks to read through a WRITE row, or that presets what
            # only the signer may write, is suspect.
            fields: dict[str, str | int] = {"verb": "gate.read", "venue": venue.value, "peer": role}
            self._events.record("SUSPECT", fields)
            self._events.record("GUARD_DISAGREE", {**fields, "code": GuardCode.ALLOWLIST.value})
            return refused(request_id, GuardCode.ALLOWLIST)
        weighed = self._weights.reserve(
            venue, Lane.CORE, canonical.weight, now_ms=self._now_ms(), open_entry_cancel=False
        )
        if not isinstance(weighed, WeightReservation):
            code, retry = weighed
            return refused(request_id, code, retry)
        try:
            return self._held_read(request_id, venue, canonical, weighed)
        finally:
            self._weights.release(weighed)  # a no-op once the read left (committed)

    def _held_read(  # noqa: PLR0911 - one answer per step of the order
        self,
        request_id: str,
        venue: Venue,
        canonical: venues.CanonicalRequest,
        weighed: WeightReservation,
    ) -> wire.GateOutcome:
        """The admitted read: its G18 weight is held until it leaves or is released."""
        if not self._reader.ready(venue):
            return not_ready(request_id, NotReadyReason.KEY_MISSING)
        verdict = self._clocks.verdict(venue, GateEffect.RISK_REDUCING)
        if verdict is ClockVerdict.NOT_READY or (
            verdict is ClockVerdict.HOLD and not self._clocks.wait_known(venue, CLOCK_HOLD_MS)
        ):
            return not_ready(request_id, NotReadyReason.CLOCK)
        try:
            basis = self._clocks.sign_basis_ms(venue)
        except ClockError:
            return not_ready(request_id, NotReadyReason.CLOCK)
        self._record(venue, self._weights.commit(weighed, now_ms=self._now_ms()))
        result = self._reader.read(venue, canonical, sign_basis_ms=basis)
        if isinstance(result, Undelivered):
            return fault(request_id, result.phase)
        self._record(
            venue,
            self._weights.note_response(
                venue, status=result.status, headers=result.headers, now_ms=self._now_ms()
            ),
        )
        try:
            body = result.body.decode("utf-8")
        except UnicodeDecodeError:
            return fault(request_id, FaultPhase.READ)
        if len(result.body) > RESPONSE_BODY_CAP_BYTES:
            return fault(request_id, FaultPhase.READ)
        return wire.GateOutcome(
            request_id=request_id,
            outcome=GateOutcomeKind.SENT,
            sent=wire.SentAnswer(status=result.status, rate_headers={}, body=body, sign_ts=basis),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )


# ---------------------------------------------------------------------------------------------
# gate.replace_stop
# ---------------------------------------------------------------------------------------------


class MoveDecider(Protocol):
    """G14 (6) for a whole move, decided once (SI6's GuardRuntime, or SI5's stub)."""

    def decide_move(
        self, new_stop: wire.WriteRequest, cancel_client_id: str
    ) -> tuple[GateEffect, GuardCode | None]: ...


class MoveGuard:
    """G14 (6) for a whole move; SI6 supplies the real one (VALID_STOP, whole cover, S*_pos)."""

    def decide_move(
        self, new_stop: wire.WriteRequest, cancel_client_id: str
    ) -> tuple[GateEffect, GuardCode | None]:
        """SI5's stub: no move can be proven to keep whole cover at S*_pos without SI6's view."""
        del new_stop, cancel_client_id
        return GateEffect.RISK_INCREASING, GuardCode.LIVE_OFF


class LatchMoveGuard(MoveGuard):
    """The move guard with HALT, the venue switch and SBOX_UNSTABLE in front (4.4, 4.5).

    The steps of a move skip the gate's LatchGuard (the guard decided the whole move once), so
    the latches apply here, to the venue of new_stop; a RISK_REDUCING move passes untouched."""

    def __init__(self, inner: MoveDecider, stops: Stops, unstable: UnstableLatch) -> None:
        self._inner = inner
        self._stops = stops
        self._unstable = unstable

    def decide_move(
        self, new_stop: wire.WriteRequest, cancel_client_id: str
    ) -> tuple[GateEffect, GuardCode | None]:
        effect, code = self._inner.decide_move(new_stop, cancel_client_id)
        return effect, latched(effect, code, new_stop.venue, self._stops, self._unstable)


def _kraken_placed(body: str) -> bool:
    try:
        value: object = json.loads(body)
    except ValueError:
        return False
    status = value.get("sendStatus") if isinstance(value, dict) else None
    return isinstance(status, dict) and status.get("status") == "placed"


class ReplaceObserver(Protocol):
    """SI6's B1 hears how each replace ended, before the position's lock is released (QR2-08)."""

    def replace_finished(
        self,
        venue: Venue,
        symbol: str,
        cancel_client_id: str,
        new_stop: wire.WriteRequest,
        placed: wire.GateOutcome | None,
    ) -> None: ...


class ReplaceBridge(Protocol):
    """SI6's side of G14 (6) when the venue refuses two stops at once (QR2-08, U8): the zero-gap
    bridge (Binance) or cancel-first (other venues, or when U8 shows a quantity stop cannot
    coexist with a closePosition stop either). Its orders are sbox's own (role gps or gfl),
    journaled first and costed on the BACKSTOP lane."""

    def two_stops_refused(self, venue: Venue, placed: wire.GateOutcome) -> bool: ...

    def quantity_coexists(self, venue: Venue) -> bool: ...

    def bridge_place(self, new_stop: wire.WriteRequest) -> str | None: ...

    def bridge_cancel(self, venue: Venue, symbol: str, client_id: str) -> bool: ...

    def adopt(self, venue: Venue, symbol: str) -> bool: ...

    def close_whole(self, venue: Venue, symbol: str) -> bool: ...


class ReplaceStop:
    """gate.replace_stop: place new_stop first, then cancel the old stop (G14 (6)), under the ONE
    per-position protection lock that B1 and B4 also take (guard/backstops.ProtectionLocks)."""

    def __init__(
        self,
        pipeline: GateWrite,
        guard: MoveDecider,
        *,
        locks: ProtectionLocks | None = None,
        observer: ReplaceObserver | None = None,
        now_ns: Callable[[], int] | None = None,
        bridge: ReplaceBridge | None = None,
    ) -> None:
        """``now_ns`` is the protection lock's time base, the one B1 and B4 use (the guard
        shell's); without a shell, sbox's monotonic clock."""
        self._pipeline = pipeline
        self._guard = guard
        self._locks = locks if locks is not None else ProtectionLocks()
        self._observer = observer
        self._bridge = bridge
        self._now_ns = now_ns or SystemClock().monotonic_ns

    def __call__(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        request_id, cancel_id = payload.get("request_id"), payload.get("cancel_client_id")
        venue = _venue(payload.get("venue"))
        if (
            not _exact(payload, frozenset({"request_id", "venue", "cancel_client_id", "new_stop"}))
            or type(request_id) is not str
            or _REQUEST_ID.fullmatch(request_id) is None
            or venue is None
            or type(cancel_id) is not str
            or venues.OWN_CLIENT_ID_RE.fullmatch(cancel_id) is None
        ):
            return None
        try:
            new_stop = wire.decode(
                wire.WriteRequest,
                json.dumps(payload["new_stop"], sort_keys=True, separators=(",", ":")).encode(),
            )
        except (wire.WireError, TypeError, ValueError):
            return None
        mapping = CANCEL_FOR.get(new_stop.endpoint_id)
        if (
            new_stop.venue is not venue
            or new_stop.request_id != request_id
            or new_stop.endpoint_id not in PLACEMENT_ROWS
            or mapping is None
            or cancel_id == new_stop.client_id
        ):
            return None
        row, symbol_name, id_name = mapping
        symbol = new_stop.params.get(symbol_name, "") if symbol_name else ""
        cancel_params = {id_name: cancel_id}
        if symbol_name:
            cancel_params[symbol_name] = symbol
        if venue is Venue.BYBIT and "category" in new_stop.params:
            cancel_params["category"] = new_stop.params["category"]
        cancel = wire.WriteRequest(
            request_id=request_id,
            venue=venue,
            segment=new_stop.segment,
            endpoint_id=row,
            params=cancel_params,
            client_id=cancel_id,
            intent_id=new_stop.intent_id,
            envelope=None,
        )
        key = (venue, symbol or cancel_id)
        holder = replace_holder(cancel_id)
        if not self._locks.acquire(key, holder, self._now_ns(), hold_ns=MAX_GAP_NS):
            # B1, B4 or another replace holds the position: a race, retried after max_gap.
            outcome = refused(request_id, GuardCode.RATE, MAX_GAP_NS // _NS_PER_MS)
            return {"cancel": None, "place": outcome_payload(outcome), "result": "REFUSED"}
        placed: wire.GateOutcome | None = None
        try:
            answer, placed = self._move(lease.role, request_id, new_stop, cancel)
            return answer
        finally:
            if self._observer is not None:
                self._observer.replace_finished(venue, key[1], cancel_id, new_stop, placed)
            self._locks.release(key, holder)

    def _move(
        self,
        role: str,
        request_id: str,
        new_stop: wire.WriteRequest,
        cancel: wire.WriteRequest,
    ) -> tuple[Mapping[str, object], wire.GateOutcome | None]:
        effect, code = self._guard.decide_move(new_stop, cancel.client_id)
        if code is not None:
            outcome = refused(request_id, code)
            return {"cancel": None, "place": outcome_payload(outcome), "result": "REFUSED"}, None
        placed = self._pipeline.handle_move(new_stop, role=role, effect=effect)
        if not _sent_2xx(placed):
            bridge = self._bridge
            if bridge is not None and bridge.two_stops_refused(new_stop.venue, placed):
                if new_stop.venue is Venue.BINANCE and bridge.quantity_coexists(new_stop.venue):
                    return self._bridged(bridge, role, new_stop, cancel, effect, placed)
                if new_stop.venue is not Venue.KRAKEN:  # RS-KR: Kraken's branch stays OFF
                    return self._cancel_first(bridge, role, new_stop, cancel, effect, placed)
            answer = {"cancel": None, "place": outcome_payload(placed), "result": "NOT_MOVED"}
            return answer, placed
        sent = placed.sent
        if new_stop.venue is Venue.KRAKEN and (sent is None or not _kraken_placed(sent.body)):
            # RS-KR: the placement is not verified; nothing is cancelled (both stops stay).
            unverified = {
                "cancel": None,
                "place": outcome_payload(placed),
                "result": "REPLACE_UNVERIFIED",
            }
            return unverified, placed
        cancelled = self._pipeline.handle_move(cancel, role=role, effect=effect)
        moved = {
            "cancel": outcome_payload(cancelled),
            "place": outcome_payload(placed),
            "result": "MOVED" if _sent_2xx(cancelled) else "CANCEL_FAILED",
        }
        return moved, placed

    def _bridged(
        self,
        bridge: ReplaceBridge,
        role: str,
        new_stop: wire.WriteRequest,
        cancel: wire.WriteRequest,
        effect: GateEffect,
        refused_place: wire.GateOutcome,
    ) -> tuple[Mapping[str, object], wire.GateOutcome | None]:
        """The Binance zero-gap BRIDGE: (i) a reduceOnly quantity stop at new_stop's trigger
        (gps), (ii) cancel the old closePosition stop, (iii) place new_stop, (iv) cancel the
        bridge. Every step keeps whole VALID_STOP cover."""
        symbol = new_stop.params.get("symbol", "")
        bridge_id = bridge.bridge_place(new_stop)
        if bridge_id is None:
            not_moved = {
                "cancel": None,
                "place": outcome_payload(refused_place),
                "result": "NOT_MOVED",
            }
            return not_moved, refused_place
        cancelled = self._pipeline.handle_move(cancel, role=role, effect=effect)
        if not _sent_2xx(cancelled):
            bridge.bridge_cancel(new_stop.venue, symbol, bridge_id)  # old stop + new trigger
            failed = {
                "cancel": outcome_payload(cancelled),
                "place": outcome_payload(refused_place),
                "result": "CANCEL_FAILED",
            }
            return failed, refused_place
        # (iii) new_stop once more, under its own id: the venue refused it above with the
        # pinned two-stops refusal (H1-D1 admits exactly this re-placement, once, while the
        # journal's last row of the id is that refusal; the gate checks the pinned data itself).
        placed = self._pipeline.handle_move(
            new_stop, role=role, effect=effect, again_after=refused_place
        )
        if not _sent_2xx(placed):
            # The bridge keeps whole cover at the new trigger; B1's check sees it.
            kept = {
                "cancel": outcome_payload(cancelled),
                "place": outcome_payload(placed),
                "result": "BRIDGED",
            }
            return kept, placed
        bridge.bridge_cancel(new_stop.venue, symbol, bridge_id)
        moved = {
            "cancel": outcome_payload(cancelled),
            "place": outcome_payload(placed),
            "result": "MOVED",
        }
        return moved, placed

    def _cancel_first(
        self,
        bridge: ReplaceBridge,
        role: str,
        new_stop: wire.WriteRequest,
        cancel: wire.WriteRequest,
        effect: GateEffect,
        refused_place: wire.GateOutcome,
    ) -> tuple[Mapping[str, object], wire.GateOutcome | None]:
        """Cancel first, then place within max_gap; a uniqueness refusal of that placement
        sends ONE read: a whole VALID_STOP cover of ours is adopted (MOVE_NOT_APPLIED, no retry);
        otherwise, and on any other error, a reduce-only close of the whole position (gfl).
        ``refused_place`` is the venue's two-stops refusal of new_stop's first placement: it is
        placed once more under its own id (H1-D1 admits exactly this re-placement, once)."""
        symbol = new_stop.params.get("symbol") or new_stop.params.get("instId") or ""
        cancelled = self._pipeline.handle_move(cancel, role=role, effect=effect)
        if not _sent_2xx(cancelled):
            not_moved = {"cancel": outcome_payload(cancelled), "place": None, "result": "NOT_MOVED"}
            return not_moved, None
        placed = self._pipeline.handle_move(
            new_stop, role=role, effect=effect, again_after=refused_place
        )
        if _sent_2xx(placed):
            moved = {
                "cancel": outcome_payload(cancelled),
                "place": outcome_payload(placed),
                "result": "MOVED",
            }
            return moved, placed
        if bridge.two_stops_refused(new_stop.venue, placed) and bridge.adopt(
            new_stop.venue, symbol
        ):
            adopted = {
                "cancel": outcome_payload(cancelled),
                "place": outcome_payload(placed),
                "result": "MOVE_NOT_APPLIED",
            }
            return adopted, placed
        bridge.close_whole(new_stop.venue, symbol)
        closed = {
            "cancel": outcome_payload(cancelled),
            "place": outcome_payload(placed),
            "result": "CLOSED",
        }
        return closed, placed


# ---------------------------------------------------------------------------------------------
# halt, venue.stop and status
# ---------------------------------------------------------------------------------------------


def _source(
    lease: AcceptedConnection, verb: str, payload: Mapping[str, object], allowed: frozenset[str]
) -> str | None:
    """The source verb: a forwarding peer (core) must name one of his presses; others none."""
    if lease.forwarding(verb):
        source = payload.get("source_verb")
        return source if type(source) is str and source in allowed else None
    return verb if "source_verb" not in payload else None


class Halt:
    def __init__(self, stops: Stops) -> None:
        self._stops = stops

    def __call__(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        forwarding = lease.forwarding("halt")
        keys = frozenset({"source_verb"}) if forwarding else frozenset()
        source = _source(lease, "halt", payload, FORWARDED_HALT)
        if not _exact(payload, keys) or source is None:
            return None
        self._stops.halt(actor="HUMAN", peer=lease.role, verb=source)
        return {"halted": True}


class VenueStop:
    def __init__(self, stops: Stops) -> None:
        self._stops = stops

    def __call__(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        forwarding = lease.forwarding("venue.stop")
        keys = frozenset({"venue", "source_verb"}) if forwarding else frozenset({"venue"})
        source = _source(lease, "venue.stop", payload, FORWARDED_VENUE_STOP)
        target = payload.get("venue")
        if (
            not _exact(payload, keys)
            or source is None
            or type(target) is not str
            or (target != ALL_VENUES and _venue(target) is None)
        ):
            return None
        self._stops.venue_stop(target, actor="HUMAN", peer=lease.role, verb=source)
        return {"switch": "STOPPED", "venue": target}


class Status:
    def __init__(
        self,
        stops: Stops,
        word: Callable[[], str],
        *,
        charter: Callable[[], Mapping[str, str]] | None = None,
        attest_store: Callable[[], Mapping[str, str]] | None = None,
    ) -> None:
        self._stops = stops
        self._word = word
        self._charter = charter
        self._attest_store = attest_store

    def __call__(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        del lease
        if payload:
            return None
        suspect = self._stops.release_suspect
        answer: dict[str, object] = {
            "halt": self._stops.halted,
            "release_suspect": None
            if suspect is None
            else {"at_ns": suspect.at_ns, "release_id": suspect.release_id, "trigger": "R3"},
            "word": self._word(),
        }
        if self._charter is not None:
            answer["charter"] = dict(self._charter())
        if self._attest_store is not None:
            answer["attest_store"] = dict(self._attest_store())
        return answer


def release_id_ok(value: object) -> bool:
    return type(value) is str and _RELEASE_ID.fullmatch(value) is not None
