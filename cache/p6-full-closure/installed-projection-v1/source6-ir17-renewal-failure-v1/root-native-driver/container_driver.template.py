"""UNBOUND native Root withdrawal scope; bind before executing, ROOT only."""

import errno
import hashlib
import json
import os
import runpy
import stat
import sys
from pathlib import Path

BINDING = None
WORK = Path("/work")
MANIFEST = Path("/root-withdrawal-frozen-manifest.json")
PREFIX = "p6-withdraw-native-"
TEST = "tests/unit/deploy/test_brain_installation_owner.py"
OBSERVED = []
FILES = None


def closed_hook(_kind, error, _traceback):
    name = type(error).__name__
    allowed = {
        "AssertionError",
        "RuntimeError",
        "OSError",
        "ValueError",
        "TypeError",
        "KeyError",
        "ImportError",
        "AttributeError",
        "PermissionError",
        "FileNotFoundError",
        "ChildProcessError",
        "TimeoutError",
        "KeyboardInterrupt",
    }
    print(
        json.dumps(
            {
                "status": "WITHDRAWAL_DRIVER_EXCEPTION",
                "exception_class": name if name in allowed else "UNLISTED_EXCEPTION",
                "qualified": False,
                "phase_ready": False,
            }
        ),
        flush=True,
    )


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identity(manifest):
    assert digest(MANIFEST) == BINDING["manifest_sha256"]
    for base in (Path("/src"), WORK):
        for relative, pin in manifest["files"].items():
            assert digest(base / relative) == pin
    assert os.statvfs("/src").f_flag & os.ST_RDONLY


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


