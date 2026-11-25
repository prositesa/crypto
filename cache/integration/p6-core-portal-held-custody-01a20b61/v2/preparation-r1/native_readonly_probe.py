"""Fixed public P6 custody observation; no signal, lock, mutation or disposition."""

from __future__ import annotations

import hashlib
import json
import os
import re
import select
import stat
import sys
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    def _native_namespace_view() -> dict[str, Any]: ...

RUN = "DIAG-P6-CORE-PORTAL-6648-TEST-20261125--role-e694271f3aa3007d33c21f979a0425bc"
HEAD = "66488808ed24257d6cdec9c03cad1c82d576f023"
DEV, INO = 19, 23074372
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
LIMIT = 4096
PROCESS_LIMIT = 4096
ACTOR_UIDS = frozenset({1000, 1001, 1002, 1003, 1010})
PREFIXES: tuple[str, ...] = ('/data/portal', '/data/root-control', '/data/sb', '/opt/bootstrap', '/opt/sbox-bootstrap', '/opt/wheels', '/run/sbox-local', '/run/trader-attest', '/run/trader-core', '/run/trader-image-control', '/run/trader-portal', '/run/trader-sbox', '/run/trader-trade-portal-control', '/run/trader-trade-portal-control/default-ca', '/usr/local/lib/trader-vps')


class ObservationRefusedError(ValueError):
    """Unobserved or unsafe state never authorizes a cleanup."""


def require(ok: object, word: str) -> None:
    if not ok:
        raise ObservationRefusedError(word)


def identity(meta: os.stat_result) -> tuple[int, ...]:
    return (meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid,
            meta.st_nlink, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns)


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def close_all(descriptors: tuple[int, ...], primary: BaseException | None) -> None:
    errors: list[BaseException] = []
    for descriptor in descriptors:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError as error:
                errors.append(error)
    if errors:
        debt = BaseExceptionGroup("readonly observer descriptor retirement", errors)
        if primary is not None:
            primary.add_note("READONLY_OBSERVER_FD_RETIREMENT_UNCONFIRMED")
            raise primary from debt
        raise debt


def pairs(rows: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in rows:
        require(key not in result, "DUPLICATE_FIELD")
        result[key] = value
    return result


def read_record(directory: int, name: str, fields: frozenset[str], *, uid: int,
                mode: int = 0o444, compact: bool = True) -> dict[str, Any]:
    """Only a caller's fixed public record; real stable named/held FD checks."""
    descriptor = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                         dir_fd=directory)
    try:
        before = os.fstat(descriptor)
        require(stat.S_ISREG(before.st_mode) and before.st_uid == before.st_gid == uid
                and stat.S_IMODE(before.st_mode) == mode and before.st_nlink == 1
                and 0 < before.st_size <= LIMIT, "RECORD_CUSTODY")
        raw = os.read(descriptor, LIMIT + 1)
        require(len(raw) == before.st_size and not os.read(descriptor, 1), "RECORD_SIZE")
        require(identity(os.fstat(descriptor)) == identity(before)
                == identity(os.stat(name, dir_fd=directory, follow_symlinks=False)),
                "RECORD_CHANGED")
        body = json.loads(raw, object_pairs_hook=pairs)
        require(type(body) is dict and set(body) == fields and (not compact or raw == canonical(body)),
                "RECORD_PUBLIC_FIELDS")
        if name == "bootstrap-owner.json":
            require(body["format"] == "linux-gate.role-bootstrap-owner.v1" and body["run"] == RUN
                    and (body["dev"], body["ino"]) == (DEV, INO), "BOOTSTRAP_BINDING")
            require(all(type(body[key]) is int and body[key] > 0
                        for key in ("pid", "pgid", "session", "start_ticks")), "BOOTSTRAP_PID")
            require(type(body["boot_id"]) is str
                    and re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", body["boot_id"]),
                    "BOOTSTRAP_BOOT")
        elif name == "owner.json":
            require(body["run"] == RUN and all(type(body[key]) is int and body[key] > 0
                    for key in ("pid", "pgid", "leader_start")), "OWNER_BINDING")
        elif name == "uncertainty.json":
            require(body == {"format": "linux-gate.role-uncertainty.v1", "run": RUN}, "MARKER_FIELDS")
        return {"state": "READ", "stat": identity(before), "sha256": hashlib.sha256(raw).hexdigest(),
                "public": body}
    finally:
        close_all((descriptor,), sys.exception())


def optional_record(directory: int, name: str, fields: frozenset[str]) -> dict[str, Any]:
    try:
        return read_record(directory, name, fields, uid=0)
    except FileNotFoundError:
        return {"state": "ABSENT"}
    except (OSError, ValueError, TypeError) as error:
        return {"state": "UNOBSERVED_UNSAFE", "error_type": type(error).__name__,
                "errno": getattr(error, "errno", None)}


