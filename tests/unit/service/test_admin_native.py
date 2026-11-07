"""Closed NEW native E17 witness; no ordinary pytest acceptance or UID broker extension.

Root fixture alone forks fixed roles. Product imports occur only after genuine
Core1001/client privilege drop. Public market/health are unused refusing DATA;
SystemClock, Store, ServerFactory, socket, SO_PEERCRED and AdminApi are actual.
No vault/credentials/venue/full-service/ARM proof is implied.

UNEXECUTED (claude/p5-read-surface, 2026-11-07): ported byte for byte from PR83 (f194f8482); it
has no pytest test function and no runner registers it (scripts/linux_gate.py's native lists
are Root's), so it is NOT counted as acceptance evidence until Root registers it and one run on
the integrated source is recorded.
"""

from __future__ import annotations

import ctypes
import errno
import hashlib
import json
import os
import re
import resource
import select
import signal
import socket
import stat
import struct
import sys
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.server import PublicMarketHub
    from trader_domain.admin_wire import AdminReply, AdminRequest
    from trader_domain.health_wire import CoreHealth

CORE = 1001
PORTAL = 1002
DEPLOY = 1003
CORESOCK = 1004
SUPCTL = 1005
SECONDS = 15
CAP = 65536
WORK = Path("/work")
ROLES = {
    "core": (CORE, (CORESOCK,)),
    "portal": (PORTAL, (CORESOCK,)),
    "deploy": (DEPLOY, (CORESOCK, SUPCTL)),
    "forbidden": (1000, (CORESOCK,)),
}


class NativeAdminError(AssertionError):
    """Closed fixture refusal; no foreign messages or state is logged."""


def _need(value: object) -> None:
    if not value:
        raise NativeAdminError("ADMIN_NATIVE_CONTROL_REFUSED")


def _raw(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=True
    ).encode("ascii")


def _send(channel: socket.socket, value: object) -> None:
    raw = _raw(value)
    _need(0 < len(raw) <= CAP)
    channel.settimeout(SECONDS)
    _need(channel.send(raw) == len(raw))


def _receive(channel: socket.socket) -> dict[str, object]:
    channel.settimeout(SECONDS)
    raw, rights, flags, _ = channel.recvmsg(CAP, 0)
    _need(raw and not rights and flags == 0)
    value: object = json.loads(raw)
    _need(type(value) is dict and _raw(value) == raw)
    return cast("dict[str, object]", value)


def _identity(pid: int) -> dict[str, object]:
    raw = Path(f"/proc/{pid}/status").read_bytes()
    _need(len(raw) <= CAP)
    fields = {
        line.split(":", 1)[0]: line.split(":", 1)[1].strip()
        for line in raw.decode("ascii").splitlines()
        if ":" in line
    }
    stat_raw = Path(f"/proc/{pid}/stat").read_bytes()
    _need(len(stat_raw) <= CAP)
    ticks = int(stat_raw.rsplit(b") ", 1)[1].split()[19])
    return {
        "pid": pid,
        "start_ticks": ticks,
        "uids": [int(n) for n in fields["Uid"].split()],
        "gids": [int(n) for n in fields["Gid"].split()],
        "groups": sorted(int(n) for n in fields["Groups"].split()),
        "caps": {
            name: int(fields[name], 16)
            for name in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
        },
        "nnp": int(fields["NoNewPrivs"]),
    }


def _profile(identity: dict[str, object], role: str) -> None:
    uid, groups = ROLES[role]
    _need(identity["uids"] == identity["gids"] == [uid] * 4)
    _need(identity["groups"] == list(groups) and identity["nnp"] == 1)
    _need(type(identity["caps"]) is dict)
    _need(all(value == 0 for value in cast("dict[str, object]", identity["caps"]).values()))


