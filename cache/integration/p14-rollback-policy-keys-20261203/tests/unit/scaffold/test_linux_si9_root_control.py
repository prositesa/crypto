"""Closed-control DATA grammar oracles, not a native Root/Role acceptance receipt."""

import ast
import copy
import errno
import hashlib
import json
import os
import select
import signal
import stat
from contextlib import suppress
from pathlib import Path
from typing import Any

import pytest
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control


def _report() -> dict[str, Any]:
    """Synthetic report for the judge only; it never grants an execution capability."""
    pins = {
        name: hashlib.sha256((gate.ROOT / "scripts" / name).read_bytes()).hexdigest()
        for name in ("linux_si9_root_control.py", "linux_gate.py")
    }
    return {
        "machine": "aarch64",
        "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
        "root_control_source": pins,
        "root_control": {
            "format": control.FORMAT,
            "case": control.CASE,
            "source": dict(pins),
            "root_uid": [0, 0, 0],
            "python_version": "3.14.8",
            "child_pid": 1234,
            "child": {
                "pid": 1234,
                "uid": [1010] * 3,
                "gid": [1010] * 3,
                "groups": [],
                "caps": dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0),
                "nnp": 1,
                "fd3_fifo": True,
                "fd3_uid": 1010,
                "fd3_gid": 1010,
                "fd3_mode": 0o600,
                "fd3_nlink": 1,
                "kat_in_environment": False,
                "kat_in_argv": False,
                "vault_key_environment_present": False,
                "kat_sha256": hashlib.sha256(control.KAT).hexdigest(),
            },
            "wait_status": 0,
            "reaped": True,
            "fifo_writer_closed": True,
        },
    }


def test_closed_native_judge_has_no_pytest_count_or_skip_waiver() -> None:
    value = _report()
    job = gate.RouterJob("pytest", "A", root_control="si9-fd3")
    assert gate.router_findings(job, value) == []
    assert "outcomes" not in value
    value["machine"] = "x86_64"
    assert gate.router_findings(job, value)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("format", "linux-gate.root-control.si9-fd3.v2"),
        ("case", "arbitrary-exec"),
        ("root_uid", [1000] * 3),
        ("wait_status", 256),
        ("wait_status", False),
        ("reaped", False),
        ("fifo_writer_closed", False),
        ("child_pid", True),
        ("child_pid", 0),
        ("source", {"linux_gate.py": "b" * 64}),
    ],
)
def test_native_report_refuses_changed_outer_fact(field: str, bad: object) -> None:
    value = _report()
    value["root_control"][field] = bad
    assert gate.root_control_findings(value)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("pid", 1235),
        ("uid", [0] * 3),
        ("gid", [1000] * 3),
        ("groups", [1010]),
        ("nnp", True),
        ("nnp", 0),
        ("fd3_fifo", False),
        ("kat_sha256", "0" * 64),
        ("caps", dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 1)),
    ],
)
def test_native_report_refuses_changed_child_fact(field: str, bad: object) -> None:
    value = _report()
    value["root_control"]["child"][field] = bad
    assert gate.root_control_findings(value)


@pytest.mark.parametrize("step", ["snapshot", "root-control", "snapshot-after"])
def test_each_source_and_native_step_must_exist_and_succeed(step: str) -> None:
    value = _report()
    value["steps"][step]["exit"] = 1
    assert gate.root_control_findings(value)
    value["steps"].pop(step)
    assert gate.root_control_findings(value)


def test_source_and_extra_report_fields_are_not_ignored() -> None:
    value = _report()
    value["root_control"]["source"]["linux_gate.py"] = "c" * 64
    assert gate.root_control_findings(value)
    value = _report()
    value["root_control"]["approved"] = True
    assert gate.root_control_findings(value)
    value = _report()
    value["steps"]["pytest-A"] = {"exit": 0, "outcomes": {"passed": 1}}
    assert gate.root_control_findings(value)


