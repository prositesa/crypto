"""Closed-control DATA grammar oracles, not a native Root/Role acceptance receipt."""

import ast
import builtins
import copy
import errno
import hashlib
import inspect
import json
import os
import select
import signal
import stat
<<<<<<< HEAD
import symtable
import sys
from collections.abc import Iterator
=======
>>>>>>> 52bf72685b20c5be6a90872b6d5e046986bd32c3
from contextlib import suppress
from pathlib import Path
from typing import Any, ClassVar

import pytest
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control

from tests.unit.scaffold.test_hypothesis import REAP_TIMEOUT_S, run_bounded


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


<<<<<<< HEAD
def test_role_library_rows_are_exactly_the_image_library_files_with_their_copy_modes() -> None:
    """ROOT_BENCH_LEAF_ACK Q-B11: the installed-role courier lays out every IMAGE library file.

    The already-loaded safebox_state/adv12 modules (the sbox start's sbgk owner and init step 0)
    were the missing rows; each row keeps the Dockerfile's own COPY mode and is source-pinned.
    """
    docker = (gate.ROOT / "deploy/router/Dockerfile").read_text(encoding="utf-8")
    modes: dict[str, int] = {}
    for line in docker.splitlines():
        words = line.split()
        if not words or words[0] != "COPY" or words[-1] != "/usr/local/lib/trader-vps/":
            continue
        chmod = [
            int(word.removeprefix("--chmod="), 8) for word in words if word.startswith("--chmod=")
        ]
        assert len(chmod) == 1
        modes.update(
            dict.fromkeys((word for word in words[1:-1] if not word.startswith("--")), chmod[0])
        )
    assert modes == control.ROLE_LIBRARY_MODES
    assert {"safebox_state.py", "adv12_keyowner.py", "adv12_pins.py"} <= set(modes)
    assert modes["brain_cli_install.py"] == 0o644  # P7 installer is a required IMAGE library.
    assert {"deploy/router/" + name for name in modes} <= control.ROLE_REQUIRED_SOURCE


def _adv12_source_tree() -> ast.Module:
    return ast.parse((gate.ROOT / control.ADV12_SOURCE).read_text(encoding="utf-8"))


def _adv12_oracle_nodes() -> list[ast.FunctionDef]:
    return [
        node
        for node in _adv12_source_tree().body
        if isinstance(node, ast.FunctionDef) and node.name in control.ADV12_ORACLE_NAMES
    ]


def _ast_digest(nodes: list[ast.FunctionDef]) -> str:
    module = ast.Module(body=list[ast.stmt](nodes), type_ignores=[])
    return hashlib.sha256(ast.dump(module, include_attributes=False).encode()).hexdigest()


def test_adv12_oracle_pin_covers_the_complete_native_source_and_old_oracles_stay_exact() -> None:
    """Static DATA pin of the source-pinned functions; never a native acceptance."""
    native = {
        node.name
        for node in _adv12_source_tree().body
        if isinstance(node, ast.FunctionDef)
        and (node.name.startswith("_adv12_") or node.name == "_root_adv12_controls")
    }
    assert native == control.ADV12_ORACLE_NAMES  # Every native helper is pinned, none is extra.
    nodes = _adv12_oracle_nodes()
    assert len(nodes) == len(control.ADV12_ORACLE_NAMES)
    assert all(not node.decorator_list for node in nodes)
    assert _ast_digest(nodes) == control.ADV12_ORACLE_AST_SHA256
    assert (
        sum(isinstance(node, ast.Assert) for function in nodes for node in ast.walk(function))
        == control.ADV12_NATIVE_ASSERTIONS
    )
    role_tree = ast.parse(
        (gate.ROOT / "tests/unit/deploy/test_safebox_role.py").read_text(encoding="utf-8")
    )
    role = [
        node
        for node in role_tree.body
        if isinstance(node, ast.FunctionDef) and node.name in {"kernel", "_root_sbox_role"}
    ]
    assert _ast_digest(role) == control.ROLE_ORACLE_AST_SHA256
    assert control.ROLE_NATIVE_ASSERTIONS == 18
    assert control.METADATA_NATIVE_ASSERTIONS == 15
    pins = {
        control.ADV12_ORACLE_AST_SHA256,
        control.ROLE_ORACLE_AST_SHA256,
        control.METADATA_ORACLE_AST_SHA256,
    }
    assert len(pins) == 3
    assert control.ADV12_SOURCE in control.ROLE_REQUIRED_SOURCE
    assert (gate.ROOT / control.ADV12_SOURCE).is_file()


def test_adv12_oracle_loads_only_its_closed_namespace_builtins_and_pinned_names() -> None:
    """Cheap pre-dispatch free-name check of the exact captured code (lessons 23 and 41)."""
    nodes = _adv12_oracle_nodes()
    source = "from __future__ import annotations\n" + ast.unparse(
        ast.Module(body=list[ast.stmt](nodes), type_ignores=[])
    )
    loaded: set[str] = set()

    def visit(table: symtable.SymbolTable) -> None:
        for symbol in table.get_symbols():
            if symbol.is_referenced() and symbol.is_global():
                loaded.add(symbol.get_name())
        for child in table.get_children():
            visit(child)

    for child in symtable.symtable(source, "adv12-oracle", "exec").get_children():
        visit(child)
    allowed = control.ADV12_NAMESPACE | set(dir(builtins)) | control.ADV12_ORACLE_NAMES
    assert loaded <= allowed, sorted(loaded - allowed)
    assert {"ROOT", "LAYOUT", "LAYOUT_IDENTITY"} <= loaded  # The supplied layout is consumed.
    imports = (ast.Import, ast.ImportFrom)
    assert not any(isinstance(node, imports) for function in nodes for node in ast.walk(function))


def test_adv12_variant_never_combines_with_metadata_and_refuses_before_any_effect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*_args: object) -> object:
        pytest.fail("the combined purpose must be refused before any native observation")

    monkeypatch.setattr("scripts.linux_si9_root_control.os.getresuid", forbidden, raising=False)
    monkeypatch.setattr(control, "_RoleSignals", forbidden)
    with pytest.raises(control.ControlError, match=r"^SI9_ROOT_CONTROL_REFUSED$"):
        control.run_installed_role(metadata=True, adv12=True)


def test_adv12_preabsence_names_the_closed_live_uid_set_and_the_default_stays_1010() -> None:
    default = inspect.signature(control._role_uid_preabsence).parameters["uids"].default
    assert default == frozenset({control.ROLE_UID}) == frozenset({1010})
    expected = {1010, 1011, 1012, 1013, 1210, *range(1201, 1207), *range(1221, 1227)}
    assert expected == control.ADV12_UIDS
    assert 1000 not in control.ADV12_UIDS  # The runner uid is never a preabsence refusal.


def _adv12_receipt_body() -> dict[str, Any]:
    """Codec DATA only: empty observation objects carry no native fact."""
    return {
        "format": control.ADV12_RECEIPT_FORMAT,
        "root_initial_dac_caps": "ABSENT",
        "observations": {name: {} for name in control.ADV12_CONTROLS},
    }


