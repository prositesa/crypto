"""One exact failed CLI fixture namespace: fresh census, then explicit Root ACK retirement."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shlex
import stat
import zlib
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from pathlib import Path
    from types import ModuleType
    from typing import NoReturn

RUN = "DIAG-P7-NATIVE55-81DD-TEST2-20261124--role-f6ead8741072da43ee8fa67593c4c2c4"
TARGET = "test2"
DEV = 27
INO = 36966953
ACK_FORMAT = "linux-gate.cli-incident-retire-ack.v1"
CENSUS_FORMAT = "linux-gate.cli-incident-census.v1"
LIMIT = 16 * 1024 * 1024
ENTRY_LIMIT = 20000
TRANSPORT_LIMIT = 32000
READ_CLOCK_FORMAT = "linux-gate.cli-incident-native-read-clock.v1"
READ_CLOCK_PREFIX = "CLI-INCIDENT-READ-CLOCK "
READ_CLOCK_SCOPE = "NATIVE_OS_FACT_READ_METADATA_ONLY_NO_AUTHORITY_OR_HORIZON"
READ_CLOCK_LIMIT = 4096
_NS_PER_SECOND = 1_000_000_000
_NS_PER_MICROSECOND = 1000
_STATE = frozenset(
    {
        "credentials",
        "boot_id",
        "namespaces",
        "bootstrap",
        "owner",
        "lock",
        "marker",
        "created",
        "owner_dead",
        "temp_absent",
        "entries",
        "prefixes_absent",
    }
)


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        if name in result:
            raise ValueError("duplicate")
        result[name] = value
    return result


def _object(raw: bytes, word: str, limit: int) -> dict[str, Any]:
    if not 0 < len(raw) <= limit:
        raise ValueError(word)
    try:
        body = json.loads(raw, object_pairs_hook=_pairs)
    except (ValueError, TypeError, RecursionError) as error:
        raise ValueError(word) from error
    if type(body) is not dict or canonical(body) != raw:
        raise ValueError(word)
    return body


def _record_identity(meta: os.stat_result) -> tuple[int, ...]:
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


def _read_record(path: Path, limit: int) -> bytes:
    before = path.lstat()
    if (
        path.is_symlink()
        or path.is_junction()
        or not stat.S_ISREG(before.st_mode)
        or before.st_nlink != 1
        or not 0 < before.st_size <= limit
    ):
        raise ValueError("EVIDENCE")
    descriptor = os.open(
        path,
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NONBLOCK", 0),
    )
    primary: BaseException | None = None
    try:
        if _record_identity(os.fstat(descriptor)) != _record_identity(before):
            _refuse("EVIDENCE")
        data = bytearray()
        while len(data) <= limit:
            piece = os.read(descriptor, min(65536, limit + 1 - len(data)))
            if not piece:
                break
            data.extend(piece)
        if (
            len(data) != before.st_size
            or _record_identity(os.fstat(descriptor)) != _record_identity(before)
            or _record_identity(path.lstat()) != _record_identity(before)
        ):
            _refuse("EVIDENCE")
        return bytes(data)
    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            os.close(descriptor)
        except OSError as error:
            if primary is None:
                raise
            primary.add_note("CLI_INCIDENT_LOCAL_FD_RETIREMENT_UNCONFIRMED")
            raise primary from error


def _hex(value: object, count: int) -> bool:
    return type(value) is str and re.fullmatch("[0-9a-f]{" + str(count) + "}", value) is not None


def parse_ack(
    raw: bytes, *, census_sha256: str, program_sha256: str, source_head: str
) -> dict[str, object]:
    body = _object(raw, "ROOT_ACK", 4096)
    expected = {
        "format": ACK_FORMAT,
        "run": RUN,
        "target": TARGET,
        "dev": DEV,
        "ino": INO,
        "census_sha256": census_sha256,
        "program_sha256": program_sha256,
        "source_head": source_head,
    }
    if (
        not (_hex(census_sha256, 64) and _hex(program_sha256, 64) and _hex(source_head, 40))
        or body != expected
    ):
        raise ValueError("ROOT_ACK")
    if type(body["dev"]) is not int or type(body["ino"]) is not int:
        raise ValueError("ROOT_ACK")
    return body


def parse_census(raw: bytes, *, program_sha256: str, source_head: str) -> dict[str, object]:
    body = _object(raw, "CENSUS", LIMIT)
    expected = {
        "format": CENSUS_FORMAT,
        "run": RUN,
        "target": TARGET,
        "dev": DEV,
        "ino": INO,
        "program_sha256": program_sha256,
        "source_head": source_head,
        "state": body.get("state"),
    }
    state = body.get("state")
    if (
        not (_hex(program_sha256, 64) and _hex(source_head, 40))
        or body != expected
        or type(body["dev"]) is not int
        or type(body["ino"]) is not int
        or type(state) is not dict
        or set(state) != _STATE
    ):
        raise ValueError("CENSUS")
    if (
        state.get("owner_dead") is not True
        or state.get("temp_absent") is not True
        or state.get("prefixes_absent") is not True
    ):
        raise ValueError("CENSUS")
    credentials = state.get("credentials")
    if (
        type(credentials) is not dict
        or credentials.get("uid") != [0, 0, 0]
        or credentials.get("gid") != [0, 0, 0]
    ):
        raise ValueError("CENSUS")
    if (
        type(state.get("boot_id")) is not str
        or re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", state["boot_id"]) is None
    ):
        raise ValueError("CENSUS")
    if (
        any(
            type(state.get(name)) is not dict
            for name in ("namespaces", "bootstrap", "owner", "lock", "marker", "created", "entries")
        )
        or not state["entries"]
        or len(state["entries"]) > ENTRY_LIMIT
    ):
        raise ValueError("CENSUS")
    return body


def _render_utc_ns(value: int) -> str | None:
    """Format supplied metadata only; unsupported calendar ranges never reject a clock."""
    seconds, nanoseconds = divmod(value, _NS_PER_SECOND)
    try:
        return (
            datetime.fromtimestamp(seconds, UTC)
            .replace(microsecond=nanoseconds // _NS_PER_MICROSECOND)
            .isoformat()
        )
    except (OverflowError, OSError, ValueError):
        return None


def parse_read_clock(output: str, phase: str, *, complete: bool = True) -> dict[str, object]:
    """Closed external wire metadata; no age, ordering, freshness or permission decision."""
    if phase not in {"census", "retire"}:
        raise ValueError("READ_CLOCK")
    lines = [
        line.removeprefix(READ_CLOCK_PREFIX)
        for line in output.splitlines()
        if line.startswith(READ_CLOCK_PREFIX)
    ]
    if len(lines) != 1:
        raise ValueError("READ_CLOCK")
    body = _object(lines[0].encode("ascii"), "READ_CLOCK", READ_CLOCK_LIMIT)
    reads = body.get("reads")
    maximum = 1 if phase == "census" else 2
    if (
        set(body) != {"format", "run", "target", "phase", "clock_domain", "reads"}
        or body["format"] != READ_CLOCK_FORMAT
        or body["run"] != RUN
        or body["target"] != TARGET
        or body["phase"] != phase
        or body["clock_domain"] != "NATIVE_OS_CLOCK_REALTIME_NS"
        or type(reads) is not list
        or len(reads) > maximum
        or (complete and len(reads) != maximum)
    ):
        raise ValueError("READ_CLOCK")
    rendered = []
    for row in reads:
        if (
            type(row) is not dict
            or set(row) != {"read_started_utc_ns", "read_ended_utc_ns"}
            or type(row["read_started_utc_ns"]) is not int
            or type(row["read_ended_utc_ns"]) is not int
        ):
            raise ValueError("READ_CLOCK")
        # Raw signed integers are preserved, including wall-clock movement and
        # dates outside this host's formatting range. None is formatting-only.
        rendered.append(
            {
                **row,
                "read_started_utc": _render_utc_ns(row["read_started_utc_ns"]),
                "read_ended_utc": _render_utc_ns(row["read_ended_utc_ns"]),
            }
        )
    return {**body, "reads": rendered, "clock_scope": READ_CLOCK_SCOPE}


_NATIVE = r"""import fcntl, hashlib, json, os, re, select, stat, subprocess, sys, time, types

