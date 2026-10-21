"""One guarded startup diagnostic: exact extraction/version only, never installation."""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import hashlib
import json
import math
import os
import platform
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

URL = "https://files.pythonhosted.org/packages/2e/36/dd6d86ab8e4dd4ec2b3ed09ccb3bb28864d86c4e1c31189f7753bd0c07c6/deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl"
WHEEL_SIZE = 96833408
WHEEL_SHA = "71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78"
WHEEL_NAME = "deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl"
VERSION = "0.2.1-rc.2"
PREFIX_NAME = "dsh-0.2.1-rc.2"
BINARY = "deepseek_harness_runtime/runtime/deepseek-harness-sdk-runtime-linux-arm64"
RG = BINARY + "-rg"
MARKER = ".verified-install.json"
WORKER_NAME = "install_verified_dsh_v6_startup_diagnostic.py"
JOB_NAME = "dsh-startup-diagnostic-job-v6"
JOB_OWNER = "verified-dsh-startup-diagnostic-job-v6-v1"
JOB_LIMIT = 32768
# Populated from the already hash-verified official wheel, not from downloaded metadata.
FILES: dict[str, tuple[int, str]] = {
    "deepseek_harness_runtime/__init__.py": (
        9354,
        "1effbedcbd20dcbe8594db04d5e5d7de6c3db1ddcbfc6ef59be37c8705f2294a",
    ),
    "deepseek_harness_runtime/_resources.py": (
        6571,
        "6908228669896af8ef61745841a647b86b941feffbcf1abfa4b60aa6a0332f9a",
    ),
    "deepseek_harness_runtime/deepseek-harness-runtime.json": (
        62,
        "ec73c74ade71bd942dc9937ef927bcb44240ee22041bf76237ac78824ce63ede",
    ),
    "deepseek_harness_runtime/runtime/deepseek-harness-sdk-runtime-linux-arm64": (
        320081024,
        "441f55592f9b24dcc774b98a162a7fe8cf8864a7f0a753936dc9fb3c95bb8381",
    ),
    "deepseek_harness_runtime/runtime/deepseek-harness-sdk-runtime-linux-arm64-rg": (
        4771240,
        "e152ea689d6e8420357e592f0d8253b96476c164118ca3e6e13074fa1705ddda",
    ),
    "deepseek_harness_runtime/runtime/linux-arm64/downloads.json": (
        6622,
        "17e2a0e35b2a93739075836b32c4885a149cff10133ed608500ee53b18e35736",
    ),
    "deepseek_harness_runtime/runtime/linux-arm64/office-skills/office/SKILL.md": (
        957,
        "d5b9c95af707c95ca5d2d92cd7af21d04811dd8e88b99518947bdde11f2d9885",
    ),
    "deepseek_harness_runtime/runtime/linux-arm64/office-skills/office/references/sidecar.md": (
        2510,
        "4ce0f056c6b483e124cd51dc6c9a104bece03392fac46125388007ab72d95f76",
    ),
    "deepseek_harness_runtime/runtime/linux-arm64/office-skills/office-docx/SKILL.md": (
        3725,
        "5c18a4368834b83494e45eef813143de6d723a2f348b54b013e4779ee3832b24",
    ),
    "deepseek_harness_runtime/runtime/linux-arm64/office-skills/office-export-pdf/SKILL.md": (
        1761,
        "f474f6e2daa61875f4a1e346a83bf566e934ef9469de7b04ca2d137b66630723",
    ),
    "deepseek_harness_runtime/runtime/linux-arm64/office-skills/office-pptx/SKILL.md": (
        4415,
        "3d2f09443f4ac82b4989ff100fc095c7b3e518dbb606df1c260ea1175eca056f",
    ),
    "deepseek_harness_runtime/runtime/linux-arm64/office-skills/office-recalculate/SKILL.md": (
        1723,
        "acc3729600af3660348944f0145f36359d60dabd349660947d6740d73feaceaf",
    ),
    "deepseek_harness_runtime/runtime/linux-arm64/office-skills/office-render/SKILL.md": (
        4841,
        "7ad77f63958bc5e69b1d5b2ebd2dac36eeaa4737563f72c7a941c2e22bfd551c",
    ),
    "deepseek_harness_runtime/runtime/linux-arm64/office-skills/office-xlsx/SKILL.md": (
        4579,
        "5b16d47b06d0b545c99c72f25ba6bd7063843adf2d487b1b0aee5b1f0d6db80e",
    ),
    "deepseek_harness_runtime_bin-0.2.1rc2.dist-info/METADATA": (
        10401,
        "cce1eb620492ca95fa01d79ec8223dd9b6be1ada58b958a8f7fc882c4a836ef8",
    ),
    "deepseek_harness_runtime_bin-0.2.1rc2.dist-info/WHEEL": (
        107,
        "87746839b403f78a3e72a749d14bf2e4c28162daefd3847ef523df8a167fcf1f",
    ),
    "deepseek_harness_runtime_bin-0.2.1rc2.dist-info/entry_points.txt": (
        54,
        "24203f9e7f8569b83343ea0ca088c2c3990ed0707d27a88ba6f7b04cacd45a7e",
    ),
    "deepseek_harness_runtime_bin-0.2.1rc2.dist-info/licenses/LICENSE": (
        1065,
        "ebb4f09972aee8608be255debaf78451a68e95c290f55c240dec2ecfa16ea6be",
    ),
    "deepseek_harness_runtime_bin-0.2.1rc2.dist-info/licenses/THIRD_PARTY_NOTICES.md": (
        25003,
        "aeea7aa256ede5349cc7903f56a859d54f10b82a45fba7dcce667eb69916dab0",
    ),
    "deepseek_harness_runtime_bin-0.2.1rc2.dist-info/RECORD": (
        2446,
        "325b494e7aadb5228691fc65d50a805aaed19bb270e7060028f0969d4cec5922",
    ),
}


class InstallError(Exception):
    """A bounded installation refused or failed without authorizing replacement."""


class DeadlineExpired(InstallError):
    """The operation exhausted its total time budget."""


@dataclass(frozen=True)
class Spec:
    url: str
    size: int
    sha256: str
    files: dict[str, tuple[int, str]]


class Deadline:
    def __init__(self, seconds=90.0, clock=time.monotonic):
        self.clock = clock
        self.end = clock() + seconds
        self.started = self.end - seconds
        self.phase_id = "start"
        self.phases = []
        self.probes = []

    def phase(self, identifier):
        self.remaining()
        self.phase_id = identifier
        self.phases.append(
            {
                "phase": identifier,
                "elapsed_seconds": round(self.clock() - self.started, 3),
            }
        )

    def remaining(self, cap=None):
        result = self.end - self.clock()
        if result <= 0:
            raise DeadlineExpired("total deadline exhausted")
        return min(result, cap) if cap is not None else result


@contextlib.contextmanager
def hard_deadline(seconds=90.0):
    """Bound blocking Linux operations as well as our cooperative chunk checks."""

    def expired(_signum, _frame):
        raise DeadlineExpired("90 second total deadline exhausted")

    previous = signal.signal(signal.SIGALRM, expired)
    previous_timer = signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield Deadline(seconds)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        if previous_timer[0]:
            signal.setitimer(signal.ITIMER_REAL, *previous_timer)


def platform_check():
    if platform.system() != "Linux" or platform.machine().lower() not in (
        "aarch64",
        "arm64",
    ):
        raise InstallError("requires actual Linux ARM64")
    value = os.confstr("CS_GNU_LIBC_VERSION")
    if not value or not value.startswith("glibc "):
        raise InstallError("requires glibc")
    version = tuple(int(part) for part in value.split()[1].split("."))
    if version < (2, 28):
        raise InstallError("requires glibc >= 2.28")
    return {"system": "Linux", "machine": platform.machine(), "libc": value}


def digest(path, deadline):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            deadline.remaining()
            value.update(block)
    return value.hexdigest()


def download(spec, target, deadline):
    """One exact HTTPS URL; redirect, excess bytes and truncated responses refuse."""
    if not spec.url.startswith("https://files.pythonhosted.org/packages/"):
        raise InstallError("unexpected download origin")

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, _request, _fp, _code, _message, _headers, _url):
            raise InstallError("download redirect refused")

    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(spec.url, timeout=deadline.remaining(15)) as response:
        if response.geturl() != spec.url:
            raise InstallError("download redirected")
        length = response.headers.get("Content-Length")
        if length is not None and int(length) != spec.size:
            raise InstallError("unexpected response length")
        count = 0
        with target.open("xb") as output:
            while block := response.read(min(1024 * 1024, spec.size - count + 1)):
                deadline.remaining()
                count += len(block)
                if count > spec.size:
                    raise InstallError("download exceeds pinned size")
                output.write(block)
        if count != spec.size:
            raise InstallError("truncated download")


def copy_staged(home, spec, target, deadline):
    """Copy the one fixed public wheel path, never arbitrary caller paths or links."""
    parent = home / "ai-setup"
    require_directory(parent, create=False)
    source = parent / WHEEL_NAME
    if not stat.S_ISREG(source.lstat().st_mode):
        raise InstallError("staged wheel must be a regular non-symlink file")
    descriptor = os.open(
        source,
        os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0),
    )
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size != spec.size:
            raise InstallError("staged wheel file type/size mismatch")
        count = 0
        value = hashlib.sha256()
        with target.open("xb") as output:
            while block := stream.read(min(1024 * 1024, spec.size - count + 1)):
                deadline.remaining()
                count += len(block)
                if count > spec.size:
                    raise InstallError("staged wheel exceeds pinned size")
                value.update(block)
                output.write(block)
        after = os.fstat(stream.fileno())
        if (
            count != spec.size
            or value.hexdigest() != spec.sha256
            or not os.path.samestat(before, after)
            or after.st_size != spec.size
        ):
            raise InstallError("staged wheel changed or hash mismatched")


