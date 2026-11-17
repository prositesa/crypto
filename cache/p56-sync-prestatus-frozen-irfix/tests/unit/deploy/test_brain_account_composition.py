# ruff: noqa: INP001
"""IMAGE factory wiring controls; declared DATA seams never certify native readiness."""

from __future__ import annotations

import hashlib
import importlib.abc
import importlib.machinery
import importlib.util
import os
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_account_homes as homes
from deploy.router import brain_root_policy as policy
from deploy.router import brain_runtime_policy as runtime_policy
from deploy.router import brain_spawn_helper as helper

if TYPE_CHECKING:
    from collections.abc import Callable
    from importlib.machinery import ModuleSpec
    from typing import Any

_BOOT = "01234567-89ab-cdef-0123-456789abcdef"


class _ProbeData:
    """Native owner ABI DATA substitute, not an observed native kernel."""

    def __init__(self, *, denied: bool = False) -> None:
        self.denied = denied
        self.calls: list[tuple[object, ...]] = []

    def measure(self) -> SimpleNamespace:
        self.calls.append(("measure",))
        if self.denied:
            raise RuntimeError("native domain unavailable")
        return SimpleNamespace(boot_id=_BOOT, time_namespace="time:[7]", monotonic_ns=10)

    def observe_peer(self, pid: int, uid: int, gid: int) -> SimpleNamespace:
        self.calls.append(("peer", pid, uid, gid))
        if self.denied:
            raise RuntimeError("native own/peer domain refused")
        return SimpleNamespace(
            boot_id=_BOOT,
            time_namespace="time:[7]",
            monotonic_ns=11,
            peer_pid=pid,
            peer_uid=uid,
            peer_start_ticks=19,
            peer_proc_dev=4,
            peer_proc_ino=51,
            peer_ns_dev=4,
            peer_ns_ino=52,
        )


