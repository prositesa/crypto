"""M59 at the existing native coordinator boundary; the port is explicit unit DATA."""

import asyncio

import pytest

from tests.unit.brain.test_runner import RUN, FakePort, _coordinator
from tests.unit.brain.test_wire import STARTED_NS, call_request
from trader_domain.brain_wire import BrainCallResult, BrainReason
from trader_domain.clock import ManualClock
from trader_harness.supervisor.runner import AdmissionRefusal

VAULT_PATHS = ("/data/vault", "/data/vault/unit-entry")
CLEAN_TEXT = "public market context: /data/vault.toml /data/vault_analytics"


@pytest.mark.parametrize("field", ["system_text", "user_text"])
@pytest.mark.parametrize("vault_path", VAULT_PATHS)
def test_vault_path_is_refused_before_execution_after_clean_request_succeeds(
    field: str, vault_path: str
) -> None:
    clean_clock = ManualClock(STARTED_NS)
    clean_port = FakePort(clean_clock)
    clean = call_request(**{field: CLEAN_TEXT})
    clean_result = asyncio.run(_coordinator(clean_clock, clean_port).run(clean, run_dir=RUN))
    assert type(clean_result) is BrainCallResult
    assert clean_port.calls == [clean]

    clock = ManualClock(STARTED_NS)
    port = FakePort(clock)
    poisoned = call_request(**{field: vault_path})
    result = asyncio.run(_coordinator(clock, port).run(poisoned, run_dir=RUN))
    assert type(result) is AdmissionRefusal
    assert result.reason is BrainReason.SECRET_IN_PROMPT
    assert result.detail_code == "secret_in_prompt"
    assert port.calls == []


URI_CLEAN_TEXT = (
    "public market context: file:///data/vault.toml file:///data/vault_analytics "
    "file:///data/vaults file:///tmp/data/vault /data/vaults /tmp/data/vault "
    "FiLe:///data/vault.toml FiLe:///data/vault_analytics file:///data/Vault /DATA/vault"
)


@pytest.mark.parametrize("field", ["system_text", "user_text"])
@pytest.mark.parametrize(
    "vault_uri",
    [
        "file:///data/vault",
        "file:///data/vault/unit-entry",
        "FiLe:///data/vault",
        "FiLe:///data/vault/unit-entry",
    ],
)
def test_vault_file_uri_reuses_the_same_no_execution_control(
    monkeypatch: pytest.MonkeyPatch, field: str, vault_uri: str
) -> None:
    # This replaces only synthetic prompt input, never the native guard or port.
    monkeypatch.setattr(f"{__name__}.CLEAN_TEXT", URI_CLEAN_TEXT)
    test_vault_path_is_refused_before_execution_after_clean_request_succeeds(
        field=field, vault_path=vault_uri
    )
