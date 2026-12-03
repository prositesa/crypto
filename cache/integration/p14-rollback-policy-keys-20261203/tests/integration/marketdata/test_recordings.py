"""The recordings and the replay machinery themselves (Phase 3, task T18).

A replay is only as good as its data and its driver. These tests check the fixtures (what is in
them, that they hold together, that they are small, that they are described), the REST side that
answers in step with the stream (captured bodies through the real parsers, the exchange's book
derived from the events and proved against a later captured snapshot), and the driver
(deterministic, delivers only to a connection that has subscribed, adds no more than one step to the
lag of a frame, touches no network and no host clock).
"""

import ast
import json
from decimal import Decimal
from pathlib import Path

import pytest

from tests.integration.marketdata.cases import case_recording
from tests.integration.marketdata.matrix import POLICY, clean_run, matrix_recording
from tests.integration.marketdata.recording import (
    ALL_BOOK_TICKER,
    ALL_MARK_PRICE,
    DATA_DIR,
    DSTREAM_MARKET,
    DSTREAM_PUBLIC,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    TICKER_SUFFIX,
    CapturedSnapshot,
    expired_rows,
    load_klines,
    load_recording,
    make_frame,
    render,
)
from tests.integration.marketdata.replay import BUCKET_MS, KEYS, Replay, ReplayResult
from tests.integration.marketdata.replay_rest import ReplayRest
from tests.integration.marketdata.truth import Truth, TruthBook
from tests.unit.domain.order_book_support import load_case
from tests.unit.marketdata.hubkit import Driver, VirtualWaiter
from tests.unit.marketdata.hubrig import drive
from tests.unit.marketdata.support import NOW, run_async
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import StreamHost
from trader_domain.market_ports import MarketRestError, MarketRestFault

PACKAGE = Path(__file__).resolve().parent
LINKS = {FSTREAM_PUBLIC, FSTREAM_MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET}
DATA_LIMIT_BYTES = 330_000
"""The plan allows about 300 KB of fixtures for a task (G8): the files of task T18."""
HARDENING_FILES = {"throttled_w1.json.gz": 40_000}
"""Files added by a later task, each with its own bound (the hardening fix H1-01)."""
LAG_LIMIT_MS = 1_500
GHOSTS = {
    "AERGOUSDT",
    "BDXNUSDT",
    "BNBBTC",
    "BTCSTUSDT",
    "EOSUSDT",
    "FRONTUSDT",
    "MATICUSDT",
    "SXPUSDT",
}


# --- the fixtures --------------------------------------------------------------------------------


def test_the_data_is_small_and_described() -> None:
    files = sorted(path for path in DATA_DIR.iterdir() if path.is_file())
    names = {path.name for path in files}
    assert {
        "README.md",
        "weekend.json.gz",
        "exchange_info_fapi.json.gz",
        "exchange_info_dapi.json.gz",
        "klines_btcusdt.json.gz",
    } <= names
    assert set(HARDENING_FILES) <= names
    task_files = [path for path in files if path.name not in HARDENING_FILES]
    assert sum(path.stat().st_size for path in task_files) < DATA_LIMIT_BYTES
    for path in files:
        if path.name in HARDENING_FILES:
            assert path.stat().st_size < HARDENING_FILES[path.name], path.name
    readme = (DATA_DIR / "README.md").read_text(encoding="utf-8")
    for path in files:
        assert path.name == "README.md" or path.name in readme, f"{path.name} is not described"
    for word in ("CAPTURED", "not SYNTHETIC", "2026-10-10", "whole number of seconds"):
        assert word.lower() in readme.lower()


def test_the_recording_is_time_ordered_and_on_the_four_connections() -> None:
    for name in ("weekend", "usdm"):
        recording = load_recording(name)
        stamps = [frame.t_ms for frame in recording.frames]
        assert stamps == sorted(stamps)
        assert stamps[0] >= 0
        assert stamps[-1] <= recording.window_ms
        assert {frame.link for frame in recording.frames} == LINKS
    assert load_recording("usdm").window_ms == 20_000
    assert load_recording("weekend").window_ms == 78_000


