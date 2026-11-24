# ruff: noqa: INP001
# Existing standalone/namespace tree; no new package initializer in this four-file lease.
"""TEST-ONLY P0: actual cross-container uid maps and Unix peer credentials.

Standalone stdlib image tool, not a product package/Clock. Two isolated RouterOS
containers share only the P0 mount. Start the client after the real P0-LISTEN
server event. Missing/late setup refuses; there is no sleep/retry readiness loop.
"""

from __future__ import annotations

import array
import hashlib
import json
import os
import re
import socket
import stat
import struct
import sys
import time
from pathlib import Path
from typing import Final, Never, cast

VERSION: Final = 1
RUN_ID: Final = "1093ee8bcde7e7589b734d2ae05bd37a"
MAX_FRAME: Final = 16_384
MAX_MAP: Final = 2048
MAP_COLUMNS: Final = 3
MAX_TEXT: Final = 128
PROCESS_IDS: Final = 4
MAX_UID: Final = (1 << 32) - 1
DEADLINE_S: Final = 60
NS_PER_S: Final = 1_000_000_000
CLIENT_UID: Final = 1000
READ_ONLY_MODE: Final = 0o444
ROOT_MODE: Final = 0o755
_FACTS: Final = frozenset(
    {
        "pid",
        "uid",
        "gid",
        "groups",
        "uid_map",
        "gid_map",
        "boot_id",
        "pid_ns",
        "hostname",
        "source_sha256",
    }
)
_SHA: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)
_PID_NS: Final = re.compile(r"pid:\[[1-9][0-9]*\]", re.ASCII)
_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.ASCII)
_SERVER: Final = frozenset(
    {"v", "run_id", "server", "client", "native_peer", "pid_observation", "identity_pass"}
)
_CLIENT: Final = frozenset({"v", "run_id", "facts", "server_peer", "server_sha256"})
_COMPLETE: Final = frozenset(
    {
        "v",
        "run_id",
        "server_sha256",
        "client_sha256",
        "client_file_uid",
        "client_file_gid",
        "identity_pass",
    }
)


class ProbeError(ValueError):
    """Malformed/incomplete/foreign evidence; never a P0 pass."""


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def _pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in rows:
        if key in result:
            raise ProbeError("DUPLICATE_FIELD")
        result[key] = value
    return result


def _constant(_value: str) -> Never:
    raise ProbeError("NONFINITE_JSON")


def decode(raw: bytes) -> dict[str, object]:
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_FRAME:
        raise ProbeError("FRAME_SIZE")
    try:
        value: object = json.loads(
            raw.decode("ascii"), object_pairs_hook=_pairs, parse_constant=_constant
        )
        if type(value) is not dict or canonical(value) != raw:
            raise ProbeError("NONCANONICAL_FRAME")
    except (ValueError, UnicodeError, RecursionError):
        raise ProbeError("INVALID_FRAME") from None
    return cast("dict[str, object]", value)


def _integer(value: object) -> int:
    if type(value) is not int or not 0 <= value < MAX_UID:
        raise ProbeError("NATIVE_INTEGER")
    return value


def _text(value: object) -> str:
    if type(value) is not str or not 0 < len(value) <= MAX_TEXT or not value.isascii():
        raise ProbeError("FACT_TEXT")
    return value


def mapping(value: object) -> tuple[tuple[int, int, int], ...]:
    if type(value) is not str or not 0 < len(value) <= MAX_MAP:
        raise ProbeError("UID_MAP")
    rows: list[tuple[int, int, int]] = []
    for line in value.splitlines():
        pieces = line.split()
        if len(pieces) != MAP_COLUMNS or not all(p.isascii() and p.isdecimal() for p in pieces):
            raise ProbeError("UID_MAP")
        inside, outside, count = (int(p) for p in pieces)
        if count <= 0 or inside + count > MAX_UID or outside + count > MAX_UID:
            raise ProbeError("UID_MAP")
        if any(
            (inside < a + n and a < inside + count) or (outside < b + n and b < outside + count)
            for a, b, n in rows
        ):
            raise ProbeError("UID_MAP_OVERLAP")
        rows.append((inside, outside, count))
    if not rows:
        raise ProbeError("UID_MAP")
    return tuple(sorted(rows))


