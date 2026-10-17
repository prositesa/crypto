"""The ctl against the REAL ``BinanceAdapter`` and the REAL transport, on a loopback fake exchange.

Nothing in these tests is mocked below the command line: a generated Ed25519 key signs the reads,
the transport sends them over a socket, and the fake exchange verifies the signature, the key
header and the timestamp window the way the real one does, and records every request. The bodies
are SYNTHETIC (``fake_exchange``). The tests run on both transport implementations.

What they prove: the commands read what they should, in both order stores; no request but GET is
ever sent; a refused signature stops the run after the first signed request; the clock offset
corrects the timestamp; and nothing secret reaches stdout, stderr or the logs.
"""

import logging
import re
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from tests.unit.ctl.fake_exchange import (
    COIN_M,
    FUTURES,
    SIGNATURE_PARAM,
    SIGNED_PATHS,
    SPOT,
    Responder,
    algo_order_row,
    clean_bodies,
    open_position_row,
)
from tests.unit.ctl.support import LABEL, LEVERAGE_CHECK, NO_READ_IN_PHASE_2, unknown_check_ids
from tests.unit.ctl.world import World, world
from tests.unit.vault.support import leaked_fragments
from trader.adapters.base.transport import TransportKind
from trader.admin.ctl.exit_codes import (
    EXIT_CHECK_FAILED,
    EXIT_NOT_RUN,
    EXIT_OK,
    EXIT_UNVERIFIED,
)
from trader_domain.clock import SystemClock

STATUS = ("exchange", "status", "--symbols", "BTCUSDT,ETHUSDT")
KINDS = [TransportKind.HTTPX2, TransportKind.STDLIB]
SIGNED_ORDER = [
    "/fapi/v1/accountConfig",
    "/fapi/v3/balance",
    "/fapi/v3/account",
    "/fapi/v3/positionRisk",
    "/fapi/v1/openAlgoOrders",  # algo store first: a triggered stop moves to the normal one (F3)
    "/fapi/v1/openOrders",
    "/fapi/v1/symbolConfig",
    "/fapi/v1/apiTradingStatus",
    "/sapi/v1/account/apiRestrictions",
]
LISTING_ORDER = ["/fapi/v1/exchangeInfo", "/fapi/v1/ticker/bookTicker"]
"""The public cross-check of the listing: the listing, then the live book (after one time read)."""
COIN_M_ORDER = ["/dapi/v1/openOrders", "/dapi/v1/positionRisk"]
"""The COIN-M side, last: the orders first (as the algo store before the normal one), then the
positions, on the COIN-M host."""
DEFAULT_CLOCK_PROBES = 8
WARM_UP_PROBES = 1
"""The throw-away reading that opens the connection of a clock round; it is never a sample."""
TEN_MINUTES_NS = 600 * 1_000_000_000
MS_PER_HOUR = 3_600_000
MAX_SKEW_S = 120
"""The moment printed in the wait notice is the report's own; it differs from the moment the test
read the clock by the duration of the run (a few seconds on a loaded machine)."""


def _signatures(w: World) -> list[str]:
    return [value for r in w.exchange.requests for key, value in r.query if key == SIGNATURE_PARAM]


def _assert_all_reads_were_signed_correctly(w: World) -> None:
    signed = w.exchange.signed_requests()
    assert signed, "no signed request reached the exchange"
    for record in signed:
        assert record.signature_ok, record.path
        assert record.timestamp_ok, record.path
        assert record.query[-1][0] == SIGNATURE_PARAM, record.path
        assert [name for name, _ in record.query[-3:-1]] == ["recvWindow", "timestamp"]