RUN = "DIAG-P7-NATIVE55-81DD-TEST2-20261124--role-f6ead8741072da43ee8fa67593c4c2c4"
BASE = "/scratch/linux-gate-installed-role/" + RUN
DEV, INO = 27, 36966953
GATE_SHA = "80573aaa89a60cacfce724b81ab51e5bfd2367a131a0a85aaadfe106753aae8f"
CLI_SHA = "8bcc23e84254dc8ec82252cec7c1c57bc3116045b241ef791e6382f8aa07c94a"
BINDING_SHA = "bff815900604e1080339e076ee323160f849edfc1f2e4b01f03bb97b0945e151"
PACK_SHA = "dbb3137fc870fa16d554c902e9b1a1448fd4192151e2c66c8414d31905cae8c0"
PAYLOAD_SHA = "580821cada5fe84f5db1ab892c8738fc6257ef8e78908e084c7d0d451a970063"
MANIFEST_SHA = "dd23ad3b66663792e10ca28cf99777705ba75fce39f299b21112ea1c1c28301a"
phase, acked, program_sha, head = sys.argv[1:]
owned = []
scope = None
changed = False
read_clock = []
progress = {"marker": "PRESENT", "namespace_census": "ABSENT", "namespace_removed": False}
flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def refuse(word):
    raise RuntimeError("CLI_INCIDENT_REFUSED:" + word)


