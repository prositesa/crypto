"""``market candles`` as a user runs it (Phase 3, task T17).

The hub and the REST port are the real ones over fakes; the bars are the synthetic minute market of
``tests.unit.marketdata.candlekit`` (its structure is the captured one: close time = open + length
- 1, a REST answer that ends in the forming bar, flat zero-volume bars for quiet minutes). What is
pinned: the forming bar is left out and the output says so, a hole is reported, a short answer is
the whole history, the stream is followed and compared with REST under ``--verify`` (MD-42), the
plan line comes before the first request, and a failure is UNKNOWN or FAIL, never a pass.
"""

import json
import re
from collections.abc import Callable
from dataclasses import replace
from typing import Final

import pytest

from tests.unit.ctl.market_support import (
    MarketResult,
    ScenarioMarketWiring,
    make_wiring,
    run_market_ctl,
)
from tests.unit.marketdata.candlekit import (
    DAY_START_MS,
    HOUR,
    MINUTE,
    SYMBOL,
    minute_bar,
)
from tests.unit.marketdata.hubkit import FSTREAM_MARKET
from tests.unit.marketdata.hubrig import HubRig
from trader.admin.ctl.exit_codes import EXIT_CHECK_FAILED, EXIT_OK, EXIT_UNVERIFIED
from trader.admin.ctl.market_plan import candles_plan
from trader.sys.preflight.model import CheckResult, CheckStatus, PreflightReport
from trader_domain.candles import Timeframe, kline_weight
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlineBar
from trader_domain.market_ports import MarketRestError, MarketRestFault

THROTTLE: Final = MarketRestError(MarketRestFault.THROTTLED, "too many requests", http_status=429)
REJECTED: Final = MarketRestError(MarketRestFault.REJECTED, "invalid symbol", exchange_code=-1121)
DOWN: Final = MarketRestError(MarketRestFault.TIMEOUT, "the read timed out")
START_MS: Final = DAY_START_MS + 8 * HOUR + 10 * MINUTE
"""2026-10-10 08:10:00 UTC, the clock of a hub rig."""


def flat(result: MarketResult) -> str:
    return " ".join(result.stdout.split())


def kline_frame(symbol: str, bar: KlineBar) -> str:
    """The ``kline_1m`` stream frame of a CLOSED synthetic bar (the captured shape)."""
    data = {
        "e": "kline",
        "E": bar.close_time_ms + 1,
        "s": symbol,
        "k": {
            "t": bar.open_time_ms,
            "T": bar.close_time_ms,
            "s": symbol,
            "i": "1m",
            "f": 1,
            "L": 2,
            "o": str(bar.open),
            "c": str(bar.close),
            "h": str(bar.high),
            "l": str(bar.low),
            "v": str(bar.volume),
            "n": bar.trades,
            "x": True,
            "q": str(bar.quote_volume),
            "V": str(bar.taker_buy_volume),
            "Q": str(bar.taker_buy_quote_volume),
            "B": "0",
        },
    }
    return json.dumps({"stream": f"{symbol.lower()}@kline_1m", "data": data}, separators=(",", ":"))


def stream_the_minutes(
    wiring: ScenarioMarketWiring, symbol: str = SYMBOL
) -> Callable[[HubRig, int], None]:
    """The pump hook that pushes the closed 1m message of each minute a second after it closes."""
    pushed: set[int] = set()

    def on_beat(rig: HubRig, beat: int) -> None:
        del beat
        newest = (rig.now_ms - 1_000) // MINUTE * MINUTE - MINUTE
        for opened in range(START_MS, newest + MINUTE, MINUTE):
            if opened not in pushed and opened + MINUTE - 1 + 1_000 <= rig.now_ms:
                pushed.add(opened)
                rig.push(FSTREAM_MARKET, kline_frame(symbol, minute_bar(opened)))

    del wiring
    return on_beat


def candles(
    *args: str, wiring: ScenarioMarketWiring | None = None
) -> tuple[MarketResult, ScenarioMarketWiring]:
    used = make_wiring(sessions=True) if wiring is None else wiring
    return run_market_ctl(["market", "candles", *args], used), used


# --- REST only ------------------------------------------------------------------------------------


