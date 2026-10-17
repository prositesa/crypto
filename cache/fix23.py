from pathlib import Path

p = Path("tests/unit/ctl/test_market_real_wiring.py")
s = p.read_text(encoding="utf-8")
marker = "def test_both_transports_are_closed_when_the_block_ends_and_even_when_it_fails("
new_test = '''def test_the_rest_client_the_rate_sink_and_the_pool_probe_share_one_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sinks: list[WeightBudget] = []
    probes: list[WeightBudget] = []
    real_probe = rest_pool_probe

    class SpySink(BudgetRateSink):
        def __init__(self, budget: WeightBudget) -> None:
            sinks.append(budget)
            super().__init__(budget)

    def spy_probe(budget: WeightBudget) -> Any:
        probes.append(budget)
        return real_probe(budget)

    monkeypatch.setattr(wiring_module, "BudgetRateSink", SpySink)
    monkeypatch.setattr(wiring_module, "rest_pool_probe", spy_probe)

    async def main() -> None:
        async with BinanceMarketWiring.production().runtime(SystemClock()) as runtime:
            budgets = cast("BinanceMarketClient", runtime.rest)._budgets
            assert budgets[HostKind.COIN_M] is budgets[HostKind.FUTURES]
            assert sinks == probes == [budgets[HostKind.FUTURES]]
            assert len(sinks) == 1

    asyncio.run(main())
    gc.collect()


'''
assert s.count(marker) == 1
s = s.replace(marker, new_test + marker)
s = s.replace("from typing import Any, Final\n", "from typing import Any, Final, cast\n")
s = s.replace(
    "from trader.adapters.binance.budget import BAN_MINIMUM_S, THROTTLE_DEFAULT_S, Lane, WeightBudget\n",
    "from trader.adapters.binance.budget import BAN_MINIMUM_S, THROTTLE_DEFAULT_S, Lane, WeightBudget\nfrom trader.adapters.binance.endpoints import HostKind\n",
)
p.write_text(s, encoding="utf-8", newline="\n")
