# Standalone deploy tests retain the accepted namespace convention.
# ruff: noqa: INP001
"""P6R-08 first activation: Root's offline facts for an empty store (review finding 1).

Without a running Core the native facts were always unknown, so no release could ever be
installed or activated and Core could never start. Root now answers BOOTSTRAP_EMPTY_STORE only
while the native census shows no Core process and Core's data directory is empty: both schemas 0
(no database yet) and no LIVE authorization (no durable lva_ can exist without core.db). These
are synthetic DATA controls of each layer; the installed observation belongs to the native packet.
"""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from deploy.router import trader_release as release

DIGEST = "d" * 64
PYTHON = "e" * 64
TARGET = {"python": "cp314", "platform": "manylinux_2_41_aarch64"}


def observed(**changes: object) -> dict[str, object]:
    return {
        "bundle_sha256": DIGEST,
        "image": "0.2.1",
        "target": dict(TARGET),
        "python_sha256": PYTHON,
        "live_authorized": False,
        "schemas": {"core.db": 0, "market.db": 0},
        "reason": "BOOTSTRAP_EMPTY_STORE",
        **changes,
    }


# --- the kernel's closed answer -----------------------------------------------------------------


def key() -> tuple[str, str, str, str]:
    return ("a" * 32, "observe", "0.0.0.dev0", DIGEST)


def test_kernel_passes_only_the_exact_empty_store_facts() -> None:
    answer = kernel._release_observed_answer(key(), observed())
    assert (answer["state"], answer["reason"]) == ("PASS", "BOOTSTRAP_EMPTY_STORE")


@pytest.mark.parametrize(
    "changes",
    [
        {"live_authorized": True},
        {"live_authorized": None},
        {"schemas": {"core.db": 1, "market.db": 0}},
        {"schemas": {"core.db": False, "market.db": False}},
        {"schemas": {"core.db": 0}},
        {"schemas": {"core.db": 0, "market.db": 0, "paper.db": 0}},
    ],
)
def test_kernel_refuses_any_other_bootstrap_shape(changes: dict[str, object]) -> None:
    answer = kernel._release_observed_answer(key(), observed(**changes))
    assert (answer["state"], answer["reason"]) == ("REFUSED", "NATIVE_OBSERVATION_UNCONFIRMED")


def test_kernel_never_accepts_zero_schemas_as_ordinary_native_facts() -> None:
    answer = kernel._release_observed_answer(key(), observed(reason="NATIVE_FACTS_OBSERVED"))
    assert answer["state"] == "REFUSED"


# --- the deploy consumer ------------------------------------------------------------------------


def result(**changes: object) -> dict[str, object]:
    return {"state": "PASS", "reason": "BOOTSTRAP_EMPTY_STORE", "observation": observed(**changes)}


def test_receiver_turns_the_bootstrap_answer_into_compatible_empty_store_facts() -> None:
    facts = release._native_observed_facts(result(), DIGEST)
    assert type(facts) is release.PlatformFacts
    assert facts.schemas == (("core.db", 0), ("market.db", 0))
    assert facts.live_authorized is False


@pytest.mark.parametrize(
    "changes",
    [
        {"live_authorized": True},
        {"schemas": {"core.db": 2, "market.db": 0}},
        {"schemas": {"core.db": False, "market.db": False}},
        {"reason": "NATIVE_FACTS_OBSERVED"},
    ],
)
def test_receiver_refuses_a_partial_or_mixed_bootstrap(changes: dict[str, object]) -> None:
    with pytest.raises(release.ReleaseError, match="NATIVE_PARTIAL_FACTS_REFUSED"):
        release._native_observed_facts(result(**changes), DIGEST)


def test_receiver_refuses_a_bootstrap_reason_on_a_hold_state() -> None:
    held = {**result(), "state": "HOLD"}
    with pytest.raises(release.ReleaseError, match="NATIVE_PARTIAL_FACTS_REFUSED"):
        release._native_observed_facts(held, DIGEST)


# --- Root's offline observation -----------------------------------------------------------------


class _DataDirectory:
    """An actual directory descriptor standing in for Core's 1001-owned data directory."""

    def __init__(self, path: Path) -> None:
        self.fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)

    def check(self) -> None:
        pass

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1


def _kernel(data: Path, *, core_running: bool) -> image.Kernel:
    def directory(path: Path, uid: int) -> _DataDirectory:
        assert (path, uid) == (image.CORE_DATA, image.CORE_UID)
        return _DataDirectory(data)

    return cast(
        "image.Kernel",
        SimpleNamespace(core_process_absent=lambda: not core_running, SafeDirectory=directory),
    )


def test_root_reports_bootstrap_facts_only_without_core_and_with_an_empty_store(
    tmp_path: Path,
) -> None:
    assert Path("/data/state/core") == image.CORE_DATA
    assert image.BOOTSTRAP_SCHEMAS == (("core.db", 0), ("market.db", 0))
    k = _kernel(tmp_path, core_running=False)
    assert image._release_bootstrap(k) == (False, (("core.db", 0), ("market.db", 0)))


def test_a_running_core_process_keeps_the_native_answer(tmp_path: Path) -> None:
    assert image._release_bootstrap(_kernel(tmp_path, core_running=True)) is None


@pytest.mark.parametrize("entry", ["core.db", "market.db", "core.db-wal", "anything"])
def test_any_store_entry_keeps_the_facts_unknown(tmp_path: Path, entry: str) -> None:
    (tmp_path / entry).write_bytes(b"")
    assert image._release_bootstrap(_kernel(tmp_path, core_running=False)) is None


def test_an_unreadable_store_directory_holds(tmp_path: Path) -> None:
    def refused(_path: Path, _uid: int) -> None:
        raise PermissionError("DATA refusal")

    k = cast(
        "image.Kernel", SimpleNamespace(core_process_absent=lambda: True, SafeDirectory=refused)
    )
    assert image._release_bootstrap(k) is None
    assert tmp_path.is_dir()


def test_the_kernel_census_reads_the_actual_process_table() -> None:
    # The test process is not Core: the census completes, and it reports its own UID set.
    assert kernel.core_process_absent() is (os.getuid() != kernel.CORE_UID)
