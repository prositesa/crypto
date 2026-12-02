"""H1-D2's G18 sibling and the H3 gate.read finding: G18 is checked and held as one decision, and
gate.read refuses a parameter the venue's signer adds itself before anything is built or signed.

Owner document: .cache/si-design/PLAN.md 4.4 (gate.write; gate.read: GET only, "Costed and capped
by G18 (CORE lane)") and 4.5 G1 and G18 (used weight = max(sbox's 60 s sliding sum of what it sent,
the last X-MBX-USED-WEIGHT-1M seen); CORE refused when used + cost > 0.5 x the pool;
CORE_REDUCE's frozen 300 a minute; the Binance bound holds "independent of the round-trip time and
of the sender's concurrency", ATK-05).

- G18 was a look at the check and a charge at the send (``WeightBook.check`` then ``charge``): two
  racing gate.write threads, or two racing gate.read frames, could both pass the last share of a
  lane. It is now one ``WeightBook.reserve`` under the WeightBook lock, held outside every window
  until the send (``commit``) and released when nothing leaves (``release``). A held request has
  not left, so Binance's used-weight header can never count it: the held weight is added AFTER the
  max with the header, never folded into it (else a header above sbox's own sum hides every hold).
- gate.read put a parameter the venue's signer adds itself (Binance timestamp, recvWindow,
  signature) into the GET it built; only the signer refused it (FAULT CONNECT, H3). It is now
  REFUSED GUARD.ALLOWLIST before anything is built or signed. A parameter no signer adds and no
  allow-list row names is still signed and sent (reads are free under their prefixes, 4.6): that
  part of the H3 finding stays open for the user's decision.

Every race is driven by the test's own threads and events (a journal that holds one INTENT row, a
reader whose readiness waits, or a barrier): no sleep and no host clock. The causal tests are meant
to fail on the source before these fixes (44304d592); the ``test_mutant_*`` tests revert each fix
IN MEMORY (a patched attribute, nothing on disk) and require the old defect again.
"""

import sys
import threading
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import pytest

from tests.safebox.gate.fakes import (
    BOOT_A,
    Events,
    FakeClock,
    Gate,
    cancel,
    known_clocks,
    make_gate,
    own_id,
    write_request,
)
from tests.safebox.gate.loopback import StaticKeys, binance_key
from tests.safebox.gate.test_h1_replay_rate import WAIT_S, code_of, held_gate, journal_rows
from tests.safebox.gate.wirepeer import lease_for
from trader_safebox import venues, wire
from trader_safebox.codes import GuardCode, RefusalKind
from trader_safebox.gate import senders, verbs, weight
from trader_safebox.gate.http import ConnectError, Connection
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState
from trader_safebox.gate.senders import Nonces, SignedReader, VenueKey, read_pool
from trader_safebox.gate.server import Delivered, GateWriteAbortedError, Undelivered
from trader_safebox.gate.verbs import GateRead
from trader_safebox.gate.weight import POOL_WINDOW_MS, WeightBook
from trader_safebox.guard.rules import (
    CORE_REDUCE_MAX,
    CORE_WEIGHT_SHARE,
    WEIGHT_POOLS,
    WINDOW_MS,
    Lane,
)
from trader_safebox.sign import SignedRequest
from trader_safebox.wire import GateEffect, GateOutcomeKind, NotReadyReason, Venue

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux journal (O_NOFOLLOW)")

CORE_SHARE_BINANCE = int(CORE_WEIGHT_SHARE * WEIGHT_POOLS[Venue.BINANCE])
"""G18 CORE on Binance: rate.ip_weight_fraction 0.5 of the 2,400 pool."""
OPEN_ORDERS = "/fapi/v1/openOrders"
UNFILTERED = venues.build_read(Venue.BINANCE, "USD_M", OPEN_ORDERS, {}).weight
"""An unfiltered openOrders read: its DOC weight without a symbol (40)."""
SIGNER_NAMES = ("signature", "timestamp", "recvWindow", "Signature")
"""Binance's SI4 signer adds these to the query itself (any case is refused at the gate)."""
READ_TARGETS = (OPEN_ORDERS, "BN-UM-R-OPEN-ORDERS")
USED_WEIGHT = "X-MBX-USED-WEIGHT-1M"