def test_the_heavy_tracks_are_only_in_the_short_recording() -> None:
    weekend, usdm = load_recording("weekend"), load_recording("usdm")
    assert "BTCUSDT" not in weekend.tracked
    assert "BTCUSDT" in usdm.tracked
    assert weekend.watch == ("BTCUSD_PERP", "NVDAUSDT", "NAVERUSDT")
    assert set(usdm.watch) == {"BTCUSD_PERP", "NVDAUSDT", "NAVERUSDT", "BTCUSDT"}
    assert not [f for f in weekend.frames if f.stream == "btcusdt@bookTicker"]
    assert len([f for f in usdm.frames if f.stream == "btcusdt@bookTicker"]) > 500


def test_the_wire_text_of_every_frame_is_its_stream_and_its_data() -> None:
    for frame in load_recording("weekend").frames[:400]:
        assert json.loads(frame.text) == {"stream": frame.stream, "data": frame.data}
        assert frame.text == render(frame.stream, frame.data)
    chinese = [f for f in load_recording("weekend").frames if f.symbol and not f.symbol.isascii()]
    assert chinese  # the Chinese-named symbols are in the session, and their text is kept as it is
    assert all(f.text.encode("utf-8").decode("utf-8") == f.text for f in chinese)


def test_the_streams_are_named_the_way_the_hub_subscribes_to_them() -> None:
    for frame in load_recording("usdm").frames:
        symbol = frame.symbol
        if frame.stream in (ALL_BOOK_TICKER, ALL_MARK_PRICE, "tradingSession"):
            continue
        assert symbol is not None
        name, _, suffix = frame.stream.partition("@")
        assert name == symbol.lower()
        assert suffix in ("bookTicker", "depth@100ms", "markPrice@1s")


