"""B7 immutable Core settings snapshot; no config import, default budget or account selection.

The privileged service composes these values from the registered HUMAN settings.
This data grants no native peer, release, canary, charter or risk authority.
"""

from dataclasses import dataclass, replace

from trader_domain.brain_catalog import API_KEY_PROVIDERS, ProviderId
from trader_domain.brain_ids import MAX_INT64

_MAX_CONCURRENT = 6
_MIN_CADENCE = 300
_MAX_CADENCE = 86400
_MAX_GAP = 3600
_HIGH_WEEK = 1050
_CAP_MAX = 1000


def _integer(value: object, minimum: int = 0) -> int:
    if type(value) is not int or not minimum <= value <= MAX_INT64:
        raise ValueError("BRAIN_SETTINGS_REFUSED")
    return value


def _boolean(value: object) -> bool:
    if type(value) is not bool:
        raise ValueError("BRAIN_SETTINGS_REFUSED")
    return value


@dataclass(frozen=True, slots=True)
class ProviderBudget:
    provider_id: ProviderId
    max_calls_hour: int
    max_calls_5h: int
    max_calls_day: int
    max_calls_week: int | None
    min_gap_s: int
    ramp: bool
    max_parallel: int

    def __post_init__(self) -> None:
        if type(self.provider_id) is not ProviderId or self.provider_id in API_KEY_PROVIDERS:
            raise ValueError("BRAIN_SETTINGS_REFUSED")
        for value in (self.max_calls_hour, self.max_calls_5h, self.max_calls_day, self.min_gap_s):
            _integer(value)
        high_week = (
            _HIGH_WEEK
            if self.provider_id in {ProviderId.CLAUDE_CLI, ProviderId.AGY_CLI, ProviderId.CODEX_CLI}
            else _CAP_MAX
        )
        if (
            max(self.max_calls_hour, self.max_calls_5h, self.max_calls_day) > _CAP_MAX
            or self.min_gap_s > _MAX_GAP
        ):
            raise ValueError("BRAIN_SETTINGS_REFUSED")
        if self.max_calls_week is not None:
            if _integer(self.max_calls_week) > high_week:
                raise ValueError("BRAIN_SETTINGS_REFUSED")
        elif self.provider_id is not ProviderId.OLLAMA:
            raise ValueError("BRAIN_SETTINGS_REFUSED")
        _boolean(self.ramp)
        if _integer(self.max_parallel) != 1:
            raise ValueError("BRAIN_SETTINGS_REFUSED")


@dataclass(frozen=True, slots=True)
class BrainSettings:
    budgets: tuple[ProviderBudget, ...]
    enabled: frozenset[ProviderId]
    max_concurrent_calls: int
    configured_cadence_s: int
    frame_timeout_ms: int

    def __post_init__(self) -> None:
        if type(self.budgets) is not tuple or any(
            type(row) is not ProviderBudget for row in self.budgets
        ):
            raise ValueError("BRAIN_SETTINGS_REFUSED")
        budgets = tuple(replace(row) for row in self.budgets)
        if len({row.provider_id for row in budgets}) != len(budgets):
            raise ValueError("BRAIN_SETTINGS_REFUSED")
        if (
            type(self.enabled) is not frozenset
            or any(type(p) is not ProviderId for p in self.enabled)
            or not self.enabled <= {b.provider_id for b in budgets}
        ):
            raise ValueError("BRAIN_SETTINGS_REFUSED")
        if _integer(self.max_concurrent_calls, 1) > _MAX_CONCURRENT:
            raise ValueError("BRAIN_SETTINGS_REFUSED")
        if not _MIN_CADENCE <= _integer(self.configured_cadence_s) <= _MAX_CADENCE:
            raise ValueError("BRAIN_SETTINGS_REFUSED")
        _integer(self.frame_timeout_ms, 1)
        object.__setattr__(self, "budgets", budgets)

    def budget(self, provider: ProviderId) -> ProviderBudget:
        for row in self.budgets:
            if row.provider_id is provider:
                return row
        raise ValueError("BRAIN_BUDGET_UNAVAILABLE")