def test_fixed_native_entry_refuses_foreign_uid_before_fork(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("scripts.linux_si9_root_control.os.getresuid", lambda: (1000, 1000, 1000))
    with pytest.raises(control.ControlError, match="SI9_ROOT_CONTROL_REFUSED"):
        control.run()


def test_fixed_native_entry_has_no_command_path_or_fd_grammar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "scripts.linux_si9_root_control.sys.argv", ["control", "si9-fd3", "/data/arbitrary"]
    )
    with pytest.raises(control.ControlError, match="SI9_ROOT_CONTROL_REFUSED"):
        control.main()


def test_protected_entry_rejects_symlink_without_reading_target(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.write_bytes(b"public fixture")
    alias = tmp_path / "alias"
    alias.symlink_to(target)
    before = target.read_bytes()
    with pytest.raises(OSError, match="Too many levels of symbolic links"):
        control.protected_hash(alias)
    assert target.read_bytes() == before


def test_judge_does_not_mutate_its_source_report() -> None:
    value = _report()
    original = copy.deepcopy(value)
    assert gate.root_control_findings(value) == []
    assert value == original


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("fd3_uid", 0),
        ("fd3_gid", 0),
        ("fd3_mode", 0o640),
        ("fd3_nlink", 2),
        ("kat_in_environment", True),
        ("kat_in_argv", True),
        ("vault_key_environment_present", True),
    ],
)
def test_native_custody_and_no_secret_channels_are_required(field: str, bad: object) -> None:
    value = _report()
    value["root_control"]["child"][field] = bad
    assert gate.root_control_findings(value)


def test_native_system_interpreter_version_cannot_be_inferred_from_venv() -> None:
    value = _report()
    value["root_control"]["python_version"] = "3.14.6"
    assert gate.root_control_findings(value)