def test_adv12_receipt_codec_accepts_only_the_closed_canonical_shape() -> None:
    body = _adv12_receipt_body()
    assert control._adv12_receipt(_role_bytes(body)) == body
    body["root_initial_dac_caps"] = "PRESENT"
    assert control._adv12_receipt(_role_bytes(body)) == body


@pytest.mark.parametrize(
    "change",
    [
        "extra-field",
        "dac-unknown",
        "dac-bool",
        "format",
        "missing-control",
        "extra-control",
        "observation-list",
        "spaced",
        "duplicate",
        "oversize",
        "empty",
    ],
)
def test_adv12_receipt_codec_refuses_every_open_or_noncanonical_case(change: str) -> None:
    body = _adv12_receipt_body()
    if change == "extra-field":
        body["approved"] = True
    elif change == "dac-unknown":
        body["root_initial_dac_caps"] = "UNKNOWN"
    elif change == "dac-bool":
        body["root_initial_dac_caps"] = True
    elif change == "format":
        body["format"] = "linux-gate.adv12-observations.v2"
    elif change == "missing-control":
        del body["observations"]["C-WS-ADV12-5"]
    elif change == "extra-control":
        body["observations"]["ROOT-INIT-E2E"] = {}
    elif change == "observation-list":
        body["observations"]["C-SB-ADV12-1"] = []
    raw = _role_bytes(body)
    if change == "spaced":
        raw = json.dumps(body, sort_keys=True).encode("ascii")
    elif change == "duplicate":
        raw = raw[:-1] + b',"format":"' + control.ADV12_RECEIPT_FORMAT.encode("ascii") + b'"}'
    elif change == "oversize":
        raw += b" " * control.ADV12_RECEIPT_LIMIT
    elif change == "empty":
        raw = b""
    with pytest.raises(control.ControlError):
        control._adv12_receipt(raw)


def test_adv12_layout_retirement_keeps_a_nonempty_layout_and_removes_an_empty_one(
    tmp_path: Path,
) -> None:
    """Real same-uid local files; no Root, foreign owner or native custody fact."""
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    timer, writer = os.pipe()  # A never-ready stand-in for the unexpired operation timer.
    layout = control._OwnedPrefix(parent, control.ADV12_LAYOUT)
    try:
        layout.create()
        staging = tmp_path / control.ADV12_LAYOUT / ".sbgk.new"
        staging.mkdir()
        (staging / "sbgk.key").write_bytes(b"PUBLIC DATA, NOT A KEY")
        with pytest.raises(control.ControlError):
            control._adv12_layout_retire(layout, timer)
        assert layout.created
        assert layout.entries is None  # Never sealed: nothing was walked, hashed or adopted.
        assert (staging / "sbgk.key").read_bytes() == b"PUBLIC DATA, NOT A KEY"
        failure = control._adv12_layout_cleanup(layout, None, timer)
        assert isinstance(failure, control.ControlError)
        assert (staging / "sbgk.key").exists()  # Retained as uncertainty, never recovered.
    finally:
        layout.close()
    layout = control._OwnedPrefix(parent, "adv12-empty")
    try:
        layout.create()
        control._adv12_layout_retire(layout, timer)
        assert not layout.created
        assert not (tmp_path / "adv12-empty").exists()
    finally:
        layout.close()
        for fd in (parent, timer, writer):
            os.close(fd)


class _LiteralProbe:
    """DATA stand-in for one literal path's lstat outcome; never a native Root observation."""

    outcomes: ClassVar[dict[str, BaseException | None]] = {}

    def __init__(self, raw: str) -> None:
        self.raw = raw

    def lstat(self) -> object:
        outcome = self.outcomes[self.raw]
        if outcome is not None:
            raise outcome
        return object()


@pytest.mark.parametrize(
    ("failure", "word"),
    [
        (FileNotFoundError(errno.ENOENT, "DATA"), "ABSENT"),
        (None, "PRESENT"),
        (PermissionError(errno.EACCES, "DATA"), "EACCES"),
        (PermissionError(errno.EPERM, "DATA"), "EPERM"),
        (NotADirectoryError(errno.ENOTDIR, "DATA"), "ENOTDIR"),
        (OSError(0, "DATA"), "UNKNOWN"),
    ],
)
def test_adv12_uncapped_after_oracle_words_name_only_file_not_found_as_absence(
    monkeypatch: pytest.MonkeyPatch, failure: BaseException | None, word: str
) -> None:
    """Q1/Q3: an errno word (EACCES above all) is never relabeled ABSENT; no other mapping."""
    assert control.ADV12_PRODUCTION == ("/data/sb", "/data/si", "/data/si-out")
    outcomes: dict[str, BaseException | None] = {
        "/data/sb": FileNotFoundError(errno.ENOENT, "DATA"),
        "/data/si": failure,
        "/data/si-out": FileNotFoundError(errno.ENOENT, "DATA"),
    }
    monkeypatch.setattr(_LiteralProbe, "outcomes", outcomes)
    monkeypatch.setattr(control, "Path", _LiteralProbe)
    assert control._adv12_production_words() == ["ABSENT", word, "ABSENT"]


def test_adv12_uncapped_after_oracle_words_propagate_a_non_os_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    outcomes: dict[str, BaseException | None] = dict.fromkeys(
        control.ADV12_PRODUCTION, RuntimeError("DATA")
    )
    monkeypatch.setattr(_LiteralProbe, "outcomes", outcomes)
    monkeypatch.setattr(control, "Path", _LiteralProbe)
    with pytest.raises(RuntimeError):
        control._adv12_production_words()


def test_adv12_layout_record_is_the_canonical_creation_identity_and_refuses_an_unborn_layout(
    tmp_path: Path,
) -> None:
    """Real same-uid local directory; the record carries only the birth (dev, ino)."""
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    layout = control._OwnedPrefix(parent, control.ADV12_LAYOUT)
    try:
        with pytest.raises(control.ControlError, match=r"^SI9_ROOT_CONTROL_REFUSED$"):
            control._adv12_layout_record(layout)
        layout.create()
        assert layout.identity is not None
        named = (tmp_path / control.ADV12_LAYOUT).lstat()
        record = control._adv12_layout_record(layout)
        assert json.loads(record) == {
            "format": "linux-gate.role-adv12-layout.v1",
            "dev": named.st_dev,
            "ino": named.st_ino,
        }
        assert control.ADV12_LAYOUT_FORMAT == "linux-gate.role-adv12-layout.v1"
        canonical = json.dumps(json.loads(record), sort_keys=True, separators=(",", ":"))
        assert record == canonical.encode("ascii")
    finally:
        layout.close()
        os.close(parent)


def _run_installed_role_calls() -> list[str]:
    """The call names of run_installed_role in source order (static DATA, never executed)."""
    tree = ast.parse(Path(control.__file__).read_text(encoding="utf-8"))
    entry = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "run_installed_role"
    )
    calls = [node for node in ast.walk(entry) if isinstance(node, ast.Call)]
    calls.sort(key=lambda node: (node.lineno, node.col_offset))
    return [ast.unparse(node) for node in calls]


