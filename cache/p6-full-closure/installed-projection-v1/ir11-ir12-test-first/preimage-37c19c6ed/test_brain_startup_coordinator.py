# Standalone IMAGE tests follow the existing deploy namespace convention.
# ruff: noqa: INP001
"""Coordinator causality and actual-root file controls, never provider/approval acceptance."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_startup_coordinator as coordinator

from trader.sys.service import brain_installation as consumer
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_specs import SPECS
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable

_BOOT = "01234567-89ab-cdef-0123-456789abcdef"
_ROOT_CASES = ("publish-refresh", "custody", "mutation", "partial-write")


def _release() -> SimpleNamespace:
    return SimpleNamespace(
        path=Path("/opt/brain-sb/1.2.3"),
        sv="1.2.3",
        sequence=7,
        bundle_sha256="a" * 64,
        table_sha256="b" * 64,
    )


def _receipt() -> bytes:
    release = _release()
    return (
        coordinator._canonical(
            {
                "format": 1,
                "sv": release.sv,
                "seq": release.sequence,
                "bundle_sha256": release.bundle_sha256,
                "table_sha256": release.table_sha256,
            }
        )
        + b"\n"
    )


def _row(provider: str, measured: int) -> dict[str, object]:
    spec = SPECS[ProviderId(provider)]
    return {
        "format": "brain.startup.v1",
        "provider_id": provider,
        "runner_uid": UID_OF[spec.provider] + 30,
        "cli_uid": UID_OF[spec.provider],
        "sv": "1.2.3",
        "seq": 7,
        "bundle_sha256": "a" * 64,
        "table_sha256": "b" * 64,
        "receipt_sha256": hashlib.sha256(_receipt()).hexdigest(),
        "tree_pin_sha256": "d" * 64,
        "tree_sha256": "d" * 64,
        "cli_version": spec.version_pin,
        "stdout_sha256": "e" * 64,
        "stderr_sha256": "f" * 64,
        "measured_mono_ns": measured,
    }


def _projection() -> dict[str, object]:
    now = SystemClock().monotonic_ns()
    row = _row("codex_cli", now)
    return {
        "format": coordinator.FORMAT,
        "boot_id": consumer._boot_id(),
        "time_namespace": consumer._time_namespace(),
        "published_mono_ns": now,
        "observation_max_age_ms": 300_000,
        "release": {name: row[name] for name in coordinator._RELEASE_FIELDS},
        "observations": [row],
    }


def _composition(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    failure: str,
) -> tuple[list[str], list[dict[str, object]]]:
    # Unit composition spies only: no real signed release, CLI, UID or mount claim.
    events: list[str] = []
    outputs: list[dict[str, object]] = []
    observed: dict[str, bytes] = {}
    release = _release()
    checks = 0

    def verified() -> SimpleNamespace:
        nonlocal checks
        checks += 1
        events.append("verified")
        return (
            SimpleNamespace(**{**vars(release), "sequence": 8})
            if failure == "release-change" and checks > 1
            else release
        )

    def observe(_release: object, provider: str, model: str) -> Path:
        events.append("observe:" + provider + ":" + model)
        if failure == "second-fails" and provider == "codex_cli":
            raise coordinator.InstallationHeldError("synthetic second observation refusal")
        row = _row(provider, 100)
        if failure == "old-observation":
            row["measured_mono_ns"] = 0
        if failure == "tree-mismatch":
            row["tree_sha256"] = "0" * 64
        observed[provider] = coordinator._canonical(row)
        return coordinator.OBSERVATIONS / (provider + ".json")

    def read(path: Path, _limit: int = 4096, _mode: int = 0o444) -> bytes:
        return _receipt() if path.name == "root.trust.json" else observed[path.stem]

    def publish(value: dict[str, object]) -> Path:
        outputs.append(value)
        events.append("publish")
        return coordinator.PUBLIC_PATH

    profiles = tuple(
        SimpleNamespace(
            provider=provider,
            uid=UID_OF[ProviderId(provider)],
            pin="d" * 64,
            version=SPECS[ProviderId(provider)].version_pin,
            model_pattern="model-[ab]",
        )
        for provider in ("claude_cli", "codex_cli")
    )
    policy = SimpleNamespace(
        profiles=profiles, installed_providers=lambda: ("claude_cli", "codex_cli")
    )
    image = SimpleNamespace(
        verified_brain_release=verified,
        observe_brain_startup=observe,
        BRAIN_POLICY=Path("/fixed/brain_root_policy.py"),
        _image_module=lambda *_: SimpleNamespace(
            RootPolicy=SimpleNamespace(from_paths=lambda _: policy)
        ),
        _RUNTIME_POLICY=SimpleNamespace(
            load=lambda: SimpleNamespace(observation_max_age_ms=300_000)
        ),
    )
    mountinfo = tmp_path / "mountinfo"
    mountinfo.write_text(
        "1 2 0:3 / /run/trader-brain-installed rw - tmpfs none rw\n", encoding="utf-8"
    )
    monkeypatch.setattr(coordinator, "MOUNTINFO", mountinfo)
    monkeypatch.setattr(coordinator, "_root", lambda: None)
    monkeypatch.setattr(coordinator, "_image", lambda: image)
    monkeypatch.setattr(coordinator, "_read", read)
    monkeypatch.setattr(coordinator, "_boot_id", lambda: _BOOT)
    monkeypatch.setattr(coordinator, "_time_namespace", lambda: "time:[12345]")
    monkeypatch.setattr(coordinator, "_mono", lambda: 100)
    monkeypatch.setattr(coordinator, "_publish", publish)
    return events, outputs


def test_all_requested_actual_observation_calls_precede_one_projection_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events, outputs = _composition(monkeypatch, tmp_path, "none")
    assert (
        coordinator.coordinate(_release(), {"codex_cli": "model-b", "claude_cli": "model-a"})
        == coordinator.PUBLIC_PATH
    )
    assert events == [
        "verified",
        "observe:claude_cli:model-a",
        "observe:codex_cli:model-b",
        "verified",
        "publish",
    ]
    assert len(outputs) == 1
    rows = cast("list[dict[str, object]]", outputs[0]["observations"])
    assert [row["provider_id"] for row in rows] == ["claude_cli", "codex_cli"]
    assert all(row["tree_sha256"] == "d" * 64 for row in rows)
    assert SPECS[ProviderId.CODEX_CLI].tree_sha256 is None


@pytest.mark.parametrize(
    "failure", ["second-fails", "old-observation", "tree-mismatch", "release-change"]
)
def test_partial_old_mismatched_or_changed_release_never_publishes_success(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    events, outputs = _composition(monkeypatch, tmp_path, failure)
    with pytest.raises(coordinator.InstallationHeldError):
        coordinator.coordinate(_release(), {"claude_cli": "model-a", "codex_cli": "model-b"})
    assert not outputs
    assert "publish" not in events


@pytest.mark.parametrize(
    "selections", [{}, {"unknown": "model-a"}, {"codex_cli": ""}, {"codex_cli": "guessed"}]
)
def test_human_model_selection_is_required_without_default_or_unknown_provider(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    selections: dict[str, str],
) -> None:
    events, outputs = _composition(monkeypatch, tmp_path, "none")
    with pytest.raises(
        coordinator.InstallationHeldError, match="EXPLICIT_MODEL_SELECTION_REQUIRED"
    ):
        coordinator.coordinate(_release(), selections)
    assert not outputs
    assert not any(event.startswith("observe:") for event in events)


def test_exact_shared_mount_parser_distinguishes_brain_writer_from_core_reader() -> None:
    row = "1 2 0:3 / /run/trader-brain-installed rw,relatime - tmpfs none rw\n"
    assert coordinator.shared_mount(row, readonly=False)
    assert not coordinator.shared_mount(row, readonly=True)
    assert not coordinator.shared_mount(row + row, readonly=False)
    assert not coordinator.shared_mount(
        row.replace("/run/trader-brain-installed", "/run"), readonly=False
    )


def _native_publish(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = root / "providers.json"
    patch.setattr(coordinator, "PUBLIC_PATH", target)
    patch.setattr(consumer, "PUBLIC_PATH", target)
    value = _projection()
    assert coordinator._publish(value) == target
    info = target.lstat()
    assert info.st_uid == info.st_gid == 0
    assert stat.S_IMODE(info.st_mode) == 0o444
    assert info.st_nlink == 1
    os.utime(target, ns=(0, info.st_mtime_ns))
    before = target.lstat()
    original_write = coordinator._write_all

    def write_and_real_reader(descriptor: int, data: bytes) -> None:
        original_write(descriptor, data)
        pid = os.fork()
        if pid == 0:
            try:
                os.setgroups([])
                os.setgid(1001)
                os.setuid(1001)
                actual = consumer._protected_projection()
                os._exit(0 if actual == coordinator._canonical(value) + b"\n" else 1)
            except (OSError, RuntimeError):
                os._exit(2)
        assert os.waitpid(pid, 0) == (pid, 0)
        after = target.lstat()
        assert after.st_atime_ns > before.st_atime_ns
        assert coordinator._file_identity(before) == coordinator._file_identity(after)

    successor = copy.deepcopy(value)
    successor["published_mono_ns"] = SystemClock().monotonic_ns()
    with patch.context() as scheduled:
        scheduled.setattr(coordinator, "_write_all", write_and_real_reader)
        assert coordinator._publish(successor) == target
    raw = consumer._protected_projection()
    result = consumer.decode_specs(
        raw,
        now_mono_ns=SystemClock().monotonic_ns(),
        boot_id=consumer._boot_id(),
        time_namespace=consumer._time_namespace(),
        max_age_ms=300_000,
    )
    assert result[ProviderId.CODEX_CLI].tree_sha256 == "d" * 64
    assert ProviderId.CLAUDE_CLI not in result
    assert list(root.iterdir()) == [target]
    return ["actual_root_publish_core_reader", "actual_uid1001_atime_only_read_allows_refresh"]


def _native_custody(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = root / "providers.json"
    patch.setattr(coordinator, "PUBLIC_PATH", target)
    patch.setattr(consumer, "PUBLIC_PATH", target)
    sentinel = root / "sentinel"
    sentinel.write_bytes(coordinator._canonical(_projection()) + b"\n")
    sentinel.chmod(0o444)
    target.symlink_to(sentinel)
    with pytest.raises(consumer.InstallationUnavailableError, match="CUSTODY_REFUSED"):
        consumer._protected_projection()
    target.unlink()
    os.link(sentinel, target)
    with pytest.raises(consumer.InstallationUnavailableError, match="CUSTODY_REFUSED"):
        consumer._protected_projection()
    target.unlink()
    target.write_bytes(sentinel.read_bytes())
    target.chmod(0o400)
    with pytest.raises(coordinator.InstallationHeldError, match="CUSTODY_REFUSED"):
        coordinator._publish(_projection())
    target.chmod(0o444)
    os.chown(target, 1001, 1001, follow_symlinks=False)
    with pytest.raises(consumer.InstallationUnavailableError, match="CUSTODY_REFUSED"):
        consumer._protected_projection()
    with pytest.raises(coordinator.InstallationHeldError, match="CUSTODY_REFUSED"):
        coordinator._publish(_projection())
    assert target.lstat().st_uid == 1001
    return ["actual_symlink_hardlink_mode_foreign_uid_refused"]


def _native_mutation(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = root / "providers.json"
    patch.setattr(coordinator, "PUBLIC_PATH", target)
    patch.setattr(consumer, "PUBLIC_PATH", target)
    controls = []
    original_read = os.read
    for case in ("content", "mode", "inode"):
        if target.exists():
            target.unlink()
        coordinator._publish(_projection())
        fired = False

        def read_then_change(descriptor: int, count: int, selected: str = case) -> bytes:
            nonlocal fired
            data = original_read(descriptor, count)
            if not fired:
                fired = True
                if selected == "mode":
                    target.chmod(0o400)
                elif selected == "content":
                    target.chmod(0o644)
                    with target.open("ab") as output:
                        output.write(b" ")
                    target.chmod(0o444)
                else:
                    new = root / "replacement"
                    new.write_bytes(target.read_bytes())
                    new.chmod(0o444)
                    new.replace(target)
            return data

        with patch.context() as scheduled:
            scheduled.setattr(os, "read", read_then_change)
            with pytest.raises(consumer.InstallationUnavailableError, match="FILE_CHANGED"):
                consumer._protected_projection()
        assert fired
        controls.append("actual_core_read_" + case + "_mutation_refused")
    original_write = coordinator._write_all

    def write_then_change_target(descriptor: int, data: bytes) -> None:
        original_write(descriptor, data)
        target.chmod(0o400)

    with patch.context() as scheduled:
        scheduled.setattr(coordinator, "_write_all", write_then_change_target)
        with pytest.raises(coordinator.InstallationHeldError, match="TARGET_CHANGED"):
            coordinator._publish(_projection())
    assert stat.S_IMODE(target.lstat().st_mode) == 0o400
    assert list(root.iterdir()) == [target]
    controls.append("actual_publish_target_mode_mutation_refused")
    return controls


def _native_partial(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = root / "providers.json"
    patch.setattr(coordinator, "PUBLIC_PATH", target)
    value = _projection()
    coordinator._publish(value)
    original = target.read_bytes()
    before = target.lstat()

    def partial(descriptor: int, data: bytes) -> None:
        os.write(descriptor, data[:1])
        raise OSError("synthetic write failure")

    with patch.context() as scheduled:
        scheduled.setattr(coordinator, "_write_all", partial)
        with pytest.raises(OSError, match="synthetic write failure"):
            coordinator._publish(value)
    assert target.read_bytes() == original
    assert coordinator._file_identity(target.lstat()) == coordinator._file_identity(before)
    assert list(root.iterdir()) == [target]
    return ["actual_partial_write_preserves_old_complete_projection"]


def _native_main(case: str) -> None:
    if sys.platform != "linux" or os.getuid() != 0 or os.geteuid() != 0:
        raise RuntimeError("actual Linux root required")
    operations: dict[str, Callable[[Path, pytest.MonkeyPatch], list[str]]] = {
        "publish-refresh": _native_publish,
        "custody": _native_custody,
        "mutation": _native_mutation,
        "partial-write": _native_partial,
    }
    if case not in _ROOT_CASES:
        raise RuntimeError("explicit root projection fixture case required")
    root = Path(tempfile.mkdtemp(prefix="brain-installation-fixture-", dir="/run"))
    root.chmod(0o755)
    passed = removed = False
    controls: list[str] = []
    try:
        with pytest.MonkeyPatch.context() as patch:
            controls = operations[case](root, patch)
        passed = True
    finally:
        try:
            shutil.rmtree(root)
            removed = True
        finally:
            print(  # noqa: T201 -- Explicit synthetic root-native result.
                json.dumps(
                    {
                        "status": "ROOT_INSTALLATION_PASS"
                        if passed and removed
                        else "ROOT_INSTALLATION_FAILED",
                        "case": case,
                        "controls": controls,
                        "fixture_removed": removed,
                        "readonly_shared_mount_proven": False,
                        "P0_proven": False,
                        "provider_executed": False,
                        "production_release_accepted": False,
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--root-native-installation":
        raise RuntimeError("explicit --root-native-installation <case> required")
    _native_main(sys.argv[2])
