"""Build the fixed P6 public IMAGE inside the original owned engine lifetime.

This module has no entry point. The protected role admits and owns its caller.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

    from deploy.router.seccomp_profiles import NativeProfileBuilder

_IMAGE = "p6-owned-image:build"
_SOCKET = "unix:///run/p6-engine/engine.sock"
_IMAGE_RAW_LIMIT = 4 * 1024 * 1024 * 1024  # Original container_checks.scan_stream raw limit.
_WHEELS = frozenset(
    {
        "cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl",
        "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl",
        "pycparser-3.0-py3-none-any.whl",
        "websockets-17.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl",
    }
)


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _archive_receipt(control: ModuleType, timer: int, output: Path) -> dict[str, object]:
    fd = os.open(output, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid, info.st_nlink) != (os.geteuid(), os.getegid(), 1)
            or info.st_size <= 0
            or info.st_size > _IMAGE_RAW_LIMIT
        ):
            raise RuntimeError("IMAGE output identity refused")
        os.fchmod(fd, 0o444)
        os.fsync(fd)
        before = _identity(os.fstat(fd))
        digest, size = control._derivative_hash(fd, timer, _IMAGE_RAW_LIMIT)  # noqa: SLF001
        if (
            size != info.st_size
            or before != _identity(os.fstat(fd))
            or before != _identity(output.lstat())
        ):
            raise RuntimeError("IMAGE output changed")
        return {"name": output.name, "sha256": digest, "size": size}
    finally:
        primary = sys.exception()
        try:
            os.close(fd)
        except BaseException as error:
            if primary is not None:
                raise BaseExceptionGroup(
                    "IMAGE output descriptor cleanup", [primary, error]
                ) from None
            raise


def _measurement(base: Path) -> dict[str, object]:
    memory = Path("/proc/meminfo").read_text(encoding="ascii")
    available = [line for line in memory.splitlines() if line.startswith("MemAvailable:")]
    if len(available) != 1 or re.fullmatch(r"MemAvailable:\s+\d+\s+kB", available[0]) is None:
        raise RuntimeError("IMAGE memory observation refused")
    disk = os.statvfs(base)
    return {
        "load": list(os.getloadavg()),
        "load_scope": "kernel_getloadavg",
        "memory_available_bytes": int(available[0].split()[1]) * 1024,
        "memory_scope": "proc_meminfo",
        "disk_available_bytes": disk.f_bavail * disk.f_frsize,
        "disk_scope": "owned_scratch_statvfs",
    }


def _remaining_ns(timer: int) -> int:
    """Observe the original case timer without reading or renewing the host clock."""
    remaining, interval = os.timerfd_gettime_ns(timer)
    if remaining <= 0 or interval != 0:
        raise RuntimeError("IMAGE original one-shot timer is not active")
    return remaining


def _elapsed_ns(timer: int, started_remaining: int) -> int:
    remaining = _remaining_ns(timer)
    if remaining > started_remaining:
        raise RuntimeError("IMAGE original timer was renewed")
    return started_remaining - remaining


def _logged_command(
    control: ModuleType,
    daemon: Any,  # noqa: ANN401 -- Existing owned daemon.
    base: Path,
    client: Path,
    args: tuple[str, ...],
    env: dict[str, str],
    name: str,
) -> bytes:
    if name not in {"p6-image-build.log", "p6-image-prune.log"}:
        raise RuntimeError("IMAGE log purpose refused")
    base_fd = log_fd = -1
    try:
        base_fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        log_fd = os.open(
            name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_DSYNC,
            0o600,
            dir_fd=base_fd,
        )
        os.fsync(base_fd)
        result: bytes = daemon.command(client, args, env, log_fd=log_fd)
    finally:
        primary = sys.exception()
        failures: list[BaseException] = []
        if log_fd >= 0:
            try:
                os.fchmod(log_fd, 0o444)
            except BaseException as error:  # noqa: BLE001 -- Continue closing both descriptors.
                failures.append(error)
        for descriptor in (log_fd, base_fd):
            if descriptor >= 0:
                try:
                    os.close(descriptor)
                except BaseException as error:  # noqa: BLE001 -- Retain every close failure.
                    failures.append(error)
        if failures:
            raise BaseExceptionGroup(
                "IMAGE command log cleanup", ([primary] if primary else []) + failures
            ) from None
    if control._role_source_data(base / name) != result:  # noqa: SLF001
        raise RuntimeError("IMAGE command log changed")
    return result


def run(  # noqa: C901, PLR0912, PLR0915 -- One closed context, build and output lifetime.
    control: ModuleType,
    daemon: Any,  # noqa: ANN401 -- The existing owned engine daemon and physical timer.
    timer: int,
    path: Path,
    *,
    native_profile_builder: NativeProfileBuilder | None,
    operation_deadline_ns: int | None,
    retirement_deadline_ns: int | None,
) -> dict[str, object]:
    """Use only fixed role-owned paths and the authenticated original source inventory."""
    # The caller retains the actual builder through retirement, including a failed build.
    # No default, renewed allowance or exited Docker build process supplies that owner.
    if (
        native_profile_builder is None
        or type(operation_deadline_ns) is not int
        or type(retirement_deadline_ns) is not int
    ):
        raise RuntimeError("IMAGE seccomp build inputs unavailable")
    if os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
        raise RuntimeError("IMAGE protected owner refused")
    base = path.parent
    work = base / "source/work"
    if path.name != "p6-engine-prerequisite-mount" or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", base.name
    ):
        raise RuntimeError("IMAGE owner scope refused")
    if base.parent != Path("/scratch/linux-gate-installed-role"):
        raise RuntimeError("IMAGE owner parent refused")
    marker = control._role_source_data(base / "payload/p6-image-case.json")  # noqa: SLF001
    if marker != b'{"case":"p6-native-image-build"}':
        raise RuntimeError("IMAGE closed case refused")
    raw = control._role_source_data(base / "role-payload.json")  # noqa: SLF001
    document = json.loads(raw, object_pairs_hook=control._role_pairs)  # noqa: SLF001
    if (
        type(document) is not dict
        or set(document)
        != {"format", "head", "source_archive_sha256", "source_files", "source_sha256", "artifacts"}
        or document.get("format") != "linux-gate.p6-native-image-build-payload.v1"
        or type(document.get("head")) is not str
        or re.fullmatch(r"[0-9a-f]{40}", document["head"]) is None
        or type(document.get("source_files")) is not dict
        or type(document.get("artifacts")) is not dict
        or set(document["artifacts"])
        != _WHEELS | {"docker-29.10.1.tgz", "buildx-v0.39.1.linux-arm64", "p6-image-case.json"}
    ):
        raise RuntimeError("IMAGE source inventory refused")
    source_pins = json.dumps(document["source_files"], sort_keys=True, separators=(",", ":"))
    if hashlib.sha256(source_pins.encode("ascii")).hexdigest() != document["source_sha256"]:
        raise RuntimeError("IMAGE source inventory digest refused")
    source = control._role_source_census(work, document, timer)  # noqa: SLF001
    gate_path = work / "scripts/linux_gate.py"
    gate = control._release_gate(source["scripts/linux_gate.py"], str(gate_path))  # noqa: SLF001
    verifier, _bundle, context = control._release_modules(gate, source)  # noqa: SLF001
    target = verifier.Target("cp314", "manylinux_2_41_aarch64")
    profiles = native_profile_builder.build(
        operation_deadline_ns=operation_deadline_ns,
        retirement_deadline_ns=retirement_deadline_ns,
    )
    wheel_dir = path / "image-wheels"
    wheel_dir.mkdir(mode=0o700)
    descriptors: list[int] = []
    try:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        wheel_fd = os.open(wheel_dir, flags)
        descriptors.append(wheel_fd)
        payload_fd = os.open(base / "payload", flags)
        descriptors.append(payload_fd)
        root_fd = os.open(path, flags)
        descriptors.append(root_fd)
        wheels: dict[str, bytes] = {}
        for name in sorted(_WHEELS):
            data = control._role_file_bytes(payload_fd, name, control.ROLE_ARTIFACT_LIMIT)  # noqa: SLF001
            if document["artifacts"].get(name) != {
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data),
            }:
                raise RuntimeError("IMAGE wheel identity refused")
            control._role_write(wheel_fd, name, data, 0o444, timer)  # noqa: SLF001
            wheels[name] = data
        inventory = json.dumps(
            {"head": document["head"], "files": document["source_files"]},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
        control._role_write(root_fd, "image-inventory.json", inventory, 0o444, timer)  # noqa: SLF001
    finally:
        primary = sys.exception()
        failures: list[BaseException] = []
        for descriptor in reversed(descriptors):
            try:
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 -- Preserve all actual close failures.
                failures.append(error)
        if failures:
            raise BaseExceptionGroup(
                "IMAGE input descriptor cleanup", ([primary] if primary else []) + failures
            ) from None
    expected = context.context_files(
        source, wheels, target, source_head=document["head"], native_profiles=profiles
    )
    context_path = context.build_context(
        work,
        path / "image-inventory.json",
        wheel_dir,
        path / "image-context",
        target,
        native_profiles=profiles,
    )

    def check_context() -> None:
        files, directories = context._scan(context_path)  # noqa: SLF001 -- Original context verifier.
        expected_dirs = {
            p.as_posix() for name in expected for p in Path(name).parents if p != Path()
        }
        if files != set(expected) or directories != expected_dirs:
            raise RuntimeError("IMAGE context entries changed")
        for name, data in expected.items():
            control._role_active(timer)  # noqa: SLF001 -- Same original case timer.
            if context._read(context_path / name, verifier.MAX_MEMBER) != data:  # noqa: SLF001
                raise RuntimeError("IMAGE context bytes changed")

    check_context()
    env = {
        "PATH": str(path / "bin") + ":/usr/bin:/bin",
        "HOME": str(path / "home"),
        "DOCKER_CONFIG": str(path / "config"),
        "TMPDIR": str(path / "tmp"),
        "LANG": "C.UTF-8",
    }
    client = path / "bin/docker"
    before_load = _measurement(base)
    started_remaining = _remaining_ns(timer)
    build_log = _logged_command(
        control,
        daemon,
        base,
        client,
        (
            "--host",
            _SOCKET,
            "buildx",
            "build",
            "--platform",
            "linux/arm64",
            "--network",
            "host",
            "--allow",
            "network.host",
            "--provenance=false",
            "--sbom=false",
            "--load",
            "--tag",
            _IMAGE,
            str(context_path),
        ),
        env,
        "p6-image-build.log",
    )
    elapsed_ns = _elapsed_ns(timer, started_remaining)
    after_load = _measurement(base)
    image_id = (
        daemon.command(
            client, ("--host", _SOCKET, "image", "inspect", "--format", "{{.Id}}", _IMAGE), env
        )
        .strip()
        .decode("ascii")
    )
    if re.fullmatch(r"sha256:[0-9a-f]{64}", image_id) is None:
        raise RuntimeError("IMAGE identifier refused")
    build = {
        "elapsed_ns": elapsed_ns,
        "before": before_load,
        "after": after_load,
        "log": {"name": "p6-image-build.log", "sha256": hashlib.sha256(build_log).hexdigest()},
    }
    partial = json.dumps(
        {
            "head": document["head"],
            "context_sha256": hashlib.sha256(expected["context-manifest.json"]).hexdigest(),
            "image_id": image_id,
            "build": build,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    base_fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        control._role_write(base_fd, "p6-image-build.partial.json", partial, 0o444, timer)  # noqa: SLF001
    finally:
        primary = sys.exception()
        try:
            os.close(base_fd)
        except BaseException as error:
            if primary is not None:
                raise BaseExceptionGroup(
                    "IMAGE partial descriptor cleanup", [primary, error]
                ) from None
            raise
    output = base / "p6-image.tar"
    if output.exists() or output.is_symlink():
        raise RuntimeError("IMAGE output must be new")
    daemon.command(
        client, ("--host", _SOCKET, "image", "save", "--output", str(output), image_id), env
    )
    archive = _archive_receipt(control, timer, output)
    archive_record = json.dumps(
        {"head": document["head"], "image_id": image_id, "archive": archive},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    base_fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        control._role_write(base_fd, "p6-image-output.partial.json", archive_record, 0o444, timer)  # noqa: SLF001
    finally:
        primary = sys.exception()
        try:
            os.close(base_fd)
        except BaseException as error:
            if primary is not None:
                raise BaseExceptionGroup(
                    "IMAGE output record descriptor cleanup", [primary, error]
                ) from None
            raise
    prune_log = _logged_command(
        control,
        daemon,
        base,
        client,
        ("--host", _SOCKET, "system", "prune", "--all", "--force"),
        env,
        "p6-image-prune.log",
    )
    check_context()
    if control._role_source_census(work, document, timer) != source:  # noqa: SLF001
        raise RuntimeError("IMAGE source changed")
    return {
        "head": document["head"],
        "context_sha256": hashlib.sha256(expected["context-manifest.json"]).hexdigest(),
        "image_id": image_id,
        "build": build,
        "archive": archive,
        "prune_log_sha256": hashlib.sha256(prune_log).hexdigest(),
    }
