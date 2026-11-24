# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""Original Root-release protocol with real local descriptors and declared privilege DATA.

These controls do not prove Root, uid1003, IMAGE hashes, an installed vendor tree,
activation or execution. Native ownership/IMAGE acceptance remains separate.
"""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from deploy.router import trader_release as release
from tests.unit.deploy.test_release_tool_cli import root as root  # noqa: PLC0414 -- Actual owned directory fixture.
from tests.unit.deploy.test_supervisor import runtime as runtime  # noqa: PLC0414 -- Actual Supervisor graph and owned resource cleanup.

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from typing import NoReturn

KEY = ("a" * 32, "cli-install", "claude_cli", "2.1.292")
FRAME: dict[str, object] = {
    "verb": "release.cli-install",
    "request_id": "a" * 32,
    "operation": "cli-install",
    "provider": "claude_cli",
    "version": "2.1.292",
}
REPORT: dict[str, object] = {
    "status": "CLI_TREE_INSTALLED",
    "provider": "claude_cli",
    "version": "2.1.292",
    "target_root": "/data/bin/claude_cli/2.1.292",
    "tar_sha256": "b" * 64,
    "installed_tree_format": "brain.cli.tree.v1",
    "installed_tree_sha256": "c" * 64,
    "installed_tree_measured": True,
    "activated": False,
    "executed": False,
}


def test_original_cli_and_poll_frames_have_closed_provider_version_identity() -> None:
    assert kernel._release_key(FRAME) == KEY
    assert kernel._release_key({**FRAME, "verb": "release.poll"}) == KEY
    for operation in ("observe", "selfcheck"):
        old: dict[str, object] = {
            "verb": "release." + operation,
            "request_id": "a" * 32,
            "operation": operation,
            "candidate": "1.0.0",
            "bundle_sha256": "b" * 64,
        }
        assert kernel._release_key(old) == ("a" * 32, operation, "1.0.0", "b" * 64)


@pytest.mark.parametrize(
    "change",
    [
        {"provider": "codex_cli"},
        {"provider": "../claude_cli"},
        {"provider": True},
        {"version": "../2.1.292"},
        {"version": "--shell"},
        {"version": "2.1.292;id"},
        {"version": 2},
        {"request_id": False},
        {"candidate": "/data/bin"},
        {"operation": "install"},
        {"verb": "release.observe"},
        {"deadline": 1000},
    ],
)
def test_cli_frame_refuses_open_shapes_before_any_child_effect(change: dict[str, object]) -> None:
    with pytest.raises(kernel.SupervisorError):
        kernel._release_key({**FRAME, **change})


def _run() -> kernel._ReleaseRun:
    run = kernel._ReleaseRun(KEY, 0, kernel._HelperGroup())
    run.eof = True
    run.pending.extend(json.dumps(REPORT).encode() + b"\n")
    return run


def test_cli_finish_requires_original_root_uid_and_complete_child_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    passed = kernel._release_finish(_run(), (0, 0, 0, 0), 0)
    assert passed["state"] == "PASS"
    assert passed["observation"] == REPORT
    assert passed["provider"] == "claude_cli"
    assert passed["version"] == "2.1.292"
    assert "candidate" not in passed
    assert "bundle_sha256" not in passed
    assert kernel._release_finish(_run(), (1001, 1001, 1001, 1001), 0)["state"] == "REFUSED"
    assert kernel._release_finish(_run(), (0, 0, 0, 0), 1)["state"] == "REFUSED"
    pending = _run()
    pending.eof = False
    assert kernel._release_finish(pending, (0, 0, 0, 0), 0)["state"] == "REFUSED"
    monkeypatch.setattr(os, "getresuid", lambda: (1000, 1000, 1000))
    assert kernel._release_finish(_run(), (0, 0, 0, 0), 0)["state"] == "REFUSED"


@pytest.mark.parametrize(
    "change",
    [
        {"provider": "codex_cli"},
        {"version": "2.1.293"},
        {"target_root": "/foreign/claude"},
        {"installed_tree_measured": 1},
        {"activated": True},
        {"executed": True},
        {"tar_sha256": "B" * 64},
        {"installed_tree_sha256": None},
        {"status": []},
        {"extra": True},
    ],
)
def test_cli_measured_result_requires_every_original_closed_fact(change: dict[str, object]) -> None:
    changed = {**REPORT, **change}
    assert kernel._release_cli_answer(KEY, changed, 0)["state"] == "REFUSED"
    with pytest.raises(release.ReleaseError, match="NATIVE_CLI_INSTALL_UNCONFIRMED"):
        release._native_cli_installation(changed, "claude_cli", "2.1.292")


def test_known_cli_refusal_and_unconfirmed_result_never_claim_installed() -> None:
    observation = {
        "provider": "claude_cli",
        "version": "2.1.292",
        "status": "CLI_INSTALL_REFUSED",
        "reason": "BUNDLE_NOT_APPROVED",
        "cleanup_debt": True,
    }
    refused = kernel._release_cli_answer(KEY, observation, 78)
    assert refused["state"] == "REFUSED"
    assert refused["reason"] == "BUNDLE_NOT_APPROVED"
    assert refused["observation"] == observation
    assert kernel._release_cli_answer(KEY, observation, 0)["observation"] is None
    assert (
        kernel._release_cli_answer(KEY, {**observation, "cleanup_debt": 1}, 78)["observation"]
        is None
    )


def test_actual_supervisor_dispatches_fixed_root_argv_and_preserves_birth_refusal(
    runtime: kernel.Supervisor,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    runtime.bind_release_channel()
    sentinel = OSError("declared fork refusal")
    calls: list[tuple[str, ...]] = []

    def fork(
        argv: tuple[str, ...], _cwd: Path, _environment: object, keypipe: object, **options: object
    ) -> NoReturn:
        calls.append(argv)
        assert keypipe is None
        assert options["track_pidfd"] is True
        raise sentinel

    monkeypatch.setattr(kernel, "_fork_exec", fork)
    with pytest.raises(OSError, match="declared fork refusal") as raised:
        runtime._release_request(FRAME, 19)
    assert raised.value is sentinel
    assert runtime._release_run is None
    assert calls == [
        (
            "/usr/local/bin/python3",
            "-I",
            "-B",
            "/usr/local/lib/trader-vps/supervisor_image.py",
            "--release-job",
            "cli-install",
            "claude_cli",
            "2.1.292",
            "a" * 32,
        )
    ]


def test_cli_exchange_polls_same_request_with_one_real_timer_and_one_close(
    root: release.Directory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(release, "RELEASES", root.path)
    monkeypatch.setattr(release, "DEPLOY_UID", os.geteuid())
    monkeypatch.setattr(release, "RELEASE_GROUP", os.getegid())
    port = release.NativeReleasePorts(root)
    frames: list[dict[str, object]] = []
    descriptors: list[int] = []
    armed: list[int] = []
    closed: list[int] = []
    arm: Callable[..., object] = os.timerfd_settime_ns
    close = os.close

    def record_arm(descriptor: int, **options: object) -> object:
        armed.append(descriptor)
        return arm(descriptor, **options)

    def frame(self: release.NativeReleasePorts, fields: dict[str, object], timer: int) -> bytes:
        assert self.root is root
        root.check()
        assert len(frames) < 2  # Explicit finite DATA exchange, not an unbounded functional wait.
        frames.append(dict(fields))
        descriptors.append(timer)
        pending = len(frames) == 1
        return json.dumps(
            {
                "format": "trader.native-release.v1",
                "request_id": fields["request_id"],
                "operation": "cli-install",
                "provider": "claude_cli",
                "version": "2.1.292",
                "state": "PENDING" if pending else "PASS",
                "reason": "OWNED_CHILD_PENDING" if pending else "CLI_TREE_INSTALLED",
                "observation": None if pending else dict(REPORT),
            }
        ).encode()

    def record_close(descriptor: int) -> None:
        closed.append(descriptor)
        close(descriptor)

    monkeypatch.setattr(os, "timerfd_settime_ns", record_arm)
    monkeypatch.setattr(release.NativeReleasePorts, "_frame", frame)
    monkeypatch.setattr(os, "close", record_close)
    result = port.cli_install("claude_cli", "2.1.292")
    assert result["state"] == "PASS"
    assert [fields["verb"] for fields in frames] == ["release.cli-install", "release.poll"]
    assert frames[0]["request_id"] == frames[1]["request_id"]
    assert descriptors == [armed[0], armed[0]]
    assert armed == [descriptors[0]]
    assert closed.count(descriptors[0]) == 1
    root.check()


def test_original_image_job_calls_approved_intake_installer_with_closed_identity(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[tuple[str, str]] = []
    source_pins: list[tuple[str, ...]] = []

    class ApprovedInstallerData:
        CliInstallError = ValueError
        REFUSALS = frozenset({"BUNDLE_NOT_APPROVED"})

        @staticmethod
        def install_from_intake(provider: str, version: str) -> dict[str, object]:
            calls.append((provider, version))
            return dict(REPORT)

    def identity(extra_files: tuple[str, ...] = ()) -> dict[str, object]:
        source_pins.append(extra_files)
        return {}

    def module(path: Path, name: str) -> object:
        assert str(path) == "/usr/local/lib/trader-vps/brain_cli_install.py"
        assert name == "_release_cli_installer"
        return ApprovedInstallerData

    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "_release_image_identity", identity)
    monkeypatch.setattr(image, "_image_module", module)
    assert (
        image._release_job(
            cast("image.Kernel", kernel), ("cli-install", "claude_cli", "2.1.292", "a" * 32)
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out) == REPORT
    assert calls == [("claude_cli", "2.1.292")]
    assert source_pins == [
        (
            "brain_cli_install.py",
            "brain_root_policy.py",
            "brain_spawn_helper.py",
            "brain_account_homes.py",
        )
    ]


@pytest.mark.parametrize("ssh_only", [False, True])
def test_brain_cli_channel_binds_the_existing_brain_role_graph(
    runtime: kernel.Supervisor,
    monkeypatch: pytest.MonkeyPatch,
    *,
    ssh_only: bool,
) -> None:
    """Role/admission DATA only; actual Root and IMAGE execution remain native duties."""
    from tests.unit.deploy.test_brain_helper_barrier import (  # noqa: PLC0415 -- Existing IMAGE declaration contract.
        _declared_brain_specs,
    )

    specs = _declared_brain_specs()
    if ssh_only:
        specs = specs[:1]
    monkeypatch.setattr(runtime, "services", {spec.name: kernel.Runtime(spec) for spec in specs})
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    # Causal old-source control: the VPS-only binder cannot bind either genuine brain graph.
    runtime.bind_release_channel(cli_only=True)
    sentinel = OSError("synthetic original fork boundary")
    calls: list[tuple[str, ...]] = []

    def fork(
        argv: tuple[str, ...], _cwd: Path, _environment: object, keypipe: object, **options: object
    ) -> NoReturn:
        calls.append(argv)
        assert keypipe is None
        assert options["track_pidfd"] is True
        raise sentinel

    monkeypatch.setattr(kernel, "_fork_exec", fork)
    with pytest.raises(OSError, match="synthetic original fork boundary") as caught:
        runtime._release_request(FRAME, 19)
    assert caught.value is sentinel
    assert calls == [
        (
            "/usr/local/bin/python3",
            "-I",
            "-B",
            "/usr/local/lib/trader-vps/supervisor_image.py",
            "--release-job",
            "cli-install",
            "claude_cli",
            "2.1.292",
            "a" * 32,
        )
    ]
    assert runtime._release_run is None


def test_brain_cli_binding_refuses_a_vps_graph_before_enabling_release(
    runtime: kernel.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    with pytest.raises(kernel.SupervisorError, match="release binding stage refused"):
        runtime.bind_release_channel(cli_only=True)
    assert runtime._release_enabled is False


@pytest.mark.parametrize("operation", ["observe", "selfcheck"])
def test_brain_cli_channel_never_grants_vps_release_operations(
    runtime: kernel.Supervisor, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    from tests.unit.deploy.test_brain_helper_barrier import (  # noqa: PLC0415 -- Existing IMAGE declaration contract.
        _declared_brain_specs,
    )

    monkeypatch.setattr(
        runtime, "services", {spec.name: kernel.Runtime(spec) for spec in _declared_brain_specs()}
    )
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    runtime.bind_release_channel(cli_only=True)

    def forbidden(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("foreign operation reached the original child owner")

    fields: dict[str, object] = {
        "verb": "release." + operation,
        "request_id": "b" * 32,
        "operation": operation,
        "candidate": "1.0.0",
        "bundle_sha256": "c" * 64,
    }
    monkeypatch.setattr(kernel, "_fork_exec", forbidden)
    # Mutant: omit CLI-only operation admission; this reaches forbidden() instead.
    with pytest.raises(kernel.SupervisorError, match="release channel unavailable"):
        runtime._release_request(fields, 19)
    assert runtime._release_run is None


def test_brain_cli_channel_reuses_its_existing_owned_request_and_poll(
    runtime: kernel.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.deploy.test_brain_helper_barrier import (  # noqa: PLC0415 -- Existing IMAGE declaration contract.
        _declared_brain_specs,
    )

    monkeypatch.setattr(
        runtime, "services", {spec.name: kernel.Runtime(spec) for spec in _declared_brain_specs()}
    )
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    runtime.bind_release_channel(cli_only=True)
    pending = _run()  # Existing metadata-only owner fixture, not a native-child witness.
    runtime._release_run = pending

    def forbidden(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("duplicate original child launch")

    monkeypatch.setattr(kernel, "_fork_exec", forbidden)
    try:
        first = runtime._release_request(FRAME, 19)
        assert first == runtime._release_request({**FRAME, "verb": "release.poll"}, 20)
        assert first["state"] == "PENDING"
        assert first["request_id"] == "a" * 32
        assert runtime._release_run is pending
        with pytest.raises(kernel.SupervisorError, match="release slot busy"):
            runtime._release_request({**FRAME, "request_id": "b" * 32}, 21)
    finally:
        runtime._release_run = None