def started[T](work: Callable[[], T]) -> tuple[threading.Thread, list[T | BaseException]]:
    found: list[T | BaseException] = []

    def run() -> None:
        try:
            found.append(work())
        except BaseException as error:  # noqa: BLE001 - the test reports it, never hides it
            found.append(error)

    worker = threading.Thread(target=run)
    worker.start()
    return worker, found


def now_ms(gate: Gate) -> int:
    return gate.clock.monotonic_ns() // 1_000_000


def lane_spent(weights: WeightBook, lane: Lane) -> int:
    return sum(cost for _, cost in weights._pools[Venue.BINANCE].lanes[lane])


def header_says(weights: WeightBook, used: int, at_ms: int) -> None:
    """Binance's own count of the pool (it also counts traffic sbox never sent) is ``used``."""
    weights.note_response(Venue.BINANCE, status=200, headers={USED_WEIGHT: str(used)}, now_ms=at_ms)


def leverage(client_id: str, request_id: str = "REQL") -> wire.WriteRequest:
    """A leverage setting: the CORE lane at weight 1 (no G13 bucket: IP weight only)."""
    return write_request(
        "BN-UM-LEVERAGE",
        {"symbol": "BTCUSDT", "leverage": "5"},
        client_id=client_id,
        request_id=request_id,
    )


# ---------------------------------------------------------------------------------------------
# gate.write: two requests racing for the last unit of a G18 lane
# ---------------------------------------------------------------------------------------------


def lane_race(
    root: Path, lane: Lane, *, by_header: bool = False
) -> tuple[object, wire.GateOutcome, int, int, int, int]:
    """One unit of ``lane`` is left; A is admitted and held before its INTENT row while B, another
    request of the same lane, asks for the same unit (cancels: CORE_REDUCE; leverage: CORE).

    ``by_header``: the used weight is Binance's header, not sbox's own sum (CORE only)."""
    gate, held = held_gate(root)
    if lane is Lane.CORE_REDUCE:
        placed = (own_id("ent", 51), own_id("ent", 52))
        for cid in placed:
            held.record(
                WriteKey("BINANCE", "USD_M", "BTCUSDT", cid), "p", WriteState.SENT,
                action=WriteAction.PLACE,
            )  # fmt: skip
        first, second = cancel(placed[0], request_id="CA"), cancel(placed[1], request_id="CB")
        room = CORE_REDUCE_MAX
    else:
        first, second = leverage(own_id("lgu", 51), "LA"), leverage(own_id("lgu", 52), "LB")
        room = CORE_SHARE_BINANCE
    if by_header:
        assert lane is Lane.CORE  # the header is the pool's, never CORE_REDUCE's own sum
        header_says(gate.weights, room - 1, now_ms(gate))
    else:
        gate.weights.charge(Venue.BINANCE, lane, room - 1, now_ms=now_ms(gate))
    held.armed = True
    worker, found = started(lambda: gate.pipeline.handle(first, role="core"))
    try:
        assert held.entered.wait(WAIT_S)
        rows = journal_rows(root / "held")
        outcome = gate.pipeline.handle(second, role="core")
        rows_after = journal_rows(root / "held")
    finally:
        held.release.set()
        worker.join(WAIT_S)
    assert not worker.is_alive()
    (first_outcome,) = found
    sends = len(gate.dispatcher.sent)
    return first_outcome, outcome, sends, rows, rows_after, lane_spent(gate.weights, lane)


@pytest.mark.parametrize("lane", [Lane.CORE, Lane.CORE_REDUCE])
def test_two_writes_racing_for_the_last_weight_of_a_lane_send_once(
    lane: Lane, tmp_path: Path
) -> None:
    first, second, sends, rows, rows_after, spent = lane_race(tmp_path, lane)
    assert isinstance(first, wire.GateOutcome)
    assert first.outcome is GateOutcomeKind.SENT
    code, kind, retry = code_of(second)
    assert (code, kind) == (GuardCode.WEIGHT, RefusalKind.RACE)
    assert retry is not None
    assert retry > 0
    assert rows_after == rows  # the loser wrote no journal row: zero bytes
    assert sends == 1
    assert spent == (CORE_REDUCE_MAX if lane is Lane.CORE_REDUCE else CORE_SHARE_BINANCE)


