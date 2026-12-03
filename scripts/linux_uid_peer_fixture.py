"""Finite native UID sender fixture for the governed Linux tests, never product code.

Only the bootstrap runs as root. The unchanged inner command runs with real,
 effective and saved uid/gid1000 and no supplementary groups. A root broker owns
one fixed socket in a fresh private scratch directory. It can spawn only fixed
public test UIDs, sending bounded bytes to abstract si5-peer-<hex> endpoints.
There is no command, executable, arbitrary filesystem target or environment API.
One additional test-only endpoint is /tmp/si5-peer-fs-<32hex>/root.sock, independently
checked under held native directory/socket FDs; only UID0/1000 may use this variant.

The inner command is one of two fixed forms (``validate_command``): a Docker leg of
scripts/linux_gate.py, or the inner run of one part of a router job in the TEST-ONLY
container trader-test (user decision of 2026-10-31: root there for this broker), whose
venv, run and part paths are fixed patterns. On the router the broker's scratch is the
test image's root-owned /scratch (scripts/router_test_image.py).
"""

from __future__ import annotations

import argparse
import base64
import binascii
import importlib.util
import json
import math
import os
import re
import select
import signal
import socket
import stat
import struct
import sys
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

CONTROL_DIR = Path("/scratch/si5-uid-fixture")
CONTROL_PATH = CONTROL_DIR / "control.sock"
# One closed E18 socket/DAC case; no caller-selected role, path or program.
E18_DIRECTORY = Path("/run/si5-e18-tool-fixture/endpoints")
E18_CASE = "e18-native-tool-peer"
E18_CORE_UID = 1001
_E18_CHILD_BOOTSTRAP = """import importlib.util, socket, sys
from pathlib import Path
root = Path('/run/si5-e18-tool-fixture/inputs')
sys.path[:0] = [str(root / 'code/src'), str(root / 'venv/lib/python3.14/site-packages')]
path = root / 'code/scripts/linux_si9_root_control.py'
spec = importlib.util.spec_from_file_location('_e18_core_endpoints', path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
module.e18_core_endpoints(socket.socket(fileno=int(sys.argv[1])), int(sys.argv[2]))
"""
# One closed original SboxLink case at the existing real sbweb UID, never a role grant.
FN16_CASE = "fn16-native-sbox-link"
FN16_COOKIE = "synthetic-fn16-device-cookie"
FN16_KEY_ID = "synthetic-candidate-bybit-key-id"
_FN16_ACTIONS = frozenset(
    {
        "generate",
        "submit",
        "check",
        "view",
        "approve",
        "activate",
        "activate_timeout",
        "cancel",
    }
)
_FN16_CHILD_BOOTSTRAP = """import importlib.util, socket, sys
from pathlib import Path
root = Path('/run/si5-e18-tool-fixture/inputs')
sys.path[:0] = [
    str(root / 'code/src'), str(root / 'code'),
    str(root / 'venv/lib/python3.14/site-packages'),
]
path = root / 'code/scripts/linux_uid_peer_fixture.py'
spec = importlib.util.spec_from_file_location('_fn16_original_uid_fixture', path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
token = sys.argv[2]
if len(token) != 32 or any(c not in '0123456789abcdef' for c in token):
    raise SystemExit('FN16_FIXED_ADDRESS_REFUSED')
module.fn16_sbox_link_child(socket.socket(fileno=int(sys.argv[1])), chr(0) + 'si5-peer-' + token)
"""
UIDS = frozenset(
    {
        0,
        1000,
        1001,
        1002,
        1003,
        1004,
        1005,
        1006,
        1007,
        1012,
        1120,
        1131,
        1139,
        1201,
        1206,
        1210,
        1214,
        1221,
        1226,
        65534,
    }
)
MAX_CHILDREN = 16
MAX_LATER_PARTS = 8
DELAY_PAIR_FIELDS = 2
MAX_DELAY_MS = 2000
MAX_TOTAL_DELAY_MS = 4000
MAX_DELAY_SECONDS = 2
TEST_UID = 1000
MIN_BROKER_SECONDS = 30
STDIO_MAX_FD = 2
MAX_CHILD_SECONDS = 30
# The longest gate budget (linux_gate PYTEST_TIMEOUT_S / ARM64_TIMEOUT_S, 6 h since 2026-11-07) plus
# the fixture grace, with the same 300 s margin the 3 h budget had (10800 + 300).
MAX_BROKER_SECONDS = 21900
MAX_SEND_BYTES = 2 * (65536 + 4)
MAX_CONTROL_BYTES = 196608
_CONTROL_TIMEOUT_S = 5
_TARGET = re.compile(r"\x00si5-peer-[0-9a-f]{32}")
_FILESYSTEM_TARGET = (
    re.compile(  # S108: fixed native-verified test root, never a caller-selected path.
        r"/tmp/(?P<parent>si5-peer-fs-[0-9a-f]{32})/root\.sock"  # noqa: S108
    )
)
FILESYSTEM_ROOT = Path("/tmp")  # noqa: S108 - Root ACK fixed 1777/0:0 directory, verified by FD.
_FILESYSTEM_UIDS = frozenset({0, TEST_UID})
_FILESYSTEM_PARENT_MODE = 0o700
_FILESYSTEM_SOCKET_MODE = 0o700
_FILESYSTEM_ROOT_MODE = 0o1777
_FILESYSTEM_KEEP_FDS = 4
_CREDENTIALS = struct.Struct("3i")
_DOCKER_HEAD = ("/opt/venv/bin/python", "-I", "/src/scripts/linux_gate.py", "inner")
# scripts/linux_gate.py router_child_argv: the cached venv of the run and the part's own tree.
_ROUTER_PYTHON = re.compile(r"/data/test-venv/(?P<venv>[0-9a-f]{64})/bin/python")
_ROUTER_SCRIPT = re.compile(
    r"/data/test-runs/(?P<run>[A-Za-z0-9][A-Za-z0-9._-]{0,63}-\d{8}T\d{6}Z)"
    r"/(?P<part>A|B|spot)/work/scripts/linux_gate\.py"
)
_ROUTER_FIXED = 4  # python, -I, script, inner
_ROUTER_LEG_OPTIONS = 5  # --router-run, --venv, --leg, pytest, --


