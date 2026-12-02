"""Fixed P6 test-only native capability observation; no product IMAGE is run here."""

from __future__ import annotations

import ctypes
import errno
import json
import os
import select
import stat
import sys
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from scripts.linux_si9_root_control import _ActivationContext

_CASE = "p6-native-capabilities"
_LIMIT = 16384
_PIPE_LIMIT = 4096
_CLONE_NEWNS = 0x00020000
_CLONE_NEWPID = 0x20000000
_MS_NOSUID = 2
_MS_NODEV = 4
_MS_NOEXEC = 8
_MS_REC = 16384
_MS_PRIVATE = 1 << 18
_CGROUP2_MAGIC = 0x63677270
_PID_TEXT_LIMIT = 32
_CGROUP_RECORD_LIMIT = 4096  # The existing independent fence record bound.
_CGROUP_STAT_MAX = (1 << 64) - 1  # Linux stat identity fields are at most 64 bits.


def _result_error(error: OSError) -> dict[str, Any]:
    number = error.errno if type(error.errno) is int and error.errno > 0 else 0
    return {"status": "REFUSED", "errno": number, "name": errno.errorcode.get(number, "UNKNOWN")}


def _unshare(libc: Any, flag: int) -> dict[str, Any]:  # noqa: ANN401 -- Bound native libc.
    ctypes.set_errno(0)
    if libc.unshare(flag) != 0:
        return _result_error(OSError(ctypes.get_errno(), "unshare"))
    return {"status": "OK"}


def _mount(
    libc: Any,  # noqa: ANN401 -- Bound native libc.
    source: bytes | None,
    path: bytes,
    kind: bytes | None,
    flags: int,
    data: bytes | None,
) -> None:
    ctypes.set_errno(0)
    if libc.mount(source, path, kind, flags, data) != 0:
        raise OSError(ctypes.get_errno(), "mount")


