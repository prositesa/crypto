"""The recorded session played into the whole hub without a fault (Phase 3, task T18, a and b).

A healthy market must not make the hub cry wolf. The recording is 78 s of the real feed of
2026-10-10 (a quiet Saturday): 109 symbols of the four families (the 32 TradFi symbols that never
sent a row on ``!bookTicker`` in the window, the symbols that sent a few rows and fell silent, the
busy ones, the quarterlies, the COIN-M contracts, a SETTLING and a PENDING_TRADING symbol, five
Chinese-named ones among the rest), the mark price arrays with their 8 ghost symbols, the books of
NVDAUSDT, NAVERUSDT and BTCUSD_PERP and the REST snapshots that were taken beside them.

* Replay (a), the hub as it ships: no symbol is ever STALE, GAP, DESYNC, CROSSED, INVALID or
  DISCONNECTED; after the warm-up none is UNKNOWN; no book is withdrawn; no link reconnects.
* Replay (a) again with the silence limit scaled to the recording: the registry default of
  ``data.silence_cap_s`` is 180 s and the recording is 78 s long, so a symbol can only be QUIET in a
  recording this short when the cap is shorter; with 30 s (and the proofs every 10 s, the same ratio
  as 180 s and 60 s) the symbols that are silent become QUIET, each on the strength of a REST proof,
  and none of them is ever STALE.
* Replay (b): the same, with the REST proofs taken away. A silence that nothing proves is not called
  quiet: a symbol that sent a row and then fell silent is STALE, a symbol that never sent one is
  UNKNOWN (it has no book top), and no symbol is QUIET. (The plan said STALE for all of them; a
  symbol without any row has nothing that could be stale, and UNKNOWN is just as closed.)
"""

from dataclasses import dataclass
from functools import cache

from tests.integration.marketdata.recording import (
    ALL_BOOK_TICKER,
    TICKER_SUFFIX,
    Recording,
    load_recording,
)
from tests.integration.marketdata.replay import Replay, ReplayResult
from trader_domain.contract_family import ContractFamily, SessionGroup
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.market_quality import (
    DataState,
    GlobalState,
    InputKind,
    InputVerdict,
    Reason,
    SymbolVerdict,
)
from trader_domain.order_book import BookState

WARM_UP_MS = 9_000
FORBIDDEN = frozenset(
    {
        DataState.STALE,
        DataState.GAP,
        DataState.DESYNC,
        DataState.CROSSED,
        DataState.INVALID,
        DataState.DISCONNECTED,
    }
)
SCALED = {"silence_cap_s": 30, "verify_interval_s": 10}
"""180 s and 60 s of the registry, in the ratio of the recording: a silence cap of 30 s, a proof
every 10 s (the proof must come inside the cap, as it does at the registry defaults)."""
CAP_MS = 30_000
MARGIN_MS = 12_000
"""A symbol whose last row is this much older than the cap at the end is surely silent."""


@cache
def shipped() -> ReplayResult:
    """The recording played into the hub with the registry defaults."""
    return Replay(load_recording("weekend")).run()


SCALED_UNTIL_MS = 60_000
"""The scaled replays run for 60 s: the silent symbols are quiet from the 31st second on."""


@cache
def scaled() -> ReplayResult:
    """The recording with the silence cap and the proof interval scaled to its length."""
    return Replay(
        load_recording("weekend"), policy_overrides=SCALED, until_ms=SCALED_UNTIL_MS
    ).run()


@cache
def without_proofs() -> ReplayResult:
    """The scaled replay with the REST ``bookTicker`` read failing from the start."""
    replay = Replay(load_recording("weekend"), policy_overrides=SCALED, until_ms=SCALED_UNTIL_MS)
    replay.rest.broken["book_tickers"] = MarketRestError(MarketRestFault.TIMEOUT, "no proof")
    return replay.run()


@dataclass(frozen=True, slots=True)
class Silence:
    """Which scored symbols sent a row on a book top stream, and when the book top last CHANGED
    (a row with the update id of the one before it is a repeat, not a change: the all-symbol stream
    repeats unchanged rows of the quiet TradFi symbols)."""

    last_row_ms: dict[str, int]
    longest_gap_ms: dict[str, int]
    scored: frozenset[str]
    families: dict[str, ContractFamily]

    @property
    def never_spoke(self) -> frozenset[str]:
        """Scored symbols that sent no row on ``!bookTicker`` or ``bookTicker`` in the window."""
        return self.scored - frozenset(self.last_row_ms)

    def silent_since(self, end_ms: int, longer_than_ms: int) -> frozenset[str]:
        """Scored symbols that sent a row, but none in the last ``longer_than_ms`` of the replay."""
        return frozenset(
            symbol
            for symbol, last in self.last_row_ms.items()
            if symbol in self.scored and end_ms - last > longer_than_ms
        )


