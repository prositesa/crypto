"""H1-D1 and H1-D2: one client id is never placed twice, and G13 is checked and charged as one.

Owner document: .cache/si-design/PLAN.md 4.4 (gate.write; no automatic retry), 4.5 G1 and G13
("At most 3 cancels per client id a minute"; core's shares of every bucket), HSI2 ("A replayed
client id ... Expected: zero hits") and the H1 duplicate-order adversary ("refused-then-resent, a
GUARD.RATE retry racing the original"). The two defects were found by the non-author H1 adversary
(reproducers .cache/hardening/h1/defects/gate_replayed_client_id.py and gate_cancel_rate_race.py);
the scenarios below are those reproducers as regression tests. The one re-placement the plan
defines (4.5 G14 (6): gate.replace_stop places new_stop again after the venue's pinned
two-stops refusal, in the bridge's step (iii) or cancel-first) is admitted exactly when the
gate's own pinned data (SI6's U8 code, the ``TwoStopsRefusal`` seam) reads the first answer as
that refusal, while the journal's last row of the id is that refusal, and once per key; every
other journaled state, and every other 4xx (-2021 goes to the gfl close, never a retry), stays
a replay.

Every race is driven by the test's own threads and events (a journal that holds one INTENT row
until it is released, or a barrier): no sleep and no host clock. Each fix is also shown to be
load-bearing: the ``test_mutant_*`` tests revert it IN MEMORY (a patched attribute, nothing on
disk) and require the same scenario to show the old defect again.
"""

import dataclasses
import functools
import json
import sys
import threading
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import (
    BOOT_A,
    FakeClock,
    Gate,
    ReducingGuard,
    cancel,
    make_gate,
    own_id,
    reduce_close,
)
from trader_safebox import wire
from trader_safebox.codes import GuardCode, RefusalKind
from trader_safebox.gate.clock import ExchangeClocks
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState
from trader_safebox.gate.server import (
    Delivered,
    GateWrite,
    GateWriteAbortedError,
    TwoStopsRefusal,
    Undelivered,
)
from trader_safebox.gate.weight import (
    CANCELS_PER_ID,
    CORE_SHARE,
    G13_BUCKETS,
    Drawer,
    RateBook,
    Reservation,
)
from trader_safebox.guard.rules import Lane
from trader_safebox.vault.clock import Clock
from trader_safebox.wire import FaultPhase, GateEffect, GateOutcomeKind, NotReadyReason, Venue

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux journal (O_NOFOLLOW)")

WAIT_S = 10.0
DAY_NS = 86_400 * 10**9
PLACE_ROW = "BN-UM-ORDER-NEW"
ORDERS_10S_CORE_REDUCING = 150  # CORE_SHARE 1/2 of Binance ORDERS' 300 per 10 s
ORDERS = ("BINANCE_ORDERS", 0, Drawer.CORE)
BYBIT_ROW = "BY-ORDER-CREATE"


class HeldJournal(Journal):
    """When armed, the next INTENT row waits (before it is written) until released."""

    def __init__(self, directory: Path, *, boot_id: str, clock: Clock) -> None:
        super().__init__(directory, boot_id=boot_id, clock=clock)
        self.entered = threading.Event()
        self.release = threading.Event()
        self.armed = False

    def record(
        self,
        key: WriteKey,
        request_id: str,
        state: WriteState,
        *,
        action: WriteAction,
        status: int | None = None,
        body: str | None = None,
        phase: str | None = None,
    ) -> None:
        if self.armed and state is WriteState.INTENT:
            self.armed = False
            self.entered.set()
            assert self.release.wait(WAIT_S)
        super().record(key, request_id, state, action=action, status=status, body=body, phase=phase)


def held_gate(root: Path) -> tuple[Gate, HeldJournal]:
    gate = make_gate(root / "gate", guard=ReducingGuard())
    (root / "held").mkdir()
    held = HeldJournal(root / "held", boot_id=BOOT_A, clock=gate.clock)
    gate.pipeline._journal = held  # the race's seam (as test_gate_write's Broken journal)
    gate.journal = held
    return gate, held


def again(request: wire.WriteRequest, request_id: str) -> wire.WriteRequest:
    fields = {name: getattr(request, name) for name in request.__dataclass_fields__}
    fields["request_id"] = request_id
    return wire.WriteRequest(**fields)


def journal_rows(directory: Path) -> int:
    return sum(len(path.read_bytes().splitlines()) for path in sorted(directory.glob("*.jsonl")))


def code_of(outcome: wire.GateOutcome) -> tuple[GuardCode, RefusalKind, int | None]:
    assert outcome.outcome is GateOutcomeKind.REFUSED
    assert outcome.refusal is not None
    assert (outcome.sent, outcome.fault_phase) == (None, None)
    return outcome.refusal.code, outcome.refusal.kind, outcome.refusal.retry_after_ms


