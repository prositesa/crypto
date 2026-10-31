"""UNBOUND CLOCK primitive Root driver. ROOT only, no daemon/P0 acceptance."""

from __future__ import annotations
import stat
import errno
import hashlib
import json
import os
import runpy
import select
import signal
import sys
import time
from pathlib import Path

BINDING = None
WORK = Path("/work")
MANIFEST = Path("/root-clock-frozen-manifest.json")
STAGED = Path("/usr/local/lib/trader-vps/brain_startup_coordinator.py")
FILES = None
CONTROLS = [
    (
        "tests/unit/deploy/test_brain_status_cancel_native.py",
        "_native_status_cancel_retention_control",
    )
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def root_identity():
    raw = Path("/proc/self/status").read_bytes()
    assert len(raw) <= 65536
    fields = {
        line.split(":", 1)[0]: line.split(":", 1)[1].strip()
        for line in raw.decode("ascii").splitlines()
        if ":" in line
    }
    assert os.getresuid() == os.getresgid() == (0, 0, 0)
    assert fields["CapEff"] == fields["CapBnd"] == "00000000a80425fb"
    return {
        "pid": os.getpid(),
        "uid": list(os.getresuid()),
        "gid": list(os.getresgid()),
        "cap_eff": fields["CapEff"],
        "cap_bnd": fields["CapBnd"],
    }


def children():
    raw = Path(f"/proc/self/task/{os.getpid()}/children").read_bytes()
    assert len(raw) <= 4096
    return [int(value) for value in raw.split()]


def no_waitable_children():
    try:
        os.waitpid(-1, os.WNOHANG)
    except ChildProcessError:
        return
    raise AssertionError("OWNED_CHILD_REMAINS")


def descriptors():
    result = {}
    vanished = []
    names = os.listdir("/proc/self/fd")
    assert len(names) <= 1024
    for name in names:
        assert name.isascii() and name.isdecimal()
        descriptor = int(name)
        try:
            info = os.fstat(descriptor)
        except OSError as error:
            assert error.errno == errno.EBADF
            vanished.append(descriptor)
        else:
            result[name] = [
                info.st_dev,
                info.st_ino,
                info.st_mode,
                info.st_uid,
                info.st_gid,
                info.st_nlink,
                info.st_rdev,
            ]
    assert len(vanished) <= 1
    return result


def file_stamp(info):
    return [
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    ]


def _private_rootfs_view(path):
    descriptor = os.open("/proc/self/mountinfo", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    chunks = []
    total = 0
    try:
        while True:
            data = os.read(descriptor, 16384)
            if not data:
                break
            total += len(data)
            assert total <= 524288
            chunks.append(data)
    finally:
        os.close(descriptor)
    raw = b"".join(chunks)
    lines = raw.decode("utf-8").splitlines()
    assert len(lines) <= 4096
    wanted = str(path)
    candidates = []
    roots = []
    for line in lines:
        fields = line.split()
        assert len(fields) >= 10 and "-" in fields
        separator = fields.index("-")
        assert separator >= 6 and len(fields) >= separator + 4
        point = fields[4]
        if not (point == "/" or wanted == point or wanted.startswith(point.rstrip("/") + "/")):
            continue
        assert (
            fields[0].isascii()
            and fields[0].isdecimal()
            and fields[1].isascii()
            and fields[1].isdecimal()
        )
        assert len(fields[0]) <= 12 and len(fields[1]) <= 12 and (len(fields[2]) <= 32)
        assert point == "/"
        filesystem = fields[separator + 1]
        assert (
            0 < len(filesystem) <= 64
            and filesystem.isascii()
            and all((value.isalnum() or value in "._-" for value in filesystem))
        )
        assert fields[3].startswith("/")
        options = fields[5].split(",")
        assert "rw" in options and "ro" not in options
        record = {
            "mount_id": int(fields[0]),
            "parent_id": int(fields[1]),
            "device": fields[2],
            "root_path_sha256": hashlib.sha256(fields[3].encode("utf-8")).hexdigest(),
            "mountpoint": "/",
            "filesystem": filesystem,
            "writable": True,
        }
        candidates.append(record)
        if point == "/":
            roots.append(record)
    assert len(roots) == len(candidates) == 1 and roots[0] == candidates[0]
    root_stat = Path("/").lstat()
    path_stat = path.lstat()
    root_device = str(os.major(root_stat.st_dev)) + ":" + str(os.minor(root_stat.st_dev))
    assert roots[0]["device"] == root_device and path_stat.st_dev == root_stat.st_dev
    return {
        "root_mount": roots[0],
        "cover_mount": candidates[0],
        "root_st_dev": root_stat.st_dev,
        "path_st_dev": path_stat.st_dev,
        "same_root_mount": True,
        "raw_mountinfo_sha256": hashlib.sha256(raw).hexdigest(),
    }


def inventory(base):
    values = {}
    for path in base.rglob("*"):
        info = path.lstat()
        assert not path.is_symlink()
        assert stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)
        if stat.S_ISREG(info.st_mode):
            relative = path.relative_to(base).as_posix()
            values[relative] = digest(path)
        assert len(values) <= 10000
    return values


def processes():
    found = {}
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():
            continue
        try:
            raw = (path / "stat").read_bytes()
        except FileNotFoundError:
            continue
        assert len(raw) <= 65536
        found[path.name] = int(raw.rsplit(b") ", 1)[1].split()[19])
        assert len(found) <= 4096
    return found


def directory_stamp(info):
    return [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid]


def stage_coordinator():
    assert not STAGED.exists() and (not STAGED.is_symlink())
    made = []
    parent = Path("/")
    for name in STAGED.parent.parts[1:]:
        parent = parent / name
        try:
            before = parent.lstat()
        except FileNotFoundError:
            parent.mkdir(mode=493)
            before = parent.lstat()
            made.append((parent, directory_stamp(before)))
        assert stat.S_ISDIR(before.st_mode) and before.st_uid == before.st_gid == 0
        assert not before.st_mode & 18
    source = WORK / "deploy/router/brain_startup_coordinator.py"
    raw = source.read_bytes()
    assert (
        hashlib.sha256(raw).hexdigest()
        == BINDING["critical_pins"]["deploy/router/brain_startup_coordinator.py"]
    )
    writer = os.open(
        STAGED, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 384
    )
    try:
        os.fchmod(writer, 420)
        offset = 0
        while offset < len(raw):
            offset += os.write(writer, raw[offset:])
        os.fsync(writer)
        info = os.fstat(writer)
        assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 420
        assert info.st_uid == info.st_gid == 0 and info.st_nlink == 1
        assert info.st_dev == Path("/").lstat().st_dev
    finally:
        os.close(writer)
    descriptor = os.open(STAGED, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    expected = file_stamp(os.fstat(descriptor))
    assert file_stamp(STAGED.lstat()) == expected
    assert digest(STAGED) == hashlib.sha256(raw).hexdigest()
    directory = os.open(STAGED.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    return (descriptor, expected, made)


def stage_check(held):
    descriptor, expected, made = held
    assert file_stamp(os.fstat(descriptor)) == file_stamp(STAGED.lstat()) == expected
    assert digest(STAGED) == BINDING["critical_pins"]["deploy/router/brain_startup_coordinator.py"]
    for parent in [Path("/"), *reversed(STAGED.parent.parents), STAGED.parent]:
        info = parent.lstat()
        assert stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == 0
        assert not info.st_mode & 18
    for path, stamp in made:
        assert directory_stamp(path.lstat()) == stamp
    return {
        "path": str(STAGED),
        "stamp": expected,
        "sha256": digest(STAGED),
        "linux_native_rootfs": True,
        "read_only_held_descriptor": True,
        "filesystem_readonly": False,
    }


def stage_remove(held):
    descriptor, expected, made = held
    try:
        stage_check(held)
        STAGED.unlink()
        after = os.fstat(descriptor)
        assert after.st_nlink == 0
        assert file_stamp(after)[:5] == expected[:5]
        assert after.st_size == expected[6] and after.st_mtime_ns == expected[7]
        post_identity = file_stamp(after)
        data = os.pread(descriptor, expected[6] + 1, 0)
        assert len(data) == expected[6]
        assert (
            hashlib.sha256(data).hexdigest()
            == BINDING["critical_pins"]["deploy/router/brain_startup_coordinator.py"]
        )
        assert file_stamp(os.fstat(descriptor)) == post_identity
        assert not STAGED.exists() and (not STAGED.is_symlink())
        directory = os.open(
            STAGED.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        os.close(descriptor)
    for path, stamp in reversed(made):
        assert directory_stamp(path.lstat()) == stamp
        path.rmdir()
        assert not path.exists()
    return True


def loaded_sources():
    found = {}
    for module in tuple(sys.modules.values()):
        name = getattr(module, "__file__", None)
        if type(name) is not str:
            continue
        if name.startswith("/src/"):
            raise AssertionError("SOURCE_BIND_IMPORT_REFUSED")
        if name.startswith("/work/"):
            relative = Path(name).relative_to(WORK).as_posix()
            assert relative in FILES and digest(Path(name)) == FILES[relative]
            found[relative] = digest(Path(name))
        if name == str(STAGED):
            assert not STAGED.exists() and (not STAGED.is_symlink())
            found["FIXED_ROOT_COORDINATOR_REMOVED"] = True
    return found


def worker(path, function, close_fd):
    os.setsid()
    if close_fd >= 0:
        os.close(close_fd)
    assert sys.dont_write_bytecode and os.getpid() == os.getpgrp() == os.getsid(0)
    assert sys.gettrace() is None and sys.getprofile() is None
    namespace = runpy.run_path(str(WORK / path), run_name="clock_root_relay")
    control = namespace[function]
    assert control.__code__.co_filename == str(WORK / path)
    before = descriptors()
    root = root_identity()
    assert children() == []
    failure = None
    cleanup_error = None
    complete = False
    modules = {}
    try:
        control()
    except BaseException as error:
        failure = error
    try:
        assert children() == []
        no_waitable_children()
        after = descriptors()
        assert after == before
        assert root_identity() == root
        assert sys.gettrace() is None and sys.getprofile() is None
        modules = loaded_sources()
        assert path not in modules or modules[path] == FILES[path]
        complete = True
    except BaseException as error:
        cleanup_error = error
        after = descriptors()
    print(
        json.dumps(
            {
                "status": "CLOCK_PRIMITIVE_WORKER_FINAL",
                "function": function,
                "pid": os.getpid(),
                "session": os.getsid(0),
                "raw_function_returned": failure is None,
                "error_class": None if failure is None else type(failure).__name__,
                "cleanup_error_class": None
                if cleanup_error is None
                else type(cleanup_error).__name__,
                "fd_before": before,
                "fd_after": after,
                "children_after": children(),
                "root": root,
                "loaded_sources": modules,
                "cleanup_complete": complete,
                "wrapper_untraced": sys.gettrace() is None and sys.getprofile() is None,
            }
        ),
        flush=True,
    )
    if failure is not None:
        raise failure
    if cleanup_error is not None:
        raise cleanup_error


def run_control(path, function, stage_fd):
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
    pid = os.fork()
    if pid == 0:
        try:
            os.close(read_fd)
            os.set_blocking(write_fd, True)
            os.dup2(write_fd, 1)
            os.dup2(write_fd, 2)
            os.close(write_fd)
            worker(path, function, stage_fd)
        except BaseException as error:
            print(
                json.dumps(
                    {
                        "status": "CLOCK_PRIMITIVE_WORKER_ERROR",
                        "function": function,
                        "error_class": type(error).__name__,
                    }
                ),
                flush=True,
            )
            os._exit(1)
        os._exit(0)
    os.close(write_fd)
    pidfd = os.pidfd_open(pid)
    raw = bytearray()
    eof = False
    status = None
    deadline = time.monotonic() + 45
    try:
        while not eof or os.waitid(os.P_PIDFD, pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:
            if time.monotonic() >= deadline:
                signal.pidfd_send_signal(pidfd, signal.SIGKILL)
                raise RuntimeError("CLOCK_PRIMITIVE_WORKER_TIMEOUT")
            if not eof and select.select([read_fd], [], [], 0.01)[0]:
                part = os.read(read_fd, 8192)
                if not part:
                    eof = True
                raw.extend(part)
                assert len(raw) <= 131072
            elif eof:
                select.select([], [], [], 0.001)
        actual, status = os.waitpid(pid, 0)
        assert actual == pid
    finally:
        if status is None:
            try:
                signal.pidfd_send_signal(pidfd, signal.SIGKILL)
            except ProcessLookupError:
                pass
            limit = time.monotonic() + 5
            while os.waitid(os.P_PIDFD, pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:
                assert time.monotonic() < limit
                select.select([], [], [], 0.001)
            os.waitpid(pid, 0)
        os.close(pidfd)
        os.close(read_fd)
    text = raw.decode("utf-8", errors="strict")
    rows = [json.loads(line) for line in text.splitlines()]
    assert all((type(row) is dict for row in rows))
    finals = [row for row in rows if row.get("status") == "CLOCK_PRIMITIVE_WORKER_FINAL"]
    for row in rows:
        print(json.dumps(row), flush=True)
    assert status in (0, 256) and eof and (len(finals) == 1)
    assert finals[0]["pid"] == finals[0]["session"] == pid
    assert finals[0]["function"] == function and finals[0]["cleanup_complete"]
    assert finals[0]["raw_function_returned"] is (status == 0)
    assert finals[0]["wrapper_untraced"] is True
    assert finals[0]["cleanup_error_class"] is None
    return {
        "function": function,
        "worker_pid": pid,
        "native_wait_status": status,
        "eof": eof,
        "pidfd_owned_and_closed": True,
        "reaped": True,
    }


def closed_hook(_kind, error, _traceback):
    print(
        json.dumps(
            {
                "status": "CLOCK_DRIVER_EXCEPTION",
                "exception_class": type(error).__name__,
                "qualified": False,
                "phase_ready": False,
            }
        ),
        flush=True,
    )


def main():
    global FILES
    sys.excepthook = closed_hook
    assert sys.dont_write_bytecode
    assert type(BINDING) is dict and BINDING["format"] == "p6.ir26.root-cancel.bound.v1"
    assert sys.argv[1:] == [
        BINDING["manifest_sha256"],
        BINDING["head"],
        BINDING["archive_sha256"],
        str(BINDING["file_count"]),
    ]
    assert sys.version.split()[0] == "3.14.8" and os.uname().machine == "x86_64"
    assert Path.cwd() == WORK
    sys.path[:0] = [str(WORK), str(WORK / "src")]
    assert digest(MANIFEST) == BINDING["manifest_sha256"]
    FILES = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]
    assert len(FILES) == BINDING["file_count"]
    assert inventory(Path("/src")) == FILES
    assert os.statvfs("/src").f_flag & os.ST_RDONLY
    initial_work = inventory(WORK)
    assert all((initial_work[name] == pin for name, pin in FILES.items()))
    root = root_identity()
    process_before = processes()
    assert children() == []
    no_waitable_children()
    fds = descriptors()
    root_mount = _private_rootfs_view(Path("/run"))
    fixed_parent_mount = _private_rootfs_view(Path("/usr/local/lib"))
    assert fixture_absence()
    context_mount = context_mount_view()
    failed = False
    returned = []
    checks = {}
    print(
        json.dumps(
            {
                "status": "CLOCK_DRIVER_PRECONDITIONS",
                "root": root,
                "source_readonly": True,
                "cwd": "/work",
                "requested_controls": 1,
                "run_mount": root_mount,
                "fixed_parent_mount": fixed_parent_mount,
                "fixture_paths_absent": True,
                "context_mount": context_mount,
                "phase_ready": False,
            }
        ),
        flush=True,
    )
    try:
        volume_preparation = prepare_owned_volume()
        print(json.dumps(volume_preparation), flush=True)
        assert len(CONTROLS) == 1
        for path, function in CONTROLS:
            returned.append(run_control(path, function, -1))
            assert processes() == process_before and children() == []
            no_waitable_children()
            if returned[-1]["native_wait_status"] != 0:
                raise AssertionError("AUTHORED_CONTROL_RED")
    except BaseException:
        failed = True
        raise
    finally:
        complete = False
        try:
            checks["root_staged_source_removed"] = fixture_absence()
            checks["source_identity_held"] = inventory(Path("/src")) == FILES
            checks["work_identity_held"] = inventory(WORK) == initial_work
            checks["root_identity_held"] = root_identity() == root
            checks["fd_identity_held"] = descriptors() == fds
            checks["process_identity_held"] = processes() == process_before
            checks["owned_context_volume_empty"] = list(Path("/scratch").iterdir()) == []
            checks["context_mount_identity_held"] = context_mount_view() == context_mount
            checks["children_after"] = children()
            no_waitable_children()
            checks["run_mount_identity_held"] = _private_rootfs_view(Path("/run")) == root_mount
            checks["fixed_parent_mount_identity_held"] = (
                _private_rootfs_view(Path("/usr/local/lib")) == fixed_parent_mount
            )
            complete = (
                all((value for key, value in checks.items() if key != "children_after"))
                and checks["children_after"] == []
            )
        finally:
            print(
                json.dumps(
                    {
                        "status": "CLOCK_DRIVER_FINAL",
                        "original_failure_reraised": failed,
                        "controls_requested": 1,
                        "returned": returned,
                        "native_cleanup_complete": bool(complete),
                        "checks": checks,
                        "fixture_owns_staging": True,
                        "full_installed_factory_or_P0": False,
                        "phase_ready": False,
                    }
                ),
                flush=True,
            )
        if not failed and (not complete):
            raise RuntimeError("CLOCK_NATIVE_CLEANUP_UNCONFIRMED")


def fixture_absence():
    for path in (
        Path("/usr/local/lib/trader-vps"),
        Path("/run/brain"),
        Path("/home/ai"),
        Path("/data/brain"),
    ):
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        return False
    return True


def context_mount_view():
    raw = Path("/proc/self/mountinfo").read_bytes()
    assert len(raw) <= 524288
    lines = [line.split() for line in raw.decode("utf-8").splitlines()]
    result = {}
    for path, readonly in (("/scratch", False), ("/run/trader-brain-context", True)):
        rows = [row for row in lines if len(row) >= 10 and row[4] == path]
        assert len(rows) == 1 and "-" in rows[0]
        row = rows[0]
        assert ("ro" in row[5].split(",")) is readonly
        info = Path(path).stat()
        result[path] = {
            "mount_id": int(row[0]),
            "parent_id": int(row[1]),
            "device": info.st_dev,
            "inode": info.st_ino,
            "readonly": readonly,
        }
    a, b = result["/scratch"], result["/run/trader-brain-context"]
    assert a["mount_id"] != b["mount_id"] and (a["device"], a["inode"]) == (b["device"], b["inode"])
    return result


# Inserted only into the closed native driver; uses its unchanged fixed helpers.
def prepare_owned_volume():
    """Initialize only the empty same-volume RW root; no recursive/path chown."""
    assert os.getresuid() == os.getresgid() == (0, 0, 0)
    before_view = context_mount_view()
    descriptors = []
    result = None
    try:
        for path in ("/scratch", "/run/trader-brain-context"):
            descriptors.append(
                os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
            )
        rw, ro = descriptors
        before = file_stamp(os.fstat(rw))
        assert before == file_stamp(os.fstat(ro))
        assert (
            before
            == file_stamp(os.lstat("/scratch"))
            == file_stamp(os.lstat("/run/trader-brain-context"))
        )
        assert stat.S_ISDIR(before[2]) and not before[2] & 0o022 and before[5] >= 2
        assert (before[0], before[1]) == (
            before_view["/scratch"]["device"],
            before_view["/scratch"]["inode"],
        )
        assert os.listdir(rw) == os.listdir(ro) == []
        assert not os.fstatvfs(rw).f_flag & os.ST_RDONLY
        assert os.fstatvfs(ro).f_flag & os.ST_RDONLY
        # The immutable host wrapper created/inspected this one fresh named volume,
        # and bound only its two exact views. Native identity/emptiness fence first.
        os.fchown(rw, 0, 0)
        os.fchmod(rw, 0o755)
        os.fsync(rw)
        after = file_stamp(os.fstat(rw))
        assert after == file_stamp(os.fstat(ro))
        assert (
            after
            == file_stamp(os.lstat("/scratch"))
            == file_stamp(os.lstat("/run/trader-brain-context"))
        )
        assert after[:2] == before[:2] and after[5:8] == before[5:8]
        assert after[2:5] == [stat.S_IFDIR | 0o755, 0, 0]
        assert os.listdir(rw) == os.listdir(ro) == []
        assert context_mount_view() == before_view
        result = {
            "status": "IR26_OWNED_VOLUME_PREP",
            "rw_path": "/scratch",
            "ro_path": "/run/trader-brain-context",
            "before_full_stamp": before,
            "after_full_stamp": after,
            "mount_before": before_view,
            "mount_after": context_mount_view(),
            "empty_before": True,
            "empty_after": True,
            "aliases_path_fd_full_identity_held": True,
            "rw_native_writable": True,
            "ro_native_readonly": True,
        }
    finally:
        closed = []
        for descriptor in descriptors:
            os.close(descriptor)
            try:
                os.fstat(descriptor)
            except OSError as error:
                assert error.errno == errno.EBADF
                closed.append(True)
            else:
                raise AssertionError("OWNED_VOLUME_PREP_FD_NOT_CLOSED")
        if result is not None:
            result["fds_closed"] = closed
    assert result is not None
    return result


if __name__ == "__main__":
    main()