def test_adv12_harness_records_the_layout_birth_before_the_child_and_checks_absence_after_it() -> (
    None
):
    """Static order: birth record, capped child, uncapped absence, layout retirement, report."""
    calls = _run_installed_role_calls()
    record = calls.index(
        "_role_write(directory, 'adv12-layout.json', _adv12_layout_record(layout), 292, timer)"
    )
    oracle = calls.index("_adv12_oracle(work, timer, layout)")
    after = calls.index("_adv12_production_words()")
    required = calls.index("require(after_oracle == ['ABSENT', 'ABSENT', 'ABSENT'])")
    retire = calls.index("_adv12_layout_retire(layout, timer)")
    assert record < oracle < after < required < retire
    assert sum(call.startswith("_adv12_production_words(") for call in calls) == 1
    report = next(call for call in calls if call.startswith("report.update("))
    assert "literal_data_uncapped_after_oracle=after_oracle" in report


# --- Route B (ROOT_ROUTE_B_Q1_Q15_DISPOSITION Q6): static and DATA harness checks only -----------


def _route_b_tree() -> ast.Module:
    return ast.parse((gate.ROOT / control.ROUTE_B_SOURCE).read_text(encoding="utf-8"))


def _route_b_nodes() -> list[ast.FunctionDef]:
    return [
        node
        for node in _route_b_tree().body
        if isinstance(node, ast.FunctionDef) and node.name in control.ROUTE_B_ORACLE_NAMES
    ]


def _route_b_namespace() -> dict[str, Any]:
    """The pinned functions in the harness's closed namespace (DATA: no native entry is called)."""
    module = ast.Module(body=list[ast.stmt](_route_b_nodes()), type_ignores=[])
    flags = __import__("__future__").annotations.compiler_flag  # the harness's compile flag
    code = compile(module, control.ROUTE_B_SOURCE, "exec", flags=flags)
    namespace: dict[str, Any] = {
        "__builtins__": builtins,
        # The snapshot root, derived from this test's own location (tests/unit/scaffold),
        # as the native harness derives its work root from its own file.
        "ROOT": Path(__file__).resolve().parents[3],
        "Path": Path,
        "os": os,
        "stat": __import__("stat"),
        "json": json,
        "hashlib": hashlib,
        "sys": __import__("sys"),
        "time": __import__("time"),
        "re": __import__("re"),
    }
    assert set(namespace) == control.ROUTE_B_NAMESPACE
    exec(code, namespace)  # noqa: S102 -- The exact pinned DATA tables only.
    return namespace


def test_route_b_oracle_pin_covers_the_complete_native_source_and_its_assertions() -> None:
    """Static DATA pin of the source-pinned functions; never a native acceptance."""
    nodes = _route_b_nodes()
    assert len(nodes) == len(control.ROUTE_B_ORACLE_NAMES)
    assert all(not node.decorator_list for node in nodes)
    assert _ast_digest(nodes) == control.ROUTE_B_ORACLE_AST_SHA256
    assert (
        sum(isinstance(node, ast.Assert) for function in nodes for node in ast.walk(function))
        == control.ROUTE_B_NATIVE_ASSERTIONS
    )
    native = next(
        node.value
        for node in _route_b_tree().body
        if isinstance(node, ast.AnnAssign) and ast.unparse(node.target) == "_NATIVE"
    )
    assert isinstance(native, ast.Call)
    assert ast.literal_eval(native.args[0]) == set(control.ROUTE_B_ORACLE_NAMES)
    pins = {
        control.ROUTE_B_ORACLE_AST_SHA256,
        control.ADV12_ORACLE_AST_SHA256,
        control.ROLE_ORACLE_AST_SHA256,
        control.METADATA_ORACLE_AST_SHA256,
    }
    assert len(pins) == 4
    assert control.ROUTE_B_SOURCE != control.ADV12_SOURCE


def test_route_b_oracle_loads_only_its_closed_namespace_builtins_and_pinned_names() -> None:
    """Cheap pre-dispatch free-name check of the exact captured code (lessons 23 and 41)."""
    source = "from __future__ import annotations\n" + ast.unparse(
        ast.Module(body=list[ast.stmt](_route_b_nodes()), type_ignores=[])
    )
    loaded: set[str] = set()

    def visit(table: symtable.SymbolTable) -> None:
        for symbol in table.get_symbols():
            if symbol.is_referenced() and symbol.is_global():
                loaded.add(symbol.get_name())
        for child in table.get_children():
            visit(child)

    for child in symtable.symtable(source, "route-b-oracle", "exec").get_children():
        visit(child)
    allowed = control.ROUTE_B_NAMESPACE | set(dir(builtins)) | control.ROUTE_B_ORACLE_NAMES
    assert loaded <= allowed, sorted(loaded - allowed)
    assert {"ROOT", "os", "stat", "json", "hashlib", "time", "re", "sys", "Path"} <= loaded
    imports = (ast.Import, ast.ImportFrom)
    assert not any(isinstance(n, imports) for f in _route_b_nodes() for n in ast.walk(f))


def test_route_b_tables_equal_every_harness_pin_and_refuse_each_change() -> None:
    tables = _route_b_namespace()["_si9b_tables"]()
    assert control._route_b_tables_pinned(tables)
    fixture = (gate.ROOT / control.ROUTE_B_KAT[0]).read_bytes()
    assert hashlib.sha256(fixture).hexdigest() == control.ROUTE_B_KAT[1]
    assert control.ROUTE_B_SECONDS == {"si9b-prepare": 600, "si9b-observe": 90, "si9b-retire": 180}
    assert tuple(control.ROUTE_B_SECONDS) == control.ROUTE_B_CASES
    assert control.ROUTE_B_LAYOUT == ("/data/si9b", "/data/si9b-xfer")
    assert control.ROUTE_B_DATA_PINS["w_bound"] == "KEY_MISSING"
    # Measured by the step-4 Linux x86 qualification (Root Q11), PRE-routeb-5451-A/B.
    assert control.ROUTE_B_DATA_PINS["post_init_state"] == [
        "backup",
        "sbox.db",
        "vault.lock",
        "vault.tv1",
        "vault.tv1.prev",
    ]
    assert control.ROUTE_B_DATA_PINS["post_serve_state"] == [
        "backup",
        "journal",
        "sbox.db",
        "stars.db",
        "stars.db-shm",
        "stars.db-wal",
        "vault.lock",
        "vault.tv1",
        "vault.tv1.prev",
    ]
    changed = [
        tables | {"tools": tables["tools"] | {"hc.sh": tables["tools"]["hc.sh"] + "id\n"}},
        tables | {"tool_sha256": tables["tool_sha256"] | {"hc.sh": "0" * 64}},
        tables | {"kat": [control.ROUTE_B_KAT[0], "0" * 64]},
        tables | {"layout": "si9b-other"},
        tables | {"xfer": "si9b"},
        tables | {"data": "/data/s"},
        tables | {"receipt_limit": control.ROUTE_B_RECEIPT_LIMIT * 2},
        tables | {"receipt_format": "linux-gate.si9b-receipt.v2"},
        tables | {"w_bound": "READY"},
        tables | {"import_line": "entries: 1"},
        tables | {"sockets": {"link-sbox": "sbox.sock"}},
        tables | {"post_init_state": ["vault.tv1"]},
        {name: value for name, value in tables.items() if name != "post_serve_state"},
        [tables],
    ]
    for value in changed:
        assert not control._route_b_tables_pinned(value)