def silence_of(recording: Recording, result: ReplayResult) -> Silence:
    """Read the silence off the recording itself (not off the hub)."""
    last: dict[str, int] = {}
    gaps: dict[str, int] = {}
    newest: dict[str, int] = {}
    for frame in recording.frames:
        if frame.stream == ALL_BOOK_TICKER or frame.stream.endswith(TICKER_SUFFIX):
            symbol = frame.symbol
            assert symbol is not None
            if frame.data["u"] > newest.get(symbol, -1):
                newest[symbol] = frame.data["u"]
                gaps[symbol] = max(gaps.get(symbol, 0), frame.t_ms - last.get(symbol, frame.t_ms))
                last[symbol] = frame.t_ms
    final = result.trace.symbols[result.trace.seconds[-1]]
    scored = frozenset(symbol for symbol, verdict in final.items() if not verdict.excluded)
    return Silence(last, gaps, scored, {symbol: final[symbol].family for symbol in scored})


def states_after_warm_up(result: ReplayResult) -> list[tuple[int, str, SymbolVerdict]]:
    found = []
    for second in result.trace.seconds:
        if second < WARM_UP_MS:
            continue
        for symbol, verdict in result.trace.symbols[second].items():
            if not verdict.excluded:
                found.append((second, symbol, verdict))
    return found


def input_of(verdict: SymbolVerdict, kind: InputKind) -> InputVerdict:
    return next(item for item in verdict.inputs if item.kind is kind)


# --- (a) the hub as it ships ---------------------------------------------------------------------


def test_the_recording_is_the_one_of_the_plan() -> None:
    recording = load_recording("weekend")
    result = shipped()
    silence = silence_of(recording, result)
    assert len(silence.scored) == 93  # 97 listed, 4 of them not TRADING
    tradifi = {s for s, f in silence.families.items() if f is ContractFamily.TRADIFI_PERPETUAL}
    quiet_tradifi = silence.never_spoke & tradifi
    # 32 TradFi symbols sent no row in the 90 s of the capture (the plan counted 19 in a window of
    # 78 s of another capture)
    assert len(quiet_tradifi) == 32
    assert recording.window_ms == 78_000
    assert set(silence.families.values()) >= {
        ContractFamily.CRYPTO_PERPETUAL,
        ContractFamily.QUARTERLY_DELIVERY,
        ContractFamily.TRADIFI_PERPETUAL,
        ContractFamily.COIN_M_PERPETUAL,
        ContractFamily.COIN_M_DELIVERY,
    }


def test_no_symbol_is_ever_stale_gapped_desynced_crossed_invalid_or_disconnected() -> None:
    result = shipped()
    for second in result.trace.seconds:
        for symbol, verdict in result.trace.symbols[second].items():
            assert verdict.state not in FORBIDDEN, (second, symbol, verdict.state)


def test_after_the_warm_up_every_symbol_is_fresh_and_its_gate_is_open() -> None:
    for second, symbol, verdict in states_after_warm_up(shipped()):
        assert verdict.state in (DataState.FRESH, DataState.QUIET, DataState.LAGGING), (
            second,
            symbol,
            verdict.state,
        )
        assert verdict.gate_open, (second, symbol)


def test_the_feed_is_ok_after_the_warm_up_and_nothing_crashed() -> None:
    result = shipped()
    for second in result.trace.seconds:
        if second >= WARM_UP_MS:
            feed = result.trace.feed[second]
            assert feed.state is GlobalState.OK, (second, feed.state, feed.ntc_codes)
    diagnostics = result.diagnostics
    assert diagnostics.crash_count == 0, diagnostics.crash_samples
    assert diagnostics.leaked_tasks == 0
    assert diagnostics.resumes == 0


def test_no_book_is_withdrawn_and_no_link_reconnects() -> None:
    result = shipped()
    diagnostics = result.diagnostics
    assert diagnostics.sync.desyncs == {}
    assert diagnostics.sync.links_lost == 0
    assert diagnostics.sync.builds_started == diagnostics.sync.builds_completed == 3
    assert {link.generation for link in diagnostics.links} == {1}
    for symbol in ("NVDAUSDT", "NAVERUSDT", "BTCUSD_PERP"):
        states = {state for _, state in result.trace.book_states(symbol)}
        assert BookState.DESYNC not in states
        assert BookState.SYNCED in states
        view = result.books[symbol]
        assert view.state in (BookState.SYNCED, BookState.SEEDED)
    counters = diagnostics.reconcile
    assert counters.gaps == counters.mismatches == counters.books_behind == 0


