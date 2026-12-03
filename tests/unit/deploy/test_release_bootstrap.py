# Standalone deploy tests retain the accepted namespace convention.
# ruff: noqa: INP001
"""P6R-08 first activation: Root's offline facts for an empty store (review finding 1).

Without a running Core the native facts were always unknown, so no release could ever be
installed or activated and Core could never start. Root now answers BOOTSTRAP_EMPTY_STORE only
while no release is declared (so no Core row exists or can start before the flip takes effect),
the native census shows no Core process and no store file exists in Core's data_dir, each read
twice: both
schemas 0 (no database yet) and no LIVE authorization (no durable lva_ can exist without core.db).
These are synthetic DATA controls of each layer; the installed observation belongs to the native
packet.
"""

from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from deploy.router import release_manifest as rm
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from deploy.router import trader_release as release
from tests.unit.deploy.test_image_release_coupling import installed as installed  # noqa: PLC0414 -- Explicit pytest fixture re-export.

from trader.store.constants import CORE_DB_FILENAME, MARKET_DB_FILENAME

K = cast("image.Kernel", kernel)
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
        assert (path, uid) == (image.CORE_STORE, image.CORE_UID)
        return _DataDirectory(data)

    return cast(
        "image.Kernel",
        SimpleNamespace(core_process_absent=lambda: not core_running, SafeDirectory=directory),
    )


