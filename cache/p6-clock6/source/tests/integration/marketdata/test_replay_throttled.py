"""A healthy throttled feed is never a GAP, on the captured wire (task T18 replays, finding H1-01).

The REST ``bookTicker`` row carries the update id of the real-time stream (decision D12), and the
all-symbol ``!bookTicker`` sends a symbol only now and then: a REST read can be AHEAD of a top that
only ``!bookTicker`` feeds, and that is no gap. In the capture ``ws-streams/w1_public_ctl`` the
throttled stream reached a REST read only after up to 9.05 s (TSLAUSDT); with the 8 s grace of D12
the real hub called that healthy symbol a GAP (REST_AHEAD), held it for ``data.clear_hold_s`` and
closed its gate (the reviewer's replays, with the reads placed every 10 s from 6.75 s and from 4.7 s
into the capture). These replays are those (``throttled.py``): nothing is faulted, every captured
frame of ``!bookTicker`` is delivered, the hub watches no symbol, and the exchange answers its REST
reads from the real-time rows of TSLAUSDT, XAUUSDT and BTCUSD_PERP, which the hub never receives.
``data.verify_interval_s`` 10 only places the reads: the default of 60 s lands on such a moment in a
few percent of its passes.
"""

from functools import cache
from typing import Final

import pytest

from tests.integration.marketdata.recording import ALL_BOOK_TICKER, FSTREAM_PUBLIC, TICKER_SUFFIX
from tests.integration.marketdata.replay import Replay, ReplayResult
from tests.integration.marketdata.throttled import realtime_symbols, throttled_recording
from trader_domain.contract_family import ContractVenue
from trader_domain.market_quality import DataState, InputKind, Reason

SHIFTS_MS: Final = (6_750, 4_700)
"""Where the replay starts in the capture: the reads then fall where the reviewer saw the GAPs."""
NOT_TRADING: Final = "GAIBUSDT"
"""A listed symbol that is PENDING_TRADING: the watch set refuses it, so no symbol is watched (the
default reference set would subscribe the real-time streams the exchange answers from)."""
OLD_GRACE_MS: Final = 8_000
"""``data.verify_grace_throttled_ms`` of decision D12 before the fix."""
WARM_UP_MS: Final = 9_000
FAULTS: Final = frozenset({DataState.GAP, DataState.DESYNC})


@cache
def replayed(shift_ms: int) -> ReplayResult:
    return Replay(
        throttled_recording(shift_ms),
        watch=(NOT_TRADING,),
        policy_overrides={"verify_interval_s": 10},
    ).run()


def catch_ups_ms(result: ReplayResult, symbol: str, venue: ContractVenue) -> list[int | None]:
    """For every read of ``venue`` whose REST row of ``symbol`` was ahead of the ``!bookTicker``
    rows delivered by then: how long after the read the throttled stream reached it (None: not in
    the window). Read off the recording and the exchange's answers, not off the hub."""
    rows = [
        (frame.t_ms, frame.data["u"])
        for frame in result.rest.recording.frames
        if frame.stream == ALL_BOOK_TICKER and frame.symbol == symbol
    ]
    clock = result.rig.clock
    utc_minus_mono = clock.now_utc_ns() - clock.monotonic_ns()
    origin = result.rest.recording.origin_utc_ms
    found: list[int | None] = []
    for call in result.rest.calls:
        if call.name != "book_tickers" or call.argument is not venue:
            continue
        read_ms = result.rest.exchange_ms(call.at_mono_ns + utc_minus_mono)
        row = result.rest.truth.top_row(symbol, read_ms)
        if row is None:
            continue
        rest_id, read_t = row["lastUpdateId"], read_ms - origin
        local = max((u for t, u in rows if t <= read_t), default=-1)
        if rest_id > local:
            reached = next((t for t, u in rows if t > read_t and u >= rest_id), None)
            found.append(None if reached is None else reached - read_t)
    return found


@pytest.mark.parametrize("shift_ms", SHIFTS_MS)
def test_the_replay_reaches_a_read_the_throttled_stream_answers_later_than_the_old_grace(
    shift_ms: int,
) -> None:
    """The precondition: without it the test below would prove nothing."""
    result = replayed(shift_ms)
    late = [
        after
        for after in catch_ups_ms(result, "TSLAUSDT", ContractVenue.USD_M)
        if after is not None
    ]
    assert max(late) > OLD_GRACE_MS, late  # 9,169 ms and 9,304 ms
    realtime = [
        frame
        for frame in result.rest.recording.frames
        if frame.link == FSTREAM_PUBLIC and frame.stream.endswith(TICKER_SUFFIX)
    ]
    assert {frame.symbol for frame in realtime} == realtime_symbols()
    assert result.dropped_unsubscribed >= len(realtime)  # the hub never got a real-time row
    assert result.books == {}  # and kept no book


@pytest.mark.parametrize("shift_ms", SHIFTS_MS)
def test_no_book_top_fed_by_the_throttled_stream_is_ever_a_gap(shift_ms: int) -> None:
    result = replayed(shift_ms)
    judged = 0
    for second in result.trace.seconds:
        if second < WARM_UP_MS:
            continue
        for symbol, verdict in result.trace.symbols[second].items():
            if verdict.excluded:
                continue
            top = next(item for item in verdict.inputs if item.kind is InputKind.BOOK_TOP)
            assert top.state not in FAULTS, (second, symbol, top.state, top.evidence)
            assert Reason.REST_AHEAD not in top.reasons, (second, symbol, top.evidence)
            judged += symbol in realtime_symbols()
    assert judged >= len(realtime_symbols()) * (result.trace.seconds[-1] - WARM_UP_MS) // 1_000
    counters = result.diagnostics.reconcile
    assert (counters.gaps, counters.mismatches, counters.reseeds) == (0, 0, 0)
    assert counters.passes >= 2 * 6  # both hosts, every 10 s or so for 66 s: the reads were made