def now_ms(gate: Gate) -> int:
    return gate.clock.monotonic_ns() // 1_000_000


def in_thread(work: Callable[[], wire.GateOutcome]) -> tuple[threading.Thread, list[object]]:
    found: list[object] = []

    def run() -> None:
        try:
            found.append(work())
        except BaseException as error:  # noqa: BLE001 - the test reports it, never hides it
            found.append(error)

    worker = threading.Thread(target=run)
    worker.start()
    return worker, found


# ---------------------------------------------------------------------------------------------
# The scenarios (each returns what it observed; the tests and the mutants judge it)
# ---------------------------------------------------------------------------------------------


def replay_after(
    root: Path, answer: Delivered | Undelivered
) -> tuple[GateOutcomeKind, wire.GateOutcome, int, int, int]:
    """Place one client id, then the same placement again under a new request id."""
    gate = make_gate(root, guard=ReducingGuard())
    gate.dispatcher.answer = answer
    request = reduce_close(own_id("cls", 1))
    first = gate.pipeline.handle(request, role="core")
    rows = journal_rows(root)
    second = gate.pipeline.handle(again(request, "REQ2"), role="core")
    return first.outcome, second, len(gate.dispatcher.sent), rows, journal_rows(root)


def concurrent_placements(root: Path) -> tuple[wire.GateOutcome, object, int, int, int]:
    """A is admitted and held before its INTENT row; B places the same client id meanwhile."""
    gate, held = held_gate(root)
    request = reduce_close(own_id("cls", 2))
    held.armed = True
    worker, first = in_thread(lambda: gate.pipeline.handle(request, role="core"))
    assert held.entered.wait(WAIT_S)
    rows = journal_rows(root / "held")
    second = gate.pipeline.handle(again(request, "REQ2"), role="core")
    rows_after_second = journal_rows(root / "held")
    held.release.set()
    worker.join(WAIT_S)
    assert not worker.is_alive()
    (outcome,) = first
    return second, outcome, len(gate.dispatcher.sent), rows, rows_after_second


def cancel_race(root: Path) -> tuple[object, wire.GateOutcome, int, int, int]:
    """Two cancels of an own id sent; a third (A) is held in its journal write; a fourth (B)."""
    gate, held = held_gate(root)
    placed = own_id("ent", 7)
    held.record(
        WriteKey("BINANCE", "USD_M", "BTCUSDT", placed),
        "p",
        WriteState.SENT,
        action=WriteAction.PLACE,
    )
    for index in range(CANCELS_PER_ID - 1):
        sent = gate.pipeline.handle(cancel(placed, request_id=f"C{index}"), role="core")
        assert sent.outcome is GateOutcomeKind.SENT
    held.armed = True
    worker, first = in_thread(
        lambda: gate.pipeline.handle(cancel(placed, request_id="CA"), role="core")
    )
    assert held.entered.wait(WAIT_S)
    rows = journal_rows(root / "held")
    second = gate.pipeline.handle(cancel(placed, request_id="CB"), role="core")
    rows_after_second = journal_rows(root / "held")
    held.release.set()
    worker.join(WAIT_S)
    assert not worker.is_alive()
    (outcome,) = first
    return outcome, second, len(gate.dispatcher.sent), rows, rows_after_second


def orders_race(root: Path) -> tuple[object, wire.GateOutcome, int]:
    """Core's reduce-only ORDERS share has room for one more; two placements race for it."""
    gate, held = held_gate(root)
    for _ in range(ORDERS_10S_CORE_REDUCING - 1):
        gate.rates.charge(PLACE_ROW, 1, drawer=Drawer.CORE, now_ms=now_ms(gate))
    held.armed = True
    worker, first = in_thread(
        lambda: gate.pipeline.handle(reduce_close(own_id("cls", 3)), role="core")
    )
    assert held.entered.wait(WAIT_S)
    second = gate.pipeline.handle(reduce_close(own_id("cls", 4)), role="core")
    held.release.set()
    worker.join(WAIT_S)
    assert not worker.is_alive()
    (outcome,) = first
    return outcome, second, len(gate.dispatcher.sent)


# ---------------------------------------------------------------------------------------------
# H1-D1: a replayed placement client id
# ---------------------------------------------------------------------------------------------

ANSWERS: dict[str, Delivered | Undelivered] = {
    "sent-2xx": Delivered(200, {}, b'{"ok":true}'),
    "sent-4xx": Delivered(400, {}, b'{"code":-2010}'),
    "fault-write": Undelivered(FaultPhase.WRITE),
    "fault-read": Undelivered(FaultPhase.READ),
}


