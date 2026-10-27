"""``market book`` as a user runs it (Phase 3, task T17).

The hub is the real one over fakes; the REST depth snapshot and the depth events are the CAPTURED
public sequences of 2026-10-10 (``tests/unit/domain/data``, described in its README), pushed at the
moment the capture says the snapshot answered. The output must show the synchronisation step by
step and name the rule that matched: ``STRADDLE`` (``U <= L <= u``, which includes ``u == L``) for
six of the cases and ``SUCCESSOR`` (``pu == L``, no event covers L) for the quiet symbol.
"""

import json
import re
from collections.abc import Callable
from typing import Any, Final

import pytest

from tests.unit.ctl.market_support import (
    MarketResult,
    ScenarioMarketWiring,
    make_wiring,
    run_market_ctl,
)
from tests.unit.domain.order_book_support import CASE_NAMES, Case, load_case
from tests.unit.marketdata.hubkit import DSTREAM_PUBLIC, FSTREAM_PUBLIC
from tests.unit.marketdata.hubrig import SMALL_UNIVERSE, HubRig
from trader.admin.ctl.exit_codes import EXIT_CHECK_FAILED, EXIT_UNVERIFIED
from trader.admin.ctl.market_plan import book_plan
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import StreamHost
from trader_domain.order_book import DepthSnapshot

UNIVERSE: Final = SMALL_UNIVERSE | {"NAVERUSDT"}
FIRST_PUSH_BEAT: Final = 4
"""The link is LIVE from beat 3: events pushed now are buffered, the snapshot is asked for."""
LATE_PUSH_BEAT: Final = 7
"""The snapshot has answered by now: the rest of the events follow."""
SEEDED_PUSH_BEAT: Final = 11
"""A quiet book is SEEDED after 5 s without an event (beat 8): the events come after that."""
WINDOW_S: Final = 16
RULE_OF: Final = {
    "btcusdt_straddle": "STRADDLE",
    "btcusdt_261225_equal_end": "STRADDLE",
    "xauusdt_chain": "STRADDLE",
    "nvdausdt_equal_end": "STRADDLE",
    "naverusdt_single_id": "STRADDLE",
    "btcusd_perp_coinm": "STRADDLE",
    "lgelectronicsusdt_prev_id": "SUCCESSOR",
}


def flat(result: MarketResult) -> str:
    """The standard output with every run of white space made one space (a wrap is no content)."""
    return " ".join(result.stdout.split())


def frame_of(case: Case, raw: dict[str, Any], now_ms: int) -> str:
    """A depth frame of the capture with the event time of the test (the join does not use it)."""
    data = dict(raw)
    data["E"] = data["T"] = now_ms
    return json.dumps({"stream": case.stream, "data": data}, separators=(",", ":"))


def serve_the_capture(rig: HubRig, snapshot: DepthSnapshot) -> None:
    """The REST depth read answers with the captured snapshot (real prices, the real ids)."""

    async def fetch_depth(venue: ContractVenue, symbol: str, limit: int) -> DepthSnapshot:
        await rig.rest._enter("depth", (venue, symbol, limit))
        return snapshot

    rig.rest.fetch_depth = fetch_depth  # type: ignore[method-assign]


def push_events(wiring: ScenarioMarketWiring, case: Case) -> Callable[[HubRig, int], None]:
    """The pump hook that delivers the events of a capture where the capture says they arrived."""
    key = DSTREAM_PUBLIC if case.name == "btcusd_perp_coinm" else FSTREAM_PUBLIC
    before = case.snapshot_after
    first = FIRST_PUSH_BEAT if before else SEEDED_PUSH_BEAT
    later = LATE_PUSH_BEAT if before else SEEDED_PUSH_BEAT + 2

    def on_beat(rig: HubRig, beat: int) -> None:
        if beat == first and before:
            for raw in case.raw_events[:before]:
                rig.push(key, frame_of(case, raw, rig.now_ms))
        if beat == later:
            for raw in case.raw_events[before:]:
                rig.push(key, frame_of(case, raw, rig.now_ms))

    del wiring
    return on_beat


