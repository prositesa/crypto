from pathlib import Path
import subprocess,json
repo=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-trade-join-01a20b61');area=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-trade-market-01a20b61')
if subprocess.run(['git','-C',str(repo),'status','--porcelain'],check=True,capture_output=True).stdout: raise RuntimeError('Preserve unexpected source changes')
p=repo/'tests/unit/marketdata/test_trade_display_owner.py';s=p.read_text(encoding='utf-8')
s=s.replace('import asyncio\n','import asyncio\nimport json\n',1).replace('from contextlib import suppress\n','from contextlib import suppress\nfrom dataclasses import asdict, replace\n',1)
s=s.replace('from decimal import Decimal\n','from decimal import Decimal\n\nimport pytest\n',1)
s=s.replace('from tests.unit.marketdata.hubkit import VirtualWaiter','from tests.unit.marketdata.hubkit import FSTREAM_MARKET, VirtualWaiter\nfrom tests.unit.marketdata.hubrig import HubRig, make_hub, run_hub',1)
s=s.replace('from trader.marketdata.trade_display import TradeDisplaySelections','from trader.marketdata.events import MarketEventKind\nfrom trader.marketdata.feeds import FeedPolicy\nfrom trader.marketdata.session import MarketHub\nfrom trader.marketdata.subscriptions import ConnectionKey\nfrom trader.marketdata.trade_display import TradeDisplaySelections',1)
s=s.replace('from trader_domain.market_ports import MarketRestError, MarketRestFault','from trader_domain.market_models import DataSource, StreamKind, stream_host_for\nfrom trader_domain.market_ports import MarketRestError, MarketRestFault',1)
s=s.replace('from trader_domain.trade_display import OpenInterestRead, Ticker24hPageRead, TradeOpenInterest','from trader_domain.trade_display import (\n    OpenInterestRead, Ticker24hPageRead, TradeDisplayKind, TradeOpenInterest, TradeTicker24h, TradeVolumeUnit,\n)',1)
s+='''\n\nclass _HubDisplayRest:
    """Typed public DATA reads; the real Hub owns all tasks/feeds and native receipts."""

    def __init__(self, rig: HubRig) -> None:
        self.rig = rig
        self.seed_venues: list[ContractVenue] = []

    async def fetch_trade_tickers_24h(self, *, venue: ContractVenue) -> Ticker24hPageRead:
        self.seed_venues.append(venue)
        tag = 1 if venue is ContractVenue.USD_M else 2
        unit = TradeVolumeUnit.BASE_QUOTE if tag == 1 else TradeVolumeUnit.CONTRACT_BASE
        ticks = tuple(
            TradeTicker24h(**asdict(_tick(row.symbol, tag)), venue=venue, volume_unit=unit)
            for row in self.rig.rest.records(venue)
            if row.is_trading
        )
        return Ticker24hPageRead(
            venue=venue, ticks=ticks, body_available_mono_ns=self.rig.clock.monotonic_ns()
        )

    async def fetch_trade_open_interest(
        self, *, venue: ContractVenue, symbol: str
    ) -> OpenInterestRead:
        return OpenInterestRead(
            interest=TradeOpenInterest(
                symbol=symbol, venue=venue, exchange_ms=self.rig.now_ms, quantity=Decimal(25)
            ),
            body_available_mono_ns=self.rig.clock.monotonic_ns(),
        )


def _hub_ticker_row(rig: HubRig, symbol: str, tag: int) -> dict[str, object]:
    return {
        "e": "24hrTicker", "E": rig.now_ms, "s": symbol, "st": tag,
        "p": "100.5", "P": "0.5", "w": "19950.25", "c": "20101.5", "Q": "2",
        "o": "20000", "h": "20200", "l": "19800", "v": "1000", "q": "20000000",
        "O": rig.now_ms - 86_400_000, "C": rig.now_ms, "F": 40, "L": 80, "n": 41,
    }


@pytest.mark.parametrize(("symbol", "tag"), [("BTCUSDT", 1), ("BTCUSD_PERP", 2)])
def test_actual_hub_seeds_merged_tickers_borrows_prints_and_joins_owned_tasks(
    symbol: str, tag: int
) -> None:
    rig = make_hub()
    rest = _HubDisplayRest(rig)
    rig.parts = replace(rig.parts, display_rest=rest)
    rig.hub = MarketHub(rig.parts, rig.config)

    async def scenario() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await rig.boot()
            page = rig.hub.trade_universe()
            assert set(rest.seed_venues) == {ContractVenue.USD_M, ContractVenue.COIN_M}
            assert page.rows and all(row.ticker24h is not None for row in page.rows)
            assert any("!ticker@arr" in peer.subscriptions for peer in rig.peers(FSTREAM_MARKET))
            feed = rig.hub.subscribe_events(
                (MarketEventKind.DISPLAY,), None, 64, FeedPolicy.DROP_OLDEST_COUNTED
            )
            rig.push(FSTREAM_MARKET, json.dumps({"stream": "!ticker@arr", "data": [
                _hub_ticker_row(rig, "BTCUSDT", 1), _hub_ticker_row(rig, "BTCUSD_PERP", 2)
            ]}))
            await rig.driver.advance(1_000_000)
            observed = [feed.get_nowait() for _ in range(feed.pending)]
            assert {row.symbol for row in observed if row.display is not None and
                    row.display.kind is TradeDisplayKind.TICKER24H} == {"BTCUSDT", "BTCUSD_PERP"}
            rows = {row.record.symbol: row for row in rig.hub.trade_universe().rows}
            assert all(rows[name].ticker24h is not None and
                       rows[name].ticker24h.source is DataSource.STREAM
                       for name in ("BTCUSDT", "BTCUSD_PERP"))
            watched = rig.hub.watched
            borrow = rig.hub.borrow_trade_detail(symbol)
            try:
                await rig.hold(12)
                host = stream_host_for(rig.record(symbol).venue, rig.settings.coinm_host)
                key = ConnectionKey(host, rig.parts.catalog.route_for(host, StreamKind.AGGREGATE_TRADE))
                stream = f"{symbol.lower()}@aggTrade"
                assert any(stream in peer.subscriptions for peer in rig.peers(key))
                rig.push(key, json.dumps({"stream": stream, "data": {
                    "e": "aggTrade", "E": rig.now_ms, "T": rig.now_ms, "s": symbol,
                    "st": tag, "a": 50, "p": "20101.5", "q": "2", "f": 40, "l": 41, "m": True,
                }}))
                await rig.driver.advance(1_000_000)
                detail = rig.hub.trade_detail(symbol)
                assert detail is not None and detail.recent_trades[-1].trade.aggregate_id == 50
                assert rig.hub.watched == watched
            finally:
                borrow.close()
                feed.close()
            detail = rig.hub.trade_detail(symbol)
            assert detail is not None and detail.recent_trades == ()
            assert rig.hub.watched == watched

    run_hub(rig, scenario)
'''
p.write_text(s,encoding='utf-8',newline='\n')
p=repo/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8');line='- **P6-TRADE-DIRECT-GREEN-HUB-CONTROL-20261124:** exact2dc77 canonical direct8 GREEN589, full7-file official archive197b12c8152889d32273e8bff1862898a5f07de8f4eddcceda22946008040e80 byte-verified/owned freeze removed; original10FAIL/578PASS retained7cb06074. Product15 remains immutable packet. New owned test_trade_display_owner actualHub positive uses real HubRig constructors/stream controls/FrameIngest/seed/live mergedUM+CM/displaybroker/currentpage/selectedprints and actual borrower close+run_hub joins, with functional30s bound. No fake registries, second transport or guessed DSTREAM all-ticker feed. Test-only static/Linux result pending; full integrated review/gates/default/UI/native/phase still OPEN.\n\n';p.write_text(s.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+line,1),encoding='utf-8',newline='\n')
subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-m','ruff','format','--no-cache','tests/unit/marketdata/test_trade_display_owner.py'],cwd=repo,check=True,encoding='utf-8')
commands=[['ruff','check','--no-cache','tests/unit/marketdata/test_trade_display_owner.py'],['mypy','--strict','--cache-dir',str(area/'hub-control-mypy-v1'),'tests/unit/marketdata/test_trade_display_owner.py']]
for i,args in enumerate(commands):
 out=area/f'hub-control-static-{i}.stdout.txt';err=area/f'hub-control-static-{i}.stderr.txt'
 with out.open('wb') as o,err.open('wb') as e: subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-m',*args],cwd=repo,check=True,stdout=o,stderr=e)
 print(out.read_text(encoding='utf-8')[-1000:],flush=True)