@pytest.mark.parametrize("answer_name", sorted(ANSWERS))
def test_a_placement_whose_id_may_have_left_is_refused_with_zero_bytes(
    answer_name: str, tmp_path: Path
) -> None:
    first, second, sends, rows, rows_after = replay_after(tmp_path, ANSWERS[answer_name])
    assert first in {GateOutcomeKind.SENT, GateOutcomeKind.FAULT}
    assert code_of(second) == (GuardCode.ALLOWLIST, RefusalKind.CATEGORICAL, None)
    assert sends == 1  # nothing signed for the replay
    assert rows_after == rows  # and no journal row


def test_only_a_not_sent_id_may_be_placed_again(tmp_path: Path) -> None:
    first, second, sends, rows, rows_after = replay_after(tmp_path, Undelivered(FaultPhase.CONNECT))
    assert first is GateOutcomeKind.FAULT  # CONNECT: nothing left, the row says NOT_SENT
    assert second.outcome is GateOutcomeKind.FAULT  # admitted and sent again
    assert sends == 2
    assert rows_after == rows + 2


@pytest.mark.parametrize(
    "state",
    [
        WriteState.INTENT,
        WriteState.WAITING_CLOCK,
        WriteState.SENT,
        WriteState.FAULT,
        WriteState.SEEN,
    ],
)
def test_every_state_but_not_sent_blocks_the_id_on_any_key(
    state: WriteState, tmp_path: Path
) -> None:
    gate = make_gate(tmp_path, guard=ReducingGuard())
    cid = own_id("cls", 5)
    # The same client id journaled on another segment and symbol still blocks it.
    gate.journal.record(
        WriteKey("BINANCE", "COIN_M", "BTCUSD_PERP", cid), "p", state, action=WriteAction.PLACE
    )
    gate.journal.record(
        WriteKey("BINANCE", "USD_M", "BTCUSDT", cid), "q", WriteState.NOT_SENT,
        action=WriteAction.PLACE,
    )  # fmt: skip
    outcome = gate.pipeline.handle(reduce_close(cid), role="core")
    assert code_of(outcome)[0] is GuardCode.ALLOWLIST
    assert gate.dispatcher.sent == []


def test_a_folded_placement_still_blocks_its_id(tmp_path: Path) -> None:
    clock = FakeClock()
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    sent, never = own_id("cls", 6), own_id("cls", 7)
    for cid, state in ((sent, WriteState.SENT), (never, WriteState.NOT_SENT)):
        journal.record(
            WriteKey("BINANCE", "USD_M", "BTCUSDT", cid), "p", state, action=WriteAction.PLACE
        )
    clock.advance(DAY_NS)
    journal.record(
        WriteKey("BINANCE", "USD_M", "BTCUSDT", own_id("cls", 8)), "r", WriteState.SENT,
        action=WriteAction.PLACE,
    )  # fmt: skip
    journal.sync()  # the first day is folded into the index and forgotten in memory
    journal.close()
    gate = make_gate(tmp_path, clock=clock, guard=ReducingGuard())  # exchange clocks known now
    assert {key.client_id for key in gate.journal._recent} == {own_id("cls", 8)}
    assert code_of(gate.pipeline.handle(reduce_close(sent), role="core"))[0] is (
        GuardCode.ALLOWLIST
    )
    assert gate.pipeline.handle(reduce_close(never), role="core").outcome is GateOutcomeKind.SENT
    assert len(gate.dispatcher.sent) == 1


def test_a_concurrent_placement_of_the_same_id_is_refused_before_anything(
    tmp_path: Path,
) -> None:
    second, first, sends, rows, rows_after_second = concurrent_placements(tmp_path)
    assert isinstance(first, wire.GateOutcome)
    assert first.outcome is GateOutcomeKind.SENT
    assert code_of(second) == (GuardCode.ALLOWLIST, RefusalKind.CATEGORICAL, None)
    assert rows_after_second == rows  # the loser wrote no row
    assert sends == 1


def test_racing_placements_of_one_id_send_exactly_once(tmp_path: Path) -> None:
    gate = make_gate(tmp_path, guard=ReducingGuard())
    request = reduce_close(own_id("cls", 9))
    racers = 8
    barrier = threading.Barrier(racers)

    def place(number: int) -> wire.GateOutcome:
        barrier.wait(WAIT_S)
        return gate.pipeline.handle(again(request, f"R{number}"), role="core")

    started = [in_thread(functools.partial(place, number)) for number in range(racers)]
    for worker, _ in started:
        worker.join(WAIT_S)
        assert not worker.is_alive()
    outcomes = [
        outcome
        for _, found in started
        for outcome in found
        if isinstance(outcome, wire.GateOutcome)
    ]
    assert len(outcomes) == racers
    kinds = sorted(outcome.outcome.value for outcome in outcomes)
    assert kinds == ["REFUSED"] * (racers - 1) + ["SENT"]
    assert len(gate.dispatcher.sent) == 1
    assert gate.pipeline._placing == set()


