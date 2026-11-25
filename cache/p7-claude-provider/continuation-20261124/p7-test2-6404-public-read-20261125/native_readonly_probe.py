"""Fixed public P7 held-TTL custody observation; no signal, lock, mutation or disposition."""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- Standalone fixed native metadata program; only public JSON is printed.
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
    from collections.abc import Callable

    def _native_namespace_view() -> dict[str, Any]: ...


RUN = "DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125--role-28065dcd445a89c8064e3ddf842a396e"
HEAD = "73768959738008a3ae79e310128c6d67f3198fbf"
DEV, INO = 27, 36966953
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
LIMIT = 4096
PROCESS_LIMIT = 4096
ANCESTOR_LIMIT = 64
STATUS_LIMIT = 65536
PROC_MIN_FIELDS = 20
RUN_LIMIT = 128
PREFIX_COUNT = 3
PREFIX_IDENTITY_WIDTH = 2
PRIVATE_MODE = 0o700
TCP_TABLE_BYTES = 262144
TCP_MIN_COLUMNS = 10
EXE_LINK_BYTES = 4096
ACTOR_UIDS = frozenset({1000, 1001, 1101, 1120, 1131})
PREFIXES: tuple[str, ...] = ("/run/brain", "/data/bin", "/home/ai")
PREFIX_RECORDS = {
    "b6-prefix-0.json": "/run/brain",
    "b6-prefix-1.json": "/data/bin",
    "b6-prefix-2.json": "/home/ai",
}


class ObservationRefusedError(ValueError):
    """Unobserved or unsafe state never authorizes a cleanup."""


def require(ok: object, word: str) -> None:
    if not ok:
        raise ObservationRefusedError(word)


def identity(meta: os.stat_result) -> tuple[int, ...]:
    return (
        meta.st_dev,
        meta.st_ino,
        meta.st_mode,
        meta.st_uid,
        meta.st_gid,
        meta.st_nlink,
        meta.st_size,
        meta.st_mtime_ns,
        meta.st_ctime_ns,
    )


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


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
            prior = primary.__cause__
            if prior is not None:
                debt = BaseExceptionGroup(
                    "readonly observer descriptor retirement", [prior, *errors]
                )
            raise primary from debt
        raise debt