def test_every_frame_arrives_after_its_event_and_by_about_the_captured_lag() -> None:
    """The shifts moved arrival and event time together: the lag is the captured one."""
    lags: list[int] = []
    for frame in load_recording("weekend").frames:
        data = frame.data
        if isinstance(data, list):
            lags.extend(
                frame.t_ms - row["E"] + load_recording("weekend").origin_utc_ms for row in data
            )
        elif "E" in data and frame.stream != "tradingSession":
            lags.append(frame.t_ms - data["E"] + load_recording("weekend").origin_utc_ms)
    assert lags
    assert min(lags) >= 0
    ordered = sorted(lags)
    assert ordered[len(ordered) // 2] < 400
    assert ordered[int(len(ordered) * 0.99)] < LAG_LIMIT_MS


def test_the_shifts_are_whole_seconds() -> None:
    shifts = load_recording("weekend").shifts_ms
    assert set(shifts) == {"w3", "w4", "c2", "c3"}
    assert all(value % 1_000 == 0 for value in shifts.values())
    assert shifts["w3"] == 0


def test_every_symbol_of_the_recording_is_listed_but_the_eight_ghosts() -> None:
    recording = load_recording("weekend")
    world = Replay(recording).rest
    listed = {r.symbol for listing in world.listings.values() for r in listing.records}
    seen = {
        s
        for f in recording.frames
        for s in ([r["s"] for r in f.data] if isinstance(f.data, list) else [f.symbol])
        if s
    }
    assert seen - listed == GHOSTS
    assert len(listed) == 97
    trading = [r for listing in world.listings.values() for r in listing.records if r.is_trading]
    assert len(trading) == 93


def test_the_quiet_tradifi_symbols_have_a_rest_row_and_no_stream_row() -> None:
    recording = load_recording("weekend")
    spoke = {
        f.symbol
        for f in recording.frames
        if f.stream == ALL_BOOK_TICKER or f.stream.endswith(TICKER_SUFFIX)
    }
    rows = {row["symbol"]: row for venue_rows in recording.pre_rest.values() for row in venue_rows}
    world = Replay(recording).rest
    tradifi = [
        r.symbol
        for r in world.listings[ContractVenue.USD_M].records
        if r.is_trading and r.family.value == "TRADIFI_PERPETUAL"
    ]
    quiet = [symbol for symbol in tradifi if symbol not in spoke]
    assert len(quiet) == 32
    for symbol in quiet:
        row = rows[symbol]
        assert Decimal(row["bidPrice"]) > 0
        assert Decimal(row["askPrice"]) > 0
        assert row["lastUpdateId"] < min(
            f.data["u"] for f in recording.frames if f.stream == ALL_BOOK_TICKER
        )


def test_the_kline_recording_follows_the_history_page() -> None:
    klines = load_klines()
    assert len(klines.history_rows) == 498
    assert len(klines.frames) == 124
    assert klines.history_rows[-1][6] + 1 == next(
        data["k"]["t"] for _, data in klines.frames if data["k"]["x"]
    )
    assert klines.origin_utc_ms % 1_000 == 384  # 08:00:56.384 (the capture of 08:05:56 moved back)


# --- the REST side -------------------------------------------------------------------------------


def make_world(at_ms: int) -> tuple[ReplayRest, Driver, ManualClock]:
    recording = load_recording("weekend")
    clock = ManualClock((recording.origin_utc_ms + at_ms) * NS_PER_MS, NOW)
    waiter = VirtualWaiter(clock)
    return ReplayRest(clock, waiter, recording), Driver(clock, waiter), clock


def test_the_listings_are_the_captured_bodies_through_the_real_parser() -> None:
    rest, driver, _ = make_world(0)

    async def main() -> None:
        usd = await drive(driver, rest.fetch_listing(ContractVenue.USD_M))
        coin = await drive(driver, rest.fetch_listing(ContractVenue.COIN_M))
        assert (len(usd.records), len(coin.records)) == (72, 25)
        btc = usd.get("BTCUSDT")
        assert btc is not None
        assert btc.tick_size > 0
        assert btc.percent_price_up is not None
        pending = [r for r in usd.records if r.status_raw == "PENDING_TRADING"]
        settling = [r for r in usd.records if r.status_raw == "SETTLING"]
        assert pending
        assert len(settling) == 3
        assert coin.get("BTCUSD_PERP") is not None

    run_async(main())


def test_the_first_read_of_a_book_is_the_captured_snapshot_at_the_moment_it_arrived() -> None:
    rest, driver, clock = make_world(5_000)
    snapshot = next(s for s in rest.recording.snapshots if s.symbol == "NVDAUSDT")

    async def main() -> None:
        started = clock.monotonic_ns()
        body = await drive(driver, rest.fetch_depth(ContractVenue.USD_M, "NVDAUSDT", 1000), 3)
        assert body.last_update_id == snapshot.body["lastUpdateId"]
        assert body.requested_limit == 1000
        assert len(body.bids) == len(snapshot.body["bids"]) == 1000
        waited_ms = (clock.monotonic_ns() - started) // NS_PER_MS
        assert waited_ms >= snapshot.response_ms - 5_000  # it was not served before it arrived
        assert rest.captured_served == [("NVDAUSDT", snapshot.response_ms)]

    run_async(main())


def test_a_later_read_is_the_exchanges_book_at_that_moment_cut_to_the_limit() -> None:
    rest, driver, _ = make_world(5_000)

    async def main() -> None:
        first = await drive(driver, rest.fetch_depth(ContractVenue.USD_M, "NVDAUSDT", 1000), 3)
        await driver.seconds(20)
        second = await drive(driver, rest.fetch_depth(ContractVenue.USD_M, "NVDAUSDT", 100), 2)
        assert second.last_update_id > first.last_update_id
        assert len(second.bids) <= 100
        assert len(second.asks) <= 100
        assert second.requested_limit == 100
        assert rest.derived_served
        assert rest.derived_served[0][0] == "NVDAUSDT"
        assert second.bids[0][0] < second.asks[0][0]

    run_async(main())


def test_the_bulk_book_tickers_hold_the_stream_ids_and_the_expired_contracts() -> None:
    rest, driver, _ = make_world(40_000)

    async def main() -> None:
        batch = await drive(driver, rest.fetch_book_tickers(ContractVenue.USD_M))
        by_symbol = {top.symbol: top for top in batch.tops}
        expired = {row["symbol"] for row in expired_rows(ContractVenue.USD_M)}
        assert expired
        assert expired <= set(by_symbol)
        assert all(not by_symbol[symbol].is_two_sided for symbol in expired)
        # the REST id of a symbol is the update id of its newest stream row at that moment
        newest: dict[str, int] = {}
        for frame in rest.recording.frames:
            exchange_now = rest.recording.origin_utc_ms + 39_900
            if frame.stream == ALL_BOOK_TICKER and frame.data["E"] <= exchange_now:
                newest[frame.data["s"]] = frame.data["u"]
        newest = {symbol: update_id for symbol, update_id in newest.items() if symbol in by_symbol}
        assert newest
        for symbol, update_id in newest.items():
            assert by_symbol[symbol].update_id == update_id, symbol

    run_async(main())


def test_the_server_time_is_the_exchange_clock_at_the_middle_of_the_round_trip() -> None:
    rest, driver, clock = make_world(1_000)

    async def main() -> None:
        started = clock.now_utc_ns()
        served = await drive(driver, rest.fetch_server_time())
        assert served == (started + rest.round_trip_ns // 2) // NS_PER_MS
        rest.offset_ns = 90 * NS_PER_MS
        later = clock.now_utc_ns()
        assert (
            await drive(driver, rest.fetch_server_time())
            == (later + rest.round_trip_ns // 2 + 90 * NS_PER_MS) // NS_PER_MS
        )

    run_async(main())


def test_the_schedule_is_the_captured_one_and_every_group_is_closed_that_saturday() -> None:
    rest, driver, clock = make_world(0)

    async def main() -> None:
        schedule = await drive(driver, rest.fetch_trading_schedule())
        now_ms = clock.now_utc_ns() // NS_PER_MS
        current = [s for s in schedule.sessions if s.start_ms <= now_ms < s.end_ms]
        assert current
        assert all(s.session_type.value == "NO_TRADING" for s in current)

    run_async(main())


def test_a_scripted_failure_reaches_the_hub_like_a_real_one() -> None:
    rest, driver, _ = make_world(0)
    rest.failures["book_tickers"] = [MarketRestError(MarketRestFault.THROTTLED, "429")]

    async def main() -> None:
        with pytest.raises(MarketRestError) as caught:
            await drive(driver, rest.fetch_book_tickers(ContractVenue.USD_M))
        assert caught.value.fault is MarketRestFault.THROTTLED
        batch = await drive(driver, rest.fetch_book_tickers(ContractVenue.USD_M))
        assert batch.tops

    run_async(main())


# --- the exchange's book is proved against a captured snapshot -----------------------------------


def test_the_truth_book_of_a_minute_of_events_is_the_later_snapshot_the_exchange_gave() -> None:
    """The derived book is a fixture, so it is checked on the one capture with two snapshots.

    The book built from the first snapshot and 285 events is the top 100 of the second (task T4).
    """
    case = load_case("xauusdt_chain")
    assert case.next_snapshot is not None
    frames = [
        make_frame(1_000 + index * 100, FSTREAM_PUBLIC, case.stream, event, "universe")
        for index, event in enumerate(case.raw_events)
    ]
    snapshot = CapturedSnapshot(
        symbol=case.symbol,
        venue=ContractVenue.USD_M,
        limit=case.requested_limit,
        response_ms=1_000 + (case.snapshot_after - 1) * 100 + 50,
        group="universe",
        body=case.raw_snapshot,
    )
    book = TruthBook(case.symbol, frames, snapshot)
    book.advance_to_update(case.next_snapshot.last_update_id)
    view = book.view(100)
    assert view is not None
    assert view.last_update_id == case.next_snapshot.last_update_id
    assert view.bids == case.next_snapshot.bids
    assert view.asks == case.next_snapshot.asks


def test_a_truth_book_refuses_events_that_do_not_chain() -> None:
    case = load_case("btcusdt_straddle")
    events = list(case.raw_events)
    del events[case.snapshot_after + 2]  # a hole after the snapshot
    frames = [
        make_frame(1_000 + index * 100, FSTREAM_PUBLIC, case.stream, event, "universe")
        for index, event in enumerate(events)
    ]
    snapshot = CapturedSnapshot(
        symbol=case.symbol,
        venue=ContractVenue.USD_M,
        limit=case.requested_limit,
        response_ms=1_000 + (case.snapshot_after - 1) * 100 + 50,
        group="universe",
        body=case.raw_snapshot,
    )
    book = TruthBook(case.symbol, frames, snapshot)
    with pytest.raises(AssertionError, match="do not chain"):
        book.advance_to_update(events[-1]["u"])


def test_the_truth_answers_from_the_unfaulted_recording_whatever_the_hub_was_given() -> None:
    recording = matrix_recording("weekend")
    truth = Truth(
        recording,
        {r.symbol: r for r in Replay(recording).rest.listings[ContractVenue.USD_M].records},
    )
    row = truth.top_row("NVDAUSDT", recording.origin_utc_ms + 30_000)
    assert row is not None
    older = truth.top_row("NVDAUSDT", recording.origin_utc_ms + 10_000)
    assert older is not None
    assert row["lastUpdateId"] >= older["lastUpdateId"]
    before_the_window = truth.top_row("NVDAUSDT", 0)
    assert before_the_window is None or before_the_window["lastUpdateId"] <= older["lastUpdateId"]


# --- the driver ----------------------------------------------------------------------------------


def trace_of(result: ReplayResult) -> list[tuple[int, str, str, bool]]:
    return [
        (second, symbol, verdict.state.value, verdict.gate_open)
        for second in result.trace.seconds
        for symbol, verdict in sorted(result.trace.symbols[second].items())
    ]


def test_a_replay_is_deterministic() -> None:
    recording = matrix_recording("weekend")
    first = Replay(recording, policy_overrides=POLICY, until_ms=16_000).run()
    second = Replay(recording, policy_overrides=POLICY, until_ms=16_000).run()
    assert trace_of(first) == trace_of(second)
    assert first.delivered == second.delivered
    assert first.delivered > 300
    assert first.diagnostics.sync == second.diagnostics.sync


def test_a_frame_for_a_stream_nobody_subscribed_is_dropped_and_counted() -> None:
    recording = matrix_recording("weekend")
    extra = make_frame(
        15_000,
        FSTREAM_PUBLIC,
        "ethusdt@aggTrade",
        {"e": "aggTrade", "s": "ETHUSDT", "E": 1},
        "universe",
    )
    replay = Replay(recording, frames=(*recording.frames, extra), until_ms=17_000)
    result = replay.run()
    assert result.dropped_unsubscribed >= 1
    assert result.dropped_no_peer == 0


def test_a_frame_for_a_connection_that_is_down_is_dropped_and_counted() -> None:
    recording = matrix_recording("weekend")
    replay = Replay(recording, until_ms=14_000)

    def cut(running: Replay) -> None:
        for peer in running.rig.peers(KEYS[DSTREAM_PUBLIC]):
            peer.reset_peer()

    replay.at(10_000, "down", cut)
    result = replay.run()
    assert result.dropped_no_peer + result.dropped_unsubscribed > 0


def test_a_frame_waits_less_than_one_step_for_its_delivery() -> None:
    result = clean_run("weekend", 20_000)
    assert 0 <= result.max_delay_ms < BUCKET_MS == 100
    lag = result.rig.hub.health().lag
    assert lag is not None  # the lag the hub measures is the captured one plus that step at most
    assert lag.p50 is not None
    assert lag.p95 is not None
    assert 0 < lag.p50 < 500
    assert lag.p95 < 700


def test_every_connection_of_the_hub_was_used_and_none_leaked() -> None:
    result = clean_run("weekend", 20_000)
    assert result.rig.transport.live_sessions == ()
    assert result.rig.hub.live_tasks == 0
    health = result.rig.hub.health()
    assert health.parse_errors == 0
    assert {c.connection_id for c in result.diagnostics.links} == {
        "fstream/public",
        "fstream/market",
        "dstream/public",
        "dstream/market",
    }
    assert StreamHost.FSTREAM.value == "fstream"


def test_the_case_recordings_swap_in_the_captured_events_of_their_symbol_only() -> None:
    case = load_case("nvdausdt_equal_end")
    recording = case_recording(case)
    depth = [f for f in recording.frames if f.stream == case.stream]
    assert [f.data for f in depth] == list(case.raw_events)
    assert recording.watch == ("NVDAUSDT",)
    assert len(recording.snapshots) == 1
    assert recording.snapshots[0].response_ms > depth[case.snapshot_after - 1].t_ms


# --- no network, no host clock ---------------------------------------------------------


BANNED_IMPORTS = {
    "socket",
    "ssl",
    "websockets",
    "httpx",
    "httpx2",
    "urllib",
    "http",
    "requests",
    "aiohttp",
    "subprocess",
    "time",
    "datetime",
}


def modules() -> list[Path]:
    return sorted(PACKAGE.glob("*.py"))


@pytest.mark.parametrize("path", modules(), ids=lambda path: path.stem)
def test_no_module_of_the_suite_reaches_the_network_or_the_host_clock(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            names = [node.module]
        for name in names:
            assert name.split(".")[0] not in BANNED_IMPORTS, f"{path.name} imports {name}"
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert not (
                node.func.attr == "sleep"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "time"
            )


def test_the_module_docstrings_name_their_task() -> None:
    for path in modules():
        doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8")))
        assert doc is not None, path.name
        assert "T18" in doc, path.name