def test_a_refused_or_unsent_placement_frees_its_claim(tmp_path: Path) -> None:
    gate = make_gate(tmp_path, guard=ReducingGuard())
    cid = own_id("cls", 10)
    gate.dispatcher.is_ready = False
    keyless = gate.pipeline.handle(reduce_close(cid), role="core")
    assert keyless.outcome is GateOutcomeKind.NOT_READY  # no row, nothing signed
    gate.dispatcher.is_ready = True
    assert gate.pipeline._placing == set()
    assert gate.pipeline.handle(reduce_close(cid), role="core").outcome is GateOutcomeKind.SENT


# ---------------------------------------------------------------------------------------------
# H1-D2: G13 checked and charged as one decision
# ---------------------------------------------------------------------------------------------


def test_a_cancel_racing_the_third_is_refused_rate_with_zero_bytes(tmp_path: Path) -> None:
    first, second, sends, rows, rows_after_second = cancel_race(tmp_path)
    assert isinstance(first, wire.GateOutcome)
    assert first.outcome is GateOutcomeKind.SENT
    code, kind, retry = code_of(second)
    assert (code, kind) == (GuardCode.RATE, RefusalKind.RACE)
    assert retry is not None
    assert retry > 0
    assert rows_after_second == rows  # B wrote no journal row
    assert sends == CANCELS_PER_ID  # at most 3 cancels per client id a minute


def test_two_placements_racing_for_the_last_orders_slot_send_once(tmp_path: Path) -> None:
    first, second, sends = orders_race(tmp_path)
    assert isinstance(first, wire.GateOutcome)
    assert first.outcome is GateOutcomeKind.SENT
    assert code_of(second)[:2] == (GuardCode.RATE, RefusalKind.RACE)
    assert sends == 1