def run_case(name: str, *extra: str) -> tuple[MarketResult, ScenarioMarketWiring, Case]:
    case = load_case(name)
    wiring = make_wiring(candles=False, sessions=True, universe=UNIVERSE)
    serve_the_capture(wiring.rig, case.snapshot)
    wiring.on_beat = push_events(wiring, case)
    result = run_market_ctl(
        ["market", "book", case.symbol, "--seconds", str(WINDOW_S), *extra], wiring
    )
    return result, wiring, case


# --- the captured sequences -----------------------------------------------------------------------


@pytest.mark.parametrize("name", CASE_NAMES)
def test_the_output_names_the_rule_that_matched_for_every_captured_sequence(name: str) -> None:
    result, _, case = run_case(name)
    text = flat(result)
    assert result.stderr == ""
    assert "rule that matched ..." in text
    rule = RULE_OF[name]
    other = "SUCCESSOR" if rule == "STRADDLE" else "STRADDLE"
    assert f"{rule} " in text.split("rule that matched", 1)[1].split("events applied", 1)[0]
    assert other not in text.split("SYNC", 1)[1].split("TOP", 1)[0]
    assert f"snapshot lastUpdateId L {'.' * 3}" in text or str(case.snapshot_id) in text
    assert str(case.snapshot_id) in text


@pytest.mark.parametrize("name", CASE_NAMES)
def test_the_book_is_synchronised_and_no_check_of_the_book_fails(name: str) -> None:
    result, _, case = run_case(name)
    text = flat(result)
    assert f"{case.symbol} " in text
    assert "state SYNCED" in text
    assert re.search(r"7 result of the join \.+ SYNCED", text)
    assert "[FAIL]" not in result.stdout
    assert re.search(r"\[PASS\]\s+MI-Q03\.book\.0", result.stdout)
    assert result.code in {0, EXIT_UNVERIFIED}


@pytest.mark.parametrize("name", [item for item in CASE_NAMES if item != "btcusd_perp_coinm"])
def test_the_steps_count_the_events_buffered_and_dropped_from_the_capture(name: str) -> None:
    result, _, case = run_case(name)
    before = case.deltas[: case.snapshot_after]
    dropped = sum(1 for delta in before if delta.last_id < case.snapshot_id)
    text = flat(result)
    assert re.search(rf"1 events buffered when the snapshot was loaded \.+ {len(before)} ", text)
    assert re.search(rf"3 events dropped, because u < L \.+ {dropped} ", text)
    joining = next(
        d
        for d in case.deltas
        if d.last_id >= case.snapshot_id
        and (d.first_id <= case.snapshot_id <= d.last_id or d.prev_id == case.snapshot_id)
    )
    assert f"U {joining.first_id} u {joining.last_id} pu {joining.prev_id}" in text


def test_the_straddle_and_the_successor_are_told_apart_in_words() -> None:
    straddle, _, _ = run_case("btcusdt_straddle")
    successor, _, _ = run_case("lgelectronicsusdt_prev_id")
    assert "STRADDLE U <= L <= u (the snapshot lies inside the event)" in flat(straddle)
    assert "SUCCESSOR pu == L (the event follows the snapshot directly; no event covers L)" in flat(
        successor
    )


# --- what else the command shows ----------------------------------------------------------------


def test_the_block_shows_the_touch_the_levels_the_depth_and_the_counters() -> None:
    result, _, _ = run_case("btcusdt_straddle", "--levels", "4")
    text = result.stdout
    for label in ("BOOK ", "SYNC ", "TOP ", "LEVELS ", "DEPTH ", "CHAIN ", "TOPCHK "):
        assert any(line.startswith(label) for line in text.splitlines()), label
    levels = [line for line in text.splitlines() if "  |  " in line]
    assert len(levels) == 4
    assert "LEVELS   top 4 per side" in text
    flat_text = flat(result)
    assert "BID 5 bps" in flat_text
    assert "ASK 5 bps" in flat_text
    assert "25 bps" in flat_text
    assert "pu chain breaks 0" in flat_text
    assert "top cross-check against bookTicker" in flat_text