def test_production_factory_uses_one_probe_and_same_loaded_home_types_lazily(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # DATA-only composition seam: no root UID/file/mount/native kernel approval.
    observed: list[tuple[Path, object]] = []
    probe = _ProbeData()
    home_module = homes
    monkeypatch.setattr(home_module, "require_root", lambda: None)
    monkeypatch.setattr(policy, "_production_probe", lambda: probe)
    budget_bytes = runtime_policy.defaults().encode()
    acquired: list[bytes] = []

    def budget_data() -> tuple[int, int]:
        # Only acquisition is DATA; the real closed decoder still validates bytes.
        acquired.append(budget_bytes)
        return policy._decode_clock_budgets(budget_bytes)

    monkeypatch.setattr(policy, "_clock_budgets", budget_data)

    def inventory(
        cls: type[policy.RootPolicy], release: Path, *, account_homes: object = None
    ) -> policy.RootPolicy:
        observed.append((release, account_homes))
        result = object.__new__(cls)
        result.account_homes = cast("homes.AccountHomes", account_homes)
        return result

    monkeypatch.setattr(policy.RootPolicy, "from_paths", classmethod(inventory))
    release = Path("/opt/brain-sb/actual_selected_slot")
    result = policy.RootPolicy.production_from_paths(release)
    assert len(observed) == 1
    assert observed[0][0] is release
    assert type(result.account_homes) is home_module.AccountHomes
    assert result.account_homes is not None
    measurements = result.account_homes.measurements
    assert type(measurements) is policy._AccountMeasurements
    measurements = cast("Any", measurements)  # Static DATA view; runtime assertions stay exact.
    assert measurements.probe is probe
    assert probe.calls == []  # Native constructor stays lazy, never fabricates a stamp.
    stamp = measurements.measure()
    assert type(stamp) is home_module.KernelStamp
    assert (stamp.boot_id, stamp.time_namespace, stamp.monotonic_ns) == (_BOOT, "time:[7]", 10)
    peer = result.account_homes.measure_peer(1234, 1120, 1120)
    assert type(peer) is home_module.PeerKernelStamp
    assert (peer.boot_id, peer.time_namespace, peer.monotonic_ns) == (_BOOT, "time:[7]", 11)
    assert (peer.peer_pid, peer.peer_uid, peer.peer_start_ticks) == (1234, 1120, 19)
    assert (peer.peer_proc_dev, peer.peer_proc_ino, peer.peer_ns_dev, peer.peer_ns_ino) == (
        4,
        51,
        4,
        52,
    )
    assert probe.calls == [("measure",), ("peer", 1234, 1120, 1120)]
    assert policy.accounts is home_module  # type: ignore[attr-defined]  # Same private loaded module.
    assert acquired == [budget_bytes]
    assert result.clock_limits == (5000, 120000)


def test_actual_probe_source_is_compiled_from_verified_bytes_without_reloading_home(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Only protected-file acquisition is replaced by actual source DATA here.
    # This executes the actual pinned constructor, not any native measurement.
    original = homes
    probe_source = Path(__file__).parents[3] / "deploy/router/brain_clock_probe.py"
    raw = probe_source.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == policy._PRODUCTION_PROBE_SHA
    home_path = Path(original.__file__).absolute()
    monkeypatch.setattr(policy, "_PRODUCTION_HOME_FILE", home_path)
    reads: list[tuple[Path, str]] = []

    def protected(path: Path, digest: str) -> bytes:
        reads.append((path, digest))
        if path == home_path:
            return Path(original.__file__).read_bytes()
        assert path == policy._PRODUCTION_PROBE_FILE
        assert digest == policy._PRODUCTION_PROBE_SHA
        return raw

    monkeypatch.setattr(policy, "_factory_module_bytes", protected)
    probe = policy._production_probe()
    assert type(probe).__name__ == "ClockProbe"
    assert type(probe).__module__ == "_brain_root_account_clock_probe"
    assert vars(probe) == {}
    assert reads == [
        (home_path, policy._PRODUCTION_HOME_SHA),
        (policy._PRODUCTION_PROBE_FILE, policy._PRODUCTION_PROBE_SHA),
    ]
    assert policy.accounts is original  # type: ignore[attr-defined]  # No second Home module.


def test_production_probe_refuses_a_different_home_module_before_code_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(policy, "_PRODUCTION_HOME_FILE", Path("/other/brain_account_homes.py"))

    def forbidden(_path: Path, _digest: str) -> bytes:
        raise AssertionError("wrong class-identity module must not load code")

    monkeypatch.setattr(policy, "_factory_module_bytes", forbidden)
    with pytest.raises(helper.HeldError, match="fixed IMAGE account module"):
        policy._production_probe()


@pytest.mark.parametrize("operation", ["own", "peer"])
def test_native_probe_denial_stays_held_without_a_domain_or_clock_fallback(
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    probe = _ProbeData(denied=True)
    monkeypatch.setattr(homes, "require_root", lambda: None)
    monkeypatch.setattr(policy, "_production_probe", lambda: probe)
    owner = policy._AccountMeasurements()
    action: Callable[[], object] = (
        owner.measure if operation == "own" else lambda: owner.observe_peer(1234, 1120, 1120)
    )
    with pytest.raises(homes.AccountHeldError, match=r"NATIVE.*UNAVAILABLE"):
        action()
    assert probe.calls == ([("measure",)] if operation == "own" else [("peer", 1234, 1120, 1120)])


def test_missing_protected_probe_refuses_factory_before_release_or_listener(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(homes, "require_root", lambda: None)

    def missing() -> policy._NativeProbe:
        raise FileNotFoundError("declared fixture missing artifact")

    def forbidden(*_args: object, **_kwargs: object) -> policy.RootPolicy:
        raise AssertionError("missing artifact reached release composition")

    monkeypatch.setattr(policy, "_production_probe", missing)
    monkeypatch.setattr(policy.RootPolicy, "from_paths", forbidden)
    with pytest.raises(helper.HeldError, match="production IMAGE account factory unavailable"):
        policy.RootPolicy.production_from_paths(Path("/opt/brain-sb/fixture"))


@pytest.mark.parametrize(
    "keyword", ["namespace", "clock", "verified", "probe_path", "account_homes"]
)
def test_production_factory_has_no_caller_authority_override(keyword: str) -> None:
    with pytest.raises(TypeError):
        policy.RootPolicy.production_from_paths(
            Path("/opt/brain-sb/fixture"), **{keyword: object()}
        )


def test_real_wrong_uid_cannot_load_a_production_clock_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if sys.platform == "linux" and os.getresuid() == (0, 0, 0) and os.getresgid() == (0, 0, 0):
        # Actual root role is qualified separately; this ordinary control needs no fake UID.
        homes.require_root()
        return

    def forbidden() -> policy._NativeProbe:
        raise AssertionError("wrong native UID reached protected module import")

    monkeypatch.setattr(policy, "_production_probe", forbidden)
    with pytest.raises(helper.HeldError, match="production IMAGE account factory unavailable"):
        policy.RootPolicy.production_from_paths(Path("/opt/brain-sb/fixture"))


def test_real_file_custody_is_required_before_factory_code_bytes_are_read(tmp_path: Path) -> None:
    path = tmp_path / "probe.py"
    path.write_bytes(b"VALUE = 1\n")
    path.chmod(0o644)
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with pytest.raises(helper.HeldError, match="factory module refused"):
            policy._factory_file_bytes(parent, path.name)
    finally:
        os.close(parent)


class _EntryLoader(importlib.abc.Loader):
    """Declared helper entry-point DATA seam, never a protected artifact substitute."""

    def __init__(self, factory: type[object]) -> None:
        self.factory = factory

    def create_module(self, _spec: ModuleSpec) -> None:
        return None

    def exec_module(self, module: ModuleType) -> None:
        module.RootPolicy = self.factory  # type: ignore[attr-defined]  # Explicit unit loader ABI.


@pytest.mark.parametrize("refused", [False, True])
def test_actual_helper_entry_calls_production_factory_before_listener(
    monkeypatch: pytest.MonkeyPatch,
    refused: bool,
) -> None:
    events: list[tuple[object, ...]] = []
    selected = Path("/opt/brain-sb/actual_selected_slot")
    owner = object()

    class Factory:
        @classmethod
        def from_paths(cls, _path: Path) -> object:
            raise AssertionError("actual helper bypassed production account factory")

        @classmethod
        def production_from_paths(cls, path: Path) -> object:
            events.append(("factory", path))
            if refused:
                raise helper.HeldError("production fixture refused")
            return owner

    def specification(name: str, path: Path) -> ModuleSpec:
        assert path.name == "brain_root_policy.py"
        return importlib.machinery.ModuleSpec(name, _EntryLoader(Factory))

    def listening(*, policy: object, clock: helper.ClockPort) -> None:
        events.append(("listener", policy, type(clock)))

    monkeypatch.setattr(sys, "argv", ["helper", "--serve", "--trusted-release", str(selected)])
    monkeypatch.setattr(helper, "_root_main", lambda: None)
    monkeypatch.setattr(helper, "_root_file", lambda _path: None)
    monkeypatch.setattr(importlib.util, "spec_from_file_location", specification)
    monkeypatch.setattr(helper, "serve_forever", listening)
    monkeypatch.setitem(sys.modules, "brain_root_policy", policy)
    monkeypatch.setitem(sys.modules, "brain_spawn_helper", helper)
    if refused:
        with pytest.raises(helper.HeldError, match="production fixture refused"):
            helper._main()
        assert events == [("factory", selected)]
    else:
        helper._main()
        assert events == [("factory", selected), ("listener", owner, helper.MonotonicClock)]