def test_racing_cancels_of_one_id_pass_the_cap_exactly_three_times() -> None:
    book = RateBook()
    racers = 16
    barrier = threading.Barrier(racers)
    won: list[Reservation] = []
    lock = threading.Lock()

    def reserve() -> None:
        barrier.wait(WAIT_S)
        held = book.reserve(
            "BN-UM-ORDER-CANCEL",
            1,
            drawer=Drawer.CORE,
            risk_increasing=False,
            now_ms=1_000,
            cancel_of=(Venue.BINANCE, own_id("ent", 1)),
        )
        if isinstance(held, Reservation):
            with lock:
                won.append(held)

    workers = [threading.Thread(target=reserve) for _ in range(racers)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(WAIT_S)
        assert not worker.is_alive()
    assert len(won) == CANCELS_PER_ID


def test_a_reservation_counts_from_the_send_and_settles_once() -> None:
    book = RateBook()
    kept = book.reserve(PLACE_ROW, 1, drawer=Drawer.CORE, risk_increasing=False, now_ms=1_000)
    dropped = book.reserve(PLACE_ROW, 1, drawer=Drawer.CORE, risk_increasing=False, now_ms=1_000)
    assert isinstance(kept, Reservation)
    assert isinstance(dropped, Reservation)
    assert book._held[ORDERS] == 2  # both held from the check, outside every window
    assert list(book._draws.get(ORDERS, ())) == []
    book.commit(kept, now_ms=3_000)
    book.release(dropped)
    assert list(book._draws[ORDERS]) == [(3_000, 1)]  # as one charge at the send
    assert book._held == {}
    book.commit(kept, now_ms=5_000)
    book.release(kept)
    book.release(dropped)
    assert list(book._draws[ORDERS]) == [(3_000, 1)]  # settled once
    assert book._held == {}


def held_past_the_window(book: RateBook) -> tuple[Reservation, object, int]:
    """A Bybit reservation (1 s window) is held for 2 s, the clock hold, while core's share is
    used up by fresh sends; a racer then tries the slot the held request still owns."""
    _, (bucket,) = G13_BUCKETS[BYBIT_ROW]
    share = int(CORE_SHARE * bucket.limit)
    held = book.reserve(BYBIT_ROW, 1, drawer=Drawer.CORE, risk_increasing=False, now_ms=1_000)
    assert isinstance(held, Reservation)
    later = 1_000 + 2_000  # CLOCK_HOLD_MS later: twice the bucket's window
    for _ in range(share - 1):
        book.charge(BYBIT_ROW, 1, drawer=Drawer.CORE, now_ms=later)
    racer = book.reserve(BYBIT_ROW, 1, drawer=Drawer.CORE, risk_increasing=False, now_ms=later)
    book.commit(held, now_ms=later)
    if isinstance(racer, Reservation):
        book.commit(racer, now_ms=later)
    entries = book._draws[(BYBIT_ROW, 0, Drawer.CORE)]
    return held, racer, sum(cost for at_ms, cost in entries if at_ms > later - bucket.window_ms)


def test_a_reservation_held_past_its_bucket_window_still_owns_its_slot() -> None:
    book = RateBook()
    _, racer, sent = held_past_the_window(book)
    assert racer == (GuardCode.RATE, 1_000)  # the racer is refused: the held slot is not free
    assert sent == int(CORE_SHARE * G13_BUCKETS[BYBIT_ROW][1][0].limit)  # never above the share
    assert book._held == {}


def test_a_placement_released_by_the_clock_hold_timeout_may_be_placed_again(
    tmp_path: Path,
) -> None:
    clock = FakeClock(step_ns=3_000_000_000)  # every read is past the 2,000 ms hold
    clocks = ExchangeClocks(clock, lambda _venue: None)
    gate = make_gate(tmp_path, clock=clock, clocks=clocks, guard=ReducingGuard())
    cid = own_id("cls", 40)
    held = gate.pipeline.handle(reduce_close(cid), role="core")
    assert (held.outcome, held.not_ready) == (GateOutcomeKind.NOT_READY, NotReadyReason.CLOCK)
    assert gate.dispatcher.sent == []
    assert [row.state for row in gate.journal._recent.values()] == [WriteState.NOT_SENT]
    assert gate.rates._held == {}  # the reservation held through the hold was released
    assert list(gate.rates._draws.get(ORDERS, ())) == []
    clock.step_ns = 0
    clocks.add_sample(
        Venue.BINANCE,
        server_ms=clock.utc_ns // 1_000_000,
        sent_utc_ns=clock.utc_ns - 1_000_000,
        received_utc_ns=clock.utc_ns + 1_000_000,
        sent_mono_ns=clock.mono_ns - 1_000_000,
        received_mono_ns=clock.mono_ns + 1_000_000,
    )
    placed = gate.pipeline.handle(again(reduce_close(cid), "REQ2"), role="core")
    assert placed.outcome is GateOutcomeKind.SENT  # NOT_SENT: nothing left, the id is free
    assert len(gate.dispatcher.sent) == 1
    assert len(gate.rates._draws[ORDERS]) == 1  # only the send is counted
    assert gate.rates._held == {}


def test_every_unsent_path_releases_its_reservation(tmp_path: Path) -> None:
    gate = make_gate(tmp_path / "gate", guard=ReducingGuard())
    for _ in range(ORDERS_10S_CORE_REDUCING - 1):
        gate.rates.charge(PLACE_ROW, 1, drawer=Drawer.CORE, now_ms=now_ms(gate))
    gate.dispatcher.is_ready = False
    for attempt in range(3):  # NOT_READY KEY_MISSING after G13: nothing left, nothing held
        outcome = gate.pipeline.handle(reduce_close(own_id("cls", 20 + attempt)), role="core")
        assert outcome.outcome is GateOutcomeKind.NOT_READY
    gate.dispatcher.is_ready = True

    class Broken(Journal):
        def record(self, *_args: object, **_kwargs: object) -> None:
            raise OSError(5, "EIO")

    real = gate.pipeline._journal
    (tmp_path / "broken").mkdir()
    gate.pipeline._journal = Broken(tmp_path / "broken", boot_id=BOOT_A, clock=gate.clock)
    with pytest.raises(GateWriteAbortedError):  # the journal row failed: nothing signed
        gate.pipeline.handle(reduce_close(own_id("cls", 30)), role="core")
    gate.pipeline._journal = real
    placed = gate.pipeline.handle(reduce_close(own_id("cls", 31)), role="core")
    assert placed.outcome is GateOutcomeKind.SENT  # the 150th of core's share
    assert code_of(gate.pipeline.handle(reduce_close(own_id("cls", 32)), role="core"))[0] is (
        GuardCode.RATE
    )
    assert len(gate.dispatcher.sent) == 1


def test_a_cancel_refused_by_g18_holds_no_cancel_count(tmp_path: Path) -> None:
    gate = make_gate(tmp_path, guard=ReducingGuard())
    placed = own_id("ent", 8)
    gate.journal.record(
        WriteKey("BINANCE", "USD_M", "BTCUSDT", placed), "p", WriteState.SENT,
        action=WriteAction.PLACE,
    )  # fmt: skip
    gate.weights.charge(Venue.BINANCE, Lane.CORE_REDUCE, 300, now_ms=now_ms(gate))
    for index in range(CANCELS_PER_ID + 1):
        outcome = gate.pipeline.handle(cancel(placed, request_id=f"W{index}"), role="core")
        assert code_of(outcome)[0] is GuardCode.WEIGHT
    assert gate.rates.check_cancel_rate(Venue.BINANCE, placed, now_ms=now_ms(gate)) == (None, None)
    assert gate.dispatcher.sent == []


# ---------------------------------------------------------------------------------------------
# G14 (6): gate.replace_stop places its new_stop once more after the venue refused it
# ---------------------------------------------------------------------------------------------

TWO_STOPS_CODE = -4999
TWO_STOPS = Delivered(400, {}, b'{"code":-4999,"msg":"uniqueness"}')
"""The venue's refusal of new_stop's first placement (SI6's bridge pins the U8 code)."""
OTHER_REFUSALS: dict[str, Delivered] = {
    "would-trigger-2021": Delivered(400, {}, b'{"code":-2021,"msg":"would immediately trigger"}'),
    "rejected-2010": Delivered(400, {}, b'{"code":-2010,"msg":"rejected"}'),
    "timeout-408": Delivered(408, {}, b'{"code":-1007,"msg":"timeout"}'),
}
"""4xx first answers that are not the pinned two-stops refusal: G14 (6) closes (gfl), never
places new_stop again (4.4 no automatic retry)."""


class PinnedTwoStops:
    """The gate's ``TwoStopsRefusal`` as sbx composes it (the guard shell's pinned U8 data):
    here TWO_STOPS_CODE on Binance only."""

    def two_stops_refused(self, venue: Venue, placed: wire.GateOutcome) -> bool:
        if venue is not Venue.BINANCE or placed.sent is None:
            return False
        try:
            answer = json.loads(placed.sent.body)
        except ValueError:
            return False
        return isinstance(answer, dict) and answer.get("code") == TWO_STOPS_CODE


class AnyRefusal:
    """The mutant's predicate: every 4xx reads as the two-stops refusal (7ec1cc16a's gate)."""

    def two_stops_refused(self, venue: Venue, placed: wire.GateOutcome) -> bool:  # noqa: ARG002
        return True


class NeverHeld(set[WriteKey]):
    """The mutant's ``_placed_again``: it never remembers an admitted re-placement."""

    def __contains__(self, key: object) -> bool:
        return False


PINNED = PinnedTwoStops()
MAY_STAND: dict[str, Delivered | Undelivered] = {
    "sent-2xx": Delivered(200, {}, b'{"ok":true}'),
    "sent-5xx": Delivered(503, {}, b'{"code":-1007}'),
    "fault-write": Undelivered(FaultPhase.WRITE),
    "fault-read": Undelivered(FaultPhase.READ),
}
"""First answers after which new_stop's id may stand on the venue (or is indeterminate)."""


def first_move(
    root: Path, answer: Delivered | Undelivered, two_stops: TwoStopsRefusal | None = PINNED
) -> tuple[Gate, wire.WriteRequest, wire.GateOutcome]:
    """new_stop's first placement inside a gate.replace_stop, answered ``answer``."""
    gate = make_gate(root, guard=ReducingGuard(), two_stops=two_stops)
    gate.dispatcher.answer = answer
    request = reduce_close(own_id("stp", 50))
    first = gate.pipeline.handle_move(request, role="core", effect=GateEffect.RISK_REDUCING)
    gate.dispatcher.answer = Delivered(200, {}, b'{"ok":true}')
    return gate, request, first


def move_again(gate: Gate, request: wire.WriteRequest, after: wire.GateOutcome) -> wire.GateOutcome:
    return gate.pipeline.handle_move(
        request, role="core", effect=GateEffect.RISK_REDUCING, again_after=after
    )


def test_a_move_places_its_refused_new_stop_once_more(tmp_path: Path) -> None:
    gate, request, first = first_move(tmp_path, TWO_STOPS)
    assert first.outcome is GateOutcomeKind.SENT  # the venue's 4xx: nothing of it stands
    rows = journal_rows(tmp_path)
    placed = move_again(gate, request, first)
    assert placed.outcome is GateOutcomeKind.SENT  # the bridge's (iii) or cancel-first
    assert len(gate.dispatcher.sent) == 2
    assert journal_rows(tmp_path) == rows + 2  # INTENT before the signature, then SENT
    assert gate.pipeline._placing == set()
    assert gate.pipeline._placed_again == set()  # its 2xx row ends the refusal in the journal
    # Placed now: neither the same refusal, nor a new move, nor a gate.write places it again.
    for replay in (
        move_again(gate, request, first),
        gate.pipeline.handle_move(request, role="core", effect=GateEffect.RISK_REDUCING),
        gate.pipeline.handle(again(request, "REQ2"), role="core"),
    ):
        assert code_of(replay) == (GuardCode.ALLOWLIST, RefusalKind.CATEGORICAL, None)
    assert len(gate.dispatcher.sent) == 2


@pytest.mark.parametrize("answer_name", sorted(MAY_STAND))
def test_a_move_never_places_again_an_id_that_may_stand(answer_name: str, tmp_path: Path) -> None:
    gate, request, first = first_move(tmp_path, MAY_STAND[answer_name])
    rows = journal_rows(tmp_path)
    assert code_of(move_again(gate, request, first)) == (
        GuardCode.ALLOWLIST, RefusalKind.CATEGORICAL, None,
    )  # fmt: skip
    assert len(gate.dispatcher.sent) == 1  # zero bytes for the replay
    assert journal_rows(tmp_path) == rows  # and no journal row


def test_a_move_admits_only_the_refusal_the_journal_holds(tmp_path: Path) -> None:
    gate, request, first = first_move(tmp_path / "forged", TWO_STOPS)
    assert first.sent is not None
    for forged in (
        dataclasses.replace(first, request_id="OTHER"),
        dataclasses.replace(first, sent=dataclasses.replace(first.sent, body='{"code":-2010}')),
        dataclasses.replace(  # the pinned code, but not the body the journal holds
            first, sent=dataclasses.replace(first.sent, body='{"code":-4999,"msg":"forged"}')
        ),
        dataclasses.replace(first, sent=dataclasses.replace(first.sent, status=401)),
    ):
        assert code_of(move_again(gate, request, forged))[0] is GuardCode.ALLOWLIST
    assert len(gate.dispatcher.sent) == 1
    key = WriteKey("BINANCE", "USD_M", "BTCUSDT", request.client_id)
    for name, standing in (
        ("other-key", WriteKey("BINANCE", "COIN_M", "BTCUSD_PERP", request.client_id)),
        ("later-row", key),
    ):
        gate, request, first = first_move(tmp_path / name, TWO_STOPS)
        # The id on another key, or a later row of the refused key with no known outcome.
        gate.journal.record(standing, "p", WriteState.INTENT, action=WriteAction.PLACE)
        assert code_of(move_again(gate, request, first))[0] is GuardCode.ALLOWLIST
        assert len(gate.dispatcher.sent) == 1


def test_a_folded_refusal_is_read_back_from_its_day_file(tmp_path: Path) -> None:
    gate, request, first = first_move(tmp_path, TWO_STOPS)
    clock = gate.clock
    clock.advance(DAY_NS)
    gate.journal.record(
        WriteKey("BINANCE", "USD_M", "BTCUSDT", own_id("cls", 51)), "r", WriteState.SENT,
        action=WriteAction.PLACE,
    )  # fmt: skip
    gate.journal.sync()  # the refusal's day is folded into the index and forgotten in memory
    gate.journal.close()
    gate = make_gate(tmp_path, clock=clock, guard=ReducingGuard(), two_stops=PINNED)
    assert request.client_id not in {key.client_id for key in gate.journal._recent}
    assert move_again(gate, request, first).outcome is GateOutcomeKind.SENT
    assert len(gate.dispatcher.sent) == 1


@pytest.mark.parametrize("answer_name", sorted(OTHER_REFUSALS))
def test_a_move_never_places_again_after_any_other_refusal(
    answer_name: str, tmp_path: Path
) -> None:
    gate, request, first = first_move(tmp_path, OTHER_REFUSALS[answer_name])
    assert first.sent is not None
    key = WriteKey("BINANCE", "USD_M", "BTCUSDT", request.client_id)
    # The journal holds exactly that refusal: only the gate's pinned data refuses it.
    assert gate.journal.placement_refused(key, status=first.sent.status, body=first.sent.body)
    rows = journal_rows(tmp_path)
    assert code_of(move_again(gate, request, first)) == (
        GuardCode.ALLOWLIST, RefusalKind.CATEGORICAL, None,
    )  # fmt: skip
    assert len(gate.dispatcher.sent) == 1  # zero bytes for the re-placement
    assert journal_rows(tmp_path) == rows  # and no journal row
    assert gate.pipeline._placed_again == set()


def test_a_gate_without_the_pinned_refusal_places_no_id_again(tmp_path: Path) -> None:
    gate, request, first = first_move(tmp_path, TWO_STOPS, two_stops=None)
    rows = journal_rows(tmp_path)
    assert code_of(move_again(gate, request, first))[0] is GuardCode.ALLOWLIST
    assert len(gate.dispatcher.sent) == 1
    assert journal_rows(tmp_path) == rows


def test_the_re_placement_is_admitted_once_even_when_refused_alike(tmp_path: Path) -> None:
    gate, request, first = first_move(tmp_path, TWO_STOPS)
    gate.dispatcher.answer = TWO_STOPS  # B1's stop won the race: the uniqueness error again
    second = move_again(gate, request, first)
    assert second.sent is not None
    assert (second.outcome, second.sent.status, second.sent.body) == (
        GateOutcomeKind.SENT, 400, TWO_STOPS.body.decode(),
    )  # fmt: skip
    key = WriteKey("BINANCE", "USD_M", "BTCUSDT", request.client_id)
    # The journal's last row reads as that refusal once more; only the gate's once refuses.
    assert gate.journal.placement_refused(key, status=400, body=second.sent.body)
    assert gate.pipeline._placed_again == {key}
    rows = journal_rows(tmp_path)
    for after in (first, second):
        assert code_of(move_again(gate, request, after)) == (
            GuardCode.ALLOWLIST, RefusalKind.CATEGORICAL, None,
        )  # fmt: skip
    assert len(gate.dispatcher.sent) == 2  # zero bytes for a third placement
    assert journal_rows(tmp_path) == rows  # and no journal row
    assert gate.pipeline._placing == set()


def test_a_re_placement_that_never_left_keeps_its_one_admission(tmp_path: Path) -> None:
    gate, request, first = first_move(tmp_path, TWO_STOPS)
    gate.dispatcher.is_ready = False
    rows = journal_rows(tmp_path)
    unready = move_again(gate, request, first)
    assert (unready.outcome, unready.not_ready) == (
        GateOutcomeKind.NOT_READY, NotReadyReason.KEY_MISSING,
    )  # fmt: skip
    assert journal_rows(tmp_path) == rows  # the journal's last row is still the refusal
    gate.dispatcher.is_ready = True
    assert code_of(move_again(gate, request, first))[0] is GuardCode.ALLOWLIST
    assert len(gate.dispatcher.sent) == 1
    assert journal_rows(tmp_path) == rows


# ---------------------------------------------------------------------------------------------
# The fixes are load-bearing: each in-memory mutant brings its defect back
# ---------------------------------------------------------------------------------------------


def test_mutant_without_the_journal_check_sends_a_replay_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Journal, "placement_used", lambda _self, _client_id: False)
    for name in ("sent-2xx", "fault-read"):
        _, second, sends, _, _ = replay_after(tmp_path / name, ANSWERS[name])
        assert second.outcome is not GateOutcomeKind.REFUSED
        assert sends == 2  # H1-D1 as reproduced: two POSTs under one client id