def test_two_writes_racing_for_the_last_core_weight_under_the_header_send_once(
    tmp_path: Path,
) -> None:
    """Binance's header (1,199) is above sbox's own sum (0): A's held unit must still count."""
    first, second, sends, rows, rows_after, spent = lane_race(tmp_path, Lane.CORE, by_header=True)
    assert isinstance(first, wire.GateOutcome)
    assert first.outcome is GateOutcomeKind.SENT
    code, kind, retry = code_of(second)
    assert (code, kind) == (GuardCode.WEIGHT, RefusalKind.RACE)
    assert retry is not None
    assert retry > 0
    assert rows_after == rows  # the loser wrote no journal row: zero bytes
    assert sends == 1
    assert spent == 1  # sbox sent A only


class Increasing:
    """A test guard (SI6 stand-in) that admits every request as RISK_INCREASING."""

    def decide(
        self, request: wire.WriteRequest, canonical: venues.CanonicalRequest
    ) -> tuple[GateEffect, GuardCode | None]:
        del request, canonical
        return GateEffect.RISK_INCREASING, None


class StaleEntries:
    """SI6's guard view stand-in: while ``stale``, an entry's PENDING term cannot be booked."""

    def __init__(self) -> None:
        self.stale = False

    def entry_signing(self, request: wire.WriteRequest, canonical: venues.CanonicalRequest) -> None:
        del request, canonical
        if self.stale:
            raise ValueError("the guard view is stale")

    def entry_answered(self, request: wire.WriteRequest, *, placed: bool | None) -> None:
        del request, placed


def test_every_unsent_write_releases_its_weight(tmp_path: Path) -> None:
    entries = StaleEntries()
    gate = make_gate(tmp_path / "gate", guard=Increasing(), entries=entries)
    gate.weights.charge(Venue.BINANCE, Lane.CORE, CORE_SHARE_BINANCE - 1, now_ms=now_ms(gate))
    gate.dispatcher.is_ready = False
    for attempt in range(3):  # NOT_READY KEY_MISSING after G18: nothing left, nothing held
        outcome = gate.pipeline.handle(leverage(own_id("lgu", 60 + attempt)), role="core")
        assert (outcome.outcome, outcome.not_ready) == (
            GateOutcomeKind.NOT_READY, NotReadyReason.KEY_MISSING,
        )  # fmt: skip
    gate.dispatcher.is_ready = True
    entries.stale = True  # VIEW_STALE after the journal row: NOT_SENT, nothing signed
    assert code_of(gate.pipeline.handle(leverage(own_id("lgu", 63)), role="core"))[0] is (
        GuardCode.VIEW_STALE
    )
    entries.stale = False

    class Broken(Journal):
        def record(self, *_args: object, **_kwargs: object) -> None:
            raise OSError(5, "EIO")

    real = gate.pipeline._journal
    (tmp_path / "broken").mkdir()
    gate.pipeline._journal = Broken(tmp_path / "broken", boot_id=BOOT_A, clock=gate.clock)
    with pytest.raises(GateWriteAbortedError):  # the journal row failed: nothing signed
        gate.pipeline.handle(leverage(own_id("lgu", 64)), role="core")
    gate.pipeline._journal = real
    assert gate.dispatcher.sent == []
    placed = gate.pipeline.handle(leverage(own_id("lgu", 65)), role="core")
    assert placed.outcome is GateOutcomeKind.SENT  # the 1,200th of core's share
    assert code_of(gate.pipeline.handle(leverage(own_id("lgu", 66)), role="core"))[0] is (
        GuardCode.WEIGHT
    )
    assert len(gate.dispatcher.sent) == 1
    assert lane_spent(gate.weights, Lane.CORE) == CORE_SHARE_BINANCE
    assert gate.weights._pools[Venue.BINANCE].held == {}  # nothing left held by an unsent write