def _route_b_receipt(case: str) -> dict[str, Any]:
    """Codec DATA only: the closed key set of one case; no native fact."""
    body: dict[str, Any] = dict.fromkeys(control.ROUTE_B_RECEIPT_KEYS[case])
    body.update(format=control.ROUTE_B_RECEIPT_FORMAT, case=case)
    body["outcome"] = min(control.ROUTE_B_OUTCOMES[case])
    return body


@pytest.mark.parametrize("case", ["si9b-prepare", "si9b-observe", "si9b-retire"])
def test_route_b_receipt_codec_accepts_only_its_case_shape_and_closed_outcomes(case: str) -> None:
    for outcome in sorted(control.ROUTE_B_OUTCOMES[case]):
        body = _route_b_receipt(case) | {"outcome": outcome}
        assert control._route_b_receipt(_role_bytes(body), case) == body
    for other in control.ROUTE_B_CASES:
        if other != case:
            with pytest.raises(control.ControlError):
                control._route_b_receipt(_role_bytes(_route_b_receipt(case)), other)


@pytest.mark.parametrize(
    "change",
    [
        "extra",
        "missing",
        "format",
        "case",
        "outcome",
        "outcome-bool",
        "spaced",
        "duplicate",
        "oversize",
        "empty",
        "list",
        "unknown-case",
    ],
)
def test_route_b_receipt_codec_refuses_every_open_or_noncanonical_receipt(change: str) -> None:
    case = "si9b-observe"
    body = _route_b_receipt(case)
    if change == "extra":
        body["approved"] = True
    elif change == "missing":
        del body["observation"]
    elif change == "format":
        body["format"] = "linux-gate.si9b-receipt.v2"
    elif change == "case":
        body["case"] = "si9b-retire"
    elif change == "outcome":
        body["outcome"] = "READY"
    elif change == "outcome-bool":
        body["outcome"] = True
    raw = _role_bytes(body)
    if change == "spaced":
        raw = json.dumps(body, sort_keys=True).encode("ascii")
    elif change == "duplicate":
        raw = raw[:-1] + b',"case":"si9b-observe"}'
    elif change == "oversize":
        raw += b" " * control.ROUTE_B_RECEIPT_LIMIT
    elif change == "empty":
        raw = b""
    elif change == "list":
        raw = b"[]"
    with pytest.raises(control.ControlError):
        control._route_b_receipt(raw, "si9b-exec" if change == "unknown-case" else case)


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["si9b-prepare", "si9b-observe"],
        ["si9b-observe", "/data/si9b"],
        ["si9-fd3", "si9b-retire"],
        ["sbox-installed-adv12"],
        ["SI9B-OBSERVE"],
        ["si9b-exec"],
    ],
)
def test_route_b_main_refuses_every_argv_but_exactly_one_closed_case(
    monkeypatch: pytest.MonkeyPatch, argv: list[str]
) -> None:
    def forbidden(*_args: object) -> dict[str, Any]:
        pytest.fail("a refused argv must not reach any native case")

    monkeypatch.setattr(control, "run", forbidden)
    monkeypatch.setattr(control, "run_route_b", forbidden)
    monkeypatch.setattr("scripts.linux_si9_root_control.sys.argv", ["control", *argv])
    with pytest.raises(control.ControlError, match=r"^SI9_ROOT_CONTROL_REFUSED$"):
        control.main()


@pytest.mark.parametrize("case", ["si9-fd3", "si9b-prepare", "si9b-observe", "si9b-retire"])
def test_route_b_main_dispatches_exactly_one_closed_case(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    """DATA dispatch only: the stand-ins confer no native Root authority."""
    calls: list[str] = []

    def fd3() -> dict[str, Any]:
        calls.append(control.CASE)
        return {"DATA": "fd3"}

    def route_b(name: str) -> dict[str, Any]:
        calls.append(name)
        return {"DATA": name}

    monkeypatch.setattr(control, "run", fd3)
    monkeypatch.setattr(control, "run_route_b", route_b)
    monkeypatch.setattr("scripts.linux_si9_root_control.sys.argv", ["control", case])
    assert control.main() == 0
    assert calls == [case]
    printed = capsys.readouterr().out
    expected = "fd3" if case == control.CASE else case
    assert gate.find_result(printed) == {"root_control": {"DATA": expected}}


@pytest.mark.parametrize(
    ("case", "uid"), [("si9b-exec", (0, 0, 0)), ("si9b-observe", (1000, 1000, 1000))]
)
def test_route_b_refuses_an_unknown_case_or_foreign_uid_before_any_effect(
    monkeypatch: pytest.MonkeyPatch, case: str, uid: tuple[int, int, int]
) -> None:
    def forbidden(*_args: object) -> object:
        pytest.fail("refused before any source read, timer or fork")

    monkeypatch.setattr("scripts.linux_si9_root_control.sys.platform", "linux")
    monkeypatch.setattr("scripts.linux_si9_root_control.os.getresuid", lambda: uid, raising=False)
    for name in ("protected_hash", "_route_b_oracle", "_timer"):
        monkeypatch.setattr(control, name, forbidden)
    monkeypatch.setattr("scripts.linux_si9_root_control.os.fork", forbidden, raising=False)
    with pytest.raises(control.ControlError, match=r"^SI9_ROOT_CONTROL_REFUSED$"):
        control.run_route_b(case)


def test_route_b_harness_reads_its_pinned_source_once_and_rechecks_every_input_after() -> None:
    """Static order of run_route_b: pins, oracle, timer, fork, drain, reap, codec, rechecks."""
    tree = ast.parse(Path(control.__file__).read_text(encoding="utf-8"))
    entry = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "run_route_b"
    )
    calls = [node for node in ast.walk(entry) if isinstance(node, ast.Call)]
    calls.sort(key=lambda node: (node.lineno, node.col_offset))
    names = [ast.unparse(node.func) for node in calls]
    order = [
        "protected_hash",
        "_route_b_oracle",
        "_timer",
        "os.fork",
        "_route_b_drain",
        "_wait",
        "_route_b_receipt",
        "_retire",
    ]
    positions = [names.index(name) for name in order]
    assert positions == sorted(positions)
    assert names.count("_role_source_data") == 2  # the oracle source and the KAT, after the reap
    assert "exec" not in names  # the only exec is _route_b_oracle's fixed captured code


@pytest.mark.skipif(not hasattr(os, "timerfd_create"), reason="Linux timerfd and pipe capacity")
def test_route_b_drain_reads_a_receipt_beyond_the_pipe_capacity_and_refuses_oversize() -> None:
    """Actual same-UID pipe and timer mechanics; never Root or native acceptance."""
    for size, accepted in (
        (control.ROUTE_B_RECEIPT_LIMIT, True),
        (control.ROUTE_B_RECEIPT_LIMIT + 1, False),
    ):
        timer = control._timer(5)
        reader, writer = os.pipe()
        pid = os.fork()
        if pid == 0:  # pragma: no cover -- The writer child reports through the pipe only.
            code = 1
            try:
                os.close(reader)
                view = memoryview(b"x" * size)
                while view:
                    view = view[os.write(writer, view) :]
                code = 0
            except OSError:
                code = 2
            finally:
                os._exit(code)
        os.close(writer)
        try:
            if accepted:
                assert control._route_b_drain(reader, timer) == b"x" * size
            else:
                with pytest.raises(control.ControlError):
                    control._route_b_drain(reader, timer)
        finally:
            control._retire((reader, timer), pid, reaped=False)