# --- the whole status run ------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_status_reads_everything_signs_correctly_and_fails_no_check(kind: TransportKind) -> None:
    with world(kind=kind) as w:
        result = w.run(*STATUS)
        # Nothing fails, but BX-DC-13 also asks for a leverage cap, which Phase 2 cannot judge
        # (nobody has configured one): UNKNOWN, so never exit 0 (F2). The COIN-M side is read.
        assert result.code == EXIT_UNVERIFIED, result.stdout + result.stderr
        assert result.stderr == ""
        assert "[FAIL]" not in result.stdout
        assert unknown_check_ids(result.stdout) == NO_READ_IN_PHASE_2 | {LEVERAGE_CHECK}
        assert "NOT VERIFIED: nothing failed, but 1 of 16 checks" in result.stdout
        assert "[PASS]    BX-FLT-01.listing_live" in result.stdout
        assert "[PASS]    BX-DC-13.api_trading_status" in result.stdout
        assert "[PASS]    BX-DC-13.coinm_flat" in result.stdout
        assert w.exchange.methods() == {"GET"}
        # The clock round, then one raw time read just before the listing.
        assert (
            w.exchange.paths().count("/fapi/v1/time") == WARM_UP_PROBES + DEFAULT_CLOCK_PROBES + 1
        )
        assert [p for p in w.exchange.paths() if p != "/fapi/v1/time"] == (
            SIGNED_ORDER + LISTING_ORDER + COIN_M_ORDER
        )
        assert w.exchange.paths()[-5:] == ["/fapi/v1/time", *LISTING_ORDER, *COIN_M_ORDER]
        for public in w.exchange.requests[-5:-2]:
            assert not public.signed
            assert not public.has_key_header  # the listing check sends no key and signs nothing
        assert w.exchange.paths(COIN_M) == COIN_M_ORDER
        assert not set(COIN_M_ORDER) & set(w.exchange.paths(FUTURES))
        _assert_all_reads_were_signed_correctly(w)
        assert w.exchange.paths(SPOT) == ["/sapi/v1/account/apiRestrictions"]
        assert "/sapi/v1/account/apiRestrictions" not in w.exchange.paths(FUTURES)
        assert not w.exchange.requests[0].has_key_header
        assert w.exchange.requests[0].path == "/fapi/v1/time"
        assert f"SQLite {sqlite3.sqlite_version}" in result.stdout


def test_both_order_stores_are_read_and_a_working_algo_order_alone_fails() -> None:
    bodies = {"/fapi/v1/openAlgoOrders": [algo_order_row("ETHUSDT")]}
    with world(bodies=bodies) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert "/fapi/v1/openOrders" in w.exchange.paths()
        assert "/fapi/v1/openAlgoOrders" in w.exchange.paths()
        assert "normal store 0   algo store 1" in result.stdout
        assert "[FAIL]" in result.stdout
        assert "BX-DC-13.foreign_state" in result.stdout