def test_the_bars_are_read_with_one_klines_request_and_no_connection() -> None:
    result, wiring = candles("BTCUSDT", "--tf", "1h", "--limit", "30")
    assert result.code == EXIT_OK
    assert result.stderr == ""
    calls = wiring.exchange.calls  # type: ignore[union-attr]
    assert [(c.venue, c.symbol, c.timeframe, c.limit, c.end_ms) for c in calls] == [
        (ContractVenue.USD_M, "BTCUSDT", "1h", 30, None)
    ]
    assert sorted(call.name for call in wiring.rig.rest.calls) == ["klines", "listing", "listing"]
    assert wiring.rig.events == []  # no connection was ever tried
    assert not wiring.rig.hub.running


def test_the_plan_line_is_printed_before_the_first_request() -> None:
    result, wiring = candles("BTCUSDT", "--tf", "1h", "--limit", "30")
    plan = candles_plan(
        wiring.market_settings(),
        symbol="BTCUSDT",
        limit=30,
        timeframe=Timeframe.H1,
        verify_seconds=None,
    )
    printed = "\n".join(plan.lines()) + "\n"
    assert wiring.stdout_at_runtime == printed
    assert result.stdout.startswith(printed)
    assert printed.startswith(
        "This command makes 3 REST requests (weight 3) and opens no WebSocket"
    )


def test_the_output_names_the_frame_the_bars_and_the_weight() -> None:
    result, _ = candles("BTCUSDT", "--tf", "1h", "--limit", "30")
    text = flat(result)
    assert "SYMBOL BTCUSDT USD_M USDT/USDC perpetual, status TRADING frame 1h" in text
    assert "BARS 29 closed bars, asked for 30 (weight 1)" in text
    assert kline_weight(30) == 1
    assert re.search(
        r"first open 2026-10-09 \d\d:00:00 UTC, last open 2026-10-10 07:00:00 UTC", text
    )
    assert "LAST the 5 newest closed bars (UTC)" in text
    for check_id in (
        "MD.candles.symbol",
        "MD.candles.read",
        "MD.candles.closed",
        "MD.candles.gaps",
    ):
        assert re.search(rf"\[PASS\]\s+{re.escape(check_id)}", result.stdout)


def test_the_forming_bar_is_left_out_and_the_output_says_so() -> None:
    result, wiring = candles("BTCUSDT", "--tf", "1h", "--limit", "10")
    text = flat(result)
    assert "FORMING the forming bar was left out; every bar shown is closed" in text
    assert "9 closed bars, asked for 10" in text  # ten rows were asked for; the forming one is out
    newest_open = START_MS // HOUR * HOUR - HOUR
    last_row = [line for line in result.stdout.splitlines() if line.startswith("  2026-")][-1]
    assert last_row.split()[1] == "07:00:00"
    assert newest_open == DAY_START_MS + 7 * HOUR
    now_ms = wiring.rig.now_ms
    assert newest_open + HOUR - 1 <= now_ms  # every bar shown is closed


def test_a_forming_bar_that_a_client_forgot_to_cut_is_a_failure_not_a_closed_bar() -> None:
    wiring = make_wiring(sessions=True)
    wiring.exchange.bad_forming = True  # type: ignore[union-attr]
    result, _ = candles("BTCUSDT", "--tf", "1h", "--limit", "10", wiring=wiring)
    assert result.code == EXIT_CHECK_FAILED
    assert re.search(r"\[FAIL\]\s+MD\.candles\.closed", result.stdout)
    assert "a forming bar is shown as closed" in flat(result)


def test_an_answer_without_a_forming_bar_is_said_to_have_none() -> None:
    wiring = make_wiring(sessions=True)
    result, _ = candles("BTCUSDT", "--tf", "1h", "--limit", "10", wiring=wiring)
    assert "forming bar was left out" in flat(result)
    page_without = make_wiring(sessions=True)
    original = page_without.exchange.page  # type: ignore[union-attr]

    def no_forming(*args: object) -> object:
        page = original(*args)  # type: ignore[arg-type]
        return replace(page, forming_dropped=False)

    page_without.exchange.page = no_forming  # type: ignore[union-attr,method-assign]
    other, _ = candles("BTCUSDT", "--tf", "1h", "--limit", "10", wiring=page_without)
    assert "the answer held no forming bar; every bar shown is closed" in flat(other)


def test_a_hole_in_the_bars_is_reported_and_fails_the_command() -> None:
    wiring = make_wiring(sessions=True)
    hole = DAY_START_MS + 5 * HOUR
    wiring.exchange.hidden.add((Timeframe.H1, hole))  # type: ignore[union-attr]
    result, _ = candles("BTCUSDT", "--tf", "1h", "--limit", "20", wiring=wiring)
    assert result.code == EXIT_CHECK_FAILED
    text = flat(result)
    assert "GAPS 1 runs of missing bars: 1 from 2026-10-10 05:00:00 UTC" in text
    assert re.search(r"\[FAIL\]\s+MD\.candles\.gaps", result.stdout)
    assert "1 bar missing in 1 run" in text