def test_the_captured_snapshots_joined_the_captured_events_and_nothing_was_derived() -> None:
    rest = shipped().rest
    served = {symbol for symbol, _ in rest.captured_served}
    assert served == {"NVDAUSDT", "NAVERUSDT", "BTCUSD_PERP"}
    assert rest.derived_served == []


def test_the_ghost_rows_and_the_expired_rows_are_counted_and_dropped() -> None:
    result = shipped()
    assert set(result.ghost_samples) <= set(load_recording("weekend").ghosts)
    assert len(result.ghost_samples) == 8  # the first ten names are kept, there are eight
    counters = result.rig.hub.health().counters
    assert counters.ghost_rows >= 8
    reconcile = result.diagnostics.reconcile
    assert reconcile.passes >= 1
    assert reconcile.rows_unlisted > 0  # the expired delivery contracts of the bulk read
    assert reconcile.rows_rejected == 0


def test_with_the_registry_defaults_a_silence_of_78_s_is_not_yet_a_question() -> None:
    """The adaptive limit of a slow symbol is the cap, 180 s: nobody is called quiet in 78 s."""
    result = shipped()
    recording = load_recording("weekend")
    silence = silence_of(recording, result)
    last = result.trace.symbols[result.trace.seconds[-1]]
    assert not [s for s, v in last.items() if v.state is DataState.QUIET]
    for symbol in silence.never_spoke:
        item = input_of(last[symbol], InputKind.BOOK_TOP)
        assert item.state is DataState.FRESH, symbol  # seeded from REST, within its 180 s


# --- (a) with the silence limit scaled to the recording ------------------------------------------


def test_scaled_no_symbol_is_ever_stale_gapped_desynced_crossed_invalid_or_disconnected() -> None:
    result = scaled()
    for second in result.trace.seconds:
        for symbol, verdict in result.trace.symbols[second].items():
            assert verdict.state not in FORBIDDEN, (second, symbol, verdict.state)
    for second, symbol, verdict in states_after_warm_up(result):
        assert verdict.state in (DataState.FRESH, DataState.QUIET, DataState.LAGGING)
        assert verdict.gate_open, (second, symbol)
        assert result.trace.feed[second].state is GlobalState.OK


def test_scaled_the_quiet_tradifi_symbols_become_quiet_with_the_proof_and_never_stale() -> None:
    result = scaled()
    recording = load_recording("weekend")
    silence = silence_of(recording, result)
    tradifi = {s for s, f in silence.families.items() if f is ContractFamily.TRADIFI_PERPETUAL}
    quiet_tradifi = silence.never_spoke & tradifi
    assert len(quiet_tradifi) == 32
    end = result.trace.seconds[-1]
    for symbol in quiet_tradifi:
        history = [v for _, v in result.trace.of(symbol, WARM_UP_MS)]
        assert all(v.state.rank <= DataState.QUIET.rank for v in history), symbol
        verdict = result.trace.symbols[end][symbol]
        assert verdict.state is DataState.QUIET, symbol
        item = input_of(verdict, InputKind.BOOK_TOP)
        # every TradFi market was closed that Saturday; a symbol with no market group (a pre-IPO
        # contract) has no session to name: it is QUIET for the proof alone
        named = (
            Reason.CONFIRMED_UNCHANGED
            if verdict.session_group is SessionGroup.NONE
            else Reason.SESSION_CLOSED
        )
        assert item.reasons == (named,), symbol
        assert verdict.gate_open


def test_scaled_every_quiet_symbol_has_a_rest_proof_and_every_long_silence_is_quiet() -> None:
    result = scaled()
    recording = load_recording("weekend")
    silence = silence_of(recording, result)
    end = result.trace.seconds[-1]
    final = result.trace.symbols[end]
    quiet = {s for s, v in final.items() if v.state is DataState.QUIET}
    sure = silence.never_spoke | silence.silent_since(end, CAP_MS + MARGIN_MS)
    assert sure <= quiet, sorted(sure - quiet)
    for symbol in quiet:
        item = input_of(final[symbol], InputKind.BOOK_TOP)
        assert dict(item.evidence).get("proof_age_ms") is not None, symbol  # QUIET is PROVEN
        assert item.reasons[0] in (Reason.SESSION_CLOSED, Reason.CONFIRMED_UNCHANGED)
    # a symbol that changed in the last 5 s is trusted (QUIET is shown for up to the clear hold of
    # 30 s
    # after a symbol has woken up, FRESH and QUIET are both PASS)
    active = {
        s for s, last in silence.last_row_ms.items() if s in silence.scored and end - last <= 5_000
    }
    assert active
    assert all(
        final[s].gate_open and final[s].state in (DataState.FRESH, DataState.QUIET) for s in active
    )