@pytest.mark.skipif(not hasattr(os, "timerfd_create"), reason="Linux timerfd")
def test_route_b_drain_never_outlives_its_case_timer() -> None:
    timer = control._timer(1)
    reader, writer = os.pipe()
    try:
        assert select.select([timer], [], [], 2)[0] == [timer]
        with pytest.raises(control.ControlError):
            control._route_b_drain(reader, timer)
    finally:
        control._retire((reader, writer, timer), 0, reaped=True)


def derivative_fixture() -> tuple[str, dict[str, Any]]:
    """Synthetic closed DATA grammar, never a generated archive or native receipt."""
    inputs = {
        "format": control.DERIVATIVE_INPUT_FORMAT,
        "observation_sha256": "a" * 64,
        "source_inputs": {
            name: hashlib.sha256((gate.ROOT / name).read_bytes()).hexdigest()
            for name in control.DERIVATIVE_SOURCE_NAMES
        },
        "data_id5": [1, 2, stat.S_IFDIR | 0o750, 1000, 1000],
        "xfer_id9": [1, 3, stat.S_IFDIR | 0o755, 1000, 1000, 3, 4096, 1, 1],
        "parent_id9": [
            1,
            4,
            stat.S_IFREG | 0o644,
            1000,
            1000,
            1,
            control.DERIVATIVE_PARENT_BYTES,
            1,
            1,
        ],
    }
    raw = control._derivative_canonical(inputs).decode("ascii")
    context = control.derivative_context(
        "native-20261112-000000", [1, 8, stat.S_IFDIR | 0o700, 0, 0], raw
    )
    builder = {
        "format": "si9b.native-metadata-derivative.v1",
        "source_inputs": inputs["source_inputs"],
        "parent_archive_sha256": control.DERIVATIVE_PARENT_SHA256,
        "parent_archive_bytes": control.DERIVATIVE_PARENT_BYTES,
        "parent_manifest_digest": (
            "sha256:64914377bd71727b8593c6aa3ee42f81e2477600fdae20064e45ef163e94fbd4"
        ),
        "parent_config_digest": (
            "sha256:8f5f7f7fc2aaea45ecad67b0c07cf071ea19d31a97b96cf80e17b548fe6ee521"
        ),
        "config_digest": "sha256:" + "b" * 64,
        "manifest_digest": "sha256:" + "c" * 64,
        "index_sha256": "d" * 64,
        "docker_manifest_sha256": "e" * 64,
        "archive_sha256": "f" * 64,
        "archive_bytes": 123,
        "archive_file": "variant.tar",
        "output_identity": [1, 6, stat.S_IFREG | 0o600, 1],
        "layer_count": 31,
        "layers_sha256": "1" * 64,
        "diff_ids_sha256": "2" * 64,
        "free_bytes_before_generation": 5 * 1024**3,
    }
    encoded = json.dumps(builder, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    source = {
        name: hashlib.sha256((gate.ROOT / "scripts" / name).read_bytes()).hexdigest()
        for name in ("linux_gate.py", "linux_si9_root_control.py")
    }
    ids = {name: inputs[name] for name in ("data_id5", "xfer_id9", "parent_id9")}
    report = {
        "format": control.DERIVATIVE_FORMAT,
        "case": control.DERIVATIVE_CASE,
        "qualification": control.DERIVATIVE_QUALIFICATION,
        "source": source,
        "source_inputs": inputs["source_inputs"],
        "context": context,
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "python_version": "3.14.8",
        "machine": "aarch64",
        "seconds": 600,
        "elapsed_ns": 1,
        "child_pid": 1234,
        "wait_status": 0,
        "reaped": True,
        "before": ids,
        "after": copy.deepcopy(ids),
        "builder": builder,
        "output": {
            "directory_id9": [1, 5, stat.S_IFDIR | 0o700, 0, 0, 2, 4096, 1, 1],
            "archive_id9": [1, 6, stat.S_IFREG | 0o600, 0, 0, 1, 123, 1, 1],
            "receipt_id9": [1, 7, stat.S_IFREG | 0o600, 0, 0, 1, len(encoded), 1, 1],
            "archive_sha256": builder["archive_sha256"],
            "archive_bytes": 123,
            "receipt_sha256": hashlib.sha256(encoded).hexdigest(),
            "receipt_bytes": len(encoded),
        },
    }
    outer = {
        "machine": "aarch64",
        "complete": True,
        "router": {"run": context["run"]},
        "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
        "root_control": report,
        "root_control_source": source,
        "root_control_acceptance_sha256": None,
        "root_control_derivative_json": raw,
        "root_control_derivative_context": context,
        "root_control_derivative_source": inputs["source_inputs"],
    }
    return raw, outer


def test_derivative_data_grammar_joins_all_fields_without_granting_route_b_acceptance() -> None:
    raw, result = derivative_fixture()
    original = copy.deepcopy(result)
    assert gate.root_control_findings(result) == []
    assert result == original
    assert (
        control._derivative_data(control._derivative_canonical(result["root_control"]["builder"]))
        == result["root_control"]["builder"]
    )
    assert control.derivative_inputs(raw)["format"] != control.ROUTE_B_RECEIPT_FORMAT
    assert control.ROUTE_B_CASES == ("si9b-prepare", "si9b-observe", "si9b-retire")


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("format", "READY"),
        ("source_inputs", {}),
        ("observation_sha256", "a"),
        ("data_id5", [True, 2, stat.S_IFDIR | 0o750, 1000, 1000]),
        (
            "parent_id9",
            [1, 4, stat.S_IFIFO | 0o644, 1000, 1000, 1, control.DERIVATIVE_PARENT_BYTES, 1, 1],
        ),
        ("destination", "/data/si9b-xfer"),
        ("command", "build"),
    ],
)
def test_derivative_inputs_refuse_open_or_nonphysical_data(field: str, bad: object) -> None:
    raw, _result = derivative_fixture()
    body = json.loads(raw)
    body[field] = bad
    with pytest.raises(control.ControlError):
        control.derivative_inputs(control._derivative_canonical(body).decode("ascii"))


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        (("elapsed_ns",), 600_000_000_000),
        (("reaped",), 1),
        (("wait_status",), 1),
        (("qualification",), "READY"),
        (("context", "destination"), "/data/si9b-xfer"),
        (("before", "parent_id9"), []),
        (("after", "xfer_id9"), []),
        (("source_inputs",), {}),
        (("source",), {}),
        (("builder", "layer_count"), 30),
        (("builder", "parent_archive_sha256"), "0" * 64),
        (("builder", "archive_file"), "foreign.tar"),
        (("output", "archive_sha256"), "0" * 64),
        (("output", "receipt_sha256"), "0" * 64),
        (("output", "archive_id9"), [1, 99, stat.S_IFREG | 0o600, 0, 0, 1, 123, 1, 1]),
        (("output", "directory_id9"), [1, 5, stat.S_IFDIR | 0o777, 0, 0, 2, 4096, 1, 1]),
    ],
)
def test_derivative_judge_refuses_each_changed_join(path: tuple[str, ...], bad: object) -> None:
    _raw, result = derivative_fixture()
    node = result["root_control"]
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = bad
    assert gate.root_control_findings(result)