def test_a_short_answer_is_the_whole_history_and_not_an_error() -> None:
    wiring = make_wiring(sessions=True)
    wiring.exchange.first_open_ms = DAY_START_MS + 4 * HOUR  # type: ignore[union-attr]
    result, _ = candles("BTCUSDT", "--tf", "1h", "--limit", "100", wiring=wiring)
    assert result.code == EXIT_OK
    text = flat(result)
    assert "fewer bars than asked for: this is the whole history of the symbol" in text
    assert "BARS 4 closed bars, asked for 100" in text


def test_a_coin_m_symbol_is_read_from_its_own_host_and_its_units_are_said() -> None:
    result, wiring = candles("BTCUSD_PERP", "--tf", "4h", "--limit", "12")
    assert result.code == EXIT_OK
    call = wiring.exchange.calls[0]  # type: ignore[union-attr]
    assert (call.venue, call.symbol, call.timeframe) == (ContractVenue.COIN_M, "BTCUSD_PERP", "4h")
    assert "COIN-M: the volume is in contracts, the quote volume in coin" in flat(result)


def test_the_symbol_is_found_by_the_listing_and_never_by_its_spelling() -> None:
    result, wiring = candles("btcusd_perp", "--tf", "1h", "--limit", "5")
    assert wiring.exchange.calls[0].venue is ContractVenue.COIN_M  # type: ignore[union-attr]
    assert result.code == EXIT_OK


@pytest.mark.parametrize("frame", [frame.value for frame in Timeframe])
def test_every_timeframe_of_the_eight_is_read(frame: str) -> None:
    result, wiring = candles("ETHUSDT", "--tf", frame, "--limit", "8")
    assert result.code == EXIT_OK
    assert wiring.exchange.calls[0].timeframe == frame  # type: ignore[union-attr]


def test_the_output_is_ascii_and_fits_the_width() -> None:
    result, _ = candles("BTCUSDT", "--tf", "15m", "--limit", "40")
    lines = result.stdout.splitlines()
    assert result.stdout.isascii()
    assert all(len(line) <= 100 for line in lines), max(lines, key=len)


# --- failures -------------------------------------------------------------------------------------


def test_a_symbol_that_is_not_listed_is_a_failure_and_no_bars_are_asked_for() -> None:
    result, wiring = candles("NOSUCHUSDT", "--tf", "1h")
    assert result.code == EXIT_CHECK_FAILED
    assert wiring.exchange.calls == []  # type: ignore[union-attr]
    assert re.search(r"\[FAIL\]\s+MD\.candles\.symbol", result.stdout)
    assert "NOSUCHUSDT is in neither listing" in flat(result)


def test_a_listing_that_could_not_be_read_makes_a_missing_symbol_unknown_not_unlisted() -> None:
    wiring = make_wiring(sessions=True)
    wiring.rig.rest.listing_errors = {ContractVenue.USD_M: DOWN, ContractVenue.COIN_M: DOWN}
    result, _ = candles("BTCUSDT", wiring=wiring)
    assert result.code == EXIT_UNVERIFIED
    assert re.search(r"\[UNKNOWN\]\s+MD\.candles\.symbol", result.stdout)
    assert "is in neither listing" not in flat(result)
    assert wiring.exchange.calls == []  # type: ignore[union-attr]


def test_a_429_stops_every_further_read_and_says_how_long_to_wait() -> None:
    wiring = make_wiring(sessions=True)
    wiring.rig.rest.failures = {"listing": [THROTTLE]}
    result, _ = candles("BTCUSDT", wiring=wiring)
    assert result.code == EXIT_UNVERIFIED
    assert [call.name for call in wiring.rig.rest.calls] == ["listing"]  # nothing more was sent
    assert wiring.exchange.calls == []  # type: ignore[union-attr]
    assert "WAIT BEFORE RUNNING AGAIN" in result.stdout
    assert "The exchange limited this IP address (HTTP 429)" in flat(result)


def test_a_klines_request_the_exchange_refuses_fails_the_command() -> None:
    wiring = make_wiring(sessions=True)
    wiring.exchange.failures = [REJECTED]  # type: ignore[union-attr]
    result, _ = candles("BTCUSDT", wiring=wiring)
    assert result.code == EXIT_CHECK_FAILED
    assert re.search(r"\[FAIL\]\s+MD\.candles\.read", result.stdout)
    assert "REJECTED" not in result.stderr


