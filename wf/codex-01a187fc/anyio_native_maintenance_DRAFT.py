"""Finite AnyIO maintenance helper. REVIEW PREPARATION ONLY; no operation on import."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import select
import signal
import socket
import stat
import subprocess
import sys
import time

HEAD = "4e84e1947d9e6424f7ff23cc60557fcaa73c85c5"
TASK = "anyio-416-4e84e1947-20261112"
BASE = "/data/" + TASK
DATA_ID = [66304, 22549396, 1000, 1000, 0o750]
DIRS = ("", "inputs", "inputs/scripts", "inputs/deps", "inputs/deps/locks", "tmp")
ASSETS = {}  # Filled OFFLINE from exact tracked source by the packet renderer.
LIMIT = 1048576
RESOLVE_SECONDS = 600.0
GRACE_SECONDS = 5.0
NEW_HASH = "c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026"


def require(ok, word):
    if not ok:
        raise ValueError(word)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(value):
    return [value.st_dev, value.st_ino, value.st_uid, value.st_gid, stat.S_IMODE(value.st_mode)]


def file_identity(value):
    return [value.st_dev, value.st_ino, value.st_mode, value.st_uid, value.st_gid,
            value.st_nlink, value.st_size, value.st_mtime_ns, value.st_ctime_ns]


def header():
    require(sys.platform == "linux" and platform.machine() == "aarch64"
            and sys.version_info[:3] == (3, 14, 8) and socket.gethostname() == "trader-test"
            and os.getresuid() == (1000, 1000, 1000) and os.getresgid() == (1000, 1000, 1000)
            and platform.libc_ver() == ("glibc", "2.41"), "EXACT_NATIVE_CARRIER_REQUIRED")
    return {"system": sys.platform, "machine": platform.machine(), "python": platform.python_version(),
            "hostname": socket.gethostname(), "uid": list(os.getresuid()), "gid": list(os.getresgid()),
            "glibc": list(platform.libc_ver()), "python_executable": sys.executable}


def directory_flags():
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def row5(value):
    return type(value) is list and len(value) == 5 and all(type(v) is int for v in value)


def row9(value):
    return type(value) is list and len(value) == 9 and all(type(v) is int for v in value)


def envelope(raw, need_directories):
    require(type(raw) is str and len(raw.encode("utf-8")) <= 32768, "BOUNDED_ENVELOPE_REQUIRED")
    value = json.loads(raw)
    required = {"format", "source_head", "data_id", "image_id", "image_receipt_sha256",
                "runs_id", "runner_lock_id", "directories", "files"}
    require(type(value) is dict and set(value) == required, "EXACT_ENVELOPE_SCHEMA_REQUIRED")
    require(value["format"] == "anyio.native-envelope.v1" and value["source_head"] == HEAD
            and value["data_id"] == DATA_ID, "EXACT_ORIGINAL_SOURCE_DATA_REQUIRED")
    for key in ("image_id", "image_receipt_sha256"):
        require(type(value[key]) is str and len(value[key]) == 64
                and all(c in "0123456789abcdef" for c in value[key]) and int(value[key],16) != 0,
                "MEASURED_IMAGE_JOIN_REQUIRED")
    require(row5(value["runs_id"]) and row9(value["runner_lock_id"]), "ORIGINAL_RUNNER_IDS_REQUIRED")
    runs, lock = value["runs_id"], value["runner_lock_id"]
    require(runs[0] == DATA_ID[0] and runs[2:4] == [1000,1000] and not runs[4] & 0o022
            and lock[0] == DATA_ID[0] and stat.S_ISREG(lock[2]) and stat.S_IMODE(lock[2]) == 0o600
            and lock[3:7] == [1000,1000,1,0], "ORIGINAL_RUNNER_CUSTODY_REQUIRED")
    dirs = value["directories"]
    require(type(dirs) is dict and (set(dirs) == set(DIRS) if need_directories else dirs == {}),
            "ORIGINAL_DIRECTORY_IDS_REQUIRED")
    require(all(row5(r) and r[0] == DATA_ID[0] and r[1] > 0
                and r[2:] == [1000, 1000, 0o700] for r in dirs.values())
            and len({tuple(r[:2]) for r in dirs.values()}) == len(dirs),
            "ORIGINAL_DIRECTORY_CUSTODY_REQUIRED")
    files = value["files"]
    require(type(files) is dict and set(files) <= set(ASSETS), "FINITE_FILE_IDS_REQUIRED")
    require(all(row9(r) and r[0] == DATA_ID[0] and r[1] > 0 and stat.S_ISREG(r[2])
                and stat.S_IMODE(r[2]) == 0o644 and r[3:6] == [1000,1000,1]
                and r[6] == ASSETS[n]["bytes"] for n,r in files.items())
            and len({tuple(r[:2]) for r in files.values()}) == len(files),
            "ORIGINAL_FILE_IDS_REQUIRED")
    return value


def asset_name(name):
    require(type(name) is str and name in ASSETS, "FINITE_ASSET_REQUIRED")
    return name


def absent(fd, name):
    try:
        os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise ValueError("FRESH_ABSENCE_REQUIRED")


def names(fd, bound=32):
    found = []
    with os.scandir(fd) as entries:
        for entry in entries:
            require(len(found) < bound, "NAMESPACE_OVERFLOW_HOLD")
            found.append(entry.name)
    return sorted(found)


def data_current(fd):
    require(identity(os.fstat(fd)) == DATA_ID
            and identity(os.stat("/data", follow_symlinks=False)) == DATA_ID,
            "ORIGINAL_DATA_CHANGED")


def open_dirs(value, fds):
    data = os.open("/data", directory_flags())
    fds.append(data)
    data_current(data)
    opened = {}
    for relative in DIRS:
        parent_name, _, leaf = relative.rpartition("/")
        parent = data if relative == "" else opened[parent_name]
        leaf = TASK if relative == "" else leaf
        fd = os.open(leaf, directory_flags(), dir_fd=parent)
        fds.append(fd)
        require(identity(os.fstat(fd)) == value["directories"][relative]
                and identity(os.stat(leaf, dir_fd=parent, follow_symlinks=False))
                == value["directories"][relative], "ORIGINAL_DIRECTORY_CHANGED")
        opened[relative] = fd
    return data, opened


def dirs_current(value, data, opened, remaining=DIRS):
    data_current(data)
    for relative in remaining:
        parent_name, _, leaf = relative.rpartition("/")
        parent = data if relative == "" else opened[parent_name]
        leaf = TASK if relative == "" else leaf
        require(identity(os.fstat(opened[relative])) == value["directories"][relative]
                and identity(os.stat(leaf, dir_fd=parent, follow_symlinks=False))
                == value["directories"][relative], "ORIGINAL_DIRECTORY_CHANGED")


def file_check(value, opened, name):
    asset_name(name)
    parent, _, leaf = ("inputs/" + name).rpartition("/")
    fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
                 dir_fd=opened[parent])
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                and (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (1000, 1000, 0o644)
                and info.st_size == ASSETS[name]["bytes"], "EXACT_INSTALLED_FILE_REQUIRED")
        before = file_identity(info)
        if name in value["files"]:
            require(before == value["files"][name], "ORIGINAL_INSTALLED_FILE_CHANGED")
        chunks = []
        remaining = info.st_size + 1
        while remaining:
            raw = os.read(fd, min(65536, remaining))
            if not raw:
                break
            chunks.append(raw)
            remaining -= len(raw)
        raw = b"".join(chunks)
        require(len(raw) == ASSETS[name]["bytes"] and digest(raw) == ASSETS[name]["sha256"],
                "EXACT_INSTALLED_HASH_REQUIRED")
        require(file_identity(os.fstat(fd)) == before
                and file_identity(os.stat(leaf, dir_fd=opened[parent], follow_symlinks=False)) == before,
                "INSTALLED_FILE_CHANGED_DURING_READ")
        absent(opened[parent], leaf + ".sync-new")
        absent(opened[parent], leaf + ".sync-prev")
        return before
    finally:
        os.close(fd)


def census(opened, files):
    expected = {name: set() for name in DIRS}
    for name in DIRS[1:]:
        parent, _, leaf = name.rpartition("/")
        expected[parent].add(leaf)
    for name in files:
        parent, _, leaf = ("inputs/" + asset_name(name)).rpartition("/")
        expected[parent].add(leaf)
    for name, fd in opened.items():
        require(names(fd) == sorted(expected[name]), "UNKNOWN_OR_MISSING_NAMESPACE_HOLD")


def runner_lock(value, fds):
    import fcntl
    runs = os.open("/data/test-runs", directory_flags())
    fds.append(runs)
    require(identity(os.fstat(runs)) == value["runs_id"]
            and identity(os.stat("/data/test-runs", follow_symlinks=False)) == value["runs_id"],
            "ORIGINAL_RUNS_DIRECTORY_CHANGED")
    fd = os.open(".runner.lock", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=runs)
    fds.append(fd)
    require(file_identity(os.fstat(fd)) == value["runner_lock_id"], "ORIGINAL_RUNNER_LOCK_CHANGED")
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    require(os.pread(fd, 4097, 0) == b"", "NONEMPTY_RUNNER_RECORD_HOLD")
    require(file_identity(os.stat(".runner.lock", dir_fd=runs, follow_symlinks=False))
            == value["runner_lock_id"], "ORIGINAL_RUNNER_LOCK_CHANGED")
    return fd


def observe_identity():
    """Read-only pre-bootstrap measurement. Image identity still comes from RouterOS."""
    import fcntl
    report = {"format":"anyio.native-identity.v1", "source_head":HEAD, "status":"HOLD"}
    fds = []
    try:
        report["runtime"] = header()
        data = os.open("/data", directory_flags())
        fds.append(data)
        data_current(data)
        absent(data, TASK)
        runs = os.open("test-runs", directory_flags(), dir_fd=data)
        fds.append(runs)
        run_id = identity(os.fstat(runs))
        require(run_id[0] == DATA_ID[0] and run_id[2:4] == [1000,1000]
                and not run_id[4] & 0o022, "RUNS_CUSTODY_REQUIRED")
        fd = os.open(".runner.lock", os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK, dir_fd=runs)
        fds.append(fd)
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600
                and [info.st_uid,info.st_gid,info.st_nlink,info.st_size] == [1000,1000,1,0],
                "EMPTY_EXISTING_RUNNER_REQUIRED")
        lock_id = file_identity(info)
        fcntl.flock(fd, fcntl.LOCK_EX|fcntl.LOCK_NB)
        require(os.pread(fd,4097,0) == b"" and file_identity(os.fstat(fd)) == lock_id
                and file_identity(os.stat(".runner.lock",dir_fd=runs,follow_symlinks=False)) == lock_id,
                "RUNNER_CHANGED_DURING_MEASUREMENT")
        require(identity(os.fstat(runs)) == run_id
                and identity(os.stat("test-runs",dir_fd=data,follow_symlinks=False)) == run_id,
                "RUNS_CHANGED_DURING_MEASUREMENT")
        data_current(data)
        report.update(data_id=DATA_ID, runs_id=run_id, runner_lock_id=lock_id,
                      status="CURRENT_EXISTING_IDENTITIES_OBSERVED")
    except BaseException as failure:
        report["failure_type"] = type(failure).__name__
    finally:
        for fd in reversed(fds):
            try:
                os.close(fd)
            except OSError:
                report["status"] = "HOLD"
    return report


def bootstrap(value, report, fds):
    data = os.open("/data", directory_flags())
    fds.append(data)
    data_current(data)
    absent(data, TASK)
    runner_lock(value, fds)
    opened = {}
    for relative in DIRS:
        parent_name, _, leaf = relative.rpartition("/")
        parent = data if relative == "" else opened[parent_name]
        leaf = TASK if relative == "" else leaf
        intent = {"relative": relative, "state": "ATTEMPTED_ID_UNKNOWN", "id": None}
        report["created"].append(intent)
        os.mkdir(leaf, 0o700, dir_fd=parent)
        fd = os.open(leaf, directory_flags(), dir_fd=parent)
        fds.append(fd)
        row = identity(os.fstat(fd))
        require(row[2:] == [1000, 1000, 0o700] and names(fd) == [], "NEW_DIRECTORY_CUSTODY_HOLD")
        require(identity(os.stat(leaf, dir_fd=parent, follow_symlinks=False)) == row,
                "NEW_DIRECTORY_CHANGED")
        intent.update(state="CREATED", id=row)
        opened[relative] = fd
        data_current(data)
    report["directories"] = {r["relative"]: r["id"] for r in report["created"]}
    fresh = {**value, "directories": report["directories"]}
    dirs_current(fresh, data, opened)
    census(opened, ())
    report["status"] = "DIRECTORIES_CREATED_ONLY"


def process_members(pgid):
    """Finite stat-only census of this original process group; never read any environ/cmdline."""
    result = []
    with os.scandir("/proc") as entries:
        all_names = []
        for entry in entries:
            require(len(all_names) < 4096, "PROCESS_CENSUS_OVERFLOW_HOLD")
            all_names.append(entry.name)
    for name in all_names:
        if not name.isdecimal():
            continue
        try:
            with open("/proc/" + name + "/stat", encoding="ascii") as stream:
                raw = stream.read(4096)
        except FileNotFoundError:
            continue
        fields = raw[raw.rfind(")") + 2:].split()
        if len(fields) > 3 and fields[0] not in {"Z", "X"} and fields[2] == str(pgid):
            require(fields[3] == str(pgid), "OWN_SESSION_GROUP_JOIN_FAILED")
            result.append(int(name))
    return result


def drain_owned(process, pidfd, timeout, buffers):
    readers = {process.stdout.fileno(): "stdout", process.stderr.fileno(): "stderr"}
    end = time.monotonic() + timeout
    overflow = False
    terminal = False
    while time.monotonic() < end:
        watched = ([pidfd] if not terminal else []) + list(readers)
        if not watched:
            return not overflow, True
        ready, _, _ = select.select(watched, [], [], max(0.0, end-time.monotonic()))
        for fd in ready:
            if fd == pidfd:
                terminal = True
                continue
            raw = os.read(fd, 65536)
            if not raw:
                readers.pop(fd)
                continue
            key = readers[fd]
            room = max(0, LIMIT - len(buffers[key]))
            buffers[key].extend(raw[:room])
            if len(raw) > room:
                overflow = True
                buffers["overflow"] = True
        if overflow or (terminal and not readers):
            return not overflow, not readers
    return False, not readers


def retire_owned(process, pidfd, buffers, report):
    """Only this unreaped Popen session; no supplied PID and no stale/age ownership."""
    require(not report.get("retirement_attempted"), "OWN_RETIREMENT_ALREADY_ATTEMPTED")
    require(report.get("session_verified") is True and report.get("pid") == process.pid
            and report.get("pgid") == process.pid and pidfd is not None,
            "ORIGINAL_VERIFIED_SESSION_REQUIRED")
    report["retirement_attempted"] = True
    for sig in (signal.SIGTERM, signal.SIGKILL):
        require(process.returncode is None, "LEADER_REAPED_BEFORE_GROUP_RETIREMENT")
        if not process_members(process.pid):
            break
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            pass
        end = time.monotonic() + GRACE_SECONDS
        while process_members(process.pid) and time.monotonic() < end:
            if pidfd is not None:
                drain_owned(process, pidfd, min(0.05, max(0.0, end-time.monotonic())), buffers)
            time.sleep(min(0.02, max(0.0, end-time.monotonic())))
    require(not process_members(process.pid), "OWN_GROUP_STILL_LIVE_HOLD")
    report["group_empty"] = True
    if pidfd is not None:
        ready, _, _ = select.select([pidfd], [], [], 0)
        require(bool(ready), "OWN_LEADER_NOT_TERMINAL_HOLD")
    report["exit"] = process.wait(timeout=0)
    report["reaped"] = True


def resolve_owned(value, lockfd, report):
    command = [sys.executable, "-I", "-B", BASE + "/inputs/scripts/lock.py", "--root",
               BASE + "/inputs", "resolve", "--arch", "aarch64", "--python", sys.executable,
               "--hold-from", BASE + "/inputs/requirements-dev.lock", "--change-pin", "anyio==4.16.0",
               "--change-pin-sha256", NEW_HASH, "--uploaded-prior-to", "2026-11-09T00:00:00Z",
               "--image", "routeros-config-sha256:" + value["image_id"], "--out", "-"]
    environment = dict(os.environ, TMPDIR=BASE+"/tmp", PYTHONDONTWRITEBYTECODE="1")
    process = subprocess.Popen(command, cwd=BASE+"/inputs", env=environment,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True, pass_fds=(lockfd,))
    pidfd = None
    eof = False
    buffers = {"stdout": bytearray(), "stderr": bytearray()}
    report["resolver"] = {"pid": process.pid, "pgid": process.pid, "reaped": False,
                          "group_empty": False, "bounded": False, "pipes_eof": False}
    try:
        pidfd = os.pidfd_open(process.pid)
        require(os.getpgid(process.pid) == process.pid and os.getsid(process.pid) == process.pid,
                "OWN_SESSION_REQUIRED")
        report["resolver"]["session_verified"] = True
        # Never poll/wait/reap this leader until group cleanup finishes: its unreaped PID
        # keeps the original group number reserved across all group signals.
        ok, eof = drain_owned(process, pidfd, RESOLVE_SECONDS, buffers)
        report["resolver"]["bounded"] = ok
        if process_members(process.pid):
            ok = False
        if not ok:
            retire_owned(process, pidfd, buffers, report["resolver"])
        if not eof:
            _, eof = drain_owned(process, pidfd, GRACE_SECONDS, buffers)
        require(not process_members(process.pid), "OWN_GROUP_STILL_LIVE_HOLD")
        report["resolver"]["group_empty"] = True
        ready, _, _ = select.select([pidfd], [], [], 0)
        require(bool(ready), "OWN_LEADER_NOT_TERMINAL_HOLD")
        if not report["resolver"]["reaped"]:
            report["resolver"]["exit"] = process.wait(timeout=0)
            report["resolver"]["reaped"] = True
        require(ok and eof and process.returncode == 0, "ORIGINAL_RESOLUTION_FAILED")
    finally:
        if not report["resolver"]["reaped"] and not report["resolver"].get("retirement_attempted"):
            try:
                retire_owned(process, pidfd, buffers, report["resolver"])
            except BaseException as failure:
                report["resolver"]["retirement_failure"] = type(failure).__name__
        report["resolver"]["stdout_b64"] = base64.b64encode(buffers["stdout"]).decode("ascii")
        report["resolver"]["stderr_b64"] = base64.b64encode(buffers["stderr"]).decode("ascii")
        report["resolver"]["stdout_sha256"] = digest(buffers["stdout"])
        report["resolver"]["stderr_sha256"] = digest(buffers["stderr"])
        report["resolver"]["output_limit_hit"] = bool(buffers.get("overflow"))
        report["resolver"]["pipes_eof"] = eof
        process.stdout.close()
        process.stderr.close()
        if pidfd is not None:
            os.close(pidfd)
    document = json.loads(buffers["stdout"])
    require(document["format"] == 1 and document["arch"] == "aarch64" and document["python"] == "3.14.8"
            and document["pip"] == "26.2.1" and document["glibc"] == "2.41"
            and document["image"] == "routeros-config-sha256:" + value["image_id"]
            and document["uploaded_prior_to"] == "2026-11-09T00:00:00Z"
            and document["pin_change"] == {"name": "anyio", "from": "4.15.1", "to": "4.16.0",
                                            "sha256": NEW_HASH}, "ACTUAL_RESOLUTION_IDENTITY_REQUIRED")


def cleanup(value, data, opened, report):
    require(set(value["files"]) == set(ASSETS), "ALL_ORIGINAL_FILE_IDS_REQUIRED")
    census(opened, ASSETS)
    for name in ASSETS:
        file_check(value, opened, name)
    for name in reversed(tuple(ASSETS)):
        dirs_current(value, data, opened)
        parent, _, leaf = ("inputs/" + name).rpartition("/")
        require(file_identity(os.stat(leaf, dir_fd=opened[parent], follow_symlinks=False))
                == value["files"][name], "ORIGINAL_FILE_CHANGED_BEFORE_UNLINK")
        os.unlink(leaf, dir_fd=opened[parent])
        report["removed_files"].append(name)
    for name in reversed(DIRS):
        dirs_current(value, data, opened, DIRS[:DIRS.index(name)+1])
        require(names(opened[name]) == [], "NONEMPTY_OWN_DIRECTORY_HOLD")
        parent_name, _, leaf = name.rpartition("/")
        parent = data if name == "" else opened[parent_name]
        leaf = TASK if name == "" else leaf
        require(identity(os.stat(leaf, dir_fd=parent, follow_symlinks=False))
                == value["directories"][name], "ORIGINAL_DIRECTORY_CHANGED_BEFORE_RMDIR")
        os.rmdir(leaf, dir_fd=parent)
        report["removed_directories"].append(name)
    data_current(data)
    absent(data, TASK)
    report["status"] = "EXACT_OWN_NAMESPACE_REMOVED"


def run(mode, raw, name=None):
    require(mode in {"bootstrap", "preflight", "filecheck", "join", "resolve", "cleanup"},
            "FINITE_MODE_REQUIRED")
    value = envelope(raw, mode != "bootstrap")
    if mode == "filecheck":
        asset_name(name)
    report = {"format": "anyio.native-observation.v1", "mode": mode, "source_head": HEAD,
              "status": "HOLD", "created": [], "removed_files": [], "removed_directories": []}
    fds = []
    try:
        report["runtime"] = header()
        if mode == "bootstrap":
            bootstrap(value, report, fds)
        else:
            data, opened = open_dirs(value, fds)
            if mode == "preflight":
                require(value["files"] == {}, "FRESH_ONLY_PREFLIGHT")
                census(opened, ())
                report["status"] = "FRESH_EMPTY_TASK_OBSERVED"
            elif mode == "filecheck":
                report["file"] = {"name": name, "id": file_check(value, opened, name),
                                  "sha256": ASSETS[name]["sha256"]}
                report["status"] = "INSTALLED_ASSET_OBSERVED"
            else:
                require(set(value["files"]) == set(ASSETS), "ALL_ORIGINAL_FILE_IDS_REQUIRED")
                census(opened, ASSETS)
                report["files"] = {n: file_check(value, opened, n) for n in ASSETS}
                if mode == "resolve":
                    lockfd = runner_lock(value, fds)
                    resolve_owned(value, lockfd, report)
                    census(opened, ASSETS)
                    require({n: file_check(value, opened, n) for n in ASSETS} == report["files"],
                            "INPUT_CHANGED_AFTER_RESOLUTION")
                    report["status"] = "GENUINE_NATIVE_RESOLUTION_CAPTURED"
                elif mode == "cleanup":
                    runner_lock(value, fds)
                    cleanup(value, data, opened, report)
                else:
                    report["status"] = "ORIGINAL_ASSET_IDS_JOINED"
            if mode != "cleanup":
                dirs_current(value, data, opened)
            report["data_after"] = DATA_ID
    except BaseException as failure:
        report["failure_type"] = type(failure).__name__
        report["failure_word"] = str(failure) if isinstance(failure, ValueError) else "NATIVE_OPERATION_FAILED"
        report["status"] = "PARTIAL_HOLD" if report["created"] or report["removed_files"] or report.get("resolver") else "HOLD"
    finally:
        for fd in reversed(fds):
            try:
                os.close(fd)
            except OSError:
                report["status"] = "PARTIAL_HOLD"
                report["close_failed"] = True
    return report


def main():
    if sys.argv[1:] == ["observe-identity"]:
        report = observe_identity()
        print(json.dumps(report, sort_keys=True, separators=(",", ":")))
        return 0 if report["status"] == "CURRENT_EXISTING_IDENTITIES_OBSERVED" else 1
    require(3 <= len(sys.argv) <= 4, "EXACT_ARGV_REQUIRED")
    report = run(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None)
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 1 if report["status"] in {"HOLD", "PARTIAL_HOLD"} else 0


if __name__ == "__main__":
    raise SystemExit("DRAFT_ONLY: Root exact release required; renderer supplies reviewed entrypoint")