def check_facts(value: object) -> dict[str, object]:
    if type(value) is not dict or set(value) != _FACTS:
        raise ProbeError("FACT_FIELDS")
    result = cast("dict[str, object]", value)
    for name in ("pid", "uid", "gid"):
        _integer(result[name])
    if result["pid"] == 0:
        raise ProbeError("FACT_PID")
    groups = result["groups"]
    if type(groups) is not list or len(groups) > MAX_FRAME:
        raise ProbeError("FACT_GROUPS")
    checked = [_integer(g) for g in groups]
    if len(checked) != len(set(checked)):
        raise ProbeError("FACT_GROUPS")
    for name in ("boot_id", "pid_ns", "hostname", "source_sha256"):
        _text(result[name])
    if _SHA.fullmatch(_text(result["source_sha256"])) is None:
        raise ProbeError("SOURCE_HASH")
    if _BOOT.fullmatch(_text(result["boot_id"])) is None:
        raise ProbeError("BOOT_ID")
    if _PID_NS.fullmatch(_text(result["pid_ns"])) is None:
        raise ProbeError("PID_NAMESPACE")
    mapping(result["uid_map"])
    mapping(result["gid_map"])
    return result


def _stamp(info: os.stat_result) -> tuple[int, ...]:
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


def _parent_identity(info: os.stat_result) -> tuple[int, ...]:
    if not stat.S_ISDIR(info.st_mode):
        raise ProbeError("RECEIPT_PATH")
    # Other directory entries may change. These fields bind the actual directory
    # and its custody; every named edge is separately checked against its held FD.
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid)


def _verify_receipt_parents(
    descriptors: list[int], names: tuple[str, ...], identities: list[tuple[int, ...]]
) -> None:
    if _parent_identity(Path("/").stat(follow_symlinks=False)) != identities[0]:
        raise ProbeError("RECEIPT_PATH")
    for index, descriptor in enumerate(descriptors):
        if _parent_identity(os.fstat(descriptor)) != identities[index]:
            raise ProbeError("RECEIPT_PATH")
        if (
            index
            and _parent_identity(
                os.stat(
                    names[index - 1],
                    dir_fd=descriptors[index - 1],
                    follow_symlinks=False,
                )
            )
            != identities[index]
        ):
            raise ProbeError("RECEIPT_PATH")


def _close_receipt_fds(descriptors: list[int]) -> None:
    error: OSError | None = None
    for descriptor in reversed(descriptors):
        try:
            os.close(descriptor)
        except OSError as refused:
            if error is None:
                error = refused
    if error is not None:
        raise error


def _opened_receipt_parent(descriptor: int, expected: tuple[int, ...]) -> tuple[int, ...]:
    actual = _parent_identity(os.fstat(descriptor))
    if actual != expected:
        raise ProbeError("RECEIPT_PATH")
    return actual


def _receipt_parents(path: Path) -> tuple[list[int], tuple[str, ...], list[tuple[int, ...]]]:
    if path.anchor != "/" or path.name in {"", ".", ".."} or ".." in path.parts:
        raise ProbeError("RECEIPT_PATH")
    names = path.parts[1:-1]
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    descriptors = [os.open("/", flags)]
    try:
        identities = [_parent_identity(os.fstat(descriptors[0]))]
        for name in names:
            previous = descriptors[-1]
            expected = _parent_identity(os.stat(name, dir_fd=previous, follow_symlinks=False))
            opened = os.open(name, flags, dir_fd=previous)
            descriptors.append(opened)
            identities.append(_opened_receipt_parent(opened, expected))
        _verify_receipt_parents(descriptors, names, identities)
    except BaseException:
        _close_receipt_fds(descriptors)
        raise
    else:
        return descriptors, names, identities