def _native_guard(*, drop: str | None = None) -> None:
    library = ctypes.CDLL(None, use_errno=True)
    call = library.prctl
    call.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    call.restype = ctypes.c_int
    if drop is not None:
        _need(os.getresuid() == os.getresgid() == (0, 0, 0) and drop in ROLES)
        last = int(Path("/proc/sys/kernel/cap_last_cap").read_text(encoding="utf-8"))
        _need(0 <= last < 64)
        for cap in range(last + 1):
            _need(call(24, cap, 0, 0, 0) == 0)  # PR_CAPBSET_DROP, before uid change.
        uid, groups = ROLES[drop]
        os.setgroups(groups)
        os.setresgid(uid, uid, uid)
        os.setresuid(uid, uid, uid)
    _need(call(38, 1, 0, 0, 0) == 0)  # PR_SET_NO_NEW_PRIVS.
    _need(call(4, 0, 0, 0, 0) == 0)  # PR_SET_DUMPABLE, reasserted after exec.
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _paths(packet: dict[str, object]) -> tuple[Path, Path]:
    token = packet.get("token")
    _need(type(token) is str and re.fullmatch("[0-9a-f]{32}", token))
    return Path("/scratch") / ("admin-native-" + cast("str", token)), Path("/run") / (
        "admin-native-" + cast("str", token)
    )


def _unused_health() -> CoreHealth:
    raise NativeAdminError("UNCOMPOSED_HEALTH_DATA_NEVER_READY")


class _UnusedHub:
    """Admin routes do not invoke a market view. Any accidental use must fail."""


def _snapshot(store: ExecutionStoreRuntime) -> list[object]:
    from trader.store.audit_db import AuditLog  # noqa: PLC0415 - after native Core drop.

    owner = store.core_writer
    return owner.call(
        lambda writer: [
            AuditLog(writer, owner.clock).head().sequence,
            writer.query('SELECT COUNT(*) FROM "order"')[0][0],
            writer.query("SELECT COUNT(*) FROM event_outbox")[0][0],
            writer.query("SELECT total_changes()")[0][0],
        ]
    )


def _loaded_product_sources() -> dict[str, str]:
    result: dict[str, str] = {}
    for name, module in tuple(sys.modules.items()):
        if not name.startswith(("trader.", "trader_domain.")):
            continue
        source = getattr(module, "__file__", None)
        _need(type(source) is str)
        path = Path(cast("str", source))
        _need(path.is_relative_to(WORK) and path.is_file() and not path.is_symlink())
        result[path.relative_to(WORK).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    _need(0 < len(result) <= 1024)
    return result


def _core(channel: socket.socket, packet: dict[str, object]) -> None:  # noqa: PLR0915 - one closed Core lifetime.
    import asyncio  # noqa: PLC0415 - after native privilege drop.

    from tests.unit.execution.test_journal_model import make_record  # noqa: PLC0415
    from trader.admin.api.api import AdminApi  # noqa: PLC0415
    from trader.store import core_database_settings  # noqa: PLC0415
    from trader.store.runtime import ExecutionStoreRuntime  # noqa: PLC0415
    from trader.store.writer_thread import WriterClosedError  # noqa: PLC0415
    from trader.sys.service.admin_composition import AdminServerFactory  # noqa: PLC0415
    from trader_domain.clock import SystemClock  # noqa: PLC0415

    data, endpoint = _paths(packet)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=777)
    seen: list[tuple[int, str]] = []
    before: list[object] = []

    class Observed:
        def __init__(self, actual: AdminApi) -> None:
            self.actual = actual

        async def handle(self, uid: int, request_: AdminRequest) -> AdminReply:
            seen.append((uid, request_.verb))  # Real unmodified CoreServer native peer result.
            return await self.actual.handle(uid, request_)

    async def run() -> None:
        store.open_writer(
            core_database_settings(data, busy_timeout_ms=500), wait_for_dead_holder=True
        )
        original_owner = store.core_writer
        record = make_record()
        store.journal.reserve(record)
        before.extend(_snapshot(store))
        server = AdminServerFactory(store)(
            cast("PublicMarketHub", _UnusedHub()),
            _unused_health,
            path=endpoint / "core.sock",
            socket_gid=CORESOCK,
            allowed_uids=frozenset({0, PORTAL, DEPLOY}),
        )
        actual = server._admin
        _need(type(actual) is AdminApi)
        server._admin = Observed(cast("AdminApi", actual))
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()

        def finished() -> None:
            _need(_receive(channel) == {"event": "finish"})
            stop.set()

        try:
            await server.start()
            info = server.path.lstat()
            _need(
                stat.S_ISSOCK(info.st_mode)
                and info.st_uid == CORE
                and info.st_gid == CORESOCK
                and stat.S_IMODE(info.st_mode) == 0o660
            )
            _send(
                channel,
                {
                    "event": "core.ready",
                    "identity": _identity(os.getpid()),
                    "socket": [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid],
                    "client_id": str(record.client_id),
                    "before": before,
                    "database": [
                        getattr((data / "core.db").lstat(), name)
                        for name in ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid", "st_nlink")
                    ],
                },
            )
            loop.add_reader(channel.fileno(), finished)
            async with asyncio.timeout(SECONDS):
                await stop.wait()
            _need(store.core_writer is original_owner and _snapshot(store) == before)
        finally:
            loop.remove_reader(channel.fileno())
            await server.close()
            _need(not server.path.exists())
        after = _snapshot(store)
        store.close()
        try:
            _ = store.core_writer
        except WriterClosedError:
            pass
        else:
            raise NativeAdminError("CLOSED_STORE_EXPOSED_OWNER")
        _send(
            channel,
            {
                "event": "core.done",
                "before": before,
                "after": after,
                "seen": seen,
                "endpoint_removed": not server.path.exists(),
                "store_closed": True,
                "source_pins": _loaded_product_sources(),
            },
        )

    try:
        asyncio.run(run())
    finally:
        store.close()