def test_an_open_position_fails_and_is_listed() -> None:
    with world(bodies={"/fapi/v3/positionRisk": [open_position_row("BTCUSDT")]}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert "BTCUSDT       LONG  size 0.01" in result.stdout


def test_hedge_mode_and_a_withdrawal_permission_each_fail() -> None:
    config = dict(clean_bodies(1)["/fapi/v1/accountConfig"])  # type: ignore[call-overload]
    config["dualSidePosition"] = True
    restrictions = dict(clean_bodies(1)["/sapi/v1/account/apiRestrictions"])  # type: ignore[call-overload]
    restrictions["enableWithdrawals"] = True
    with world(
        bodies={
            "/fapi/v1/accountConfig": config,
            "/sapi/v1/account/apiRestrictions": restrictions,
        }
    ) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert "[FAIL]    BX-DC-13.position_mode" in result.stdout
        assert "[FAIL]    BX-DC-14.no_withdrawal_or_transfer" in result.stdout


def test_a_read_key_that_may_trade_futures_fails_the_status_and_is_not_a_warn() -> None:
    """SAFE-05, F4: the user ticked futures trading on the read key; the exit code must say so."""
    restrictions = dict(clean_bodies(1)["/sapi/v1/account/apiRestrictions"])  # type: ignore[call-overload]
    restrictions["enableFutures"] = True
    with world(bodies={"/sapi/v1/account/apiRestrictions": restrictions}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert "[FAIL]    BX-DC-14.futures_permission" in result.stdout
        assert "[WARN]    BX-DC-14.futures_permission" not in result.stdout
        failed = [line for line in result.stdout.splitlines() if "[FAIL]" in line]
        assert len(failed) == 1
        assert "PASSED" not in result.stdout


def test_a_flag_missing_from_the_restrictions_answer_is_unknown_not_off() -> None:
    restrictions = dict(clean_bodies(1)["/sapi/v1/account/apiRestrictions"])  # type: ignore[call-overload]
    del restrictions["permitsUniversalTransfer"]
    with world(bodies={"/sapi/v1/account/apiRestrictions": restrictions}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert "[UNKNOWN] BX-DC-14.no_withdrawal_or_transfer" in result.stdout


def test_options_and_fix_flags_missing_from_the_answer_are_a_note_not_an_unknown() -> None:
    """They are outside the core set (decision G6): an answer without them adds no UNKNOWN."""
    restrictions = dict(clean_bodies(1)["/sapi/v1/account/apiRestrictions"])  # type: ignore[call-overload]
    del restrictions["enableVanillaOptions"]
    del restrictions["enableFixApiTrade"]
    with world(bodies={"/sapi/v1/account/apiRestrictions": restrictions}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert unknown_check_ids(result.stdout) == NO_READ_IN_PHASE_2 | {LEVERAGE_CHECK}
        assert "[PASS]    BX-DC-14.other_trading_permissions" in result.stdout
        assert "enableFixApiTrade not reported" in " ".join(result.stdout.split())


@pytest.mark.parametrize("name", ["enableVanillaOptions", "enableFixApiTrade"])
def test_an_options_or_fix_flag_that_is_not_a_boolean_makes_every_key_check_unknown(
    name: str,
) -> None:
    restrictions = dict(clean_bodies(1)["/sapi/v1/account/apiRestrictions"])  # type: ignore[call-overload]
    restrictions[name] = "false"
    with world(bodies={"/sapi/v1/account/apiRestrictions": restrictions}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert unknown_check_ids(result.stdout) >= {
            "BX-DC-14.no_withdrawal_or_transfer",
            "BX-DC-14.trading_scope",
            "BX-DC-14.futures_permission",
            "BX-DC-14.other_trading_permissions",
        }
        assert "[PASS]    BX-DC-14.other_trading_permissions" not in result.stdout
        assert name in " ".join(result.stdout.split())


# --- a refusal -----------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_a_refused_signature_stops_after_the_first_signed_request(kind: TransportKind) -> None:
    refusal = (401, {"code": -2015, "msg": "Invalid API-key, IP, or permissions for action."})
    with world(kind=kind, refuse_signed=refusal) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert [r.path for r in w.exchange.signed_requests()] == ["/fapi/v1/accountConfig"]
        assert "BX-PROBE-14 [NOT_ACCEPTED]" in result.stdout
        assert "code -2015" in result.stdout
        assert "not attempted: stopped after account_config" in result.stdout
        assert w.exchange.paths(SPOT) == []
        assert "Invalid API-key" not in result.stdout


def test_an_ip_ban_is_not_repeated() -> None:
    ban = (418, {"code": -1003, "msg": "Way too many requests; IP banned."})
    with world(refuse_signed=ban) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert len(w.exchange.signed_requests()) == 1
        assert "HTTP 418" in result.stdout


def _ban_with_retry_after(seconds: str | None) -> Responder:
    """Answer every signed path with a 418 (and a Retry-After of ``seconds`` when given)."""
    headers = {} if seconds is None else {"Retry-After": seconds}

    def responder(_host: str, path: str) -> tuple[int, object, dict[str, str]] | None:
        if path not in SIGNED_PATHS:
            return None
        return 418, {"code": -1003, "msg": "Way too many requests; IP banned."}, dict(headers)

    return responder


def _flat(text: str) -> str:
    return " ".join(text.split())


@pytest.mark.parametrize("kind", KINDS)
def test_a_418_with_a_retry_after_tells_the_user_when_to_run_again(kind: TransportKind) -> None:
    """SAFE-03: a new process forgets the ban, so the report must name the time to wait for."""
    with world(kind=kind) as w:
        w.exchange.responder = _ban_with_retry_after("7200")
        started = SystemClock().now_utc()
        result = w.run(*STATUS)
        flat = _flat(result.stdout)
        assert result.code == EXIT_UNVERIFIED
        assert len(w.exchange.signed_requests()) == 1
        assert "WAIT BEFORE RUNNING AGAIN" in result.stdout
        assert "banned this IP address (HTTP 418)" in flat
        assert "The exchange asked for a wait of 7200 s (its Retry-After)." in flat
        assert "Retry-After 7200 s" in flat  # also in the failure summary of the check
        assert "does not remember the wait between runs" in flat
        found = re.search(r"again before (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) UTC\.", flat)
        assert found is not None, flat
        until = datetime.strptime(found.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
        expected = started + timedelta(seconds=7200)
        assert abs((until - expected).total_seconds()) < MAX_SKEW_S


def test_a_418_without_a_retry_after_names_the_documented_minimum_and_says_to_wait_longer() -> None:
    with world() as w:
        w.exchange.responder = _ban_with_retry_after(None)
        result = w.run(*STATUS)
        flat = _flat(result.stdout)
        assert "WAIT BEFORE RUNNING AGAIN" in result.stdout
        assert "The exchange sent no Retry-After, so 120 s is only a minimum" in flat
        assert "a ban lasts from 2 minutes to 3 days, BX-RL-03" in flat
        assert "wait longer" in flat
        assert "Retry-After 120 s" not in flat  # the minimum is ours, not the exchange's word


def test_a_run_that_was_not_limited_prints_no_wait_notice() -> None:
    with world() as w:
        assert "WAIT BEFORE RUNNING AGAIN" not in w.run(*STATUS).stdout
        assert "WAIT BEFORE RUNNING AGAIN" not in w.run("exchange", "ping").stdout


def test_a_ping_that_is_banned_also_tells_the_user_to_wait() -> None:
    with world() as w:
        w.exchange.responder = lambda _host, _path: (
            429,
            {"code": -1003, "msg": "Too many requests."},
            {"Retry-After": "90"},
        )
        result = w.run("exchange", "ping")
        flat = _flat(result.stdout)
        assert result.code == EXIT_UNVERIFIED
        assert "limited this IP address (HTTP 429)" in flat
        assert "asked for a wait of 90 s" in flat
        assert len(w.exchange.requests) == 1  # nothing was sent after the first 429


def test_an_answer_that_does_not_parse_is_unknown_never_empty() -> None:
    with world(bodies={"/fapi/v3/positionRisk": {"unexpected": "shape"}}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert "OPEN POSITIONS\n  not read:" in result.stdout
        assert "none" not in result.stdout.split("OPEN POSITIONS")[1].split("WORKING ORDERS")[0]


# --- apiTradingStatus: the lock of the exchange, through the real adapter ------------------------

TRADING_PATH = "/fapi/v1/apiTradingStatus"
TRADING_LINE = "BX-DC-13.api_trading_status"


def _locked_body(recover_ms: int | None) -> dict[str, object]:
    """The answer of an account whose BTCUSDT is locked (SYNTHETIC, keys of the official page)."""
    return {
        "indicators": {
            "BTCUSDT": [
                {
                    "indicator": "UFR",
                    "value": 0.05,
                    "triggerValue": 0.995,
                    "plannedRecoverTime": 0 if recover_ms is None else recover_ms,
                    "isLocked": True,
                }
            ]
        },
        "updateTime": _now_ms(),
    }


@pytest.mark.parametrize("kind", KINDS)
def test_a_locked_account_fails_the_status_and_names_the_symbol_the_indicator_and_the_time(
    kind: TransportKind,
) -> None:
    recover_ms = _now_ms() + 2 * MS_PER_HOUR
    with world(kind=kind, bodies={TRADING_PATH: _locked_body(recover_ms)}) as w:
        result = w.run(*STATUS)
        flat = _flat(result.stdout)
        assert result.code == EXIT_CHECK_FAILED, result.stdout + result.stderr
        assert f"[FAIL]    {TRADING_LINE}" in result.stdout
        failed = [line for line in result.stdout.splitlines() if "[FAIL]" in line]
        assert len(failed) == 1
        recovery = datetime.fromtimestamp(recover_ms / 1000, tz=UTC).strftime("%Y-%m-%d %H:%M:%S")
        assert f"BTCUSDT UFR locked, recovers {recovery} UTC (value 0.05, trigger 0.995)" in flat
        assert "Trading is blocked by the exchange until the planned recovery time" in flat
        assert "BLOCKS TRADING" in result.stdout
        assert "PASSED" not in result.stdout
        _assert_all_reads_were_signed_correctly(w)
        assert w.exchange.paths().count(TRADING_PATH) == 1
        (request,) = [r for r in w.exchange.requests if r.path == TRADING_PATH]
        assert request.method == "GET"
        assert "symbol" not in dict(request.query)  # the whole account, weight 10


def test_an_unlocked_entry_with_a_recovery_time_still_ahead_fails_too() -> None:
    body = _locked_body(_now_ms() + MS_PER_HOUR)
    body["indicators"]["BTCUSDT"][0]["isLocked"] = False  # type: ignore[index]
    with world(bodies={TRADING_PATH: body}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert f"[FAIL]    {TRADING_LINE}" in result.stdout
        assert "BTCUSDT UFR not locked, recovers" in _flat(result.stdout)


def test_a_lock_whose_time_has_passed_unlocked_passes() -> None:
    body = _locked_body(_now_ms() - MS_PER_HOUR)
    body["indicators"]["BTCUSDT"][0]["isLocked"] = False  # type: ignore[index]
    with world(bodies={TRADING_PATH: body}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert f"[PASS]    {TRADING_LINE}" in result.stdout


def test_an_account_with_no_indicator_passes() -> None:
    with world(bodies={TRADING_PATH: {"indicators": {}, "updateTime": 0}}) as w:
        result = w.run(*STATUS)
        assert f"[PASS]    {TRADING_LINE}" in result.stdout
        assert "the exchange reports no indicator" in result.stdout


@pytest.mark.parametrize(
    "body",
    [
        {"unexpected": "shape"},
        {"indicators": []},
        {"indicators": {"BTCUSDT": [{"indicator": "UFR", "plannedRecoverTime": 0}]}},  # no isLocked
        {"indicators": {"BTCUSDT": [{"indicator": "UFR", "isLocked": False}]}},  # no recovery
    ],
    ids=["other-shape", "list", "no-isLocked", "no-plannedRecoverTime"],
)
def test_an_answer_this_code_does_not_understand_is_unknown_never_a_pass(
    body: dict[str, object],
) -> None:
    with world(bodies={TRADING_PATH: body}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert f"[UNKNOWN] {TRADING_LINE}" in result.stdout
        assert f"[PASS]    {TRADING_LINE}" not in result.stdout
        section = result.stdout.split("TRADING STATUS")[1].split("API KEY RESTRICTIONS")[0]
        assert "not read:" in section
        assert "INDETERMINATE (parse:" in section


def test_a_rate_limit_on_this_read_alone_stops_the_run_and_tells_the_user_to_wait() -> None:
    with world() as w:
        w.exchange.responder = lambda _host, path: (
            (429, {"code": -1003, "msg": "Too many requests."}, {"Retry-After": "45"})
            if path == TRADING_PATH
            else None
        )
        result = w.run(*STATUS)
        flat = _flat(result.stdout)
        assert result.code == EXIT_UNVERIFIED
        assert f"[UNKNOWN] {TRADING_LINE}" in result.stdout
        assert "limited this IP address (HTTP 429)" in flat
        assert "asked for a wait of 45 s" in flat
        paths = w.exchange.paths()
        assert paths[-1] == TRADING_PATH  # nothing was sent after it
        assert "/sapi/v1/account/apiRestrictions" not in paths


def test_a_refused_signature_on_this_read_alone_is_unknown_and_stops_the_run() -> None:
    with world() as w:
        w.exchange.responder = lambda _host, path: (
            (401, {"code": -2015, "msg": "Invalid API-key, IP, or permissions for action."}, {})
            if path == TRADING_PATH
            else None
        )
        result = w.run(*STATUS)
        assert result.code == EXIT_UNVERIFIED
        assert f"[UNKNOWN] {TRADING_LINE}" in result.stdout
        assert "code -2015" in result.stdout
        assert "not attempted: stopped after api_trading_status" in result.stdout
        assert w.exchange.paths(SPOT) == []


def test_ping_never_asks_for_the_trading_status() -> None:
    with world() as w:
        result = w.run("exchange", "ping")
        assert TRADING_PATH not in w.exchange.paths()
        assert TRADING_LINE not in result.stdout


# --- the clock -----------------------------------------------------------------------------------


def test_a_server_clock_ten_minutes_ahead_fails_the_clock_check_but_signing_stays_correct() -> None:
    with world(server_offset_ns=TEN_MINUTES_NS) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert "[FAIL]    DP-HC05" in result.stdout
        assert "OFFSET_ALARM" in result.stdout
        assert "offset +600" in result.stdout
        _assert_all_reads_were_signed_correctly(w)
        failed = [line for line in result.stdout.splitlines() if "[FAIL]" in line]
        assert len(failed) == 1


# --- ping ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_ping_sends_twelve_unsigned_gets_to_the_futures_host_only(kind: TransportKind) -> None:
    with world(kind=kind) as w:
        result = w.run("exchange", "ping")
        assert result.code == EXIT_OK, result.stdout + result.stderr
        clock_round = WARM_UP_PROBES + DEFAULT_CLOCK_PROBES
        assert w.exchange.paths() == ["/fapi/v1/time"] * (1 + clock_round) + LISTING_ORDER
        assert "[PASS]    PING.exchange_info" in result.stdout
        assert not any(r.has_key_header for r in w.exchange.requests)
        assert not any(name == SIGNATURE_PARAM for r in w.exchange.requests for name, _ in r.query)
        assert w.exchange.paths(SPOT) == []
        assert w.exchange.methods() == {"GET"}
        assert "PASSED: 3 of 3 checks passed" in result.stdout


def test_ping_needs_no_key_at_all() -> None:
    with world(generate_key=False) as w:
        result = w.run("exchange", "ping")
        assert result.code == EXIT_OK, result.stdout + result.stderr


def test_ping_can_lower_the_number_of_clock_probes() -> None:
    with world() as w:
        result = w.run("exchange", "ping", "--clock-samples", "2")
        assert result.code == EXIT_OK, result.stdout + result.stderr
        assert w.exchange.paths().count("/fapi/v1/time") == 1 + WARM_UP_PROBES + 2
        assert w.exchange.paths().count("/fapi/v1/exchangeInfo") == 1
        assert w.exchange.paths().count("/fapi/v1/ticker/bookTicker") == 1


# --- the listing against the live book, through the real adapter and transport -------------------

BOOK_PATH = "/fapi/v1/ticker/bookTicker"
INFO_PATH = "/fapi/v1/exchangeInfo"
FROZEN_STAMP_LAG_MS = 63_000_000
"""17.5 hours: how far behind the exchange clock ``exchangeInfo.serverTime`` was on 2026-10-10."""
MS_PER_DAY = 86_400_000


def _book_row(symbol: str, time_ms: int) -> dict[str, object]:
    return {
        "symbol": symbol,
        "bidPrice": "100.10",
        "bidQty": "4.310",
        "askPrice": "100.20",
        "askQty": "9.000",
        "time": time_ms,
    }


def _now_ms() -> int:
    return SystemClock().now_utc_ns() // 1_000_000


def _book_of(*symbols: str) -> list[dict[str, object]]:
    return [_book_row(symbol, _now_ms()) for symbol in symbols]


@pytest.mark.parametrize("kind", KINDS)
def test_a_frozen_listing_stamp_with_current_content_passes_and_is_only_an_observation(
    kind: TransportKind,
) -> None:
    """2026-10-10: the stamp was 17.5 hours behind, the symbols were current. No WARN for ever."""
    now_ms = _now_ms()
    info = clean_bodies(now_ms)[INFO_PATH]
    assert isinstance(info, dict)
    stale_stamp = {**info, "serverTime": now_ms - FROZEN_STAMP_LAG_MS}
    with world(kind=kind, bodies={INFO_PATH: stale_stamp}) as w:
        result = w.run("exchange", "ping")
        flat = _flat(result.stdout)
        assert result.code == EXIT_OK, result.stdout + result.stderr
        assert "[PASS]    PING.exchange_info" in result.stdout
        assert "[WARN]" not in result.stdout
        assert (
            "listing stamp (exchangeInfo.serverTime): 17.5 hours behind the exchange clock" in flat
        )
        assert "not a freshness proof" in flat


def test_a_listing_that_misses_a_live_symbol_warns_in_the_ping_and_the_exit_code_stays_zero() -> (
    None
):
    with world(bodies={BOOK_PATH: _book_of("BTCUSDT", "ETHUSDT", "NEWUSDT")}) as w:
        result = w.run("exchange", "ping")
        flat = _flat(result.stdout)
        assert result.code == EXIT_OK  # a WARN passes
        assert "[WARN]    PING.exchange_info" in result.stdout
        assert "not in the listing and not an expired delivery contract: NEWUSDT" in flat
        assert "WARN (it passes; read its reason under CHECKS): PING.exchange_info" in flat


def test_a_trading_symbol_with_no_live_row_warns_in_the_ping_and_the_status() -> None:
    with world(bodies={BOOK_PATH: _book_of("BTCUSDT")}) as w:
        ping = w.run("exchange", "ping")
        assert ping.code == EXIT_OK
        assert "[WARN]    PING.exchange_info" in ping.stdout
        assert "with no live book row: ETHUSDT" in _flat(ping.stdout)
        status = w.run(*STATUS)
        assert status.code == EXIT_UNVERIFIED  # the two Phase 2 UNKNOWN checks, as always
        assert "[WARN]    BX-FLT-01.listing_live" in status.stdout
        assert "with no live book row: ETHUSDT" in _flat(status.stdout)


def test_an_expired_delivery_contract_in_the_live_book_does_not_warn() -> None:
    yesterday = SystemClock().now_utc() - timedelta(days=1)
    expired = f"BTCUSDT_{yesterday:%y%m%d}"
    today = f"BTCUSDT_{SystemClock().now_utc():%y%m%d}"
    with world(bodies={BOOK_PATH: _book_of("BTCUSDT", "ETHUSDT", expired)}) as w:
        result = w.run("exchange", "ping")
        assert result.code == EXIT_OK
        assert "[PASS]    PING.exchange_info" in result.stdout
        assert f"1 expired delivery contract still in the book: {expired}" in _flat(result.stdout)
    with world(bodies={BOOK_PATH: _book_of("BTCUSDT", "ETHUSDT", today)}) as w:
        result = w.run("exchange", "ping")
        assert "[WARN]    PING.exchange_info" in result.stdout  # dated today: not expired yet


def test_a_live_book_that_cannot_be_read_makes_the_ping_unknown_never_a_pass() -> None:
    with world() as w:
        w.exchange.responder = lambda _host, path: (
            (500, {"code": -1000, "msg": "unknown error"}, {}) if path == BOOK_PATH else None
        )
        result = w.run("exchange", "ping")
        assert result.code == EXIT_UNVERIFIED
        assert "[UNKNOWN] PING.exchange_info" in result.stdout
        assert "[PASS]    PING.exchange_info" not in result.stdout
        assert "LIVE BOOK" in result.stdout
        assert "not read:" in result.stdout.split("LIVE BOOK")[1].split("READ NOTES")[0]


def test_a_book_row_that_does_not_parse_is_a_read_note_and_the_run_goes_on() -> None:
    rows = [
        *_book_of("BTCUSDT", "ETHUSDT"),
        {**_book_row("ODDUSDT", _now_ms()), "bidPrice": "oops"},
    ]
    with world(bodies={BOOK_PATH: rows}) as w:
        result = w.run("exchange", "ping")
        flat = _flat(result.stdout)
        assert result.code == EXIT_OK
        assert "rows left out of the live book: 1; not used: ODDUSDT (bookTicker.bid_price:" in flat
        assert "1 book rows could not be read and were not used" in flat


def test_the_ping_and_the_status_send_no_key_to_the_listing_reads() -> None:
    with world() as w:
        w.run("exchange", "ping")
        w.run(*STATUS)
        listing = [r for r in w.exchange.requests if r.path in {INFO_PATH, BOOK_PATH}]
        assert len(listing) == 4  # one listing and one book per run
        assert all(r.query == () and not r.has_key_header for r in listing)


# --- a key that is not ready: nothing is sent ----------------------------------------------------


def test_without_an_api_key_id_nothing_is_sent_and_the_fix_is_named() -> None:
    with world(set_api_key_id=False) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_NOT_RUN
        assert f"key set-id {LABEL}" in result.stderr
        assert w.exchange.requests == []


def test_without_a_key_pair_nothing_is_sent_and_the_fix_is_named() -> None:
    with world(generate_key=False) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_NOT_RUN
        assert f"key generate {LABEL}" in result.stderr
        assert w.exchange.requests == []


def test_a_pair_without_its_private_key_is_refused_before_a_request_and_the_fix_is_named() -> None:
    """The check moved from ``read_key`` to the signer (SAFE-08); the user sees the same refusal."""
    with world() as w:
        from trader.admin.vault.keypairs import private_entry  # noqa: PLC0415

        w.vault.delete(private_entry(LABEL))
        result = w.run(*STATUS)
        assert result.code == EXIT_NOT_RUN
        assert "no private key" in result.stderr
        assert f"key delete {LABEL}" in result.stderr
        assert w.exchange.requests == []


def test_a_damaged_private_key_is_refused_before_anything_is_sent() -> None:
    with world() as w:
        from trader.admin.vault.keypairs import private_entry  # noqa: PLC0415
        from trader.admin.vault.secret import Secret  # noqa: PLC0415

        w.vault.store(private_entry(LABEL), Secret(b"not a key at all"))
        result = w.run(*STATUS)
        assert result.code == EXIT_NOT_RUN
        assert "error:" in result.stderr
        assert w.exchange.requests == []


# --- nothing secret leaves the program -----------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_no_secret_reaches_stdout_stderr_or_the_logs(
    kind: TransportKind, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with world(kind=kind) as w:
        ok = w.run(*STATUS)
        refused = w.run("exchange", "status", "--symbols", "BTCUSDT")
        w.exchange.refuse_signed = (401, {"code": -2015, "msg": "echo " + w.api_key_id})
        failed = w.run(*STATUS)
        private = w.vault.fetch(f"key_{LABEL}_private")
        with private:
            private_bytes = private.reveal()
        needles: list[bytes | str] = [w.api_key_id, private_bytes, *_signatures(w)]
        output = "\n".join(
            [ok.stdout, ok.stderr, refused.stdout, refused.stderr, failed.stdout, failed.stderr]
            + [record.getMessage() for record in caplog.records]
            + [str(record.args) for record in caplog.records]
        )
        assert leaked_fragments(output, needles) == []
        assert w.api_key_id not in output
        assert _signatures(w), "the test saw no signature, so it proved nothing"
