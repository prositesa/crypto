"""The fault matrix of the acceptance suite (Phase 3, task T18): cases, runs, detection.

One ``FaultCase`` is one fault applied ONCE to a recording: which fault, to which symbol, from which
moment, and how long the replay runs. ``run_case`` plays it into the whole hub (cached: a replay is
deterministic, so the checks of several tests share one run) and ``detect`` states whether the hub
found it, by the signal that the design names for that fault:

* a missing, repeated, swapped or crossed depth event: the counters of the book synchroniser
  (``desyncs`` by reason, ``events_ignored_old``) and the state of the local book at a step of the
  replay (DESYNC between the event and the rebuild);
* a top quantity that is wrong with the ``pu`` chain intact: the top cross-check (TOP_MISMATCH);
* a deep level that is wrong: nothing (the known limit of the design: only the top is compared);
* a symbol whose streams stop while the exchange goes on: the REST proof (BOOK_TOP input GAP,
  ``REST_AHEAD``) within the next read and its grace;
* a socket that is cut: the CONNECTION input DISCONNECTED, then a new generation of the link and a
  rebuilt book;
* marks that stop: the MARK input STALE after ``data.max_age_ms.mark``;
* a mark moved by 120 bps: the PRICE input INVALID after its hold of 3 s, only LAGGING before it;
* a feed 3.5 s late: the feed NO_TRADE with ``NTC.ABNORMAL_LATENCY``.

The result of ``detect`` is what the aggregate test counts: undetected faults that are not the known
limit must be zero.
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import Any, Final

from tests.integration.marketdata import faults
from tests.integration.marketdata.faults import Fault
from tests.integration.marketdata.recording import (
    DSTREAM_PUBLIC,
    Recording,
    load_recording,
)
from tests.integration.marketdata.replay import Replay, ReplayResult
from tests.integration.marketdata.truth import Truth
from trader_domain.market_quality import (
    DataState,
    GlobalState,
    InputKind,
    NoTradeCode,
    SymbolVerdict,
)
from trader_domain.order_book import BookState

MATRIX_UNIVERSE: Final = (
    "BTCUSDT",
    "ETHUSDT",
    "BTCUSDC",
    "XAUUSDT",
    "NVDAUSDT",
    "NAVERUSDT",
    "TSLAUSDT",
    "BTCUSDT_261225",
    "ETHUSDT_261225",
    "币安人生USDT",
    "AGPUUSDT",
    "APLDUSDT",
    "BWETUSDT",
    "GAIBUSDT",
    "BTCUSD_PERP",
    "ETHUSD_PERP",
    "SOLUSD_PERP",
    "BTCUSD_261225",
)
"""The symbols of a matrix replay: the books under test, a reference of each family, three quiet
TradFi symbols, a symbol that is not trading and the Chinese-named one. Fewer symbols make a replay
cheap (the publisher judges every symbol once a second); the faults do not depend on the rest."""
POLICY: Final = {"verify_interval_s": 10}
"""REST proofs every 10 s instead of 60 s, so that a replay of 30 s holds several of them."""
WARM_UP_MS: Final = 9_000
"""From here on every symbol of a clean replay has a settled verdict (the books are in by 8 s)."""
BOOK_COMPARE_LEVELS: Final = 20
STEP_MS: Final = 100

NEXT_EVENT_MS: Final = 2_000
"""A book fault is seen at the next depth event, at most this long after the faulted one."""
TOP_CHECK_MS: Final = 6_000
"""The top cross-check needs two mismatches, which wait for tickers (grace 2 s each)."""
REBUILD_MS: Final = 4_000
"""A withdrawn book is usable again within this long (snapshot read 0.2 s, join on an event)."""
RECONNECT_MS: Final = 6_000
"""A cut link is live again and its book rebuilt within this long."""
MARK_STALE_MS: Final = 4_000
"""``data.max_age_ms.mark`` at the registry default."""
PROOF_WINDOW_MS: Final = 10_000 + 30_000 + 3_000
"""The next REST read (10 s) + the grace of the throttled stream (30 s since the hardening findings
H1-01 and H4-F2: the captures show it catching up after up to 14.4 s) + three publisher passes."""
PROOF_GRACE_MS: Final = 2_000
"""``data.verify_grace_ms`` at the registry default: a REST row ahead of a real-time stream."""
PROOF_GRACE_THROTTLED_MS: Final = 30_000
"""``data.verify_grace_throttled_ms``: the same for the all-symbol ``!bookTicker`` stream."""
PRICE_HOLD_MS: Final = 3_000
"""``data.enter_hold_ms.dev`` at the registry default."""
LATENCY_WINDOW_MS: Final = 14_000
"""A lag fault shows as NO_TRADE within this long of its start: the p95 needs 5 percent of the 30 s
window, then the hold of 5 s."""


@dataclass(frozen=True, slots=True)
class FaultCase:
    """One fault applied once: the key of the case, what, to whom, from when, until when."""

    key: str
    kind: str
    recording: str
    victim: str
    onset_ms: int
    until_ms: int
    known_limit: bool = False
    link: str | None = None
    """For a cut socket: the link that is cut."""


CASES: Final = (
    FaultCase("drop/NVDAUSDT", "drop", "weekend", "NVDAUSDT", 9_000, 15_000),
    FaultCase("repeat/NVDAUSDT", "repeat", "weekend", "NVDAUSDT", 9_000, 15_000),
    FaultCase("swap/NVDAUSDT", "swap", "weekend", "NVDAUSDT", 9_000, 15_000),
    FaultCase("corrupt_top/NVDAUSDT", "corrupt_top", "weekend", "NVDAUSDT", 9_000, 20_000),
    FaultCase(
        "corrupt_deep/NVDAUSDT",
        "corrupt_deep",
        "weekend",
        "NVDAUSDT",
        9_000,
        20_000,
        known_limit=True,
    ),
    FaultCase("crossed_book/NVDAUSDT", "crossed_book", "weekend", "NVDAUSDT", 9_000, 15_000),
    FaultCase("crossed_ticker/NVDAUSDT", "crossed_ticker", "weekend", "NVDAUSDT", 9_000, 15_000),
    FaultCase("stop/ETHUSDT", "stop", "weekend", "ETHUSDT", 10_000, 56_000),
    FaultCase(
        "cut/BTCUSD_PERP", "cut", "weekend", "BTCUSD_PERP", 10_000, 22_000, link=DSTREAM_PUBLIC
    ),
    FaultCase("freeze/ETHUSDT", "freeze", "weekend", "ETHUSDT", 10_000, 18_000),
    FaultCase("shift_fail/ETHUSDT", "shift_fail", "weekend", "ETHUSDT", 10_000, 18_000),
    FaultCase("shift_warn/ETHUSDT", "shift_warn", "weekend", "ETHUSDT", 10_000, 18_000),
    FaultCase("late/ETHUSDT", "late", "weekend", "ETHUSDT", 10_000, 24_000),
    FaultCase("drop/BTCUSD_PERP", "drop", "weekend", "BTCUSD_PERP", 9_000, 15_000),
    FaultCase("corrupt_top/BTCUSD_PERP", "corrupt_top", "weekend", "BTCUSD_PERP", 9_000, 20_000),
    FaultCase("corrupt_top/BTCUSDT", "corrupt_top", "usdm", "BTCUSDT", 8_000, 16_000),
)
CASE_BY_KEY: Final = {case.key: case for case in CASES}


@cache
def matrix_recording(name: str) -> Recording:
    """A recording reduced to ``MATRIX_UNIVERSE``."""
    return load_recording(name).restricted(MATRIX_UNIVERSE)


@cache
def matrix_truth(name: str) -> Truth:
    """The exchange of a matrix recording (its book scans choose the events of the faults)."""
    recording = matrix_recording(name)
    return Replay(recording).rest.truth


@dataclass(frozen=True, slots=True)
class CaseRun:
    """A finished replay of one case with the fault it carried."""

    case: FaultCase
    recording: Recording
    fault: Fault
    result: ReplayResult


def build_fault(case: FaultCase, recording: Recording, truth: Truth) -> Fault:
    """The fault of a case, built from the recording (and its truth, to choose the event)."""
    kind, victim, onset = case.kind, case.victim, case.onset_ms
    builders: dict[str, Callable[[], Fault]] = {
        "drop": lambda: faults.drop_event(recording, victim, onset),
        "repeat": lambda: faults.repeat_event(recording, victim, onset),
        "swap": lambda: faults.swap_events(recording, victim, onset),
        "corrupt_top": lambda: faults.corrupt_top(recording, truth, victim, onset),
        "corrupt_deep": lambda: faults.corrupt_deep(recording, truth, victim, onset, case.until_ms),
        "crossed_book": lambda: faults.crossed_book(recording, truth, victim, onset),
        "crossed_ticker": lambda: faults.crossed_ticker(recording, victim, onset),
        "stop": lambda: faults.stop_symbol(recording, victim, onset),
        "freeze": lambda: faults.freeze_marks(recording, victim, onset),
        "shift_fail": lambda: faults.shift_marks(recording, victim, onset, 3_100, "shift_fail"),
        "shift_warn": lambda: faults.shift_marks(recording, victim, onset, 2_900, "shift_warn"),
        "late": lambda: faults.late_events(recording, onset, 5_000),
    }
    if kind == "cut":
        assert case.link is not None
        return faults.cut_socket(recording, case.link, onset)
    return builders[kind]()


@cache
def run_case(key: str) -> CaseRun:
    """Play one case of the matrix into the hub (cached)."""
    case = CASE_BY_KEY[key]
    recording = matrix_recording(case.recording)
    fault = build_fault(case, recording, matrix_truth(case.recording))
    replay = Replay(recording, frames=fault.frames, policy_overrides=POLICY, until_ms=case.until_ms)
    fault.setup(replay)
    return CaseRun(case, recording, fault, replay.run())


@cache
def clean_run(name: str, until_ms: int) -> ReplayResult:
    """The same replay without a fault (what the matrix runs are compared with)."""
    recording = matrix_recording(name)
    return Replay(recording, policy_overrides=POLICY, until_ms=until_ms).run()


# ---------------------------------------------------------------------------------------------
# Reading a run
# ---------------------------------------------------------------------------------------------


def desyncs(run: CaseRun) -> dict[str, int]:
    """The book withdrawals of the run by reason."""
    return dict(run.result.diagnostics.sync.desyncs)


def first_book_state(
    run: CaseRun, state: BookState, since_ms: int, until_ms: int | None = None
) -> int | None:
    """The first step at which the victim's book was in ``state`` in a span, or None."""
    for when, found in run.result.trace.book_states(run.case.victim, since_ms, until_ms):
        if found is state:
            return when
    return None


