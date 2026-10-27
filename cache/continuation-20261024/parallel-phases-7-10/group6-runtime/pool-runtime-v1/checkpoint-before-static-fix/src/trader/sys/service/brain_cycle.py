"""B8 privileged composition: actual persisted packs, owned exchange clock and settings.

SI6 charter/context assembly is not implemented here. Its missing production
preparer stays None and the actual engine records a capability refusal; no call
or authority is synthesized by the composition.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.agent.brain.pool import ForecastPool
from trader.agent.brain.cycle import BrainCycleEngine, CyclePolicy, CycleRefusedError
from trader.config.brain_keys import (
    AI_EARLY_CYCLE_OFFSET_S,
    AI_EARLY_ENABLED,
    AI_EARLY_FORECAST_DEADLINE_S,
    AI_EARLY_HORIZONS_S,
    AI_EARLY_SYMBOLS,
    EPISODE_MAX_REPAIR,
    ENSEMBLE_POOL_MIN_OK,
)
from trader.sys.service.brain_admin import SettingsFile
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_ids import MAX_INT64
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.agent.brain.pack import PackBuild
    from trader.agent.brain.runtime import BrainRuntime
    from trader_domain.clock_service import OwnedExchangeTime


def cycle_policy(files: SettingsFile) -> CyclePolicy:
    if type(files) is not SettingsFile:
        raise CycleRefusedError("NATIVE_SETTINGS_OWNER_REQUIRED")
    files.check()
    values = files.effective_values(files.values)
    # Re-enter the exact native policy constructor; no bool/int/string coercion.
    enabled = values[AI_EARLY_ENABLED.name]
    symbols = values[AI_EARLY_SYMBOLS.name]
    offset = values[AI_EARLY_CYCLE_OFFSET_S.name]
    deadline = values[AI_EARLY_FORECAST_DEADLINE_S.name]
    horizons = values[AI_EARLY_HORIZONS_S.name]
    max_repair = values[EPISODE_MAX_REPAIR.name]
    if (
        type(enabled) is not bool
        or type(symbols) is not tuple
        or any(type(s) is not str for s in symbols)
        or type(offset) is not int
        or type(deadline) is not int
        or type(max_repair) is not int
        or type(horizons) is not tuple
        or any(type(h) is not int for h in horizons)
    ):
        raise CycleRefusedError("NATIVE_CYCLE_SETTINGS_REQUIRED")
    # Tuple alternatives retain their exact heterogeneous native types above.
    text_symbols = tuple(s for s in symbols if type(s) is str)
    int_horizons = tuple(h for h in horizons if type(h) is int)
    return CyclePolicy(enabled, text_symbols, offset, deadline, int_horizons, max_repair)


def production_cycle(
    runtime: BrainRuntime,
    files: SettingsFile,
    build_pack: Callable[[int, tuple[str, ...]], PackBuild],
    exchange_time: OwnedExchangeTime,
    packs: PackStore,
) -> BrainCycleEngine:
    if type(packs) is not PackStore:
        raise CycleRefusedError("NATIVE_PERSISTED_PACK_OWNER_REQUIRED")

    def minimum_ok() -> int:
        files.check()
        value = files.effective_values(files.values)[ENSEMBLE_POOL_MIN_OK.name]
        if type(value) is not int or not 1 <= value <= 9:
            raise CycleRefusedError("NATIVE_POOL_POLICY_REQUIRED")
        return value

    def exchange_ms() -> int:
        reading = exchange_time.corrected_utc_ns()
        if type(reading) is not int or not 0 <= reading <= MAX_INT64:
            raise CycleRefusedError("EXCHANGE_CLOCK_READING_REFUSED")
        return reading // NS_PER_MS

    return BrainCycleEngine(
        runtime,
        runtime.clock,
        build_pack=build_pack,
        exchange_ms=exchange_ms,
        policy=lambda: cycle_policy(files),
        prepare=None,
        pool=ForecastPool(runtime.journal, runtime.clock, load_pack=packs.get, minimum_ok=minimum_ok),
    )
