"""Root-only fresh owned-volume DATA prep; parent validates full volume IDs first.

Run only in owned SBox container, BEFORE Core starts. No production authority,
credential, group database or existing nonempty/foreign fixture is adopted.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import runpy
import stat
import sys
from contextlib import ExitStack
from pathlib import Path

CONTEXT = Path("/scratch")
INSTALL = Path("/installation-prepare")
REFERENCE = Path("/witness/admin_container_reference.py")
REFERENCE_SHA = "99df0ec898a6f24f31d3cb6c97cfaeaf26033ac14e1b1b39b701a4c8b80275b3"


def main() -> None:  # noqa: PLR0915 -- One fixed empty-volume preparation.
    assert os.getresuid() == os.getresgid() == (0, 0, 0)
    assert sys.dont_write_bytecode
    sys.path.insert(0, "/witness")
    import core_domain_data as domain_data  # noqa: PLC0415 -- Pure DATA, never Core import in preparer.

    reader_file = Path("/work/src/trader/sys/service/brain_installation.py")
    expected_reader = hashlib.sha256(reader_file.read_bytes()).hexdigest()
    measured = domain_data.read_frame(0, expected_reader, eof=True)

    assert hashlib.sha256(REFERENCE.read_bytes()).hexdigest() == REFERENCE_SHA
    support = runpy.run_path(str(REFERENCE), run_name="native_status_volume_support")
    # Exact retained native alias/RO/empty/ownership/fsync helper, not new policy.
    preparation = support["prepare_owned_volume"]()
    for name in ("calls", "login", "status"):
        path = CONTEXT / name
        path.mkdir(mode=0o755)
        os.chown(path, 1001, 1001)
        path.chmod(0o755)
        info = path.lstat()
        assert (info.st_uid, info.st_gid, info.st_mode) == (1001, 1001, stat.S_IFDIR | 0o755)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    with ExitStack() as stack:
        rw = os.open(INSTALL, flags)
        stack.callback(os.close, rw)
        ro = os.open("/run/trader-brain-installed", flags)
        stack.callback(os.close, ro)
        a, b = os.fstat(rw), os.fstat(ro)
        assert (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)
        assert stat.S_ISDIR(a.st_mode)
        assert not a.st_mode & 0o022
        assert os.listdir(rw) == os.listdir(ro) == []  # noqa: PTH208 -- Inspect the actual held directory FDs.
        assert not os.fstatvfs(rw).f_flag & os.ST_RDONLY
        assert os.fstatvfs(ro).f_flag & os.ST_RDONLY
        os.fchown(rw, 0, 0)
        os.fchmod(rw, 0o755)
        boot = str(measured["boot_id"])
        domain = str(measured["time_namespace"])
        assert re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot)
        assert re.fullmatch(r"(?:time:\[[1-9][0-9]*\]|kernel-global)", domain)
        release: dict[str, object] = {
            "sv": "native-fixture-1",
            "seq": 7,
            "bundle_sha256": "a" * 64,
            "table_sha256": "b" * 64,
            "receipt_sha256": "c" * 64,
        }
        tree = hashlib.sha256(b"synthetic unit release, never installed").hexdigest()
        value = {
            "format": "brain.installation.v1",
            "boot_id": boot,
            "time_namespace": domain,
            "published_mono_ns": 0,
            "observation_max_age_ms": 300000,
            "release": release,
            "observations": [
                {
                    "format": "brain.startup.v1",
                    "provider_id": "claude_cli",
                    "runner_uid": 1131,
                    "cli_uid": 1101,
                    **release,
                    "tree_pin_sha256": tree,
                    "tree_sha256": tree,
                    "cli_version": "2.1.292",
                    "stdout_sha256": "d" * 64,
                    "stderr_sha256": "e" * 64,
                    "measured_mono_ns": 0,
                }
            ],
        }
        raw = (
            json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(
                "ascii"
            )
            + b"\n"
        )
        fd = os.open(
            "providers.json",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o444,
            dir_fd=rw,
        )
        try:
            assert os.write(fd, raw) == len(raw)
            os.fchmod(fd, 0o444)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.fsync(rw)
        info = os.stat("providers.json", dir_fd=ro, follow_symlinks=False)
        assert (info.st_uid, info.st_gid, info.st_mode, info.st_nlink) == (
            0,
            0,
            stat.S_IFREG | 0o444,
            1,
        )
        assert (INSTALL / "providers.json").read_bytes() == raw
        after = os.fstat(rw)
        assert (after.st_dev, after.st_ino) == (a.st_dev, a.st_ino)
        assert (after.st_uid, after.st_gid, after.st_mode) == (0, 0, stat.S_IFDIR | 0o755)
        sys.stdout.write(
            json.dumps(
                {
                    "event": "fixture.prepared",
                    "context": preparation,
                    "installation_sha256": hashlib.sha256(raw).hexdigest(),
                    "installation_DATA_only": True,
                    "ManualClock_zero_freshness_DATA": True,
                    "installed_ro_view": True,
                    "domain_from_actual_frozen_Core_reader": domain,
                    "Core_measurement_identity": measured["identity"],
                    "Core_measurement_frame_sha256": hashlib.sha256(
                        domain_data.encode(measured, expected_reader)
                    ).hexdigest(),
                    "kernel_global_qualified_by_reader": domain == "kernel-global",
                }
            )
            + "\n"
        )
        sys.stdout.flush()
    context = os.open(CONTEXT, flags)
    try:
        os.fsync(context)
    finally:
        os.close(context)


if __name__ == "__main__":
    main()