def protected_source():
    result = {}
    for base in (Path("/src"), WORK):
        for relative, pin in BINDING["critical_pins"].items():
            path = base / relative
            assert path.resolve(strict=True) == path
            before = path.lstat()
            assert stat.S_ISREG(before.st_mode) and before.st_nlink == 1
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                assert file_stamp(os.fstat(descriptor)) == file_stamp(before)
                assert digest(path) == pin
                assert (
                    file_stamp(os.fstat(descriptor))
                    == file_stamp(before)
                    == file_stamp(path.lstat())
                )
                result[str(path)] = file_stamp(before)
            finally:
                os.close(descriptor)
    return result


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
        assert len(fields[0]) <= 12 and len(fields[1]) <= 12 and len(fields[2]) <= 32
        assert point == "/"  # No bind, volume, tmpfs or other mounted /run ancestor.
        filesystem = fields[separator + 1]
        assert (
            0 < len(filesystem) <= 64
            and filesystem.isascii()
            and all(value.isalnum() or value in "._-" for value in filesystem)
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


def observe_fixture(event, arguments):
    # Immutable audit observation, never a replacement of native UID/stat/IO.
    if event != "os.chmod" or not arguments or not isinstance(arguments[0], (str, os.PathLike)):
        return
    path = Path(arguments[0])
    if path.parent != Path("/run") or not path.name.startswith(PREFIX):
        return
    assert len(path.name) <= len(PREFIX) + 64 and len(OBSERVED) == 0
    assert arguments[1] == 0o755
    before = path.lstat()
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        held = os.fstat(descriptor)
        assert file_stamp(held) == file_stamp(before) == file_stamp(path.lstat())
        assert stat.S_ISDIR(held.st_mode) and held.st_uid == held.st_gid == 0
        assert held.st_dev == Path("/run").lstat().st_dev == Path("/").lstat().st_dev
        OBSERVED.append(
            {
                "path": str(path),
                "native_directory_stamp_before_chmod": file_stamp(held),
                "requested_mode": 0o755,
                "same_rootfs_device": True,
            }
        )
    finally:
        os.close(descriptor)


def source_modules():
    result = {}
    for module in tuple(sys.modules.values()):
        name = getattr(module, "__file__", None)
        if type(name) is not str:
            continue
        assert not name.startswith("/src/")
        if name.startswith("/work/"):
            relative = Path(name).relative_to(WORK).as_posix()
            assert relative in FILES
            assert digest(Path(name)) == FILES[relative]
            result[relative] = FILES[relative]
    assert "deploy/router/brain_startup_coordinator.py" in result
    return {
        "count": len(result),
        "module_map_sha256": hashlib.sha256(
            json.dumps(result, sort_keys=True, separators=(",", ":")).encode("ascii")
        ).hexdigest(),
    }


def main():
    global FILES
    assert type(BINDING) is dict and BINDING["format"] == "p6.ir17.root-withdrawal-bound.v1"
    assert sys.argv[1:] == [
        BINDING["manifest_sha256"],
        BINDING["head"],
        BINDING["archive_sha256"],
        str(BINDING["file_count"]),
    ]
    sys.dont_write_bytecode = True
    sys.excepthook = closed_hook
    assert sys.version.split()[0] == "3.14.8" and os.uname().machine == "x86_64"
    assert Path.cwd() == WORK
    sys.path[:0] = [str(WORK), str(WORK / "src")]
    raw = MANIFEST.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == BINDING["manifest_sha256"]
    manifest = json.loads(raw.decode("utf-8"))
    assert (manifest["head"], manifest["archive_sha256"], manifest["file_count"]) == (
        BINDING["head"],
        BINDING["archive_sha256"],
        BINDING["file_count"],
    )
    FILES = manifest["files"]
    assert len(FILES) == BINDING["file_count"]
    assert all(FILES[relative] == pin for relative, pin in BINDING["critical_pins"].items())
    root_before = root_identity()
    identity(manifest)
    protected_before = protected_source()
    mount_before = _private_rootfs_view(Path("/run"))
    assert not list(Path("/run").glob(PREFIX + "*"))
    assert children() == []
    no_waitable_children()
    fd_before = descriptors()
    print(
        json.dumps(
            {
                "status": "WITHDRAWAL_DRIVER_PRECONDITIONS",
                "root": root_before,
                "source_readonly": True,
                "protected_source": protected_before,
                "run_mount": mount_before,
                "fixture_preexisting": False,
                "cwd": "/work",
                "requested_controls": 12,
                "phase_ready": False,
            }
        ),
        flush=True,
    )
    sys.addaudithook(observe_fixture)
    returned = failed = False
    try:
        try:
            sys.argv[:] = [str(WORK / TEST), "--root-native-withdrawal"]
            namespace = runpy.run_module(
                "tests.unit.deploy.test_brain_installation_owner", run_name="__main__"
            )
            control = namespace["_native_withdraw_controls"]
            assert control.__code__.co_filename == str(WORK / TEST)
            assert (
                Path(namespace["coordinator"].__file__).resolve()
                == WORK / "deploy/router/brain_startup_coordinator.py"
            )
            source_modules()
            returned = True
        except BaseException:
            failed = True
            raise
    finally:
        complete = False
        checks = {}
        try:
            identity(manifest)
            checks["source_identity_held"] = True
            checks["protected_source_held"] = protected_source() == protected_before
            checks["root_after"] = root_identity()
            checks["root_identity_held"] = checks["root_after"] == root_before
            checks["children_after"] = children()
            no_waitable_children()
            checks["fd_after"] = descriptors()
            checks["fd_identity_held"] = checks["fd_after"] == fd_before
            checks["run_mount_after"] = _private_rootfs_view(Path("/run"))
            checks["run_mount_identity_held"] = checks["run_mount_after"] == mount_before
            checks["observed_fixtures"] = OBSERVED
            checks["fixture_removed"] = not list(Path("/run").glob(PREFIX + "*"))
            assert len(OBSERVED) == 1
            assert not Path(OBSERVED[0]["path"]).exists()
            assert OBSERVED[0]["same_rootfs_device"]
            checks["loaded_modules"] = source_modules()
            complete = (
                all(
                    checks[key]
                    for key in (
                        "source_identity_held",
                        "protected_source_held",
                        "root_identity_held",
                        "fd_identity_held",
                        "run_mount_identity_held",
                        "fixture_removed",
                    )
                )
                and checks["children_after"] == []
            )
        except BaseException as error:
            closed_hook(type(error), error, None)
        print(
            json.dumps(
                {
                    "status": "WITHDRAWAL_DRIVER_FINAL",
                    "authored_returned": returned,
                    "original_failure_reraised": failed,
                    "native_cleanup_complete": complete,
                    "controls_requested": 12,
                    "fd_before": fd_before,
                    "checks": checks,
                    "provider_or_signature_acceptance": False,
                    "target_or_P0_acceptance": False,
                    "phase_ready": False,
                }
            ),
            flush=True,
        )
        if not failed and not complete:
            raise RuntimeError("WITHDRAWAL_NATIVE_CLEANUP_UNCONFIRMED")


if __name__ == "__main__":
    main()
