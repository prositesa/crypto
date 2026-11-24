"""Native current-UID children; parser DATA never proves proc custody or Root.

The native cases use actual fork, pidfd, proc, and WNOWAIT. Availability seams
only remove evidence from real processes. No fake PID/stat/UID or privileged
positive is supplied, and no ordinary case claims Root or target acceptance.
"""

# ruff: noqa: INP001 -- Existing standalone deploy test namespace.
from __future__ import annotations

import errno
import os
import select
import signal
import sys
import threading
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from deploy.router import supervisor as kernel

if TYPE_CHECKING:
    from collections.abc import Iterator


@contextmanager
def _child(*, zombie: bool = False, new_session: bool = False) -> Iterator[tuple[int, int]]:
    """One actual native owned child; the test parent alone consumes its wait."""
    assert sys.platform == "linux", "This product witness requires native Linux"
    ready_read, ready_write = os.pipe2(os.O_CLOEXEC)
    release_read, release_write = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        try:
            os.close(ready_read)
            os.close(release_write)
            if new_session:
                os.setsid()
            os.write(ready_write, b"A")
            if not zombie:
                os.read(release_read, 1)
        finally:
            os._exit(0)
    descriptor = -1
    os.close(ready_write)
    os.close(release_read)
    try:
        descriptor = os.pidfd_open(pid)
        assert select.select([ready_read], [], [], 3)[0]
        assert os.read(ready_read, 2) == b"A"
        if zombie:
            assert select.select([descriptor], [], [], 3)[0]
        yield pid, descriptor
    finally:
        os.close(ready_read)
        os.close(release_write)
        if descriptor >= 0:
            with suppress(ProcessLookupError):
                signal.pidfd_send_signal(descriptor, signal.SIGKILL)
        try:
            assert os.waitpid(pid, 0)[0] == pid
        finally:
            if descriptor >= 0:
                os.close(descriptor)


def _mounts(*, options: bytes = b"rw", extra: bytes = b"") -> bytes:
    """Synthetic mount metadata for the pure decoder, not a native view."""
    return (
        b"42 1 0:17 / /proc rw,nosuid,nodev,noexec,relatime - proc proc " + options + b"\n" + extra
    )


def _status(*, pid: bytes = b"23", namespace: bytes = b"23") -> bytes:
    return (
        b"Tgid:\t"
        + pid
        + b"\nPid:\t"
        + pid
        + b"\nNStgid:\t"
        + namespace
        + b"\nNSpid:\t"
        + namespace
        + b"\n"
    )


def _stat(pid: int, parent: int, group: int, session: int) -> bytes:
    # comm includes whitespace, a newline and an embedded closing parenthesis.
    fields = [b"S", str(parent).encode(), str(group).encode(), str(session).encode()]
    fields.extend([b"0"] * 15)
    fields.append(b"1234")
    return str(pid).encode() + b" (opaque ) \xff\nname) " + b" ".join(fields) + b"\n"


def test_native_live_child_is_in_complete_census_without_consuming_ownership() -> None:
    with _child() as (pid, descriptor):
        before = kernel._proc_group_record(pid)
        children = kernel._native_children()
        assert children[pid] == before
        assert before[:3] == (os.getpid(), os.getpgid(pid), os.getsid(pid))
        assert before[3] > 0
        assert not select.select([descriptor], [], [], 0)[0]
        assert os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None


def test_native_zombie_stays_visible_and_unreaped_after_census() -> None:
    with _child(zombie=True) as (pid, descriptor):
        before = os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        assert before is not None
        assert before.si_pid == pid
        children = kernel._native_children()
        assert children[pid] == kernel._proc_group_record(pid)
        after = os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        assert after is not None
        assert after.si_pid == pid
        assert after.si_code == before.si_code == os.CLD_EXITED
        assert after.si_status == before.si_status == 0
        assert select.select([descriptor], [], [], 0)[0] == [descriptor]


