# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""IMAGE transport DATA contracts and lifecycle causals.

Ordinary composition ports are explicitly synthetic, never Root/slot approval.
The uncollected fixed native helper uses actual protected IMAGE/Role custody
only inside a separately reviewed anonymous Root test context.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image

EXPECTED = {
    "format": "trader.sbox-channel.policy.v1",
    "peer_mode": "uid",
    "peer_uid": 1010,
    "socket_path": "/run/trader-sbox/sbox.sock",
    "frame_deadline_ms": 1000,
    "max_frame_bytes": 65536,
    "core_connections": 6,
    "purposes": ["gate.read", "stream.attach"],
}


def test_channel_body_is_exact_canonical_transport_data_without_permission_fields() -> None:
    assert json.loads(image._CHANNEL_BYTES) == EXPECTED
    assert (
        json.dumps(EXPECTED, sort_keys=True, separators=(",", ":")).encode("ascii") + b"\n"
    ) == image._CHANNEL_BYTES
    assert len(EXPECTED) == 8
    assert set(EXPECTED).isdisjoint({"ready", "slot", "consent", "pid", "connect_timeout_ms"})
    assert Path("/run/trader-sbox-channel") == image._CHANNEL_DIRECTORY


def test_channel_limits_match_existing_normative_peer_table() -> None:
    source = Path(__file__).resolve().parents[3] / "src/trader_safebox/data/peers.toml"
    peers = tomllib.loads(source.read_text(encoding="utf-8"))
    # These are existing published transport bounds, not new defaults.
    socket = peers["sockets"]["sbox.sock"]
    assert peers["peer_uids"]["sbox"] == EXPECTED["peer_uid"]
    assert socket["path"] == EXPECTED["socket_path"]
    assert socket["frame_deadline_ms"] == EXPECTED["frame_deadline_ms"]
    assert socket["max_frame_bytes"] == EXPECTED["max_frame_bytes"]
    assert socket["peers"]["core"]["max_connections"] == EXPECTED["core_connections"]
    assert set(cast("list[str]", EXPECTED["purposes"])) <= set(socket["peers"]["core"]["verbs"])