def test_close_failure_still_retires_other_real_fds_and_reaps_owned_child(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real same-UID OS resources plus a declared close-error DATA seam; not Root proof."""
    fds = (*os.pipe(), *os.pipe())
    pid = os.fork()
    if pid == 0:
        try:
            os.kill(os.getpid(), signal.SIGSTOP)
        finally:
            os._exit(7)
    real_close = os.close
    try:
        stopped, status = os.waitpid(pid, os.WUNTRACED)
        assert stopped == pid
        assert os.WIFSTOPPED(status)
        calls: list[int] = []

        def close(fd: int) -> None:
            calls.append(fd)
            if fd == fds[0]:
                raise OSError(errno.EIO, "injected close failure")
            real_close(fd)

        monkeypatch.setattr("scripts.linux_si9_root_control.os.close", close)
        with pytest.raises(control.ControlError, match="SI9_ROOT_RETIREMENT_UNCONFIRMED") as held:
            control._retire(fds, pid, reaped=False)
        assert isinstance(held.value.__cause__, OSError)
        assert calls[: len(fds)] == list(fds)
        assert len(calls) == len(fds) + 2  # Owned pidfd and containment timer retire too.
        for fd in fds[1:]:
            with pytest.raises(OSError, match="Bad file descriptor") as closed:
                os.fstat(fd)
            assert closed.value.errno == errno.EBADF
        with pytest.raises(ChildProcessError):
            os.waitpid(pid, os.WNOHANG)
    finally:
        monkeypatch.setattr("scripts.linux_si9_root_control.os.close", real_close)
        for fd in fds:
            with suppress(OSError):
                real_close(fd)
        try:
            found, _ = os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            pass
        else:
            if found == 0:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)


@pytest.mark.parametrize("simultaneous", [False, True])
def test_kernel_expiration_wins_even_with_ready_payload(simultaneous: bool) -> None:
    """Actual Linux timer descriptor; same-UID mechanics, no Root authority."""
    timer = control._timer(1)
    read_fd, write_fd = os.pipe()
    try:
        if simultaneous:
            assert os.write(write_fd, b"public") == 6
        assert select.select([timer], [], [], 2)[0] == [timer]
        with pytest.raises(control.ControlError):
            control._ready(read_fd, timer)
        # Expiration was not consumed or renewed by the rejected wait.
        assert select.select([timer], [], [], 0)[0] == [timer]
    finally:
        control._retire((read_fd, write_fd, timer), 0, reaped=True)


def test_one_kernel_deadline_spans_report_then_real_child_reap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arms: list[tuple[int, int, int]] = []
    real_arm = os.timerfd_settime_ns

    def arm(fd: int, *, initial: int, interval: int) -> tuple[int, int]:
        arms.append((fd, initial, interval))
        return real_arm(fd, initial=initial, interval=interval)

    monkeypatch.setattr("scripts.linux_si9_root_control.os.timerfd_settime_ns", arm)
    timer = control._timer(2)
    read_fd, write_fd = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(timer)
        os.close(read_fd)
        os.write(write_fd, b"public")
        os.close(write_fd)
        os._exit(0)
    reaped = False
    try:
        control._ready(read_fd, timer)
        assert os.read(read_fd, 6) == b"public"
        assert control._wait(pid, timer) == 0
        reaped = True
        assert arms == [(timer, 2_000_000_000, 0)]
        with pytest.raises(ChildProcessError):
            os.waitpid(pid, os.WNOHANG)
    finally:
        control._retire((timer, read_fd, write_fd), pid, reaped=reaped)


def test_failed_timer_arm_closes_real_descriptor(monkeypatch: pytest.MonkeyPatch) -> None:
    real_create = os.timerfd_create
    made: list[int] = []
    failure = OSError(errno.EIO, "declared timer-arm DATA fault")

    def create(clockid: int, *, flags: int = 0) -> int:
        fd = real_create(clockid, flags=flags)
        made.append(fd)
        return fd

    def arm(fd: int, *, initial: int, interval: int) -> None:
        assert fd == made[0]
        assert initial == 10_000_000_000
        assert interval == 0
        raise failure

    monkeypatch.setattr("scripts.linux_si9_root_control.os.timerfd_create", create)
    monkeypatch.setattr("scripts.linux_si9_root_control.os.timerfd_settime_ns", arm)
    with pytest.raises(OSError, match="declared timer-arm DATA fault") as observed:
        control._timer(10)
    assert observed.value is failure
    assert len(made) == 1
    with pytest.raises(OSError, match="Bad file descriptor") as closed:
        os.fstat(made[0])
    assert closed.value.errno == errno.EBADF


def test_expired_operation_still_stops_and_reaps_owned_child() -> None:
    """Actual expired timer and stopped direct child; independent of Root credentials."""
    timer = control._timer(1)
    pid = os.fork()
    if pid == 0:
        os.close(timer)
        os.kill(os.getpid(), signal.SIGSTOP)
        os._exit(7)
    try:
        stopped, status = os.waitpid(pid, os.WUNTRACED)
        assert stopped == pid
        assert os.WIFSTOPPED(status)
        assert select.select([timer], [], [], 2)[0] == [timer]
        with pytest.raises(control.ControlError):
            control._wait(pid, timer)
    finally:
        control._retire((timer,), pid, reaped=False)
    with pytest.raises(ChildProcessError):
        os.waitpid(pid, os.WNOHANG)


def test_timer_failure_still_attempts_owned_reap(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fault seam checks cleanup orchestration, not native timer availability."""
    calls: list[tuple[int, int]] = []
    failure = OSError(errno.EMFILE, "declared timer allocation failure")

    def timer(seconds: int) -> int:
        assert seconds == 2
        raise failure

    def wait(pid: int, options: int) -> tuple[int, int]:
        calls.append((pid, options))
        return 0, 0

    monkeypatch.setattr(control, "_timer", timer)
    monkeypatch.setattr("scripts.linux_si9_root_control.os.waitpid", wait)
    with pytest.raises(OSError, match="declared timer allocation failure") as observed:
        control._contain(1234)
    assert observed.value is failure
    assert calls == [(1234, os.WNOHANG)]


def test_allocation_refusal_precedes_any_fork(monkeypatch: pytest.MonkeyPatch) -> None:
    """Declared entry guards DATA: no Root, release, or version acceptance proof."""
    calls: list[str] = []
    failure = OSError(errno.EMFILE, "declared pre-fork allocation failure")

    def timer(seconds: int) -> int:
        calls.append("timer")
        assert seconds == 10
        raise failure

    def fork() -> int:
        calls.append("fork")
        raise AssertionError("must refuse before fork")

    monkeypatch.setattr("scripts.linux_si9_root_control.sys.platform", "linux")
    monkeypatch.setattr("scripts.linux_si9_root_control.sys.version_info", (3, 14, 8))
    monkeypatch.setattr("scripts.linux_si9_root_control.os.getresuid", lambda: (0, 0, 0))
    monkeypatch.setattr(control, "protected_hash", lambda _path: "DATA-only")
    monkeypatch.setattr(control, "_timer", timer)
    monkeypatch.setattr("scripts.linux_si9_root_control.os.fork", fork)
    with pytest.raises(OSError, match="declared pre-fork allocation failure") as observed:
        control.run()
    assert observed.value is failure
    assert calls == ["timer"]


def _role_manifest() -> dict[str, Any]:
    """DATA codec fixture only: these hashes confer no Root/source/runtime authority."""
    sources = dict.fromkeys(control.ROLE_REQUIRED_SOURCE, "a" * 64)
    encoded = json.dumps(sources, sort_keys=True, separators=(",", ":")).encode("ascii")
    return {
        "format": control.ROLE_PAYLOAD_FORMAT,
        "head": "b" * 40,
        "source_archive_sha256": "c" * 64,
        "source_files": sources,
        "source_sha256": hashlib.sha256(encoded).hexdigest(),
        "artifacts": {name: {"sha256": "d" * 64, "size": 1} for name in control.ROLE_PAYLOAD_NAMES},
    }


def _role_bytes(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def test_role_payload_codec_is_canonical_data_without_approval() -> None:
    value = _role_manifest()
    assert control.role_payload_document(_role_bytes(value)) == value
    assert "approved" not in value
    assert "root_uid" not in value
    assert len(value["artifacts"]) == 7


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("format", "other"),
        ("head", True),
        ("head", "b" * 39),
        ("source_archive_sha256", "C" * 64),
        ("source_files", []),
        ("source_sha256", "e" * 64),
        ("artifacts", {}),
    ],
)
def test_role_payload_refuses_wrong_identity_or_shape(field: str, bad: object) -> None:
    value = _role_manifest()
    value[field] = bad
    with pytest.raises(control.ControlError):
        control.role_payload_document(_role_bytes(value))


