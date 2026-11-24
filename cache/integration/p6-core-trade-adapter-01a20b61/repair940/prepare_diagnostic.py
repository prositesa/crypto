import pathlib
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-adapter-01a20b61/repair940');out=b/'diagnostic-v1'
for name in ['tests/unit/service/trade_core_native_controls.py','tests/unit/service/test_server.py','tests/unit/dash/test_http_market_stream.py']:
 p=out/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((b/'before'/name).read_bytes())
def change(name,old,new,count=1):
 p=out/name;s=p.read_text(encoding='utf-8');assert s.count(old)==count,(name,old,s.count(old));p.write_text(s.replace(old,new),encoding='utf-8')
n='tests/unit/service/test_server.py';change(n,'from trader_domain.contract_family import ContractFamily','from trader_domain import trade_display as td\nfrom trader_domain.contract_family import ContractFamily')
change(n,'    def subscribe_events(\n', '''    def trade_universe(
        self, *, after: str | None = None, revision: int | None = None, limit: int = 64
    ) -> td.TradeUniversePage:
        del after, revision, limit
        raise AssertionError("legacy public fixture does not provide Trade pages")

    def trade_detail(self, symbol: str) -> td.TradeSymbolDetail | None:
        del symbol
        raise AssertionError("legacy public fixture does not provide Trade details")

    def borrow_trade_detail(self, symbol: str) -> server.PublicTradeBorrow:
        del symbol
        raise AssertionError("legacy public fixture does not provide Trade borrowing")

    def subscribe_events(
''')
n='tests/unit/dash/test_http_market_stream.py';change(n,'from dataclasses import dataclass, field','from dataclasses import dataclass, field, replace')
change(n,'from tests.unit.marketdata import hubrig','from tests.unit.marketdata import hubrig\nfrom tests.unit.marketdata.test_trade_display_owner import _HubDisplayRest\nfrom trader.marketdata.session import MarketHub')
change(n,'@dataclass\nclass Browser:', '''def trade_hub() -> hubrig.HubRig:
    """Supply the actual display owner's read port before starting the real Hub."""
    rig = hubrig.make_hub()
    rig.parts = replace(rig.parts, display_rest=_HubDisplayRest(rig))
    rig.hub = MarketHub(rig.parts, rig.config)
    return rig


@dataclass
class Browser:''')
p=out/n;s=p.read_text(encoding='utf-8');start=s.index('def test_real_paired_sse');s=s[:start]+s[start:].replace('rig = hubrig.make_hub()','rig = trade_hub()');p.write_text(s,encoding='utf-8')
n='tests/unit/service/trade_core_native_controls.py';change(n,'    try:\n        yield case\n    finally:\n        async with asyncio.timeout(_WAIT):\n            await case.close()\n        assert inputs.broker.subscriptions == 0\n        assert all(value == 0 for value in inputs.held.values())\n        assert all(item.closed for item in inputs.opened)\n        assert all(\n            isinstance(error, asyncio.CancelledError)\n            for error in case.errors[case.observed_errors :]\n        )', '''    primary: BaseException | None = None
    try:
        yield case
    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            async with asyncio.timeout(_WAIT):
                await case.close()
            assert inputs.broker.subscriptions == 0
            assert all(value == 0 for value in inputs.held.values())
            assert all(item.closed for item in inputs.opened)
            unexpected = tuple(
                error for error in case.errors[case.observed_errors :]
                if not isinstance(error, asyncio.CancelledError)
            )
            assert not unexpected, tuple(
                (type(error).__name__, str(error)) for error in unexpected
            )
        except BaseException as cleanup_error:
            if primary is None:
                raise
            previous = primary.__cause__
            primary.__cause__ = cleanup_error if previous is None else BaseExceptionGroup(
                "Trade fixture primary and retirement causes", [previous, cleanup_error]
            )
            primary.add_note("Trade fixture cleanup also failed: " + repr(cleanup_error))''')
# Exact legacy golden uses its published event clock; Trade display stream still uses health20.
change(n,'                request_id="legacy",\n                verb="market.update",\n                sequence=1,\n                kind="GLOBAL",\n                as_of_mono_ns=20,','                request_id="legacy",\n                verb="market.update",\n                sequence=1,\n                kind="GLOBAL",\n                as_of_mono_ns=10,')
change(n,'if writer.transport.get_write_buffer_size() >= 8192:', 'if writer.transport.get_write_buffer_size() > writer.transport.get_write_buffer_limits()[1]:')
change(n,'    huge = Decimal("1" * 16000)','    huge = Decimal("1." + "1" * 39)  # Forty digits, adjusted exponent0: valid external number.')
change(n,'            assert display_feed.counters.delivered <= 2\n            assert display_feed.pending >= 254\n            assert display_feed.counters.dropped == 7', '''            delivered = display_feed.counters.delivered
            pending = display_feed.pending
            assert 0 < delivered < 256
            assert pending == 256 - delivered
            assert display_feed.counters.dropped == 7
            # Legitimate frames may fill the kernel first; after actual drain pressure,
            # a fresh producer burst must cause ZERO additional Core pulls.
            for _index in range(263):
                inputs.broker.publish(_display(inputs, "BTCUSDT", td.TradeDisplayKind.TICKER24H))
            await _await_blocked_writer(peer_writer)
            assert display_feed.counters.delivered == delivered
            assert display_feed.pending == 256
            assert display_feed.counters.dropped == 7 + pending + 263 - 256''')
print('CACHE diagnostic draft only; first unknown connection error remains strict and visible')