def test_a_klines_request_that_times_out_is_not_verified_and_never_a_pass() -> None:
    wiring = make_wiring(sessions=True)
    wiring.exchange.failures = [DOWN]  # type: ignore[union-attr]
    result, _ = candles("BTCUSDT", wiring=wiring)
    assert result.code == EXIT_UNVERIFIED
    assert re.search(r"\[UNKNOWN\]\s+MD\.candles\.read", result.stdout)
    assert "[PASS]    MD.candles.gaps" not in result.stdout


def test_a_run_that_cannot_start_exits_four_and_shows_only_the_type_of_the_error() -> None:
    wiring = make_wiring(sessions=True)
    wiring.runtime_error = RuntimeError("the transport cannot be built")
    result, _ = candles("BTCUSDT", wiring=wiring)
    assert result.code == 4
    assert result.stderr == "error: unexpected RuntimeError; no detail is shown\n"


# --- --verify: the stream against REST (MD-42) ----------------------------------------------------


def verify(
    *args: str, wiring: ScenarioMarketWiring | None = None
) -> tuple[MarketResult, ScenarioMarketWiring]:
    used = make_wiring(sessions=True) if wiring is None else wiring
    used.on_beat = stream_the_minutes(used)
    return candles("BTCUSDT", "--tf", "1m", "--limit", "20", "--verify", *args, wiring=used)


def test_the_stream_is_followed_and_what_it_built_equals_rest() -> None:
    result, wiring = verify("--seconds", "150")
    text = flat(result)
    assert result.code == EXIT_OK, result.stdout
    assert re.search(
        r"VERIFY followed the 1m stream for 15\d s: 2 closed messages, 2 bars built", text
    )
    assert "2 found in a fresh REST read, 0 not there yet, 0 differ" in text
    assert re.search(r"\[PASS\]\s+MD\.candles\.verify", result.stdout)
    assert wiring.rig.hub.live_tasks == 0
    assert wiring.rig.transport.live_sessions == ()
    assert wiring.events[-1] == "closed"


def test_the_plan_line_of_the_verification_counts_the_connections_and_the_window() -> None:
    result, wiring = verify("--seconds", "150")
    plan = candles_plan(
        wiring.market_settings(),
        symbol="BTCUSDT",
        limit=20,
        timeframe=Timeframe.M1,
        verify_seconds=150,
    )
    printed = "\n".join(plan.lines()) + "\n"
    assert wiring.stdout_at_runtime == printed
    assert result.stdout.startswith(printed)
    assert "for 150 seconds" in " ".join(printed.split())


def test_a_bar_the_stream_built_that_rest_does_not_confirm_fails_the_command() -> None:
    wiring = make_wiring(sessions=True)
    bar = minute_bar(START_MS + MINUTE)
    shifted = replace(bar, close=bar.close + 5, high=bar.high + 5)
    wiring.exchange.replaced[(Timeframe.M1, START_MS + MINUTE)] = shifted  # type: ignore[union-attr]
    result, _ = verify("--seconds", "150", wiring=wiring)
    assert result.code == EXIT_CHECK_FAILED
    text = flat(result)
    assert "1 differ" in text
    assert re.search(r"\[FAIL\]\s+MD\.candles\.verify", result.stdout)
    assert "1 bar built by the stream differ from REST" in text or "differ from REST" in text
    assert "(STREAM): close" in text


def test_without_a_bar_from_the_stream_the_verification_is_not_verified() -> None:
    wiring = make_wiring(sessions=True)
    result = run_market_ctl(
        [
            "market",
            "candles",
            "BTCUSDT",
            "--tf",
            "1m",
            "--limit",
            "20",
            "--verify",
            "--seconds",
            "30",
        ],
        wiring,
    )  # no kline message is pushed
    assert result.code == EXIT_UNVERIFIED
    assert re.search(r"\[UNKNOWN\]\s+MD\.candles\.verify", result.stdout)
    assert "0 bars built by the stream or its aggregation" in flat(result)
    assert "no bar was built from the stream in this window" in flat(result)


def test_a_failed_comparison_read_is_not_verified() -> None:
    wiring = make_wiring(sessions=True)
    wiring.on_beat = stream_the_minutes(wiring)
    base = wiring.on_beat

    def break_the_exchange_at_the_end(rig: HubRig, beat: int) -> None:
        base(rig, beat)
        if beat == 140:
            wiring.exchange.broken = DOWN  # type: ignore[union-attr]

    wiring.on_beat = break_the_exchange_at_the_end
    result = run_market_ctl(
        [
            "market",
            "candles",
            "BTCUSDT",
            "--tf",
            "1m",
            "--limit",
            "20",
            "--verify",
            "--seconds",
            "150",
        ],
        wiring,
    )
    assert result.code == EXIT_UNVERIFIED
    assert "the REST read for the comparison failed" in flat(result)


