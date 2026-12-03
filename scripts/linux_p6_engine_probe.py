"""Native P6 isolated Docker prerequisite, inside the existing Root role owner.

This is a diagnostic component, not a builder, IMAGE result, or phase acceptance.
Only the exact public engine inputs and a fixed empty owned temporary mount are used.
"""

from __future__ import annotations

import ctypes
import http.client
import os
import select
import signal
import ssl
import stat
import sys
import tarfile
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Sequence

_NEWNS = 0x00020000
_NEWNET = 0x40000000
_NEWCGROUP = 0x02000000
_MS_REC = 16384
_MS_PRIVATE = 1 << 18
_MS_NOSUID = 2
_MS_NODEV = 4
_MS_NOEXEC = 8
_MS_BIND = 4096
_CGROUP2_MAGIC = 0x63677270
_LOG_LIMIT = 2 * 1024 * 1024  # Existing container_checks.MAX_REPLY.
_FACT_LIMIT = 16384  # Existing capability report limit.
_DRIVER_LIMIT = 256


class ProbeError(RuntimeError):
    """A bounded native prerequisite did not complete."""

    output: bytes = b""


def _close_fds(descriptors: Sequence[int], primary: BaseException | None = None) -> None:
    failures: list[BaseException] = []
    for descriptor in descriptors:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 -- Attempt each descriptor once.
                failures.append(error)
    if failures:
        raise BaseExceptionGroup(
            "native engine descriptor cleanup", ([primary] if primary else []) + failures
        ) from None


def _syscall(libc: Any, name: str, *args: object) -> None:  # noqa: ANN401
    ctypes.set_errno(0)
    if getattr(libc, name)(*args) != 0:
        raise OSError(ctypes.get_errno(), name)


def _reopen_owned_cgroup(
    control: ModuleType,
    timer: int,
    libc: Any,  # noqa: ANN401 -- Native libc.
    owned_fd: int,
    view: tuple[tuple[str, ...], str, tuple[int, int, int, int, int]] | None,
) -> int:
    """Open the same owned group through the new mount namespace's cgroup view."""
    if view is None:
        raise ProbeError("owned cgroup parent binding unavailable")
    components, name, expected_parent = view
    if any(not part or part in {".", ".."} or "/" in part for part in (*components, name)):
        raise ProbeError("owned cgroup parent binding invalid")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    parents: list[int] = []
    group = -1
    try:
        parents.append(os.open("/sys/fs/cgroup", flags))
        for component in components:
            control._role_active(timer)  # noqa: SLF001 -- Original protected deadline.
            parents.append(os.open(component, flags, dir_fd=parents[-1]))
        parent = os.fstat(parents[-1])
        parent_id = (parent.st_dev, parent.st_ino, parent.st_mode, parent.st_uid, parent.st_gid)
        if parent_id != expected_parent or not stat.S_ISDIR(parent.st_mode):
            raise ProbeError("reopened cgroup parent identity differs")  # noqa: TRY301
        control._role_active(timer)  # noqa: SLF001 -- Original protected deadline.
        group = os.open(name, flags, dir_fd=parents[-1])
        found, held = os.fstat(group), os.fstat(owned_fd)
        named = os.stat(name, dir_fd=parents[-1], follow_symlinks=False)

        def identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
            return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid

        if identity(found) != identity(held) or identity(found) != identity(named):
            raise ProbeError("reopened cgroup identity differs from owned group")  # noqa: TRY301
        if not stat.S_ISDIR(found.st_mode) or (found.st_uid, found.st_gid) != (0, 0):
            raise ProbeError("reopened cgroup ownership refused")  # noqa: TRY301
        filesystem = ctypes.create_string_buffer(256)
        libc.fstatfs.argtypes = [ctypes.c_int, ctypes.c_void_p]
        libc.fstatfs.restype = ctypes.c_int
        ctypes.set_errno(0)
        if libc.fstatfs(group, ctypes.byref(filesystem)) != 0:
            raise OSError(ctypes.get_errno(), "reopened cgroup fstatfs")  # noqa: TRY301
        if ctypes.c_long.from_buffer(filesystem).value != _CGROUP2_MAGIC:
            raise ProbeError("reopened cgroup filesystem differs from cgroup2")  # noqa: TRY301
    except BaseException:  # Close all acquired descriptors and retain the primary.
        _close_fds((*reversed(parents), group), sys.exception())
        raise
    try:
        _close_fds(tuple(reversed(parents)))
    except BaseException:  # Do not leak the validated group on parent close failure.
        _close_fds((group,), sys.exception())
        raise
    return group