def book_is_back(run: CaseRun, after_ms: int, within_ms: int) -> bool:
    """True when the victim's book is SYNCED at the end, usable again within ``within_ms``."""
    states = run.result.trace.book_states(run.case.victim, after_ms)
    usable = next((when for when, found in states if found is BookState.SYNCED), None)
    return (
        usable is not None and usable - after_ms <= within_ms and states[-1][1] is BookState.SYNCED
    )


def book_matches_exchange(
    result: ReplayResult, symbol: str, levels: int = BOOK_COMPARE_LEVELS
) -> bool:
    """True when the local book of ``symbol`` at its last update id is the exchange's book there."""
    held = result.books.get(symbol)
    if held is None:
        return False
    book = result.rest.truth.fresh_book(symbol)
    book.advance_to_update(held.last_update_id)
    exchange = book.view(levels)
    return (
        exchange is not None
        and book.last_update_id == held.last_update_id
        and held.bids[:levels] == exchange.bids
        and held.asks[:levels] == exchange.asks
    )


def book_equals_truth(run: CaseRun, levels: int = BOOK_COMPARE_LEVELS) -> bool:
    """True when the victim's local book at its last update id is the exchange's book there."""
    return book_matches_exchange(run.result, run.case.victim, levels)


def verdict_input(verdict: SymbolVerdict, kind: InputKind) -> Any:
    """The input of a verdict of the given kind (None when the symbol has no such input)."""
    return next((item for item in verdict.inputs if item.kind is kind), None)


