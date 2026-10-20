"""Finish four untouched helper migrations after a safe exact-pattern refusal."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
def edit(name, pairs):
    path = ROOT/name
    assert path.read_bytes() == (Path(__file__).resolve().parent/"runtime-clock-hooks-test-history/pre-edit"/name).read_bytes(),name
    text = path.read_text()
    for old,new,count in pairs:
        assert old in text,(name,old)
        text = text.replace(old,new,count)
    path.write_text(text,encoding="utf8",newline="\n")
edit("tests/unit/marketdata/hubrig.py",[
 ("from tests.unit.marketdata.support import NOW, make_policy, make_settings, run_async", "from tests.unit.marketdata.support import NOW, make_policy, make_settings, run_async\nfrom tests.unit.marketdata.owned_clock_support import OwnedTestClock, owned_test_clock",1),
 ("    ClockOffsetEstimator,\n","",1),
 ("    estimator: ClockOffsetEstimator","    owned_clock: OwnedTestClock",1),
 ("    estimator = ClockOffsetEstimator(clock, ClockOffsetPolicy())","    owned_clock = owned_test_clock(rest, clock, ClockOffsetPolicy())",1),
 ("        rest=rest,\n        estimator=estimator,","        rest=owned_clock.metered,\n        clock_service=owned_clock.service,",1),
 ("        estimator=estimator,","        owned_clock=owned_clock,",1),
])
edit("tests/integration/marketdata/replay.py",[
 ("        estimator = ClockOffsetEstimator(clock, ClockOffsetPolicy())","        owned_clock = owned_test_clock(rest, clock, ClockOffsetPolicy())",1),
 ("            rest=rest,\n            estimator=estimator,","            rest=owned_clock.metered,\n            clock_service=owned_clock.service,",1),
 ("            estimator=estimator,","            owned_clock=owned_clock,",1),
 ("    ClockOffsetEstimator,\n","",1),
 ("from trader_domain.clock import (","from tests.unit.marketdata.owned_clock_support import owned_test_clock\nfrom trader_domain.clock import (",1),
])
edit("tests/unit/marketdata/test_hub_candles.py",[
 ("        estimator=rig.parts.estimator,","        clock_service=rig.parts.clock_service,",1),
])
edit("tests/unit/marketdata/test_clock_sync.py",[
 ("from tests.unit.marketdata.support import make_policy, run_async","from tests.unit.marketdata.support import make_policy, run_async\nfrom tests.unit.marketdata.owned_clock_support import OwnedTestClock, owned_test_clock",1),
 ("    ClockOffsetEstimator,\n","",1),
 ("    estimator: ClockOffsetEstimator","    owned: OwnedTestClock",1),
 ("    estimator = ClockOffsetEstimator(world.clock, policy or ClockOffsetPolicy())","    owned = owned_test_clock(world.rest, world.clock, policy or ClockOffsetPolicy())",1),
 ("        estimator,\n        world.rest,","        owned.service,",1),
 ("    return Keeper(world, estimator, lag, sync)","    return Keeper(world, owned, lag, sync)",1),
 ("report.accepted","report.installed",1),
 ("    estimator = ClockOffsetEstimator(world.clock, ClockOffsetPolicy())","    owned = owned_test_clock(world.rest, world.clock, ClockOffsetPolicy())",1),
 ("                estimator,\n                world.rest,","                owned.service,",1),
])
print("FOUR_PREVIOUSLY_UNTOUCHED_HELPERS_MIGRATED_NO_RUNTIME")