def test_mutant_without_the_refusal_check_places_a_standing_id_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Journal, "placement_refused", lambda *_args, **_kwargs: True)
    gate, request, first = first_move(tmp_path, TWO_STOPS)
    gate.journal.record(
        WriteKey("BINANCE", "COIN_M", "BTCUSD_PERP", request.client_id), "p", WriteState.SENT,
        action=WriteAction.PLACE,
    )  # fmt: skip
    assert move_again(gate, request, first).outcome is GateOutcomeKind.SENT
    assert len(gate.dispatcher.sent) == 2  # a standing id placed again under the move's pass


def test_mutant_without_the_pinned_refusal_places_a_2021_refusal_again(tmp_path: Path) -> None:
    gate, request, first = first_move(tmp_path, OTHER_REFUSALS["would-trigger-2021"])
    gate.pipeline._two_stops = AnyRefusal()  # the gate trusts any journaled 4xx (7ec1cc16a)
    assert move_again(gate, request, first).outcome is GateOutcomeKind.SENT
    assert len(gate.dispatcher.sent) == 2  # a -2021 refusal placed again: a retry


def test_mutant_without_once_places_a_refused_re_placement_a_third_time(tmp_path: Path) -> None:
    gate, request, first = first_move(tmp_path, TWO_STOPS)
    gate.pipeline._placed_again = NeverHeld()
    gate.dispatcher.answer = TWO_STOPS
    assert move_again(gate, request, first).outcome is GateOutcomeKind.SENT
    assert move_again(gate, request, first).outcome is GateOutcomeKind.SENT
    assert len(gate.dispatcher.sent) == 3  # the same id placed a third time