def extract(spec, wheel, destination, deadline):
    if wheel.stat().st_size != spec.size or digest(wheel, deadline) != spec.sha256:
        raise InstallError("wheel size/hash mismatch")
    with zipfile.ZipFile(wheel) as archive:
        rows = archive.infolist()
        if len(rows) != len(spec.files) or {row.filename for row in rows} != set(
            spec.files
        ):
            raise InstallError("unexpected or duplicate wheel member")
        for row in rows:
            deadline.remaining()
            name = row.filename
            path = PurePosixPath(name)
            mode = row.external_attr >> 16
            if (
                path.is_absolute()
                or ".." in path.parts
                or "\\" in name
                or ":" in name
                or str(path) != name
                or row.is_dir()
                or stat.S_IFMT(mode) not in (0, stat.S_IFREG)
                or row.flag_bits & 1
            ):
                raise InstallError("unsafe wheel member")
            size, expected_hash = spec.files[name]
            if (
                row.file_size != size
                or row.compress_size > spec.size
                or row.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
            ):
                raise InstallError("wheel expansion/layout mismatch")
            target = destination.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            value = hashlib.sha256()
            count = 0
            with archive.open(row) as source, target.open("xb") as output:
                while block := source.read(min(1024 * 1024, size - count + 1)):
                    deadline.remaining()
                    count += len(block)
                    if count > size:
                        raise InstallError("wheel expansion exceeds pin")
                    value.update(block)
                    output.write(block)
            if count != size or value.hexdigest() != expected_hash:
                raise InstallError("member size/hash mismatch")
            target.chmod(0o755 if name in (BINARY, RG) else 0o644)
    for name in (BINARY, RG):
        with (destination / name).open("rb") as stream:
            header = stream.read(64)
        if (
            header[:6] != b"\x7fELF\x02\x01"
            or len(header) != 64
            or int.from_bytes(header[18:20], "little") != 183
        ):
            raise InstallError("not an ELF64 little-endian AArch64 binary")


OLD_WORKER_NAME = "install_verified_dsh_v4.py"
OLD_JOB_NAME = "dsh-install-job-v1"
OLD_JOB_ID = "51bc48a6232e4cc1b2776b5346326a0e"
OLD_SOURCE_SHA = "fe6ef143bb4bc8df9f7eab175fa9b013b73e90b40caa0b6a2440bc0d5420bedf"
OLD_SOURCE_SIZE = 41753
OLD_RECORDS = {
    "job.json": (
        389,
        "72eec43edc850e49704ab6175ae9597fa3455967d0f3ff732239bde918febc62",
    ),
    "result.json": (
        698,
        "485d134ffa88ddb5d34ca69ce8263f5d881b1f547f770c5c7344441683746b00",
    ),
    "worker.json": (
        193,
        "ee1ed31c649840c293434826971b00092ad3dd49853633618fa94de706903eda",
    ),
}


def diagnostic_usage():
    """Fixed best-effort kernel counters only; no proc/account/environment/file read."""
    try:
        import resource

        fields = (
            "ru_utime",
            "ru_stime",
            "ru_maxrss",
            "ru_minflt",
            "ru_majflt",
            "ru_inblock",
            "ru_oublock",
            "ru_nvcsw",
            "ru_nivcsw",
        )
        result = {}
        for name, kind in (
            ("self", resource.RUSAGE_SELF),
            ("children", resource.RUSAGE_CHILDREN),
        ):
            value = resource.getrusage(kind)
            row = {field: getattr(value, field) for field in fields}
            if any(
                type(item) not in (int, float) or not math.isfinite(item)
                for item in row.values()
            ):
                return {"available": False, "error": "InvalidCounters"}
            result[name] = row
        return {"available": True, "counters": result}
    except DeadlineExpired:
        raise
    except Exception:
        return {"available": False, "error": "CountersUnavailable"}


def safe_error_class(error):
    """Never serialize exception arguments, text or arbitrary donated type names."""
    names = (
        "TimeoutExpired",
        "DeadlineExpired",
        "InstallError",
        "OSError",
        "ValueError",
        "TypeError",
        "FileNotFoundError",
        "PermissionError",
        "BlockingIOError",
        "RuntimeError",
    )
    name = type(error).__name__
    return name if name in names else "OtherError"


def safe_child_diagnostic(value):
    """Closed primitive metadata only; donated keys/text never reach a receipt."""
    if type(value) is not dict:
        return {"stage": "unavailable"}
    result = {}
    if value.get("stage") in ("spawn", "drain", "wait", "cleanup"):
        result["stage"] = value["stage"]
    for key in ("elapsed_seconds", "timeout_seconds"):
        item = value.get(key)
        if type(item) in (int, float) and math.isfinite(item) and 0 <= item <= 10000:
            result[key] = item
    for key in ("stdout_bytes", "stderr_bytes"):
        item = value.get(key)
        if type(item) is int and 0 <= item <= 16385:
            result[key] = item
    for key in ("stdout_sha256", "stderr_sha256"):
        item = value.get(key)
        if (
            type(item) is str
            and len(item) == 64
            and all(c in "0123456789abcdef" for c in item)
        ):
            result[key] = item
    for key in ("primary_error", "cleanup_error"):
        item = value.get(key)
        if item in (
            "TimeoutExpired",
            "DeadlineExpired",
            "InstallError",
            "OSError",
            "ValueError",
            "TypeError",
            "FileNotFoundError",
            "PermissionError",
            "BlockingIOError",
            "RuntimeError",
            "OtherError",
            None,
        ):
            result[key] = item
    item = value.get("returncode")
    if item is None or type(item) is int:
        result["returncode"] = item
    if type(value.get("reaped")) is bool:
        result["reaped"] = value["reaped"]
    return result


def attach_child_diagnostic(
    error,
    *,
    stage,
    started,
    timeout,
    counts,
    hashes,
    process,
    primary=None,
    cleanup=None,
):
    """Diagnostics cannot replace the original exception or leak child text."""
    try:
        error._dsh_child_diagnostic = safe_child_diagnostic(
            {
                "stage": stage,
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "timeout_seconds": timeout,
                "stdout_bytes": counts[0],
                "stderr_bytes": counts[1],
                "stdout_sha256": hashes[0].hexdigest(),
                "stderr_sha256": hashes[1].hexdigest(),
                "returncode": None if process is None else process.returncode,
                "reaped": process is not None and process.returncode is not None,
                "primary_error": None if primary is None else safe_error_class(primary),
                "cleanup_error": None if cleanup is None else safe_error_class(cleanup),
            }
        )
    except DeadlineExpired:
        raise
    except Exception:
        pass