@pytest.mark.parametrize("bad", [True, False, 0, -1, 32 * 1024 * 1024 + 1, "1"])
def test_role_payload_artifact_size_is_bounded_native_integer(bad: object) -> None:
    value = _role_manifest()
    value["artifacts"]["source.json"]["size"] = bad
    with pytest.raises(control.ControlError):
        control.role_payload_document(_role_bytes(value))


@pytest.mark.parametrize(
    "name",
    [
        "/outside",
        "../outside",
        "a/../outside",
        "a\\outside",
        ".env",
        "src/.env.private",
        "a/",
        "a//b",
        "bad\nname",
    ],
)
def test_role_payload_never_admits_foreign_or_secret_source_path(name: str) -> None:
    value = _role_manifest()
    value["source_files"][name] = "a" * 64
    encoded = json.dumps(value["source_files"], sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    value["source_sha256"] = hashlib.sha256(encoded).hexdigest()
    with pytest.raises(control.ControlError):
        control.role_payload_document(_role_bytes(value))


def test_role_payload_does_not_accept_missing_required_source_or_extra_artifact() -> None:
    value = _role_manifest()
    del value["source_files"]["scripts/linux_gate.py"]
    encoded = json.dumps(value["source_files"], sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    value["source_sha256"] = hashlib.sha256(encoded).hexdigest()
    with pytest.raises(control.ControlError):
        control.role_payload_document(_role_bytes(value))
    value = _role_manifest()
    value["artifacts"]["arbitrary-command.py"] = {"sha256": "a" * 64, "size": 1}
    with pytest.raises(control.ControlError):
        control.role_payload_document(_role_bytes(value))


def test_role_payload_refuses_duplicates_whitespace_and_authority_flags() -> None:
    raw = _role_bytes(_role_manifest())
    duplicate = raw[:-1] + b',"head":"' + b"b" * 40 + b'"}'
    for broken in (duplicate, raw + b"\n", b"\xff", b"[]"):
        with pytest.raises(control.ControlError):
            control.role_payload_document(broken)
    value = _role_manifest()
    value["approved"] = True
    with pytest.raises(control.ControlError):
        control.role_payload_document(_role_bytes(value))


def test_role_file_capture_refuses_actual_symlink_without_following(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.write_bytes(b"public DATA")
    alias = tmp_path / "alias"
    alias.symlink_to(target)
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with pytest.raises(OSError, match="Too many levels of symbolic links"):
            control._role_file_bytes(parent, "alias", 100)
        assert target.read_bytes() == b"public DATA"
    finally:
        os.close(parent)


def test_owned_prefix_existing_foreign_directory_is_never_adopted(tmp_path: Path) -> None:
    """Actual same-UID filesystem DATA; never Root authority or a global path."""
    foreign = tmp_path / "prefix"
    foreign.mkdir()
    (foreign / "foreign").write_bytes(b"held")
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    owned = control._OwnedPrefix(parent, "prefix")
    try:
        with pytest.raises(FileExistsError):
            owned.create()
        assert owned.created is False
        assert (foreign / "foreign").read_bytes() == b"held"
    finally:
        owned.close()
        os.close(parent)


def test_owned_prefix_retires_its_sealed_actual_tree_without_following_links(
    tmp_path: Path,
) -> None:
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    owned = control._OwnedPrefix(parent, "prefix")
    try:
        owned.create()
        root = tmp_path / "prefix"
        (root / "nested").mkdir()
        (root / "nested/data").write_bytes(b"public DATA")
        outside = tmp_path / "outside"
        outside.write_bytes(b"outside held")
        (root / "alias").symlink_to(outside)
        owned.seal()
        owned.remove()
        assert not root.exists()
        assert outside.read_bytes() == b"outside held"
        assert owned.created is False
    finally:
        owned.close()
        os.close(parent)


@pytest.mark.parametrize("change", ["extra", "bytes", "replace", "root-mode", "hardlink"])
def test_owned_prefix_foreign_or_changed_census_is_not_deleted(tmp_path: Path, change: str) -> None:
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    owned = control._OwnedPrefix(parent, "prefix")
    root = tmp_path / "prefix"
    try:
        owned.create()
        (root / "data").write_bytes(b"public DATA")
        owned.seal()
        if change == "extra":
            (root / "foreign").write_bytes(b"foreign held")
        elif change == "bytes":
            (root / "data").write_bytes(b"changed held")
        elif change == "replace":
            root.rename(tmp_path / "old-prefix")
            root.mkdir()
            (root / "foreign").write_bytes(b"foreign held")
        elif change == "root-mode":
            root.chmod(0o755)
        else:
            os.link(root / "data", tmp_path / "foreign-link")
        with pytest.raises(control.ControlError):
            owned.remove()
        assert root.is_dir()
        assert (tmp_path / "old-prefix/data" if change == "replace" else root / "data").exists()
        if change in {"extra", "replace"}:
            assert (root / "foreign").read_bytes() == b"foreign held"
    finally:
        owned.close()
        os.close(parent)


def test_owned_prefix_close_failure_still_attempts_every_owned_fd(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    owned = control._OwnedPrefix(parent, "prefix")
    owned.create()
    fds = (owned.fd, owned.parent_fd)
    real_close = os.close
    calls: list[int] = []

    def close(fd: int) -> None:
        calls.append(fd)
        if fd == fds[0]:
            raise OSError(errno.EIO, "declared DATA close error")
        real_close(fd)

    monkeypatch.setattr("scripts.linux_si9_root_control.os.close", close)
    try:
        with pytest.raises(
            control.ControlError, match="SBOX_ROLE_PREFIX_FD_RETIREMENT_UNCONFIRMED"
        ):
            owned.close()
        assert calls == list(fds)
        assert owned.fd == owned.parent_fd == -1
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(fds[1])
        assert (tmp_path / "prefix").is_dir()
    finally:
        monkeypatch.setattr("scripts.linux_si9_root_control.os.close", real_close)
        for fd in (fds[0], parent):
            with suppress(OSError):
                real_close(fd)


def test_installed_role_subreaper_retires_actual_escaped_descendant_session() -> None:  # noqa: PLR0915 - one three-generation causal ownership witness with independent cleanup
    """Native same-UID descendant ownership, not a Root/Role/factory approval."""
    timer = control._timer(2)
    sandbox = os.fork()
    if sandbox == 0:
        code = 1
        owner = None
        cleanup = -1
        try:
            os.close(timer)
            owner = control._RoleChildren()
            cleanup = control._timer(2)
            reader, writer = os.pipe2(os.O_CLOEXEC)
            leader = os.fork()
            if leader == 0:
                os.close(reader)
                descendant = os.fork()
                if descendant == 0:
                    os.setsid()
                    os.write(writer, b"ready")
                    os._exit(9)
                os._exit(0)
            os.close(writer)
            assert os.read(reader, 5) == b"ready"
            os.close(reader)
            found, status = os.waitpid(leader, 0)
            assert found == leader
            assert status == 0
            assert len(owner.children()) == 1
            owner.retire(cleanup)
            assert not owner.enabled
            assert owner.children() == set()
            with pytest.raises(ChildProcessError):
                os.waitpid(-1, os.WNOHANG)
            code = 0
        finally:
            try:
                if owner is not None and owner.enabled:
                    owner.retire(cleanup)
            finally:
                try:
                    if cleanup >= 0:
                        os.close(cleanup)
                except OSError:
                    code = 1
                finally:
                    os._exit(code)
    reaped = False
    try:
        assert control._wait(sandbox, timer) == 0
        reaped = True
    finally:
        control._retire((timer,), sandbox, reaped=reaped)


def test_installed_role_subreaper_refuses_an_existing_unowned_child() -> None:
    """Do not adopt unrelated existing children into the new control's ownership."""
    timer = control._timer(2)
    sandbox = os.fork()
    if sandbox == 0:
        child = 0
        code = 1
        try:
            os.close(timer)
            child = os.fork()
            if child == 0:
                os.kill(os.getpid(), signal.SIGSTOP)
                os._exit(7)
            stopped, status = os.waitpid(child, os.WUNTRACED)
            assert stopped == child
            assert os.WIFSTOPPED(status)
            with pytest.raises(control.ControlError):
                control._RoleChildren()
            os.kill(child, signal.SIGKILL)
            expected = child
            found, status = os.waitpid(child, 0)
            child = 0
            assert found == expected
            assert os.WIFSIGNALED(status)
            code = 0
        finally:
            try:
                if child > 0:
                    control._retire((), child, reaped=False)
            finally:
                os._exit(code)
    reaped = False
    try:
        assert control._wait(sandbox, timer) == 0
        reaped = True
    finally:
        control._retire((timer,), sandbox, reaped=reaped)


def test_role_native_proc_record_matches_actual_self_parent_and_birth() -> None:
    """Ordinary Linux metadata evidence, not Root or installed-role acceptance."""
    root = os.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        parent, birth = control._RoleChildren._record(root, os.getpid())
        assert parent == os.getppid()
        assert birth > 0
        assert control._RoleChildren._record(root, os.getpid()) == (parent, birth)
    finally:
        os.close(root)


@pytest.mark.parametrize("damage", ["pid", "parent", "birth", "truncated", "newline"])
def test_role_proc_record_refuses_malformed_data(tmp_path: Path, damage: str) -> None:
    """Parser DATA only; this directory is never admitted as native procfs."""
    process = tmp_path / "123"
    process.mkdir()
    fields = ["S", "1", "123", "123", *(["0"] * 15), "42"]
    assert len(fields) == 20
    prefix = "123"
    ending = "\n"
    if damage == "pid":
        prefix = "124"
    elif damage == "parent":
        fields[1] = "-1"
    elif damage == "birth":
        fields[19] = "0"
    elif damage == "truncated":
        fields = fields[:2]
    else:
        ending = ""
    (process / "stat").write_bytes(
        f"{prefix} (DATA ) name) {' '.join(fields)}{ending}".encode("ascii")
    )
    root = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with pytest.raises(control.ControlError):
            control._RoleChildren._record(root, 123)
    finally:
        os.close(root)


def test_role_disappeared_census_entry_cannot_ignore_actual_live_foreign_process() -> None:
    """ECHILD alone cannot turn a missing record into an empty process view."""
    with pytest.raises(control.ControlError, match="SBOX_ROLE_PROCESS_CENSUS_CHANGED"):
        control._RoleChildren._gone_unowned(os.getpid())


def test_metadata_payload_requires_its_distinct_closed_format_and_eighth_artifact() -> None:
    """Codec DATA only; no Root/native installation authority is synthesized."""
    original = _role_manifest()
    assert control.role_payload_document(_role_bytes(original)) == original
    with pytest.raises(control.ControlError):
        control.role_payload_document(_role_bytes(original), metadata=True)
    body = _role_manifest()
    body["format"] = control.METADATA_PAYLOAD_FORMAT
    body["artifacts"][control.METADATA_ARTIFACT] = {"sha256": "e" * 64, "size": 10}
    assert control.role_payload_document(_role_bytes(body), metadata=True) == body
    with pytest.raises(control.ControlError):
        control.role_payload_document(_role_bytes(body))
    body["artifacts"]["caller-choice.json"] = {"sha256": "f" * 64, "size": 10}
    with pytest.raises(control.ControlError):
        control.role_payload_document(_role_bytes(body), metadata=True)


@pytest.mark.parametrize(("field", "bad"), [("size", True), ("sha256", "X" * 64), ("size", 0)])
def test_metadata_payload_rejects_noncanonical_eighth_artifact(field: str, bad: object) -> None:
    body = _role_manifest()
    body["format"] = control.METADATA_PAYLOAD_FORMAT
    body["artifacts"][control.METADATA_ARTIFACT] = {"sha256": "e" * 64, "size": 10}
    body["artifacts"][control.METADATA_ARTIFACT][field] = bad
    with pytest.raises(control.ControlError):
        control.role_payload_document(_role_bytes(body), metadata=True)


def test_metadata_cleanup_does_not_adopt_an_unknown_lock_or_foreign_sibling(tmp_path: Path) -> None:
    """Real local files, no declared/native Root UID acceptance."""
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    prefix = control._OwnedPrefix(parent, "metadata")
    try:
        prefix.create()
        (tmp_path / "metadata/policy.lock").write_bytes(b"")
        with pytest.raises(control.ControlError):
            control._metadata_retirement(prefix, -1)
        foreign = tmp_path / "metadata/foreign.json"
        foreign.write_bytes(b"PUBLIC FOREIGN DATA")
        prefix.seal()
        with pytest.raises(control.ControlError):
            control._metadata_retirement(prefix, -1)
        assert foreign.read_bytes() == b"PUBLIC FOREIGN DATA"
        assert (tmp_path / "metadata/policy.lock").read_bytes() == b""
    finally:
        prefix.close()
        os.close(parent)


def test_metadata_oracle_pin_covers_actual_complete_source_and_old_oracle_stays_distinct() -> None:
    tree = ast.parse(Path(control.__file__).read_text(encoding="utf-8"))
    names = {"_metadata_read", "_metadata_retirement", "_metadata_oracle_case", "_metadata_oracle"}
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert len(nodes) == len(names)
    actual = hashlib.sha256(
        ast.dump(
            ast.Module(body=list[ast.stmt](nodes), type_ignores=[]), include_attributes=False
        ).encode()
    ).hexdigest()
    assert actual == control.METADATA_ORACLE_AST_SHA256
    assert (
        sum(isinstance(node, ast.Assert) for function in nodes for node in ast.walk(function))
        == control.METADATA_NATIVE_ASSERTIONS
    )
    assert control.ROLE_NATIVE_ASSERTIONS == 18
    assert control.METADATA_PREFIX not in control.ROLE_PREFIXES


@pytest.mark.parametrize(
    ("status", "accepted"),
    [
        ("Name:\tworker\nUid:\t1000 1000 1000 1000\n", True),
        ("Name:\t\u03bb-worker\nUid:\t1000 1000 1000 1000\n", True),
        ("Name:\tworker\nUid:\t0 0 0 0\n", True),
        ("Name:\tworker\rUid:\t1000 1000 1000 1000\n", True),
        ("Name:\tworker\vUid:\t1000 1000 1000 1000\n", True),
        ("Name:\tworker\fUid:\t1000 1000 1000 1000\n", True),
        ("Name:\tworker\x1cUid:\t1000 1000 1000 1000\n", True),
        ("Name:\tworker\x1dUid:\t1000 1000 1000 1000\n", True),
        ("Name:\tworker\x1eUid:\t1000 1000 1000 1000\n", True),
        ("Uid:\t1000 1000 1000 1000\u0085", False),
        ("Uid:\t1000 1000 1000 1000\u2028", False),
        ("Uid:\t1000 1000 1000 1000\u2029", False),
        ("Name:\t\u03bb\u2028Uid:\t1010 1010 1010 1010\nUid:\t1000 1000 1000 1000\n", True),
        ("Name:\tworker\nUid:\t1000 1010 1000 1000\n", False),
        ("Uid:\t\u0661\u0660\u0660\u0660 1000 1000 1000\n", False),
        ("Uid:\u00a01000 1000 1000 1000\n", False),
        ("Uid:\t1000\u00a01000 1000 1000\n", False),
        ("Uid:\t1000 1000 1000\n", False),
        ("Uid:\t1000 1000 1000 1000\nUid:\t1000 1000 1000 1000\n", False),
    ],
)
def test_role_uid_preabsence_reads_utf8_name_and_rejects_nonascii_uid_line(
    status: str, accepted: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UTF8 process-name DATA never weakens the existing ASCII Uid control row."""
    process = Path("/proc/4242")
    reads: list[Path] = []

    def entries(path: Path) -> list[Path]:
        assert path == Path("/proc")
        return [process]

    def read_proc(path: Path, *, encoding: str) -> str:
        assert path == process / "status"
        assert encoding == "utf-8"
        reads.append(path)
        return status

    monkeypatch.setattr(Path, "iterdir", entries)
    monkeypatch.setattr(Path, "read_text", read_proc)
    if accepted:
        control._role_uid_preabsence()
    else:
        with pytest.raises(control.ControlError):
            control._role_uid_preabsence()
    assert reads == [process / "status"]


@pytest.mark.parametrize("fault", ["handoff", "primary"])
def test_gate_cohort_actual_owned_fd_handoff_and_primary_survive_close_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Real own-FD/kernel writes; the ordinary UID refusal stays a refusal, never Root credit."""
    from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: PLC0415 -- Only this new mechanical control needs the functional wait.

    assert os.geteuid() != 0
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    prefix = control._OwnedPrefix(parent, "owned-gate")
    timer = control._timer(FUNCTIONAL_JOURNAL_WAIT_MS // 1000)
    real_close = os.close
    injected = OSError(errno.EIO, "owned close DATA")
    directory_closes = 0

    def close(fd: int) -> None:
        nonlocal directory_closes
        directory = stat.S_ISDIR(os.fstat(fd).st_mode)
        real_close(fd)  # An ambiguous close can have physically retired its descriptor.
        if directory:
            directory_closes += 1
            if directory_closes == (1 if fault == "handoff" else 2):
                raise injected

    try:
        prefix.create()
        before = {entry.name for entry in Path("/proc/self/fd").iterdir()}
        with monkeypatch.context() as patch:
            patch.setattr("scripts.linux_si9_root_control.os.close", close)
            with pytest.raises(OSError if fault == "handoff" else control.ControlError) as caught:
                control._role_gate_copy(prefix, {"nested/public.py": b"public DATA"}, timer)
        assert {entry.name for entry in Path("/proc/self/fd").iterdir()} == before
        assert not select.select([timer], [], [], 0)[0]
        target = tmp_path / "owned-gate/nested/public.py"
        if fault == "handoff":
            assert caught.value is injected
            assert not target.exists()
        else:
            assert caught.value.__cause__ is injected
            assert "SBOX_GATE_COHORT_FD_RETIREMENT_UNCONFIRMED" in caught.value.__notes__
            assert target.read_bytes() == b"public DATA"
            assert (
                target.stat().st_uid == os.geteuid()
            )  # Actual original UID guard refused this file.
        assert directory_closes == 2
    finally:
        prefix.close()
        real_close(timer)
        real_close(parent)