def test_derivative_destination_joins_run_inode_and_root_input() -> None:
    raw, result = derivative_fixture()
    context = result["root_control_derivative_context"]
    same = control.derivative_context(context["run"], context["run_id5"], raw)
    changed = list(context["run_id5"])
    changed[1] += 1
    other = control.derivative_context(context["run"], changed, raw)
    body = json.loads(raw)
    body["observation_sha256"] = "f" * 64
    third = control.derivative_context(
        context["run"], context["run_id5"], control._derivative_canonical(body).decode("ascii")
    )
    assert same == context
    assert len({context["destination"], other["destination"], third["destination"]}) == 3
    assert all(
        Path(value["destination"]).parent == Path("/data") for value in (context, other, third)
    )
    with pytest.raises(control.ControlError):
        control.derivative_context("../foreign", context["run_id5"], raw)


@pytest.mark.skipif(not hasattr(os, "timerfd_create"), reason="Linux timerfd")
def test_derivative_held_files_reject_replacement_and_never_delete_it(tmp_path: Path) -> None:
    path, displaced = tmp_path / "input", tmp_path / "original"
    path.write_bytes(b"original")
    timer = control._timer(control.DERIVATIVE_SECONDS)
    held = control._DerivativeFiles(timer)
    try:
        parent = held.open(str(tmp_path), directory=True, count=5)
        fd = held.open(path.name, parent)
        assert control._derivative_hash(fd, timer, 1024) == (
            hashlib.sha256(b"original").hexdigest(),
            8,
        )
        held.verify()
        path.rename(displaced)
        path.write_bytes(b"foreign")
        with pytest.raises(control.ControlError):
            held.verify()
        assert os.pread(fd, 8, 0) == b"original"
    finally:
        control._retire((*held.fds, timer), 0, reaped=True)
    assert path.read_bytes() == b"foreign"
    assert displaced.read_bytes() == b"original"


@pytest.mark.skipif(not hasattr(os, "timerfd_create"), reason="Linux timerfd")
def test_derivative_final_read_keeps_the_original_expired_kernel_timer(tmp_path: Path) -> None:
    path = tmp_path / "input"
    path.write_bytes(b"bounded bytes")
    timer = control._timer(control.DERIVATIVE_SECONDS)
    held = control._DerivativeFiles(timer)
    try:
        fd = held.open(str(path))
        control._derivative_hash(fd, timer, 1024)
        os.lseek(fd, 1, os.SEEK_SET)
        os.timerfd_settime_ns(timer, initial=1, interval=0)
        assert select.select([timer], [], [], 2)[0] == [timer]
        with pytest.raises(control.ControlError):
            control._derivative_hash(fd, timer, 1024)
        assert os.lseek(fd, 0, os.SEEK_CUR) == 1
        with pytest.raises(control.ControlError):
            held.verify()
    finally:
        control._retire((*held.fds, timer), 0, reaped=True)


