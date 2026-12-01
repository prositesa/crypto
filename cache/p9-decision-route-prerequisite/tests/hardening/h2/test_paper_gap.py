"""P5 H2: PAPER gap catch-up against recorded klines, across midnight.

Owner document: .cache/p5-design/PLAN.md task H2 ("PAPER gap catch-up against recorded
klines"; "a midnight-spanning outage"), section 8 (PaperVenue: the outage is caught up from
whole closed one-minute bars, adverse within a bar, never an invented book or volume) and E15.
Written by a non-author of the code under test.

The PAPER book holds a long position with its stop when core dies at 23:55 UTC. Core is down
for ten minutes, across 00:00, when the venue's funding is charged. The recorded klines of the
outage (the contract series and the mark series, as Binance's public GETs return them) are read
by the REAL PaperGapHistoryLoader over the scripted market transport, and the REAL
GapReplayCore replays them:

* the funding at exactly 00:00 is charged once, at its own time, before the stop;
* the stop is filled inside the bar whose low crosses it (adverse), the position ends flat, and
  every fill is marked as a gap replay with its source bar;
* the result is a detached candidate: the core that asked is unchanged until it publishes;
* after publication, a second catch-up may only continue from the processed cut: a window that
  overlaps minutes already replayed is refused (no fill or funding counted twice), and one
  funding print supplied twice is refused;
* a hole in the recorded klines (one missing minute) refuses the whole catch-up: no bar is
  invented and nothing changes.

The step that composes this at a PAPER restart (who reads the outage window, calls the loader
and the replay, and publishes the candidate durably before any reply) has no caller in src yet;
it is reported UNCOVERED by H2.
"""

import asyncio
from decimal import Decimal
from typing import Final

import pytest

from tests.unit.binance_market.rest_support import scripted_market
from tests.unit.binance_read.scripted import response
from tests.unit.paper import profile
from tests.unit.paper.test_gap_matching import bars, conditional, position
from trader.adapters.paper.gap_replay import PaperGapHistoryLoader
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.paper_gap import (
    PaperGapHistory,
    PaperGapHistoryUnavailableError,
    PaperGapRange,
)
from trader_domain.risk_state import DAY_NS
from trader_domain.venue_gap import GapFundingPrint, GapReplayCore, GapReplayResult