# ---------------------------------------------------------------------------------------------
# WeightBook: reserve, commit, release
# ---------------------------------------------------------------------------------------------


def test_a_weight_reservation_counts_from_the_send_and_settles_once() -> None:
    book = WeightBook()
    kept = book.reserve(Venue.BINANCE, Lane.CORE, 40, now_ms=1_000, open_entry_cancel=False)
    dropped = book.reserve(Venue.BINANCE, Lane.CORE, 40, now_ms=1_000, open_entry_cancel=False)
    assert isinstance(kept, weight.WeightReservation)
    assert isinstance(dropped, weight.WeightReservation)
    pool = book._pools[Venue.BINANCE]
    assert pool.held == {Lane.CORE: 80}  # both held from the check, outside every window
    assert list(pool.lanes[Lane.CORE]) == []
    assert book._use(Venue.BINANCE, 1_000).used == 80  # a racer sees what is held
    assert book.commit(kept, now_ms=3_000) == ()
    book.release(dropped)
    assert list(pool.lanes[Lane.CORE]) == [(3_000, 40)]  # as one charge at the send
    assert pool.held == {}
    assert book.commit(kept, now_ms=5_000) == ()
    book.release(kept)
    book.release(dropped)
    assert list(pool.lanes[Lane.CORE]) == [(3_000, 40)]  # settled once
    assert pool.held == {}


def test_a_held_weight_counts_on_top_of_the_venue_header() -> None:
    """The header counts only what left; a held request has not, so it is added after the max."""
    book = WeightBook()
    header_says(book, CORE_SHARE_BINANCE - 1, 1_000)
    assert book._use(Venue.BINANCE, 1_000).used == CORE_SHARE_BINANCE - 1  # max(0, header)
    held = book.reserve(Venue.BINANCE, Lane.CORE, 1, now_ms=1_000, open_entry_cancel=False)
    assert isinstance(held, weight.WeightReservation)
    assert book._use(Venue.BINANCE, 1_000).used == CORE_SHARE_BINANCE  # header + held
    assert book.reserve(Venue.BINANCE, Lane.CORE, 1, now_ms=1_000, open_entry_cancel=False) == (
        GuardCode.WEIGHT,
        WINDOW_MS,
    )
    book.charge(Venue.BINANCE, Lane.GUARD, 5, now_ms=1_000)  # sbox's own sum stays below it
    assert book._use(Venue.BINANCE, 1_000).used == CORE_SHARE_BINANCE  # max(5, 1,199) + 1
    book.release(held)
    assert book._use(Venue.BINANCE, 1_000).used == CORE_SHARE_BINANCE - 1
    stale = 1_000 + WINDOW_MS  # a header a minute old is no longer read
    later = book.reserve(Venue.BINANCE, Lane.CORE, 1, now_ms=stale, open_entry_cancel=False)
    assert isinstance(later, weight.WeightReservation)
    assert book._use(Venue.BINANCE, stale).used == 1
    book.release(later)


def test_a_core_reduce_reservation_counts_in_core_reduce_own_sum() -> None:
    book = WeightBook()
    book.charge(Venue.BINANCE, Lane.CORE_REDUCE, CORE_REDUCE_MAX - 1, now_ms=1_000)
    held = book.reserve(Venue.BINANCE, Lane.CORE_REDUCE, 1, now_ms=1_000, open_entry_cancel=False)
    assert isinstance(held, weight.WeightReservation)
    assert book._use(Venue.BINANCE, 1_000).core_reduce_used == CORE_REDUCE_MAX
    assert book.reserve(
        Venue.BINANCE, Lane.CORE_REDUCE, 1, now_ms=1_000, open_entry_cancel=False
    ) == (GuardCode.WEIGHT, WINDOW_MS)
    # A cancel of an OPEN risk-increasing resting entry is always admitted (and still held).
    kept = book.reserve(Venue.BINANCE, Lane.CORE_REDUCE, 1, now_ms=1_000, open_entry_cancel=True)
    assert isinstance(kept, weight.WeightReservation)
    book.release(held)
    book.release(kept)
    assert book._pools[Venue.BINANCE].held == {}


