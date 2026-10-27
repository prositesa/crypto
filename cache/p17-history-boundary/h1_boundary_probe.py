import json
import sys

sys.path.insert(0, "/work")

from tests.unit.ctl import test_stage_a_wiring as stage
from trader.risk.inputs import NativeStageAUnavailable
from trader_domain.candles import Timeframe


original_plan = stage.plan_history
plan_calls: list[int] = []


def stale_initial_plan(tiers, now_ms, *, uncertainty_ms=0):
    plan_calls.append(now_ms)
    age_ms = 7_200_000 if len(plan_calls) == 1 else 0
    return original_plan(tiers, now_ms - age_ms, uncertainty_ms=uncertainty_ms)


stage.plan_history = stale_initial_plan
original_world = stage._world
worlds = []


def capture_world(*args, **kwargs):
    world = original_world(*args, **kwargs)
    worlds.append(world)
    return world


stage._world = capture_world
error = None
try:
    stage.test_existing_native_listing_closure_blocks_collection_until_actual_composite_repair()
except NativeStageAUnavailable as exc:
    error = str(exc)

coverage = worlds[0].hub._candle_store.coverage(stage.BTC.symbol, Timeframe.H1)
result = {
    "diagnostic": "Stale initial history plan with the original SystemClock; not product acceptance",
    "reproduced": error == "RISK.STATS_UNAVAILABLE: no sigma for BTC",
    "error": error,
    "plan_now_ms": plan_calls,
    "last_h1_open_ms": coverage.last_open_ms,
    "incomplete": coverage.incomplete,
}
print(json.dumps(result, sort_keys=True))
if not result["reproduced"]:
    raise SystemExit(1)