class FixtureError(ValueError):
    """A constant test-fixture failure, never a production authority or outcome."""


class _StopBrokerError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class SenderPlan:
    uid: int
    address: str
    data: bytes
    later: tuple[tuple[int, bytes], ...]
    before_ms: int
    finish_write: bool


def _require(value: object) -> None:
    if not value:
        raise FixtureError("native UID fixture refused")


def _integer(value: object, maximum: int) -> int:
    _require(type(value) is int)
    number = cast("int", value)
    _require(0 <= number <= maximum)
    return number


def _bytes(value: object) -> bytes:
    _require(type(value) is str)
    text = cast("str", value)
    _require(len(text) <= MAX_CONTROL_BYTES)
    try:
        data = base64.b64decode(text, validate=True)
    except (ValueError, binascii.Error):
        raise FixtureError("native UID fixture refused") from None
    _require(len(data) <= MAX_SEND_BYTES)
    return data


def validate_plan(value: Mapping[str, object]) -> SenderPlan:
    """Closed DATA protocol; none of these fields establishes production identity."""
    _require(set(value) == {"uid", "address", "data", "later", "before_ms", "finish_write"})
    uid = _integer(value["uid"], 65534)
    address = value["address"]
    _require(uid in UIDS and type(address) is str)
    address = cast("str", address)
    _require(
        _TARGET.fullmatch(address) is not None
        or (_FILESYSTEM_TARGET.fullmatch(address) is not None and uid in _FILESYSTEM_UIDS)
    )
    before = _integer(value["before_ms"], MAX_DELAY_MS)
    finish = value["finish_write"]
    _require(type(finish) is bool)
    rows = value["later"]
    _require(isinstance(rows, list) and len(rows) <= MAX_LATER_PARTS)
    later: list[tuple[int, bytes]] = []
    for row in cast("list[object]", rows):
        _require(isinstance(row, list) and len(row) == DELAY_PAIR_FIELDS)
        pair = cast("list[object]", row)
        later.append((_integer(pair[0], MAX_DELAY_MS), _bytes(pair[1])))
    data = _bytes(value["data"])
    _require(before + sum(delay for delay, _ in later) <= MAX_TOTAL_DELAY_MS)
    _require(len(data) + sum(len(part) for _, part in later) <= MAX_SEND_BYTES)
    return SenderPlan(uid, address, data, tuple(later), before, cast("bool", finish))


@dataclass(frozen=True, slots=True)
class _FilesystemTarget:
    root: int
    parent: int
    endpoint: int
    parent_name: str
    requester_pid: int
    root_identity: tuple[int, ...]
    parent_identity: tuple[int, ...]
    endpoint_identity: tuple[int, ...]


def _filesystem_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _filesystem_root(fd: int) -> tuple[int, ...]:
    info = os.fstat(fd)
    _require(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == 0
        and info.st_gid == 0
        and stat.S_IMODE(info.st_mode) == _FILESYSTEM_ROOT_MODE
    )
    return _filesystem_identity(info)


def _filesystem_parent(fd: int) -> tuple[int, ...]:
    info = os.fstat(fd)
    _require(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == TEST_UID
        and info.st_gid == TEST_UID
        and stat.S_IMODE(info.st_mode) == _FILESYSTEM_PARENT_MODE
    )
    return _filesystem_identity(info)


def _filesystem_endpoint(fd: int) -> tuple[int, ...]:
    info = os.fstat(fd)
    _require(
        stat.S_ISSOCK(info.st_mode)
        and info.st_uid == TEST_UID
        and info.st_gid == TEST_UID
        and stat.S_IMODE(info.st_mode) == _FILESYSTEM_SOCKET_MODE
        and info.st_nlink == 1
    )
    return (*_filesystem_identity(info), info.st_nlink)


def _check_filesystem_target(target: _FilesystemTarget) -> None:
    _require(_filesystem_root(target.root) == target.root_identity)
    _require(_filesystem_parent(target.parent) == target.parent_identity)
    _require(_filesystem_endpoint(target.endpoint) == target.endpoint_identity)
    _require(_filesystem_identity(FILESYSTEM_ROOT.lstat()) == target.root_identity)
    _require(
        _filesystem_identity(os.stat(target.parent_name, dir_fd=target.root, follow_symlinks=False))
        == target.parent_identity
    )
    info = os.stat("root.sock", dir_fd=target.parent, follow_symlinks=False)
    _require((*_filesystem_identity(info), info.st_nlink) == target.endpoint_identity)


def _close_filesystem_target(target: _FilesystemTarget) -> None:
    failure: OSError | None = None
    for fd in (target.endpoint, target.parent, target.root):
        try:
            os.close(fd)
        except OSError as error:
            if failure is None:
                failure = error
    if failure is not None:
        raise failure