def test_a_kilolevel_snapshot_makes_the_wide_bands_censored_and_says_so() -> None:
    # LIVE 2026-10-10: a 1000-level BTCUSDT snapshot reaches about 16 bps from the touch, so the
    # 25 bps band is "at least"; the capture of the straddle is such a snapshot
    result, _, _ = run_case("btcusdt_straddle")
    text = flat(result)
    assert "(at least)" in text
    assert "known to" in text
    bid_line = re.search(r"BID (.*?) ASK", text)
    assert bid_line is not None
    assert "5 bps" in bid_line.group(1)


def test_the_output_is_ascii_and_fits_the_width() -> None:
    result, _, _ = run_case("btcusdt_straddle")
    lines = result.stdout.splitlines()
    assert result.stdout.isascii()
    assert all(len(line) <= 100 for line in lines), max(lines, key=len)


def test_the_levels_requested_are_the_levels_listed() -> None:
    for levels in (1, 3):
        result, _, _ = run_case("btcusdt_straddle", "--levels", str(levels))
        rows = [line for line in result.stdout.splitlines() if "  |  " in line]
        assert len(rows) == levels


# --- the plan, the symbol, the host ---------------------------------------------------------------


def test_the_plan_line_is_printed_before_the_first_request() -> None:
    result, wiring, case = run_case("btcusdt_straddle")
    plan = book_plan(wiring.market_settings(), seconds=WINDOW_S, symbol=case.symbol)
    printed = "\n".join(plan.lines()) + "\n"
    assert wiring.stdout_at_runtime == printed
    assert result.stdout.startswith(printed)
    assert "2 to 4 read-only public WebSocket connections" in " ".join(printed.split())


def test_a_symbol_that_is_not_listed_is_refused_at_once_and_said() -> None:
    wiring = make_wiring(candles=False, sessions=True)
    result = run_market_ctl(["market", "book", "NOSUCHUSDT", "--seconds", "600"], wiring)
    assert result.code == EXIT_CHECK_FAILED
    assert "not listed" in flat(result)
    assert "refused, not listed: NOSUCHUSDT" in flat(result) or "NOSUCHUSDT" in flat(result)
    assert wiring.beats < 60  # it did not wait out the window of 600 s
    assert "no usable book to show" in flat(result)


def test_a_symbol_that_is_not_trading_is_refused_and_said() -> None:
    wiring = make_wiring(candles=False, sessions=True)
    result = run_market_ctl(["market", "book", "OMGUSDT", "--seconds", "600"], wiring)
    assert result.code == EXIT_CHECK_FAILED
    assert "not TRADING: OMGUSDT" in flat(result)
    assert wiring.beats < 60


def test_the_host_option_reaches_the_wiring_and_a_default_run_asks_for_no_host() -> None:
    default = make_wiring(candles=False, sessions=True)
    run_market_ctl(["market", "book", "BTCUSD_PERP", "--seconds", "5"], default)
    assert default.coinm_hosts == [None]
    chosen = make_wiring(candles=False, sessions=True)
    run_market_ctl(["market", "book", "BTCUSD_PERP", "--seconds", "5", "--host", "fstream"], chosen)
    assert chosen.coinm_hosts == [StreamHost.FSTREAM]
    other = make_wiring(candles=False, sessions=True)
    run_market_ctl(["market", "book", "BTCUSD_PERP", "--seconds=5", "--host=dstream"], other)
    assert other.coinm_hosts == [StreamHost.DSTREAM]


def test_the_plan_counts_the_connections_of_the_chosen_host() -> None:
    default = make_wiring(candles=False, sessions=True)
    on_dstream = run_market_ctl(["market", "book", "BTCUSD_PERP", "--seconds", "5"], default)
    assert "opens 2 to 4 read-only" in on_dstream.stdout
    chosen = make_wiring(candles=False, sessions=True)
    on_fstream = run_market_ctl(
        ["market", "book", "BTCUSD_PERP", "--seconds", "5", "--host", "fstream"], chosen
    )
    assert "opens 2 read-only" in on_fstream.stdout  # the COIN-M streams ride the two fstream links


def test_the_hub_is_closed_when_the_command_ends() -> None:
    _, wiring, _ = run_case("btcusdt_straddle")
    hub = wiring.rig.hub
    assert not hub.running
    assert hub.live_tasks == 0
    assert hub.leaked_tasks == 0
    assert wiring.rig.transport.live_sessions == ()
    assert wiring.events[-1] == "closed"
