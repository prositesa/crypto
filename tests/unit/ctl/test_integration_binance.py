"""The ctl against the REAL ``BinanceAdapter`` and the REAL transport, on a loopback fake exchange.

Nothing in these tests is mocked below the command line: the transport sends the reads over a
socket and the fake exchange records every request. The bodies are SYNTHETIC (``fake_exchange``).
The tests run on both transport implementations.

What they prove: ``exchange ping`` reads what it should with GET only and no key; a rate limit or
ban tells the user when to run again; and the retired ``exchange status`` (P6R-08, SI9 single key
custody: Core holds no key, vault or signing path) sends nothing at all, signed or not.
"""

from datetime import timedelta

import pytest

from tests.unit.ctl.fake_exchange import SIGNATURE_PARAM, SPOT, clean_bodies
from tests.unit.ctl.world import world
from trader.adapters.base.transport import TransportKind
from trader.admin.ctl.exit_codes import EXIT_OK, EXIT_UNVERIFIED, EXIT_USAGE
from trader_domain.clock import SystemClock

KINDS = [TransportKind.HTTPX2, TransportKind.STDLIB]
LISTING_ORDER = ["/fapi/v1/exchangeInfo", "/fapi/v1/ticker/bookTicker"]
"""The public cross-check of the listing: the listing, then the live book (after one time read)."""
DEFAULT_CLOCK_PROBES = 8
WARM_UP_PROBES = 1
"""The throw-away reading that opens the connection of a clock round; it is never a sample."""
TRADING_PATH = "/fapi/v1/apiTradingStatus"
TRADING_LINE = "BX-DC-13.api_trading_status"


def _flat(text: str) -> str:
    return " ".join(text.split())


# --- the retired status sends nothing ------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    "argv",
    [
        ("exchange", "status"),
        ("exchange", "status", "--symbols", "BTCUSDT,ETHUSDT"),
        ("key", "list"),
        ("secret", "list"),
    ],
)
def test_the_retired_commands_send_no_request_at_all(
    kind: TransportKind, argv: tuple[str, ...]
) -> None:
    with world(kind=kind) as w:
        result = w.run(*argv)
        assert result.code == EXIT_USAGE
        assert result.stdout == ""
        assert w.exchange.requests == []
        assert w.exchange.signed_requests() == []


# --- rate limits ---------------------------------------------------------------------------------


def test_a_run_that_was_not_limited_prints_no_wait_notice() -> None:
    with world() as w:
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


def test_ping_never_asks_for_the_trading_status() -> None:
    with world() as w:
        result = w.run("exchange", "ping")
        assert TRADING_PATH not in w.exchange.paths()
        assert TRADING_LINE not in result.stdout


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
        assert w.exchange.signed_requests() == []
        assert "PASSED: 3 of 3 checks passed" in result.stdout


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


def test_a_trading_symbol_with_no_live_row_warns_in_the_ping() -> None:
    with world(bodies={BOOK_PATH: _book_of("BTCUSDT")}) as w:
        ping = w.run("exchange", "ping")
        assert ping.code == EXIT_OK
        assert "[WARN]    PING.exchange_info" in ping.stdout
        assert "with no live book row: ETHUSDT" in _flat(ping.stdout)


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


def test_the_ping_sends_no_key_to_the_listing_reads() -> None:
    with world() as w:
        w.run("exchange", "ping")
        listing = [r for r in w.exchange.requests if r.path in {INFO_PATH, BOOK_PATH}]
        assert len(listing) == 2  # one listing and one book
        assert all(r.query == () and not r.has_key_header for r in listing)