def _public_peer(connection: socket.socket) -> dict[str, int]:
    pid, uid, gid = struct.unpack(
        "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
    )
    return {"pid": pid, "uid": uid, "gid": gid}


def _frame(connection: socket.socket) -> bytes:
    def exact(size: int) -> bytes:
        raw = bytearray()
        while len(raw) < size:
            part = connection.recv(size - len(raw))
            _need(part)
            raw.extend(part)
        return bytes(raw)

    header = exact(4)
    size = int.from_bytes(header, "big")
    _need(0 < size <= 256 * 1024)
    return header + exact(size)


def _client(role: str, channel: socket.socket, packet: dict[str, object]) -> None:
    from trader_domain.admin_wire import (  # noqa: PLC0415 - after actual uid/cap drop.
        JournalTailRequest,
        LiveStopRequest,
        OrdersListRequest,
        ReadReply,
        RefusalCode,
        RefusedReply,
        decode_reply,
        encode_request,
    )
    from trader_domain.risk_intent import RiskBook  # noqa: PLC0415

    _, endpoint = _paths(packet)
    requests: list[AdminRequest] = [
        OrdersListRequest(v=1, request_id="orders", verb="orders.list", book=RiskBook.LIVE, limit=1)
    ]
    if role == "portal":
        requests.extend(
            [
                JournalTailRequest(v=1, request_id="journal", verb="journal.tail", limit=3),
                LiveStopRequest(v=1, request_id="stop", verb="live.stop"),
            ]
        )
    if role == "deploy":
        requests.append(LiveStopRequest(v=1, request_id="stop", verb="live.stop"))
    responses: list[dict[str, object]] = []
    for request_ in requests:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(5)
            connection.connect(str(endpoint / "core.sock"))
            peer = _public_peer(connection)
            _need(peer["uid"] == peer["gid"] == CORE and peer["pid"] == packet["core_pid"])
            connection.sendall(encode_request(request_))
            if role == "forbidden":
                try:
                    raw = connection.recv(CAP)
                except ConnectionResetError:
                    raw = b""
                _need(raw == b"")
                responses.append({"verb": request_.verb, "kind": "native-refused", "peer": peer})
                continue
            raw = _frame(connection)
            reply = decode_reply(raw)
            public_rows: object = None
            _need(connection.recv(1) == b"")
            if role == "portal" and request_.verb in {"orders.list", "journal.tail"}:
                _need(type(reply) is ReadReply)
                typed = cast("ReadReply", reply)
                _need(typed.verb == request_.verb and typed.request_id == request_.request_id)
                if request_.verb == "orders.list":
                    _need(
                        len(typed.rows) == 1
                        and dict(typed.rows[0])["client_id"] == packet["client_id"]
                    )
                else:
                    _need(len(typed.rows) == 3)
                public_rows = typed.rows
                kind = "read"
            else:
                _need(type(reply) is RefusedReply)
                expected = (
                    RefusalCode.PEER_REFUSED
                    if request_.verb == "orders.list"
                    else RefusalCode.UNAVAILABLE
                )
                _need(cast("RefusedReply", reply).code is expected)
                kind = expected.value
            responses.append(
                {
                    "verb": request_.verb,
                    "kind": kind,
                    "reply_sha256": hashlib.sha256(raw).hexdigest(),
                    "rows": public_rows,
                    "peer": peer,
                }
            )
    _send(
        channel,
        {
            "event": "client.done",
            "role": role,
            "identity": _identity(os.getpid()),
            "responses": responses,
        },
    )