def first_input_state(
    run: CaseRun, kind: InputKind, state: DataState, since_ms: int, symbol: str | None = None
) -> int | None:
    """The first sample from ``since_ms`` at which an input of the victim had ``state``, or None."""
    name = symbol or run.case.victim
    for when, verdict in run.result.trace.of(name, since_ms):
        item = verdict_input(verdict, kind)
        if item is not None and item.state is state:
            return when
    return None


def collateral(run: CaseRun, *, threshold: DataState = DataState.STALE) -> dict[str, DataState]:
    """The worst state of every OTHER symbol after the warm-up when it reached ``threshold``."""
    worst: dict[str, DataState] = {}
    trace = run.result.trace
    for second in trace.seconds:
        if second < WARM_UP_MS:
            continue
        for symbol, verdict in trace.symbols[second].items():
            if symbol == run.case.victim or verdict.excluded:
                continue
            if verdict.state.rank >= threshold.rank:
                previous = worst.get(symbol)
                if previous is None or verdict.state.rank > previous.rank:
                    worst[symbol] = verdict.state
    return worst


@dataclass(frozen=True, slots=True)
class Detection:
    """Whether the hub found a fault, when, and by which signal."""

    detected: bool
    at_ms: int | None
    signal: str


NOT_DETECTED: Final = Detection(detected=False, at_ms=None, signal="nothing")