def _child(path: Path, identity: tuple[int, int]) -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915 -- One bounded namespace transaction.
    """Only the forked child changes its namespaces; no caller controls the mount path."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.unshare.argtypes = [ctypes.c_int]
    libc.unshare.restype = ctypes.c_int
    libc.mount.argtypes = [
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_ulong,
        ctypes.c_char_p,
    ]
    libc.mount.restype = ctypes.c_int
    libc.umount2.argtypes = [ctypes.c_char_p, ctypes.c_int]
    libc.umount2.restype = ctypes.c_int
    before = Path("/proc/self/ns/mnt").stat()
    result: dict[str, Any] = {"mount_namespace": _unshare(libc, _CLONE_NEWNS)}
    result["pid_namespace"] = {"status": "NOT_ATTEMPTED"}
    result["tmpfs"] = {"status": "NOT_ATTEMPTED"}
    result["cleanup"] = "COMPLETE"
    if result["mount_namespace"]["status"] == "OK":
        after = Path("/proc/self/ns/mnt").stat()
        if (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino):
            result["mount_namespace"] = {
                "status": "REFUSED",
                "errno": 0,
                "name": "IDENTITY_UNCHANGED",
            }
        else:
            result["mount_namespace"]["identity_changed"] = True
            try:
                _mount(libc, None, b"/", None, _MS_REC | _MS_PRIVATE, None)
                entry = path.lstat()
                if not stat.S_ISDIR(entry.st_mode) or (entry.st_dev, entry.st_ino) != identity:
                    raise OSError(errno.ESTALE, "mountpoint identity")  # noqa: TRY301 -- Refusal remains in diagnostic.
                _mount(
                    libc,
                    b"tmpfs",
                    os.fsencode(path),
                    b"tmpfs",
                    _MS_NOSUID | _MS_NODEV | _MS_NOEXEC,
                    b"size=1048576,mode=0700",
                )
            except OSError as error:
                result["tmpfs"] = _result_error(error)
            else:
                try:
                    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
                    try:
                        probe = os.open(
                            "sentinel",
                            os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                            0o600,
                            dir_fd=fd,
                        )
                        try:
                            if os.write(probe, b"P6 capability probe\n") != len(
                                b"P6 capability probe\n"
                            ):
                                raise OSError(errno.EIO, "sentinel short write")
                            os.fsync(probe)
                            os.lseek(probe, 0, os.SEEK_SET)
                            if os.read(probe, 64) != b"P6 capability probe\n":
                                raise OSError(errno.EIO, "sentinel read differs")
                        finally:
                            os.close(probe)
                        os.unlink("sentinel", dir_fd=fd)
                    finally:
                        os.close(fd)
                    result["tmpfs"] = {"status": "OK", "sentinel": "RW"}
                except OSError as error:
                    result["tmpfs"] = _result_error(error)
                finally:
                    ctypes.set_errno(0)
                    if libc.umount2(os.fsencode(path), 0) != 0:
                        result["cleanup"] = "DEBT"
                        result["unmount"] = _result_error(OSError(ctypes.get_errno(), "unmount"))
                    else:
                        result["unmount"] = {"status": "OK"}
    result["pid_namespace"] = _unshare(libc, _CLONE_NEWPID)
    if result["pid_namespace"]["status"] == "OK":
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
        pid = os.fork()
        if pid == 0:
            try:
                os.close(read_fd)
                os.write(write_fd, str(os.getpid()).encode("ascii"))
            finally:
                os._exit(0)
        os.close(write_fd)
        try:
            raw = os.read(read_fd, 32)
            found, status = os.waitpid(pid, 0)
            if found != pid or status != 0 or raw != b"1":
                result["pid_namespace"] = {
                    "status": "REFUSED",
                    "errno": 0,
                    "name": "CHILD_IDENTITY",
                }
            else:
                result["pid_namespace"]["child_pid"] = 1
        finally:
            os.close(read_fd)
    return result


def _activation_pipe_read(timer: int, pidfd: int, reader: int, limit: int) -> bytes:
    """Drain the original owned pipe while its writer can still be blocked.

    Pidfd readiness ends collection; the caller still waitpids and retires every
    owned descendant before its existing trailing/EOF custody check.
    """
    os.set_blocking(reader, False)
    result = bytearray()
    pipe_open = True
    while True:
        ready, _, _ = select.select([timer, pidfd, *([reader] if pipe_open else [])], [], [])
        if timer in ready:
            raise RuntimeError("activation calibration original deadline expired")
        if reader in ready:
            chunk = os.read(reader, min(_LIMIT, limit - len(result) + 1))
            result.extend(chunk)
            if len(result) > limit:
                raise RuntimeError("activation calibration result oversize")
            pipe_open = bool(chunk)
        if pidfd in ready:
            while pipe_open:
                try:
                    chunk = os.read(reader, min(_LIMIT, limit - len(result) + 1))
                except BlockingIOError:
                    break
                result.extend(chunk)
                if len(result) > limit:
                    raise RuntimeError("activation calibration result oversize")
                pipe_open = bool(chunk)
            return bytes(result)


def _activation_pipe_write(writer: int, payload: bytes, limit: int) -> None:
    if len(payload) > limit:
        raise RuntimeError("activation calibration result oversize")
    offset = 0
    while offset < len(payload):
        part = payload[offset : offset + _PIPE_LIMIT]
        written = os.write(writer, part)
        if not 0 < written <= len(part):
            raise RuntimeError("activation calibration result write refused")
        offset += written


def _run_owned(  # noqa: C901, PLR0912, PLR0913, PLR0915 -- One child and retirement lifetime.
    control: Any,  # noqa: ANN401 -- Existing protected Root control.
    timer: int,
    signals: Any,  # noqa: ANN401 -- Existing native owner and handlers.
    path: Path,
    identity: tuple[int, int],
    *,
    activation_context: _ActivationContext | None = None,
    engine_fds: tuple[int, int, int] | None = None,
    engine_group: tuple[int, str, tuple[int, int, int, int, int]] | None = None,
    engine_view: tuple[tuple[str, ...], str, tuple[int, int, int, int, int]] | None = None,
    engine_case: str = "p6-native-engine-prerequisite",
) -> dict[str, Any]:
    """The same fork/pipe/pidfd/subreaper transaction; path is owned by its fixed caller."""
    owner = control._RoleChildren()  # noqa: SLF001 -- Original protected subreaper.
    read_fd = write_fd = pidfd = cleanup = -1
    failures: list[BaseException] = []
    value: dict[str, Any] | None = None
    received = False
    raw = b""
    try:
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
        pid = os.fork()
        if pid == 0:
            try:
                os.close(read_fd)
                if activation_context is not None:
                    if engine_fds is not None:
                        raise RuntimeError("closed activation purpose refused")  # noqa: TRY301 -- One closed fork-purpose branch; the child always exits below.
                    observations = control._activation_calibration_child(  # noqa: SLF001 -- Fixed original Root-role child, no callback/CLI input.
                        timer, path, identity, activation_context, sys.modules[__name__]
                    )
                elif engine_fds is None:
                    observations = _child(path, identity)
                else:
                    helper = Path(__file__).with_name("linux_p6_engine_probe.py")
                    source = control._role_source_data(helper)  # noqa: SLF001 -- Protected fixed source.
                    program = compile(source, str(helper), "exec", dont_inherit=True)
                    namespace = ModuleType("_governed_p6_engine_prerequisite")
                    namespace.__file__ = str(helper)
                    exec(program, namespace.__dict__)  # noqa: S102 -- Compiled protected source.
                    if engine_case == "p6-native-engine-prerequisite":
                        observations = namespace.child(
                            control, timer, path, identity, *engine_fds, engine_view
                        )
                    elif engine_case == "p6-native-image-build":
                        observations = namespace.child(
                            control,
                            timer,
                            path,
                            identity,
                            *engine_fds,
                            engine_view,
                            case=engine_case,
                        )
                    else:
                        raise RuntimeError("closed engine purpose refused")  # noqa: TRY301
                payload = json.dumps(observations, sort_keys=True, separators=(",", ":")).encode(
                    "ascii"
                )
                if activation_context is None:
                    if len(payload) > _PIPE_LIMIT:
                        os._exit(2)
                    os.write(write_fd, payload)
                else:
                    _activation_pipe_write(write_fd, payload, control.ROLE_MANIFEST_LIMIT)
                os.close(write_fd)
                os._exit(0)
            except BaseException as error:  # noqa: BLE001 -- Never resume the parent in a child.
                try:
                    if activation_context is not None:
                        category = type(error).__name__
                        if category not in {
                            "OSError",
                            "PermissionError",
                            "FileNotFoundError",
                            "ValueError",
                            "RuntimeError",
                            "ControlError",
                            "ImageError",
                            "SupervisorError",
                            "SboxReleaseError",
                            "BaseExceptionGroup",
                            "ExceptionGroup",
                        }:
                            category = "OTHER"
                        number = error.errno if isinstance(error, OSError) else None
                        diagnostic = json.dumps(
                            {"error_category": category, "errno": number},
                            sort_keys=True,
                            separators=(",", ":"),
                        ).encode("ascii")
                        os.write(2, b"P6-ACTIVATION-FAILURE " + diagnostic + b"\n")
                finally:
                    os._exit(2)  # Diagnostic I/O failure must never enter the parent path.
        closing, write_fd = write_fd, -1  # Never retry an ambiguous descriptor close.
        os.close(closing)
        pidfd = os.pidfd_open(pid)
        if activation_context is None:
            ready, _, _ = select.select([timer, pidfd], [], [])
            if timer in ready:
                raise RuntimeError("capability deadline expired")
        else:
            raw = _activation_pipe_read(timer, pidfd, read_fd, control.ROLE_MANIFEST_LIMIT)
        found, status = os.waitpid(pid, 0)
        if found != pid or status != 0:
            raise RuntimeError("capability child failed")
        if activation_context is None:
            raw = os.read(read_fd, _LIMIT + 1)
        received = True
        if len(raw) > (_LIMIT if activation_context is None else control.ROLE_MANIFEST_LIMIT):
            raise RuntimeError("capability result oversize")
        value = json.loads(raw)
        if type(value) is not dict:
            raise RuntimeError("capability result refused")
    finally:
        primary = sys.exception()
        signals.retiring = True
        try:
            cleanup = control._role_containment_timer()  # noqa: SLF001 -- Existing 2s allowance.
        except BaseException as error:  # noqa: BLE001 -- Still attempt owned retirement.
            failures.append(error)
        if engine_fds is not None and value is not None and cleanup >= 0:
            scope_fd = -1
            try:
                scope_fd = os.open(
                    path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
                )
                scope = os.fstat(scope_fd)
                if (scope.st_uid, scope.st_gid, stat.S_IMODE(scope.st_mode)) != (0, 0, 0o700):
                    raise RuntimeError("engine observation scope refused")  # noqa: TRY301
                encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")
                control._role_write(  # noqa: SLF001 -- The same fixed Root owner and cleanup budget.
                    scope_fd, "p6-engine-observation.partial.json", encoded, 0o444, cleanup
                )
            except BaseException as error:  # noqa: BLE001 -- Still retire every owned child.
                failures.append(error)
            finally:
                if scope_fd >= 0:
                    try:
                        os.close(scope_fd)
                    except BaseException as error:  # noqa: BLE001 -- Preserve the close debt.
                        failures.append(error)
        retired = False
        try:
            owner.retire(cleanup)
            retired = True
        except BaseException as error:  # noqa: BLE001 -- Preserve original and cleanup failures.
            failures.append(error)
        if received and retired:
            try:
                os.set_blocking(read_fd, False)
                try:
                    trailing = os.read(read_fd, 1)
                except BlockingIOError as error:
                    raise RuntimeError("capability result pipe closure unconfirmed") from error
                if trailing:
                    raise RuntimeError("capability result oversize")  # noqa: TRY301
            except BaseException as error:  # noqa: BLE001 -- Preserve the actual cleanup debt.
                if engine_group is not None and value is not None and primary is None:
                    value["cleanup"] = "DEBT"
                    value["pipe_cleanup"] = {
                        "type": type(error).__name__,
                        "message": str(error)[:256],
                    }
                else:
                    failures.append(error)
        if engine_group is not None and retired:
            if value is not None and value.get("namespace_cleanup") == (
                "PENDING_OWNED_DESCENDANT_RETIREMENT"
            ):
                value["namespace_cleanup"] = "RETIRED_AFTER_OWNED_DESCENDANTS"
            try:
                control._role_active(cleanup)  # noqa: SLF001 -- The one original containment budget.
                parent_fd, name, expected = engine_group
                now = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
                actual = (now.st_dev, now.st_ino, now.st_mode, now.st_uid, now.st_gid)
                if actual != expected:
                    raise RuntimeError("owned cgroup changed before retirement")  # noqa: TRY301
                os.rmdir(name, dir_fd=parent_fd)
                try:
                    os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    raise RuntimeError("owned cgroup retirement unproved")
                if value is not None:
                    value["cgroup_cleanup"] = {"status": "REMOVED"}
            except BaseException as error:  # noqa: BLE001 -- Retain the completed observation.
                if value is None or primary is not None:
                    failures.append(error)
                else:
                    value["cleanup"] = "DEBT"
                    value["cgroup_cleanup"] = {
                        "status": "REFUSED",
                        "type": type(error).__name__,
                        "message": str(error)[:256],
                    }
        if activation_context is not None and retired and value is not None:
            value["namespace_cleanup"] = "RETIRED_AFTER_OWNED_DESCENDANTS"
        for fd in (read_fd, write_fd, pidfd, cleanup):
            if fd >= 0:
                try:
                    os.close(fd)
                except BaseException as error:  # noqa: BLE001 -- Attempt every descriptor once.
                    failures.append(error)
        if failures:
            raise BaseExceptionGroup(
                "capability cleanup debt", ([primary] if primary else []) + failures
            ) from None
    if value is None:
        raise RuntimeError("capability result unavailable")
    return value


def _retire_mountpoint(path: Path, info: os.stat_result, value: dict[str, Any]) -> None:
    """Retain the named entry whenever the child reported an unmount debt."""
    if value.get("cleanup") != "COMPLETE":
        return
    now = path.lstat()
    if (now.st_dev, now.st_ino) != (info.st_dev, info.st_ino):
        raise RuntimeError("capability directory ownership lost")
    path.rmdir()


def run(
    control: Any,  # noqa: ANN401 -- Existing protected Root control.
    timer: int,
    signals: Any,  # noqa: ANN401 -- Existing native owner and handlers.
) -> dict[str, Any]:
    """The protected Root caller owns this fixed mountpoint, never a caller path."""
    base = Path(__file__).resolve().parent.parent.parent.parent
    path = base / "p6-capabilities-mount"
    path.mkdir(mode=0o700)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or (
        info.st_uid,
        info.st_gid,
        stat.S_IMODE(info.st_mode),
    ) != (0, 0, 0o700):
        raise RuntimeError("capability directory refused")
    value = _run_owned(control, timer, signals, path, (info.st_dev, info.st_ino))
    _retire_mountpoint(path, info, value)
    return value


def _mkdir_engine_cgroup(parent_fd: int, name: str) -> dict[str, Any] | None:
    """Create the single name under the validated parent, or report its native refusal."""
    try:
        os.mkdir(name, 0o700, dir_fd=parent_fd)
    except OSError as error:
        return {"status": "REFUSED", "errno": error.errno or 0}
    return None


def _membership_observation(  # noqa: C901, PLR0912, PLR0915 -- Preserve each read and close result.
    membership: bytes,
) -> dict[str, Any]:
    """Report bounded facts from the owner process without changing its cgroup."""
    result: dict[str, Any] = {}
    cleanup: list[dict[str, Any]] = []
    result["cleanup"] = cleanup
    if len(membership) > _LIMIT:
        result["membership"] = {"status": "OVERSIZE"}
    else:
        try:
            result["membership"] = {"status": "OK", "ascii": membership.decode("ascii")}
        except UnicodeDecodeError:
            result["membership"] = {"status": "NON_ASCII"}

    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = -1
    try:
        fd = os.open("/sys/fs/cgroup", flags)
        info = os.fstat(fd)
        vfs = os.fstatvfs(fd)
        libc = ctypes.CDLL(None, use_errno=True)
        filesystem = ctypes.create_string_buffer(256)
        if libc.fstatfs(fd, ctypes.byref(filesystem)) != 0:
            raise OSError(ctypes.get_errno(), "cgroup fstatfs")  # noqa: TRY301
        result["filesystem"] = {
            "status": "OK",
            "magic": ctypes.c_long.from_buffer(filesystem).value,
            "readonly": bool(vfs.f_flag & os.ST_RDONLY),
            "device": info.st_dev,
            "inode": info.st_ino,
            "mode": info.st_mode,
            "uid": info.st_uid,
            "gid": info.st_gid,
        }
    except OSError as error:
        result["filesystem"] = {"status": "UNAVAILABLE", "errno": error.errno or 0}
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError as error:
                cleanup.append({"resource": "cgroup", "errno": error.errno or 0})

    source = None
    try:
        source = Path("/proc/self/mountinfo").open("rb")  # noqa: SIM115 -- Record close independently.
        raw = source.read(_LIMIT + 1)
        if len(raw) > _LIMIT:
            result["mountinfo"] = {"status": "OVERSIZE"}
        else:
            lines = raw.decode("ascii").splitlines()
            relevant = []
            for line in lines:
                fields = line.split(maxsplit=5)
                if len(fields) >= 5 and (  # noqa: PLR2004 -- mountinfo fixed field position.
                    fields[4] == "/sys/fs/cgroup" or fields[4].startswith("/sys/fs/cgroup/")
                ):
                    relevant.append(line)
            result["mountinfo"] = {"status": "OK", "lines": relevant}
    except OSError as error:
        result["mountinfo"] = {"status": "UNAVAILABLE", "errno": error.errno or 0}
    except UnicodeDecodeError:
        result["mountinfo"] = {"status": "NON_ASCII"}
    finally:
        if source is not None:
            try:
                source.close()
            except OSError as error:
                cleanup.append({"resource": "mountinfo", "errno": error.errno or 0})
    return result


def _cgroup_membership_components(membership: bytes) -> tuple[str, ...] | None:
    """Parse one bounded kernel v2 membership without inventing a root fallback."""
    if len(membership) > _LIMIT or not membership.startswith(b"0::/"):
        return None
    try:
        text = membership.decode("ascii")
    except UnicodeDecodeError:
        return None
    if not text.endswith("\n") or text.count("\n") != 1:
        return None
    path = text[4:-1]
    if not path:
        return ()
    parts = tuple(path.split("/"))
    if any(part in {"", ".", ".."} or not part.isprintable() for part in parts):
        return None
    return parts


def _cgroup_is_v2(fd: int) -> bool:
    libc = ctypes.CDLL(None, use_errno=True)
    filesystem = ctypes.create_string_buffer(256)
    if libc.fstatfs(fd, ctypes.byref(filesystem)) != 0:
        raise OSError(ctypes.get_errno(), "cgroup fstatfs")
    return ctypes.c_long.from_buffer(filesystem).value == _CGROUP2_MAGIC


def run_engine(  # noqa: C901, PLR0911, PLR0912, PLR0915 -- One cgroup owner and retirement scope.
    control: Any,  # noqa: ANN401 -- Existing protected Root control.
    timer: int,
    signals: Any,  # noqa: ANN401 -- Existing native owner and handlers.
    engine_fd: int,
    buildx_fd: int,
    *,
    case: str = "p6-native-engine-prerequisite",
) -> dict[str, Any]:
    """Own a fresh delegated cgroup before the original child/retirement lifetime."""
    if case not in {"p6-native-engine-prerequisite", "p6-native-image-build"}:
        raise RuntimeError("closed engine purpose refused")
    base = Path(__file__).resolve().parent.parent.parent.parent
    name = "p6-engine-" + base.name[-32:]
    descriptors: list[int] = []
    created = False
    creation_attempted = False
    parent_fd = -1
    try:
        control._role_active(timer)  # noqa: SLF001 -- The original job deadline.
        with Path("/proc/self/cgroup").open("rb") as source:
            membership = source.read(_LIMIT + 1)
        components = _cgroup_membership_components(membership)
        if components is None:
            observation = _membership_observation(membership)
            return {
                "cleanup": "INCOMPLETE" if observation["cleanup"] else "COMPLETE",
                "cgroup_create": {"status": "REFUSED_MEMBERSHIP"},
                "membership_observation": observation,
            }
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        base_fd = os.open(base, flags)
        descriptors.append(base_fd)
        parent_fd = os.open("/sys/fs/cgroup", flags)
        descriptors.append(parent_fd)
        if not _cgroup_is_v2(parent_fd):
            return {"cleanup": "COMPLETE", "cgroup_create": {"status": "REFUSED_FILESYSTEM"}}
        for component in components:
            control._role_active(timer)  # noqa: SLF001 -- The original job deadline.
            parent_fd = os.open(component, flags, dir_fd=parent_fd)
            descriptors.append(parent_fd)
        parent = os.fstat(parent_fd)
        if not stat.S_ISDIR(parent.st_mode) or (parent.st_uid, parent.st_gid) != (0, 0):
            raise RuntimeError("delegated cgroup parent refused")  # noqa: TRY301
        if components and not _cgroup_is_v2(parent_fd):
            return {"cleanup": "COMPLETE", "cgroup_create": {"status": "REFUSED_FILESYSTEM"}}
        member_fd = os.open(
            "cgroup.procs", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent_fd
        )
        descriptors.append(member_fd)
        own_pid = str(os.getpid()).encode("ascii")
        pending = b""
        found = False
        while not found:
            control._role_active(timer)  # noqa: SLF001 -- The original job deadline.
            chunk = os.read(member_fd, 4096)
            if not chunk:
                break
            lines = (pending + chunk).split(b"\n")
            pending = lines.pop()
            if len(pending) > _PID_TEXT_LIMIT:
                raise RuntimeError("delegated cgroup membership malformed")  # noqa: TRY301
            found = own_pid in lines
        if not found:
            return {"cleanup": "COMPLETE", "cgroup_create": {"status": "REFUSED_PARENT_BINDING"}}
        parent_id = (parent.st_dev, parent.st_ino, parent.st_mode, parent.st_uid, parent.st_gid)
        intent_record = {
            "format": "p6.engine-cgroup-intent.v2",
            "run": base.name,
            "name": name,
            "parent": list(parent_id),
            "parent_components": list(components),
        }
        intent = json.dumps(
            intent_record,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
        largest_owner = json.dumps(
            intent_record
            | {"format": "p6.engine-cgroup-owner.v2", "group": [_CGROUP_STAT_MAX] * 5},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
        if len(intent) > _CGROUP_RECORD_LIMIT or len(largest_owner) > _CGROUP_RECORD_LIMIT:
            return {"cleanup": "COMPLETE", "cgroup_create": {"status": "REFUSED_RECORD_BOUND"}}
        control._role_write(base_fd, "p6-engine-cgroup-intent.json", intent, 0o444, timer)  # noqa: SLF001
        creation_attempted = True
        refusal = _mkdir_engine_cgroup(parent_fd, name)
        if refusal is not None:
            return {
                "cleanup": "COMPLETE",
                "cgroup_create": refusal,
            }
        created = True
        group_fd = os.open(name, flags, dir_fd=parent_fd)
        descriptors.append(group_fd)
        group = os.fstat(group_fd)
        group_id = (group.st_dev, group.st_ino, group.st_mode, group.st_uid, group.st_gid)
        current = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        if not stat.S_ISDIR(group.st_mode) or (group.st_uid, group.st_gid) != (0, 0):
            raise RuntimeError("owned cgroup identity refused")  # noqa: TRY301
        if group_id != (
            current.st_dev,
            current.st_ino,
            current.st_mode,
            current.st_uid,
            current.st_gid,
        ):
            raise RuntimeError("owned cgroup changed")  # noqa: TRY301
        owner = json.dumps(
            {
                "format": "p6.engine-cgroup-owner.v2",
                "run": base.name,
                "name": name,
                "parent": list(parent_id),
                "parent_components": list(components),
                "group": list(group_id),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
        control._role_write(base_fd, "p6-engine-cgroup-owner.json", owner, 0o444, timer)  # noqa: SLF001
        path = base / "p6-engine-prerequisite-mount"
        path.mkdir(mode=0o700)
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or (
            info.st_uid,
            info.st_gid,
            stat.S_IMODE(info.st_mode),
        ) != (0, 0, 0o700):
            raise RuntimeError("engine prerequisite directory refused")  # noqa: TRY301
        value = _run_owned(
            control,
            timer,
            signals,
            path,
            (info.st_dev, info.st_ino),
            engine_fds=(engine_fd, buildx_fd, group_fd),
            engine_group=(parent_fd, name, group_id),
            engine_view=(components, name, parent_id),
            engine_case=case,
        )
        _retire_mountpoint(path, info, value)
    except BaseException as primary:
        if created or creation_attempted:
            try:
                os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            except BaseException as check:  # noqa: BLE001 -- Preserve both unknowns.
                raise BaseExceptionGroup(
                    "P6_ENGINE_CGROUP_RETIREMENT_UNCONFIRMED", [primary, check]
                ) from None
            else:
                raise BaseExceptionGroup(
                    "P6_ENGINE_CGROUP_RETIREMENT_UNCONFIRMED", [primary]
                ) from None
        raise
    else:
        return value
    finally:
        retirement_primary = sys.exception()
        failures: list[BaseException] = []
        for fd in reversed(descriptors):
            try:
                os.close(fd)
            except BaseException as error:  # noqa: BLE001 -- Preserve every retirement error.
                failures.append(error)
        if failures:
            raise BaseExceptionGroup(
                "engine cgroup descriptor cleanup",
                ([retirement_primary] if retirement_primary else []) + failures,
            ) from None