def require(ok, word):
    if not ok:
        refuse(word)


def canonical(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def pairs(items):
    out = {}
    for key, value in items:
        require(key not in out, "GRAMMAR")
        out[key] = value
    return out


def identity(meta):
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


def active():
    require(not select.select([timer], [], [], 0)[0], "TIMER")


def close(fd):
    owned.remove(fd)
    os.close(fd)


def read(parent, name, limit, mode=None, empty=False):
    active()
    fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
    owned.append(fd)
    before = os.fstat(fd)
    require(
        stat.S_ISREG(before.st_mode)
        and (before.st_uid, before.st_gid, before.st_nlink) == (0, 0, 1)
        and not before.st_mode & 0o022
        and (0 <= before.st_size <= limit if empty else 0 < before.st_size <= limit),
        "FILE",
    )
    if mode is not None:
        require(stat.S_IMODE(before.st_mode) == mode, "MODE")
    data = bytearray()
    while True:
        active()
        part = os.read(fd, min(65536, limit + 1 - len(data)))
        if not part:
            break
        data.extend(part)
        require(len(data) <= before.st_size, "SIZE")
    require(
        len(data) == before.st_size
        and identity(os.fstat(fd)) == identity(before)
        and identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) == identity(before),
        "FILE_CHANGED",
    )
    close(fd)
    return bytes(data), list(identity(before))


def object_record(raw):
    body = json.loads(raw, object_pairs_hook=pairs)
    require(type(body) is dict and canonical(body) == raw, "GRAMMAR")
    return body


def walk(path):
    current = os.open("/", flags)
    owned.append(current)
    for name in path.strip("/").split("/"):
        if not name:
            continue
        child = os.open(name, flags, dir_fd=current)
        owned.append(child)
        before = os.fstat(child)
        named = os.stat(name, dir_fd=current, follow_symlinks=False)
        require(
            identity(before) == identity(named)
            and stat.S_ISDIR(before.st_mode)
            and (before.st_uid, before.st_gid) == (0, 0)
            and not before.st_mode & 0o022,
            "ANCESTOR",
        )
        current = child
    return current


def load(name, filename, size, pin):
    directory = walk(BASE + "/source/work/scripts")
    raw, _meta = read(directory, filename, size, 0o644)
    require(len(raw) == size and hashlib.sha256(raw).hexdigest() == pin, "SOURCE")
    module = types.ModuleType(name)
    module.__file__ = BASE + "/source/work/scripts/" + filename
    sys.modules[name] = module
    exec(compile(raw, module.__file__, "exec"), module.__dict__)
    return module


def absent(path):
    try:
        os.lstat(path)
    except FileNotFoundError:
        return
    refuse("PREFIX_PRESENT")


def process_absent(pid):
    try:
        fd = os.pidfd_open(pid)
    except ProcessLookupError:
        return
    owned.append(fd)
    require(bool(select.select([fd], [], [], 0)[0]), "OWNER_LIVE")
    close(fd)


def lock_custody():
    require(
        identity(os.stat("data", dir_fd=lock_root, follow_symlinks=False))
        == identity(os.fstat(data_parent))
        == identity(data_meta),
        "DATA_METADATA",
    )
    require(
        identity(os.stat("test-runs", dir_fd=data_parent, follow_symlinks=False))
        == identity(os.fstat(lock_parent))
        == identity(runs_meta),
        "LOCK_CHANGED",
    )
    require(
        identity(os.stat(".runner.lock", dir_fd=lock_parent, follow_symlinks=False))
        == identity(os.fstat(lock)),
        "LOCK_CHANGED",
    )


def capture():
    started = time.time_ns()
    primary = None
    try:
        return capture_facts()
    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            read_clock.append({"read_started_utc_ns": started, "read_ended_utc_ns": time.time_ns()})
        except BaseException:
            if primary is None:
                raise
            primary.add_note("CLI_INCIDENT_READ_CLOCK_CAPTURE_UNCONFIRMED")