def detect(run: CaseRun) -> Detection:
    """The detection of one case by the signal that the design names (see the module docstring)."""
    return DETECTORS[run.case.kind](run, run.fault.facts["onset_ms"])


def _detect_book(reason: str, within_ms: int) -> Callable[[CaseRun, int], Detection]:
    def check(run: CaseRun, onset: int) -> Detection:
        seen = first_book_state(run, BookState.DESYNC, onset, onset + within_ms)
        counted = desyncs(run).get(reason, 0) == 1
        if seen is None or not counted:
            return NOT_DETECTED
        return Detection(detected=True, at_ms=seen, signal=f"{reason} withdrew the book")

    return check


def _detect_repeat(run: CaseRun, onset: int) -> Detection:
    """A repeated event is IGNORED_OLD and changes nothing: the signal is the counter."""
    counters = run.result.diagnostics.sync
    states = {state for _, state in run.result.trace.book_states(run.case.victim, WARM_UP_MS)}
    clean = not counters.desyncs and states == {BookState.SYNCED}
    if counters.events_ignored_old == 1 and clean:
        return Detection(detected=True, at_ms=onset, signal="IGNORED_OLD, no change")
    return NOT_DETECTED


def _detect_deep(run: CaseRun, onset: int) -> Detection:
    """A deep level is not checked: anything the hub says would be a detection."""
    if desyncs(run) or run.result.diagnostics.reconcile.mismatches:
        return Detection(detected=True, at_ms=onset, signal="a desync")
    return NOT_DETECTED


def _detect_crossed_ticker(run: CaseRun, onset: int) -> Detection:
    seen = first_input_state(run, InputKind.PRICE, DataState.CROSSED, onset)
    if seen is not None and seen - onset <= NEXT_EVENT_MS:
        return Detection(detected=True, at_ms=seen, signal="PRICE CROSSED")
    return NOT_DETECTED