def test_actual_nonroot_cannot_reach_publication_filesystem(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert os.geteuid() != 0  # Original ordinary Linux gate runs actual UID1000.

    def forbidden() -> None:
        pytest.fail("non-root must refuse before opening the Role or channel store")

    monkeypatch.setattr(image, "_role_transaction", forbidden)
    with pytest.raises(image.ImageError, match="IMAGE root required"):
        image._ImageChannelPolicy(cast("image.Kernel", kernel))


class CompositionData:
    """Actual run_services ordering, with explicit non-authoritative API ports."""

    def __init__(  # noqa: C901 -- Explicit isolated DATA failure schedules; no native authority.
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        core: bool = True,
        maintenance: bool = False,
        pid_failure: bool = False,
        policy_failure: str | None = None,
        lifetime_failure: str | None = None,
        close_failure: bool = False,
    ) -> None:
        self.events: list[str] = []
        self.keys_closed = False
        self.constructors: list[bool] = []
        outer = self

        class KeysData:
            def close(self) -> None:
                outer.events.append("keys.close")
                outer.keys_closed = True

        class DirectoryData:
            def retire_supervisor_pid(self) -> None:
                outer.events.append("pid.retire")

            def write(self, name: str, data: bytes) -> None:
                assert name == "supervisor.pid"
                assert json.loads(data)["start_ticks"] == 99
                outer.events.append("pid.write")
                if pid_failure:
                    raise OSError("DATA PID write refusal")

        class ChannelData:
            def __init__(self, _kernel: image.Kernel) -> None:
                outer.events.append("channel.acquire")
                if policy_failure == "acquire":
                    raise image.ImageError("DATA channel custody refusal")

            def publish(self) -> None:
                outer.events.append("channel.publish")
                if policy_failure == "publish":
                    raise image.ImageError("DATA channel publication refusal")

            def close(self) -> None:
                outer.events.append("channel.close")
                if close_failure:
                    raise image.ImageError("DATA channel retirement refusal")

        class SupervisorData:
            def refuse_pid_receipt(self) -> None:
                outer.events.append("pid.refused")

            def listen(self, group: int) -> None:
                assert group == image.SUPCTL_GID
                outer.events.append("listen")

            def serve(self) -> None:
                assert not outer.keys_closed
                outer.events.append("serve")
                if lifetime_failure == "serve":
                    raise image.ImageError("DATA serve refusal")

            def close(self) -> None:
                outer.events.append("supervisor.close")

        keys = KeysData()
        run = DirectoryData()

        def construct(*_args: object, **kwargs: object) -> SupervisorData:
            assert not outer.keys_closed
            chosen = cast("bool", kwargs["maintenance"])
            outer.constructors.append(chosen)
            outer.events.append("constructor.maintenance" if chosen else "constructor.normal")
            if lifetime_failure == "constructor":
                raise kernel.SupervisorError("DATA native constructor refusal")
            return SupervisorData()

        monkeypatch.setattr(image, "require_root", lambda: None)  # DATA, no native approval.
        monkeypatch.setattr(image, "_proc", lambda _pid: ("S", 0, 99))
        monkeypatch.setattr(image, "ensure_tls", lambda _kernel: "DATA_ONLY")
        monkeypatch.setattr(
            image,
            "_vps_directory_inputs",
            lambda *_args: (run, object(), object(), object(), maintenance),
        )
        monkeypatch.setattr(image, "_vps_supervisor", construct)
        monkeypatch.setattr(image, "_ImageChannelPolicy", ChannelData)
        self.kernel = cast(
            "image.Kernel",
            SimpleNamespace(
                ServiceSpec=kernel.ServiceSpec,
                SupervisorError=kernel.SupervisorError,
                take_root_key=lambda _fd: keys,
            ),
        )
        ssh = kernel.ServiceSpec("sshd", image._ssh_argv(strict_modes_no=False), Path("/"))
        specs = (
            (
                ssh,
                kernel.core_service(
                    Path("/public-DATA/release"), Path("/public-DATA/bootstrap.toml"), (1004,)
                ),
            )
            if core
            else (ssh,)
        )
        self.declarations = image.Services(specs, 0, 1 if core else None)

    def run(self, *, declared: bool = True) -> None:
        image.run_services(
            self.kernel, self.declarations if declared else None, strict_modes_no=False
        )


def test_data_normal_core_captures_policy_before_single_constructor_and_retires_after_serve(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = CompositionData(monkeypatch)
    data.run()
    assert data.constructors == [False]
    assert data.events.index("pid.write") < data.events.index("channel.acquire")
    assert data.events.index("channel.publish") < data.events.index("constructor.normal")
    assert data.events.index("serve") < data.events.index("channel.close")
    assert data.events.count("keys.close") == 1
    assert data.events[-1] == "channel.close"


@pytest.mark.parametrize("scenario", ["missing", "ssh-only", "maintenance", "pid-failed"])
def test_data_image_held_graphs_never_publish_transport_policy(
    monkeypatch: pytest.MonkeyPatch, scenario: str
) -> None:
    data = CompositionData(
        monkeypatch,
        core=scenario != "ssh-only",
        maintenance=scenario == "maintenance",
        pid_failure=scenario == "pid-failed",
    )
    data.run(declared=scenario != "missing")
    assert not any(event.startswith("channel.") for event in data.events)
    assert len(data.constructors) == 1
    if scenario in {"maintenance", "pid-failed"}:
        assert data.constructors == [True]
    if scenario == "pid-failed":
        assert data.events.count("pid.retire") == 2
        assert data.events.count("pid.refused") == 1


@pytest.mark.parametrize("failure", ["acquire", "publish"])
def test_data_policy_refusal_uses_one_maintenance_constructor_without_reusing_closed_keys(
    monkeypatch: pytest.MonkeyPatch, failure: str, capsys: pytest.CaptureFixture[str]
) -> None:
    data = CompositionData(monkeypatch, policy_failure=failure)
    data.run()
    assert data.constructors == [True]
    assert data.events.count("keys.close") == 1
    assert data.events.index("constructor.maintenance") < data.events.index("keys.close")
    assert "serve" in data.events
    assert ("channel.close" in data.events) is (failure == "publish")
    output = capsys.readouterr().out
    events = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
    assert {"event": "image", "state": "CHANNEL_POLICY_HELD", "error_type": "ImageError"} in events
    assert "DATA channel" not in output


def test_data_failed_native_constructor_still_retires_owned_publication(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = CompositionData(monkeypatch, lifetime_failure="constructor")
    with pytest.raises(kernel.SupervisorError, match="DATA native constructor refusal"):
        data.run()
    assert data.constructors == [False]
    assert "serve" not in data.events
    assert data.events[-1] == "channel.close"
    assert data.keys_closed is True


def test_data_serve_and_policy_retirement_failures_both_survive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = CompositionData(monkeypatch, lifetime_failure="serve", close_failure=True)
    with pytest.raises(BaseExceptionGroup) as caught:
        data.run()
    assert len(caught.value.exceptions) == 2
    assert [str(error) for error in caught.value.exceptions] == [
        "DATA serve refusal",
        "DATA channel retirement refusal",
    ]
    assert data.keys_closed is True
    assert data.events[-1] == "channel.close"


def test_data_close_attempts_all_owned_descriptors_once_and_keeps_uncertainty_sticky(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy = image._ImageChannelPolicy.__new__(image._ImageChannelPolicy)
    policy.closed, policy.cleanup_failed, policy.publication = False, False, None
    policy.fds = [10, 11, 12]
    closed: list[int] = []

    def close(fd: int) -> None:
        closed.append(fd)
        if fd == 11:
            raise OSError("DATA close uncertainty")

    monkeypatch.setattr(image, "os", SimpleNamespace(close=close))
    with pytest.raises(image.ImageError, match="retirement unconfirmed"):
        policy.close()
    assert closed == [12, 11, 10]
    assert policy.fds == []
    assert policy.cleanup_failed is True
    with pytest.raises(image.ImageError, match="remains unconfirmed"):
        policy.close()
    assert closed == [12, 11, 10]


def _root_image_channel_policy_native_case() -> dict[str, object]:
    """Fixed anonymous Root fixture only; no args, key, socket, slot or child API."""
    if sys.platform != "linux" or os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
        raise RuntimeError("CHANNEL_NATIVE_ROOT_CONTEXT_REQUIRED")
    if image._CHANNEL_DIRECTORY.exists() or Path("/run/trader-image-control").exists():
        raise RuntimeError("CHANNEL_NATIVE_FRESH_ANONYMOUS_CONTEXT_REQUIRED")
    role = None
    policy = None
    failure: BaseException | None = None
    result: dict[str, object] = {}
    try:
        image._prepare_role("vps")
        role = image._role_live("vps")
        native_kernel = image.load_kernel()  # Actual Root-owned, hash-pinned IMAGE module.
        policy = image._ImageChannelPolicy(native_kernel)
        policy.publish()
        path = image._CHANNEL_DIRECTORY / "policy.json"
        before = path.stat(follow_symlinks=False)
        assert (before.st_uid, before.st_gid, before.st_nlink, stat.S_IMODE(before.st_mode)) == (
            0,
            1001,
            1,
            0o440,
        )
        directory = image._CHANNEL_DIRECTORY.stat(follow_symlinks=False)
        assert (directory.st_uid, directory.st_gid, stat.S_IMODE(directory.st_mode)) == (
            0,
            1001,
            0o750,
        )
        lock = (image._CHANNEL_DIRECTORY / "policy.lock").stat(follow_symlinks=False)
        assert (lock.st_uid, lock.st_gid, lock.st_nlink, stat.S_IMODE(lock.st_mode)) == (
            0,
            0,
            1,
            0o600,
        )
        assert path.read_bytes() == image._CHANNEL_BYTES
        assert json.loads(path.read_bytes()) == EXPECTED
        with pytest.raises(BlockingIOError):
            image._ImageChannelPolicy(native_kernel)
        after = path.stat(follow_symlinks=False)
        assert (after.st_dev, after.st_ino) == (before.st_dev, before.st_ino)
        assert path.read_bytes() == image._CHANNEL_BYTES
        policy.close()
        assert not path.exists()
        result = {
            "format": "image-channel-policy.native-test.v1",
            "native_uid": list(os.getresuid()),
            "native_gid": list(os.getresgid()),
            "pid": os.getpid(),
            "native_role_observed": True,
            "policy_sha256": hashlib.sha256(image._CHANNEL_BYTES).hexdigest(),
            "owned_publication_retired": True,
            "core_reader_accepted": False,
            "factory_accepted": False,
            "slot_accepted": False,
            "phase_accepted": False,
        }
    except BaseException as error:  # noqa: BLE001 -- Preserve assertion/cancellation and still retire both owners.
        failure = error
    finally:
        errors = [] if failure is None else [failure]
        for owner in (policy, role):
            if owner is not None:
                try:
                    owner.close()
                except BaseException as error:  # noqa: BLE001 -- Every independent owner gets its own retirement attempt.
                    errors.append(error)
        if errors:
            raise BaseExceptionGroup("native channel fixture retirement failed", errors)
    return result