def capture_facts():
    lock_custody()
    active()
    scope.verify()
    base = scope.directory
    require(base is not None, "CREATION")
    root = os.fstat(base)
    require((root.st_dev, root.st_ino) == (DEV, INO), "CREATION")
    raw, _ = read(base, "staging.json", 4096, 0o444)
    require(
        object_record(raw)
        == {"format": "linux-gate.role-staging.v1", "run": RUN, "dev": DEV, "ino": INO},
        "CREATION",
    )
    bootstrap_raw, bootstrap_meta = read(base, "bootstrap-owner.json", 4096, 0o444)
    bootstrap = object_record(bootstrap_raw)
    require(
        set(bootstrap)
        == {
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
        and bootstrap["format"] == "linux-gate.role-bootstrap-owner.v1"
        and bootstrap["run"] == RUN
        and (bootstrap["dev"], bootstrap["ino"]) == (DEV, INO),
        "OWNER",
    )
    require(
        all(
            type(bootstrap[k]) is int and bootstrap[k] > 0
            for k in ("pid", "pgid", "session", "start_ticks")
        )
        and bootstrap["pid"] == bootstrap["pgid"] == bootstrap["session"]
        and bootstrap["pid"] != os.getpid(),
        "OWNER",
    )
    with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as stream:
        boot = stream.read(128).strip()
    namespaces = g._root_role_native_namespaces()
    require(bootstrap["boot_id"] == boot and bootstrap["namespaces"] == namespaces, "NAMESPACE")
    owner_raw, owner_meta = read(base, "owner.json", 4096, 0o444)
    owner = object_record(owner_raw)
    require(
        owner
        == {
            "run": RUN,
            "pid": bootstrap["pid"],
            "pgid": bootstrap["pgid"],
            "leader_start": bootstrap["start_ticks"],
        },
        "OWNER",
    )
    process_absent(bootstrap["pid"])
    for name in os.listdir("/proc"):
        active()
        if not name.isdecimal():
            continue
        try:
            with open("/proc/" + name + "/stat", "rb") as stream:
                fields = stream.read(4096).rpartition(b") ")[2].split()
        except (FileNotFoundError, ProcessLookupError):
            continue
        require(len(fields) > 19 and fields[2].isdigit() and fields[3].isdigit(), "PROCESS_UNKNOWN")
        require(bootstrap["pid"] not in (int(fields[2]), int(fields[3])), "OWNER_LIVE")
    require(
        identity(os.stat(".runner.lock", dir_fd=lock_parent, follow_symlinks=False))
        == identity(os.fstat(lock)),
        "LOCK_CHANGED",
    )
    require(
        tuple(identity(os.stat("data", dir_fd=lock_root, follow_symlinks=False))[:5])
        == tuple(identity(os.fstat(data_parent))[:5]),
        "DATA_METADATA",
    )
    require(
        tuple(identity(os.stat("test-runs", dir_fd=data_parent, follow_symlinks=False))[:5])
        == tuple(identity(os.fstat(lock_parent))[:5]),
        "LOCK_CHANGED",
    )
    lock_before = os.fstat(lock)
    require(
        stat.S_ISREG(lock_before.st_mode)
        and (lock_before.st_uid, lock_before.st_gid, lock_before.st_nlink) == (0, 0, 1)
        and stat.S_IMODE(lock_before.st_mode) == 0o600,
        "LOCK",
    )
    lock_raw = os.pread(lock, 4097, 0)
    lock_body = json.loads(lock_raw, object_pairs_hook=pairs)
    require(lock_body == owner and identity(os.fstat(lock)) == identity(lock_before), "LOCK")
    marker_raw, marker_meta = read(base, "uncertainty.json", 4096, 0o444)
    require(
        object_record(marker_raw) == {"format": "linux-gate.role-uncertainty.v1", "run": RUN},
        "MARKER",
    )
    created = cli.prove_removed(base)
    for path in (
        *g.ROUTER_PROTECTED,
        "/usr/local/lib/trader-vps",
        "/opt/wheels",
        "/opt/bootstrap",
        "/opt/sbox-bootstrap",
        "/run/sbox-local",
        "/run/trader-image-control",
        "/run/trader-sbox-channel",
        "/data/sb",
        "/data/si",
        "/data/si-out",
    ):
        active()
        absent(path)
    for name in ("result.json", "namespace-census.json"):
        try:
            os.stat(name, dir_fd=base, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            refuse("RUN_COMPLETED")
    binding_raw, _ = read(base, "binding.json", 4194304)
    require(hashlib.sha256(binding_raw).hexdigest() == BINDING_SHA, "BINDING")
    binding = object_record(binding_raw)
    require(
        set(binding)
        == {"format", "source", "payload", "pack_sha256", "payload_sha256", "role_manifest_sha256"}
        and binding["format"] == "linux-gate.role-bootstrap-binding.v1"
        and binding["pack_sha256"] == PACK_SHA
        and binding["payload_sha256"] == PAYLOAD_SHA
        and binding["role_manifest_sha256"] == MANIFEST_SHA,
        "BINDING",
    )
    for name, pin, limit in (
        ("snapshot.tar.gz", PACK_SHA, 268435456),
        ("payload.tar.gz", PAYLOAD_SHA, 134217728),
        ("role-payload.json", MANIFEST_SHA, 2097152),
    ):
        raw, _ = read(base, name, limit)
        require(hashlib.sha256(raw).hexdigest() == pin, "BINDING")
    expected = {
        name: ("file", None, None)
        for name in (
            "staging.json",
            "binding.json",
            "role-payload.json",
            "snapshot.tar.gz",
            "payload.tar.gz",
            "bootstrap-owner.json",
            "owner.json",
            "uncertainty.json",
            "cli-native-intent.json",
            "cli-native-created.json",
        )
    }
    for prefix, rows, mode in (
        ("source", binding["source"], 0o644),
        ("payload", binding["payload"], 0o444),
    ):
        require(type(rows) is dict and 0 < len(rows) <= 10000, "BINDING")
        expected[prefix] = ("directory", None, None)
        for name, row in rows.items():
            require(
                type(name) is str
                and name.isascii()
                and "\\" not in name
                and all(part not in ("", ".", "..") for part in name.split("/"))
                and type(row) is dict
                and set(row) == {"size", "sha256"},
                "BINDING",
            )
            parts = (prefix + "/" + name).split("/")
            for i in range(1, len(parts)):
                expected["/".join(parts[:i])] = ("directory", None, None)
            expected["/".join(parts)] = (mode, row["size"], row["sha256"])
    entries = g._root_role_capture_namespace(base)
    require(set(entries) == set(expected), "NAMESPACE_FOREIGN")
    for name, entry in entries.items():
        active()
        meta = entry["stat"]
        kind, size, pin = expected[name]
        require(
            entry["link"] is None and meta[0] == DEV and meta[3:5] == (0, 0), "NAMESPACE_FOREIGN"
        )
        if kind == "directory":
            require(stat.S_ISDIR(meta[2]) and stat.S_IMODE(meta[2]) == 0o700, "LAYOUT")
        elif kind == "file":
            require(stat.S_ISREG(meta[2]) and meta[5] == 1 and not meta[2] & 0o022, "LAYOUT")
        else:
            require(
                stat.S_ISREG(meta[2])
                and stat.S_IMODE(meta[2]) == kind
                and meta[5] == 1
                and meta[6] == size,
                "LAYOUT",
            )

    def verify_files(directory, prefix=""):
        for name in sorted(os.listdir(directory)):
            active()
            relative = prefix + name
            kind, size, pin = expected[relative]
            if kind == "directory":
                child = os.open(name, flags, dir_fd=directory)
                owned.append(child)
                try:
                    require(
                        identity(os.fstat(child)) == entries[relative]["stat"], "CENSUS_CHANGED"
                    )
                    verify_files(child, relative + "/")
                finally:
                    close(child)
            elif kind != "file":
                raw, _ = read(directory, name, max(size, 1), empty=True)
                require(hashlib.sha256(raw).hexdigest() == pin, "BINDING")

    verify_files(base)
    scope.verify()
    require(g._root_role_capture_namespace(base) == entries, "CENSUS_CHANGED")
    lock_custody()
    return {
        "credentials": {
            "uid": list(os.getresuid()),
            "gid": list(os.getresgid()),
            "groups": sorted(set(os.getgroups())),
        },
        "boot_id": boot,
        "namespaces": namespaces,
        "bootstrap": {"value": bootstrap, "stat": bootstrap_meta},
        "owner": {"value": owner, "stat": owner_meta},
        "lock": {
            "data_parent_stat": list(identity(data_meta)),
            "runs_parent_stat": list(identity(runs_meta)),
            "value": lock_body,
            "stat": list(identity(lock_before)),
            "sha256": hashlib.sha256(lock_raw).hexdigest(),
        },
        "marker": {"stat": marker_meta, "sha256": hashlib.sha256(marker_raw).hexdigest()},
        "created": created,
        "owner_dead": True,
        "temp_absent": True,
        "entries": entries,
        "prefixes_absent": True,
    }


try:
    require(
        phase in ("census", "retire")
        and re.fullmatch("[0-9a-f]{64}", program_sha)
        and re.fullmatch("[0-9a-f]{40}", head)
        and (acked == "-" if phase == "census" else re.fullmatch("[0-9a-f]{64}", acked)),
        "ARGUMENTS",
    )
    require(
        os.getresuid() == os.getresgid() == (0, 0, 0)
        and os.uname().nodename == "trader-test2"
        and os.uname().machine == "aarch64"
        and sys.version_info[:3] == (3, 14, 8),
        "TARGET",
    )
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    owned.append(timer)
    os.timerfd_settime_ns(timer, initial=2000000000, interval=0)
    base = walk(BASE)
    meta = os.fstat(base)
    require((meta.st_dev, meta.st_ino) == (DEV, INO), "CREATION")
    g = load("_incident_original_gate", "linux_gate.py", 420467, GATE_SHA)
    cli = load("_incident_original_cli", "linux_cli_install_control.py", 34496, CLI_SHA)
    scope = g._RootRoleScope(RUN)
    require(scope.directory is not None, "CREATION")
    lock_root = os.open("/", flags)
    owned.append(lock_root)
    data_parent = os.open("data", flags, dir_fd=lock_root)
    owned.append(data_parent)
    data_meta = os.fstat(data_parent)
    require(
        stat.S_ISDIR(data_meta.st_mode)
        and (data_meta.st_uid, data_meta.st_gid) == (1000, 1000)
        and not data_meta.st_mode & 0o022,
        "DATA_METADATA",
    )
    require(
        identity(os.stat("data", dir_fd=lock_root, follow_symlinks=False)) == identity(data_meta),
        "DATA_METADATA",
    )
    lock_parent = os.open("test-runs", flags, dir_fd=data_parent)
    owned.append(lock_parent)
    runs_meta = os.fstat(lock_parent)
    require(
        stat.S_ISDIR(runs_meta.st_mode)
        and (runs_meta.st_uid, runs_meta.st_gid) == (0, 0)
        and not runs_meta.st_mode & 0o022,
        "LOCK",
    )
    require(
        identity(os.stat("test-runs", dir_fd=data_parent, follow_symlinks=False))
        == identity(runs_meta),
        "LOCK",
    )
    lock = os.open(".runner.lock", os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=lock_parent)
    owned.append(lock)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        refuse("LOCKED")
    state = capture()
    census = {
        "format": "linux-gate.cli-incident-census.v1",
        "run": RUN,
        "target": "test2",
        "dev": DEV,
        "ino": INO,
        "program_sha256": program_sha,
        "source_head": head,
        "state": state,
    }
    encoded = canonical(census)
    require(len(encoded) <= 16777216, "SIZE")
    if phase == "census":
        print("CLI-INCIDENT-CENSUS " + encoded.decode("ascii"), flush=True)
    else:
        require(hashlib.sha256(encoded).hexdigest() == acked, "CENSUS_CHANGED")
        require(capture() == state, "CENSUS_CHANGED")
        entries = dict(state["entries"])
        marker = entries.pop("uncertainty.json")
        require(marker == {"stat": tuple(state["marker"]["stat"]), "link": None}, "MARKER")
        namespace = canonical(
            {
                "format": "linux-gate.role-namespace-census.v1",
                "run": RUN,
                "dev": DEV,
                "ino": INO,
                "entries": entries,
            }
        )
        scope.verify()
        lock_custody()
        active()
        fd = os.open(
            "namespace-census.json",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o444,
            dir_fd=scope.directory,
        )
        owned.append(fd)
        changed = True
        progress["namespace_census"] = "CREATED"
        left = memoryview(namespace)
        while left:
            active()
            count = os.write(fd, left)
            require(count > 0, "WRITE")
            left = left[count:]
        os.fchmod(fd, 0o444)
        os.fsync(fd)
        close(fd)
        os.fsync(scope.directory)
        fd = os.open(
            "uncertainty.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=scope.directory
        )
        owned.append(fd)
        marker_raw = canonical({"format": "linux-gate.role-uncertainty.v1", "run": RUN})
        g._root_role_remove_marker(scope.directory, fd, tuple(state["marker"]["stat"]), marker_raw)
        progress["marker"] = "REMOVED"
        close(fd)
        # Original cleanup runs with its own native two-second timer and bounded own session.
        cleanup = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-c",
                g._ROOT_ROLE_CLEAN,
                RUN,
                str(DEV),
                str(INO),
                hashlib.sha256(namespace).hexdigest(),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=5,
            start_new_session=True,
            pass_fds=(lock,),
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/"},
        )
        print(cleanup.stdout.decode("utf-8", "replace"), end="", flush=True)
        require(
            cleanup.returncode == 0
            and cleanup.stdout.splitlines().count(b"ROOT-ROLE-NAMESPACE-REMOVED") == 1,
            "CLEANUP",
        )
        try:
            os.lstat(BASE)
        except FileNotFoundError:
            pass
        else:
            refuse("CLEANUP")
        require(
            identity(os.fstat(lock)) == tuple(state["lock"]["stat"])
            and hashlib.sha256(os.pread(lock, 4097, 0)).hexdigest() == state["lock"]["sha256"],
            "LOCK_CHANGED",
        )
        require(
            identity(os.stat(".runner.lock", dir_fd=lock_parent, follow_symlinks=False))
            == identity(os.fstat(lock)),
            "LOCK_CHANGED",
        )
        lock_custody()
        progress["namespace_removed"] = True
        print(
            "CLI-INCIDENT-RETIRED "
            + canonical(
                {
                    "run": RUN,
                    "target": "test2",
                    "dev": DEV,
                    "ino": INO,
                    "census_sha256": acked,
                    "namespace_removed": True,
                    "native_case_accepted": False,
                    "phase_accepted": False,
                }
            ).decode("ascii"),
            flush=True,
        )
finally:
    subject_error = sys.exception()
    if changed:
        print("CLI-INCIDENT-PROGRESS " + canonical(progress).decode("ascii"), flush=True)
    failures = []
    if scope is not None:
        try:
            scope.close()
        except BaseException as error:
            failures.append(error)
    for fd in reversed(owned):
        try:
            os.close(fd)
        except OSError as error:
            failures.append(error)
    # A separate metadata record follows every actual scope/FD retirement
    # attempt. It never enters the canonical census, state or Root ACK digest.
    try:
        print("CLI-INCIDENT-READ-CLOCK " + canonical({
            "format": "linux-gate.cli-incident-native-read-clock.v1",
            "run": RUN, "target": "test2", "phase": phase,
            "clock_domain": "NATIVE_OS_CLOCK_REALTIME_NS", "reads": read_clock,
        }).decode("ascii"), flush=True)
    except BaseException:
        if subject_error is None and not failures:
            raise
        if subject_error is not None:
            subject_error.add_note("CLI_INCIDENT_READ_CLOCK_OUTPUT_UNCONFIRMED")
        else:
            failures[0].add_note("CLI_INCIDENT_READ_CLOCK_OUTPUT_UNCONFIRMED")
    if failures:
        raise RuntimeError("CLI_INCIDENT_FD_RETIREMENT_UNCONFIRMED") from failures[0]
"""


def command(phase: str, *, census_sha256: str | None, source_head: str) -> str:
    if (
        phase not in {"census", "retire"}
        or not _hex(source_head, 40)
        or (phase == "census") != (census_sha256 is None)
        or (census_sha256 is not None and not _hex(census_sha256, 64))
    ):
        raise ValueError("ARGUMENTS")
    packed = base64.b64encode(zlib.compress(_NATIVE.encode("utf-8"), 9)).decode("ascii")
    bootstrap = (
        "import base64,zlib;d=zlib.decompressobj();s=d.decompress(base64.b64decode("
        + repr(packed)
        + "),65537);assert len(s)<=65536 and d.eof and not d.unused_data;"
        + "exec(compile(s,'<closed-cli-incident-81dd>','exec'))"
    )
    return shlex.join(
        (
            "exec",
            "/usr/local/bin/python3.14",
            "-I",
            "-S",
            "-B",
            "-c",
            bootstrap,
            phase,
            census_sha256 or "-",
            hashlib.sha256(_NATIVE.encode("utf-8")).hexdigest(),
            source_head,
        )
    )


def _refuse(word: str) -> NoReturn:
    raise ValueError(word)


def main(phase: str, evidence: Path, ack_path: Path | None, gate: ModuleType) -> int:  # noqa: C901, PLR0912, PLR0915 -- One finite owned census/retire workflow.
    if (
        phase not in {"census", "retire"}
        or (phase == "census" and ack_path is not None)
        or (phase == "retire" and ack_path is None)
    ):
        return int(gate.EXIT_INFRA)
    read_clock_metadata: dict[str, object] | None = None
    read_clock_error: str | None = None
    started_utc: str | None = None
    ended_utc: str | None = None
    started_utc_ns: int | None = None
    ended_utc_ns: int | None = None
    try:
        if evidence.is_symlink() or evidence.is_junction():
            _refuse("EVIDENCE")
        if phase == "census":
            evidence.mkdir(parents=False, exist_ok=False)
        elif (
            not evidence.is_dir()
            or ack_path is None
            or ack_path.is_symlink()
            or ack_path.is_junction()
        ):
            _refuse("EVIDENCE")
        if (evidence / (phase + "-report.json")).exists() or (evidence / (phase + ".log")).exists():
            _refuse("EVIDENCE")
        head = gate._role_git_bytes("rev-parse", "HEAD").decode("ascii").strip()  # noqa: SLF001 -- Original official source metadata API.
        program = hashlib.sha256(_NATIVE.encode("utf-8")).hexdigest()
        census_sha = None
        if phase == "retire":
            raw = _read_record(evidence / "census.json", LIMIT)
            parse_census(raw, program_sha256=program, source_head=head)
            census_sha = hashlib.sha256(raw).hexdigest()
            if ack_path is None:
                _refuse("ROOT_ACK")
            parse_ack(
                _read_record(ack_path, 4096),
                census_sha256=census_sha,
                program_sha256=program,
                source_head=head,
            )
        link = gate.RouterLink.default(TARGET)
        gate.RouterTarget(host=link.target.host, port=link.target.port, name=TARGET)
        if link.target.name != TARGET:
            _refuse("TARGET")
        gate.check_target(link, evidence)
        remote = command(phase, census_sha256=census_sha, source_head=head)
        if (
            len(
                gate.subprocess.list2cmdline(
                    gate.ssh_argv(link.target, link.ssh, gate.remote_command(remote))
                )
            )
            >= TRANSPORT_LIMIT
        ):
            _refuse("TRANSPORT_SIZE")
        code, output = link.remote(
            remote, cwd=evidence, timeout_s=20, log=evidence / (phase + ".log")
        )
        try:
            read_clock_metadata = parse_read_clock(output, phase, complete=code == 0)
        except ValueError:
            if code == 0:
                raise
            # Preserve the actual remote refusal; unavailable/malformed metadata
            # is recorded separately and never replaces that primary result.
            read_clock_error = "READ_CLOCK_UNAVAILABLE_OR_INVALID"
        if read_clock_metadata is not None:
            reads = cast("list[dict[str, object]]", read_clock_metadata["reads"])
            if reads:
                started_utc = cast("str | None", reads[0]["read_started_utc"])
                ended_utc = cast("str | None", reads[-1]["read_ended_utc"])
                started_utc_ns = cast("int", reads[0]["read_started_utc_ns"])
                ended_utc_ns = cast("int", reads[-1]["read_ended_utc_ns"])
        if code != 0:
            _refuse("REMOTE_REFUSED")
        result: dict[str, object]
        if phase == "census":
            lines = [
                line.removeprefix("CLI-INCIDENT-CENSUS ")
                for line in output.splitlines()
                if line.startswith("CLI-INCIDENT-CENSUS ")
            ]
            if len(lines) != 1:
                _refuse("OUTPUT")
            raw = lines[0].encode("ascii")
            parse_census(raw, program_sha256=program, source_head=head)
            with (evidence / "census.json").open("xb") as stream:
                stream.write(raw)
            result = {
                "verdict": "CENSUS_RECORDED",
                "census_sha256": hashlib.sha256(raw).hexdigest(),
            }
        else:
            lines = [
                line.removeprefix("CLI-INCIDENT-RETIRED ")
                for line in output.splitlines()
                if line.startswith("CLI-INCIDENT-RETIRED ")
            ]
            expected = {
                "run": RUN,
                "target": TARGET,
                "dev": DEV,
                "ino": INO,
                "census_sha256": census_sha,
                "namespace_removed": True,
                "native_case_accepted": False,
                "phase_accepted": False,
            }
            if len(lines) != 1 or lines[0].encode("ascii") != canonical(expected):
                _refuse("OUTPUT")
            result = {"verdict": "RETIRED", **expected}
        gate._write_json(  # noqa: SLF001 -- Original official JSON writer.
            evidence / (phase + "-report.json"),
            {
                **result,
                "source_head": head,
                "program_sha256": program,
                "native_case_accepted": False,
                "phase_accepted": False,
                "read_started_utc": started_utc,
                "read_ended_utc": ended_utc,
                "read_started_utc_ns": started_utc_ns,
                "read_ended_utc_ns": ended_utc_ns,
                "native_read_clock": read_clock_metadata,
                "native_read_clock_error": read_clock_error,
                "clock_scope": READ_CLOCK_SCOPE,
            },
        )
        return int(gate.EXIT_GREEN)
    except (OSError, ValueError, gate.InfraError, gate.UsageError) as error:
        if (
            evidence.is_dir()
            and not evidence.is_symlink()
            and not evidence.is_junction()
            and not (evidence / (phase + "-report.json")).exists()
        ):
            report = {
                "verdict": "RETAINED",
                "error": str(error),
                "read_started_utc": started_utc,
                "read_ended_utc": ended_utc,
                "read_started_utc_ns": started_utc_ns,
                "read_ended_utc_ns": ended_utc_ns,
                "native_read_clock": read_clock_metadata,
                "native_read_clock_error": read_clock_error,
                "clock_scope": READ_CLOCK_SCOPE,
                "native_case_accepted": False,
                "phase_accepted": False,
            }
            with (evidence / (phase + "-report.json")).open("xb") as stream:
                stream.write(canonical(report))
        print("CLI-INCIDENT-RETAINED " + type(error).__name__ + ": " + str(error))
        return int(gate.EXIT_INFRA)
