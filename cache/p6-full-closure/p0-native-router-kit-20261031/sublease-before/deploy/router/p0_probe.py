"""TEST-ONLY P0: actual cross-container uid maps and Unix peer credentials.

The two isolated RouterOS containers mount only nvme1/test/data/p0. Their
receipts are visible in trader-test at /data/p0 for the official probe runner.
No network socket, SSH, credential, production directory or trading authority.
"""

from __future__ import annotations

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
from typing import Final

VERSION: Final = 1
RUN_ID: Final = "aab47684f6504a208dbec37e8c95d52d"
MAX_FRAME: Final = 16_384
DEADLINE_S: Final = 60
CLIENT_UID: Final = 1000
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


class ProbeError(ValueError):
    """A malformed, incomplete or foreign test receipt; never a P0 pass."""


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


def decode(raw: bytes) -> dict[str, object]:
    if not 0 < len(raw) <= MAX_FRAME:
        raise ProbeError("FRAME_SIZE")
    value = json.loads(raw.decode("ascii"), object_pairs_hook=_pairs)
    if type(value) is not dict or canonical(value) != raw:
        raise ProbeError("NONCANONICAL_FRAME")
    return value


def mapping(value: object) -> tuple[tuple[int, int, int], ...]:
    if type(value) is not str or not 0 < len(value) <= 2048:
        raise ProbeError("UID_MAP")
    rows: list[tuple[int, int, int]] = []
    for line in value.splitlines():
        pieces = line.split()
        if len(pieces) != 3 or not all(p.isascii() and p.isdecimal() for p in pieces):
            raise ProbeError("UID_MAP")
        inside, outside, count = (int(p) for p in pieces)
        if count <= 0 or any(v >= 1 << 32 for v in (inside, outside, count)):
            raise ProbeError("UID_MAP")
        rows.append((inside, outside, count))
    if not rows:
        raise ProbeError("UID_MAP")
    return tuple(rows)


def check_facts(value: object) -> dict[str, object]:
    if type(value) is not dict or set(value) != _FACTS:
        raise ProbeError("FACT_FIELDS")
    for name in ("pid", "uid", "gid"):
        if type(value[name]) is not int or value[name] < 0:
            raise ProbeError("FACT_INTEGER")
    groups = value["groups"]
    if type(groups) is not list or any(type(g) is not int or g < 0 for g in groups):
        raise ProbeError("FACT_GROUPS")
    for name in ("boot_id", "pid_ns", "hostname", "source_sha256"):
        if type(value[name]) is not str or not 0 < len(value[name]) <= 128:
            raise ProbeError("FACT_TEXT")
    if _SHA.fullmatch(value["source_sha256"]) is None:
        raise ProbeError("SOURCE_HASH")
    mapping(value["uid_map"])
    mapping(value["gid_map"])
    return value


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
            "pid_ns": os.readlink("/proc/self/ns/pid"),
            "hostname": socket.gethostname(),
            "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        }
    )


def peer(connection: socket.socket) -> dict[str, int]:
    raw = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    pid, uid, gid = struct.unpack("3i", raw)
    return {"pid": pid, "uid": uid, "gid": gid}


def _read_exact(connection: socket.socket, size: int) -> bytes:
    result = bytearray()
    while len(result) < size:
        chunk = connection.recv(size - len(result))
        if not chunk:
            raise ProbeError("EARLY_EOF")
        result.extend(chunk)
    return bytes(result)


def receive(connection: socket.socket) -> dict[str, object]:
    size = struct.unpack("!I", _read_exact(connection, 4))[0]
    if not 0 < size <= MAX_FRAME:
        raise ProbeError("FRAME_SIZE")
    return decode(_read_exact(connection, size))


def send(connection: socket.socket, value: object) -> None:
    raw = canonical(value)
    if not 0 < len(raw) <= MAX_FRAME:
        raise ProbeError("FRAME_SIZE")
    connection.sendall(struct.pack("!I", len(raw)) + raw)


def write_receipt(path: Path, value: object) -> bytes:
    raw = canonical(value)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o444)
    try:
        os.fchmod(fd, 0o444)
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    return raw


def read_receipt(path: Path) -> tuple[bytes, os.stat_result]:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        before = os.fstat(fd)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or not 0 < before.st_size <= MAX_FRAME
        ):
            raise ProbeError("RECEIPT_FILE")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(MAX_FRAME + 1)
        after = os.fstat(fd)
        if (
            _stamp(before) != _stamp(after)
            or _stamp(path.lstat()) != _stamp(after)
            or len(raw) != before.st_size
        ):
            raise ProbeError("RECEIPT_CHANGED")
        decode(raw)
        return raw, after
    finally:
        os.close(fd)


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