def stat_leaf(path: str) -> dict[str, Any]:
    """Closed literal path metadata only: no following links, no file content."""
    opened: list[int] = []
    try:
        current = os.open("/", DIRECTORY)
        opened.append(current)
        parts = path.removeprefix("/").split("/")
        for name in parts[:-1]:
            child = os.open(name, DIRECTORY, dir_fd=current)
            opened.append(child)
            require(identity(os.fstat(child))[:5]
                    == identity(os.stat(name, dir_fd=current, follow_symlinks=False))[:5],
                    "PREFIX_PARENT_CHANGED")
            current = child
        before = os.stat(parts[-1], dir_fd=current, follow_symlinks=False)
        after = os.stat(parts[-1], dir_fd=current, follow_symlinks=False)
        require(identity(before) == identity(after), "PREFIX_CHANGED")
        return {"state": "PRESENT", "stat": identity(before), "symlink": stat.S_ISLNK(before.st_mode)}
    except FileNotFoundError:
        return {"state": "ABSENT"}
    except (OSError, ValueError) as error:
        return {"state": "UNOBSERVED_UNSAFE", "error_type": type(error).__name__,
                "errno": getattr(error, "errno", None)}
    finally:
        close_all(tuple(reversed(opened)), sys.exception())


def runner_lock() -> dict[str, Any]:
    opened: list[int] = []
    try:
        parent = os.open("/data", DIRECTORY)
        opened.append(parent)
        directory = os.open("test-runs", DIRECTORY, dir_fd=parent)
        opened.append(directory)
        meta = os.stat(".runner.lock", dir_fd=directory, follow_symlinks=False)
        require((meta.st_uid, meta.st_gid) in {(0, 0), (1000, 1000)}, "LOCK_METADATA")
        record = read_record(directory, ".runner.lock", frozenset({"run", "pid", "pgid", "leader_start"}),
                             uid=meta.st_uid, mode=0o600, compact=False)
        require(type(record["public"]["run"]) is str and record["public"]["run"].isascii()
                and len(record["public"]["run"]) <= 128, "LOCK_FIELDS")
        record["record_run_is_incident"] = record["public"]["run"] == RUN
        return record
    except FileNotFoundError:
        return {"state": "ABSENT"}
    except (OSError, ValueError, TypeError) as error:
        return {"state": "UNOBSERVED_UNSAFE", "error_type": type(error).__name__,
                "errno": getattr(error, "errno", None)}
    finally:
        close_all(tuple(reversed(opened)), sys.exception())


def proc_numbers(raw: bytes) -> dict[str, int]:
    """Discard process comm; output only actual numeric custody fields."""
    end = raw.rfind(b")")
    require(end > 0 and len(raw) <= LIMIT, "PROC_STAT")
    tail = raw[end + 1:].split()
    require(len(tail) >= 20, "PROC_STAT")
    return {"pid": int(raw.split(b" ", 1)[0]), "ppid": int(tail[1]), "pgid": int(tail[2]),
            "session": int(tail[3]), "start_ticks": int(tail[19])}


def proc_record(pid: int) -> dict[str, Any]:
    require(type(pid) is int and pid > 1, "PID")
    descriptor = pidfd = -1
    try:
        pidfd = os.pidfd_open(pid)
        descriptor = os.open(f"/proc/{pid}", DIRECTORY)
        fd = os.open("stat", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=descriptor)
        try:
            before = proc_numbers(os.read(fd, LIMIT + 1))
            after = proc_numbers(os.pread(fd, LIMIT + 1, 0))
            require(before == after and before["pid"] == pid, "PROC_CHANGED")
        finally:
            close_all((fd,), sys.exception())
        fd = os.open("status", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=descriptor)
        try:
            raw = os.read(fd, 65537)
            require(len(raw) <= 65536, "PROC_STATUS_LIMIT")
        finally:
            close_all((fd,), sys.exception())
        credentials: dict[str, list[int]] = {}
        for line in raw.splitlines():
            key, separator, value = line.partition(b":")
            if key in {b"Uid", b"Gid", b"Groups"}:
                require(bool(separator) and key.decode() not in credentials, "PROC_STATUS")
                credentials[key.decode()] = [int(item) for item in value.split()]
        require(set(credentials) == {"Uid", "Gid", "Groups"}, "PROC_STATUS")
        return {"state": "OBSERVED", **before, "credentials": credentials,
                "pidfd_terminal": bool(select.select([pidfd], [], [], 0)[0])}
    except (ProcessLookupError, FileNotFoundError):
        return {"state": "ABSENT_AT_READ", "pid": pid}
    except (OSError, ValueError, IndexError) as error:
        return {"state": "UNOBSERVED_CHANGED", "pid": pid, "error_type": type(error).__name__,
                "errno": getattr(error, "errno", None)}
    finally:
        close_all((descriptor, pidfd), sys.exception())


