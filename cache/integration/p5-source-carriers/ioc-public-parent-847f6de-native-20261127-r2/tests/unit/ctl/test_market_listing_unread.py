"""A symbol whose listing was never read is not "not listed" (hardening finding H7-F1).

M§73 forbids stating an exchange fact that was not read, and a down network is UNKNOWN (exit 3),
never a failure. Before the fix the watch set called a symbol "not listed" whenever the hub did not
know it, so with the internet down ``market book BTCUSDT`` and ``market check --symbols ...`` ended
FAILED (exit 1) with "not listed". Two cases: every read and every connect fails from the first
moment; only the COIN-M listing (``dapi`` exchangeInfo) times out. The exchange is the offline hub
rig of ``tests.unit.ctl.market_support``; every text is SYNTHETIC.
"""

from dataclasses import replace
from typing import Final

import pytest

from tests.unit.ctl.market_support import ScenarioMarketWiring, make_wiring, run_market_ctl
from tests.unit.marketcheck.support import healthy_facts
from tests.unit.marketdata.hubkit import ALL_KEYS, target_of
from trader.admin.ctl.exit_codes import EXIT_CHECK_FAILED, EXIT_UNVERIFIED
from trader.sys.marketcheck.checks_hub import check_watch
from trader.sys.marketcheck.facts import WatchFacts
from trader.sys.preflight.model import CheckStatus
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.stream_seam import (
    StreamFault,
    StreamFaultClass,
    StreamFaultPhase,
    StreamFaultReason,
)

DOWN: Final = MarketRestError(MarketRestFault.UNREACHABLE, "the host could not be reached")
TIMEOUT: Final = MarketRestError(MarketRestFault.TIMEOUT, "the read timed out")
READS: Final = ("listing", "depth", "klines", "book_tickers", "mark_prices", "schedule", "time")
REFUSED: Final = StreamFault(
    StreamFaultPhase.CONNECT, StreamFaultClass.RESET, StreamFaultReason.TCP_REFUSED, "refused"
)


def network_down() -> ScenarioMarketWiring:
    """A wiring whose every REST read and every WebSocket connect fails from the start."""
    wiring = make_wiring(sessions=True)
    for key in ALL_KEYS:
        wiring.rig.transport.endpoint(target_of(key)).fail_connect(REFUSED, times=None)
    wiring.rig.rest.broken = dict.fromkeys(READS, DOWN)
    return wiring


def coin_m_listing_unread() -> ScenarioMarketWiring:
    """A wiring whose only failure is the COIN-M listing read."""
    wiring = make_wiring(sessions=True)
    wiring.rig.rest.listing_errors[ContractVenue.COIN_M] = TIMEOUT
    return wiring


@pytest.mark.parametrize(
    "argv",
    [
        ["market", "book", "BTCUSDT", "--seconds", "20"],
        ["market", "check", "--seconds", "30", "--symbols", "BTCUSDT,BTCUSD_PERP"],
        ["market", "watch", "--seconds", "20", "--interval-s", "10", "--symbols", "BTCUSDT"],
    ],
    ids=["book", "check", "watch"],
)
def test_with_the_network_down_a_named_symbol_is_unknown_not_unlisted(argv: list[str]) -> None:
    result = run_market_ctl(argv, network_down())
    assert result.code == EXIT_UNVERIFIED, result.stdout
    assert "not listed" not in result.stdout
    assert "listing not read" in result.stdout


@pytest.mark.parametrize(
    "argv",
    [
        ["market", "book", "BTCUSD_PERP", "--seconds", "20"],
        ["market", "check", "--seconds", "30", "--symbols", "BTCUSDT,BTCUSD_PERP"],
    ],
    ids=["book", "check"],
)
def test_with_only_the_coin_m_listing_unread_nothing_is_called_unlisted(argv: list[str]) -> None:
    result = run_market_ctl(argv, coin_m_listing_unread())
    assert result.code == EXIT_UNVERIFIED, result.stdout
    assert "not listed" not in result.stdout
    flat = " ".join(result.stdout.split())
    assert "the COIN_M listing was not read, so whether BTCUSD_PERP is listed is not known" in flat


def test_a_symbol_in_neither_read_listing_is_still_refused_as_not_listed() -> None:
    """The fix must not hide a real refusal: both listings read, the symbol in neither."""
    result = run_market_ctl(
        ["market", "check", "--seconds", "30", "--symbols", "BTCUSDT,NOSUCHUSDT"],
        make_wiring(sessions=True),
    )
    assert result.code == EXIT_CHECK_FAILED, result.stdout
    flat = " ".join(result.stdout.split())
    assert "refused, not listed: NOSUCHUSDT" in flat
    assert "listing not read" not in flat


def test_the_watch_check_is_unknown_for_an_unread_listing_and_names_it() -> None:
    watch = WatchFacts(
        requested=("BTCUSDT", "BTCUSD_PERP"), watched=("BTCUSDT",), unread=("BTCUSD_PERP",)
    )
    result = check_watch(replace(healthy_facts(), coinm_listing=None, watch=watch))
    assert result.status is CheckStatus.UNKNOWN
    text = " ".join(result.detail.split())
    assert "the COIN_M listing was not read, so whether BTCUSD_PERP is listed is not known" in text
    assert "not listed" not in text