@pytest.mark.skipif(not hasattr(os, "timerfd_create"), reason="Linux timerfd")
def test_derivative_fifo_admission_is_nonblocking_in_owned_subprocess(tmp_path: Path) -> None:
    path = tmp_path / "fifo"
    os.mkfifo(path)
    script = """
import sys
from scripts import linux_si9_root_control as control
timer = control._timer(control.DERIVATIVE_SECONDS)
held = control._DerivativeFiles(timer)
try:
    try:
        held.open(sys.argv[1])
    except control.ControlError:
        print("transport-fifo-refused", flush=True)
    else:
        raise AssertionError("FIFO was admitted")
finally:
    control._retire((*held.fds, timer), 0, reaped=True)
"""
    done = run_bounded(
        [sys.executable, "-c", script, str(path)],
        cwd=gate.ROOT,
        env={**os.environ, "PYTHONUTF8": "1"},
        timeout_s=REAP_TIMEOUT_S,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.strip() == "transport-fifo-refused"
    assert stat.S_ISFIFO(path.lstat().st_mode)


@pytest.fixture
def actual_derivative_output(
    tmp_path: Path,
) -> Iterator[tuple[control._DerivativeFiles, tuple[int, int, int], dict[str, Any], Path]]:
    """Real owned public bytes, deliberately not an OCI archive or native success receipt."""
    directory = tmp_path / "si9b-nohc-causal-00000000"
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    archive, receipt = directory / "variant.tar", directory / "VARIANT.json"
    payload = b"public output-custody fixture, not an image\n"
    archive.write_bytes(payload)
    archive.chmod(0o600)
    info = archive.stat()
    result: dict[str, Any] = {
        "format": "TEST_ONLY_PUBLIC_BYTES",
        "archive_sha256": hashlib.sha256(payload).hexdigest(),
        "archive_bytes": len(payload),
        "output_identity": [info.st_dev, info.st_ino, info.st_mode, info.st_nlink],
    }
    receipt.write_bytes(json.dumps(result, sort_keys=True, indent=2).encode("utf-8") + b"\n")
    receipt.chmod(0o600)
    timer = control._timer(control.DERIVATIVE_SECONDS)
    held = control._DerivativeFiles(timer)
    try:
        parent = held.open(str(directory), directory=True)
        fds = (parent, held.open("variant.tar", parent), held.open("VARIANT.json", parent))
        yield held, fds, result, directory
    finally:
        control._retire((*held.fds, timer), 0, reaped=True)


@pytest.mark.skipif(not hasattr(os, "timerfd_create"), reason="Linux timerfd")
def test_derivative_output_reads_actual_held_bytes_and_receipt(
    actual_derivative_output: tuple[
        control._DerivativeFiles, tuple[int, int, int], dict[str, Any], Path
    ],
) -> None:
    held, fds, result, directory = actual_derivative_output
    observed = control._derivative_output_data(held, fds, result)
    assert (
        observed["archive_sha256"]
        == hashlib.sha256((directory / "variant.tar").read_bytes()).hexdigest()
    )
    assert (
        observed["receipt_sha256"]
        == hashlib.sha256((directory / "VARIANT.json").read_bytes()).hexdigest()
    )
    assert observed["archive_id9"] == control._derivative_id(os.fstat(fds[1]))
    assert observed["receipt_id9"] == control._derivative_id(os.fstat(fds[2]))
    assert observed["archive_bytes"] == result["archive_bytes"]
    assert set(directory.iterdir()) == {directory / "variant.tar", directory / "VARIANT.json"}
    # The actual wrapper still admits only real root ownership; no uid facts are substituted.
    data_fd = held.open(str(directory.parent), directory=True, count=5)
    context = {"destination": str(directory)}
    if os.getuid() == 0 and os.getgid() == 0:
        assert control._derivative_output(held, data_fd, context, result) == observed
    else:
        with pytest.raises(control.ControlError):
            control._derivative_output(held, data_fd, context, result)


@pytest.mark.skipif(not hasattr(os, "timerfd_create"), reason="Linux timerfd")
@pytest.mark.parametrize(
    "change", ["archive_hash", "archive_size", "inode", "receipt", "extra", "hardlink"]
)
def test_derivative_output_refuses_actual_custody_or_receipt_change(
    actual_derivative_output: tuple[
        control._DerivativeFiles, tuple[int, int, int], dict[str, Any], Path
    ],
    change: str,
) -> None:
    held, fds, result, directory = actual_derivative_output
    if change == "archive_hash":
        result["archive_sha256"] = "0" * 64
    elif change == "archive_size":
        result["archive_bytes"] += 1
    elif change == "inode":
        result["output_identity"][1] += 1
    elif change == "receipt":
        (directory / "VARIANT.json").write_bytes(b"changed receipt\n")
    elif change == "extra":
        (directory / "foreign").write_bytes(b"unowned")
    else:
        os.link(directory / "variant.tar", directory.parent / "retained-hardlink")
    with pytest.raises(control.ControlError):
        control._derivative_output_data(held, fds, result)
    assert (directory / "variant.tar").exists()
    assert (directory / "VARIANT.json").exists()


@pytest.mark.skipif(not hasattr(os, "timerfd_create"), reason="Linux timerfd")
def test_derivative_output_rejects_replacement_after_actual_hash(
    actual_derivative_output: tuple[
        control._DerivativeFiles, tuple[int, int, int], dict[str, Any], Path
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    held, fds, result, directory = actual_derivative_output
    original_hash = control._derivative_hash
    replaced = False

    def observed_hash(fd: int, timer: int, limit: int) -> tuple[str, int]:
        nonlocal replaced
        value = original_hash(fd, timer, limit)
        if fd == fds[1]:
            assert not replaced
            replaced = True
            archive = directory / "variant.tar"
            saved = directory.parent / "original-archive"
            archive.rename(saved)
            archive.write_bytes(saved.read_bytes())
            archive.chmod(0o600)
        return value

    monkeypatch.setattr(control, "_derivative_hash", observed_hash)
    with pytest.raises(control.ControlError):
        control._derivative_output_data(held, fds, result)
    assert replaced
    assert (directory.parent / "original-archive").exists()
    assert (directory / "variant.tar").exists()


@pytest.mark.skipif(not hasattr(os, "timerfd_create"), reason="Linux timerfd")
@pytest.mark.parametrize("expire", [False, True])
def test_derivative_terminal_decision_follows_actual_non_timer_closes(
    monkeypatch: pytest.MonkeyPatch, expire: bool
) -> None:
    timer = control._timer(control.DERIVATIVE_SECONDS)
    reader, writer = os.pipe2(os.O_CLOEXEC)
    original_close = os.close
    calls: list[int] = []

    def observed_close(fd: int) -> None:
        calls.append(fd)
        if fd != timer:
            os.fstat(timer)  # SAME actual timer stays open throughout non-timer retirement.
        if fd == reader and expire:
            os.timerfd_settime_ns(timer, initial=1, interval=0)
            assert select.select([timer], [], [], 2)[0] == [timer]
        original_close(fd)

    with monkeypatch.context() as scoped:
        scoped.setattr(os, "close", observed_close)
        if expire:
            with pytest.raises(control.ControlError, match="RETIREMENT_UNCONFIRMED"):
                control._derivative_retire((reader, writer), 0, reaped=True, timer=timer)
        else:
            elapsed = control._derivative_retire((reader, writer), 0, reaped=True, timer=timer)
            assert 0 <= elapsed < control.DERIVATIVE_SECONDS * 1_000_000_000
    assert calls == [reader, writer, timer]
    for fd in (reader, writer, timer):
        with pytest.raises(OSError, match="Bad file descriptor") as closed:
            os.fstat(fd)
        assert closed.value.errno == errno.EBADF


@pytest.mark.skipif(not hasattr(os, "timerfd_create"), reason="Linux timerfd")
@pytest.mark.parametrize("body_fails", [False, True])
@pytest.mark.parametrize("close_at", ["reader", "timer"])
def test_derivative_cleanup_failure_preserves_original_error_and_never_retries(
    monkeypatch: pytest.MonkeyPatch, body_fails: bool, close_at: str
) -> None:
    timer = control._timer(control.DERIVATIVE_SECONDS)
    reader, writer = os.pipe2(os.O_CLOEXEC)
    original_close = os.close
    original_error = ValueError("original derivative body failure")
    calls: list[int] = []

    def ambiguous_close(fd: int) -> None:
        calls.append(fd)
        original_close(fd)
        if fd == (reader if close_at == "reader" else timer):
            raise OSError(errno.EIO, "injected failure after actual owned close")

    def owner() -> None:
        try:
            if body_fails:
                raise original_error
        finally:
            control._derivative_retire((reader, writer), 0, reaped=True, timer=timer)

    with monkeypatch.context() as scoped:
        scoped.setattr(os, "close", ambiguous_close)
        with pytest.raises((ValueError, control.ControlError)) as failed:
            owner()
    if body_fails:
        assert failed.value is original_error
    else:
        assert isinstance(failed.value, control.ControlError)
    assert any("SI9B_DERIVATIVE_CLEANUP_DEBT" in note for note in failed.value.__notes__)
    assert failed.value.__cause__ is not None
    assert calls == [reader, writer, timer]
    for fd in (reader, writer, timer):
        with pytest.raises(OSError, match="Bad file descriptor") as closed:
            os.fstat(fd)
        assert closed.value.errno == errno.EBADF


@pytest.mark.skipif(not hasattr(os, "timerfd_create"), reason="Linux timerfd")
def test_derivative_failed_body_retires_actual_original_child() -> None:
    timer = control._timer(control.DERIVATIVE_SECONDS)
    pid = os.fork()
    if pid == 0:
        os._exit(7)
    original = ValueError("owned child body failed")

    def failed_owner() -> None:
        try:
            raise original
        finally:
            control._derivative_retire((), pid, reaped=False, timer=timer)

    with pytest.raises(ValueError, match="owned child body failed") as failed:
        failed_owner()
    assert failed.value is original
    with pytest.raises(ChildProcessError):
        os.waitpid(pid, os.WNOHANG)
    with pytest.raises(OSError, match="Bad file descriptor") as closed:
        os.fstat(timer)
    assert closed.value.errno == errno.EBADF


def test_linux_si9_root_control_pins_its_subject_constants() -> None:
    assert control.ADV12_LAYOUT == "adv12"
    assert control.ADV12_LAYOUT_FORMAT == "linux-gate.role-adv12-layout.v1"
    assert (
        frozenset(
            {
                "LAYOUT",
                "LAYOUT_IDENTITY",
                "Path",
                "ROOT",
                "__builtins__",
                "ctypes",
                "errno",
                "importlib",
                "json",
                "os",
                "select",
                "signal",
                "stat",
                "sys",
                "types",
            }
        )
        == control.ADV12_NAMESPACE
    )
    assert control.ADV12_NATIVE_ASSERTIONS == 53
    assert (
        control.ADV12_ORACLE_AST_SHA256
        == "5ffba11f61fba8d0727480fdf39aa2572836665598b3418df3cf070e5ec051a0"
    )
    assert (
        frozenset(
            {
                "_adv12_absent",
                "_adv12_bench",
                "_adv12_bytes",
                "_adv12_caps",
                "_adv12_custody",
                "_adv12_dac_bits",
                "_adv12_descriptors",
                "_adv12_drain",
                "_adv12_drop_dac",
                "_adv12_entries",
                "_adv12_exec",
                "_adv12_failed",
                "_adv12_fd7",
                "_adv12_image",
                "_adv12_mkdir",
                "_adv12_mounts",
                "_adv12_observe",
                "_adv12_open",
                "_adv12_owner",
                "_adv12_parent",
                "_adv12_paths",
                "_adv12_public",
                "_adv12_recorder",
                "_adv12_retire",
                "_adv12_sbgk",
                "_adv12_stat",
                "_adv12_step",
                "_adv12_unwind",
                "_root_adv12_controls",
            }
        )
        == control.ADV12_ORACLE_NAMES
    )
    assert control.ADV12_SOURCE == "tests/unit/deploy/test_si9_native_controls.py"
    assert control.CASE == "si9-fd3"
    assert control.DERIVATIVE_CASE == "si9b-nohc-build"
    assert control.DERIVATIVE_FORMAT == "linux-gate.root-control.si9b-nohc-build.v1"
    assert control.DERIVATIVE_INPUT_FORMAT == "linux-gate.si9b-image-derivative-inputs.v1"
    assert control.DERIVATIVE_PARENT_BYTES == 168741376
    assert (
        control.DERIVATIVE_PARENT_SHA256
        == "9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c"
    )
    assert control.DERIVATIVE_QUALIFICATION == "NATIVE_IMAGE_DERIVATIVE_DATA_ONLY"
    assert control.DERIVATIVE_SECONDS == 600
    assert control.DERIVATIVE_SOURCE_NAMES == (
        "scripts/deploy/build_si9b_no_healthcheck.py",
        "scripts/container_checks.py",
        "scripts/router_test_image.py",
        "scripts/deploy/build_image_context.py",
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
    )
    assert (
        control.METADATA_ORACLE_AST_SHA256
        == "c85cfddc36f2186cb0f9efe60008c1cbf85cc9c6ed5a179d2ab13b8000d0e538"
    )
    assert (
        control.ROLE_ORACLE_AST_SHA256
        == "47d167bf0bb6e7627a649dddf55a26d61a64c9144e4915cc2d128e6b016256fd"
    )
    assert control.ROLE_UID == 1010
    assert control.ROUTE_B_DATA_PINS == {
        "w_bound": "KEY_MISSING",
        "import_line": "entries: 0",
        "sockets": {"link-attest": "attest.sock", "link-sbox": "sbox.sock"},
        "post_init_state": ["backup", "sbox.db", "vault.lock", "vault.tv1", "vault.tv1.prev"],
        "post_serve_state": [
            "backup",
            "journal",
            "sbox.db",
            "stars.db",
            "stars.db-shm",
            "stars.db-wal",
            "vault.lock",
            "vault.tv1",
            "vault.tv1.prev",
        ],
    }
    assert control.ROUTE_B_KAT == (
        "tests/fixtures/vault/linux_vault_v1.json",
        "e96062b023ee2f976f43f5dd4fd906833ed610d29945b494761d192d5f4b8447",
    )
    assert (
        frozenset(
            {"Path", "ROOT", "__builtins__", "hashlib", "json", "os", "re", "stat", "sys", "time"}
        )
        == control.ROUTE_B_NAMESPACE
    )
    assert control.ROUTE_B_NATIVE_ASSERTIONS == 135
    assert (
        control.ROUTE_B_ORACLE_AST_SHA256
        == "70b99d093c8a77e5de3b569a56967779d326575c9141ac0cc14b69b676c64257"
    )
    assert (
        frozenset(
            {
                "_root_si9b_observe",
                "_root_si9b_prepare",
                "_root_si9b_retire",
                "_si9b_acceptance",
                "_si9b_acceptance_document",
                "_si9b_accepted_capture",
                "_si9b_accepted_kits",
                "_si9b_capture_ids",
                "_si9b_classify",
                "_si9b_cleanup_binding",
                "_si9b_dir",
                "_si9b_emit",
                "_si9b_entries",
                "_si9b_failure",
                "_si9b_gather",
                "_si9b_hash",
                "_si9b_o6_foreign",
                "_si9b_opaque_census",
                "_si9b_owned",
                "_si9b_pre_u2_foreign",
                "_si9b_prepare",
                "_si9b_public",
                "_si9b_remove",
                "_si9b_retire",
                "_si9b_stat",
                "_si9b_tables",
                "_si9b_transfer_foreign",
            }
        )
        == control.ROUTE_B_ORACLE_NAMES
    )
    assert {
        "si9b-prepare": frozenset({"PREPARED", "SI9B_PREPARE_REFUSED"}),
        "si9b-observe": frozenset({"OBSERVED", "SI9B_STATE_UNCLASSIFIED"}),
        "si9b-retire": frozenset({"RETIRED", "SI9B_RETIRE_REFUSED", "SI9B_RETIRE_RETAINED"}),
    } == control.ROUTE_B_OUTCOMES
    assert control.ROUTE_B_RECEIPT_FORMAT == "linux-gate.si9b-receipt.v1"
    assert control.ROUTE_B_RECEIPT_LIMIT == 262144
    assert control.ROUTE_B_SOURCE == "tests/unit/deploy/test_si9_route_b_controls.py"
    assert (
        frozenset(
            {
                1010,
                1011,
                1012,
                1013,
                1201,
                1202,
                1203,
                1204,
                1205,
                1206,
                1210,
                1221,
                1222,
                1223,
                1224,
                1225,
                1226,
            }
        )
        == control.ADV12_UIDS
    )
    assert (
        frozenset(
            {
                "deploy/router/Dockerfile",
                "deploy/router/adv12_keyowner.py",
                "deploy/router/adv12_pins.py",
                "deploy/router/brain_account_homes.py",
                "deploy/router/brain_account_operations.py",
                "deploy/router/brain_cli_install.py",
                "deploy/router/brain_clock_probe.py",
                "deploy/router/brain_release.py",
                "deploy/router/brain_root_policy.py",
                "deploy/router/brain_runtime_policy.py",
                "deploy/router/brain_spawn_helper.py",
                "deploy/router/brain_startup.py",
                "deploy/router/brain_startup_coordinator.py",
                "deploy/router/portal_tls.py",
                "deploy/router/release_manifest.py",
                "deploy/router/safebox_state.py",
                "deploy/router/safebox_tls.py",
                "deploy/router/safebox_web.py",
                "deploy/router/sbox_release.py",
                "deploy/router/sbox_tls_control.py",
                "deploy/router/supervisor.py",
                "deploy/router/supervisor_image.py",
                "deploy/router/trader_release.py",
                "deps/locks/safebox.lock",
                "scripts/deploy/build_sbox_bootstrap.py",
                "scripts/linux_gate.py",
                "scripts/linux_si9_root_control.py",
                "src/trader_safebox/__init__.py",
                "src/trader_safebox/bootstrap.py",
                "src/trader_safebox/data/MANIFEST.toml",
                "src/trader_safebox/sbx.py",
                "tests/fixtures/vault/linux_vault_v1.json",
                "tests/unit/deploy/test_safebox_role.py",
                "tests/unit/deploy/test_si9_native_controls.py",
            }
        )
        == control.ROLE_REQUIRED_SOURCE
    )


=======
>>>>>>> 52bf72685b20c5be6a90872b6d5e046986bd32c3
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