def capture() -> dict[str, Any]:
    require(len(PREFIXES) == 15, "FIXED_PREFIX_SCOPE_UNBOUND")
    require(sys.platform == "linux" and os.uname().machine == "aarch64"
            and os.uname().nodename == "trader-test" and sys.version_info[:3] == (3, 14, 8),
            "FIXED_P6_NATIVE_PROFILE")
    require(os.getresuid() == os.getresgid() == (0, 0, 0), "ACTUAL_ROOT")
    opened: list[int] = []
    edges: list[tuple[int, str, int]] = []
    timer = -1
    try:
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        os.timerfd_settime_ns(timer, initial=2_000_000_000, interval=0)
        current = os.open("/", DIRECTORY)
        opened.append(current)
        for name in ("scratch", "linux-gate-installed-role", RUN):
            parent = current
            current = os.open(name, DIRECTORY, dir_fd=parent)
            opened.append(current)
            edges.append((parent, name, current))
            meta = os.fstat(current)
            require(meta.st_uid == meta.st_gid == 0 and not meta.st_mode & 0o022,
                    "NAMESPACE_PARENT")
            require(identity(meta)[:5]
                    == identity(os.stat(name, dir_fd=parent, follow_symlinks=False))[:5],
                    "NAMESPACE_CHANGED")
            if name != "scratch":
                require(stat.S_IMODE(meta.st_mode) == 0o700, "NAMESPACE_MODE")
        base = os.fstat(current)
        require((base.st_dev, base.st_ino) == (DEV, INO), "FIXED_CREATION_IDENTITY")
        bootstrap = optional_record(current, "bootstrap-owner.json", frozenset(
            {"format", "run", "dev", "ino", "pid", "pgid", "session", "start_ticks", "boot_id", "namespaces"}))
        owner = optional_record(current, "owner.json", frozenset({"run", "pid", "pgid", "leader_start"}))
        records = {"bootstrap": bootstrap, "owner": owner,
                   "uncertainty": optional_record(current, "uncertainty.json", frozenset({"format", "run"}))}
        for name in [*(f"trade-portal-prefix-{n}.json" for n in range(4)),
                     *(f"native-default-prefix-{n}.json" for n in range(11))]:
            record = optional_record(current, name, frozenset({"path", "identity"}))
            if record.get("state") == "READ":
                require(record["public"]["path"] in PREFIXES, "PREFIX_PUBLIC_PATH")
            records[name] = record
        records["data_before"] = optional_record(current, "trade-portal-data-before.json",
            frozenset({"stat", "disposition", "xattr_names", "entry_count", "entry_metadata_sha256", "reader_witness"}))
        body = bootstrap.get("public", {})
        wanted = body.get("pid")
        original = proc_record(wanted) if type(wanted) is int and wanted > 1 else {"state": "UNRECORDED"}
        namespace = _native_namespace_view()
        boot_fd = os.open("/proc/sys/kernel/random/boot_id", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            boot = os.read(boot_fd, 129).decode("ascii").strip()
            require(re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot), "CURRENT_BOOT")
        finally:
            close_all((boot_fd,), sys.exception())
        pids = sorted(int(name) for name in os.listdir("/proc") if name.isdecimal() and int(name) > 1)
        require(len(pids) <= PROCESS_LIMIT, "PROCESS_LIMIT")
        processes = []
        unobserved = []
        for pid in pids:
            require(not select.select([timer], [], [], 0)[0], "READ_TIMER")
            item = proc_record(pid)
            if item["state"] == "UNOBSERVED_CHANGED":
                unobserved.append(item)
            creds = item.get("credentials", {}).get("Uid", [])
            if (set(creds) & ACTOR_UIDS or pid == wanted
                    or item.get("pgid") == body.get("pgid")
                    or item.get("session") == body.get("session")):
                processes.append(item)
        root = "/scratch/linux-gate-installed-role/" + RUN
        markers = {name: stat_leaf(root + "/" + name)
                   for name in ("uncertainty.json", "namespace-census.json", "result.json")}
        prefixes = {name: stat_leaf(name) for name in PREFIXES}
        require(not select.select([timer], [], [], 0)[0], "READ_TIMER")
        require(identity(os.fstat(current))[:5] == identity(base)[:5], "NAMESPACE_CHANGED")
        for parent, name, descriptor in edges:
            require(identity(os.fstat(descriptor))[:5]
                    == identity(os.stat(name, dir_fd=parent, follow_symlinks=False))[:5],
                    "NAMESPACE_EDGE_CHANGED")
        return {"purpose": "READ_ONLY_PUBLIC_CUSTODY_FACTS_NOT_DISPOSITION", "source_head": HEAD,
                "run": RUN, "dev": DEV, "ino": INO, "target": "test", "namespace_stat": identity(base),
                "native_namespaces": namespace, "native_boot_id": boot,
                "public_records": records, "original_pid_at_read": original,
                "actor_group_session_processes_at_read": processes, "marker_metadata_only": markers,
                "unobserved_processes_at_read": unobserved,
                "fixed_prefix_metadata_only": prefixes, "data_parent_metadata_only": stat_leaf("/data"),
                "runner_lock_read_only_no_flock": runner_lock(),
                "private_content_read": False, "mutation_or_cleanup": False}
    finally:
        close_all((*reversed(opened), timer), sys.exception())


if __name__ == "__main__":
    print(canonical(capture()).decode("ascii"), flush=True)