def read_receipt(
    path: Path, *, owner: tuple[int, int] | None = None
) -> tuple[bytes, os.stat_result]:
    parents, names, identities = _receipt_parents(path)
    fd: int | None = None
    try:
        parent = parents[-1]
        fd = os.open(
            path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=parent
        )
        _verify_receipt_parents(parents, names, identities)
        before = os.fstat(fd)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or stat.S_IMODE(before.st_mode) != READ_ONLY_MODE
            or not 0 < before.st_size <= MAX_FRAME
            or (owner is not None and (before.st_uid, before.st_gid) != owner)
        ):
            raise ProbeError("RECEIPT_FILE")
        named = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        if _stamp(before) != _stamp(named):
            raise ProbeError("RECEIPT_CHANGED")
        raw = os.read(fd, MAX_FRAME + 1)
        after = os.fstat(fd)
        if (
            _stamp(before) != _stamp(after)
            or _stamp(os.stat(path.name, dir_fd=parent, follow_symlinks=False)) != _stamp(after)
            or len(raw) != before.st_size
        ):
            raise ProbeError("RECEIPT_CHANGED")
        _verify_receipt_parents(parents, names, identities)
        decode(raw)
        return raw, after
    finally:
        _close_receipt_fds(parents if fd is None else [*parents, fd])


def write_receipt(path: Path, value: object) -> bytes:
    raw = canonical(value)
    if not 0 < len(raw) <= MAX_FRAME:
        raise ProbeError("FRAME_SIZE")
    fd = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, READ_ONLY_MODE
    )
    try:
        os.fchmod(fd, READ_ONLY_MODE)
        offset = 0
        while offset < len(raw):
            written = os.write(fd, raw[offset:])
            if written <= 0:
                raise ProbeError("RECEIPT_WRITE")
            offset += written
        os.fsync(fd)
        if _stamp(os.fstat(fd)) != _stamp(path.lstat()):
            raise ProbeError("RECEIPT_CHANGED")
    finally:
        os.close(fd)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    observed, _ = read_receipt(path, owner=(os.geteuid(), os.getegid()))
    if observed != raw:
        raise ProbeError("RECEIPT_CHANGED")
    return raw


def _source_hash() -> str:
    path = Path(__file__)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or (before.st_uid, before.st_gid) != (0, 0)
            or stat.S_IMODE(before.st_mode) != READ_ONLY_MODE
            or not 0 < before.st_size <= 1 << 20
        ):
            raise ProbeError("SOURCE_CUSTODY")
        raw = os.read(fd, before.st_size + 1)
        after = os.fstat(fd)
        if (
            len(raw) != before.st_size
            or _stamp(before) != _stamp(after)
            or _stamp(path.lstat()) != _stamp(after)
        ):
            raise ProbeError("SOURCE_CHANGED")
        return hashlib.sha256(raw).hexdigest()
    finally:
        os.close(fd)


def native_facts() -> dict[str, object]:
    return check_facts(
        {
            "pid": os.getpid(),
            "uid": os.geteuid(),
            "gid": os.getegid(),
            "groups": os.getgroups(),
            "uid_map": Path("/proc/self/uid_map").read_text(encoding="utf-8"),
            "gid_map": Path("/proc/self/gid_map").read_text(encoding="utf-8"),
            "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip(),
            "pid_ns": str(Path("/proc/self/ns/pid").readlink()),
            "hostname": socket.gethostname(),
            "source_sha256": _source_hash(),
        }
    )


def _check_peer(value: object) -> dict[str, int]:
    if type(value) is not dict or set(value) != {"pid", "uid", "gid"}:
        raise ProbeError("PEER_FIELDS")
    return {name: _integer(value[name]) for name in ("pid", "uid", "gid")}