def previous_regular_bytes(path, size, expected, *, mode):
    """One fixed regular descriptor, exact bytes/owner/mode; never follow a link."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) != mode
            or before.st_size != size
        ):
            raise InstallError("previous diagnostic evidence has a foreign file shape")
        raw = stream.read(size + 1)
        after = os.fstat(stream.fileno())
    if (
        len(raw) != size
        or not os.path.samestat(before, after)
        or before.st_mtime_ns != after.st_mtime_ns
        or before.st_size != after.st_size
        or hashlib.sha256(raw).hexdigest() != expected
    ):
        raise InstallError("previous diagnostic evidence bytes changed")
    return raw


def recovery_preconditions(home):
    """Require both exact failed predecessors; no old-job takeover or publication."""
    setup = home / "ai-setup"
    require_directory(setup, create=False)
    groups = (
        (
            OLD_JOB_NAME,
            OLD_WORKER_NAME,
            OLD_SOURCE_SIZE,
            OLD_SOURCE_SHA,
            OLD_RECORDS,
            OLD_JOB_ID,
        ),
        (
            "dsh-install-job-v5-diagnostic",
            "install_verified_dsh_v5_diagnostic.py",
            53244,
            V5_SOURCE_SHA,
            V5_RECORDS,
            "63fbbb710ec846dd93d32664aae68d6c",
        ),
    )
    with contextlib.ExitStack() as held:
        for folder, source, size, digest_, records, job_id in groups:
            directory = setup / folder
            require_directory(directory, create=False)
            info = directory.lstat()
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise InstallError("previous directory ownership/mode changed")
            if {p.name for p in directory.iterdir()} != {*records, "lock"}:
                raise InstallError("previous terminal content set changed")
            lock = directory / "lock"
            info = lock.lstat()
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_size != 0
                or stat.S_IMODE(info.st_mode) != 0o600
            ):
                raise InstallError("previous lock changed")
            held.enter_context(job_lock(lock))
            previous_regular_bytes(setup / source, size, digest_, mode=0o644)
            values = {
                name: json.loads(
                    previous_regular_bytes(directory / name, count, digest, mode=0o600)
                )
                for name, (count, digest) in records.items()
            }
            result = values["result.json"]
            if (
                result.get("status") != "JOB_FAILED"
                or result.get("job_id") != job_id
                or result.get("install") is not None
                or result.get("verification") is not None
            ):
                raise InstallError("previous terminal is not the pinned failed job")
        _publication_absent(home)
    return {
        "previous_job_ids": [row[5] for row in groups],
        "old_locks_free": True,
        "publication_absent": True,
    }


def child_run(arguments, *, cwd, env, timeout):
    """Original live pipe bounds/group cleanup, with closed timeout-origin diagnostics."""
    started = time.monotonic()
    counts = [0, 0]
    hashes = [hashlib.sha256(), hashlib.sha256()]
    try:
        process = subprocess.Popen(
            arguments,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except BaseException as error:
        attach_child_diagnostic(
            error,
            stage="spawn",
            started=started,
            timeout=timeout,
            counts=counts,
            hashes=hashes,
            process=None,
            primary=error,
        )
        raise
    end = time.monotonic() + timeout
    buffers = [bytearray(), bytearray()]
    stage = "drain"
    primary = None
    try:
        with selectors.DefaultSelector() as selector:
            for index, stream in enumerate((process.stdout, process.stderr)):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, index)
            while selector.get_map():
                if process.poll() is not None:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
                remaining = end - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(arguments, timeout)
                for key, _mask in selector.select(min(remaining, 0.05)):
                    buffer = buffers[key.data]
                    block = os.read(key.fd, min(4096, 16385 - len(buffer)))
                    counts[key.data] += len(block)
                    hashes[key.data].update(block)
                    if not block:
                        selector.unregister(key.fileobj)
                    elif len(buffer) + len(block) > 16384:
                        raise InstallError(
                            "version/help output exceeds live 16 KiB cap"
                        )
                    else:
                        buffer.extend(block)
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(arguments, timeout)
            stage = "wait"
            code = process.wait(timeout=remaining)
            return code, bytes(buffers[0]), bytes(buffers[1])
    except BaseException as error:
        primary = error
        raise
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        try:
            process.wait(timeout=2)
        except BaseException as cleanup:
            attach_child_diagnostic(
                cleanup,
                stage="cleanup",
                started=started,
                timeout=timeout,
                counts=counts,
                hashes=hashes,
                process=process,
                primary=primary,
                cleanup=cleanup,
            )
            raise
        finally:
            if primary is not None:
                attach_child_diagnostic(
                    primary,
                    stage=stage,
                    started=started,
                    timeout=timeout,
                    counts=counts,
                    hashes=hashes,
                    process=process,
                    primary=primary,
                )
            process.stdout.close()
            process.stderr.close()


def smoke(prefix, scratch, deadline, runner):
    env = {
        "PATH": "/usr/bin:/bin",
        "DSH_HOME": str(scratch / "dsh-home"),
        "DSH_RESOURCE_CACHE": str(scratch / "resource-cache"),
        "XDG_CACHE_HOME": str(scratch / "cache"),
        "TMPDIR": str(scratch / "tmp"),
        "DSH_TELEMETRY_DISABLED": "1",
    }
    for key in (
        "BUN_INSTALL_CACHE_DIR",
        "npm_config_cache",
        "NPM_CONFIG_CACHE",
        "UV_CACHE_DIR",
        "PIP_CACHE_DIR",
        "PYTHONPYCACHEPREFIX",
    ):
        env[key] = str(scratch / "package-cache")
    # Preserve HOME exactly if set; never point it to another directory.
    if "HOME" in os.environ:
        env["HOME"] = os.environ["HOME"]
    for name in ("dsh-home", "resource-cache", "cache", "tmp", "cwd", "package-cache"):
        (scratch / name).mkdir()
    results = {}
    for name, args, cap in (
        ("version", ["--version"], 15),
        ("help", ["--profile", "headless", "--help"], 20),
    ):
        effective_timeout = deadline.remaining(cap)
        started = time.monotonic()
        probe = {
            "check": name,
            "cap_seconds": cap,
            "effective_timeout_seconds": effective_timeout,
            "resources_before": diagnostic_usage(),
            "status": "started",
        }
        if len(deadline.probes) >= 2:
            raise InstallError("diagnostic check record limit exceeded")
        deadline.probes.append(probe)
        try:
            code, output, errors = runner(
                [str(prefix / BINARY), *args],
                cwd=scratch / "cwd",
                env=env,
                timeout=effective_timeout,
            )
        except BaseException as error:
            probe.update(
                status="failed",
                error=safe_error_class(error),
                child=safe_child_diagnostic(
                    getattr(error, "_dsh_child_diagnostic", None)
                ),
            )
            raise
        else:
            probe.update(
                status="returned",
                exit=code,
                stdout_bytes=len(output),
                stderr_bytes=len(errors),
                stdout_sha256=hashlib.sha256(output).hexdigest(),
                stderr_sha256=hashlib.sha256(errors).hexdigest(),
            )
        finally:
            probe.update(
                elapsed_seconds=round(time.monotonic() - started, 3),
                resources_after=diagnostic_usage(),
            )
        deadline.remaining()
        if code != 0 or (name == "version" and output.strip() != VERSION.encode()):
            raise InstallError("official binary version/help check failed")
        if name == "help" and b"Usage: dsh --profile headless" not in output:
            raise InstallError("unexpected official headless help")
        probe["status"] = "passed"
        results[name] = {
            "exit": code,
            "stdout_sha256": hashlib.sha256(output).hexdigest(),
            "stderr_sha256": hashlib.sha256(errors).hexdigest(),
        }
    return results


def launcher_bytes(prefix):
    # shlex.quote supports explicit test homes containing spaces or single quotes.
    import shlex

    executable = shlex.quote(str(prefix / BINARY))
    return (
        f'#!/bin/sh\n: "${{DSH_HOME:=$HOME/.dsh}}"\nexport DSH_HOME\nexec {executable} "$@"\n'
    ).encode("utf-8")


def manifest(spec):
    return {
        "owner": "verified-dsh-installer-v1",
        "version": VERSION,
        "wheel_sha256": spec.sha256,
        "files": {
            name: {"size": size, "sha256": sha}
            for name, (size, sha) in sorted(spec.files.items())
        },
    }


def validate_tree(prefix, spec, deadline):
    if prefix.is_symlink() or not prefix.is_dir():
        raise InstallError("installation prefix is unavailable or foreign")
    found = set()
    directories = {
        str(parent)
        for name in spec.files
        for parent in PurePosixPath(name).parents
        if str(parent) != "."
    }
    for path in prefix.rglob("*"):
        deadline.remaining()
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise InstallError("installation contains an unexpected file type")
        if path.is_file():
            found.add(path.relative_to(prefix).as_posix())
        elif path.relative_to(prefix).as_posix() not in directories:
            raise InstallError("installation contains an unexpected directory")
    if found != set(spec.files) | {MARKER}:
        raise InstallError("installation layout is foreign or changed")
    marker = prefix / MARKER
    if marker.stat().st_size > 16384 or json.loads(
        marker.read_text(encoding="utf-8")
    ) != manifest(spec):
        raise InstallError("installation ownership marker mismatch")
    for name, (size, sha) in spec.files.items():
        target = prefix / name
        if target.stat().st_size != size or digest(target, deadline) != sha:
            raise InstallError("installed member changed")
        if name in (BINARY, RG) and not os.access(target, os.X_OK):
            raise InstallError("installed executable permission changed")


def no_replace(source, destination):
    """Linux/glibc atomic publication must refuse even an existing empty directory."""
    library = ctypes.CDLL(None, use_errno=True)
    operation = library.renameat2
    operation.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    operation.restype = ctypes.c_int
    if operation(-100, os.fsencode(source), -100, os.fsencode(destination), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(destination))


def require_directory(path, *, create=True):
    """Do not follow preexisting symlinked parents into unrelated locations."""
    if not path.is_absolute():
        raise InstallError("requires absolute installation home")
    for part in reversed((path, *path.parents)):
        if part.is_symlink():
            raise InstallError("symlinked installation directory refused")
        if part.exists() and not part.is_dir():
            raise InstallError("installation parent is not a directory")
    if create:
        path.mkdir(parents=True, exist_ok=True)


def check_installed(
    home, *, spec, deadline, runner=child_run, host_check=platform_check
):
    deadline.phase("platform")
    host = host_check()
    prefix = home / ".local/opt" / PREFIX_NAME
    launcher = home / ".local/bin/dsh"
    require_directory(home, create=False)
    # Check mode never creates .local/opt/bin or touches application profile paths.
    for path in (home / ".local", prefix.parent, launcher.parent):
        if path.is_symlink():
            raise InstallError("symlinked installation parent refused")
    deadline.phase("readback-before-checks")
    readback(prefix, launcher, spec, deadline)
    with tempfile.TemporaryDirectory(prefix="dsh-check-") as temporary:
        deadline.phase("vendor-version-help")
        receipts = smoke(prefix, Path(temporary), deadline, runner)
    deadline.phase("final-readback")
    actual_launcher_hash = readback(prefix, launcher, spec, deadline)
    return {
        "status": "verified",
        "host": host,
        "version": VERSION,
        "prefix": str(prefix),
        "binary_sha256": spec.files[BINARY][1],
        "launcher_sha256": actual_launcher_hash,
        "resource_manifest": manifest(spec),
        "checks": receipts,
        "account_files_read": False,
        "model_calls": 0,
    }


def readback(prefix, launcher, spec, deadline):
    """Read the actual installed tree and launcher at the final bounded boundary."""
    validate_tree(prefix, spec, deadline)
    expected = launcher_bytes(prefix)
    if (
        launcher.is_symlink()
        or not launcher.is_file()
        or launcher.stat().st_size != len(expected)
    ):
        raise InstallError("launcher is missing or foreign")
    actual = launcher.read_bytes()
    if actual != expected:
        raise InstallError("launcher is foreign")
    if not os.access(launcher, os.X_OK):
        raise InstallError("launcher is not executable")
    deadline.remaining()
    return hashlib.sha256(actual).hexdigest()


def install(
    home,
    *,
    spec,
    deadline,
    downloader=download,
    runner=child_run,
    host_check=platform_check,
    publisher=no_replace,
    after_publish=lambda: None,
):
    deadline.phase("platform")
    host_check()
    require_directory(home)
    opt, bindir = home / ".local/opt", home / ".local/bin"
    prefix, launcher = opt / PREFIX_NAME, bindir / "dsh"
    if (
        prefix.exists()
        or prefix.is_symlink()
        or launcher.exists()
        or launcher.is_symlink()
    ):
        return check_installed(
            home, spec=spec, deadline=deadline, runner=runner, host_check=host_check
        )
    require_directory(opt)
    require_directory(bindir)
    published = False
    linked = False
    identity = None
    launcher_identity = None
    try:
        with tempfile.TemporaryDirectory(prefix=".dsh-stage-", dir=opt) as temporary:
            stage = Path(temporary)
            wheel, payload = stage / "runtime.whl", stage / "payload"
            payload.mkdir(mode=0o700)
            deadline.phase("wheel-acquire")
            downloader(spec, wheel, deadline)
            deadline.remaining()
            deadline.phase("wheel-extract")
            extract(spec, wheel, payload, deadline)
            scratch = stage / "probe"
            scratch.mkdir()
            deadline.phase("vendor-version-help")
            checks = smoke(payload, scratch, deadline, runner)
            (payload / MARKER).write_text(
                json.dumps(manifest(spec), sort_keys=True) + "\n", encoding="utf-8"
            )
            deadline.remaining()
            deadline.phase("prefix-publish")
            identity = payload.stat()
            published = True
            publisher(payload, prefix)
            after_publish()
            deadline.remaining()
            deadline.phase("launcher-publish")
            temporary_launcher = stage / "launcher"
            temporary_launcher.write_bytes(launcher_bytes(prefix))
            temporary_launcher.chmod(0o755)
            # Atomic, refuses any concurrently created launcher; never replaces one.
            launcher_identity = temporary_launcher.stat()
            linked = True
            os.link(temporary_launcher, launcher)
            deadline.remaining()
            # Readback verifies every installed byte after publication.
            deadline.phase("final-readback")
            actual_launcher_hash = readback(prefix, launcher, spec, deadline)
            return {
                "status": "installed",
                "version": VERSION,
                "prefix": str(prefix),
                "launcher_sha256": actual_launcher_hash,
                "binary_sha256": spec.files[BINARY][1],
                "checks": checks,
                "account_files_read": False,
                "model_calls": 0,
            }
    except BaseException:
        if (
            linked
            and launcher.exists()
            and os.path.samestat(launcher.lstat(), launcher_identity)
        ):
            launcher.unlink()
        if published and prefix.exists() and os.path.samestat(prefix.lstat(), identity):
            shutil.rmtree(prefix)
        raise


def small_json(path):
    """Read one bounded regular metadata file without following a final symlink."""
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_size > JOB_LIMIT
        or info.st_uid != os.getuid()
    ):
        raise InstallError("foreign job metadata")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        raw = stream.read(JOB_LIMIT + 1)
    if len(raw) > JOB_LIMIT:
        raise InstallError("job metadata too large")
    return json.loads(raw)


def publish_json(path, value):
    """Exclusive atomic metadata publication; never overwrite any existing object."""
    raw = (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode()
    if len(raw) > JOB_LIMIT:
        raise InstallError("job result too large")
    temporary = path.with_name(path.name + ".pending")
    descriptor = os.open(
        temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def process_identity(pid):
    """Known PID metadata only; never inspect cmdline, environment or account files."""
    base = Path("/proc") / str(pid)
    raw = (base / "task" / str(pid) / "stat").read_text(encoding="utf-8")
    if len(raw) > 8192:
        raise InstallError("unexpected process metadata")
    fields = raw.rsplit(")", 1)[1].split()
    return {
        "pid": pid,
        "uid": base.stat().st_uid,
        "start_ticks": int(fields[19]),
        "pgid": int(fields[2]),
        "sid": int(fields[3]),
        "boot_id": Path("/proc/sys/kernel/random/boot_id")
        .read_text(encoding="ascii")
        .strip(),
    }


@contextlib.contextmanager
def job_lock(path):
    import fcntl

    descriptor = os.open(path, os.O_RDWR | os.O_NOFOLLOW)
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_size != 0
            or info.st_uid != os.getuid()
        ):
            raise InstallError("foreign job lock")
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(descriptor)


@contextlib.contextmanager
def worker_job_lock(path):
    """Wait at most five seconds for a brief status read, never retry worker work."""
    until = time.monotonic() + 5
    with contextlib.ExitStack() as held:
        while True:
            try:
                held.enter_context(job_lock(path))
                break
            except BlockingIOError:
                remaining = until - time.monotonic()
                if remaining <= 0:
                    raise InstallError("owned worker lock unavailable") from None
                time.sleep(min(0.02, remaining))
        yield


def source_identity(home):
    source = home / "ai-setup" / WORKER_NAME
    require_directory(source.parent, create=False)
    for path in (source, Path(__file__)):
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > 131072:
            raise InstallError("worker source must be an unchanged regular file")
    actual = hashlib.sha256(source.read_bytes()).hexdigest()
    if actual != hashlib.sha256(Path(__file__).read_bytes()).hexdigest():
        raise InstallError("worker source differs from reviewed current script")
    return actual


def owned_job(home):
    directory = home / "ai-setup" / JOB_NAME
    require_directory(directory.parent, create=False)
    info = directory.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise InstallError("foreign job directory")
    allowed = {
        "job.json",
        "worker.json",
        "lock",
        "result.json",
        "job.json.pending",
        "worker.json.pending",
        "result.json.pending",
    }
    if any(
        path.name not in allowed or path.is_symlink() for path in directory.iterdir()
    ):
        raise InstallError("foreign job directory contents")
    record = small_json(directory / "job.json")
    expected = {
        "owner": JOB_OWNER,
        "version": VERSION,
        "source_sha256": source_identity(home),
        "source_name": WORKER_NAME,
        "wheel_sha256": WHEEL_SHA,
        "wheel_size": WHEEL_SIZE,
    }
    if (
        not isinstance(record, dict)
        or any(record.get(k) != v for k, v in expected.items())
        or set(record) != set(expected) | {"job_id", "started_monotonic"}
        or type(record["job_id"]) is not str
        or len(record["job_id"]) != 32
        or any(c not in "0123456789abcdef" for c in record["job_id"])
        or type(record["started_monotonic"]) not in (int, float)
        or not math.isfinite(record["started_monotonic"])
    ):
        raise InstallError("foreign job owner record")
    return directory, record


def terminal_valid(result, owner):
    """Every terminal status has a closed schema, including partial failures."""
    try:
        return _terminal_metadata_valid(result, owner)
    except (ValueError, TypeError, OverflowError, KeyError):
        return False


def staged_job_status(home, *, identity_reader=process_identity):
    """Historical terminal receipt or proven live identity; no vendor/large hashes."""
    try:
        directory, owner = owned_job(home)
        result_path = directory / "result.json"
        if result_path.exists() or result_path.is_symlink():
            result = small_json(result_path)
            if not terminal_valid(result, owner):
                raise InstallError("invalid terminal job receipt")
            return result
        worker = small_json(directory / "worker.json")
        if (
            not isinstance(worker, dict)
            or set(worker) != {"job_id", "identity"}
            or worker["job_id"] != owner["job_id"]
            or not isinstance(worker["identity"], dict)
        ):
            raise InstallError("invalid worker identity")
        expected = worker["identity"]
        if (
            type(expected.get("pid")) is not int
            or expected.get("uid") != os.getuid()
            or expected.get("pgid") != expected["pid"]
            or expected.get("sid") != expected["pid"]
            or identity_reader(expected["pid"]) != expected
        ):
            raise InstallError("worker identity is not live")
        try:
            with job_lock(directory / "lock"):
                pass
        except BlockingIOError:
            return {
                "status": "JOB_RUNNING",
                "job_id": owner["job_id"],
                "phase": "owned-worker-live",
                "source_sha256": owner["source_sha256"],
            }
        raise InstallError("no worker owns the job lock")
    except (OSError, ValueError, InstallError, KeyError, IndexError):
        return {"status": "JOB_UNKNOWN", "phase": "unconfirmed-metadata-or-worker"}


def start_worker(argv, *, cwd, env):
    process = subprocess.Popen(
        argv,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
    )
    return process.pid


def start_staged_job(home, *, launcher=start_worker, identity_reader=process_identity):
    """A created job is never replaced or retried; JOB_STARTED is not installation."""
    source_sha = source_identity(home)
    directory = home / "ai-setup" / JOB_NAME
    if directory.exists() or directory.is_symlink():
        return staged_job_status(home, identity_reader=identity_reader)
    try:
        recovery_preconditions(home)
    except BlockingIOError:
        return {"status": "JOB_UNKNOWN", "phase": "previous-lock-busy"}
    try:
        directory.mkdir(mode=0o700)
    except FileExistsError:
        return staged_job_status(home, identity_reader=identity_reader)
    owner = {
        "owner": JOB_OWNER,
        "version": VERSION,
        "source_sha256": source_sha,
        "source_name": WORKER_NAME,
        "wheel_sha256": WHEEL_SHA,
        "wheel_size": WHEEL_SIZE,
        "job_id": uuid.uuid4().hex,
        "started_monotonic": time.monotonic(),
    }
    publish_json(directory / "job.json", owner)
    descriptor = os.open(
        directory / "lock", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
    )
    os.close(descriptor)
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin"}
    if "HOME" in os.environ:
        env["HOME"] = os.environ["HOME"]
    try:
        pid = launcher(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                str(home / "ai-setup" / WORKER_NAME),
                "--run-staged-install-job",
            ],
            cwd=home / "ai-setup",
            env=env,
        )
        identity = identity_reader(pid)
        if (
            identity.get("pid") != pid
            or identity.get("uid") != os.getuid()
            or identity.get("pgid") != pid
            or identity.get("sid") != pid
        ):
            raise InstallError("new worker identity unavailable")
        publish_json(
            directory / "worker.json", {"job_id": owner["job_id"], "identity": identity}
        )
        return {
            "status": "JOB_STARTED",
            "purpose": PURPOSE_DIAGNOSTIC,
            "job_id": owner["job_id"],
            "source_sha256": source_sha,
            "install_budget_seconds": 900,
            "verification_budget_seconds": 90,
            "installed": False,
        }
    except (OSError, ValueError, InstallError) as error:
        result = {
            "status": "JOB_START_FAILED",
            "purpose": PURPOSE_DIAGNOSTIC,
            "installed": False,
            "owner": JOB_OWNER,
            "job_id": owner["job_id"],
            "source_sha256": source_sha,
            "wheel_sha256": WHEEL_SHA,
            "phase": "worker-launch-or-identity",
            "error": safe_error_class(error),
            "install": None,
            "verification": None,
        }
        publish_json(directory / "result.json", result)
        return result


def run_staged_job(
    home,
    *,
    diagnose_action=None,
    verify_action=None,
    identity_reader=process_identity,
    install_budget=900,
    check_budget=90,
):
    """One owned diagnostic job: extraction/version900 then metadata-only check90."""
    if diagnose_action is None:
        diagnose_action = diagnose_startup
    if verify_action is None:
        verify_action = verify_diagnostic
    if not (0 < install_budget <= 900 and 0 < check_budget <= 90):
        raise InstallError("worker budget outside fixed maximum")
    directory, owner = owned_job(home)
    until = time.monotonic() + 5
    while not (directory / "worker.json").exists() and time.monotonic() < until:
        time.sleep(0.02)
    worker = small_json(directory / "worker.json")
    if worker != {"job_id": owner["job_id"], "identity": identity_reader(os.getpid())}:
        raise InstallError("this process is not the owned worker")
    with worker_job_lock(directory / "lock"):
        if (directory / "result.json").exists():
            raise InstallError("job already has a terminal receipt")
        first = last = None
        deadline = None
        operation = "diagnostic"
        try:
            spec = Spec(URL, WHEEL_SIZE, WHEEL_SHA, FILES)
            with hard_deadline(install_budget) as deadline:
                deadline.phase("recovery-preconditions")
                recovery_preconditions(home)
                first = diagnose_action(home, spec=spec, deadline=deadline)
            first.update(
                probe_diagnostics=deadline.probes,
                phases=deadline.phases,
                elapsed_seconds=round(deadline.clock() - deadline.started, 3),
            )
            operation = "diagnostic-verification"
            with hard_deadline(check_budget) as deadline:
                last = verify_action(home, diagnostic=first, deadline=deadline)
            result = {
                "status": "JOB_SUCCEEDED",
                "diagnostic": first,
                "verification": last,
            }
        except BaseException as error:
            result = {
                "status": "JOB_FAILED",
                "diagnostic": first,
                "verification": last,
                "error": safe_error_class(error),
                "operation": operation,
                "probe_diagnostics": deadline.probes if deadline else [],
                "phase": deadline.phase_id if deadline else operation,
                "phases": deadline.phases if deadline else [],
            }
        result.update(
            owner=JOB_OWNER,
            job_id=owner["job_id"],
            source_sha256=owner["source_sha256"],
            wheel_sha256=WHEEL_SHA,
            install_budget_seconds=install_budget,
            verification_budget_seconds=check_budget,
            purpose=PURPOSE_DIAGNOSTIC,
            installed=False,
            install=None,
        )
        if not terminal_valid(result, owner):
            result.update(
                status="JOB_FAILED",
                error="InvalidReceipt",
                phase="terminal-validation",
                operation="terminal-validation",
                diagnostic=None,
                verification=None,
                probe_diagnostics=[],
                phases=[],
            )
        if not terminal_valid(result, owner):
            raise InstallError("invalid closed terminal receipt")
        publish_json(directory / "result.json", result)
        return result


"""Builder input only: bounded startup observation and explicit diagnostic lifecycle."""

from types import FunctionType
from threading import current_thread, main_thread

PURPOSE_DIAGNOSTIC = "startup-diagnostic"
SAMPLE_SLOTS = (0, 1, 3, 7, 12)
MAX_THREADS = 4
MAX_TASK_ENTRIES = 5
SAMPLE_BYTES = 16384
V5_RECORDS = {
    "job.json": (
        414,
        "653137f7c891a799929aebbbf4580d2fbdd333ff982499c4fd6448c9d8e50841",
    ),
    "worker.json": (
        193,
        "f486c8daf54386e9b4b7bab2bf1e3fe1f1082862caebb2afe35e25b4a32d96aa",
    ),
    "result.json": (
        2144,
        "38511301939072e7667f1b3739623f776149c37ffc50d55298b7aa4110eaecae",
    ),
}
V5_SOURCE_SHA = "7188ab7141132a61a6e0c1341b84d608acc96ab46b43e737f742aa067cd97529"
WCHAN_NAMES = frozenset(
    (
        "futex_wait",
        "futex_wait_queue",
        "futex_wait_queue_me",
        "do_futex",
        "wait_woken",
        "io_schedule",
        "folio_wait_bit_common",
        "wait_on_page_bit_common",
        "wait_on_page_locked_killable",
        "balance_dirty_pages",
        "pipe_read",
        "pipe_write",
        "do_wait",
        "do_epoll_wait",
        "ep_poll",
        "hrtimer_nanosleep",
        "schedule_hrtimeout_range_clock",
    )
)
_EXPIRED_CODE = next(
    value
    for value in hard_deadline.__wrapped__.__code__.co_consts
    if isinstance(value, type(hard_deadline.__wrapped__.__code__))
    and value.co_name == "expired"
)


class SampleSliceExpired(Exception):
    """One metadata slice expired; no error text is serialized."""


@contextlib.contextmanager
def sampling_slice(child_end):
    """Nest a stricter sampling timer without renewing an outer hard deadline."""
    if current_thread() is not main_thread():
        yield "unsupported-thread"
        return
    handler = signal.getsignal(signal.SIGALRM)
    started = time.monotonic()
    previous, interval = signal.getitimer(signal.ITIMER_REAL)
    if (
        type(handler) is not FunctionType
        or handler.__code__ is not _EXPIRED_CODE
        or handler.__globals__ is not globals()
        or interval != 0
    ):
        yield "unsupported-timer"
        return
    outer_end = started + previous
    if previous <= 0:
        raise DeadlineExpired("outer deadline already exhausted")
    remaining_child = child_end - time.monotonic()
    remaining_outer = outer_end - time.monotonic()
    if remaining_outer <= 0:
        raise DeadlineExpired("outer deadline already exhausted")
    if remaining_child <= 0:
        yield "child-ended"
        return
    sample_end = min(started + 0.020, child_end, outer_end)

    def expired(_signum, _frame):
        if time.monotonic() >= outer_end:
            raise DeadlineExpired("outer deadline expired during sampling")
        raise SampleSliceExpired()

    try:
        signal.signal(signal.SIGALRM, expired)
        now = time.monotonic()
        if now >= outer_end:
            raise DeadlineExpired("outer deadline expired before sampling")
        if now >= sample_end:
            raise SampleSliceExpired()
        signal.setitimer(signal.ITIMER_REAL, sample_end - now)
        now = time.monotonic()
        if now >= outer_end:
            raise DeadlineExpired("outer deadline expired before sampling")
        if now >= sample_end:
            raise SampleSliceExpired()
        yield "ready"
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, handler)
        remaining = outer_end - time.monotonic()
        if remaining <= 0:
            raise DeadlineExpired("outer deadline exhausted during sampling")
        signal.setitimer(signal.ITIMER_REAL, remaining)
        if time.monotonic() >= outer_end:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise DeadlineExpired("outer deadline exhausted during timer restoration")


@contextlib.contextmanager
def _proc_dir(name, parent=None):
    descriptor = os.open(
        name,
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
        dir_fd=parent,
    )
    try:
        if os.fstat(descriptor).st_uid != os.getuid():
            raise PermissionError("owned process metadata unavailable")
        yield descriptor
    finally:
        with contextlib.suppress(OSError):
            os.close(descriptor)


def _proc_bytes(directory, name, cap, token=False):
    descriptor = os.open(
        name,
        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
        dir_fd=directory,
    )
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError("metadata is not regular")
        if not token:
            raw = os.read(descriptor, cap + 1)
            if len(raw) > cap:
                raise ValueError("metadata bound")
            return raw
        value = bytearray()
        for _index in range(cap):
            byte = os.read(descriptor, 1)
            if not byte or byte in (b" ", b"\n", b"\t"):
                return bytes(value)
            value.extend(byte)
        raise ValueError("metadata token bound")
    finally:
        with contextlib.suppress(OSError):
            os.close(descriptor)


def _native_uint(token):
    if not token or len(token) > 20 or not token.isascii() or not token.isdigit():
        raise ValueError("invalid native counter")
    value = int(token)
    if value > 2**64 - 1:
        raise ValueError("native counter overflow")
    return value


def _thread_stat(directory, tid):
    raw = _proc_bytes(directory, "stat", 8192)
    if _native_uint(raw.split(b" ", 1)[0]) != tid:
        raise ValueError("thread metadata mismatch")
    fields = raw.rsplit(b")", 1)[1].split()
    if len(fields) < 20:
        raise ValueError("short native stat")
    state = fields[0].decode("ascii")
    return {
        "tid": tid,
        "state": state if len(state) == 1 and state in "RSDZTtXxKWPI" else "OTHER",
        "minor_faults": _native_uint(fields[7]),
        "major_faults": _native_uint(fields[9]),
        "user_ticks": _native_uint(fields[11]),
        "system_ticks": _native_uint(fields[12]),
        "reported_threads": _native_uint(fields[17]),
        "start_ticks": _native_uint(fields[19]),
        "pgid": _native_uint(fields[2]),
        "sid": _native_uint(fields[3]),
    }


def _metadata_reason(error):
    if isinstance(error, PermissionError):
        return "denied"
    if isinstance(error, (FileNotFoundError, ProcessLookupError)):
        return "vanished"
    if isinstance(error, OSError):
        return "unavailable"
    return "malformed"


def _thread_observation(task, tid):
    with _proc_dir(str(tid), task) as directory:
        before = _thread_stat(directory, tid)
        try:
            raw = _proc_bytes(directory, "wchan", 64).strip().decode("ascii")
            before["wchan"] = (
                "ZERO" if raw == "0" else raw if raw in WCHAN_NAMES else "OTHER"
            )
        except (OSError, UnicodeError, ValueError) as error:
            before["wchan"] = "UNAVAILABLE"
            before["wchan_reason"] = _metadata_reason(error)
        try:
            token = _proc_bytes(directory, "syscall", 24, token=True)
            if token == b"running":
                before["syscall"] = "RUNNING"
            else:
                value = int(token)
                if not (-1 <= value <= 2**31 - 1) or token != str(value).encode():
                    raise ValueError("invalid syscall number")
                before["syscall"] = value
        except (OSError, ValueError) as error:
            before["syscall"] = "UNAVAILABLE"
            before["syscall_reason"] = _metadata_reason(error)
        after = _thread_stat(directory, tid)
        if (before["start_ticks"], before["pgid"], before["sid"]) != (
            after["start_ticks"],
            after["pgid"],
            after["sid"],
        ):
            raise ValueError("thread identity changed")
        return before


class StartupSampler:
    """Five finite observations of one newly owned process, never global discovery."""

    def __init__(self, process, end, timeout, observations):
        self.process, self.end = process, end
        self.started = end - timeout
        self.observations = observations
        self.slot = 0
        self.anchor = None
        try:
            ticks = os.sysconf("SC_CLK_TCK")
            self.clock_ticks = (
                ticks if type(ticks) is int and 0 < ticks <= 100000 else None
            )
        except (OSError, ValueError):
            self.clock_ticks = None

    def snapshot(self):
        pid = self.process.pid
        descriptor = os.open(
            "/proc/sys/kernel/random/boot_id",
            os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
        )
        try:
            boot = os.read(descriptor, 65).strip().decode("ascii")
            if len(boot) != 36 or any(c not in "0123456789abcdef-" for c in boot):
                raise ValueError("invalid boot identity")
        finally:
            with contextlib.suppress(OSError):
                os.close(descriptor)
        with _proc_dir("/proc/" + str(pid)) as process_dir:
            with _proc_dir("task", process_dir) as task:
                with _proc_dir(str(pid), task) as leader:
                    first = _thread_stat(leader, pid)
                identity = (
                    pid,
                    os.getuid(),
                    first["start_ticks"],
                    first["pgid"],
                    first["sid"],
                    boot,
                )
                if first["pgid"] != pid or first["sid"] != pid:
                    raise ValueError("owned process session changed")
                if self.anchor is not None and identity != self.anchor:
                    raise ValueError("owned process identity changed")
                self.anchor = identity
                tids, examined = [pid], 0
                with os.scandir(task) as entries:
                    for entry in entries:
                        examined += 1
                        name = entry.name
                        if not name.isascii() or not name.isdigit() or len(name) > 10:
                            raise ValueError("foreign task entry")
                        tid = int(name)
                        if tid != pid and len(tids) < MAX_THREADS:
                            tids.append(tid)
                        if examined == MAX_TASK_ENTRIES:
                            break
                rows = []
                for tid in tids:
                    try:
                        rows.append(_thread_observation(task, tid))
                    except (OSError, ValueError, UnicodeError, IndexError) as error:
                        rows.append(
                            {"tid": tid, "unavailable": _metadata_reason(error)}
                        )
                with _proc_dir(str(pid), task) as leader:
                    last = _thread_stat(leader, pid)
                if (last["start_ticks"], last["pgid"], last["sid"]) != (
                    first["start_ticks"],
                    pid,
                    pid,
                ):
                    raise ValueError("owned process identity changed")
                return {
                    "available": True,
                    "pid": pid,
                    "uid": os.getuid(),
                    "boot_id": boot,
                    "start_ticks": first["start_ticks"],
                    "reported_threads": first["reported_threads"],
                    "directory_entries_examined": examined,
                    "directory_partial": examined == MAX_TASK_ENTRIES,
                    "threads_partial": first["reported_threads"] > len(rows)
                    or any("unavailable" in row for row in rows),
                    "counter_scope": "observed-thread-only",
                    "threads": rows,
                    "clock_ticks_per_second": self.clock_ticks,
                }

    def maybe(self):
        now = time.monotonic()
        if (
            self.slot >= len(SAMPLE_SLOTS)
            or now >= self.end
            or self.process.poll() is not None
        ):
            return
        elapsed = now - self.started
        if elapsed < SAMPLE_SLOTS[self.slot]:
            return
        slot = self.slot
        while self.slot < len(SAMPLE_SLOTS) and SAMPLE_SLOTS[self.slot] <= elapsed:
            slot, self.slot = self.slot, self.slot + 1
        try:
            with sampling_slice(self.end) as state:
                row = (
                    self.snapshot()
                    if state == "ready"
                    else {"available": False, "reason": state}
                )
        except SampleSliceExpired:
            row = {"available": False, "reason": "slice-expired"}
        except (OSError, ValueError, UnicodeError, IndexError) as error:
            row = {"available": False, "reason": _metadata_reason(error)}
        row.update(
            slot=SAMPLE_SLOTS[slot],
            elapsed_seconds=round(time.monotonic() - self.started, 3),
        )
        proposed = [*self.observations, row]
        if len(json.dumps(proposed, allow_nan=False).encode()) <= SAMPLE_BYTES:
            self.observations.append(row)
        else:
            self.slot = len(SAMPLE_SLOTS)
            tail = {"available": False, "reason": "metadata-limit", "truncated": True}
            while (
                self.observations
                and len(json.dumps([*self.observations, tail]).encode()) > SAMPLE_BYTES
            ):
                self.observations.pop()
            self.observations.append(tail)


def diagnostic_child_run(arguments, *, cwd, env, timeout, observations):
    """Original runner mechanics plus bounded metadata; outer expiry has priority."""
    started = time.monotonic()
    counts, hashes = [0, 0], [hashlib.sha256(), hashlib.sha256()]
    try:
        process = subprocess.Popen(
            arguments,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except BaseException as error:
        attach_child_diagnostic(
            error,
            stage="spawn",
            started=started,
            timeout=timeout,
            counts=counts,
            hashes=hashes,
            process=None,
            primary=error,
        )
        raise
    end = time.monotonic() + timeout
    sampler = StartupSampler(process, end, timeout, observations)
    buffers, primary, cleanup_error, stage = (
        [bytearray(), bytearray()],
        None,
        None,
        "drain",
    )
    try:
        with selectors.DefaultSelector() as selector:
            for index, stream in enumerate((process.stdout, process.stderr)):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, index)
            while selector.get_map():
                if process.poll() is not None:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
                sampler.maybe()
                remaining = end - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(arguments, timeout)
                for key, _mask in selector.select(min(remaining, 0.05)):
                    buffer = buffers[key.data]
                    block = os.read(key.fd, min(4096, 16385 - len(buffer)))
                    counts[key.data] += len(block)
                    hashes[key.data].update(block)
                    if not block:
                        selector.unregister(key.fileobj)
                    elif len(buffer) + len(block) > 16384:
                        raise InstallError("version output exceeds live 16 KiB cap")
                    else:
                        buffer.extend(block)
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(arguments, timeout)
            stage = "wait"
            code = process.wait(timeout=remaining)
            return code, bytes(buffers[0]), bytes(buffers[1])
    except BaseException as error:
        primary = error
        raise
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        try:
            process.wait(timeout=2)
        except BaseException as error:
            cleanup_error = error
            chosen = primary if isinstance(primary, DeadlineExpired) else error
            attach_child_diagnostic(
                chosen,
                stage="cleanup",
                started=started,
                timeout=timeout,
                counts=counts,
                hashes=hashes,
                process=process,
                primary=primary,
                cleanup=error,
            )
            raise chosen
        finally:
            if primary is not None and cleanup_error is None:
                attach_child_diagnostic(
                    primary,
                    stage=stage,
                    started=started,
                    timeout=timeout,
                    counts=counts,
                    hashes=hashes,
                    process=process,
                    primary=primary,
                )
            with contextlib.suppress(OSError):
                process.stdout.close()
            with contextlib.suppress(OSError):
                process.stderr.close()


def _publication_absent(home):
    for path in (home / ".local/opt" / PREFIX_NAME, home / ".local/bin/dsh"):
        require_directory(path.parent, create=False)
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        raise InstallError("diagnostic refuses existing publication")


def diagnose_startup(home, *, spec, deadline):
    deadline.phase("platform")
    platform_check()
    setup = home / "ai-setup"
    require_directory(setup, create=False)
    with tempfile.TemporaryDirectory(prefix=".dsh-startup-", dir=setup) as temporary:
        stage = Path(temporary)
        wheel, payload, scratch = (
            stage / "runtime.whl",
            stage / "payload",
            stage / "probe",
        )
        payload.mkdir(mode=0o700)
        scratch.mkdir(mode=0o700)
        deadline.phase("wheel-acquire")
        copy_staged(home, spec, wheel, deadline)
        deadline.phase("wheel-extract")
        extract(spec, wheel, payload, deadline)
        env = {
            "PATH": "/usr/bin:/bin",
            "DSH_HOME": str(scratch / "dsh-home"),
            "DSH_RESOURCE_CACHE": str(scratch / "resource-cache"),
            "XDG_CACHE_HOME": str(scratch / "cache"),
            "TMPDIR": str(scratch / "tmp"),
            "DSH_TELEMETRY_DISABLED": "1",
        }
        for key in (
            "BUN_INSTALL_CACHE_DIR",
            "npm_config_cache",
            "NPM_CONFIG_CACHE",
            "UV_CACHE_DIR",
            "PIP_CACHE_DIR",
            "PYTHONPYCACHEPREFIX",
        ):
            env[key] = str(scratch / "package-cache")
        if "HOME" in os.environ:
            env["HOME"] = os.environ["HOME"]
        for name in (
            "dsh-home",
            "resource-cache",
            "cache",
            "tmp",
            "cwd",
            "package-cache",
        ):
            (scratch / name).mkdir()
        deadline.phase("vendor-version")
        observations = []
        timeout = deadline.remaining(15)
        started = time.monotonic()
        probe = {
            "check": "version",
            "cap_seconds": 15,
            "effective_timeout_seconds": timeout,
            "samples": observations,
            "resources_before": diagnostic_usage(),
            "status": "started",
        }
        deadline.probes.append(probe)
        try:
            code, output, errors = diagnostic_child_run(
                [str(payload / BINARY), "--version"],
                cwd=scratch / "cwd",
                env=env,
                timeout=timeout,
                observations=observations,
            )
        except BaseException as error:
            probe.update(
                status="failed",
                error=safe_error_class(error),
                child=safe_child_diagnostic(
                    getattr(error, "_dsh_child_diagnostic", None)
                ),
            )
            raise
        else:
            probe.update(
                status="returned",
                exit=code,
                stdout_bytes=len(output),
                stderr_bytes=len(errors),
                stdout_sha256=hashlib.sha256(output).hexdigest(),
                stderr_sha256=hashlib.sha256(errors).hexdigest(),
            )
        finally:
            probe.update(
                elapsed_seconds=round(time.monotonic() - started, 3),
                resources_after=diagnostic_usage(),
            )
        deadline.remaining()
        if code != 0 or output.strip() != VERSION.encode():
            raise InstallError("official version diagnostic refused")
        probe["status"] = "passed"
    _publication_absent(home)
    return {
        "status": "version-passed",
        "purpose": PURPOSE_DIAGNOSTIC,
        "installed": False,
        "binary_sha256": spec.files[BINARY][1],
        "wheel_sha256": spec.sha256,
        "account_files_read": False,
        "model_calls": 0,
    }


def verify_diagnostic(home, *, diagnostic, deadline):
    deadline.phase("verify-preserved-predecessors-and-absence")
    recovery_preconditions(home)
    if (
        type(diagnostic) is not dict
        or diagnostic.get("status") != "version-passed"
        or diagnostic.get("purpose") != PURPOSE_DIAGNOSTIC
        or diagnostic.get("installed") is not False
        or diagnostic.get("binary_sha256") != FILES[BINARY][1]
        or diagnostic.get("wheel_sha256") != WHEEL_SHA
        or diagnostic.get("account_files_read") is not False
        or type(diagnostic.get("model_calls")) is not int
        or diagnostic["model_calls"] != 0
        or not diagnostic_metadata_valid(diagnostic.get("probe_diagnostics"))
    ):
        raise InstallError("diagnostic verification refused")
    deadline.remaining()
    return {
        "status": "diagnostic-verified",
        "purpose": PURPOSE_DIAGNOSTIC,
        "installed": False,
    }


def diagnostic_metadata_valid(probes):
    """Check closed metadata from the single version probe; never rerun a vendor."""
    try:
        return _diagnostic_metadata_valid(probes)
    except (ValueError, TypeError, OverflowError):
        return False


def _diagnostic_metadata_valid(probes):
    def number(value, maximum, integer=False):
        return (
            type(value) in ((int,) if integer else (int, float))
            and 0 <= value <= maximum
            and math.isfinite(value)
        )

    def sha(value):
        return (
            type(value) is str
            and len(value) == 64
            and all(c in "0123456789abcdef" for c in value)
        )

    def usage(value):
        if type(value) is not dict or type(value.get("available")) is not bool:
            return False
        if not value["available"]:
            return set(value) == {"available", "error"} and value["error"] in (
                "CountersUnavailable",
                "InvalidCounters",
            )
        counters = value.get("counters")
        return (
            set(value) == {"available", "counters"}
            and type(counters) is dict
            and set(counters) == {"self", "children"}
            and all(
                type(row) is dict
                and set(row)
                == {
                    "ru_utime",
                    "ru_stime",
                    "ru_maxrss",
                    "ru_minflt",
                    "ru_majflt",
                    "ru_inblock",
                    "ru_oublock",
                    "ru_nvcsw",
                    "ru_nivcsw",
                }
                and all(number(item, 2**64 - 1) for item in row.values())
                for row in counters.values()
            )
        )

    if type(probes) is not list or len(probes) != 1 or type(probes[0]) is not dict:
        return False
    probe = probes[0]
    if (
        set(probe)
        != {
            "check",
            "cap_seconds",
            "effective_timeout_seconds",
            "samples",
            "resources_before",
            "status",
            "exit",
            "stdout_bytes",
            "stderr_bytes",
            "stdout_sha256",
            "stderr_sha256",
            "elapsed_seconds",
            "resources_after",
        }
        or probe["check"] != "version"
        or probe["status"] != "passed"
        or type(probe["exit"]) is not int
        or probe["exit"] != 0
        or type(probe["cap_seconds"]) is not int
        or probe["cap_seconds"] != 15
        or not number(probe["effective_timeout_seconds"], 15)
        or probe["effective_timeout_seconds"] == 0
        or not number(probe["elapsed_seconds"], 900)
        or not all(
            number(probe[key], 16384, True) for key in ("stdout_bytes", "stderr_bytes")
        )
        or not all(sha(probe[key]) for key in ("stdout_sha256", "stderr_sha256"))
        or not all(usage(probe[key]) for key in ("resources_before", "resources_after"))
    ):
        return False
    return diagnostic_samples_valid(probe["samples"])


def diagnostic_samples_valid(samples):
    try:
        return _diagnostic_samples_valid(samples)
    except (ValueError, TypeError, OverflowError, KeyError):
        return False


def _diagnostic_samples_valid(samples):
    number = _metadata_number
    if type(samples) is not list or len(samples) > len(SAMPLE_SLOTS):
        return False
    previous_slot = -1
    reasons = {
        "unsupported-thread",
        "unsupported-timer",
        "child-ended",
        "slice-expired",
        "denied",
        "vanished",
        "unavailable",
        "malformed",
    }
    for index, row in enumerate(samples):
        if type(row) is not dict:
            return False
        if row == {"available": False, "reason": "metadata-limit", "truncated": True}:
            if index != len(samples) - 1:
                return False
            continue
        if (
            type(row.get("available")) is not bool
            or type(row.get("slot")) is not int
            or row["slot"] not in SAMPLE_SLOTS
            or row["slot"] <= previous_slot
            or not number(row.get("elapsed_seconds"), 900)
        ):
            return False
        previous_slot = row["slot"]
        if not row["available"]:
            if (
                set(row) != {"available", "reason", "slot", "elapsed_seconds"}
                or row["reason"] not in reasons
            ):
                return False
            continue
        if (
            set(row)
            != {
                "available",
                "pid",
                "uid",
                "boot_id",
                "start_ticks",
                "reported_threads",
                "directory_entries_examined",
                "directory_partial",
                "threads_partial",
                "counter_scope",
                "threads",
                "clock_ticks_per_second",
                "slot",
                "elapsed_seconds",
            }
            or not all(
                number(row[key], 2**64 - 1, True)
                for key in ("pid", "uid", "start_ticks", "reported_threads")
            )
            or row["pid"] == 0
            or not number(row["directory_entries_examined"], MAX_TASK_ENTRIES, True)
            or type(row["directory_partial"]) is not bool
            or type(row["threads_partial"]) is not bool
            or row["counter_scope"] != "observed-thread-only"
            or type(row["boot_id"]) is not str
            or len(row["boot_id"]) != 36
            or any(c not in "0123456789abcdef-" for c in row["boot_id"])
            or (
                row["clock_ticks_per_second"] is not None
                and not (
                    number(row["clock_ticks_per_second"], 100000, True)
                    and row["clock_ticks_per_second"] > 0
                )
            )
            or type(row["threads"]) is not list
            or not 1 <= len(row["threads"]) <= MAX_THREADS
        ):
            return False
        seen = set()
        for thread in row["threads"]:
            if (
                type(thread) is not dict
                or not number(thread.get("tid"), 2**31 - 1, True)
                or thread["tid"] == 0
                or thread["tid"] in seen
            ):
                return False
            seen.add(thread["tid"])
            if "unavailable" in thread:
                if (
                    set(thread) != {"tid", "unavailable"}
                    or thread["unavailable"] not in reasons
                ):
                    return False
                continue
            required = {
                "tid",
                "state",
                "minor_faults",
                "major_faults",
                "user_ticks",
                "system_ticks",
                "reported_threads",
                "start_ticks",
                "pgid",
                "sid",
                "wchan",
                "syscall",
            }
            if (
                not required <= set(thread)
                or not set(thread) <= required | {"wchan_reason", "syscall_reason"}
                or not all(
                    number(thread[key], 2**64 - 1, True)
                    for key in required - {"state", "wchan", "syscall"}
                )
                or thread["state"] not in {*"RSDZTtXxKWPI", "OTHER"}
                or thread["wchan"] not in WCHAN_NAMES | {"ZERO", "OTHER", "UNAVAILABLE"}
                or not (
                    (
                        type(thread["syscall"]) is int
                        and -1 <= thread["syscall"] <= 2**31 - 1
                    )
                    or thread["syscall"] in ("RUNNING", "UNAVAILABLE")
                )
                or any(
                    thread[key] not in reasons
                    for key in ("wchan_reason", "syscall_reason")
                    if key in thread
                )
                or any(
                    (field == "UNAVAILABLE") != (key in thread)
                    for field, key in (
                        (thread["wchan"], "wchan_reason"),
                        (thread["syscall"], "syscall_reason"),
                    )
                )
            ):
                return False
        if row["pid"] not in seen:
            return False
    try:
        return len(json.dumps(samples, allow_nan=False).encode()) <= SAMPLE_BYTES
    except (ValueError, TypeError, OverflowError):
        return False


"""Builder input only; shared closed metadata for successful and failed receipts."""

DIAGNOSTIC_ERRORS = frozenset(
    (
        "TimeoutExpired",
        "DeadlineExpired",
        "InstallError",
        "OSError",
        "ValueError",
        "TypeError",
        "FileNotFoundError",
        "PermissionError",
        "BlockingIOError",
        "RuntimeError",
        "OtherError",
        "InvalidReceipt",
    )
)
DIAGNOSTIC_PHASES = frozenset(
    (
        "start",
        "recovery-preconditions",
        "platform",
        "wheel-acquire",
        "wheel-extract",
        "vendor-version",
        "verify-preserved-predecessors-and-absence",
        "diagnostic",
        "diagnostic-verification",
        "terminal-validation",
    )
)


def _metadata_number(value, maximum, integer=False):
    return (
        type(value) in ((int,) if integer else (int, float))
        and 0 <= value <= maximum
        and math.isfinite(value)
    )


def _metadata_sha(value):
    return (
        type(value) is str
        and len(value) == 64
        and all(c in "0123456789abcdef" for c in value)
    )


def _metadata_usage_valid(value):
    if type(value) is not dict or type(value.get("available")) is not bool:
        return False
    if not value["available"]:
        return set(value) == {"available", "error"} and value["error"] in (
            "CountersUnavailable",
            "InvalidCounters",
        )
    counters = value.get("counters")
    return (
        set(value) == {"available", "counters"}
        and type(counters) is dict
        and set(counters) == {"self", "children"}
        and all(
            type(row) is dict
            and set(row)
            == {
                "ru_utime",
                "ru_stime",
                "ru_maxrss",
                "ru_minflt",
                "ru_majflt",
                "ru_inblock",
                "ru_oublock",
                "ru_nvcsw",
                "ru_nivcsw",
            }
            and all(_metadata_number(item, 2**64 - 1) for item in row.values())
            for row in counters.values()
        )
    )


def _metadata_child_valid(value):
    if type(value) is not dict:
        return False
    stage = value.get("stage")
    if stage == "unavailable":
        return set(value) == {"stage"}
    if stage not in ("spawn", "drain", "wait", "cleanup") or not set(value) <= {
        "stage",
        "elapsed_seconds",
        "timeout_seconds",
        "stdout_bytes",
        "stderr_bytes",
        "stdout_sha256",
        "stderr_sha256",
        "primary_error",
        "cleanup_error",
        "returncode",
        "reaped",
    }:
        return False
    return (
        all(
            _metadata_number(value[k], 10000)
            for k in ("elapsed_seconds", "timeout_seconds")
            if k in value
        )
        and all(
            _metadata_number(value[k], 16385, True)
            for k in ("stdout_bytes", "stderr_bytes")
            if k in value
        )
        and all(
            _metadata_sha(value[k])
            for k in ("stdout_sha256", "stderr_sha256")
            if k in value
        )
        and all(
            value[k] is None or value[k] in DIAGNOSTIC_ERRORS
            for k in ("primary_error", "cleanup_error")
            if k in value
        )
        and (
            "returncode" not in value
            or value["returncode"] is None
            or (
                type(value["returncode"]) is int
                and -(2**31) <= value["returncode"] <= 2**31 - 1
            )
        )
        and ("reaped" not in value or type(value["reaped"]) is bool)
    )


def diagnostic_failure_metadata_valid(probes):
    """Accept zero/one closed partial probe, including interrupted construction."""
    try:
        if type(probes) is not list or len(probes) > 1:
            return False
        for probe in probes:
            if type(probe) is not dict:
                return False
            status = probe.get("status")
            if status == "passed":
                if not diagnostic_metadata_valid([probe]):
                    return False
                continue
            common = {
                "check",
                "cap_seconds",
                "effective_timeout_seconds",
                "samples",
                "resources_before",
                "status",
            }
            after = {"elapsed_seconds", "resources_after"}
            fields = set(probe)
            if fields & after:
                if (
                    not after <= fields
                    or not _metadata_number(probe["elapsed_seconds"], 900)
                    or not _metadata_usage_valid(probe["resources_after"])
                ):
                    return False
                fields = fields - after
            if (
                probe.get("check") != "version"
                or type(probe.get("cap_seconds")) is not int
                or probe["cap_seconds"] != 15
                or not _metadata_number(probe.get("effective_timeout_seconds"), 15)
                or probe["effective_timeout_seconds"] == 0
                or not diagnostic_samples_valid(probe.get("samples"))
                or not _metadata_usage_valid(probe.get("resources_before"))
            ):
                return False
            if status == "started":
                if fields != common:
                    return False
            elif status == "failed":
                if (
                    fields != common | {"error", "child"}
                    or probe["error"] not in DIAGNOSTIC_ERRORS
                    or not _metadata_child_valid(probe["child"])
                ):
                    return False
            elif status == "returned":
                if (
                    fields
                    != common
                    | {
                        "exit",
                        "stdout_bytes",
                        "stderr_bytes",
                        "stdout_sha256",
                        "stderr_sha256",
                    }
                    or type(probe["exit"]) is not int
                    or not -(2**31) <= probe["exit"] <= 2**31 - 1
                    or not all(
                        _metadata_number(probe[k], 16384, True)
                        for k in ("stdout_bytes", "stderr_bytes")
                    )
                    or not all(
                        _metadata_sha(probe[k])
                        for k in ("stdout_sha256", "stderr_sha256")
                    )
                ):
                    return False
            else:
                return False
        return True
    except (ValueError, TypeError, OverflowError, KeyError):
        return False


def _metadata_phases_valid(phases):
    return (
        type(phases) is list
        and len(phases) <= 10
        and all(
            type(row) is dict
            and set(row) == {"phase", "elapsed_seconds"}
            and row["phase"] in DIAGNOSTIC_PHASES
            and _metadata_number(row["elapsed_seconds"], 900)
            for row in phases
        )
    )


def _diagnostic_result_valid(value, augmented):
    if type(value) is not dict:
        return False
    base = {
        "status",
        "purpose",
        "installed",
        "binary_sha256",
        "wheel_sha256",
        "account_files_read",
        "model_calls",
    }
    extra = {"probe_diagnostics", "phases", "elapsed_seconds"}
    allowed = (base | extra,) if augmented else (base, base | extra)
    if set(value) not in allowed:
        return False
    if (
        value["status"] != "version-passed"
        or value["purpose"] != PURPOSE_DIAGNOSTIC
        or value["installed"] is not False
        or value["binary_sha256"] != FILES[BINARY][1]
        or value["wheel_sha256"] != WHEEL_SHA
        or value["account_files_read"] is not False
        or type(value["model_calls"]) is not int
        or value["model_calls"] != 0
    ):
        return False
    return not (set(value) & extra) or (
        diagnostic_metadata_valid(value["probe_diagnostics"])
        and _metadata_phases_valid(value["phases"])
        and _metadata_number(value["elapsed_seconds"], 900)
    )


def _verification_result_valid(value):
    return (
        type(value) is dict
        and set(value) == {"status", "purpose", "installed"}
        and value["status"] == "diagnostic-verified"
        and value["purpose"] == PURPOSE_DIAGNOSTIC
        and value["installed"] is False
    )


def _terminal_metadata_valid(result, owner):
    common = {
        "owner",
        "job_id",
        "source_sha256",
        "wheel_sha256",
        "purpose",
        "installed",
        "install",
        "status",
    }
    budgets = {"install_budget_seconds", "verification_budget_seconds"}
    outputs = {"diagnostic", "verification"}
    if (
        type(result) is not dict
        or result.get("owner") != JOB_OWNER
        or result.get("job_id") != owner["job_id"]
        or result.get("source_sha256") != owner["source_sha256"]
        or result.get("wheel_sha256") != WHEEL_SHA
        or result.get("purpose") != PURPOSE_DIAGNOSTIC
        or result.get("installed") is not False
        or result.get("install") is not None
    ):
        return False
    if (
        len((json.dumps(result, sort_keys=True, allow_nan=False) + "\n").encode())
        > JOB_LIMIT
    ):
        return False
    status = result["status"]
    if status == "JOB_START_FAILED":
        return (
            set(result) == common | {"phase", "error", "verification"}
            and result["phase"] == "worker-launch-or-identity"
            and result["error"] in DIAGNOSTIC_ERRORS
            and result["verification"] is None
        )
    if not all(
        _metadata_number(result.get(k), cap) and result[k] > 0
        for k, cap in (
            ("install_budget_seconds", 900),
            ("verification_budget_seconds", 90),
        )
    ):
        return False
    if status == "JOB_SUCCEEDED":
        return (
            set(result) == common | budgets | outputs
            and _diagnostic_result_valid(result["diagnostic"], True)
            and _verification_result_valid(result["verification"])
        )
    if status != "JOB_FAILED" or set(result) != common | budgets | outputs | {
        "error",
        "operation",
        "probe_diagnostics",
        "phase",
        "phases",
    }:
        return False
    return (
        result["error"] in DIAGNOSTIC_ERRORS
        and result["operation"]
        in ("diagnostic", "diagnostic-verification", "terminal-validation")
        and result["phase"] in DIAGNOSTIC_PHASES
        and _metadata_phases_valid(result["phases"])
        and diagnostic_failure_metadata_valid(result["probe_diagnostics"])
        and (
            result["diagnostic"] is None
            or _diagnostic_result_valid(result["diagnostic"], False)
        )
        and (
            result["verification"] is None
            or _verification_result_valid(result["verification"])
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--install", action="store_true")
    options.add_argument("--install-staged", action="store_true")
    options.add_argument("--start-staged-install", action="store_true")
    options.add_argument("--staged-install-status", action="store_true")
    options.add_argument(
        "--run-staged-install-job", action="store_true", help=argparse.SUPPRESS
    )
    options.add_argument("--check-installed", action="store_true")
    options.add_argument("--self-check", action="store_true")
    arguments = parser.parse_args()
    deadline = None
    try:
        if arguments.install or arguments.install_staged or arguments.check_installed:
            raise InstallError("startup diagnostics require the guarded one-shot job")
        if arguments.run_staged_install_job:
            result = run_staged_job(Path.home())
            return 0 if result["status"] == "JOB_SUCCEEDED" else 1
        if arguments.staged_install_status:
            print(json.dumps(staged_job_status(Path.home()), sort_keys=True))
            return 0
        with hard_deadline() as deadline:
            spec = Spec(URL, WHEEL_SIZE, WHEEL_SHA, FILES)
            if arguments.start_staged_install:
                result = start_staged_job(Path.home())
            elif arguments.self_check:
                if len(FILES) != 20:
                    raise InstallError("incomplete pinned layout")
                result = {
                    "status": "diagnostic-ready",
                    "purpose": PURPOSE_DIAGNOSTIC,
                    "installed": False,
                    "host": platform_check(),
                    "version": VERSION,
                    "wheel_sha256": WHEEL_SHA,
                    "members": len(FILES),
                }
            else:
                home = Path.home()
                if arguments.install_staged:

                    def staged(spec, target, budget):
                        copy_staged(home, spec, target, budget)

                    result = install(
                        home, spec=spec, deadline=deadline, downloader=staged
                    )
                else:
                    operation = install if arguments.install else check_installed
                    result = operation(home, spec=spec, deadline=deadline)
            if not arguments.start_staged_install:
                result["phases"] = deadline.phases
                result["elapsed_seconds"] = round(
                    deadline.clock() - deadline.started, 3
                )
            print(json.dumps(result, sort_keys=True))
            if arguments.start_staged_install:
                return (
                    0
                    if result["status"]
                    in ("JOB_STARTED", "JOB_RUNNING", "JOB_SUCCEEDED")
                    else 1
                )
    except (
        InstallError,
        OSError,
        ValueError,
        zipfile.BadZipFile,
        subprocess.SubprocessError,
    ) as error:
        # Error class only: never echo environment, credentials, or subprocess text.
        print(
            json.dumps(
                {
                    "status": "failed",
                    "error": type(error).__name__,
                    "phase": deadline.phase_id if deadline is not None else "start",
                    "phases": deadline.phases if deadline is not None else [],
                    "elapsed_seconds": round(deadline.clock() - deadline.started, 3)
                    if deadline is not None
                    else 0,
                }
            )
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
