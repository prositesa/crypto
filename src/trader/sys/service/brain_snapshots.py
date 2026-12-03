"""Daily snapshots over the existing private settings, pack and clock owners."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from trader.agent.brain.daily_snapshots import DailySnapshotRefusedError, DailySnapshots
from trader.agent.brain.scores import ScorePolicy, WeightBook
from trader.config.brain_keys import (
    AI_EARLY_CADENCE_S,
    ENSEMBLE_LOCAL_WEIGHT_CAP,
    ENSEMBLE_POOL_W_CLIM_INITIAL,
    ENSEMBLE_WEIGHTS_HALF_LIFE_DAYS,
    ENSEMBLE_WEIGHTS_MIN_N_EFF,
    ENSEMBLE_WEIGHTS_SHRINK_N0,
    ENSEMBLE_WEIGHTS_STEP_CAP,
)
from trader.sys.service.brain_admin import SettingsRefusedError, _merged
from trader_domain.brain_weights import DEFAULT_PARENT, WeightPolicy
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.agent.brain.runtime import BrainRuntime
    from trader.config.registry import Key
    from trader.sys.service.brain_admin import SettingsFile
    from trader.sys.service.brain_packs import PackStore
    from trader_domain.brain_adminwire import SettingValueV2
    from trader_domain.clock_service import ObservedExchangeTime


def _setting[T](files: SettingsFile, values: Mapping[str, SettingValueV2], key: Key[T]) -> T:
    # Reuse this actual file owner's registry. Its IPC projection carries Decimal
    # as text; the registered key parser restores the strict native bounded value.
    if key.name not in values:
        current = _merged(files._base, files.values, registry=files._registry)  # noqa: SLF001 -- Same checked settings owner and actual registered overrides.
        value = current.get(key)
        raw = files._registry.adapter(key).dump_json(value, warnings="error")  # noqa: SLF001 -- Same strict native key adapter.
        return cast("T", files._registry.parse_value(key, raw.decode("utf-8")))  # noqa: SLF001 -- Same original key validator.
    return cast(
        "T",
        files._registry.parse_value(key, canonical_bytes(values[key.name]).decode("utf-8")),  # noqa: SLF001 -- Same actual Core file registry.
    )


def daily_score_policy(files: SettingsFile) -> ScorePolicy:
    """Read every configurable policy field from current validated HUMAN settings."""
    try:
        files.check()
    except (SettingsRefusedError, OSError) as error:
        # Only this actual read-only settings owner's local read/closed failure.
        # JournalBrokenError and pack/journal I/O never enter this adapter.
        raise DailySnapshotRefusedError("DAILY_SETTINGS_UNAVAILABLE") from error
    values = files.effective_values(files.values)
    return ScorePolicy(
        cadence_s=_setting(files, values, AI_EARLY_CADENCE_S),
        weights=WeightPolicy(
            min_n_eff=_setting(files, values, ENSEMBLE_WEIGHTS_MIN_N_EFF),
            shrink_n0=_setting(files, values, ENSEMBLE_WEIGHTS_SHRINK_N0),
            half_life_days=_setting(files, values, ENSEMBLE_WEIGHTS_HALF_LIFE_DAYS),
            step_cap=_setting(files, values, ENSEMBLE_WEIGHTS_STEP_CAP),
            local_weight_cap=_setting(files, values, ENSEMBLE_LOCAL_WEIGHT_CAP),
            w_clim_initial=_setting(files, values, ENSEMBLE_POOL_W_CLIM_INITIAL),
        ),
        parent=DEFAULT_PARENT,
    )


def production_daily_snapshots(
    runtime: BrainRuntime,
    files: SettingsFile,
    packs: PackStore,
    exchange_time: ObservedExchangeTime,
) -> DailySnapshots:
    """One injected full policy and the same Core journal/clock/pack loader."""
    if files._journal is not runtime.journal:  # noqa: SLF001 -- Actual settings publication journal, not a caller readiness flag.
        raise DailySnapshotRefusedError("DAILY_SETTINGS_JOURNAL_REQUIRED")
    books = WeightBook(
        runtime.journal,
        runtime.clock,
        load_pack=packs.get,
        policy=lambda: daily_score_policy(files),
    )
    return DailySnapshots(
        runtime.journal, runtime.clock, books=books, observe=exchange_time.observe
    )
