"""Native E0 software licence boundary.

Synthetic producer records do not establish actual phase acceptance.
"""

import asyncio
from dataclasses import replace
from typing import cast

import pytest

from tests.unit.config.support import valid_bootstrap
from trader.adapters.base.license import SoftwareLockRefusedError, software_phase_check
from trader.adapters.binance.license import LiveLockOpen, software_live_lock
from trader.config import Settings, build_settings, keys


class PhaseData:
    async def passed_phases(self, *, deadline_ns: int) -> tuple[int, ...]:
        assert deadline_ns > 0
        return tuple(range(1, 20))


class SettingsData:
    def __init__(self, value: object) -> None:
        self.value = value
        self.calls = 0

    async def current_settings(self, *, deadline_ns: int) -> Settings | None:
        assert deadline_ns > 0
        self.calls += 1
        if isinstance(self.value, Exception):
            raise self.value
        return cast("Settings | None", self.value)


def test_missing_settings_or_phase_producer_never_mints_software_capability() -> None:
    assert software_live_lock(None, SettingsData(build_settings(valid_bootstrap()))) is None
    assert software_live_lock(software_phase_check(PhaseData(), live_requires=19), None) is None


@pytest.mark.parametrize("value", [None, {}, ValueError("SYNTHETIC_PRIVATE_SETTINGS_DETAIL")])
def test_unknown_settings_refuses_without_serializing_or_leaking_producer(value: object) -> None:
    checker = software_live_lock(
        software_phase_check(PhaseData(), live_requires=19), SettingsData(value)
    )
    assert checker is not None
    with pytest.raises(SoftwareLockRefusedError, match="SETTINGS_UNKNOWN") as caught:
        asyncio.run(checker.require_open(deadline_ns=100))
    assert "SYNTHETIC_PRIVATE" not in str(caught.value)
    assert caught.value.__context__ is None


@pytest.mark.parametrize("required", [True, 5, 18, 20, "19", None])
def test_native_settings_key_must_match_native_phase_requirement(required: object) -> None:
    settings = build_settings(valid_bootstrap())
    data = SettingsData(
        replace(settings, values={**settings.values, keys.PHASE_LIVE_REQUIRES.name: required})
    )
    checker = software_live_lock(software_phase_check(PhaseData(), live_requires=19), data)
    assert checker is not None
    with pytest.raises(SoftwareLockRefusedError, match="SETTINGS_UNKNOWN"):
        asyncio.run(checker.require_open(deadline_ns=100))
    assert data.calls == 1


def test_native_predicate_mints_and_settings_are_reread_without_cached_pass() -> None:
    settings = build_settings(valid_bootstrap())
    data = SettingsData(settings)
    checker = software_live_lock(software_phase_check(PhaseData(), live_requires=19), data)
    assert checker is not None
    capability = asyncio.run(checker.mint(deadline_ns=100))
    assert type(capability) is LiveLockOpen
    assert capability.open is True
    data.value = None
    with pytest.raises(SoftwareLockRefusedError, match="SETTINGS_UNKNOWN"):
        asyncio.run(checker.require_open(deadline_ns=101))
    assert data.calls == 2


@pytest.mark.parametrize("value", [1, "true", False, None])
def test_native_capability_never_normalizes_truthy_values(value: object) -> None:
    with pytest.raises(SoftwareLockRefusedError, match="SOFTWARE_LOCK_CLOSED"):
        LiveLockOpen(cast("bool", value))


def test_software_admission_port_keeps_native_capability_inside_producer() -> None:
    data = SettingsData(build_settings(valid_bootstrap()))
    checker = software_live_lock(software_phase_check(PhaseData(), live_requires=19), data)
    assert checker is not None
    assert asyncio.run(checker.require_open(deadline_ns=100)) is True
    assert data.calls == 1
