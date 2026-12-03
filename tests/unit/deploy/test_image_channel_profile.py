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
    "format": "trader.sbox-channel.policy.v5",
    "peer_mode": "uid",
    "peer_uid": 1010,
    "socket_path": "/run/trader-sbox/sbox.sock",
    "frame_deadline_ms": 1000,
    "max_frame_bytes": 65536,
    "core_connections": 6,
    "purposes": [
        "gate.read",
        "stream.attach",
        "write.status",
        "charter.get",
        "guard.facts",
        "guard.leverage_bound",
        "ceilings.get",
        "mail.send",
    ],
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

    def __init__(  # noqa: C901, PLR0913 -- Explicit isolated DATA failure schedules; no native authority.
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        core: bool = True,
        maintenance: bool = False,
        pid_failure: bool = False,
        policy_failure: str | None = None,
        lifetime_failure: str | None = None,
        close_failure: bool = False,
        source_held: bool = False,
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
            def read(self, name: str, limit: int, *, mode: int) -> bytes | None:
                assert (name, limit, mode) == ("intent.json", 1024, 0o400)
                outer.events.append("source.read")
                return b"DATA interrupted transition" if source_held else None

            def close(self) -> None:
                outer.events.append("source.close")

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

            def publish_registry(self) -> None:
                # Explicit new prerequisite DATA. Registry semantics have their own
                # real parser/publication controls, not a native approval here.
                pass

            def close(self) -> None:
                outer.events.append("channel.close")
                if close_failure:
                    raise image.ImageError("DATA channel retirement refusal")

        class SupervisorData:
            def bind_sbox_source(
                self, directory: object, prepare: kernel.ServiceSpec | None
            ) -> None:
                assert directory is run
                outer.events.append("source.bind")
                if prepare is not None:
                    assert prepare.name == "core"
                    assert prepare.cwd == Path("/public-DATA/release")
                    assert prepare.argv[-3:] == ("vault", "backup", "--prepare-sbox-import")
                    assert prepare.supplementary_groups == (image.CORESOCK_GID,)
                    outer.events.append("source.prepare")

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
        # Explicit eligible DATA port; run_services still executes actual _source_inputs
        # and _bind_source. No native directory or Root approval is asserted.
        monkeypatch.setattr(image, "_source_directory", lambda _kernel: run)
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
    policy.registry = None  # New sibling is absent in this FD-only DATA case.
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


def _withdraw_data(
    monkeypatch: pytest.MonkeyPatch,
    *,
    observed: object,
    read_error: bool = False,
    fsync_error: bool = False,
    replacement_after_unlink: bool = False,
) -> tuple[image._ImageChannelPolicy, list[str]]:
    """Only the conditional-retirement algorithm: synthetic ports confer no Root proof."""
    policy = image._ImageChannelPolicy.__new__(image._ImageChannelPolicy)
    policy.publication = (1, 2, stat.S_IFREG | 0o440, 0, 1001, 1)
    policy.directory = 41
    events: list[str] = []

    def check() -> None:
        events.append("check.DATA_ONLY")

    def read() -> object:
        events.append("read")
        if read_error:
            raise PermissionError("DATA read uncertainty")
        return observed

    def unlink(name: str, *, dir_fd: int) -> None:
        assert name == "policy.json"
        assert dir_fd == 41
        events.append("unlink")

    def fsync(fd: int) -> None:
        assert fd == 41
        events.append("fsync")
        if fsync_error:
            raise OSError("DATA durability uncertainty")

    def after(name: str, *, dir_fd: int, follow_symlinks: bool) -> object:
        assert name == "policy.json"
        assert dir_fd == 41
        assert follow_symlinks is False
        events.append("poststat")
        if replacement_after_unlink:
            return object()
        raise FileNotFoundError("DATA confirmed name absence")

    monkeypatch.setattr(policy, "_check", check)
    monkeypatch.setattr(policy, "_read", read)
    monkeypatch.setattr(image, "os", SimpleNamespace(unlink=unlink, fsync=fsync, stat=after))
    return policy, events


@pytest.mark.parametrize("foreign", ["inode", "bytes"])
def test_data_withdrawal_preserves_foreign_or_newer_publication(
    monkeypatch: pytest.MonkeyPatch, foreign: str
) -> None:
    own = (1, 2, stat.S_IFREG | 0o440, 0, 1001, 1)
    observed = (image._CHANNEL_BYTES, (1, 3, stat.S_IFREG | 0o440, 0, 1001, 1))
    if foreign == "bytes":
        observed = (b"DATA foreign bytes", own)
    policy, events = _withdraw_data(monkeypatch, observed=observed)
    with pytest.raises(image.ImageError, match="foreign publication preserved"):
        policy._withdraw()
    assert events == ["check.DATA_ONLY", "read"]
    assert policy.publication == own


def test_data_withdrawal_never_treats_read_uncertainty_as_absence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy, events = _withdraw_data(monkeypatch, observed=None, read_error=True)
    with pytest.raises(PermissionError, match="DATA read uncertainty"):
        policy._withdraw()
    assert events == ["check.DATA_ONLY", "read"]
    assert policy.publication is not None


@pytest.mark.parametrize("already_absent", [False, True])
def test_data_withdrawal_confirms_owned_name_absence_and_directory_fsync(
    monkeypatch: pytest.MonkeyPatch, already_absent: bool
) -> None:
    own = (1, 2, stat.S_IFREG | 0o440, 0, 1001, 1)
    observed = None if already_absent else (image._CHANNEL_BYTES, own)
    policy, events = _withdraw_data(monkeypatch, observed=observed)
    policy._withdraw()
    assert events == ["check.DATA_ONLY", "read"] + ([] if already_absent else ["unlink"]) + [
        "fsync",
        "poststat",
    ]
    assert policy.publication is None


def test_data_postunlink_fsync_failure_retains_retirement_uncertainty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    own = (1, 2, stat.S_IFREG | 0o440, 0, 1001, 1)
    policy, events = _withdraw_data(
        monkeypatch, observed=(image._CHANNEL_BYTES, own), fsync_error=True
    )
    with pytest.raises(OSError, match="DATA durability uncertainty"):
        policy._withdraw()
    assert events == ["check.DATA_ONLY", "read", "unlink", "fsync"]
    assert policy.publication == own


def test_data_new_name_after_unlink_is_preserved_without_second_delete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    own = (1, 2, stat.S_IFREG | 0o440, 0, 1001, 1)
    policy, events = _withdraw_data(
        monkeypatch, observed=(image._CHANNEL_BYTES, own), replacement_after_unlink=True
    )
    with pytest.raises(image.ImageError, match="retirement unconfirmed"):
        policy._withdraw()
    assert events.count("unlink") == 1
    assert policy.publication == own


def test_data_temporary_fstat_failure_still_closes_its_actual_owned_fd_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy = image._ImageChannelPolicy.__new__(image._ImageChannelPolicy)
    policy.publication = None
    policy.directory = 41
    closed: list[int] = []

    def fail_metadata(_fd: int) -> None:
        raise OSError("DATA descriptor metadata unavailable")

    def absent(*_args: object, **_kwargs: object) -> None:
        raise FileNotFoundError("DATA temporary name absent")

    monkeypatch.setattr(policy, "_check", lambda: None)  # DATA only, no native admission.
    monkeypatch.setattr(policy, "_read", lambda: None)
    monkeypatch.setattr(
        image,
        "os",
        SimpleNamespace(
            open=lambda *_args, **_kwargs: 77,
            fstat=fail_metadata,
            close=closed.append,
            stat=absent,
            O_WRONLY=os.O_WRONLY,
            O_CREAT=os.O_CREAT,
            O_EXCL=os.O_EXCL,
            O_NOFOLLOW=os.O_NOFOLLOW,
            O_CLOEXEC=os.O_CLOEXEC,
        ),
    )
    with pytest.raises(OSError, match="DATA descriptor metadata unavailable"):
        policy.publish()
    assert closed == [77]
    assert policy.publication is None


def test_data_fresh_directory_link_count_change_is_not_parent_replacement(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Actual mkdir/nlink transition with explicit DATA owner projection, not Root proof."""
    policy = image._ImageChannelPolicy.__new__(image._ImageChannelPolicy)
    policy.closed, policy.cleanup_failed, policy.publication = False, False, None
    policy.registry = None  # This isolated directory DATA case owns no registry sibling.
    policy.fds, policy.directories = [], []
    policy.lock_identity = None
    policy.native = ("DATA_BOOT", 1, 2, 3, "DATA_NAMESPACE")
    policy.role = b"DATA_ROLE_NOT_AUTHORITY"
    policy.kernel = cast("image.Kernel", object())

    def root_owner_projection(info: os.stat_result) -> os.stat_result:
        fields = list(info)
        fields[4], fields[5] = 0, 0  # DATA only: native Root is not asserted.
        return os.stat_result(fields)

    ports = SimpleNamespace(
        open=os.open,
        close=os.close,
        fstat=lambda fd: root_owner_projection(os.fstat(fd)),
        stat=lambda name, **kwargs: root_owner_projection(os.stat(name, **kwargs)),  # noqa: PTH116 -- Preserve native dir_fd/follow_symlinks test port.
        O_RDONLY=os.O_RDONLY,
        O_DIRECTORY=os.O_DIRECTORY,
        O_NOFOLLOW=os.O_NOFOLLOW,
        O_CLOEXEC=os.O_CLOEXEC,
    )
    monkeypatch.setattr(image, "os", ports)
    monkeypatch.setattr(image, "_channel_native", lambda _kernel: (policy.native, policy.role))
    before = tmp_path.stat().st_nlink
    assert not (tmp_path / "fresh-child").exists()
    parent_fd = os.open(
        tmp_path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        policy._directory(tmp_path.name, parent_fd)
        (tmp_path / "fresh-child").mkdir()
        assert tmp_path.stat().st_nlink > before
        policy._check()
        assert policy.directories[0][3] == image._channel_directory_identity(
            root_owner_projection(tmp_path.stat())
        )
    finally:
        try:
            policy.close()
        finally:
            os.close(parent_fd)
    assert policy.fds == []


def test_directory_identity_keeps_type_mode_uid_gid_and_device_inode() -> None:
    first = os.stat_result((stat.S_IFDIR | 0o750, 1, 2, 2, 0, 1001, 0, 0, 0, 0))
    additional_child = os.stat_result((stat.S_IFDIR | 0o750, 1, 2, 3, 0, 1001, 0, 0, 0, 0))
    assert image._channel_directory_identity(first) == image._channel_directory_identity(
        additional_child
    )
    assert image._role_stat(first) != image._role_stat(additional_child)
    for index in (0, 1, 2, 4, 5):
        fields = list(first)
        fields[index] += 1
        assert image._channel_directory_identity(os.stat_result(fields)) != (
            image._channel_directory_identity(first)
        )


def test_data_source_intent_holds_metadata_before_admission_and_keeps_real_binding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = CompositionData(monkeypatch, source_held=True)
    data.run()
    assert data.constructors == [True]
    assert not any(event.startswith("channel.") for event in data.events)
    assert data.events.index("source.read") < data.events.index("constructor.maintenance")
    assert data.events.index("source.bind") < data.events.index("serve")
    assert "source.prepare" not in data.events
    assert data.events.count("source.close") == 1
    assert data.events.count("keys.close") == 1


def test_data_normal_source_and_metadata_share_one_constructor_and_independent_retirement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = CompositionData(monkeypatch)
    data.run()
    assert data.constructors == [False]
    assert data.events.index("source.read") < data.events.index("channel.acquire")
    assert data.events.index("source.prepare") < data.events.index("serve")
    assert data.events.index("supervisor.close") < data.events.index("source.close")
    assert data.events.index("source.close") < data.events.index("channel.close")
    assert data.events.count("source.close") == 1
    assert data.events.count("keys.close") == 1


@pytest.mark.parametrize("session_liveness", [False, True])
def test_mail_publication_keeps_the_original_native_session_choice(session_liveness: bool) -> None:
    # An IMAGE transport record names a closed purpose, never consent or SMTP delivery.
    current = image._channel_bytes(
        write_status=True, extended=True, session_liveness=session_liveness, mail=True
    )
    body = dict(EXPECTED)
    body["purposes"] = [
        "gate.read",
        "stream.attach",
        "write.status",
        "charter.get",
        "guard.facts",
        "guard.leverage_bound",
        "ceilings.get",
        *(["stream.session"] if session_liveness else []),
        "mail.send",
    ]
    assert (
        current == json.dumps(body, sort_keys=True, separators=(",", ":")).encode("ascii") + b"\n"
    )
    assert json.loads(image._CHANNEL_BYTES)["purposes"] == EXPECTED["purposes"]
    assert "stream.session" not in json.loads(image._CHANNEL_BYTES)["purposes"]


@pytest.mark.parametrize(
    ("write_status", "extended", "session_liveness", "version", "purposes"),
    [
        (False, False, False, 1, ["gate.read", "stream.attach"]),
        (True, False, False, 2, ["gate.read", "stream.attach", "write.status"]),
        (
            True,
            True,
            False,
            3,
            [
                "gate.read",
                "stream.attach",
                "write.status",
                "charter.get",
                "guard.facts",
                "guard.leverage_bound",
                "ceilings.get",
            ],
        ),
        (
            True,
            True,
            True,
            4,
            [
                "gate.read",
                "stream.attach",
                "write.status",
                "charter.get",
                "guard.facts",
                "guard.leverage_bound",
                "ceilings.get",
                "stream.session",
            ],
        ),
    ],
)
def test_mail_extension_preserves_each_original_policy_byte_family(
    *, write_status: bool, extended: bool, session_liveness: bool, version: int, purposes: list[str]
) -> None:
    expected = {
        "format": f"trader.sbox-channel.policy.v{version}",
        "peer_mode": "uid",
        "peer_uid": 1010,
        "socket_path": "/run/trader-sbox/sbox.sock",
        "frame_deadline_ms": 1000,
        "max_frame_bytes": 65_536,
        "core_connections": 6,
        "purposes": purposes,
    }
    assert (
        image._channel_bytes(
            write_status=write_status, extended=extended, session_liveness=session_liveness
        )
        == json.dumps(expected, sort_keys=True, separators=(",", ":")).encode("ascii") + b"\n"
    )


def test_mail_requires_the_existing_extended_purpose_publication() -> None:
    with pytest.raises(ValueError, match="mail requires extended policy"):
        image._channel_bytes(write_status=True, mail=True)