D = Decimal
MINUTE_MS: Final = 60_000
DAY_MS: Final = DAY_NS // NS_PER_MS
MIDNIGHT_MS: Final = (1_800_000_000_000 // DAY_MS + 1) * DAY_MS
START_MS: Final = MIDNIGHT_MS - 5 * MINUTE_MS  # 23:55, when core died
STOP_MS: Final = MIDNIGHT_MS + 5 * MINUTE_MS  # 00:05, the first minute core sees again
CROSSING_MS: Final = MIDNIGHT_MS + 2 * MINUTE_MS  # the bar whose low crosses the stop
WALLET: Final = D(100000)
COLLATERAL: Final = D(10000)
LEVERAGE: Final = 10
FUNDING_ID: Final = "PUBLIC-FUNDING-MIDNIGHT-1"


def _ohlc(open_ms: int) -> tuple[str, str, str, str]:
    if open_ms == CROSSING_MS:
        return ("100", "101", "94", "95")
    if open_ms > CROSSING_MS:
        return ("95", "95", "95", "95")
    return ("100", "100", "100", "100")


def recorded(*, missing: int | None = None) -> tuple[list[list[object]], list[list[object]]]:
    """The recorded contract and mark klines of the outage, as the public GETs return them."""
    contract: list[list[object]] = []
    mark: list[list[object]] = []
    for open_ms in range(START_MS, STOP_MS, MINUTE_MS):
        if open_ms == missing:
            continue
        o, h, low, c = _ohlc(open_ms)
        close_ms = open_ms + MINUTE_MS - 1
        contract.append([open_ms, o, h, low, c, "3", close_ms, "300", 3, "1", "100", "0"])
        mark.append([open_ms, o, h, low, c, None, close_ms, None, None, None, None, None])
    return contract, mark


def prepared() -> GapReplayCore:
    """The PAPER core as core left it at 23:55, back at 00:05: long 1 with its stop."""
    clock = ManualClock(START_MS * NS_PER_MS)
    core = GapReplayCore(
        profile(), clock, wallet=WALLET, isolated_collateral=COLLATERAL, leverage=LEVERAGE
    )
    position(core)  # long 1 at 100, opened at 23:55
    conditional(core, trigger="96")  # its stop
    clock.advance_ns((STOP_MS - START_MS) * NS_PER_MS)  # core comes back at 00:05
    return core


def loaded(core: GapReplayCore, *, missing: int | None = None) -> PaperGapHistory:
    """The recorded outage klines through the real loader (public GETs only)."""
    contract, mark = recorded(missing=missing)
    rig = scripted_market(now_ms=STOP_MS + 1_000)
    rig.scripted.on("/fapi/v1/klines", response(contract))
    rig.scripted.on("/fapi/v1/markPriceKlines", response(mark))
    window = PaperGapRange(core.profile.key, START_MS, STOP_MS)
    history = asyncio.run(PaperGapHistoryLoader(rig.client).read(window))
    assert all(request.method.value == "GET" for request in rig.scripted.requests)
    return history


def caught_up() -> tuple[GapReplayCore, GapReplayResult]:
    """Load the recorded outage klines and replay them on the PAPER core."""
    core = prepared()
    history = loaded(core)
    funding = GapFundingPrint(FUNDING_ID, D("0.0001"), MIDNIGHT_MS * NS_PER_MS, D(100))
    return core, core.replay_gap(history, (funding,))


def check_midnight_catch_up() -> None:
    clock_core, result = caught_up()
    before = clock_core.export_state()
    assert before.quantity == 1  # the asking core is unchanged: a detached candidate
    assert [row.transaction_id for row in result.income] == [FUNDING_ID]
    (income,) = result.income
    assert income.utc_ns == MIDNIGHT_MS * NS_PER_MS
    assert income.amount < 0  # the long pays a positive rate
    (fill,) = result.fills
    assert fill.gap_replay
    assert not fill.liquidation
    assert fill.quantity == 1
    assert fill.price <= D(96)
    assert income.utc_ns < fill.utc_ns  # funding at 00:00 first, then the stop at 00:02
    (source,) = result.provenance
    assert source.source_open_ms == CROSSING_MS
    assert CROSSING_MS * NS_PER_MS <= source.modeled_utc_ns < (CROSSING_MS + MINUTE_MS) * NS_PER_MS
    assert result.snapshot.quantity == 0
    assert result.snapshot.funding_ids == (FUNDING_ID,)
    assert result.snapshot.last_time_ns == STOP_MS * NS_PER_MS


def check_catch_up_continues_only_from_the_processed_cut() -> None:
    """After publication, an overlapping window is refused; the next contiguous one is not."""
    _core, result = caught_up()
    clock = ManualClock((STOP_MS + MINUTE_MS) * NS_PER_MS)
    published = GapReplayCore.restore_snapshot(
        result.snapshot,
        clock,
        initial_wallet=WALLET,
        initial_collateral=COLLATERAL,
        initial_leverage=LEVERAGE,
    )
    overlapping = bars(published, start=STOP_MS - 2 * MINUTE_MS, count=3)
    try:
        published.replay_gap(overlapping)
    except PaperGapHistoryUnavailableError:
        pass
    else:
        raise AssertionError("a window before the processed cut was replayed again")
    following = published.replay_gap(bars(published, start=STOP_MS, count=1))
    assert following.fills == ()
    assert following.income == ()
    assert following.snapshot.funding_ids == (FUNDING_ID,)


def test_paper_catch_up_from_recorded_klines_across_midnight() -> None:
    check_midnight_catch_up()


def test_a_published_catch_up_never_replays_its_minutes_twice() -> None:
    check_catch_up_continues_only_from_the_processed_cut()


def test_the_midnight_funding_print_supplied_twice_is_refused_and_nothing_changes() -> None:
    clock = ManualClock(START_MS * NS_PER_MS)
    core = GapReplayCore(
        profile(), clock, wallet=WALLET, isolated_collateral=COLLATERAL, leverage=LEVERAGE
    )
    position(core)
    history = bars(core, start=START_MS, count=(STOP_MS - START_MS) // MINUTE_MS)
    clock.advance_ns((STOP_MS - START_MS) * NS_PER_MS)
    before = core.export_state()
    funding = GapFundingPrint(FUNDING_ID, D("0.0001"), MIDNIGHT_MS * NS_PER_MS, D(100))
    with pytest.raises(ValueError, match="twice"):
        core.replay_gap(history, (funding, funding))
    assert core.export_state() == before


def test_a_hole_in_the_recorded_klines_refuses_the_catch_up_without_inventing_a_bar() -> None:
    core = prepared()
    before = core.export_state()
    with pytest.raises(PaperGapHistoryUnavailableError, match="hole or duplicate"):
        loaded(core, missing=MIDNIGHT_MS + MINUTE_MS)
    assert core.export_state() == before  # refused before any replay: nothing changed
