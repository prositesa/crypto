"""Fixtures of the Vault tests (Phase 2).

``windows_credman`` marks the tests that touch the REAL Windows Credential Manager. They use a
random namespace (``trader-test-<16 hex>``), never the namespace of the installation, and the
``real_vault`` fixture removes every entry of that namespace in a ``finally`` and then fails the
test if anything is left. The marker is registered here so the suite runs under
``--strict-markers`` whether or not pyproject.toml lists it.
"""

import secrets
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.unit.vault.support import STEP_1B_NS
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader.admin.vault.windows import WindowsVault

TEST_NAMESPACE_PREFIX = "trader-test-"
NAMESPACE_RANDOM_BYTES = 8


def pytest_configure(config: pytest.Config) -> None:
    """Register the marker of the tests that use the real Credential Manager."""
    config.addinivalue_line(
        "markers",
        "windows_credman: touches the real Windows Credential Manager under a random "
        "trader-test-<hex> namespace and always cleans up (tests/unit/vault)",
    )


@pytest.fixture
def clock() -> ManualClock:
    """A deterministic clock showing the day of the start of Phase 2."""
    return ManualClock(STEP_1B_NS)


@pytest.fixture
def test_namespace() -> str:
    """A fresh random namespace that no real entry can share."""
    return f"{TEST_NAMESPACE_PREFIX}{secrets.token_hex(NAMESPACE_RANDOM_BYTES)}"


@pytest.fixture
def real_vault(tmp_path: Path, test_namespace: str) -> "Iterator[WindowsVault]":
    """A ``WindowsVault`` on the real Credential Manager under a random namespace.

    Skips (and says why) when the platform is not Windows or the Credential Manager cannot be used
    in this session. Always removes what the test left and fails the test if something remains.
    """
    if sys.platform != "win32":
        pytest.skip("the Windows Credential Manager exists on Windows only")
    from trader.admin.vault.errors import VaultUnavailableError  # noqa: PLC0415
    from trader.admin.vault.windows import Win32CredentialBackend, WindowsVault  # noqa: PLC0415

    assert test_namespace.startswith(TEST_NAMESPACE_PREFIX)
    backend = Win32CredentialBackend()
    head = f"{test_namespace}/"
    vault = WindowsVault(test_namespace, overflow_dir=tmp_path / "overflow", backend=backend)
    try:
        backend.targets(head)
    except VaultUnavailableError as error:
        pytest.skip(f"the Credential Manager cannot be used in this session: {error}")
    try:
        yield vault
    finally:
        for target in backend.targets(head):
            backend.delete(target)
        leftovers = backend.targets(head)
        assert leftovers == (), "the test left Credential Manager entries behind"