def peer(connection: socket.socket) -> dict[str, int]:
    pid, uid, gid = struct.unpack(
        "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    )
    return _check_peer({"pid": pid, "uid": uid, "gid": gid})


def _clock_ns() -> int:
    # Standalone test image boundary; no product package/default clock is imported.
    return time.monotonic_ns()  # noqa: TID251 - fixed native test-tool deadline only


def _deadline() -> int:
    return _clock_ns() + DEADLINE_S * NS_PER_S


def _remaining(deadline: int) -> float:
    left = deadline - _clock_ns()
    if left <= 0:
        raise ProbeError("DEADLINE_EXPIRED")
    return left / NS_PER_S


def _chunk(connection: socket.socket, size: int, deadline: int) -> bytes:
    connection.settimeout(_remaining(deadline))
    chunk, ancillary, flags, _ = connection.recvmsg(
        size, socket.CMSG_SPACE(struct.calcsize("i")), socket.MSG_CMSG_CLOEXEC
    )
    for level, kind, data in ancillary:
        if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
            received = array.array("i")
            received.frombytes(data[: len(data) - len(data) % received.itemsize])
            for owned in received:
                os.close(owned)
    if ancillary or flags & ~int(socket.MSG_CMSG_CLOEXEC):
        raise ProbeError("UNEXPECTED_CONTROL")
    return chunk


def _read_exact(connection: socket.socket, size: int, deadline: int) -> bytes:
    result = bytearray()
    while len(result) < size:
        chunk = _chunk(connection, size - len(result), deadline)
        if not chunk:
            raise ProbeError("EARLY_EOF")
        result.extend(chunk)
    return bytes(result)


def receive(connection: socket.socket, *, deadline: int | None = None) -> dict[str, object]:
    end = _deadline() if deadline is None else deadline
    size = struct.unpack("!I", _read_exact(connection, 4, end))[0]
    if not 0 < size <= MAX_FRAME:
        raise ProbeError("FRAME_SIZE")
    return decode(_read_exact(connection, size, end))


def send(connection: socket.socket, value: object, *, deadline: int | None = None) -> None:
    raw = canonical(value)
    if not 0 < len(raw) <= MAX_FRAME:
        raise ProbeError("FRAME_SIZE")
    connection.settimeout(_remaining(_deadline() if deadline is None else deadline))
    connection.sendall(struct.pack("!I", len(raw)) + raw)


def pid_observation(native_peer: dict[str, int]) -> dict[str, object]:
    native = _check_peer(native_peer)
    pid = native["pid"]
    if pid == 0:
        return {"visible": False, "peer_pid": pid}
    try:
        data = Path(f"/proc/{pid}/status").read_text(encoding="utf-8")
        rows = {
            line.split(":", 1)[0]: line.split(":", 1)[1].strip()
            for line in data.splitlines()
            if ":" in line
        }
        uids = [int(x) for x in rows["Uid"].split()]
        gids = [int(x) for x in rows["Gid"].split()]
        return {
            "visible": uids == [native["uid"]] * 4 and gids == [native["gid"]] * 4,
            "peer_pid": pid,
            "uids": uids,
            "gids": gids,
        }
    except (OSError, KeyError, ValueError):
        return {"visible": False, "peer_pid": pid}


def identity_pass(server: object, client: object, native_peer: object) -> bool:
    a, b, native = check_facts(server), check_facts(client), _check_peer(native_peer)
    return (
        a["uid"] == a["gid"] == 0
        and b["uid"] == b["gid"] == CLIENT_UID
        and native["uid"] == native["gid"] == CLIENT_UID
        and mapping(a["uid_map"]) == mapping(b["uid_map"])
        and mapping(a["gid_map"]) == mapping(b["gid_map"])
        and a["boot_id"] == b["boot_id"]
        and a["source_sha256"] == b["source_sha256"]
    )


def _envelope(value: dict[str, object], fields: frozenset[str]) -> None:
    if set(value) != fields or type(value.get("v")) is not int or value.get("v") != VERSION:
        raise ProbeError("RECEIPT_FIELDS")
    if value["run_id"] != RUN_ID:
        raise ProbeError("RUN_ID")


def check_server(value: dict[str, object]) -> None:
    _envelope(value, _SERVER)
    a, b = check_facts(value["server"]), check_facts(value["client"])
    native = _check_peer(value["native_peer"])
    if type(value["identity_pass"]) is not bool or value["identity_pass"] != identity_pass(
        a, b, native
    ):
        raise ProbeError("IDENTITY_CONTRADICTION")
    visibility = value["pid_observation"]
    if type(visibility) is not dict or type(visibility.get("visible")) is not bool:
        raise ProbeError("PID_OBSERVATION")
    if set(visibility) not in ({"visible", "peer_pid"}, {"visible", "peer_pid", "uids", "gids"}):
        raise ProbeError("PID_OBSERVATION")
    if _integer(visibility.get("peer_pid")) != native["pid"]:
        raise ProbeError("PID_OBSERVATION")
    if "uids" not in visibility:
        if visibility["visible"]:
            raise ProbeError("PID_OBSERVATION")
    else:
        uids, gids = visibility["uids"], visibility["gids"]
        if (
            type(uids) is not list
            or type(gids) is not list
            or len(uids) != PROCESS_IDS
            or len(gids) != PROCESS_IDS
        ):
            raise ProbeError("PID_OBSERVATION")
        for item in (*uids, *gids):
            _integer(item)
        if visibility["visible"] != (uids == [native["uid"]] * 4 and gids == [native["gid"]] * 4):
            raise ProbeError("PID_OBSERVATION")


def check_client(value: dict[str, object], facts: dict[str, object], server_sha256: str) -> None:
    _envelope(value, _CLIENT)
    root = _check_peer(value["server_peer"])
    if (
        check_facts(value["facts"]) != facts
        or value["server_sha256"] != server_sha256
        or (root["uid"], root["gid"]) != (0, 0)
    ):
        raise ProbeError("CLIENT_CORRELATION")


def check_complete(value: dict[str, object], server_raw: bytes, client_raw: bytes) -> None:
    _envelope(value, _COMPLETE)
    if (
        value["server_sha256"] != hashlib.sha256(server_raw).hexdigest()
        or value["client_sha256"] != hashlib.sha256(client_raw).hexdigest()
        or type(value["client_file_uid"]) is not int
        or value["client_file_uid"] != CLIENT_UID
        or type(value["client_file_gid"]) is not int
        or value["client_file_gid"] != CLIENT_UID
        or type(value["identity_pass"]) is not bool
    ):
        raise ProbeError("COMPLETE_CORRELATION")


def own_root(root: Path, *, owner: tuple[int, int] = (0, 0)) -> None:
    """Tighten an existing real ``owner`` directory to 0755 before any run entry exists.

    RouterOS ``/file/add type=directory`` creates the shared mount source 0777 (hardware run
    aab47684, 2026-11-05: RUN_DIRECTORY before LISTEN). The root server never creates the
    root, never follows a symlink, never changes its owner and never accepts any other type;
    ``_run_directory`` keeps judging the exact 0755/1777 result afterwards.
    """
    try:
        if root.resolve(strict=True) != root:
            raise ProbeError("RUN_DIRECTORY")
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        raise ProbeError("RUN_DIRECTORY") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISDIR(info.st_mode) or (info.st_uid, info.st_gid) != owner:
            raise ProbeError("RUN_DIRECTORY")
        if stat.S_IMODE(info.st_mode) != ROOT_MODE:
            os.fchmod(fd, ROOT_MODE)
        after, named = os.fstat(fd), root.lstat()
        if stat.S_IMODE(after.st_mode) != ROOT_MODE or (after.st_dev, after.st_ino) != (
            named.st_dev,
            named.st_ino,
        ):
            raise ProbeError("RUN_DIRECTORY")
    finally:
        os.close(fd)


def _run_directory(root: Path) -> Path:
    directory = root / RUN_ID
    for path, mode in ((root, 0o755), (directory, 0o1777)):
        info = path.lstat()
        if (
            path.resolve(strict=True) != path
            or not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid) != (0, 0)
            or stat.S_IMODE(info.st_mode) != mode
        ):
            raise ProbeError("RUN_DIRECTORY")
    return directory


