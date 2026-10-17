"""Scratch benchmark (no product code): cost of a stateful no-duplicate property on a toy OMS.

A toy journal-first OMS against a toy venue with lost answers, query lag, stream events, crashes
and restarts. Hypothesis RuleBasedStateMachine. Measures seconds per example for the step counts
the Phase 5 test plan proposes, and checks that the toy invariants can fail (a planted resend bug).

Run: .venv/Scripts/python.exe -I -X utf8 .cache/p5-design/testing/bench_oms_stateful.py
"""

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

set_hypothesis_home_dir(Path(__file__).parent / "hyp")

SETTLE_MS = 5000
RECHECK_MS = 1000
PLANT_RESEND_BUG = False


@dataclass
class VenueOrder:
    cid: str
    intent: str
    qty: int
    visible_at_ms: int
    status: str = "NEW"
    filled: int = 0


@dataclass
class Venue:
    orders: dict[str, VenueOrder] = field(default_factory=dict)
    requests: list[tuple[str, str]] = field(default_factory=list)
    stream: list[tuple[str, str]] = field(default_factory=list)

    def submit(self, now: int, cid: str, intent: str, qty: int, lag_ms: int) -> None:
        self.requests.append(("POST", cid))
        if cid in self.orders:
            raise AssertionError("client id reused at the venue")
        self.orders[cid] = VenueOrder(cid, intent, qty, now + lag_ms)
        self.stream.append(("NEW", cid))

    def query(self, now: int, cid: str) -> str | None:
        self.requests.append(("GET", cid))
        order = self.orders.get(cid)
        if order is None or order.visible_at_ms > now:
            return None  # -2013
        return order.status

    def fill(self, cid: str) -> None:
        order = self.orders[cid]
        if order.status in {"NEW", "PARTIALLY_FILLED"}:
            order.filled = order.qty
            order.status = "FILLED"
            self.stream.append(("FILLED", cid))


@dataclass
class Row:
    intent: str
    cid: str
    state: str  # CREATED, SENT, ACKED, FILLED, UNKNOWN, ABSENT, NOT_SENT
    unknown_since_ms: int = 0


class ToyOms:
    def __init__(self, venue: Venue, journal: dict[str, Row]) -> None:
        self.venue = venue
        self.journal = journal  # survives a crash
        self.counter = 0
        self.inflight: list[tuple[str, bool]] = []  # cid, answer delivered?

    def restart(self, now: int) -> None:
        for row in self.journal.values():
            if row.state == "CREATED":
                row.state = "NOT_SENT"
            elif row.state == "SENT":
                row.state = "UNKNOWN"
                row.unknown_since_ms = now
        self.inflight = []

    def dispatch(self, now: int, intent: str, lag_ms: int, crash_point: int) -> bool:
        live = [r for r in self.journal.values() if r.intent == intent]
        if any(r.state not in {"NOT_SENT", "ABSENT"} for r in live) and not PLANT_RESEND_BUG:
            return True  # duplicate intent: existing state returned
        if any(r.state == "ABSENT" for r in live):
            return True  # never resent after ABSENT
        self.counter += 1
        cid = f"ent-{intent}-{self.counter:04d}"
        row = Row(intent, cid, "CREATED")
        self.journal[cid] = row  # tx1
        if crash_point == 1:
            return False
        row.state = "SENT"  # tx2
        if crash_point == 2:
            return False
        self.venue.submit(now, cid, intent, 1, lag_ms)
        if crash_point == 3:
            return False
        self.inflight.append((cid, False))
        return True

    def answer(self, now: int, lost: bool) -> None:
        if not self.inflight:
            return
        cid, _ = self.inflight.pop(0)
        row = self.journal[cid]
        if lost:
            if row.state == "SENT":
                row.state = "UNKNOWN"
                row.unknown_since_ms = now
        elif row.state in {"SENT", "UNKNOWN"}:
            row.state = "ACKED"

    def on_event(self, kind: str, cid: str) -> None:
        row = self.journal.get(cid)
        if row is None:
            return
        if kind == "FILLED":
            row.state = "FILLED"
        elif kind == "NEW" and row.state in {"SENT", "UNKNOWN"}:
            row.state = "ACKED"

    def resolve(self, now: int) -> None:
        for row in self.journal.values():
            if row.state != "UNKNOWN":
                continue
            seen = self.venue.query(now, row.cid)
            if seen is not None:
                row.state = "FILLED" if seen == "FILLED" else "ACKED"
            elif now - row.unknown_since_ms >= SETTLE_MS:
                row.state = "ABSENT"


class OmsMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.now = 1_000_000
        self.venue = Venue()
        self.journal: dict[str, Row] = {}
        self.oms = ToyOms(self.venue, self.journal)

    @rule(intent=st.sampled_from(["a", "b", "c"]), lag=st.sampled_from([0, 300, 3000, 9000]),
          crash=st.sampled_from([0, 0, 0, 1, 2, 3]))
    def dispatch(self, intent: str, lag: int, crash: int) -> None:
        if not self.oms.dispatch(self.now, intent, lag, crash):
            self.oms = ToyOms(self.venue, self.journal)
            self.oms.restart(self.now)

    @rule(lost=st.booleans())
    def deliver_answer(self, lost: bool) -> None:
        self.oms.answer(self.now, lost)

    @precondition(lambda self: bool(self.venue.stream))
    @rule(drop=st.booleans())
    def stream_event(self, drop: bool) -> None:
        kind, cid = self.venue.stream.pop(0)
        if not drop:
            self.oms.on_event(kind, cid)

    @precondition(lambda self: bool(self.venue.orders))
    @rule(data=st.data())
    def venue_fills(self, data: st.DataObject) -> None:
        cid = data.draw(st.sampled_from(sorted(self.venue.orders)))
        self.venue.fill(cid)

    @rule(ms=st.sampled_from([RECHECK_MS, 2500, SETTLE_MS]))
    def advance(self, ms: int) -> None:
        self.now += ms
        self.oms.resolve(self.now)

    @rule()
    def crash_restart(self) -> None:
        self.oms = ToyOms(self.venue, self.journal)
        self.oms.restart(self.now)

    @invariant()
    def at_most_one_order_per_intent(self) -> None:
        per_intent: dict[str, int] = {}
        for order in self.venue.orders.values():
            per_intent[order.intent] = per_intent.get(order.intent, 0) + 1
        assert all(count <= 1 for count in per_intent.values()), per_intent

    def teardown(self) -> None:
        # quiescence: every UNKNOWN resolves (lag is bounded by 9000 < 2 x settle)
        for _ in range(4):
            self.now += SETTLE_MS
            self.oms.resolve(self.now)
        assert all(row.state != "UNKNOWN" for row in self.journal.values())


def run(examples: int, steps: int) -> float:
    test = OmsMachine.TestCase
    test.settings = settings(
        max_examples=examples, stateful_step_count=steps, deadline=None, database=None,
        derandomize=True, suppress_health_check=[HealthCheck.too_slow],
    )
    started = time.perf_counter()
    case = test("runTest")
    case.runTest()
    return time.perf_counter() - started


if __name__ == "__main__":
    if "--plant" in sys.argv:
        PLANT_RESEND_BUG = True
        try:
            run(200, 30)
        except AssertionError as error:
            print("planted resend bug found:", str(error)[:80])
        else:
            print("planted resend bug NOT found")
        sys.exit(0)
    for examples, steps in ((100, 25), (100, 50), (500, 50)):
        seconds = run(examples, steps)
        print(f"examples={examples} steps={steps}: {seconds:.2f} s, "
              f"{1000 * seconds / examples:.1f} ms/example")