@pytest.fixture
def undeclared(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    """No ``current`` link; each test may append True to declare one from the next read."""
    declared: list[bool] = [False]
    monkeypatch.setattr(image, "release_declared", lambda: declared[-1])
    return declared


def test_the_checked_store_is_cores_bootstrap_data_dir() -> None:
    # Core opens data_dir/core.db and data_dir/market.db; the image installs this public template
    # as /etc/trader/bootstrap.toml (x86 DIAG-P6-FIXCHECK-E80C measured data_dir /data/state).
    template = Path(image.__file__).with_name("bootstrap.example.toml")
    paths = tomllib.loads(template.read_text(encoding="utf-8"))["paths"]
    assert Path(paths["data_dir"]) == image.CORE_STORE == image.STATE
    assert {name for name, _version in image.BOOTSTRAP_SCHEMAS} == {
        CORE_DB_FILENAME,
        MARKET_DB_FILENAME,
    }
    assert set(image.STORE_FILES) == {
        name + suffix
        for name in (CORE_DB_FILENAME, MARKET_DB_FILENAME)
        for suffix in ("", "-wal", "-shm", "-journal")
    }


def test_root_reports_bootstrap_facts_only_without_core_and_with_an_empty_store(
    tmp_path: Path, undeclared: list[bool]
) -> None:
    assert image.BOOTSTRAP_SCHEMAS == (("core.db", 0), ("market.db", 0))
    # The image's own entries in /data/state are not a store.
    (tmp_path / "clock.mark").write_bytes(b"")
    (tmp_path / "core").mkdir()
    (tmp_path / "core-logs").mkdir()
    k = _kernel(tmp_path, core_running=False)
    assert image._release_bootstrap(k) == (False, (("core.db", 0), ("market.db", 0)))
    assert undeclared == [False]


def test_a_running_core_process_keeps_the_native_answer(
    tmp_path: Path, undeclared: list[bool]
) -> None:
    assert undeclared == [False]
    assert image._release_bootstrap(_kernel(tmp_path, core_running=True)) is None


def test_a_declared_release_keeps_the_facts_unknown(tmp_path: Path, undeclared: list[bool]) -> None:
    # A current link means a Core row may be declared and restarted at any moment (rollback of a
    # crash-looping release included): only a running Core's own answer can be trusted then.
    undeclared.append(True)
    assert image._release_bootstrap(_kernel(tmp_path, core_running=False)) is None


@pytest.mark.parametrize("entry", image.STORE_FILES)
def test_any_store_file_keeps_the_facts_unknown(
    tmp_path: Path, undeclared: list[bool], entry: str
) -> None:
    assert undeclared == [False]
    (tmp_path / entry).write_bytes(b"")
    assert image._release_bootstrap(_kernel(tmp_path, core_running=False)) is None


def test_a_dangling_store_link_keeps_the_facts_unknown(
    tmp_path: Path, undeclared: list[bool]
) -> None:
    assert undeclared == [False]
    (tmp_path / "core.db").symlink_to(tmp_path / "absent")
    assert image._release_bootstrap(_kernel(tmp_path, core_running=False)) is None


def test_an_unreadable_store_directory_holds(tmp_path: Path, undeclared: list[bool]) -> None:
    def refused(_path: Path, _uid: int) -> None:
        raise PermissionError("DATA refusal")

    k = cast(
        "image.Kernel", SimpleNamespace(core_process_absent=lambda: True, SafeDirectory=refused)
    )
    assert undeclared == [False]
    assert image._release_bootstrap(k) is None
    assert tmp_path.is_dir()


def test_each_fact_is_read_twice_and_a_change_on_the_second_pass_holds(
    tmp_path: Path, undeclared: list[bool]
) -> None:
    census: list[bool] = []
    listings: list[int] = []

    def absent() -> bool:
        census.append(True)
        return True

    def directory(path: Path, uid: int) -> _DataDirectory:
        assert (path, uid) == (image.CORE_STORE, image.CORE_UID)
        listings.append(len(listings))
        if len(listings) == 2:  # Core created its store between the two passes.
            (tmp_path / "core.db-wal").write_bytes(b"")
        return _DataDirectory(tmp_path)

    k = cast("image.Kernel", SimpleNamespace(core_process_absent=absent, SafeDirectory=directory))
    assert image._release_bootstrap(k) is None
    assert (len(census), listings) == (2, [0, 1])
    (tmp_path / "core.db-wal").unlink()
    assert image._release_bootstrap(k) == (False, image.BOOTSTRAP_SCHEMAS)
    assert (len(census), listings) == (4, [0, 1, 2, 3])
    assert undeclared == [False]


def test_a_core_that_appears_on_the_second_census_holds(
    tmp_path: Path, undeclared: list[bool]
) -> None:
    answers = iter((True, False))
    k = cast(
        "image.Kernel",
        SimpleNamespace(
            core_process_absent=lambda: next(answers),
            SafeDirectory=_kernel(tmp_path, core_running=False).SafeDirectory,
        ),
    )
    assert undeclared == [False]
    assert image._release_bootstrap(k) is None


def test_a_release_declared_on_the_second_pass_holds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = iter((False, True))
    monkeypatch.setattr(image, "release_declared", lambda: next(answers))
    assert image._release_bootstrap(_kernel(tmp_path, core_running=False)) is None


# --- the native census --------------------------------------------------------------------------


def test_the_kernel_census_reads_the_actual_process_table() -> None:
    # The test process is not Core: the census completes, and it reports its own UID set.
    assert kernel.core_process_absent() is (os.getuid() != kernel.CORE_UID)


def test_the_kernel_census_finds_an_actual_process_with_the_core_uid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The census reads the module's CORE_UID when it runs: naming this process's own UID makes
    # the test process (and its runner) an actual process with that UID in /proc.
    monkeypatch.setattr(kernel, "CORE_UID", os.getuid())
    assert kernel.core_process_absent() is False


# --- the Root job wiring ------------------------------------------------------------------------


IDENTITY: dict[str, object] = {"image": "0.2.1", "target": dict(TARGET), "python_sha256": PYTHON}


def _observe(installed: Path, capsys: pytest.CaptureFixture[str]) -> dict[str, object]:
    digest = rm.digest((installed / "bundle.tar").read_bytes())
    assert image._release_job(K, ("observe", installed.name, digest, "b" * 32)) == 0
    answer = json.loads(capsys.readouterr().out)
    assert answer["bundle_sha256"] == digest
    return {name: answer[name] for name in ("live_authorized", "schemas", "reason")}


def _unanswered(_kernel: object) -> object:
    raise ConnectionRefusedError("no Core answers on its socket")


@pytest.mark.parametrize("metadata", ["refused", "no-schemas"])
def test_observe_without_core_metadata_answers_the_bootstrap_facts(
    installed: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    metadata: str,
) -> None:
    monkeypatch.setattr(image, "_release_image_identity", lambda: IDENTITY)
    monkeypatch.setattr(
        image,
        "_release_metadata",
        _unanswered if metadata == "refused" else (lambda _kernel: (None, None)),
    )
    monkeypatch.setattr(
        image, "_release_bootstrap", lambda _kernel: (False, image.BOOTSTRAP_SCHEMAS)
    )
    assert _observe(installed, capsys) == {
        "live_authorized": False,
        "schemas": {"core.db": 0, "market.db": 0},
        "reason": "BOOTSTRAP_EMPTY_STORE",
    }


def test_observe_without_core_metadata_or_bootstrap_proof_holds(
    installed: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(image, "_release_image_identity", lambda: IDENTITY)
    monkeypatch.setattr(image, "_release_metadata", _unanswered)
    monkeypatch.setattr(image, "_release_bootstrap", lambda _kernel: None)
    assert _observe(installed, capsys) == {
        "live_authorized": None,
        "schemas": None,
        "reason": "SCHEMA_EXPORTS_UNAVAILABLE",
    }


def test_observe_never_replaces_an_answering_cores_facts(
    installed: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def forbidden(_kernel: object) -> object:
        raise AssertionError("an answering Core's facts are never replaced by bootstrap facts")

    monkeypatch.setattr(image, "_release_image_identity", lambda: IDENTITY)
    monkeypatch.setattr(
        image, "_release_metadata", lambda _kernel: (True, (("core.db", 3), ("market.db", 2)))
    )
    monkeypatch.setattr(image, "_release_bootstrap", forbidden)
    assert _observe(installed, capsys) == {
        "live_authorized": True,
        "schemas": {"core.db": 3, "market.db": 2},
        "reason": "NATIVE_FACTS_OBSERVED",
    }


class _PastLivePostureError(Exception):
    """The selfcheck went past its LIVE posture check to the candidate interpreter."""


@pytest.mark.parametrize(
    ("live", "bootstrap", "passes"),
    [
        ("unanswered", True, True),  # First install: no Core, no store, no lva_.
        ("unanswered", False, False),  # No Core answer and no proof: LIVE posture unknown.
        (True, True, False),  # A Core that reports LIVE is never overridden.
        (None, False, False),
    ],
)
def test_selfcheck_takes_bootstrap_live_false_only_without_a_core_answer(
    installed: Path,
    monkeypatch: pytest.MonkeyPatch,
    live: object,
    bootstrap: bool,
    passes: bool,
) -> None:
    def candidate(_kernel: object, _candidate: object) -> object:
        raise _PastLivePostureError

    digest = rm.digest((installed / "bundle.tar").read_bytes())
    monkeypatch.setattr(image, "_release_image_identity", lambda: IDENTITY)
    monkeypatch.setattr(
        image, "_release_live", _unanswered if live == "unanswered" else (lambda _kernel: live)
    )
    monkeypatch.setattr(
        image,
        "_release_bootstrap",
        lambda _kernel: (False, image.BOOTSTRAP_SCHEMAS) if bootstrap else None,
    )
    monkeypatch.setattr(image, "_release_candidate_executable", candidate)
    words = ("selfcheck", installed.name, digest, "c" * 32)
    if passes:
        with pytest.raises(_PastLivePostureError):
            image._release_job(K, words)
    else:
        with pytest.raises(image.ImageError, match="IMAGE release LIVE posture unavailable"):
            image._release_job(K, words)