def serve(root: Path) -> dict[str, object]:
    if (os.geteuid(), os.getegid()) != (0, 0):
        raise ProbeError("SERVER_ROOT_REQUIRED")
    end = _deadline()
    own_root(root)
    directory = root / RUN_ID
    directory.mkdir(mode=0o1777)
    directory.chmod(0o1777)
    _run_directory(root)
    facts = native_facts()
    address = directory / "peer.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(address))
        address.chmod(0o666)
        listener.listen(1)
        sys.stdout.write(
            "P0-LISTEN "
            + canonical(
                {"v": VERSION, "run_id": RUN_ID, "source_sha256": facts["source_sha256"]}
            ).decode("ascii")
            + "\n"
        )
        sys.stdout.flush()
        listener.settimeout(_remaining(end))
        connection, _ = listener.accept()
        with connection:
            native = peer(connection)
            message = receive(connection, deadline=end)
            _envelope(message, frozenset({"v", "run_id", "facts"}))
            client = check_facts(message["facts"])
            result = {
                "v": VERSION,
                "run_id": RUN_ID,
                "server": facts,
                "client": client,
                "native_peer": native,
                "pid_observation": pid_observation(native),
                "identity_pass": identity_pass(facts, client, native),
            }
            check_server(result)
            raw = write_receipt(directory / "server.json", result)
            send(connection, result, deadline=end)
            if _read_exact(connection, 1, end) != b"K":
                raise ProbeError("CLIENT_ACK")
            _read_exact_eof(connection, end)
            client_raw, info = read_receipt(
                directory / "client.json", owner=(CLIENT_UID, CLIENT_UID)
            )
            check_client(decode(client_raw), client, hashlib.sha256(raw).hexdigest())
            _run_directory(root)
            complete = {
                "v": VERSION,
                "run_id": RUN_ID,
                "server_sha256": hashlib.sha256(raw).hexdigest(),
                "client_sha256": hashlib.sha256(client_raw).hexdigest(),
                "client_file_uid": info.st_uid,
                "client_file_gid": info.st_gid,
                "identity_pass": result["identity_pass"],
            }
            write_receipt(directory / "complete.json", complete)
            return complete