def test_a_weight_reservation_held_past_the_pool_window_still_owns_its_share() -> None:
    book = WeightBook()
    share = int(CORE_WEIGHT_SHARE * WEIGHT_POOLS[Venue.BYBIT])
    held = book.reserve(Venue.BYBIT, Lane.CORE, 1, now_ms=1_000, open_entry_cancel=False)
    assert isinstance(held, weight.WeightReservation)
    later = 1_000 + 2 * POOL_WINDOW_MS[Venue.BYBIT]  # twice Bybit's 5 s window later
    book.charge(Venue.BYBIT, Lane.CORE, share - 1, now_ms=later)
    racer = book.reserve(Venue.BYBIT, Lane.CORE, 1, now_ms=later, open_entry_cancel=False)
    assert racer == (GuardCode.WEIGHT, WINDOW_MS)  # the held unit is not free
    book.commit(held, now_ms=later)
    assert book._use(Venue.BYBIT, later).used == share  # never above core's share
    assert book._pools[Venue.BYBIT].held == {}


@pytest.mark.parametrize("by_header", [False, True])
def test_racing_reserves_pass_the_last_core_weight_exactly_once_each(by_header: bool) -> None:
    book = WeightBook()
    left = 3
    if by_header:
        header_says(book, CORE_SHARE_BINANCE - left, 1_000)
    else:
        book.charge(Venue.BINANCE, Lane.CORE, CORE_SHARE_BINANCE - left, now_ms=1_000)
    racers = 16
    barrier = threading.Barrier(racers)
    won: list[object] = []
    lock = threading.Lock()

    def reserve() -> None:
        barrier.wait(WAIT_S)
        held = book.reserve(Venue.BINANCE, Lane.CORE, 1, now_ms=1_000, open_entry_cancel=False)
        if isinstance(held, weight.WeightReservation):
            with lock:
                won.append(held)

    workers = [threading.Thread(target=reserve) for _ in range(racers)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(WAIT_S)
        assert not worker.is_alive()
    assert len(won) == left
    assert book._use(Venue.BINANCE, 1_000).used == CORE_SHARE_BINANCE


def test_a_weight_free_reservation_is_held_and_never_refused() -> None:
    book = WeightBook()
    book.charge(Venue.BINANCE, Lane.CORE, CORE_SHARE_BINANCE, now_ms=1_000)
    book.note_response(Venue.BINANCE, status=429, headers={"Retry-After": "3"}, now_ms=1_000)
    assert book.reserve(Venue.BINANCE, Lane.CORE, 1, now_ms=1_000, open_entry_cancel=False) == (
        GuardCode.WEIGHT,
        13_000,  # the after-429 hold: Retry-After 3 s + 10 s
    )
    free = book.reserve(
        Venue.BINANCE, Lane.CORE, 1, now_ms=1_000, open_entry_cancel=False, refusable=False
    )
    assert isinstance(free, weight.WeightReservation)  # costed, never refused by G18
    assert book._pools[Venue.BINANCE].held == {Lane.CORE: 1}
    book.release(free)
    assert book._pools[Venue.BINANCE].held == {}


# ---------------------------------------------------------------------------------------------
# gate.read: G18 held as one decision, and the signer's own parameters refused before building
# ---------------------------------------------------------------------------------------------


def read_payload(target: str, params: Mapping[str, str]) -> dict[str, object]:
    key = "path" if target.startswith("/") else "read_id"
    return {
        "request_id": "R1", "venue": "BINANCE", "segment": "USD_M", key: target,
        "params": dict(params),
    }  # fmt: skip


class WaitingReader:
    """A reader whose first readiness check waits until released (the window between G18's
    decision and the send); every read is recorded and answered 200 with an empty list."""

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()
        self.calls: list[venues.CanonicalRequest] = []
        self._armed = True
        self._lock = threading.Lock()

    def ready(self, venue: Venue) -> bool:
        del venue
        with self._lock:
            armed, self._armed = self._armed, False
        if armed:
            self.entered.set()
            assert self.release.wait(WAIT_S)
        return True

    def read(
        self, venue: Venue, request: venues.CanonicalRequest, *, sign_basis_ms: int
    ) -> Delivered | Undelivered:
        del venue, sign_basis_ms
        with self._lock:
            self.calls.append(request)
        return Delivered(200, {}, b"[]")


def read_race(*, by_header: bool = False) -> tuple[object, Mapping[str, object] | None, int, int]:
    """One unfiltered openOrders read of core's CORE share is left; A is admitted and waits for
    its readiness while B asks for the same weight (``by_header``: Binance's header says so)."""
    clock = FakeClock()
    weights = WeightBook()
    reader = WaitingReader()
    reads = GateRead(
        clocks=known_clocks(clock), weights=weights, reader=reader, events=Events(), clock=clock
    )
    at_ms = clock.monotonic_ns() // 1_000_000
    if by_header:
        header_says(weights, CORE_SHARE_BINANCE - UNFILTERED, at_ms)
    else:
        weights.charge(Venue.BINANCE, Lane.CORE, CORE_SHARE_BINANCE - UNFILTERED, now_ms=at_ms)
    peer, lease = lease_for("sbox.sock", "core")
    worker, found = started(lambda: reads(lease, read_payload(OPEN_ORDERS, {})))
    try:
        assert reader.entered.wait(WAIT_S)
        second = reads(lease, read_payload(OPEN_ORDERS, {}))
    finally:
        reader.release.set()
        worker.join(WAIT_S)
        lease.close()
        peer.close()
    assert not worker.is_alive()
    (first,) = found
    return first, second, len(reader.calls), lane_spent(weights, Lane.CORE)


@pytest.mark.parametrize("by_header", [False, True])
def test_two_reads_racing_for_the_last_core_weight_send_once(by_header: bool) -> None:
    first, second, sent, spent = read_race(by_header=by_header)
    assert isinstance(first, Mapping)
    assert first["outcome"] == "SENT"
    assert second is not None
    assert second["outcome"] == "REFUSED"
    refusal = second["refusal"]
    assert isinstance(refusal, dict)
    assert (refusal["code"], refusal["kind"]) == ("GUARD.WEIGHT", "RACE")
    assert sent == 1  # zero bytes for the loser
    # Never above core's share: sbox's own sum, or (header) only A beside Binance's count.
    assert spent == (UNFILTERED if by_header else CORE_SHARE_BINANCE)


class Refusing:
    """An opener that records each connection it is asked for and opens none (zero bytes)."""

    def __init__(self) -> None:
        self.opened: list[str] = []

    def open(self, venue: Venue, host: str) -> Connection:
        del venue
        self.opened.append(host)
        raise ConnectError("no connection in this test")


@dataclass
class ReadWorld:
    reads: GateRead
    weights: WeightBook
    events: Events
    opener: Refusing
    signed: list[str]
    clock: FakeClock


@pytest.fixture
def read_world(monkeypatch: pytest.MonkeyPatch) -> Iterator[ReadWorld]:
    """The real SignedReader (SI4 signer) on the read pool, its signing call spied on."""
    clock = FakeClock()
    signed: list[str] = []
    real = senders.sign_request

    def spy(
        venue: Venue,
        request: venues.CanonicalRequest,
        key: VenueKey,
        *,
        basis_ms: int,
        nonces: Nonces,
    ) -> SignedRequest:
        signed.append(request.query)
        return real(venue, request, key, basis_ms=basis_ms, nonces=nonces)

    monkeypatch.setattr(senders, "sign_request", spy)
    pool = read_pool()
    opener = Refusing()
    weights = WeightBook()
    events = Events()
    reader = SignedReader(
        keys=StaticKeys({Venue.BINANCE: binance_key()}), opener=opener, pool=pool, nonces=Nonces()
    )
    reads = GateRead(
        clocks=known_clocks(clock), weights=weights, reader=reader, events=events, clock=clock
    )
    try:
        yield ReadWorld(reads, weights, events, opener, signed, clock)
    finally:
        pool.stop()


def ask_read(world: ReadWorld, target: str, params: Mapping[str, str]) -> Mapping[str, object]:
    peer, lease = lease_for("sbox.sock", "core")
    try:
        answer = world.reads(lease, read_payload(target, params))
    finally:
        lease.close()
        peer.close()
    assert answer is not None
    return answer


def test_the_read_spies_see_a_plain_read_reach_the_signer(read_world: ReadWorld) -> None:
    answer = ask_read(read_world, OPEN_ORDERS, {"symbol": "BTCUSDT"})
    assert (answer["outcome"], answer["fault_phase"]) == ("FAULT", "CONNECT")
    assert read_world.signed == ["symbol=BTCUSDT"]  # the control: signed once
    assert read_world.opener.opened == ["fapi.binance.com"]  # and no connection made


@pytest.mark.parametrize("target", READ_TARGETS)
@pytest.mark.parametrize("name", SIGNER_NAMES)
def test_a_read_param_the_signer_adds_is_refused_before_building_or_signing(
    read_world: ReadWorld, name: str, target: str
) -> None:
    answer = ask_read(read_world, target, {"symbol": "BTCUSDT", name: "1"})
    assert answer["outcome"] == "REFUSED"
    assert answer["refusal"] == {
        "code": "GUARD.ALLOWLIST", "kind": "CATEGORICAL", "retry_after_ms": None,
    }  # fmt: skip
    assert read_world.signed == []  # no signing call
    assert read_world.opener.opened == []  # zero bytes: no connection asked for
    at_ms = read_world.clock.monotonic_ns() // 1_000_000
    assert read_world.weights._use(Venue.BINANCE, at_ms).used == 0  # never costed
    assert {"SUSPECT", "GUARD_DISAGREE"} <= set(read_world.events.kinds())


# ---------------------------------------------------------------------------------------------
# The fixes are load-bearing: each in-memory mutant brings its defect back
# ---------------------------------------------------------------------------------------------


def _check_then_charge(monkeypatch: pytest.MonkeyPatch) -> None:
    """The old G18 order: the decision holds nothing; only the send charges."""
    monkeypatch.setattr(WeightBook, "_hold", lambda *_args: None)


def _held_inside_the_max(sent: int, header: int | None, held: int) -> int:
    """The first G18 reserve's order: the held weight folded into the max with the header."""
    return max(sent + held, 0 if header is None else header)


@pytest.mark.parametrize("lane", [Lane.CORE, Lane.CORE_REDUCE])
def test_mutant_check_then_charge_overdraws_a_lane(
    lane: Lane, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _check_then_charge(monkeypatch)
    _, second, sends, _, _, spent = lane_race(tmp_path, lane)
    assert second.outcome is GateOutcomeKind.SENT
    assert sends == 2
    assert spent == (CORE_REDUCE_MAX if lane is Lane.CORE_REDUCE else CORE_SHARE_BINANCE) + 1


def test_mutant_check_then_charge_overdraws_core_with_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _check_then_charge(monkeypatch)
    _, second, sent, spent = read_race()
    assert second is not None
    assert second["outcome"] == "SENT"
    assert sent == 2
    assert spent == CORE_SHARE_BINANCE + UNFILTERED


def test_mutant_held_inside_the_header_max_overdraws_core_with_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(weight, "_used_weight", _held_inside_the_max)
    _, second, sends, _, _, spent = lane_race(tmp_path, Lane.CORE, by_header=True)
    assert second.outcome is GateOutcomeKind.SENT  # the header swallowed A's held unit
    assert sends == 2
    assert spent == 2


def test_mutant_held_inside_the_header_max_overdraws_core_with_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(weight, "_used_weight", _held_inside_the_max)
    _, second, sent, spent = read_race(by_header=True)
    assert second is not None
    assert second["outcome"] == "SENT"
    assert sent == 2
    assert spent == 2 * UNFILTERED


def test_mutant_without_the_signer_name_check_signs_the_read(
    read_world: ReadWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(verbs, "SIGNER_PARAMS", MappingProxyType({}))
    answer = ask_read(read_world, OPEN_ORDERS, {"symbol": "BTCUSDT", "signature": "1"})
    assert (answer["outcome"], answer["fault_phase"]) == ("FAULT", "CONNECT")  # the H3 finding
    assert read_world.signed == ["signature=1&symbol=BTCUSDT"]  # stopped only at signing
    assert read_world.opener.opened == []