def _detect_stop(run: CaseRun, onset: int) -> Detection:
    seen = first_input_state(run, InputKind.BOOK_TOP, DataState.GAP, onset)
    counters = run.result.diagnostics.reconcile
    if seen is not None and seen - onset <= PROOF_WINDOW_MS and counters.gaps >= 1:
        return Detection(detected=True, at_ms=seen, signal="BOOK_TOP GAP (REST ahead)")
    return NOT_DETECTED


def _detect_cut(run: CaseRun, onset: int) -> Detection:
    victim = run.case.victim
    seen = first_input_state(run, InputKind.CONNECTION, DataState.DISCONNECTED, onset)
    link = next(
        (item for item in run.result.diagnostics.links if item.connection_id == run.case.link), None
    )
    again = book_is_back(run, onset, RECONNECT_MS + 2_000)
    if (
        seen is not None
        and seen - onset <= NEXT_EVENT_MS
        and link is not None
        and link.generation == 2
        and again
        and victim in run.result.books
    ):
        return Detection(
            detected=True,
            at_ms=seen,
            signal="CONNECTION DISCONNECTED, new generation, book rebuilt",
        )
    return NOT_DETECTED


def _detect_freeze(run: CaseRun, onset: int) -> Detection:
    last_row = run.fault.facts["last_row_ms"]
    seen = first_input_state(run, InputKind.MARK, DataState.STALE, onset)
    if seen is not None and MARK_STALE_MS < seen - last_row <= MARK_STALE_MS + 3_000:
        return Detection(detected=True, at_ms=seen, signal="MARK STALE (HEARTBEAT_MISSING)")
    return NOT_DETECTED


def _detect_shift_fail(run: CaseRun, onset: int) -> Detection:
    seen = first_input_state(run, InputKind.PRICE, DataState.INVALID, onset)
    if seen is not None and PRICE_HOLD_MS <= seen - onset <= PRICE_HOLD_MS + 3_000:
        return Detection(detected=True, at_ms=seen, signal="PRICE INVALID after the hold")
    return NOT_DETECTED


def _detect_shift_warn(run: CaseRun, onset: int) -> Detection:
    """2.9 s is a warning only: LAGGING with the hold pending, never INVALID."""
    invalid = first_input_state(run, InputKind.PRICE, DataState.INVALID, onset)
    lagging = first_input_state(run, InputKind.PRICE, DataState.LAGGING, onset)
    if invalid is None and lagging is not None:
        return Detection(detected=True, at_ms=lagging, signal="PRICE LAGGING (hold pending)")
    return NOT_DETECTED


def _detect_late(run: CaseRun, onset: int) -> Detection:
    trace = run.result.trace
    for second in trace.seconds:
        if second < onset:
            continue
        feed = trace.feed[second]
        if feed.state is GlobalState.NO_TRADE and NoTradeCode.ABNORMAL_LATENCY in feed.ntc_codes:
            if second - onset <= LATENCY_WINDOW_MS:
                return Detection(
                    detected=True, at_ms=second, signal="feed NO_TRADE, NTC.ABNORMAL_LATENCY"
                )
            break
    return NOT_DETECTED


DETECTORS: Final[dict[str, Callable[[CaseRun, int], Detection]]] = {
    "drop": _detect_book("GAP", NEXT_EVENT_MS),
    "repeat": _detect_repeat,
    "swap": _detect_book("GAP", NEXT_EVENT_MS),
    "corrupt_top": _detect_book("TOP_MISMATCH", TOP_CHECK_MS),
    "corrupt_deep": _detect_deep,
    "crossed_book": _detect_book("CROSSED", NEXT_EVENT_MS),
    "crossed_ticker": _detect_crossed_ticker,
    "stop": _detect_stop,
    "cut": _detect_cut,
    "freeze": _detect_freeze,
    "shift_fail": _detect_shift_fail,
    "shift_warn": _detect_shift_warn,
    "late": _detect_late,
}