def test_actual_group_capture_keeps_held_leader_and_unrelated_child_ownership() -> None:
    group = kernel._HelperGroup()
    try:
        with _child() as (unrelated, unrelated_fd):
            with _child(zombie=True, new_session=True) as (leader, _leader_fd):
                group.birth(leader)
                group.bind()
                assert group.observe_terminal() is True
                census = group.capture()
                assert census[leader][1:3] == (leader, leader)
                assert census[unrelated][1:3] != (leader, leader)
                assert group.members == {}
                assert os.waitid(os.P_PID, leader, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
                assert not select.select([unrelated_fd], [], [], 0)[0]
            # The fixture's actual waitpid consumed exactly this owned leader.
            group.consumed(leader)
            group.close()
            assert group.pidfd is None
            assert os.waitid(os.P_PID, unrelated, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
    finally:
        # On an assertion failure this only closes the fixture-owned descriptor;
        # it does not manufacture a successful Group cleanup receipt.
        if group.pidfd is not None:
            os.close(group.pidfd)


def test_native_child_created_by_another_thread_has_process_wide_wait_ownership() -> None:
    """Actual posix_spawn from a thread; no single-thread admission assumption."""
    read_end, write_end = os.pipe2(os.O_CLOEXEC)
    spawned: list[int] = []

    def spawn() -> None:
        spawned.append(
            os.posix_spawn(
                sys.executable,
                (sys.executable, "-I", "-B", "-c", "import os; os.read(0, 1)"),
                {},
                file_actions=[(os.POSIX_SPAWN_DUP2, read_end, 0)],
            )
        )

    worker = threading.Thread(target=spawn)
    descriptor = -1
    try:
        worker.start()
        worker.join(3)
        assert not worker.is_alive()
        assert len(spawned) == 1
        pid = spawned[0]
        descriptor = os.pidfd_open(pid)
        children = kernel._native_children()
        assert children[pid][0] == os.getpid()
        assert kernel._proc_not_owned(pid) is False
    finally:
        os.close(read_end)
        os.close(write_end)
        if descriptor >= 0:
            with suppress(ProcessLookupError):
                signal.pidfd_send_signal(descriptor, signal.SIGKILL)
        if spawned:
            os.waitpid(spawned[0], 0)
        if descriptor >= 0:
            os.close(descriptor)


@pytest.mark.parametrize("failure", [errno.ENOENT, errno.ESRCH, errno.EACCES])
@pytest.mark.parametrize("zombie", [False, True])
def test_real_owned_child_missing_or_denied_metadata_is_held(
    monkeypatch: pytest.MonkeyPatch, failure: int, zombie: bool
) -> None:
    with _child(zombie=zombie) as (pid, _descriptor):
        actual_read = kernel._ProcCensus._read

        def unavailable(
            view: kernel._ProcCensus, relative: str, limit: int
        ) -> tuple[bytes, kernel._ProcIdentity]:
            if relative == f"{pid}/stat":
                raise OSError(failure, "Synthetic evidence unavailability only")
            return actual_read(view, relative, limit)

        monkeypatch.setattr(kernel._ProcCensus, "_read", unavailable)
        with pytest.raises(kernel.SupervisorError, match="candidate metadata unavailable"):
            kernel._native_children()
        assert kernel._proc_not_owned(pid) is False


def test_only_native_echild_can_exclude_a_vanished_process() -> None:
    with _child() as (pid, _descriptor):
        assert kernel._proc_not_owned(pid) is False
    assert kernel._proc_not_owned(pid) is True


def test_opaque_comm_and_ppid_first_do_not_reject_unrelated_kernel_group_zero() -> None:
    raw = _stat(23, 0, 0, 0)
    assert kernel._proc_parent(23, raw) == 0
    with pytest.raises(kernel.SupervisorError, match="identity refused"):
        kernel._proc_decode_record(23, raw)
    raw = _stat(23, 17, 18, 19)
    assert kernel._proc_parent(23, raw) == 17
    assert kernel._proc_decode_record(23, raw) == (17, 18, 19, 1234)


@pytest.mark.parametrize(
    "raw",
    [b"", b"23 (bad) S ?\n", b"24 (wrong) S 1\n", b"23 (incomplete) S\n", b"23 (bad) S 1"],
)
def test_malformed_parent_metadata_is_held(raw: bytes) -> None:
    with pytest.raises(kernel.SupervisorError):
        kernel._proc_parent(23, raw)


@pytest.mark.parametrize("options", [b"rw", b"ro,hidepid=0", b"rw,hidepid=off,gid=1000"])
def test_pure_mount_data_accepts_only_explicit_unfiltered_shape(options: bytes) -> None:
    kernel._proc_complete_mount(_mounts(options=options), 42, os.makedev(0, 17))


@pytest.mark.parametrize(
    "options",
    [
        b"rw,hidepid=1",
        b"rw,hidepid=2",
        b"rw,hidepid=4",
        b"rw,hidepid=invisible",
        b"rw,hidepid=",
        b"rw,hidepid=0,hidepid=off",
        b"rw,subset=pid",
        b"rw,unknown=0",
        b"rw,gid=unknown",
        b"rw,,noexec",
    ],
)
def test_hidden_or_unknown_mount_visibility_data_is_held(options: bytes) -> None:
    with pytest.raises(kernel.SupervisorError):
        kernel._proc_complete_mount(_mounts(options=options), 42, os.makedev(0, 17))


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"garbage\n",
        _mounts().replace(b"/ /proc", b"/partial /proc"),
        _mounts().replace(b" /proc ", b" /other "),
        _mounts().replace(b"0:17", b"0:18"),
        _mounts().replace(b"- proc proc", b"- tmpfs proc"),
        _mounts().replace(b"42 1", b"43 1"),
        _mounts(extra=_mounts()),
        _mounts(extra=b"43 1 0:17 / /proc rw - proc proc rw\n"),
        _mounts(extra=b"43 42 0:17 /1 /proc/1 rw - proc proc rw\n"),
        _mounts(extra=b"43 42 0:17 /1/stat /proc/1/stat rw - proc proc rw\n"),
        _mounts(extra=b"43 42 0:17 /self /proc/self rw - proc proc rw\n"),
        _mounts(extra=b"43 42 0:17 /self /proc/thread-self/status rw - proc proc rw\n"),
    ],
)
def test_incomplete_masked_or_ambiguous_mount_data_is_held(raw: bytes) -> None:
    with pytest.raises(kernel.SupervisorError):
        kernel._proc_complete_mount(raw, 42, os.makedev(0, 17))


