"""Prepared metadata stays held at the existing typed runner boundary."""

import asyncio
from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.brain.test_wire import ACCOUNT, STARTED_NS, call_request
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import COPILOT_SPEC, KIMI_SPEC, ProviderSpec
from trader_domain.brain_wire import BrainCallResult, BrainReason, NativeBrainRequest
from trader_domain.clock import ManualClock
from trader_harness.supervisor.env import build_env
from trader_harness.supervisor.runner import AdmissionRefusal, BrainRunner, RunnerScope


class _UncalledPort:
    """A unit port whose call count measures admission without launching a process."""

    def __init__(self) -> None:
        self.calls: list[NativeBrainRequest] = []

    async def execute(self, request: NativeBrainRequest) -> BrainCallResult:
        self.calls.append(request)
        raise AssertionError("prepared metadata reached the execution port")


@pytest.mark.parametrize("spec", [KIMI_SPEC, COPILOT_SPEC], ids=("kimi", "copilot"))
@pytest.mark.parametrize(
    ("pin", "reason", "code"),
    [
        (None, BrainReason.DISABLED, "tree_unpinned"),
        ("a" * 64, BrainReason.MODEL_REJECTED, "model_scope"),
    ],
)
def test_injected_prepared_metadata_does_not_admit_a_call(
    spec: ProviderSpec, pin: str | None, reason: BrainReason, code: str
) -> None:
    # The second case is synthetic metadata, never an installed-tree measurement.
    fixed = spec if pin is None else replace(spec, tree_sha256=pin)
    port = _UncalledPort()
    coordinator = BrainRunner(
        RunnerScope(fixed, ACCOUNT, Path("/accounts/prepared")),
        ManualClock(STARTED_NS),
        port,
    )
    value = asyncio.run(
        coordinator.run(call_request(model_id="unverified-model"), run_dir=Path("/runs/prepared"))
    )
    assert isinstance(value, AdmissionRefusal)
    assert (value.reason, value.detail_code) == (reason, code)
    assert port.calls == []


@pytest.mark.parametrize("spec", [KIMI_SPEC, COPILOT_SPEC], ids=("kimi", "copilot"))
def test_prepared_environment_uses_the_leased_home_without_parent_overrides(
    spec: ProviderSpec, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", "/foreign/account")
    monkeypatch.setenv("KIMI_CODE_HOME", "/foreign/kimi")
    monkeypatch.setenv("COPILOT_HOME", "/foreign/copilot")
    home = Path("/accounts/prepared")
    child = build_env(spec, home, Path("/runs/prepared"))
    assert child["HOME"] == str(home)
    assert "KIMI_CODE_HOME" not in child
    if spec.provider is ProviderId.COPILOT_CLI:
        assert child["COPILOT_HOME"] == str(home / ".copilot")
        assert child["COPILOT_AUTO_UPDATE"] == "false"
    else:
        assert child["KIMI_CODE_NO_AUTO_UPDATE"] == "1"
        assert child["KIMI_DISABLE_TELEMETRY"] == "1"
        assert "COPILOT_HOME" not in child