def test_mutant_without_the_claim_sends_a_concurrent_replay_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(GateWrite, "_claim", lambda _self, _client_id: True)
    second, _, sends, _, _ = concurrent_placements(tmp_path)
    assert second.outcome is GateOutcomeKind.SENT
    assert sends == 2


def _check_then_charge(monkeypatch: pytest.MonkeyPatch) -> None:
    """The old G13 order: the decision holds nothing; only the send charges."""
    monkeypatch.setattr(RateBook, "_hold", lambda *_args: None)


def test_mutant_check_then_charge_lets_a_fourth_cancel_through(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _check_then_charge(monkeypatch)
    _, second, sends, _, _ = cancel_race(tmp_path)
    assert second.outcome is GateOutcomeKind.SENT
    assert sends == CANCELS_PER_ID + 1  # H1-D2 as reproduced: 4 cancels inside one minute


def test_mutant_check_then_charge_overdraws_the_orders_share(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _check_then_charge(monkeypatch)
    _, second, sends = orders_race(tmp_path)
    assert second.outcome is GateOutcomeKind.SENT
    assert sends == 2


def test_mutant_check_then_charge_lets_a_racer_take_a_held_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _check_then_charge(monkeypatch)
    _, racer, sent = held_past_the_window(RateBook())
    assert isinstance(racer, Reservation)
    assert sent == int(CORE_SHARE * G13_BUCKETS[BYBIT_ROW][1][0].limit) + 1  # one over the share
