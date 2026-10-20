"""One bounded, exact-owned-file textual fixture migration; no product imports."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CACHE = Path(__file__).resolve().parent
plan = json.loads((CACHE / "runtime-clock-hooks-test-migration-plan.json").read_bytes())
owned = plan["proposed_exact_tracked_test_ownership"]
history = CACHE / "runtime-clock-hooks-test-history" / "pre-edit"
history.mkdir(parents=True, exist_ok=False)
for name, expected in plan["existing_path_pins_before_claim"].items():
    raw = (ROOT/name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected["sha256"], name
    target = history/name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as handle: handle.write(raw)

def edit(name, replacements):
    assert name in owned
    path = ROOT/name
    text = path.read_text()
    for before,after in replacements:
        assert before in text,(name,before)
        text = text.replace(before,after)
    path.write_text(text, encoding="utf8", newline="\n")

edit("tests/unit/binance_read/rig.py",[
    ("from trader.adapters.binance import BinanceAdapter, BinanceReadSettings, ReadCredentials", "from trader.adapters.binance import BinanceAdapter, BinanceReadSettings, ReadCredentials\nfrom trader.adapters.binance.adapter import default_budgets\nfrom trader.admin.ctl.clock_service import BinanceClockBundle"),
    ("""        adapter = BinanceAdapter(
            settings,
            self.transport(settings),
            self.clock,
            credentials=credentials_for(self.private_key) if signed else None,
        )""", """        transport = self.transport(settings)
        bundle = BinanceClockBundle(
            settings=settings, transport=transport, clock=self.clock,
            budgets=default_budgets(settings, self.clock), states=(), ledgers=(),
        )
        adapter = bundle.new_adapter(
            credentials=credentials_for(self.private_key) if signed else None,
        )"""),
    ("""        return BinanceAdapter(
            settings,
            self.transport,
            self.clock,
            credentials=credentials_for(self.private_key) if signed else None,
        )""", """        bundle = BinanceClockBundle(
            settings=settings, transport=self.transport, clock=self.clock,
            budgets=default_budgets(settings, self.clock), states=(), ledgers=(),
        )
        return bundle.new_adapter(credentials=credentials_for(self.private_key) if signed else None)"""),
])
edit("tests/unit/binance_market/rest_support.py",[
    ("from trader.adapters.binance.client import ReadClient", "from trader.admin.ctl.clock_service import BinanceClockBundle"),
    ("""    read_client = ReadClient(
        settings=settings,
        transport=scripted,
        budgets=budgets,
        signer=None,
        on_clock_refused=lambda: None,
    )""", """    bundle = BinanceClockBundle(
        settings=settings, transport=scripted, clock=clock,
        budgets=budgets, states=(), ledgers=(),
    )
    read_client = bundle.market._client"""),
    ("adapter = BinanceAdapter(settings, scripted, clock, budgets=budgets)", "adapter = bundle.new_adapter(credentials=None)"),
    ("""    read_client = ReadClient(
        settings=settings,
        transport=transport,
        budgets=budgets,
        signer=None,
        on_clock_refused=lambda: None,
    )""", """    bundle = BinanceClockBundle(
        settings=settings, transport=transport, clock=rig.clock,
        budgets=budgets, states=(), ledgers=(),
    )
    read_client = bundle.market._client"""),
    ("adapter = BinanceAdapter(settings, transport, rig.clock, budgets=budgets)", "adapter = bundle.new_adapter(credentials=None)"),
])
edit("tests/unit/binance_read/test_loopback_faults.py",[
    ("from trader.adapters.binance import BinanceAdapter", "from trader.adapters.binance import BinanceAdapter\nfrom trader.adapters.binance.adapter import default_budgets\nfrom trader.admin.ctl.clock_service import BinanceClockBundle"),
    ("    adapter = BinanceAdapter(settings, transport, rig.clock)", """    bundle = BinanceClockBundle(
        settings=settings, transport=transport, clock=rig.clock,
        budgets=default_budgets(settings, rig.clock), states=(), ledgers=(),
    )
    adapter = bundle.new_adapter(credentials=None)"""),
])
edit("tests/unit/ctl/test_real_wiring.py",[
    ("from trader.adapters.binance.endpoints import HostKind", "from trader.adapters.binance.endpoints import HostKind\nfrom trader.adapters.binance.adapter import default_budgets\nfrom trader.admin.ctl.clock_service import BinanceClockBundle"),
    ("""    adapter = BinanceAdapter(
        settings, rig.transport, rig.clock, credentials=credentials_for(rig.private_key)
    )""", """    bundle = BinanceClockBundle(
        settings=settings, transport=rig.transport, clock=rig.clock,
        budgets=default_budgets(settings, rig.clock), states=(), ledgers=(),
    )
    adapter = bundle.new_adapter(credentials=credentials_for(rig.private_key))"""),
])
edit("tests/unit/binance_read/test_warm_clock_probes.py",[
    ("from trader.adapters.binance import BinanceAdapter, BinanceReadSettings", "from trader.adapters.binance import BinanceAdapter, BinanceReadSettings\nfrom trader.adapters.binance.adapter import default_budgets\nfrom trader.admin.ctl.clock_service import BinanceClockBundle\nfrom trader.risk.memory_store import OwnedClockController"),
    ("    ClockOffsetEstimator,\n", ""),
    ("tuple[BinanceAdapter, ClockOffsetEstimator]", "tuple[BinanceAdapter, OwnedClockController]"),
    ("tuple[ClockOffsetEstimator, BinanceAdapter]", "tuple[OwnedClockController, BinanceAdapter]"),
    ("    estimator = ClockOffsetEstimator(clock, policy)\n", ""),
    ("    return BinanceAdapter(settings, transport, clock, estimator=estimator), estimator", """    bundle = BinanceClockBundle(
        settings=settings, transport=transport, clock=clock,
        budgets=default_budgets(settings, clock), states=(), ledgers=(),
    )
    return bundle.new_adapter(credentials=None), bundle.repository.clock_source()"""),
    ("estimator.samples", "estimator.capture().snapshot.samples"),
])
edit("tests/contract/transport/test_session_clock.py",[
    ("from trader.adapters.binance import BinanceAdapter, BinanceReadSettings", "from trader.adapters.binance import BinanceReadSettings\nfrom trader.adapters.binance.adapter import default_budgets\nfrom trader.admin.ctl.clock_service import BinanceClockBundle"),
    ("    ClockOffsetEstimator,\n", ""),
    ("    estimator = ClockOffsetEstimator(clock, policy)\n", ""),
    ("    async def go() -> OffsetEstimate:", "    async def go() -> tuple[OffsetEstimate, tuple[OffsetSample, ...]]:"),
    ("        adapter = BinanceAdapter(settings, transport, clock, estimator=estimator)", """        bundle = BinanceClockBundle(
            settings=settings, transport=transport, clock=clock,
            budgets=default_budgets(settings, clock), states=(), ledgers=(),
        )
        adapter = bundle.new_adapter(credentials=None)"""),
    ("            return await adapter.server_time_offset()", """            estimate = await adapter.server_time_offset()
            return estimate, bundle.repository.clock_source().capture().snapshot.samples"""),
    ("    return asyncio.run(go()), estimator.samples", "    return asyncio.run(go())"),
])
edit("tests/unit/marketdata/hubrig.py",[
    ("from tests.unit.marketdata.support import NOW, make_policy, make_settings, run_async", "from tests.unit.marketdata.support import NOW, make_policy, make_settings, run_async\nfrom tests.unit.marketdata.owned_clock_support import OwnedTestClock, owned_test_clock"),
    ("    ClockOffsetEstimator,\n", ""),
    ("    estimator: ClockOffsetEstimator", "    owned_clock: OwnedTestClock"),
    ("    estimator = ClockOffsetEstimator(clock, ClockOffsetPolicy())", "    owned_clock = owned_test_clock(rest, clock, ClockOffsetPolicy())"),
    ("        rest=rest,\n        estimator=estimator,", "        rest=owned_clock.metered,\n        clock_service=owned_clock.service,"),
    ("        estimator=estimator,", "        owned_clock=owned_clock,"),
])
edit("tests/integration/marketdata/replay.py",[
    ("        estimator = ClockOffsetEstimator(clock, ClockOffsetPolicy())", "        owned_clock = owned_test_clock(rest, clock, ClockOffsetPolicy())"),
    ("            rest=rest,\n            estimator=estimator,", "            rest=owned_clock.metered,\n            clock_service=owned_clock.service,"),
    ("            estimator=estimator,", "            owned_clock=owned_clock,"),
    ("    ClockOffsetEstimator,\n", ""),
    ("from trader_domain.clock import (", "from tests.unit.marketdata.owned_clock_support import owned_test_clock\nfrom trader_domain.clock import ("),
])
edit("tests/unit/marketdata/test_hub_candles.py",[
    ("        estimator=rig.parts.estimator,", "        clock_service=rig.parts.clock_service,"),
])
edit("tests/unit/marketdata/test_clock_sync.py",[
    ("from tests.unit.marketdata.support import make_policy, run_async", "from tests.unit.marketdata.support import make_policy, run_async\nfrom tests.unit.marketdata.owned_clock_support import OwnedTestClock, owned_test_clock"),
    ("    ClockOffsetEstimator,\n", ""),
    ("    estimator: ClockOffsetEstimator", "    owned: OwnedTestClock"),
    ("    estimator = ClockOffsetEstimator(world.clock, policy or ClockOffsetPolicy())", "    owned = owned_test_clock(world.rest, world.clock, policy or ClockOffsetPolicy())"),
    ("        estimator,\n        world.rest,", "        owned.service,"),
    ("    return Keeper(world, estimator, lag, sync)", "    return Keeper(world, owned, lag, sync)"),
    ("report.accepted", "report.installed"),
    ("    estimator = ClockOffsetEstimator(world.clock, ClockOffsetPolicy())", "    owned = owned_test_clock(world.rest, world.clock, ClockOffsetPolicy())"),
    ("                estimator,\n                world.rest,", "                owned.service,"),
])
print(json.dumps({"status":"OWNED14_ORIGINALS_SAVED_TEXTUAL_MIGRATION_ONLY_NO_PRODUCT_IMPORT_OR_RUNTIME", "history":str(history.relative_to(ROOT))}))
