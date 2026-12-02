"""Settings-to-runner value plumbing only; synthetic metadata proves no server readiness."""

import asyncio
from dataclasses import astuple, replace
from typing import NoReturn

import pytest

from tests.unit.brain.test_runner_startup import arguments
from tests.unit.config.support import row, valid_bootstrap
from trader.config import build_settings
from trader.config.ollama_settings import OLLAMA_KEYS, SettingsLocalLimits
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import CLAUDE_SPEC, SPECS
from trader_domain.brain_wire import RunnerHello
from trader_domain.clock import Clock, SystemClock
from trader_harness.providers.local.ollama import LocalLimits
from trader_harness.supervisor import startup
from trader_harness.supervisor.startup import (
    InstalledCliObservation,
    StartupCode,
    StartupHeldError,
    parse_settings,
)


def _local_arguments() -> list[str]:
    values = arguments()
    values[values.index("--provider") + 1] = "ollama"
    return values


def _produced() -> SettingsLocalLimits:
    settings = build_settings(
        valid_bootstrap(),
        [
            row(key, str(value))
            for key, value in zip(OLLAMA_KEYS, (2, 4096, 256, 60, 65536), strict=True)
        ],
    )
    return SettingsLocalLimits.from_settings(settings)


def test_actual_settings_compiler_builds_existing_runner_local_limits() -> None:
    produced = _produced()
    parsed = parse_settings([*_local_arguments(), *produced.runner_arguments()])
    assert parsed.provider is ProviderId.OLLAMA
    assert type(parsed.local_limits) is LocalLimits
    assert astuple(parsed.local_limits) == (2, 4096, 256, 60, 65536)
    assert ProviderId.OLLAMA not in SPECS


@pytest.mark.parametrize("missing", range(5))
def test_partial_local_flags_are_held_before_any_process_work(missing: int) -> None:
    local = list(_produced().runner_arguments())
    del local[missing * 2 : missing * 2 + 2]
    with pytest.raises(StartupHeldError) as refused:
        parse_settings([*_local_arguments(), *local])
    assert refused.value.code is StartupCode.CONFIGURATION_UNAVAILABLE


def test_absent_local_flags_and_nonlocal_provider_flags_are_refused() -> None:
    with pytest.raises(StartupHeldError) as absent:
        parse_settings(_local_arguments())
    assert absent.value.code is StartupCode.CONFIGURATION_UNAVAILABLE
    with pytest.raises(StartupHeldError) as other:
        parse_settings([*arguments(), *_produced().runner_arguments()])
    assert other.value.code is StartupCode.CONFIGURATION_UNAVAILABLE
    assert parse_settings(arguments()).local_limits is None


@pytest.mark.parametrize(
    ("flag", "value"),
    [
        ("--local-num-thread", "17"),
        ("--local-num-ctx", "131073"),
        ("--local-num-predict", "32769"),
        ("--local-timeout-s", "59"),
        ("--local-max-response-bytes", "4194305"),
        ("--local-num-thread", "true"),
    ],
)
def test_runner_rechecks_engineering_bounds_from_image_arguments(flag: str, value: str) -> None:
    local = list(_produced().runner_arguments())
    local[local.index(flag) + 1] = value
    with pytest.raises(StartupHeldError) as refused:
        parse_settings([*_local_arguments(), *local])
    assert refused.value.code is StartupCode.CONFIGURATION_UNAVAILABLE


def test_bootstrap_hands_same_limits_to_the_injected_factory_without_starting_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Synthetic installation/UID inputs exercise only the fourth argument, not admission."""
    settings = parse_settings([*_local_arguments(), *_produced().runner_arguments()])
    observed = InstalledCliObservation(
        replace(CLAUDE_SPEC, provider=ProviderId.OLLAMA, version_pin="0.40.3"),
        "0.40.3",
        "d" * 64,
    )
    calls: list[LocalLimits] = []

    class FactoryReachedError(RuntimeError):
        pass

    class ObservedFactory:
        def create(
            self,
            observation: InstalledCliObservation,
            hello: RunnerHello,
            clock: Clock,
            limits: LocalLimits,
        ) -> NoReturn:
            assert observation is observed
            assert hello.provider_id is ProviderId.OLLAMA
            assert hello.cli_version == "0.40.3"
            assert type(clock) is SystemClock
            calls.append(limits)
            raise FactoryReachedError("fixture stops before any session or network")

    monkeypatch.setattr(startup, "guard_process", lambda: None)
    monkeypatch.setattr(startup, "require_runner_uid", lambda _provider: None)
    monkeypatch.setattr(startup, "installed_cli", lambda *_args, **_kwargs: observed)
    with pytest.raises(FactoryReachedError):
        asyncio.run(startup.bootstrap(settings, local_factory=ObservedFactory()))
    assert len(calls) == 1
    assert calls[0] is settings.local_limits
    assert ProviderId.OLLAMA not in SPECS