def test_a_symbol_that_is_not_listed_is_not_followed_and_does_not_wait_out_the_window() -> None:
    wiring = make_wiring(sessions=True)
    result = run_market_ctl(
        ["market", "candles", "NOSUCHUSDT", "--verify", "--seconds", "600"], wiring
    )
    assert result.code == EXIT_CHECK_FAILED
    assert wiring.beats < 60


def test_a_coarser_frame_built_from_the_stream_is_compared_too() -> None:
    wiring = make_wiring(sessions=True)
    wiring.on_beat = stream_the_minutes(wiring)
    result = run_market_ctl(
        [
            "market",
            "candles",
            "BTCUSDT",
            "--tf",
            "3m",
            "--limit",
            "10",
            "--verify",
            "--seconds",
            "330",
        ],
        wiring,
    )
    text = flat(result)
    assert result.code == EXIT_OK, result.stdout
    # five minutes closed in the window; two 3m buckets (08:09 and 08:12) were completed by them
    assert (
        "5 closed messages, 2 bars built by the stream or its aggregation, 2 found in a fresh "
        "REST read, 0 not there yet, 0 differ"
    ) in text


# --- the table, the symbols that are not ASCII, the exit code ----------------------------


def test_a_long_list_of_holes_is_cut_at_the_rows_of_a_table_and_says_how_many_more() -> None:
    from tests.unit.ctl.test_market_checks import candles_facts  # noqa: PLC0415
    from trader.admin.ctl.market_render_history import candles_lines  # noqa: PLC0415
    from trader_domain.candles import CandleGap  # noqa: PLC0415

    gaps = tuple(
        CandleGap(DAY_START_MS + 2 * n * HOUR, DAY_START_MS + 2 * n * HOUR, 1) for n in range(1, 31)
    )
    text = " ".join(" ".join(candles_lines(replace(candles_facts(), gaps=gaps))).split())
    assert "GAPS 30 runs of missing bars: 1 from" in text
    assert text.count(" from 2026-") == 25
    assert "and 5 more runs" in text


def test_the_symbols_with_a_chinese_name_are_read_and_printed_as_ascii() -> None:
    wiring = make_wiring(sessions=True, universe=None)
    for name in ("币安人生USDT", "我踏马来了USDT", "龙虾USDT", "牛来USDT", "哈基米USDT"):
        result = run_market_ctl(
            ["market", "candles", name.lower(), "--tf", "1h", "--limit", "5"], wiring
        )
        assert result.code == EXIT_OK, name
        assert result.stdout.isascii()
        assert result.stderr == ""
        escaped = name.encode("ascii", "backslashreplace").decode("ascii")
        assert escaped.removesuffix("USDT") in flat(result)
        assert re.fullmatch(r"[ -~\n]*", result.stdout)


@pytest.mark.parametrize(
    ("statuses", "code"),
    [
        ((CheckStatus.PASS,), EXIT_OK),
        ((CheckStatus.PASS, CheckStatus.WARN), EXIT_OK),
        ((CheckStatus.FAIL,), EXIT_CHECK_FAILED),
        ((CheckStatus.UNKNOWN,), EXIT_UNVERIFIED),
        ((CheckStatus.UNKNOWN, CheckStatus.FAIL), EXIT_CHECK_FAILED),
    ],
)
def test_the_exit_code_follows_the_report_of_the_command(
    monkeypatch: pytest.MonkeyPatch, statuses: tuple[CheckStatus, ...], code: int
) -> None:
    from trader.admin.ctl import market_history  # noqa: PLC0415

    checks = tuple(
        CheckResult(
            check_id=f"T.check{index}",
            title="a check",
            status=status,
            observed="seen",
            required="wanted",
            detail="" if status is CheckStatus.PASS else "the reason",
        )
        for index, status in enumerate(statuses)
    )
    report = PreflightReport(subject="test", created_utc_ns=START_MS * 1_000_000, checks=checks)
    monkeypatch.setattr(market_history, "candles_report", lambda _facts: report)
    result, _ = candles("BTCUSDT", "--tf", "1h", "--limit", "5")
    assert result.code == code
    assert f"exit code {code}" in result.stdout