def _read_exact_eof(connection: socket.socket, deadline: int) -> None:
    if _chunk(connection, 1, deadline):
        raise ProbeError("TERMINAL_EOF")


def connect(root: Path) -> dict[str, object]:
    if (os.geteuid(), os.getegid()) != (CLIENT_UID, CLIENT_UID):
        raise ProbeError("CLIENT_UID_REQUIRED")
    end = _deadline()
    try:
        directory = _run_directory(root)
    except FileNotFoundError:
        raise ProbeError("SERVER_NOT_READY") from None
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(_remaining(end))
        try:
            connection.connect(str(directory / "peer.sock"))
        except (FileNotFoundError, ConnectionRefusedError):
            raise ProbeError("SERVER_NOT_READY") from None
        server_peer = peer(connection)
        if (server_peer["uid"], server_peer["gid"]) != (0, 0):
            raise ProbeError("SERVER_PEER")
        facts = native_facts()
        send(connection, {"v": VERSION, "run_id": RUN_ID, "facts": facts}, deadline=end)
        result = receive(connection, deadline=end)
        check_server(result)
        if result["client"] != facts:
            raise ProbeError("SERVER_CORRELATION")
        server_raw, _ = read_receipt(directory / "server.json", owner=(0, 0))
        if server_raw != canonical(result):
            raise ProbeError("SERVER_CORRELATION")
        receipt = {
            "v": VERSION,
            "run_id": RUN_ID,
            "facts": facts,
            "server_peer": server_peer,
            "server_sha256": hashlib.sha256(server_raw).hexdigest(),
        }
        _run_directory(root)
        write_receipt(directory / "client.json", receipt)
        connection.settimeout(_remaining(end))
        connection.sendall(b"K")
        connection.shutdown(socket.SHUT_WR)
        _read_exact_eof(connection, end)
        return receipt


def main(args: list[str] | None = None) -> int:
    words = sys.argv[1:] if args is None else args
    if words not in (["server"], ["client"]):
        raise ProbeError("EXPECTED_SERVER_OR_CLIENT")
    result = serve(Path("/run/p0")) if words == ["server"] else connect(Path("/run/p0"))
    sys.stdout.write("P0-RESULT " + canonical(result).decode("ascii") + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
