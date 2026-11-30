"""invalidate_all after a simulated resume (Phase 3, task T18, plan test f).

M§66: never assume what happened while disconnected. The machine sleeps for two minutes in the
middle of the recorded session: the exchange kept running, the hub saw nothing, and when the PC
wakes up the frames go on from where the market is. Three ways to the same repair are played:

* the wall clock steps (Windows does not count a sleep in its monotonic clock): the resume guard of
  the supervisor sees the two clocks disagree (``CLOCK_STEP``);
* the event loop was starved or the sleep was counted (both clocks jump): the guard sees a late tick
  (``LATE_TICK``);
* the owner of the hub (the Power service of Phase 19) calls ``invalidate_all`` itself.

What must hold: right after the event EVERY symbol is UNKNOWN and no entry gate is open; nothing is
served as good while the repair is outstanding (the gates stay shut until the links, the proofs and
the books are proven again); then the feed is trusted again, the books are the exchange's, and the
clock is measured again. (The hold of a verdict before it clears, ``data.clear_hold_s``, is 8 s in
these replays: at the registry's 30 s the repair of the recorded 45 s would not be over.)
"""

from dataclasses import dataclass
from functools import cache

from tests.integration.marketdata.matrix import (
    POLICY,
    WARM_UP_MS,
    book_matches_exchange,
    matrix_recording,
)
from tests.integration.marketdata.replay import Replay, ReplayResult
from trader.marketdata.link import LinkFailureKind
from trader_domain.clock import NS_PER_MS
from trader_domain.market_quality import (
    DataState,
    GlobalState,
    InputKind,
    Reason,
    SymbolVerdict,
)
from trader_domain.order_book import BookState

SLEEP_AT_MS = 25_000
SLEEP_MS = 120_000
AFTER_MS = 38_000
READ_AGAIN_MS = 3_000
"""The proofs are read again within this long of the resume (the reader is told at once)."""
CLEAR_HOLD_S = 8
BEFORE = "before the resume"
AFTER = "a moment after the resume"
WATCHED = ("BTCUSD_PERP", "NVDAUSDT", "NAVERUSDT")


@dataclass(frozen=True, slots=True)
class Resume:
    """A replay with a resume in it."""

    kind: str
    result: ReplayResult
    at_ms: int
    """The replay time of the resume: the first sample after it is ``first_ms``."""
    first_ms: int


def _build(kind: str) -> Resume:
    recording = matrix_recording("weekend")
    gap = SLEEP_MS if kind != "port" else 0
    if gap:
        recording = recording.paused(SLEEP_AT_MS, gap)
    replay = Replay(
        recording,
        policy_overrides={**POLICY, "clear_hold_s": CLEAR_HOLD_S},
        until_ms=SLEEP_AT_MS + gap + AFTER_MS,
    )
    if kind == "wall":
        replay.at(SLEEP_AT_MS, "sleep", lambda r: r.rig.clock.step_utc_ns(SLEEP_MS * NS_PER_MS))
    elif kind == "loop":

        def starve(running: Replay) -> None:
            running.rig.clock.advance_ns(SLEEP_MS * NS_PER_MS)
            running.rig.waiter.release_due()

        replay.at(SLEEP_AT_MS, "starve", starve)
    else:

        def invalidate(running: Replay) -> None:
            running.rig.hub.invalidate_all("the PC resumed")

        replay.at(SLEEP_AT_MS, "invalidate", invalidate)
    replay.checkpoint(SLEEP_AT_MS - 100, BEFORE)
    replay.checkpoint(SLEEP_AT_MS + gap + READ_AGAIN_MS, AFTER)
    result = replay.run()
    return Resume(kind, result, SLEEP_AT_MS + gap, SLEEP_AT_MS + gap + 1_000 - gap % 1_000)


@cache
def resumed(kind: str) -> Resume:
    return _build(kind)


def scored(resume: Resume, second: int) -> dict[str, SymbolVerdict]:
    return {s: v for s, v in resume.result.trace.symbols[second].items() if not v.excluded}


def seconds_after(resume: Resume) -> list[int]:
    return [s for s in resume.result.trace.seconds if s >= resume.at_ms]


def noticed(resume: Resume) -> int:
    """The first sample at which the feed says UNKNOWN after the event: the hub has noticed it.

    The resume guard ticks once a second, so the hub notices within a second of the wake-up (the
    explicit ``invalidate_all`` is noticed at once).
    """
    found = next(
        s for s in seconds_after(resume) if resume.result.trace.feed[s].state is GlobalState.UNKNOWN
    )
    assert found - resume.at_ms <= 1_000, (resume.kind, found - resume.at_ms)
    return found


def test_before_the_resume_the_feed_is_good_and_every_gate_is_open() -> None:
    for kind in ("wall", "loop", "port"):
        resume = resumed(kind)
        before = [s for s in resume.result.trace.seconds if WARM_UP_MS <= s < SLEEP_AT_MS]
        assert before
        for second in before:
            assert all(v.gate_open for v in scored(resume, second).values())
            assert resume.result.trace.feed[second].state is GlobalState.OK


