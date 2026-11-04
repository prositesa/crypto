"""Closed Root driver; outer arming precedes existing role/query deadlines."""

from __future__ import annotations

import grp
import hashlib
import json
import os
import runpy
import select
import signal
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path("/witness")
MANIFEST = Path("/root-clock-frozen-manifest.json")
EXCLUDED = "deploy/router/bootstrap.toml"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def emit(event: str, **values: object) -> None:
    print(json.dumps({"event": event, **values}, sort_keys=True), flush=True)


def group_fixture() -> Any:
    """Only the fixed group inside our private, already-inspected container."""
    found: list[grp.struct_group | None] = []
    for value in ("brainrun", 1110):
        try:
            found.append(grp.getgrnam(value) if isinstance(value, str) else grp.getgrgid(value))
        except KeyError:
            found.append(None)
    if found == [None, None]:
        binary = Path("/usr/sbin/groupadd")
        info = binary.lstat()
        assert stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
        subprocess.run(
            [str(binary), "--gid", "1110", "brainrun"],
            check=True,
            timeout=15,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        assert all(
            row is not None and row.gr_name == "brainrun" and row.gr_gid == 1110 for row in found
        )
    assert grp.getgrnam("brainrun").gr_gid == 1110
    assert grp.getgrgid(1110).gr_name == "brainrun"
    return {"gid": 1110, "created": found == [None, None]}


def mount_views(mode: Any) -> Any:
    paths = (
        "/scratch",
        "/run/trader-brain-context",
        "/installation-prepare",
        "/run/trader-brain-installed",
        "/src",
        str(MANIFEST),
        "/witness",
    )
    raw = Path("/proc/self/mountinfo").read_bytes()
    assert len(raw) <= 524288
    rows: dict[str, dict[str, Any]] = {}
    for line in raw.decode("utf-8").splitlines():
        fields = line.split()
        if len(fields) >= 10 and fields[4] in paths:
            assert fields[4] not in rows and "-" in fields
            at = fields.index("-")
            rows[fields[4]] = {
                "mount_id": int(fields[0]),
                "parent_id": int(fields[1]),
                "device": fields[2],
                "root": fields[3],
                "options": fields[5],
                "filesystem": fields[at + 1],
            }
    assert set(rows) == set(paths) and len({r["mount_id"] for r in rows.values()}) == 7
    for path in paths:
        read_only = path not in ("/scratch", "/installation-prepare") and not (
            path == "/run/trader-brain-context" and mode == "core"
        )
        assert bool(os.statvfs(path).f_flag & os.ST_RDONLY) is read_only
        assert ("ro" in rows[path]["options"].split(",")) is read_only
        info = Path(path).lstat()
        rows[path].update(device_number=info.st_dev, inode=info.st_ino, readonly=read_only)
    for a, b in ((paths[0], paths[1]), (paths[2], paths[3])):
        assert (rows[a]["device_number"], rows[a]["inode"]) == (
            rows[b]["device_number"],
            rows[b]["inode"],
        )
    assert (rows[paths[0]]["device_number"], rows[paths[0]]["inode"]) != (
        rows[paths[2]]["device_number"],
        rows[paths[2]]["inode"],
    )
    return rows


def stop(_signum: Any, _frame: Any) -> Any:
    raise RuntimeError("OWNED_DRIVER_STOP")


def main() -> None:
    assert sys.dont_write_bytecode and sys.gettrace() is None and sys.getprofile() is None
    assert sys.version.split()[0] == "3.14.8" and os.uname().machine == "x86_64"
    assert len(sys.argv) == 3 and sys.argv[1] in ("core", "sbox")
    mode, binding_pin = sys.argv[1:]
    assert sha(HERE / "binding.json") == binding_pin
    binding = json.loads((HERE / "binding.json").read_text(encoding="utf-8"))
    assert sha(MANIFEST) == binding["manifest_sha256"]
    files = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]
    assert len(files) == 2226 and EXCLUDED not in files
    assert not (Path("/src") / EXCLUDED).exists() and not (Path("/work") / EXCLUDED).exists()
    expected = {**binding["instrumentation"], "binding.json": binding_pin}
    assert {p.name: sha(p) for p in HERE.iterdir() if p.is_file()} == expected
    assert all(p.is_file() and not p.is_symlink() for p in HERE.iterdir())
    support = runpy.run_path(
        str(HERE / "admin_container_reference.py"), run_name="fixed_driver_support"
    )
    inventory, root, processes, descriptors = (
        support[n] for n in ("inventory", "root_identity", "processes", "descriptors")
    )
    assert Path.cwd() == Path("/work") and inventory(Path("/src")) == files
    before_work = inventory(Path("/work"))
    assert all(before_work.get(name) == pin for name, pin in files.items())
    identity = root()
    initial_processes = processes()
    initial_fds = descriptors()
    assert support["children"]() == []
    support["no_waitable_children"]()
    private = {p: support["_private_rootfs_view"](Path(p)) for p in ("/run", "/usr/local/lib")}
    mounts = mount_views(mode)
    group = group_fixture()
    if mode == "core":
        codec = runpy.run_path(str(HERE / "core_domain_data.py"), run_name="core_domain_pure_codec")
        measured = subprocess.run(
            [sys.executable, "-I", "-B", str(HERE / "native_status_roles.py"), "measure-core"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15,
            check=False,
        )
        assert measured.returncode == 0 and measured.stderr == b""
        expected_reader = files["src/trader/sys/service/brain_installation.py"]
        record = codec["decode"](measured.stdout, expected_reader)
        assert descriptors() == initial_fds and processes() == initial_processes
        assert support["children"]() == []
        support["no_waitable_children"]()
        emit(
            "driver.core-measurement",
            data=record,
            frame_sha256=hashlib.sha256(measured.stdout).hexdigest(),
            reader_sha256=expected_reader,
            measurement_process_reaped=True,
        )
    signal.signal(signal.SIGTERM, stop)
    emit(
        "driver.armed",
        mode=mode,
        root=identity,
        mounts=mounts,
        group=group,
        manifest_sha256=binding["manifest_sha256"],
        instrumentation=expected,
        source_readonly=True,
        files=2226,
        outer_wait_bound_s=7200,
    )
    assert select.select([0], [], [], 7200)[0] and os.read(0, 1) == b"R"
    # No business/query child exists before release; Core metadata child already fully reaped.
    failed = True
    checks = {}
    try:
        sys.argv = [str(HERE / "native_status_roles.py"), mode]
        runpy.run_path(sys.argv[0], run_name="__main__")
        failed = False
    finally:
        checks = {
            "source": inventory(Path("/src")) == files,
            "work": inventory(Path("/work")) == before_work,
            "root": root() == identity,
            "fds": descriptors() == initial_fds,
            "processes": processes() == initial_processes,
            "children": support["children"]() == [],
            "mounts": mount_views(mode) == mounts,
            "private_mounts": all(
                support["_private_rootfs_view"](Path(p)) == view for p, view in private.items()
            ),
            "instrumentation": {p.name: sha(p) for p in HERE.iterdir() if p.is_file()} == expected,
        }
        support["no_waitable_children"]()
        emit(
            "driver.final",
            mode=mode,
            returned=not failed,
            checks=checks,
            cleanup_complete=all(checks.values()),
            target_or_factory_acceptance=False,
        )
        assert all(checks.values())


if __name__ == "__main__":

    def closed_error(kind: Any, _error: Any, _traceback: Any) -> Any:
        emit("driver.error", error_class=kind.__name__)

    sys.excepthook = closed_error
    main()
