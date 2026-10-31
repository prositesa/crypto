"""The hub over the whole universe (Phase 3, task T13): 954 symbols, 819 of them scored.

The captured classification of both hosts (924 USD-M and 30 COIN-M contracts of 2026-10-10 08:10
UTC) with the price filters of the stock test records: every TRADING symbol gets a verdict from the
publisher in one pass, every other symbol is EXCLUDED and never scored, and the pass is not run more
than once per second. The test is functional: it asserts the counts, not the time a pass takes.
"""

from collections import Counter

from tests.unit.marketdata.hubrig import make_hub, run_hub
from tests.unit.marketdata.support import full_universe
from trader_domain.contract_family import ContractVenue
from trader_domain.market_quality import DataState, GlobalState, Reason


def test_every_trading_symbol_of_the_whole_universe_gets_a_verdict_and_the_rest_are_excluded() -> (
    None
):
    rig = make_hub()
    usd, coin = full_universe()
    rig.rest.listings = {ContractVenue.USD_M: usd, ContractVenue.COIN_M: coin}
    trading = [r.symbol for listing in (usd, coin) for r in listing.records if r.is_trading]

    async def main() -> None:
        await rig.hold(20)
        view = rig.hub.view
        symbols = view.symbols(None)
        assert len(symbols) == 954
        assert len(trading) == 819
        verdicts = {symbol: view.verdict(symbol) for symbol in symbols}
        scored = [v for v in verdicts.values() if not v.excluded]
        excluded = [v for v in verdicts.values() if v.excluded]
        assert len(scored) == 819
        assert len(excluded) == 954 - 819
        assert {v.symbol for v in scored} == set(trading)
        assert Counter(v.state for v in scored) == {DataState.FRESH: 819}
        assert all(v.gate_open for v in scored)
        assert all(not v.gate_open for v in excluded)
        assert all(v.reasons == (Reason.STATUS_NOT_TRADING,) for v in excluded)
        assert view.global_verdict().state is GlobalState.OK
        # one pass per second, however many symbols
        assert 19 <= rig.hub.diagnostics().publisher_passes <= 21

    run_hub(rig, main)


def test_the_proofs_of_the_whole_universe_are_read_with_two_requests_and_no_symbol_is_a_ghost() -> (
    None
):
    rig = make_hub()
    usd, coin = full_universe()
    rig.rest.listings = {ContractVenue.USD_M: usd, ContractVenue.COIN_M: coin}

    async def main() -> None:
        await rig.hold(20)
        assert len(rig.rest.calls_of("book_tickers")) == 2  # one per host, weight 5 each
        counters = rig.hub.diagnostics().reconcile
        assert counters.rows == 819
        assert counters.rows_not_trading == 135
        assert counters.rows_unlisted == 0
        assert rig.hub.health().ghost_rows == 0
        await rig.hold(60)
        assert len(rig.rest.calls_of("book_tickers")) == 4  # and again a minute later

    run_hub(rig, main)