def test_right_after_the_resume_every_symbol_is_unknown_and_every_gate_is_shut() -> None:
    for kind in ("wall", "loop", "port"):
        resume = resumed(kind)
        first = noticed(resume)
        verdicts = scored(resume, first).values()
        assert verdicts
        for verdict in verdicts:
            assert verdict.state is DataState.UNKNOWN, (kind, verdict.symbol)
            assert not verdict.gate_open
        feed = resume.result.trace.feed[first]
        assert feed.state is GlobalState.UNKNOWN
        resume_input = next(i for i in feed.inputs if i.kind is InputKind.RESUME)
        assert resume_input.state is DataState.UNKNOWN
        # an explicit invalidation drops the published verdicts at once (the view answers "input
        # missing" until the next pass); the pass after it names the cause
        assert {Reason.RESYNC_PENDING, Reason.INPUT_MISSING} & set(resume_input.reasons)
    for kind in ("wall", "loop", "port"):
        resume = resumed(kind)
        named = [
            s
            for s in seconds_after(resume)
            for i in resume.result.trace.feed[s].inputs
            if i.kind is InputKind.RESUME and Reason.RESYNC_PENDING in i.reasons
        ]
        assert named, kind


def test_nothing_is_served_as_good_until_the_feed_is_proven_again() -> None:
    for kind in ("wall", "loop", "port"):
        resume = resumed(kind)
        trace = resume.result.trace
        first = noticed(resume)
        opened = next(
            (
                s
                for s in seconds_after(resume)
                if s > first and any(v.gate_open for v in scored(resume, s).values())
            ),
            None,
        )
        assert opened is not None, kind
        # the gates stayed shut from the moment the hub noticed until the first one opened, and that
        # took the links, the proofs and the books being proven again, not a single frame
        shut = [s for s in seconds_after(resume) if first <= s < opened]
        assert len(shut) >= 8, kind
        for second in shut:
            assert not any(v.gate_open for v in scored(resume, second).values()), (kind, second)
            assert trace.feed[second].state is not GlobalState.OK
        # and the feed was not called OK before the resume input was clear
        for second in seconds_after(resume):
            feed = trace.feed[second]
            if feed.state is GlobalState.OK:
                resume_input = next(i for i in feed.inputs if i.kind is InputKind.RESUME)
                assert resume_input.state is DataState.FRESH


def test_the_feed_is_trusted_again_after_the_repair() -> None:
    for kind in ("wall", "loop", "port"):
        resume = resumed(kind)
        last = resume.result.trace.seconds[-1]
        final = scored(resume, last)
        assert all(v.gate_open for v in final.values()), kind
        assert all(
            v.state in (DataState.FRESH, DataState.QUIET, DataState.LAGGING) for v in final.values()
        )
        feed = resume.result.trace.feed[last]
        assert feed.state in (GlobalState.OK, GlobalState.DEGRADED)
        resume_input = next(i for i in feed.inputs if i.kind is InputKind.RESUME)
        assert resume_input.state is DataState.FRESH


def test_every_book_was_rebuilt_and_is_the_exchanges_book_again() -> None:
    for kind in ("wall", "loop", "port"):
        resume = resumed(kind)
        states = {
            symbol: resume.result.trace.book_states(symbol, resume.at_ms) for symbol in WATCHED
        }
        for symbol, history in states.items():
            kinds = [state for _, state in history]
            assert any(state is not BookState.SYNCED for state in kinds), (kind, symbol)
            assert kinds[-1] in (BookState.SYNCED, BookState.SEEDED), (kind, symbol)
            assert book_matches_exchange(resume.result, symbol), (kind, symbol)
        sync = resume.result.diagnostics.sync
        assert sync.builds_started - sync.builds_completed == 0
        assert sync.builds_failed == 0


def test_the_resume_guard_ended_the_links_and_the_port_did_not() -> None:
    wall, loop, port = resumed("wall"), resumed("loop"), resumed("port")
    for resume, finding in ((wall, "CLOCK_STEP"), (loop, "LATE_TICK")):
        diagnostics = resume.result.diagnostics
        assert diagnostics.resumes == 1
        assert {link.generation for link in diagnostics.links} == {2}
        for link in diagnostics.links:
            assert link.last_failure is not None
            assert link.last_failure.kind is LinkFailureKind.RESUME
            assert finding in link.last_failure.detail
    diagnostics = port.result.diagnostics
    assert diagnostics.resumes == 0
    assert {link.generation for link in diagnostics.links} == {1}
    assert diagnostics.sync.books_restarted == len(WATCHED)


def test_the_store_was_invalidated_once_and_everything_was_read_again() -> None:
    for kind in ("wall", "loop", "port"):
        resume = resumed(kind)
        health = resume.result.rig.hub.health()
        assert health.counters.invalidations == 1, kind
        reconcile = resume.result.diagnostics.reconcile
        assert reconcile.seeded > 17, kind  # the symbols were seeded from REST again
        # and the REST proofs were not left to their schedule: both hosts were read at once
        before = resume.result.checkpoints[BEFORE].reconcile
        after = resume.result.checkpoints[AFTER].reconcile
        assert after.passes - before.passes >= 2, kind
        assert after.seeded > before.seeded, kind
        clock = resume.result.diagnostics.clock
        assert clock.rounds >= 2, kind  # the offset was measured again


def test_the_wall_clock_step_is_not_mistaken_for_a_lag_of_the_feed() -> None:
    """A sleep of two minutes must not read as a feed that is two minutes late: the frames after
    the resume are as late as they always were, and no abnormal latency is raised."""
    resume = resumed("wall")
    for second in seconds_after(resume):
        feed = resume.result.trace.feed[second]
        assert all(code.value != "NTC.ABNORMAL_LATENCY" for code in feed.ntc_codes), second