def _role_entry(role: str) -> None:
    _need(role in ROLES)
    _native_guard()
    _profile(_identity(os.getpid()), role)
    sys.path[:0] = [str(WORK), str(WORK / "src")]
    with socket.socket(fileno=3) as channel:
        _send(channel, {"event": "role.ready", "role": role, "identity": _identity(os.getpid())})
        packet = _receive(channel)
        if role == "core":
            _core(channel, packet)
        else:
            _client(role, channel, packet)


def _spawn(role: str) -> tuple[int, int, socket.socket]:
    _need(role in ROLES)
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        try:
            parent.close()
            os.setsid()
            _native_guard(drop=role)
            os.dup2(child.fileno(), 3, inheritable=True)
            for path in Path("/proc/self/fd").iterdir():
                descriptor = int(path.name)
                if descriptor > 3:
                    try:
                        os.close(descriptor)
                    except OSError as error:
                        _need(error.errno == errno.EBADF)
            os.chdir("/")
            os.execv(  # noqa: S606 - fixed interpreter/module/role, no caller command.
                sys.executable, (sys.executable, "-I", "-B", str(Path(__file__).resolve()), role)
            )
        except BaseException:  # noqa: BLE001 - fork child must never return into parent.
            os._exit(70)
    child.close()
    return pid, os.pidfd_open(pid), parent


def _reap(pid: int, pidfd: int, channel: socket.socket, *, stop: bool = False) -> int:
    if stop:
        with suppress(ProcessLookupError):
            signal.pidfd_send_signal(pidfd, signal.SIGKILL)
    try:
        if not select.select([pidfd], [], [], SECONDS)[0]:
            signal.pidfd_send_signal(pidfd, signal.SIGKILL)
            _need(select.select([pidfd], [], [], SECONDS)[0])
            actual, _ = os.waitpid(pid, 0)
            _need(actual == pid)
            raise NativeAdminError("OWNED_CHILD_DEADLINE")
        actual, status = os.waitpid(pid, 0)
        _need(actual == pid)
        return status
    finally:
        channel.close()
        os.close(pidfd)