def _open_filesystem_target(address: str, requester_pid: int) -> _FilesystemTarget:
    """Only the actual Root broker creates this FD lease; wire callers supply no FDs."""
    match = _FILESYSTEM_TARGET.fullmatch(address)
    _require(
        os.geteuid() == 0 and match is not None and type(requester_pid) is int and requester_pid > 0
    )
    match = cast("re.Match[str]", match)
    opened: list[int] = []
    try:
        root = os.open(FILESYSTEM_ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        opened.append(root)
        root_identity = _filesystem_root(root)
        parent = os.open(
            match["parent"],
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=root,
        )
        opened.append(parent)
        parent_identity = _filesystem_parent(parent)
        endpoint = os.open("root.sock", os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
        opened.append(endpoint)
        target = _FilesystemTarget(
            root,
            parent,
            endpoint,
            match["parent"],
            requester_pid,
            root_identity,
            parent_identity,
            _filesystem_endpoint(endpoint),
        )
        _check_filesystem_target(target)
    except BaseException:
        for fd in reversed(opened):
            os.close(fd)
        raise
    else:
        return target


def _close_inherited_filesystem(control_fd: int, target: _FilesystemTarget) -> None:
    """Keep only three FDs freshly opened by this broker, never caller descriptors."""
    keep = {control_fd, target.root, target.parent, target.endpoint}
    _require(len(keep) == _FILESYSTEM_KEEP_FDS and min(keep) > STDIO_MAX_FD)
    for entry in Path("/proc/self/fd").iterdir():
        fd = int(entry.name)
        if fd > STDIO_MAX_FD and fd not in keep:
            with suppress(OSError):
                os.close(fd)


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        _require(key not in result)
        result[key] = value
    return result


def _exact(stream: socket.socket, count: int) -> bytes:
    data = bytearray()
    while len(data) < count:
        part = stream.recv(count - len(data))
        _require(bool(part))
        data.extend(part)
    return bytes(data)


def _receive(stream: socket.socket) -> dict[str, object]:
    size = int.from_bytes(_exact(stream, 4), "big")
    _require(0 < size <= MAX_CONTROL_BYTES)
    try:
        value: object = json.loads(_exact(stream, size), object_pairs_hook=_pairs)
    except (ValueError, UnicodeError, RecursionError):
        raise FixtureError("native UID fixture refused") from None
    _require(isinstance(value, dict))
    return cast("dict[str, object]", value)


def _send(stream: socket.socket, value: Mapping[str, object]) -> None:
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")
    _require(len(data) <= MAX_CONTROL_BYTES)
    stream.sendall(len(data).to_bytes(4, "big") + data)


def _credentials(stream: socket.socket) -> tuple[int, int, int]:
    return cast(
        "tuple[int, int, int]",
        _CREDENTIALS.unpack(
            stream.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _CREDENTIALS.size)
        ),
    )


def _milliseconds(seconds: float) -> int:
    _require(math.isfinite(seconds) and 0 <= seconds <= MAX_DELAY_SECONDS)
    return round(seconds * 1000)


class Sender:
    """A test-only control channel; the data socket still proves its kernel peer."""

    def __init__(self, stream: socket.socket) -> None:
        self.stream = stream
        self.pid: int | None = None

    def ready(self) -> int:
        value = _receive(self.stream)
        _require(set(value) == {"pid", "ready"} and value["ready"] is True)
        pid = _integer(value["pid"], 2**31 - 1)
        _require(pid > 0)
        self.pid = pid
        return pid

    def close(self) -> None:
        try:
            if self.pid is not None:
                self.stream.shutdown(socket.SHUT_WR)
                value = _receive(self.stream)
                _require(value == {"pid": self.pid, "exit": 0})
        finally:
            self.stream.close()


def start_sender(
    uid: int,
    address: str,
    data: bytes,
    later: Sequence[tuple[float, bytes]],
    before_first: float,
    *,
    finish_write: bool,
) -> Sender:
    """Only tests use this channel; no production module imports this fixture."""
    directory = CONTROL_DIR.lstat()
    info = CONTROL_PATH.lstat()
    _require(stat.S_ISDIR(directory.st_mode) and not CONTROL_DIR.is_symlink())
    _require(
        (directory.st_uid, directory.st_gid, stat.S_IMODE(directory.st_mode)) == (0, 1000, 0o710)
    )
    _require(stat.S_ISSOCK(info.st_mode) and not CONTROL_PATH.is_symlink() and info.st_nlink == 1)
    _require((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (TEST_UID, TEST_UID, 0o600))
    stream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    stream.settimeout(_CONTROL_TIMEOUT_S)
    try:
        stream.connect(str(CONTROL_PATH))
        pid, peer_uid, peer_gid = _credentials(stream)
        _require(pid > 0 and peer_uid == 0 and peer_gid == 0)
        plan: dict[str, object] = {
            "uid": uid,
            "address": address,
            "data": base64.b64encode(data).decode("ascii"),
            "later": [
                [_milliseconds(delay), base64.b64encode(part).decode("ascii")]
                for delay, part in later
            ],
            "before_ms": _milliseconds(before_first),
            "finish_write": finish_write,
        }
        validate_plan(plan)
        _send(stream, plan)
    except BaseException:
        stream.close()
        raise
    else:
        return Sender(stream)


def validate_fn16_plan(value: Mapping[str, object]) -> str:
    """Only the declared abstract native test endpoint; no caller code, cookie or UID."""
    _require(set(value) == {"case", "address"} and value["case"] == FN16_CASE)
    address = value["address"]
    _require(type(address) is str)
    address = cast("str", address)
    _require(_TARGET.fullmatch(address) is not None)
    return address


class Fn16SboxLink:
    """Owned control only; every action uses actual SboxLink and an actual UID1012 socket."""

    def __init__(self, stream: socket.socket) -> None:
        self.stream = stream
        self.pid: int | None = None

    def ready(self) -> int:
        value = _receive(self.stream)
        _require(set(value) == {"case", "pid", "ready"} and value["case"] == FN16_CASE)
        _require(value["ready"] is True)
        pid = _integer(value["pid"], 2**31 - 1)
        _require(pid > 0)
        self.pid = pid
        return pid

    def action(self, name: str) -> Mapping[str, object] | None:
        _require(name in _FN16_ACTIONS and self.pid is not None)
        _send(self.stream, {"action": name})
        value = _receive(self.stream)
        _require(set(value) == {"action", "answer"} and value["action"] == name)
        answer = value["answer"]
        _require(answer is None or isinstance(answer, dict))
        return cast("dict[str, object] | None", answer)

    def close(self) -> None:
        try:
            if self.pid is not None:
                _send(self.stream, {"action": "stop"})
                value = _receive(self.stream)
                _require(value == {"pid": self.pid, "exit": 0})
                self.pid = None
        finally:
            self.stream.close()


def start_fn16_sbox_link(address: str) -> Fn16SboxLink:
    """The existing Root broker, fixed caller UID1000 and fixed sbweb child case."""
    directory = CONTROL_DIR.lstat()
    endpoint = CONTROL_PATH.lstat()
    _require(stat.S_ISDIR(directory.st_mode) and not CONTROL_DIR.is_symlink())
    _require(
        (directory.st_uid, directory.st_gid, stat.S_IMODE(directory.st_mode)) == (0, 1000, 0o710)
    )
    _require(
        stat.S_ISSOCK(endpoint.st_mode) and not CONTROL_PATH.is_symlink() and endpoint.st_nlink == 1
    )
    _require(
        (endpoint.st_uid, endpoint.st_gid, stat.S_IMODE(endpoint.st_mode)) == (1000, 1000, 0o600)
    )
    plan = {"case": FN16_CASE, "address": address}
    validate_fn16_plan(plan)
    stream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    stream.settimeout(MAX_CHILD_SECONDS)
    try:
        stream.connect(str(CONTROL_PATH))
        pid, uid, gid = _credentials(stream)
        _require(pid > 0 and uid == gid == 0)
        _send(stream, plan)
    except BaseException:
        stream.close()
        raise
    return Fn16SboxLink(stream)


def fn16_sbox_link_child(control: socket.socket, address: str) -> None:
    """Fixed immutable fixture entry after the actual UID1012 transition."""
    import asyncio  # noqa: PLC0415 -- No product import in the Root broker.

    from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: PLC0415 -- Immutable captured test wait.

    from trader_safebox.approve.web import CALL_S, SboxLink, unix_connector  # noqa: PLC0415 -- Actual original client only in this fixed unprivileged child.

    _require(_TARGET.fullmatch(address) is not None)
    _require(os.getresuid() == os.getresgid() == (1012, 1012, 1012) and not os.getgroups())
    # Rebind Python timeout after the original exec FD transfer.
    control.settimeout(MAX_CHILD_SECONDS)
    _send(control, {"case": FN16_CASE, "pid": os.getpid(), "ready": True})
    requests: dict[str, tuple[str, dict[str, object]]] = {
        "generate": ("key.generate", {"v": "BYBIT"}),
        "submit": ("key.submit", {"v": "BYBIT", "key_id": FN16_KEY_ID}),
        "check": ("key.check", {"v": "BYBIT"}),
        "view": ("view", {"section": "venue", "v": "BYBIT"}),
        "approve": ("account.approve", {"v": "BYBIT", "fingerprint": "account:12345"}),
        "activate": ("key.activate", {"v": "BYBIT"}),
        "activate_timeout": ("key.activate", {"v": "BYBIT"}),
        "cancel": ("key.cancel", {"v": "BYBIT"}),
    }
    while True:
        value = _receive(control)
        _require(set(value) == {"action"} and type(value["action"]) is str)
        action = cast("str", value["action"])
        if action == "stop":
            return
        _require(action in _FN16_ACTIONS)
        verb, args = requests[action]
        # The short wait is the timeout subject; the functional wait is canonical DATA.
        wait = CALL_S if action == "activate_timeout" else FUNCTIONAL_JOURNAL_WAIT_MS / 1000
        client = SboxLink(unix_connector(address), deadline_s=wait, key_operation_wait_s=wait)
        answer = asyncio.run(client.ask(verb, {"args": args, "cookie": FN16_COOKIE}))
        _send(control, {"action": action, "answer": None if answer is None else dict(answer)})


def _fn16_child(control: socket.socket, address: str) -> None:
    code = 31
    try:
        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGALRM):
            signal.signal(signum, signal.SIG_DFL)
        signal.alarm(MAX_CHILD_SECONDS)
        _close_inherited(control.fileno())
        os.setgroups([])
        os.setresgid(1012, 1012, 1012)
        os.setresuid(1012, 1012, 1012)
        _require(os.getresuid() == os.getresgid() == (1012, 1012, 1012) and not os.getgroups())
        _require(_TARGET.fullmatch(address) is not None)
        os.set_inheritable(control.fileno(), True)  # noqa: FBT003 -- Original positional FD API.
        os.execve(  # noqa: S606 -- Fixed Root system Python and fixed immutable fixture source.
            "/usr/local/bin/python3.14",
            [
                "/usr/local/bin/python3.14",
                "-I",
                "-S",
                "-B",
                "-c",
                _FN16_CHILD_BOOTSTRAP,
                str(control.fileno()),
                address.removeprefix(chr(0) + "si5-peer-"),
            ],
            {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/", "LANG": "C.UTF-8"},
        )
    finally:
        os._exit(code)


def _start_fn16_child(
    stream: socket.socket, address: str, children: dict[int, socket.socket]
) -> None:
    stopped = {signal.SIGTERM, signal.SIGINT, signal.SIGALRM}
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, stopped)
    child: int | None = None
    try:
        child = os.fork()
        if child == 0:
            for signum in stopped:
                signal.signal(signum, signal.SIG_DFL)
            signal.pthread_sigmask(signal.SIG_SETMASK, previous)
            _fn16_child(stream, address)
        # Same original fork-to-registration interval; broker still owns actual waitpid.
        children[child] = stream
    finally:
        if child != 0:
            signal.pthread_sigmask(signal.SIG_SETMASK, previous)


def _close_inherited(control_fd: int) -> None:
    for entry in Path("/proc/self/fd").iterdir():
        fd = int(entry.name)
        if fd > STDIO_MAX_FD and fd != control_fd:
            with suppress(OSError):
                os.close(fd)


def _sender_fds(control_fd: int, filesystem: _FilesystemTarget | None) -> None:
    if filesystem is None:
        _close_inherited(control_fd)
    else:
        _close_inherited_filesystem(control_fd, filesystem)


def _sender_connect(
    peer: socket.socket, address: str, filesystem: _FilesystemTarget | None
) -> None:
    if filesystem is None:
        peer.connect(address)
    else:
        _check_filesystem_target(filesystem)
        peer.connect(f"/proc/self/fd/{filesystem.parent}/root.sock")
        _check_filesystem_target(filesystem)
        pid, uid, gid = _credentials(peer)
        _require(pid == filesystem.requester_pid and uid == TEST_UID and gid == TEST_UID)


def _sender_check(filesystem: _FilesystemTarget | None) -> None:
    if filesystem is not None:
        _check_filesystem_target(filesystem)


def _sender(
    control: socket.socket, plan: SenderPlan, filesystem: _FilesystemTarget | None = None
) -> None:
    code = 31
    try:
        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGALRM):
            signal.signal(signum, signal.SIG_DFL)
        signal.alarm(MAX_CHILD_SECONDS)
        _sender_fds(control.fileno(), filesystem)
        os.setgroups([])
        os.setresgid(plan.uid, plan.uid, plan.uid)
        os.setresuid(plan.uid, plan.uid, plan.uid)
        control.settimeout(MAX_CHILD_SECONDS)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
            peer.settimeout(_CONTROL_TIMEOUT_S)
            _sender_connect(peer, plan.address, filesystem)
            if plan.before_ms:
                _send(control, {"pid": os.getpid(), "ready": True})
                _require(not select.select([control], [], [], plan.before_ms / 1000)[0])
            # A real listener can refuse this UID and close before the first send.
            # Readiness reports a connected test peer, never delivery or admission.
            _sender_check(filesystem)
            closed = False
            try:
                peer.sendall(plan.data)
            except (BrokenPipeError, ConnectionResetError):
                closed = True
            if not plan.before_ms:
                _send(control, {"pid": os.getpid(), "ready": True})
            if not closed:
                for delay, data in plan.later:
                    if select.select([control], [], [], delay / 1000)[0]:
                        break
                    try:
                        peer.sendall(data)
                    except BrokenPipeError:
                        break
                if plan.finish_write:
                    peer.shutdown(socket.SHUT_WR)
            _require(control.recv(1) == b"")
        code = 0
    finally:
        os._exit(code)