def pid_observation(native_peer: dict[str, int]) -> dict[str, object]:
    pid = native_peer["pid"]
    if pid <= 0:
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
            "visible": uids == [native_peer["uid"]] * 4 and gids == [native_peer["gid"]] * 4,
            "peer_pid": pid,
            "uids": uids,
            "gids": gids,
        }
    except (OSError, KeyError, ValueError):
        return {"visible": False, "peer_pid": pid}


def identity_pass(server: object, client: object, native_peer: object) -> bool:
    a, b = check_facts(server), check_facts(client)
    if type(native_peer) is not dict or set(native_peer) != {"pid", "uid", "gid"}:
        raise ProbeError("PEER_FIELDS")
    if any(type(native_peer[n]) is not int or native_peer[n] < 0 for n in native_peer):
        raise ProbeError("PEER_INTEGER")
    return (
        a["uid"] == a["gid"] == 0
        and b["uid"] == b["gid"] == CLIENT_UID
        and native_peer["uid"] == native_peer["gid"] == CLIENT_UID
        and mapping(a["uid_map"]) == mapping(b["uid_map"])
        and mapping(a["gid_map"]) == mapping(b["gid_map"])
        and a["boot_id"] == b["boot_id"]
        and a["source_sha256"] == b["source_sha256"]
    )


def serve(root: Path) -> dict[str, object]:
    if (os.geteuid(), os.getegid()) != (0, 0):
        raise ProbeError("SERVER_ROOT_REQUIRED")
    directory = root / RUN_ID
    directory.mkdir(mode=0o1777)
    directory.chmod(0o1777)
    facts = native_facts()
    address = directory / "peer.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.settimeout(DEADLINE_S)
        listener.bind(str(address))
        address.chmod(0o666)
        listener.listen(1)
        connection, _ = listener.accept()
        with connection:
            connection.settimeout(DEADLINE_S)
            native = peer(connection)
            message = receive(connection)
            if (
                set(message) != {"v", "run_id", "facts"}
                or type(message["v"]) is not int
                or message["v"] != VERSION
                or message["run_id"] != RUN_ID
            ):
                raise ProbeError("CLIENT_ENVELOPE")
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
            raw = write_receipt(directory / "server.json", result)
            send(connection, result)
            if _read_exact(connection, 1) != b"K" or connection.recv(1) != b"":
                raise ProbeError("CLIENT_ACK")
            client_raw, client_info = read_receipt(directory / "client.json")
            complete = {
                "v": VERSION,
                "run_id": RUN_ID,
                "server_sha256": hashlib.sha256(raw).hexdigest(),
                "client_sha256": hashlib.sha256(client_raw).hexdigest(),
                "client_file_uid": client_info.st_uid,
                "client_file_gid": client_info.st_gid,
                "identity_pass": result["identity_pass"],
            }
            write_receipt(directory / "complete.json", complete)
            return complete


def connect(root: Path) -> dict[str, object]:
    if (os.geteuid(), os.getegid()) != (CLIENT_UID, CLIENT_UID):
        raise ProbeError("CLIENT_UID_REQUIRED")
    address = root / RUN_ID / "peer.sock"
    deadline = time.monotonic() + DEADLINE_S
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(DEADLINE_S)
        while True:
            try:
                connection.connect(str(address))
                break
            except (FileNotFoundError, ConnectionRefusedError):
                if time.monotonic() >= deadline:
                    raise ProbeError("SERVER_NOT_READY") from None
                time.sleep(0.05)
        facts = native_facts()
        server_peer = peer(connection)
        send(connection, {"v": VERSION, "run_id": RUN_ID, "facts": facts})
        result = receive(connection)
        if result.get("run_id") != RUN_ID or result.get("client") != facts:
            raise ProbeError("SERVER_CORRELATION")
        receipt = {
            "v": VERSION,
            "run_id": RUN_ID,
            "facts": facts,
            "server_peer": server_peer,
            "server_sha256": hashlib.sha256(canonical(result)).hexdigest(),
        }
        write_receipt(root / RUN_ID / "client.json", receipt)
        connection.sendall(b"K")
        connection.shutdown(socket.SHUT_WR)
        if connection.recv(1) != b"":
            raise ProbeError("SERVER_EOF")
        return receipt


def main(args: list[str] | None = None) -> int:
    words = sys.argv[1:] if args is None else args
    if words not in (["server"], ["client"]):
        raise ProbeError("EXPECTED_SERVER_OR_CLIENT")
    result = serve(Path("/run/p0")) if words == ["server"] else connect(Path("/run/p0"))
    print("P0-RESULT " + canonical(result).decode("ascii"), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