def test_unrelated_standard_proc_masks_do_not_hide_process_census() -> None:
    raw = _mounts(extra=b"43 42 0:18 / /proc/sys ro - proc proc ro\n")
    kernel._proc_complete_mount(raw, 42, os.makedev(0, 17))


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        _status(pid=b"24"),
        _status(namespace=b"100 23"),
        _status().replace(b"NSpid:", b"Other:"),
        _status() + b"NSpid:\t23\n",
        _status(namespace=b"23 23"),
        _status(namespace=b"023"),
        _status(namespace=b"unknown"),
    ],
)
def test_unknown_wrong_or_ancestor_namespace_data_is_held(raw: bytes) -> None:
    with pytest.raises(kernel.SupervisorError):
        kernel._proc_namespace(raw, 23)


def test_namespace_data_has_no_single_thread_admission_limit() -> None:
    kernel._proc_namespace(_status() + b"Threads:\t8\n", 23)


@pytest.mark.parametrize(
    "raw", [b"", b"mnt_id:\t0\n", b"mnt_id:\t?\n", b"mnt_id:\t42\nmnt_id:\t42\n"]
)
def test_missing_or_ambiguous_native_mount_id_data_is_held(raw: bytes) -> None:
    with pytest.raises(kernel.SupervisorError):
        kernel._proc_mount_id(raw)


def test_fixed_proc_self_mismatch_refuses_instead_of_empty_census(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actual_readlink = os.readlink

    def mismatch(path: str, *, dir_fd: int | None = None) -> str:
        if path == "self":
            return "0"  # A negative unavailable/wrong-view input, never authority.
        return actual_readlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, "readlink", mismatch)
    with pytest.raises(kernel.SupervisorError, match="self link differs"):
        kernel._native_children()


def test_native_interface_unavailable_is_held_and_owned_fds_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = set(Path("/proc/self/fd").iterdir())

    def unavailable(_root: int, _relative: str, _flags: int) -> int:
        raise OSError(errno.ENOSYS, "Synthetic missing native interface only")

    monkeypatch.setattr(kernel, "_proc_open_beneath", unavailable)
    with pytest.raises(kernel.SupervisorError, match="native evidence unavailable"):
        kernel._native_children()
    assert set(Path("/proc/self/fd").iterdir()) == before