def _native_admin_control() -> None:  # noqa: PLR0915 - one real native fixture lifecycle.
    import secrets  # noqa: PLC0415 - fixture public nonce, never a credential.

    _need(os.getresuid() == os.getresgid() == (0, 0, 0))
    token = secrets.token_hex(16)
    data, endpoint = _paths({"token": token})
    _need(not data.exists() and not endpoint.exists())
    data.mkdir(mode=0o700)
    endpoint.mkdir(mode=0o750)
    os.chown(data, CORE, CORE)
    os.chown(endpoint, CORE, CORESOCK)
    endpoint.chmod(0o750)
    directory_identity = {
        path: (
            path.lstat().st_dev,
            path.lstat().st_ino,
            path.lstat().st_mode,
            path.lstat().st_uid,
            path.lstat().st_gid,
        )
        for path in (data, endpoint)
    }
    owned: list[tuple[int, int, socket.socket]] = []
    ready_core: dict[str, object] = {}
    clients: list[dict[str, object]] = []
    statuses: list[int] = []
    complete: dict[str, object] = {}
    try:
        core = _spawn("core")
        owned.append(core)
        uid = _receive(core[2])
        _profile(_identity(core[0]), "core")
        _need(uid["identity"] == _identity(core[0]))
        _send(core[2], {"token": token})
        ready_core = _receive(core[2])
        _need(ready_core["event"] == "core.ready")
        for role in ("portal", "deploy", "forbidden"):
            child = _spawn(role)
            owned.append(child)
            first = _receive(child[2])
            current = _identity(child[0])
            _profile(current, role)
            _need(first["identity"] == current)
            _send(
                child[2],
                {"token": token, "core_pid": core[0], "client_id": ready_core["client_id"]},
            )
            reply = _receive(child[2])
            _need(reply["event"] == "client.done" and reply["identity"] == current)
            clients.append(reply)
            status = _reap(*child)
            owned.remove(child)
            _need(status == 0)
            statuses.append(status)
        _send(core[2], {"event": "finish"})
        complete = _receive(core[2])
        _need(complete["event"] == "core.done" and complete["before"] == complete["after"])
        _need(complete["endpoint_removed"] is True and complete["store_closed"] is True)
        seen = complete["seen"]
        _need(
            seen
            == [
                [PORTAL, "orders.list"],
                [PORTAL, "journal.tail"],
                [PORTAL, "live.stop"],
                [DEPLOY, "orders.list"],
                [DEPLOY, "live.stop"],
            ]
        )
        status = _reap(*core)
        owned.remove(core)
        _need(status == 0)
        statuses.append(status)
    finally:
        cleanup_errors: list[BaseException] = []
        for child in reversed(owned):
            try:
                _reap(*child, stop=True)
            except BaseException as error:  # noqa: BLE001 - aggregate cleanup, always re-raised.
                cleanup_errors.append(error)
        try:
            # All named writers are reaped; parents are private Root-created fresh names.
            for path, expected in directory_identity.items():
                info = path.lstat()
                _need(
                    (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid) == expected
                )
            # Refuse unknown children; do not delete an unconfirmed socket/foreign file.
            _need(not (endpoint / "core.sock").exists())
            endpoint.rmdir()
            allowed = {"core.db", "core.db-wal", "core.db-shm", "core.db.writer-lock"}
            for path in data.iterdir():
                info = path.lstat()
                _need(
                    path.name in allowed
                    and stat.S_ISREG(info.st_mode)
                    and info.st_uid == CORE
                    and info.st_nlink == 1
                )
            for path in data.iterdir():
                path.unlink()
            data.rmdir()
        except BaseException as error:  # noqa: BLE001 - preserve both original and cleanup.
            cleanup_errors.append(error)
        if cleanup_errors:
            active = sys.exception()
            raise BaseExceptionGroup(
                "ADMIN_FIXTURE_CLEANUP_FAILED",
                ([active] if active is not None else []) + cleanup_errors,
            )
    _need(not data.exists() and not endpoint.exists() and statuses == [0, 0, 0, 0])
    result = {
        "event": "ADMIN_NATIVE_PRODUCT",
        "core": ready_core,
        "clients": clients,
        "completion": complete,
        "wait_statuses": statuses,
        "cleanup_complete": True,
        "DATA_unused_market_health": True,
        "negative1000_group1004_is_DATA": True,
        "full_service_vault_target_phase": False,
    }
    sys.stdout.write(json.dumps(result, sort_keys=True, allow_nan=False) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    _need(len(sys.argv) == 2 and sys.argv[1] in ROLES)
    try:
        _role_entry(sys.argv[1])
    except BaseException as error:  # noqa: BLE001 - closed role boundary emits no raw error.
        frames: list[dict[str, object]] = []
        cursor = error.__traceback__
        while cursor is not None and len(frames) < 8:
            code = cursor.tb_frame.f_code
            filename = Path(code.co_filename)
            if filename.is_relative_to(WORK):
                frames.append(
                    {
                        "source": filename.relative_to(WORK).as_posix(),
                        "function": code.co_name,
                        "line": cursor.tb_lineno,
                    }
                )
            cursor = cursor.tb_next
        sys.stdout.write(
            json.dumps(
                {
                    "event": "ADMIN_NATIVE_ROLE_ERROR",
                    "class": type(error).__name__,
                    "source_frames": frames,
                }
            )
            + "\n"
        )
        sys.stdout.flush()
        raise SystemExit(70) from None