def test_scaled_a_crypto_symbol_is_quiet_for_the_proof_not_for_the_market_session() -> None:
    result = scaled()
    recording = load_recording("weekend")
    silence = silence_of(recording, result)
    end = result.trace.seconds[-1]
    final = result.trace.symbols[end]
    crypto_quiet = [
        s
        for s, v in final.items()
        if v.state is DataState.QUIET
        and silence.families[s] is not ContractFamily.TRADIFI_PERPETUAL
    ]
    assert crypto_quiet
    for symbol in crypto_quiet:
        assert Reason.CONFIRMED_UNCHANGED in input_of(final[symbol], InputKind.BOOK_TOP).reasons


def test_scaled_the_proofs_were_taken_and_agreed_with_the_stream() -> None:
    counters = scaled().diagnostics.reconcile
    assert counters.passes >= 10  # two hosts every 10 s for 64 s
    assert counters.gaps == counters.mismatches == 0
    assert counters.failures == {}
    assert counters.seeded == 93  # every scored symbol was seeded by the first read


WARM_RATE = {"activity_window_s": 10}
"""The rate average of ``data.activity_window_s`` (300 s) is only about a quarter warm after the
78 s of the recording, so the adaptive silence limits are about four times too long; with 10 s it
is warm inside the recording, as the shipped one is after about ten minutes of a real day."""


@cache
def warm() -> ReplayResult:
    """The recording with the activity rate warm (hardening finding H4-F1)."""
    return Replay(load_recording("weekend"), policy_overrides=WARM_RATE).run()


def test_with_a_warm_activity_rate_no_book_top_is_stale_and_no_gate_closes() -> None:
    """Hardening finding H4-F1: real-time tops arrive in bursts. With a warm rate the limit of
    rule MD-11 is short and a burst's pause passes it; before the fix BTCUSD_PERP showed its book
    top STALE and its gate closed for 28 of 59 s of this recording. A silence beyond the limit
    now asks for an early proof (decision D10) and stays FRESH while it comes."""
    result = warm()
    judged = 0
    for second, symbol, verdict in states_after_warm_up(result):
        top = input_of(verdict, InputKind.BOOK_TOP)
        assert top.state not in FORBIDDEN, (second, symbol, top.state, top.evidence)
        assert verdict.gate_open, (second, symbol)
        judged += symbol == "BTCUSD_PERP"
    assert judged >= 60
    assert result.diagnostics.reconcile.early_proofs_asked >= 1  # the bursts did ask
    assert result.diagnostics.reconcile.gaps == 0


# --- (b) the same recording with the proofs removed ----------------------------------------------


def test_without_proofs_no_silence_is_called_quiet() -> None:
    result = without_proofs()
    for second in result.trace.seconds:
        for verdict in result.trace.symbols[second].values():
            assert verdict.state is not DataState.QUIET
    assert result.diagnostics.reconcile.passes == 0
    assert result.diagnostics.reconcile.passes_failed >= 10


def test_without_proofs_the_silent_symbols_are_stale_and_the_ones_without_a_row_unknown() -> None:
    result = without_proofs()
    recording = load_recording("weekend")
    silence = silence_of(recording, result)
    end = result.trace.seconds[-1]
    final = result.trace.symbols[end]
    stale = silence.silent_since(end, CAP_MS + 5_000)
    assert len(stale) >= 3
    for symbol in stale:
        item = input_of(final[symbol], InputKind.BOOK_TOP)
        assert item.state is DataState.STALE, symbol
        assert item.reasons == (Reason.UNVERIFIED_SILENCE,)
        assert not final[symbol].gate_open
    assert len(silence.never_spoke) >= 32
    for symbol in silence.never_spoke:
        item = input_of(final[symbol], InputKind.BOOK_TOP)
        assert item.state is DataState.UNKNOWN, symbol
        assert item.reasons == (Reason.AWAITING_FIRST_ROW,)
        assert not final[symbol].gate_open


def test_without_proofs_the_symbols_that_are_still_talking_stay_fresh() -> None:
    result = without_proofs()
    recording = load_recording("weekend")
    silence = silence_of(recording, result)
    end = result.trace.seconds[-1]
    final = result.trace.symbols[end]
    talking = {
        s
        for s, last in silence.last_row_ms.items()
        if s in silence.scored and end - last <= 5_000 and silence.longest_gap_ms[s] <= CAP_MS // 2
    }
    assert talking
    for symbol in talking:
        assert final[symbol].state is DataState.FRESH, symbol
    # so many symbols without proof or row are a feed fault, not a market: the feed says so
    assert result.trace.feed[end].state in (GlobalState.DEGRADED, GlobalState.NO_TRADE)