def test_denied_proc_namespace_read_cannot_be_reported_as_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actual_read = kernel._ProcCensus._read

    def unavailable(
        view: kernel._ProcCensus, relative: str, limit: int
    ) -> tuple[bytes, kernel._ProcIdentity]:
        if relative == f"{os.getpid()}/status":
            raise PermissionError(errno.EACCES, "Synthetic namespace evidence denial")
        return actual_read(view, relative, limit)

    monkeypatch.setattr(kernel._ProcCensus, "_read", unavailable)
    with pytest.raises(kernel.SupervisorError, match="native evidence unavailable"):
        kernel._native_children()


def test_missing_actual_proc_fd_mount_evidence_is_held(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actual_read = kernel._ProcCensus._read

    def unavailable(
        view: kernel._ProcCensus, relative: str, limit: int
    ) -> tuple[bytes, kernel._ProcIdentity]:
        if relative == f"{os.getpid()}/fdinfo/{view.fd}":
            raise FileNotFoundError(errno.ENOENT, "Synthetic missing mount correlation evidence")
        return actual_read(view, relative, limit)

    monkeypatch.setattr(kernel._ProcCensus, "_read", unavailable)
    with pytest.raises(kernel.SupervisorError, match="native evidence unavailable"):
        kernel._native_children()


def test_real_non_proc_filesystem_cannot_supply_proc_authority(tmp_path: Path) -> None:
    descriptor = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with pytest.raises(kernel.SupervisorError, match="requires native procfs"):
            kernel._proc_native_fs(descriptor)
    finally:
        os.close(descriptor)


def test_native_beneath_open_refuses_actual_symlink(tmp_path: Path) -> None:
    (tmp_path / "target").write_bytes(b"Synthetic test DATA, not proc metadata")
    (tmp_path / "link").symlink_to("target")
    descriptor = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with pytest.raises(OSError, match="native open refused") as caught:
            kernel._proc_open_beneath(descriptor, "link", os.O_RDONLY)
        assert caught.value.errno == errno.ELOOP
    finally:
        os.close(descriptor)


@pytest.mark.parametrize(
    "relative",
    [
        "23/environ",
        "23/cmdline",
        "23/mem",
        "23/fd/8",
        "24/status",
        "24/mountinfo",
        "23/fdinfo/9",
        "self/stat",
        "thread-self/status",
        "23/../23/stat",
        "/23/stat",
        "023/stat",
        "0/stat",
        "2147483648/stat",
        "23/task/23/children",
        "23/credentials",
    ],
)
def test_metadata_vocabulary_cannot_read_arbitrary_proc_paths(relative: str) -> None:
    with pytest.raises(kernel.SupervisorError, match="metadata path refused"):
        kernel._proc_fixed_limit(relative, 23, 8)


def test_native_reader_rejects_unknown_path_and_bound_before_any_descendant_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    view = kernel._ProcCensus()
    try:

        def forbidden(_root: int, _relative: str, _flags: int) -> int:
            pytest.fail("A closed-path refusal must precede any descendant open")

        monkeypatch.setattr(kernel, "_proc_open_beneath", forbidden)
        with pytest.raises(kernel.SupervisorError, match="metadata path refused"):
            view._read(f"{os.getpid()}/environ", kernel.READ_BYTES)
        with pytest.raises(kernel.SupervisorError, match="metadata bound refused"):
            view._read(f"{os.getpid()}/stat", kernel.READ_BYTES)
    finally:
        view.close()


@pytest.mark.parametrize("error_number", [None, errno.EACCES, errno.EINTR])
def test_unknown_childprocesserror_is_not_a_disappearance_proof(
    monkeypatch: pytest.MonkeyPatch, error_number: int | None
) -> None:
    def unknown(_kind: int, _pid: int, _flags: int) -> None:
        raise ChildProcessError(error_number, "Synthetic ownership evidence unavailable")

    monkeypatch.setattr(os, "waitid", unknown)
    with pytest.raises(kernel.SupervisorError, match="ownership unknown"):
        kernel._proc_not_owned(os.getpid())