def pairs(rows: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in rows:
        require(key not in result, "DUPLICATE_FIELD")
        result[key] = value
    return result


def public_projection(name: str, body: dict[str, Any]) -> dict[str, Any]:
    """Validate actual producer nested types; unknown payloads are never printed."""
    if name == "bootstrap-owner.json":
        value = body["namespaces"]
        require(
            type(value) is dict
            and set(value) == {"format", "mandatory", "time_interface"}
            and value["format"] == "linux-gate.native-namespace-view.v1",
            "NAMESPACE_FIELDS",
        )
        mandatory = value["mandatory"]
        require(
            type(mandatory) is dict and set(mandatory) == {"mnt", "pid", "user"}, "NAMESPACE_FIELDS"
        )
        for row in mandatory.values():
            require(
                type(row) is dict
                and set(row) == {"dev", "ino"}
                and all(type(v) is int and v >= 0 for v in row.values()),
                "NAMESPACE_TYPES",
            )
        view = value["time_interface"]
        require(
            type(view) is dict and view.get("state") in {"LSTAT_ABSENT", "OBSERVED"},
            "NAMESPACE_TIME_STATE",
        )
        # First census needs numeric owner namespace IDs, not arbitrary nested time payloads.
        body = {
            **body,
            "namespaces": {
                "format": value["format"],
                "mandatory": mandatory,
                "time_interface_state_only": view["state"],
            },
        }
    elif name in PREFIX_RECORDS:
        require(
            body["path"] in PREFIXES
            and body["path"] == PREFIX_RECORDS[name]
            and type(body["identity"]) is list
            and len(body["identity"]) == PREFIX_IDENTITY_WIDTH
            and all(type(v) is int and v >= 0 for v in body["identity"]),
            "PREFIX_FIELDS",
        )
    elif name == "trade-portal-data-before.json":
        fields = {"dev", "ino", "uid", "gid", "mode", "ctime_ns"}
        require(
            type(body["stat"]) is dict
            and set(body["stat"]) == fields
            and all(type(v) is int and v >= 0 for v in body["stat"].values())
            and body["disposition"] in {"ROOT_SAFE", "LEGACY"}
            and body["xattr_names"] == []
            and type(body["entry_count"]) is int
            and body["entry_count"] >= 0
            and type(body["entry_metadata_sha256"]) is str
            and re.fullmatch(r"[0-9a-f]{64}", body["entry_metadata_sha256"]),
            "DATA_BEFORE_FIELDS",
        )
        witness = body["reader_witness"]
        if witness is not None:
            expected = {
                "pid",
                "start_ticks",
                "uid",
                "gid",
                "groups",
                "nnp",
                "session_owned",
                "caps",
                "namespaces",
            }
            require(
                type(witness) is dict
                and set(witness) == expected
                and type(witness["pid"]) is int
                and witness["pid"] > 1
                and type(witness["start_ticks"]) is int
                and witness["start_ticks"] > 0,
                "DATA_READER_FIELDS",
            )
            # Do not echo caps/namespaces or other nested values not needed for this first read.
            body = {
                **body,
                "reader_witness": {
                    "pid": witness["pid"],
                    "start_ticks": witness["start_ticks"],
                    "projection": "PID_BIRTH_ONLY",
                },
            }
    elif name == ".runner.lock":
        require(
            type(body["run"]) is str
            and body["run"].isascii()
            and len(body["run"]) <= RUN_LIMIT
            and all(type(body[k]) is int and body[k] >= 0 for k in ("pid", "pgid", "leader_start")),
            "LOCK_PUBLIC_TYPES",
        )
    return body


def read_record(
    directory: int,
    name: str,
    fields: frozenset[str],
    *,
    uid: int,
    mode: int = 0o444,
    compact: bool = True,
) -> dict[str, Any]:
    """Only a caller's fixed public record; real stable named/held FD checks."""
    descriptor = os.open(
        name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
    )
    try:
        before = os.fstat(descriptor)
        require(
            stat.S_ISREG(before.st_mode)
            and before.st_uid == before.st_gid == uid
            and stat.S_IMODE(before.st_mode) == mode
            and before.st_nlink == 1
            and 0 < before.st_size <= LIMIT,
            "RECORD_CUSTODY",
        )
        raw = os.read(descriptor, LIMIT + 1)
        require(len(raw) == before.st_size and not os.read(descriptor, 1), "RECORD_SIZE")
        require(
            identity(os.fstat(descriptor))
            == identity(before)
            == identity(os.stat(name, dir_fd=directory, follow_symlinks=False)),
            "RECORD_CHANGED",
        )
        body = json.loads(raw, object_pairs_hook=pairs)
        require(
            type(body) is dict and set(body) == fields and (not compact or raw == canonical(body)),
            "RECORD_PUBLIC_FIELDS",
        )
        if name == "bootstrap-owner.json":
            require(
                body["format"] == "linux-gate.role-bootstrap-owner.v1"
                and body["run"] == RUN
                and (body["dev"], body["ino"]) == (DEV, INO),
                "BOOTSTRAP_BINDING",
            )
            require(
                all(
                    type(body[key]) is int and body[key] > 0
                    for key in ("pid", "pgid", "session", "start_ticks")
                ),
                "BOOTSTRAP_PID",
            )
            require(
                type(body["boot_id"]) is str
                and re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", body["boot_id"]),
                "BOOTSTRAP_BOOT",
            )
        elif name == "owner.json":
            require(
                body["run"] == RUN
                and all(
                    type(body[key]) is int and body[key] > 0
                    for key in ("pid", "pgid", "leader_start")
                ),
                "OWNER_BINDING",
            )
        elif name == "uncertainty.json":
            require(
                body == {"format": "linux-gate.role-uncertainty.v1", "run": RUN}, "MARKER_FIELDS"
            )
        body = public_projection(name, body)
        return {
            "state": "READ",
            "stat": identity(before),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "public": body,
        }
    finally:
        close_all((descriptor,), sys.exception())


def optional_record(directory: int, name: str, fields: frozenset[str]) -> dict[str, Any]:
    try:
        return read_record(directory, name, fields, uid=0)
    except FileNotFoundError:
        return {"state": "ABSENT"}
    except (OSError, ValueError, TypeError) as error:
        return {
            "state": "UNOBSERVED_UNSAFE",
            "error_type": type(error).__name__,
            "errno": getattr(error, "errno", None),
        }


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
            require(
                identity(os.fstat(child))[:5]
                == identity(os.stat(name, dir_fd=current, follow_symlinks=False))[:5],
                "PREFIX_PARENT_CHANGED",
            )
            current = child
        before = os.stat(parts[-1], dir_fd=current, follow_symlinks=False)
        after = os.stat(parts[-1], dir_fd=current, follow_symlinks=False)
        require(identity(before) == identity(after), "PREFIX_CHANGED")
        return {
            "state": "PRESENT",
            "stat": identity(before),
            "symlink": stat.S_ISLNK(before.st_mode),
        }
    except FileNotFoundError:
        return {"state": "ABSENT"}
    except (OSError, ValueError) as error:
        return {
            "state": "UNOBSERVED_UNSAFE",
            "error_type": type(error).__name__,
            "errno": getattr(error, "errno", None),
        }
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
        record = read_record(
            directory,
            ".runner.lock",
            frozenset({"run", "pid", "pgid", "leader_start"}),
            uid=meta.st_uid,
            mode=0o600,
            compact=False,
        )
        require(
            type(record["public"]["run"]) is str
            and record["public"]["run"].isascii()
            and len(record["public"]["run"]) <= RUN_LIMIT,
            "LOCK_FIELDS",
        )
        record["record_run_is_incident"] = record["public"]["run"] == RUN
        return record  # noqa: TRY300 -- Keep the return under the same held-FD finally.
    except FileNotFoundError:
        return {"state": "ABSENT"}
    except (OSError, ValueError, TypeError) as error:
        return {
            "state": "UNOBSERVED_UNSAFE",
            "error_type": type(error).__name__,
            "errno": getattr(error, "errno", None),
        }
    finally:
        close_all(tuple(reversed(opened)), sys.exception())


def proc_numbers(raw: bytes) -> dict[str, int]:
    """Discard process comm; output only actual numeric custody fields."""
    end = raw.rfind(b")")
    require(end > 0 and len(raw) <= LIMIT, "PROC_STAT")
    tail = raw[end + 1 :].split()
    require(len(tail) >= PROC_MIN_FIELDS, "PROC_STAT")
    return {
        "pid": int(raw.split(b" ", 1)[0]),
        "ppid": int(tail[1]),
        "pgid": int(tail[2]),
        "session": int(tail[3]),
        "start_ticks": int(tail[19]),
    }


def pidfd_number(pidfd: int) -> int:
    descriptor = os.open(f"/proc/self/fdinfo/{pidfd}", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        raw = os.read(descriptor, LIMIT + 1)
        require(len(raw) <= LIMIT, "PIDFD_INFO_LIMIT")
        rows = [
            line.partition(b":")[2].strip() for line in raw.splitlines() if line.startswith(b"Pid:")
        ]
        require(len(rows) == 1, "PIDFD_INFO")
        return int(rows[0])
    finally:
        close_all((descriptor,), sys.exception())


def process_from_held(pid: int, pidfd: int, directory: int) -> dict[str, Any]:
    """The real held pidfd and proc directory must still refer to one live PID."""
    if select.select([pidfd], [], [], 0)[0] or pidfd_number(pidfd) != pid:
        return {
            "state": "UNOBSERVED_CHANGED",
            "pid": pid,
            "reason": "PIDFD_TERMINAL_OR_REASSOCIATED",
        }
    descriptor = os.open("stat", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        before = proc_numbers(os.read(descriptor, LIMIT + 1))
    finally:
        close_all((descriptor,), sys.exception())
    descriptor = os.open("status", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        raw = os.read(descriptor, STATUS_LIMIT + 1)
        require(len(raw) <= STATUS_LIMIT, "PROC_STATUS_LIMIT")
    finally:
        close_all((descriptor,), sys.exception())
    credentials: dict[str, list[int]] = {}
    for line in raw.splitlines():
        key, separator, value = line.partition(b":")
        if key in {b"Uid", b"Gid", b"Groups"}:
            require(bool(separator) and key.decode() not in credentials, "PROC_STATUS")
            credentials[key.decode()] = [int(item) for item in value.split()]
    require(set(credentials) == {"Uid", "Gid", "Groups"}, "PROC_STATUS")
    descriptor = os.open("stat", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        after = proc_numbers(os.read(descriptor, LIMIT + 1))
    finally:
        close_all((descriptor,), sys.exception())
    if (
        before != after
        or before["pid"] != pid
        or select.select([pidfd], [], [], 0)[0]
        or pidfd_number(pidfd) != pid
    ):
        return {
            "state": "UNOBSERVED_CHANGED",
            "pid": pid,
            "reason": "PROCESS_CHANGED_DURING_STATUS",
        }
    return {"state": "OBSERVED", **before, "credentials": credentials, "pidfd_terminal": False}


def proc_record(pid: int) -> dict[str, Any]:
    require(type(pid) is int and pid >= 1, "PID")
    descriptor = pidfd = -1
    try:
        pidfd = os.pidfd_open(pid)
        descriptor = os.open(f"/proc/{pid}", DIRECTORY)
        return process_from_held(pid, pidfd, descriptor)
    except (ProcessLookupError, FileNotFoundError):
        return {"state": "ABSENT_AT_READ", "pid": pid}
    except (OSError, ValueError, IndexError) as error:
        return {
            "state": "UNOBSERVED_CHANGED",
            "pid": pid,
            "error_type": type(error).__name__,
            "errno": getattr(error, "errno", None),
        }
    finally:
        close_all((descriptor, pidfd), sys.exception())


def root_uid_sample(item: dict[str, Any]) -> bool:
    """Select actual observed Root UID metadata; this says nothing about ownership."""
    return item.get("state") == "OBSERVED" and 0 in item.get("credentials", {}).get("Uid", [])


def observed_ancestor_chain(pid: int, timer: int) -> dict[str, Any]:
    """Read numeric ancestry through held proc/pidfd samples; no owner inference."""
    nodes: list[dict[str, Any]] = []
    seen: set[int] = set()
    current = pid
    state = "UNKNOWN_ANCESTOR_LIMIT"
    for _ in range(ANCESTOR_LIMIT):
        active(timer)
        if current in seen:
            state = "UNKNOWN_ANCESTOR_CYCLE"
            break
        seen.add(current)
        item = proc_record(current)
        nodes.append(item)
        if item["state"] != "OBSERVED":
            state = "UNKNOWN_ANCESTOR_UNOBSERVED"
            break
        if current == 1:
            state = "OBSERVED_CHAIN_TO_PID1_RECHECKED"
            break
        parent = item["ppid"]
        if type(parent) is not int or parent < 1:
            state = "UNKNOWN_ANCESTOR_PARENT"
            break
        current = parent
    if state == "OBSERVED_CHAIN_TO_PID1_RECHECKED":
        for item in nodes:
            active(timer)
            if proc_record(item["pid"]) != item:
                state = "UNKNOWN_ANCESTOR_CHANGED"
                break
    return {
        "state": state,
        "nodes": nodes,
        "observer_pid_argument": pid,
        "scope": "RECHECKED_NONATOMIC_PUBLIC_ANCESTRY_NOT_OWNERSHIP",
        "unknown_means": "HOLD_NOT_ABSENCE_OR_DISPOSITION",
    }


def active(timer: int) -> None:
    require(not select.select([timer], [], [], 0)[0], "READ_TIMER")


def numeric_process(row: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {
        key: row[key]
        for key in ("state", "pid", "ppid", "pgid", "session", "start_ticks", "pidfd_terminal")
        if key in row
    }
    if "credentials" in row:
        result["uid"] = row["credentials"]["Uid"][:4]
        result["gid"] = row["credentials"]["Gid"][:4]
    return result


def _fd_snapshot(
    directory: int, held: list[int], alive: Callable[[], None]
) -> dict[str, tuple[int, int, int]]:
    """Never readlink a descriptor. Only O_PATH/fstat; retain socket paths through table read."""
    parent = os.open("fd", DIRECTORY, dir_fd=directory)
    try:
        names = sorted(os.listdir(parent))  # noqa: PTH208 -- Held proc FD enumeration; no path following.
        require(len(names) <= PROCESS_LIMIT and all(n.isdecimal() for n in names), "FD_LIMIT")
        result = {}
        for name in names:
            alive()
            descriptor = os.open(name, os.O_PATH | os.O_CLOEXEC, dir_fd=parent)
            try:
                meta = os.fstat(descriptor)
                result[name] = (meta.st_dev, meta.st_ino, stat.S_IFMT(meta.st_mode))
                if stat.S_ISSOCK(meta.st_mode):
                    held.append(descriptor)
                    descriptor = -1
            finally:
                close_all((descriptor,), sys.exception())
        require(sorted(os.listdir(parent)) == names, "FD_SET_CHANGED")  # noqa: PTH208 -- Same held proc FD, no target paths.
        return result
    finally:
        close_all((parent,), sys.exception())


def _bounded_proc_read(descriptor: int, limit: int, alive: Callable[[], None]) -> bytes:
    result = bytearray()
    while True:
        alive()
        chunk = os.read(descriptor, min(65536, limit + 1 - len(result)))
        if not chunk:
            return bytes(result)
        result.extend(chunk)
        require(len(result) <= limit, "TCP_TABLE_LIMIT")


def _tcp_associations(
    inodes: set[int], alive: Callable[[], None]
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """Discard all addresses. Output only socket-owned inode/state/local ports22 or22022."""
    states: dict[str, str] = {}
    result: list[dict[str, Any]] = []
    for protocol in ("tcp", "tcp6"):
        alive()
        descriptor = -1
        try:
            descriptor = os.open(
                "/proc/net/" + protocol, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
            )
            raw = _bounded_proc_read(descriptor, TCP_TABLE_BYTES, alive)
            for line in raw.splitlines()[1:]:
                alive()
                parts = line.split()
                require(len(parts) >= TCP_MIN_COLUMNS, "TCP_TABLE_ROW")
                port = int(parts[1].rpartition(b":")[2], 16)
                inode = int(parts[9])
                if port in {22, 22022} and inode in inodes:
                    state = parts[3].decode("ascii")
                    require(re.fullmatch(r"[0-9A-F]{2}", state), "TCP_STATE")
                    result.append(
                        {"protocol": protocol, "local_port": port, "state": state, "inode": inode}
                    )
            states[protocol] = "READ_BOUNDED_ADDRESSES_DISCARDED"
        except OSError as error:
            states[protocol] = "UNOBSERVED_ERRNO_" + str(error.errno)
        finally:
            close_all((descriptor,), sys.exception())
    return states, result


def provenance_metadata(  # noqa: PLR0915 -- One held pidfd/proc/exe/netns metadata lifetime; no actions.
    pid: int, expected_birth: int | None, *, alive: Callable[[], None]
) -> dict[str, Any]:
    """Held pidfd/proc lifetime + exe O_PATH + same-netns socket metadata; never payload."""
    opened: list[int] = []
    pidfd = -1
    before: dict[str, Any] | None = None
    stage = "PIDFD_AND_PROC"
    try:
        alive()
        pidfd = os.pidfd_open(pid)
        opened.append(pidfd)
        directory = os.open(f"/proc/{pid}", DIRECTORY)
        opened.append(directory)
        before = process_from_held(pid, pidfd, directory)
        if before["state"] != "OBSERVED":
            return {"state": "UNOBSERVED_CHANGED", "pid": pid, "process": numeric_process(before)}
        if expected_birth is not None and before["start_ticks"] != expected_birth:
            return {
                "state": "RECORDED_BIRTH_NOT_PRESENT",
                "pid": pid,
                "expected_birth": expected_birth,
                "process": numeric_process(before),
                "executable_or_socket_read": False,
            }
        alive()
        stage = "EXECUTABLE_METADATA"
        link = os.readlink("exe", dir_fd=directory)
        require(len(os.fsencode(link)) <= EXE_LINK_BYTES, "EXE_LINK_LIMIT")
        executable = os.open("exe", os.O_PATH | os.O_CLOEXEC, dir_fd=directory)
        opened.append(executable)
        exestat = os.fstat(executable)
        require(stat.S_ISREG(exestat.st_mode), "EXE_NOT_REGULAR")
        observer_net = os.open("/proc/self/ns/net", os.O_PATH | os.O_CLOEXEC)
        opened.append(observer_net)
        target_net = os.open("ns/net", os.O_PATH | os.O_CLOEXEC, dir_fd=directory)
        opened.append(target_net)
        observer_meta, target_meta = os.fstat(observer_net), os.fstat(target_net)
        observer_identity = (observer_meta.st_dev, observer_meta.st_ino)
        target_identity = (target_meta.st_dev, target_meta.st_ino)
        network: dict[str, Any] = {
            "state": "UNOBSERVED_DIFFERENT_NETNS",
            "observer_netns": observer_identity,
            "target_netns": target_identity,
            "socket_associations": [],
        }
        if observer_identity == target_identity:
            stage = "SOCKET_FD_AND_TCP_METADATA"
            first = _fd_snapshot(directory, opened, alive)
            socket_inodes = {inode for _, inode, kind in first.values() if kind == stat.S_IFSOCK}
            tables, associations = _tcp_associations(socket_inodes, alive)
            second = _fd_snapshot(directory, opened, alive)
            require(first == second, "FD_SNAPSHOT_CHANGED")
            network = {
                "state": "OBSERVED"
                if all(v == "READ_BOUNDED_ADDRESSES_DISCARDED" for v in tables.values())
                else "PARTIALLY_OBSERVED",
                "observer_netns": observer_identity,
                "target_netns": target_identity,
                "fd_snapshot_stable": True,
                "tables": tables,
                "socket_associations": associations,
            }
        alive()
        stage = "FINAL_PROCESS_EXE_NETNS_RECHECK"
        check = os.open("exe", os.O_PATH | os.O_CLOEXEC, dir_fd=directory)
        opened.append(check)
        check_stat = os.fstat(check)
        net_check = os.open("ns/net", os.O_PATH | os.O_CLOEXEC, dir_fd=directory)
        opened.append(net_check)
        observer_check = os.open("/proc/self/ns/net", os.O_PATH | os.O_CLOEXEC)
        opened.append(observer_check)
        after = process_from_held(pid, pidfd, directory)
        require(
            after["state"] == "OBSERVED"
            and all(
                before[k] == after[k] for k in ("pid", "ppid", "pgid", "session", "start_ticks")
            ),
            "PROCESS_CONTEXT_CHANGED",
        )
        require(
            link == os.readlink("exe", dir_fd=directory)
            and (exestat.st_dev, exestat.st_ino, stat.S_IFMT(exestat.st_mode))
            == (check_stat.st_dev, check_stat.st_ino, stat.S_IFMT(check_stat.st_mode)),
            "EXE_CHANGED",
        )
        require(
            (os.fstat(net_check).st_dev, os.fstat(net_check).st_ino) == target_identity
            and (os.fstat(observer_check).st_dev, os.fstat(observer_check).st_ino)
            == observer_identity,
            "NETNS_CHANGED",
        )
        alive()
        return {
            "state": "OBSERVED_PROVENANCE_METADATA",
            "pid": pid,
            "process": numeric_process(after),
            "executable": {
                "link": link,
                "dev": exestat.st_dev,
                "ino": exestat.st_ino,
                "type": stat.S_IFMT(exestat.st_mode),
            },
            "network": network,
            "ownership_or_infrastructure_verified": False,
            "executable_payload_or_privateFDtarget_read": False,
        }
    except (ProcessLookupError, FileNotFoundError) as error:
        return {
            "state": "ABSENT_AT_READ" if pidfd < 0 else "UNOBSERVED_CHANGED",
            "pid": pid,
            "error_type": type(error).__name__,
            "errno": error.errno,
            "failed_stage": stage,
            "process_at_first_read": numeric_process(before) if before is not None else None,
        }
    except (OSError, ValueError) as error:
        return {
            "state": "UNOBSERVED_CHANGED",
            "pid": pid,
            "error_type": type(error).__name__,
            "errno": getattr(error, "errno", None),
            "failed_stage": stage,
            "process_at_first_read": numeric_process(before) if before is not None else None,
            "reason": str(error) if isinstance(error, ObservationRefusedError) else None,
        }
    finally:
        close_all(tuple(reversed(opened)), sys.exception())


def fixed_provenance(alive: Callable[[], None]) -> dict[str, Any]:
    before = _native_namespace_view()
    records = {
        "rejected6404_birth33203044": provenance_metadata(6404, 33203044, alive=alive),
        "parent69_actual_fresh_birth": provenance_metadata(69, None, alive=alive),
    }
    alive()
    require(_native_namespace_view() == before, "PROVENANCE_NAMESPACE_CHANGED")
    return {
        "records": records,
        "native_namespaces": before,
        "FLOCK_STATE": "UNOBSERVED_NOT_TAKEN",
        "classification_or_cleanup_authorized": False,
    }


def capture() -> dict[str, Any]:  # noqa: PLR0915 -- One fixed read-only FD/timer custody lifetime.
    require(len(PREFIXES) == PREFIX_COUNT, "FIXED_PREFIX_SCOPE_UNBOUND")
    require(
        sys.platform == "linux"
        and os.uname().machine == "aarch64"
        and os.uname().nodename == "trader-test2"
        and sys.version_info[:3] == (3, 14, 8),
        "FIXED_P7_NATIVE_PROFILE",
    )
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
            require(
                meta.st_uid == meta.st_gid == 0 and not meta.st_mode & 0o022, "NAMESPACE_PARENT"
            )
            require(
                identity(meta)[:5]
                == identity(os.stat(name, dir_fd=parent, follow_symlinks=False))[:5],
                "NAMESPACE_CHANGED",
            )
            if name != "scratch":
                require(stat.S_IMODE(meta.st_mode) == PRIVATE_MODE, "NAMESPACE_MODE")
        base = os.fstat(current)
        require((base.st_dev, base.st_ino) == (DEV, INO), "FIXED_CREATION_IDENTITY")
        bootstrap = optional_record(
            current,
            "bootstrap-owner.json",
            frozenset(
                {
                    "format",
                    "run",
                    "dev",
                    "ino",
                    "pid",
                    "pgid",
                    "session",
                    "start_ticks",
                    "boot_id",
                    "namespaces",
                }
            ),
        )
        owner = optional_record(
            current, "owner.json", frozenset({"run", "pid", "pgid", "leader_start"})
        )
        records = {
            "bootstrap": bootstrap,
            "owner": owner,
            "uncertainty": optional_record(
                current, "uncertainty.json", frozenset({"format", "run"})
            ),
        }
        for name in PREFIX_RECORDS:
            record = optional_record(current, name, frozenset({"path", "identity"}))
            if record.get("state") == "READ":
                require(record["public"]["path"] in PREFIXES, "PREFIX_PUBLIC_PATH")
            records[name] = record
        records["data_before"] = optional_record(
            current,
            "trade-portal-data-before.json",
            frozenset(
                {
                    "stat",
                    "disposition",
                    "xattr_names",
                    "entry_count",
                    "entry_metadata_sha256",
                    "reader_witness",
                }
            ),
        )
        body = bootstrap.get("public", {})
        wanted = body.get("pid")
        original = (
            proc_record(wanted)
            if type(wanted) is int and wanted > 1
            else {"state": "UNKNOWN_UNRECORDED", "reason": "BOOTSTRAP_RECORD_NOT_READ"}
        )
        namespace = _native_namespace_view()
        boot_fd = os.open(
            "/proc/sys/kernel/random/boot_id", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        try:
            boot = os.read(boot_fd, 129).decode("ascii").strip()
            require(
                re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot), "CURRENT_BOOT"
            )
        finally:
            close_all((boot_fd,), sys.exception())
        pids = sorted(
            int(name)
            for name in os.listdir("/proc")  # noqa: PTH208 -- Transient proc metadata names; no process content paths.
            if name.isdecimal() and int(name) >= 1
        )
        require(len(pids) <= PROCESS_LIMIT, "PROCESS_LIMIT")
        processes = []
        root_processes = []
        unobserved = []
        for pid in pids:
            active(timer)
            item = proc_record(pid)
            if item["state"] == "UNOBSERVED_CHANGED":
                unobserved.append(item)
            if root_uid_sample(item):
                root_processes.append(item)
            creds = item.get("credentials", {}).get("Uid", [])
            if (
                set(creds) & ACTOR_UIDS
                or pid == wanted
                or item.get("pgid") == body.get("pgid")
                or item.get("session") == body.get("session")
            ):
                processes.append(item)
        observer_pid = os.getpid()
        observer_chain = observed_ancestor_chain(observer_pid, timer)
        pid1 = proc_record(1)
        root = "/scratch/linux-gate-installed-role/" + RUN
        markers = {
            name: stat_leaf(root + "/" + name)
            for name in ("uncertainty.json", "namespace-census.json", "result.json")
        }
        prefixes = {name: stat_leaf(name) for name in PREFIXES}
        data_parent = stat_leaf("/data")
        lock = runner_lock()
        old_namespace = body.get("namespaces", {})
        same_context = (
            boot == body.get("boot_id")
            and namespace["mandatory"] == old_namespace.get("mandatory")
            and namespace["time_interface"]["state"]
            == old_namespace.get("time_interface_state_only")
        )
        provenance = (
            fixed_provenance(lambda: active(timer))
            if same_context
            else {
                "state": "UNOBSERVED_RECORDED_BOOT_NAMESPACE_CHANGED",
                "classification_or_cleanup_authorized": False,
            }
        )
        require(identity(os.fstat(current))[:5] == identity(base)[:5], "NAMESPACE_CHANGED")
        for parent, name, descriptor in edges:
            require(
                identity(os.fstat(descriptor))[:5]
                == identity(os.stat(name, dir_fd=parent, follow_symlinks=False))[:5],
                "NAMESPACE_EDGE_CHANGED",
            )
        active(timer)
        return {
            "purpose": "READ_ONLY_PUBLIC_CUSTODY_FACTS_NOT_DISPOSITION",
            "source_head": HEAD,
            "run": RUN,
            "dev": DEV,
            "ino": INO,
            "target": "test2",
            "namespace_stat": identity(base),
            "native_namespaces": namespace,
            "native_boot_id": boot,
            "public_records": records,
            "original_pid_at_read": original,
            "actor_group_session_processes_at_read": processes,
            "root_uid0_processes_at_read": root_processes,
            "observer_pid_at_read": observer_pid,
            "observer_ancestor_chain_at_read": observer_chain,
            "pid1_at_read": pid1,
            "root_process_ownership": "UNASSESSED_NO_ABSENCE_OR_DISPOSITION_CLAIM",
            "fixed_two_pid_provenance": provenance,
            "public_executable_binary_location_may_be_read": True,
            "argv_env_cwd_privateFDtarget_payload_read": False,
            "process_census_atomicity": "NONATOMIC_AT_READ_ONLY_UNKNOWN_REMAINS_HOLD",
            "marker_metadata_only": markers,
            "unobserved_processes_at_read": unobserved,
            "fixed_prefix_metadata_only": prefixes,
            "data_parent_metadata_only": data_parent,
            "runner_lock_read_only_no_flock": lock,
            "flock_state": "FLOCK_STATE_UNOBSERVED",
            "data_before_producer": {
                "source_name": "scripts/linux_trade_portal_data.py::DataWindow.before_record",
                "original_B6_caller": "scripts/linux_si9_root_control.py:5354",
                "record_state": records["data_before"]["state"],
                "producer_execution_or_restore_inference": "UNKNOWN_NOT_CLAIMED",
            },
            "private_content_read": False,
            "mutation_or_cleanup": False,
        }
    finally:
        close_all((*reversed(opened), timer), sys.exception())


if __name__ == "__main__":
    print(canonical(capture()).decode("ascii"), flush=True)