def _stop(_signum: int, _frame: object) -> None:
    raise _StopBrokerError


@dataclass(frozen=True, slots=True)
class _E18Namespace:
    scratch: int
    base: int
    core: int
    tool: int
    identities: tuple[tuple[int, ...], ...]


def _e18_namespace() -> _E18Namespace:
    """Root creates exactly this fresh namespace; every owned parent stays open."""
    opened: list[int] = []
    created: list[str] = []
    base_created = False
    scratch = os.open(
        E18_DIRECTORY.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    opened.append(scratch)
    try:
        info = os.fstat(scratch)
        _require(
            info.st_uid == 0
            and stat.S_ISDIR(info.st_mode)
            and not stat.S_IMODE(info.st_mode) & 0o022
        )
        os.mkdir(E18_DIRECTORY.name, 0o711, dir_fd=scratch)
        base_created = True
        base = os.open(
            E18_DIRECTORY.name,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=scratch,
        )
        opened.append(base)
        os.fchmod(base, 0o711)
        for name, gid, mode in (("core", 1004, 0o750), ("tool", 1001, 0o711)):
            os.mkdir(name, 0o700, dir_fd=base)
            created.append(name)
            fd = os.open(
                name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=base
            )
            opened.append(fd)
            os.fchown(fd, 1001, gid)
            os.fchmod(fd, mode)
        return _E18Namespace(
            scratch,
            base,
            opened[2],
            opened[3],
            tuple(_filesystem_identity(os.fstat(fd)) for fd in opened),
        )
    except BaseException:
        # No child exists yet. Only names just created in this new Root-owned base are removed.
        for name in reversed(created):
            os.rmdir(name, dir_fd=opened[1])
        if base_created:
            os.rmdir(E18_DIRECTORY.name, dir_fd=scratch)
        raise
    finally:
        if sys.exc_info()[0] is not None:
            for fd in reversed(opened):
                os.close(fd)


def _e18_cleanup(namespace: _E18Namespace) -> None:
    """Only after child waitpid: verify held parents, remove own endpoints and directories."""
    fds = (namespace.scratch, namespace.base, namespace.core, namespace.tool)
    try:
        _require(tuple(_filesystem_identity(os.fstat(fd)) for fd in fds) == namespace.identities)
        _require(_filesystem_identity(E18_DIRECTORY.parent.lstat()) == namespace.identities[0])
        _require(
            _filesystem_identity(
                os.stat(E18_DIRECTORY.name, dir_fd=namespace.scratch, follow_symlinks=False)
            )
            == namespace.identities[1]
        )
        for name, fd, expected, gid, mode in (
            ("core", namespace.core, namespace.identities[2], 1004, 0o660),
            ("tool", namespace.tool, namespace.identities[3], 1001, 0o666),
        ):
            _require(
                _filesystem_identity(os.stat(name, dir_fd=namespace.base, follow_symlinks=False))
                == expected
            )
            try:
                endpoint = os.stat(name + ".sock", dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                pass  # The actual Server normally removes its own captured socket inode.
            else:
                _require(
                    stat.S_ISSOCK(endpoint.st_mode)
                    and endpoint.st_uid == E18_CORE_UID
                    and endpoint.st_gid == gid
                    and stat.S_IMODE(endpoint.st_mode) == mode
                )
                held = os.open(name + ".sock", os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                try:
                    _require(_filesystem_identity(os.fstat(held)) == _filesystem_identity(endpoint))
                    os.unlink(name + ".sock", dir_fd=fd)
                finally:
                    os.close(held)
            os.rmdir(name, dir_fd=namespace.base)  # Unknown extra entries refuse; never recurse.
        os.rmdir(E18_DIRECTORY.name, dir_fd=namespace.scratch)
    finally:
        for fd in reversed(fds):
            os.close(fd)


class E18Endpoints:
    """The fixed case's control channel, not an arbitrary Root execution facility."""

    def __init__(self, stream: socket.socket) -> None:
        self.stream = stream
        self.pid: int | None = None

    def ready(self) -> int:
        value = _receive(self.stream)
        _require(
            set(value) == {"case", "pid", "ready", "root_health"}
            and value["case"] == E18_CASE
            and value["ready"] is True
            and value["root_health"] is True
        )
        self.pid = _integer(value["pid"], 2**31 - 1)
        _require(self.pid > 0)
        return self.pid

    def close(self) -> dict[str, object] | None:
        try:
            self.stream.shutdown(socket.SHUT_WR)
            if self.pid is None:
                return None
            observed = _receive(self.stream)
            _require(observed.get("case") == E18_CASE and observed.get("closed") is True)
            _require(_receive(self.stream) == {"pid": self.pid, "exit": 0, "cleaned": True})
            return observed
        finally:
            self.stream.close()


def start_e18_endpoints() -> E18Endpoints:
    """Exactly one literal request; public callers supply no UID, path, command or timing."""
    directory, endpoint = CONTROL_DIR.lstat(), CONTROL_PATH.lstat()
    _require(
        stat.S_ISDIR(directory.st_mode)
        and not CONTROL_DIR.is_symlink()
        and (directory.st_uid, directory.st_gid, stat.S_IMODE(directory.st_mode))
        == (0, 1000, 0o710)
    )
    _require(
        stat.S_ISSOCK(endpoint.st_mode)
        and not CONTROL_PATH.is_symlink()
        and endpoint.st_nlink == 1
        and (endpoint.st_uid, endpoint.st_gid, stat.S_IMODE(endpoint.st_mode))
        == (1000, 1000, 0o600)
    )
    stream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    stream.settimeout(MAX_CHILD_SECONDS)
    try:
        stream.connect(str(CONTROL_PATH))
        pid, uid, gid = _credentials(stream)
        _require(pid > 0 and uid == gid == 0)
        _send(stream, {"case": E18_CASE})
    except BaseException:
        stream.close()
        raise
    return E18Endpoints(stream)


def _e18_child(control: socket.socket, ready: int) -> None:
    code = 31
    try:
        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGALRM):
            signal.signal(signum, signal.SIG_DFL)
        signal.alarm(MAX_CHILD_SECONDS)  # Existing broker lifetime; same owned run process group.
        for entry in Path("/proc/self/fd").iterdir():
            fd = int(entry.name)
            if fd > STDIO_MAX_FD and fd not in {control.fileno(), ready}:
                with suppress(OSError):
                    os.close(fd)
        os.setgroups([1004])
        os.setresgid(1001, 1001, 1001)
        os.setresuid(1001, 1001, 1001)
        _require(
            os.getresuid() == os.getresgid() == (1001, 1001, 1001) and os.getgroups() == [1004]
        )
        # No mutable tester source or Python is consumed at this actual UID1001 boundary.
        os.set_inheritable(control.fileno(), True)  # noqa: FBT003 -- Positional-only FD API.
        os.set_inheritable(ready, True)  # noqa: FBT003 -- Positional-only FD API.
        os.execve(  # noqa: S606 -- Fixed Root system interpreter and captured Core entry only.
            "/usr/local/bin/python3.14",
            [
                "/usr/local/bin/python3.14",
                "-I",
                "-S",
                "-B",
                "-c",
                _E18_CHILD_BOOTSTRAP,
                str(control.fileno()),
                str(ready),
            ],
            {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/", "LANG": "C.UTF-8"},
        )
    finally:
        os._exit(code)


def _start_e18_child(
    stream: socket.socket, children: dict[int, socket.socket], namespaces: dict[int, _E18Namespace]
) -> None:
    namespace = _e18_namespace()
    read_fd = write_fd = -1
    child: int | None = None
    try:
        read_fd, write_fd = os.pipe()
        stopped = {signal.SIGTERM, signal.SIGINT, signal.SIGALRM}
        previous = signal.pthread_sigmask(signal.SIG_BLOCK, stopped)
        try:
            child = os.fork()
            if child == 0:
                for signum in stopped:
                    signal.signal(signum, signal.SIG_DFL)
                signal.pthread_sigmask(signal.SIG_SETMASK, previous)
                os.close(read_fd)
                _e18_child(stream, write_fd)
            # Stop handlers cannot interrupt the fork-to-registration ownership interval.
            children[child] = stream
            namespaces[child] = namespace
        finally:
            if child != 0:
                signal.pthread_sigmask(signal.SIG_SETMASK, previous)
        os.close(write_fd)
        write_fd = -1
        _require(
            select.select([read_fd], [], [], MAX_CHILD_SECONDS)[0] and os.read(read_fd, 1) == b"R"
        )
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
            peer.settimeout(_CONTROL_TIMEOUT_S)
            peer.connect(str(E18_DIRECTORY / "core/core.sock"))
            _require(_credentials(peer) == (child, 1001, 1001))
            _send(peer, {"v": 1, "verb": "health", "request_id": "e18-root-health"})
            reply = _receive(peer)
            _require(reply.get("verb") == "health" and reply.get("request_id") == "e18-root-health")
        _send(stream, {"case": E18_CASE, "pid": child, "ready": True, "root_health": True})
    except BaseException:
        if child is None:
            _e18_cleanup(namespace)
        else:
            with suppress(ProcessLookupError):
                os.kill(
                    child, signal.SIGTERM
                )  # Registered first; existing broker reaps and cleans.
        raise
    finally:
        if read_fd >= 0:
            os.close(read_fd)
        if write_fd >= 0:
            os.close(write_fd)


def _reap(children: dict[int, socket.socket], namespaces: dict[int, _E18Namespace]) -> None:
    for pid, stream in list(children.items()):
        finished, status = os.waitpid(pid, os.WNOHANG)
        if finished:
            namespace = namespaces.pop(pid, None)
            clean = True
            if namespace is not None:
                try:
                    _e18_cleanup(namespace)
                except (OSError, ValueError):
                    clean = False
            result: dict[str, object] = {"pid": pid, "exit": os.waitstatus_to_exitcode(status)}
            if namespace is not None:
                result["cleaned"] = clean
            with suppress(OSError):
                _send(stream, result)
            stream.close()
            del children[pid]


def _start_child(
    stream: socket.socket, children: dict[int, socket.socket], namespaces: dict[int, _E18Namespace]
) -> None:
    filesystem: _FilesystemTarget | None = None
    try:
        pid, uid, gid = _credentials(stream)
        _require(pid > 0 and uid == TEST_UID and gid == TEST_UID)
        _require(len(children) < MAX_CHILDREN)
        document = _receive(stream)
        if document == {"case": E18_CASE}:
            _start_e18_child(stream, children, namespaces)
            return
        if document.get("case") == FN16_CASE:
            _start_fn16_child(stream, validate_fn16_plan(document), children)
            return
        plan = validate_plan(document)
        if _FILESYSTEM_TARGET.fullmatch(plan.address) is not None:
            filesystem = _open_filesystem_target(plan.address, pid)
    except (OSError, ValueError):
        with suppress(OSError):
            _send(stream, {"error": "native UID fixture refused"})
        stream.close()
    else:
        try:
            child = os.fork()
            if child == 0:
                _sender(stream, plan, filesystem)
            children[child] = stream
        finally:
            if filesystem is not None:
                _close_filesystem_target(filesystem)


def _remove_control(directory: tuple[int, int] | None, endpoint: tuple[int, int] | None) -> None:
    if directory is None:
        return
    info = CONTROL_DIR.lstat()
    _require((info.st_dev, info.st_ino) == directory and stat.S_ISDIR(info.st_mode))
    if endpoint is not None:
        info = CONTROL_PATH.lstat()
        _require((info.st_dev, info.st_ino) == endpoint and stat.S_ISSOCK(info.st_mode))
        CONTROL_PATH.unlink()
    CONTROL_DIR.rmdir()


@contextmanager
def _control_listener() -> Iterator[socket.socket]:
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    directory: tuple[int, int] | None = None
    endpoint: tuple[int, int] | None = None
    try:
        scratch = CONTROL_DIR.parent.lstat()
        _require(stat.S_ISDIR(scratch.st_mode) and not CONTROL_DIR.parent.is_symlink())
        _require(not CONTROL_DIR.exists() and not CONTROL_DIR.is_symlink())
        CONTROL_DIR.mkdir(mode=0o710)
        info = CONTROL_DIR.lstat()
        directory = (info.st_dev, info.st_ino)
        os.chown(CONTROL_DIR, 0, TEST_UID)
        server.bind(str(CONTROL_PATH))
        info = CONTROL_PATH.lstat()
        _require(
            stat.S_ISSOCK(info.st_mode) and not CONTROL_PATH.is_symlink() and info.st_nlink == 1
        )
        endpoint = (info.st_dev, info.st_ino)
        os.chown(CONTROL_PATH, TEST_UID, TEST_UID)
        CONTROL_PATH.chmod(0o600)
        server.listen(MAX_CHILDREN + 1)
        server.settimeout(0.05)
        yield server
    finally:
        server.close()
        _remove_control(directory, endpoint)


def serve(parent_pid: int, lifetime: int, ready_fd: int) -> None:
    """Fixed root-only broker; its path is in a fresh private scratch volume."""
    _require(os.geteuid() == 0 and MIN_BROKER_SECONDS <= lifetime <= MAX_BROKER_SECONDS)
    children: dict[int, socket.socket] = {}
    namespaces: dict[int, _E18Namespace] = {}
    ready_open = True
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGALRM):
        signal.signal(signum, _stop)
    signal.alarm(lifetime)
    try:
        with _control_listener() as server:
            os.write(ready_fd, b"R")
            os.close(ready_fd)
            ready_open = False
            while os.getppid() == parent_pid:
                _reap(children, namespaces)
                try:
                    stream, _ = server.accept()
                except TimeoutError:
                    continue
                stream.settimeout(_CONTROL_TIMEOUT_S)
                _start_child(stream, children, namespaces)
    except _StopBrokerError:
        pass
    finally:
        if ready_open:
            os.close(ready_fd)
        for pid in children:
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGTERM)
        cleanup_failure: OSError | ValueError | None = None
        for pid, stream in children.items():
            os.waitpid(pid, 0)
            namespace = namespaces.pop(pid, None)
            if namespace is not None:
                try:
                    _e18_cleanup(namespace)
                except (OSError, ValueError) as error:
                    cleanup_failure = cleanup_failure or error
            stream.close()
        if cleanup_failure is not None:
            raise cleanup_failure


def _docker_command(command: Sequence[str]) -> bool:
    tail = list(command[4:])
    return tuple(command[:4]) == _DOCKER_HEAD and (
        tail == ["arm64"] or tail[:2] in [["--leg=A", "pytest"], ["--leg=B", "pytest"]]
    )


def _router_command(command: Sequence[str]) -> bool:
    """A part of a router job: its venv python, ``-I``, the part's linux_gate.py, ``inner`` with
    the same run and venv, then the leg of the part (pytest) or the spot check (arm64)."""
    if len(command) < _ROUTER_FIXED or list(command[1:4:2]) != ["-I", "inner"]:
        return False
    python = _ROUTER_PYTHON.fullmatch(command[0])
    script = _ROUTER_SCRIPT.fullmatch(command[2])
    if python is None or script is None:
        return False
    head = [f"--router-run={script['run']}", f"--venv={python['venv']}"]
    tail = list(command[_ROUTER_FIXED:])
    if script["part"] == "spot":
        return tail == [*head, "arm64", "--"]
    leg = [*head, f"--leg={script['part']}", "pytest", "--"]
    return tail[:_ROUTER_LEG_OPTIONS] == leg


def validate_command(command: Sequence[str]) -> None:
    _require(_docker_command(command) or _router_command(command))


def bootstrap(command: Sequence[str], lifetime: int) -> None:
    validate_command(command)
    _require(os.geteuid() == 0 and MIN_BROKER_SECONDS <= lifetime <= MAX_BROKER_SECONDS)
    capsule = None
    if _docker_command(command):
        helper = Path("/src/scripts/linux_si9_root_control.py")
        _require(os.statvfs(helper).f_flag & os.ST_RDONLY)
        spec = importlib.util.spec_from_file_location("_governed_e18_control", helper)
        if spec is None or spec.loader is None:
            raise FixtureError("native UID fixture refused")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        capsule = module.e18_docker_prepare(lifetime)
    read_fd, write_fd = os.pipe()
    parent_pid = os.getpid()
    pid = os.fork()
    if pid == 0:
        os.close(read_fd)
        code = 31
        try:
            serve(parent_pid, lifetime, write_fd)
            code = 0
        finally:
            try:
                if capsule is not None:
                    capsule.close()
            finally:
                os._exit(code)
    os.close(write_fd)
    if not select.select([read_fd], [], [], 10)[0] or os.read(read_fd, 1) != b"R":
        with suppress(ProcessLookupError):
            os.kill(pid, signal.SIGTERM)
        os.waitpid(pid, 0)
        raise FixtureError("native UID fixture unavailable")
    os.close(read_fd)
    os.setgroups([])
    os.setresgid(1000, 1000, 1000)
    os.setresuid(1000, 1000, 1000)
    _require(os.getresuid() == (1000, 1000, 1000) and os.getresgid() == (1000, 1000, 1000))
    _require(os.getgroups() == [])
    os.execve(  # noqa: S606 - validated inner argv after verified permanent UID1000 drop.
        command[0], list(command), dict(os.environ)
    )


def main() -> int:
    if os.geteuid() == 0 and not sys.flags.no_site:
        # Preserve the public ordinary argv, but enter Root preparation with no site/user hooks.
        _require(sys.executable == "/usr/local/bin/python3.14")
        os.execve(  # noqa: S606 -- Same trusted readonly/captured broker, not an inner/tester path.
            sys.executable,
            [sys.executable, "-I", "-S", "-B", __file__, *sys.argv[1:]],
            dict(os.environ),
        )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lifetime", type=int, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    bootstrap(command, args.lifetime)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