def _verify_bound_cgroup(libc: Any, owned_fd: int) -> None:  # noqa: ANN401 -- Native libc.
    """Check the mounted view against the actual held cgroup before starting Docker."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    target = os.open("/sys/fs/cgroup", flags)
    try:
        owned = os.fstat(owned_fd)
        mounted = os.fstat(target)
        if (owned.st_dev, owned.st_ino) != (mounted.st_dev, mounted.st_ino):
            raise ProbeError("private cgroup bind identity differs from owned group")
        filesystem = ctypes.create_string_buffer(256)
        libc.fstatfs.argtypes = [ctypes.c_int, ctypes.c_void_p]
        libc.fstatfs.restype = ctypes.c_int
        ctypes.set_errno(0)
        if libc.fstatfs(target, ctypes.byref(filesystem)) != 0:
            raise OSError(ctypes.get_errno(), "private cgroup fstatfs")
        if ctypes.c_long.from_buffer(filesystem).value != _CGROUP2_MAGIC:
            raise ProbeError("private cgroup bind filesystem differs from cgroup2")
        required_flags = os.ST_NOSUID | os.ST_NODEV | os.ST_NOEXEC
        if os.fstatvfs(target).f_flag & required_flags != required_flags:
            raise ProbeError("private cgroup bind mount flags unavailable")
        with Path("/proc/self/cgroup").open("rb") as source:
            membership = source.read(_FACT_LIMIT + 1)
        if membership != b"0::/\n":
            raise ProbeError("private cgroup root unavailable")
    finally:
        _close_fds((target,), sys.exception())


def _egress() -> dict[str, object]:
    """One fixed public HEAD; no proxy/config/credential discovery."""
    connection: http.client.HTTPSConnection | None = None
    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_verify_locations(cafile="/etc/ssl/certs/ca-certificates.crt")
        connection = http.client.HTTPSConnection("deb.debian.org", context=context)
        connection.request("HEAD", "/debian/dists/trixie/Release")
        reply = connection.getresponse()
    except (OSError, http.client.HTTPException) as error:
        number = getattr(error, "errno", 0)
        return {"state": "REFUSED", "errno": number if type(number) is int else 0}
    else:
        return {"state": "RESPONSE", "http_status": reply.status}
    finally:
        if connection is not None:
            connection.close()


def _cgroup() -> dict[str, object]:
    """Read only public kernel facts, without creating a cgroup or reading environment."""
    root = Path("/sys/fs/cgroup")
    try:
        info = os.statvfs(root)
        with (root / "cgroup.controllers").open("rb") as source:
            controllers = source.read(_FACT_LIMIT + 1)
        if len(controllers) > _FACT_LIMIT:
            raise ProbeError("cgroup controllers oversized")
        return {
            "state": "PRESENT",
            "readonly": bool(info.f_flag & os.ST_RDONLY),
            "controllers": sorted(controllers.decode("ascii").split()),
        }
    except (OSError, UnicodeError) as error:
        return {"state": "UNAVAILABLE", "errno": getattr(error, "errno", 0) or 0}


class _Daemon:
    """One fixed child, bounded outputs and its actual pidfd; no external PID authority."""

    def __init__(
        self, timer: int, executable: Path, args: Sequence[str], env: dict[str, str]
    ) -> None:
        self.timer = timer
        self.read_fd = self.pidfd = -1
        self.pid = -1
        self.output = bytearray()
        self.log_open = True
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
        try:
            pid = os.fork()
        except BaseException as primary:
            _close_fds((read_fd, write_fd), primary)
            raise
        if pid == 0:
            try:
                os.close(read_fd)
                os.dup2(write_fd, 1, inheritable=True)
                os.dup2(write_fd, 2, inheritable=True)
                os.close(write_fd)
                null = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
                os.dup2(null, 0, inheritable=True)
                os.close(null)
                os.execve(executable, (str(executable), *args), env)  # noqa: S606 -- Fixed call site.
            finally:
                os._exit(127)
        self.pid = pid
        self.read_fd = read_fd
        try:
            os.close(write_fd)
            os.set_blocking(read_fd, False)
            self.pidfd = os.pidfd_open(pid)
        except BaseException as primary:
            self.read_fd = -1
            _close_fds((read_fd,), primary)
            raise

    def drain(self) -> None:
        try:
            chunk = os.read(self.read_fd, 65536)
        except BlockingIOError:
            return
        if not chunk:
            self.log_open = False
            return
        self.output.extend(chunk)
        if len(self.output) > _LOG_LIMIT:
            raise ProbeError("owned daemon output limit")

    def ready(self) -> None:
        while b"API listen on " not in self.output:
            fds = [self.timer, self.pidfd]
            if self.log_open:
                fds.append(self.read_fd)
            else:
                raise ProbeError("owned daemon log closed before readiness")
            ready, _, _ = select.select(fds, [], [])
            if self.timer in ready:
                raise ProbeError("original deadline expired")
            if self.read_fd in ready:
                self.drain()
            if self.pidfd in ready:
                raise ProbeError("owned daemon exited before readiness")

    def command(  # noqa: C901, PLR0912, PLR0915 -- One bounded child and two drained streams.
        self,
        executable: Path,
        args: Sequence[str],
        env: dict[str, str],
        *,
        log_fd: int | None = None,
    ) -> bytes:
        """Run one fixed CLI under the same timer while draining both owned outputs."""
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
        try:
            pid = os.fork()
        except BaseException as primary:
            _close_fds((read_fd, write_fd), primary)
            raise
        if pid == 0:
            try:
                os.close(read_fd)
                os.dup2(write_fd, 1, inheritable=True)
                os.dup2(write_fd, 2, inheritable=True)
                os.close(write_fd)
                null = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
                os.dup2(null, 0, inheritable=True)
                os.close(null)
                os.execve(executable, (str(executable), *args), env)  # noqa: S606 -- Fixed call site.
            finally:
                os._exit(127)
        try:
            os.close(write_fd)
            pidfd = os.pidfd_open(pid)
        except BaseException as primary:
            _close_fds((read_fd,), primary)
            raise
        output = bytearray()
        try:
            os.set_blocking(read_fd, False)
            exited = False
            status = 0
            eof = False
            while not (exited and eof):
                fds = [self.timer, self.pidfd]
                if self.log_open:
                    fds.append(self.read_fd)
                if not eof:
                    fds.append(read_fd)
                if not exited:
                    fds.append(pidfd)
                ready, _, _ = select.select(fds, [], [])
                if self.timer in ready or self.pidfd in ready:
                    raise ProbeError("deadline or daemon termination during CLI")  # noqa: TRY301
                if self.read_fd in ready:
                    self.drain()
                if read_fd in ready:
                    data = os.read(read_fd, 65536)
                    if not data:
                        eof = True
                    if len(data) > _LOG_LIMIT - len(output):
                        raise ProbeError("owned CLI output limit")  # noqa: TRY301
                    output.extend(data)
                    if log_fd is not None:
                        remaining = memoryview(data)
                        while remaining:
                            if select.select([self.timer], [], [], 0)[0]:
                                raise ProbeError("deadline during owned CLI log write")  # noqa: TRY301
                            written = os.write(log_fd, remaining)
                            if written <= 0:
                                raise ProbeError("owned CLI log write refused")  # noqa: TRY301
                            remaining = remaining[written:]
                if pidfd in ready:
                    found, status = os.waitpid(pid, 0)
                    if found != pid:
                        raise ProbeError("owned CLI wait identity changed")  # noqa: TRY301
                    exited = True
            if status != 0:
                raise ProbeError(f"owned CLI refused: wait status {status}")  # noqa: TRY301
        except ProbeError as error:
            error.output = bytes(output)
            raise
        finally:
            _close_fds((read_fd, pidfd), sys.exception())
        return bytes(output)

    def stop(self) -> None:
        signal.pidfd_send_signal(self.pidfd, signal.SIGTERM)
        while True:
            fds = [self.timer, self.pidfd]
            if self.log_open:
                fds.append(self.read_fd)
            ready, _, _ = select.select(fds, [], [])
            if self.timer in ready:
                raise ProbeError("deadline during daemon stop")
            if self.read_fd in ready:
                self.drain()
            if self.pidfd in ready:
                found, status = os.waitpid(self.pid, 0)
                if found != self.pid or status != 0:
                    raise ProbeError("owned daemon stop refused")
                return

    def close(self) -> None:
        descriptors = (self.read_fd, self.pidfd)
        self.read_fd = self.pidfd = -1
        _close_fds(descriptors)


def _load_artifacts(control: ModuleType) -> ModuleType:
    path = Path(__file__).with_name("linux_p6_engine_artifacts.py")
    source = control._role_source_data(path)  # noqa: SLF001 -- Existing protected source.
    program = compile(source, str(path), "exec", dont_inherit=True)
    module = ModuleType("_p6_engine_public_artifacts")
    module.__file__ = str(path)
    exec(program, module.__dict__)  # noqa: S102 -- Fixed protected source, compiled first.
    return module


def child(  # noqa: C901, PLR0912, PLR0913, PLR0915, PLR0917 -- One owned diagnostic and cleanup lifetime.
    control: ModuleType,
    timer: int,
    path: Path,
    identity: tuple[int, int],
    engine_fd: int,
    buildx_fd: int,
    owned_cgroup_fd: int,
    engine_view: tuple[tuple[str, ...], str, tuple[int, int, int, int, int]] | None = None,
    *,
    case: str = "p6-native-engine-prerequisite",
) -> dict[str, Any]:
    """Called only from the original owned native child, before any daemon exists."""
    if case not in {"p6-native-engine-prerequisite", "p6-native-image-build"}:
        raise ProbeError("closed engine purpose refused")
    membership_fd = os.open(
        "cgroup.procs", os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=owned_cgroup_fd
    )
    try:
        actual_pid = str(os.getpid()).encode("ascii")
        if os.write(membership_fd, actual_pid) != len(actual_pid):
            raise ProbeError("owned cgroup self-move failed")
    finally:
        _close_fds((membership_fd,), sys.exception())
    observations: dict[str, Any] = {"egress": _egress(), "original_cgroup": _cgroup()}
    observations.update(
        cleanup="COMPLETE", engine="NOT_ATTEMPTED", bridge="NOT_ATTEMPTED", runtime="NOT_ATTEMPTED"
    )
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
    mounted = False
    cgroup_mounted = False
    private_mounts: list[bytes] = []
    daemon: _Daemon | None = None
    new_view_fd = -1
    try:
        before = Path("/proc/self/ns/mnt").stat()
        _syscall(libc, "unshare", _NEWNS)
        after = Path("/proc/self/ns/mnt").stat()
        if (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino):
            raise ProbeError("private mount namespace unchanged")
        _syscall(libc, "mount", None, b"/", None, _MS_REC | _MS_PRIVATE, None)
        new_view_fd = _reopen_owned_cgroup(control, timer, libc, owned_cgroup_fd, engine_view)
        meta = path.lstat()
        if not stat.S_ISDIR(meta.st_mode) or (meta.st_dev, meta.st_ino) != identity:
            raise ProbeError("owned mountpoint identity changed")
        _syscall(
            libc,
            "mount",
            b"tmpfs",
            os.fsencode(path),
            b"tmpfs",
            _MS_NOSUID | _MS_NODEV,
            b"mode=0700",
        )
        mounted = True
        # A private mount namespace alone does not redirect writes to fixed daemon
        # paths. Hide those trees with private tmpfs before any daemon can start.
        for directory in (b"/run", b"/var/lib", b"/tmp"):
            _syscall(
                libc, "mount", b"tmpfs", directory, b"tmpfs", _MS_NOSUID | _MS_NODEV, b"mode=0755"
            )
            private_mounts.append(directory)
        before_net = Path("/proc/self/ns/net").stat()
        if case == "p6-native-image-build":
            test_net = Path("/proc/1/ns/net").stat()
            if (before_net.st_dev, before_net.st_ino) != (test_net.st_dev, test_net.st_ino):
                raise ProbeError("IMAGE test network namespace refused")
            observations["private_net"] = "TEST_CONTAINER_BUILD_ONLY"
        else:
            _syscall(libc, "unshare", _NEWNET)
            after_net = Path("/proc/self/ns/net").stat()
            if (before_net.st_dev, before_net.st_ino) == (after_net.st_dev, after_net.st_ino):
                raise ProbeError("private network namespace unchanged")
            observations["private_net"] = "CREATED"
        before_cgroup = Path("/proc/self/ns/cgroup").stat()
        _syscall(libc, "unshare", _NEWCGROUP)
        after_cgroup = Path("/proc/self/ns/cgroup").stat()
        if (before_cgroup.st_dev, before_cgroup.st_ino) == (
            after_cgroup.st_dev,
            after_cgroup.st_ino,
        ):
            raise ProbeError("private cgroup namespace unchanged")
        with Path("/proc/self/cgroup").open("rb") as source:
            membership = source.read(_FACT_LIMIT + 1)
        if membership != b"0::/\n":
            raise ProbeError("private cgroup root unavailable")
        _syscall(
            libc,
            "mount",
            os.fsencode(f"/proc/self/fd/{new_view_fd}"),
            b"/sys/fs/cgroup",
            None,
            _MS_BIND,
            None,
        )
        cgroup_mounted = True
        _verify_bound_cgroup(libc, owned_cgroup_fd)
        observations["private_cgroup"] = "CREATED"
        observations["cgroup"] = _cgroup()
        for name in ("bin", "home", "config", "config/cli-plugins", "data", "tmp"):
            (path / name).mkdir(mode=0o700)
        loader = _load_artifacts(control)
        binary = os.open(path / "bin", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        plugins = os.open(path / "config/cli-plugins", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            loader.unpack_engine(control, engine_fd, timer, binary)
            loader.copy_buildx(control, buildx_fd, timer, plugins)
        finally:
            _close_fds((binary, plugins), sys.exception())
        config_file = path / "daemon.json"
        if case == "p6-native-image-build":
            config_file.write_bytes(
                b'{"features":{"containerd-snapshotter":false},"storage-driver":"vfs",'
                b'"cgroup-parent":"/","builder":{"entitlements":{"network-host":true}}}'
            )
            data_root = path.parent / "p6-image-engine-data"
            data_root.mkdir(mode=0o700)
        else:
            config_file.write_bytes(
                b'{"features":{"containerd-snapshotter":false},"storage-driver":"vfs",'
                b'"cgroup-parent":"/"}'
            )
            data_root = path / "data"
        runtime = Path("/run/p6-engine")
        runtime.mkdir(mode=0o700)
        runtime_info = runtime.lstat()
        if not stat.S_ISDIR(runtime_info.st_mode) or (
            runtime_info.st_uid,
            runtime_info.st_gid,
            stat.S_IMODE(runtime_info.st_mode),
        ) != (0, 0, 0o700):
            raise ProbeError("private engine runtime directory refused")
        endpoint = "unix://" + str(runtime / "engine.sock")
        env = {
            "PATH": str(path / "bin") + ":/usr/bin:/bin",
            "HOME": str(path / "home"),
            "DOCKER_CONFIG": str(path / "config"),
            "TMPDIR": str(path / "tmp"),
            "LANG": "C.UTF-8",
        }
        executable = path / "bin/dockerd"
        daemon = _Daemon(
            timer,
            executable,
            (
                "--host=" + endpoint,
                "--config-file=" + str(config_file),
                "--data-root=" + str(data_root),
                "--exec-root=" + str(runtime / "exec"),
                "--pidfile=" + str(runtime / "daemon.pid"),
                "--iptables=false",
                "--ip6tables=false",
                "--ip-forward=false",
                "--ip-masq=false",
                "--bridge=none",
            ),
            env,
        )
        daemon.ready()
        client = path / "bin/docker"
        platform = daemon.command(
            client,
            ("--host", endpoint, "version", "--format", "{{.Server.Os}}/{{.Server.Arch}}"),
            env,
        ).strip()
        if platform != b"linux/arm64":
            raise ProbeError("native daemon architecture refused")
        observations["engine"] = "READY_ARM64"
        driver = daemon.command(
            client,
            (
                "--host",
                endpoint,
                "info",
                "--format",
                "{{.Driver}}/{{.CgroupDriver}}/{{.CgroupVersion}}",
            ),
            env,
        ).strip()
        if len(driver) > _DRIVER_LIMIT or b"\n" in driver:
            raise ProbeError("native daemon driver report refused")
        observations["driver"] = driver.decode("ascii")
        if case == "p6-native-image-build":
            subject_path = Path(__file__).with_name("linux_p6_image_subject.py")
            subject_source = control._role_source_data(subject_path)  # noqa: SLF001
            subject_code = compile(subject_source, str(subject_path), "exec", dont_inherit=True)
            subject = ModuleType("_governed_p6_image_subject")
            subject.__file__ = str(subject_path)
            exec(subject_code, subject.__dict__)  # noqa: S102 -- Fixed protected source, compiled first.
            # No measured operation/retirement producer is bound to this original case yet.
            # Explicit absence refuses the IMAGE seam; the existing engine still retires.
            observations["image"] = subject.run(
                control,
                daemon,
                timer,
                path,
                native_profile_builder=None,
                operation_deadline_ns=None,
                retirement_deadline_ns=None,
            )
            if control._role_source_data(subject_path) != subject_source:  # noqa: SLF001
                raise ProbeError("IMAGE subject changed")
            daemon.stop()
            return observations
        network = "p6-engine-prereq"
        daemon.command(
            client, ("--host", endpoint, "network", "create", "--internal", network), env
        )
        internal = daemon.command(
            client,
            ("--host", endpoint, "network", "inspect", "--format", "{{.Internal}}", network),
            env,
        ).strip()
        if internal != b"true":
            raise ProbeError("owned bridge is not internal")
        daemon.command(client, ("--host", endpoint, "network", "rm", network), env)
        remaining = daemon.command(
            client,
            (
                "--host",
                endpoint,
                "network",
                "ls",
                "--filter",
                "name=^p6-engine-prereq$",
                "--format",
                "{{.Name}}",
            ),
            env,
        ).strip()
        if remaining:
            raise ProbeError("owned bridge removal unproved")
        observations["bridge"] = "CREATED_INTERNAL_AND_REMOVED"
        # Exercise actual native container/cgroup execution using only this release's
        # already verified public runc binary, as a throwaway fixed fixture image.
        fixture = path / "runtime-fixture.tar"
        runtime = path / "bin/runc"
        with tarfile.open(fixture, mode="x") as bundle, runtime.open("rb") as public_binary:
            entry = tarfile.TarInfo("runc")
            entry.mode = 0o500
            entry.size = runtime.stat().st_size
            bundle.addfile(entry, public_binary)
        image = "p6-engine-prereq:fixture"
        daemon.command(
            client,
            ("--host", endpoint, "import", "--change", 'ENTRYPOINT ["/runc"]', str(fixture), image),
            env,
        )
        runtime_out = daemon.command(
            client,
            (
                "--host",
                endpoint,
                "run",
                "--rm",
                "--network=none",
                "--read-only",
                "--cap-drop=ALL",
                image,
                "--version",
            ),
            env,
        )
        if not runtime_out.startswith(b"runc version "):
            raise ProbeError("native fixture runtime result refused")
        daemon.command(client, ("--host", endpoint, "image", "rm", image), env)
        leftover = daemon.command(
            client,
            (
                "--host",
                endpoint,
                "image",
                "ls",
                "--filter",
                "reference=" + image,
                "--format",
                "{{.ID}}",
            ),
            env,
        ).strip()
        if leftover:
            raise ProbeError("native fixture image removal unproved")
        observations["runtime"] = "NATIVE_FIXTURE_EXECUTED_AND_REMOVED"
        daemon.stop()
    except (OSError, RuntimeError, ValueError) as error:
        observations["failure"] = {"type": type(error).__name__, "message": str(error)[:512]}
        if daemon is not None and daemon.output:
            observations["daemon_tail"] = bytes(daemon.output[-1024:]).decode("utf-8", "replace")
    finally:
        primary = sys.exception()
        failures: list[BaseException] = []
        if new_view_fd >= 0:
            try:
                os.close(new_view_fd)
            except BaseException as error:  # noqa: BLE001 -- Retain descriptor cleanup debt.
                failures.append(error)
        if daemon is not None:
            try:
                daemon.close()
            except BaseException as error:  # noqa: BLE001 -- Attempt unmount as well.
                failures.append(error)
        # The original outer _RoleChildren is the only owner able to prove ALL
        # descendants retired. Do not attempt unmount while they may still be
        # alive: its successful retirement proves this private namespace exited.
        if mounted or cgroup_mounted or private_mounts:
            observations["namespace_cleanup"] = "PENDING_OWNED_DESCENDANT_RETIREMENT"
        if failures:
            observations["cleanup"] = "DEBT"
            observations["cleanup_errors"] = [
                {"type": type(error).__name__, "message": str(error)[:256]} for error in failures
            ]
            if primary is not None:
                raise BaseExceptionGroup(
                    "native engine cleanup debt", [primary, *failures]
                ) from None
    return observations
