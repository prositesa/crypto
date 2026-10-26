"""ROOT-only supplemental L8 genuine-UID fixture in the official private container.

Synthetic public health data only. No product authentication patch, account,
RootPolicy, provider CLI, market loopback or cross-PID-namespace claim.
"""

from __future__ import annotations
import asyncio
import hashlib
import json
import os
import select
import signal
import socket
import stat
import struct
import subprocess
import sys
import traceback
from contextlib import suppress
from pathlib import Path

SOURCE = Path("/work")
BASE = Path("/run/brain")
PRIVATE = BASE / ".l8-genuine-peer"
ENDPOINT = BASE / "core.sock"
OUTPUT = Path("/uid-output")
GID = 1200
UIDS = (0, 1002, 1003, 1000, 1001, 1134)
PEER = struct.Struct("3i")
sys.dont_write_bytecode = True


class Infra(RuntimeError):
    pass


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def emit(value, fd=1):
    raw = (json.dumps(value, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")
    if fd != 1 and len(raw) > os.fpathconf(fd, "PC_PIPE_BUF"):
        raise Infra("readiness exceeds atomic pipe bound")
    offset = 0
    while offset < len(raw):
        count = os.write(fd, raw[offset:])
        if count <= 0:
            raise Infra("incomplete fixture record")
        offset += count


def proc(pid):
    values = {}
    for line in Path(f"/proc/{pid}/status").read_text(encoding="ascii").splitlines():
        key, _, value = line.partition(":")
        if key in {"State", "Uid", "Gid", "Groups", "CapEff", "CapPrm", "CapInh", "CapAmb"}:
            values[key] = value.strip()
    return values


def fd_inventory(exclude=()):
    rows = {}
    for path in sorted(Path("/proc/self/fd").iterdir()):
        if int(path.name) in exclude:
            continue
        try:
            rows[path.name] = os.readlink(path)
        except FileNotFoundError:
            pass
    return rows


def identity(uid, ctx):
    status = proc(os.getpid())
    assert os.getresuid() == (uid, uid, uid)
    assert os.getresgid() == (uid, uid, uid)
    assert os.getgroups() == [GID]
    assert Path("/proc/self/ns/pid").stat().st_ino == ctx["pidns"]
    assert os.getppid() == ctx["controller_pid"]
    assert os.getsid(0) == os.getpgid(0) == os.getpid()
    if uid:
        assert all(int(status[key], 16) == 0 for key in ("CapEff", "CapPrm", "CapInh", "CapAmb"))
    return {
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "uid": os.geteuid(),
        "gid": os.getegid(),
        "groups": os.getgroups(),
        "sid": os.getsid(0),
        "pgid": os.getpgid(0),
        "pidns": ctx["pidns"],
        "proc": status,
        "drop_syscalls": ["setgroups([1200])", f"setgid({uid})", f"setuid({uid})"],
    }


def imports(ctx):
    for name, pin in ctx["plan"]["source_files"].items():
        if sha(SOURCE / name) != pin:
            raise Infra("private frozen source differs")
    sys.path[:0] = [str(SOURCE), str(SOURCE / "src")]


def origin(module, name, ctx):
    path = Path(module.__file__).resolve(strict=True)
    if (
        path != (SOURCE / name).resolve(strict=True)
        or sha(path) != ctx["plan"]["source_files"][name]
    ):
        raise Infra("runtime origin differs from archived source")
    return {"path": str(path), "sha256": sha(path)}


async def core(ctx):
    own = identity(1001, ctx)
    imports(ctx)
    from trader.sys.service import server
    from trader_domain import health_wire as wire
    from tests.unit.service import test_server as synthetic

    hub = synthetic.FakePublicHub()
    health_calls = 0

    def health():
        nonlocal health_calls
        health_calls += 1
        return synthetic.health()

    control = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(control)
    transport, _ = await asyncio.get_running_loop().connect_read_pipe(
        lambda: protocol, sys.stdin.buffer
    )
    methods = {
        getattr(asyncio.StreamReader, name).__code__: name
        for name in ("read", "readexactly", "readline", "readuntil")
    }
    counts = {name: 0 for name in methods.values()}
    peers = []
    native_peer_code = server.peer_identity.__code__

    def observe(frame, event, arg):
        if (
            event == "call"
            and frame.f_code in methods
            and frame.f_locals.get("self") is not control
        ):
            counts[methods[frame.f_code]] += 1
        elif (
            event == "return"
            and frame.f_code is native_peer_code
            and type(arg) is server.PeerIdentity
        ):
            peers.append([arg.pid, arg.uid, arg.gid])

    origins = {
        "server": origin(server, "src/trader/sys/service/server.py", ctx),
        "wire": origin(wire, "src/trader_domain/health_wire.py", ctx),
        "synthetic": origin(synthetic, "tests/unit/service/test_server.py", ctx),
    }
    service = server.CoreServer(hub, health, path=ENDPOINT, socket_gid=GID)
    baseline = fd_inventory(exclude=(ctx["ready_fd"],))
    result = None
    try:
        await service.start()
        info = ENDPOINT.lstat()
        assert stat.S_ISSOCK(info.st_mode)
        assert (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (1001, GID, 0o660)
        sys.setprofile(observe)
        assert sys.getprofile() is observe
        emit(
            {
                "event": "CORE_LISTENING",
                "identity": own,
                "socket": {
                    "dev": info.st_dev,
                    "ino": info.st_ino,
                    "uid": info.st_uid,
                    "gid": info.st_gid,
                    "mode": stat.S_IMODE(info.st_mode),
                },
                "passive_profile_installed": True,
            },
            ctx["ready_fd"],
        )
        os.close(ctx["ready_fd"])
        async with asyncio.timeout(ctx["plan"]["fixture_timeout_s"]):
            assert await control.readline() == b"STOP\n"
        await service.close()
        assert service.active_clients == 0
        assert not ENDPOINT.exists()
        assert hub.broker.subscriptions == 0
        assert len(peers) == 1
        allowed = ctx["client_uid"] in (0, 1002, 1003)
        if allowed:
            assert health_calls == hub.health_reads == 1
            assert counts["readexactly"] >= 2
        else:
            assert health_calls == hub.health_reads == hub.view_reads == 0
            assert all(value == 0 for value in counts.values())
        assert hub.view_reads == 0
        result = {
            "event": "CORE_ADMISSION_OBSERVATION",
            "identity": own,
            "peer": peers[0],
            "provider_calls": {
                "health_callback": health_calls,
                "hub_health": hub.health_reads,
                "hub_view": hub.view_reads,
            },
            "body_read_call_events": counts,
            "profile_installed": sys.getprofile() is observe,
            "observer_source_sha256": sha(Path(__file__)),
            "observer_bytecode_sha256": hashlib.sha256(observe.__code__.co_code).hexdigest(),
            "profiled_code_sources": {
                "reader": {
                    "path": asyncio.StreamReader.readexactly.__code__.co_filename,
                    "sha256": sha(Path(asyncio.StreamReader.readexactly.__code__.co_filename)),
                },
                "peer_source_sha256": origins["server"]["sha256"],
            },
            "origins": origins,
            "synthetic_public_hub_only": True,
            "active_clients_after_close": 0,
            "socket_absent_after_close": True,
        }
    finally:
        sys.setprofile(None)
        await service.close()
        transport.close()
        await asyncio.sleep(0)
    after = fd_inventory()
    extras = {fd: target for fd, target in after.items() if baseline.get(fd) != target}
    assert extras == {}, ("owned descriptor leak", extras)
    result["owned_fd_extras_after_close"] = extras
    return result


def recv_exact(sock, count):
    parts = []
    while count:
        value = sock.recv(count)
        if not value:
            raise AssertionError("allowed response incomplete")
        parts.append(value)
        count -= len(value)
    return b"".join(parts)


def client(ctx):
    own = identity(ctx["client_uid"], ctx)
    imports(ctx)
    from trader_domain import health_wire as wire

    baseline = fd_inventory(exclude=(ctx["ready_fd"],))
    request = wire.HealthRequest(v=1, request_id="kernel-peer", verb="health")
    offered = wire.encode_request(request)
    allowed = os.geteuid() in (0, 1002, 1003)
    response = b""
    denial = None
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
        peer.settimeout(ctx["plan"]["client_timeout_s"])
        peer.connect(str(ENDPOINT))
        remote = PEER.unpack(peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, PEER.size))
        assert remote == tuple(ctx["core_peer"])
        peer.sendall(offered)
        emit(
            {
                "event": "CLIENT_FRAME_QUEUED",
                "identity": own,
                "server_peer": list(remote),
                "frame_bytes": len(offered),
                "frame_sha256": hashlib.sha256(offered).hexdigest(),
                "connect_complete": True,
                "sendall_complete": True,
            },
            ctx["ready_fd"],
        )
        os.close(ctx["ready_fd"])
        if allowed:
            header = recv_exact(peer, wire.FRAME_HEADER_BYTES)
            response = header + recv_exact(peer, wire.frame_length(header))
            reply = wire.decode_reply(response)
            assert type(reply) is wire.HealthReply
            assert reply.request_id == "kernel-peer"
            assert reply.health.service_state == "RUNNING"
            assert reply.health.vault_state == "KEY_MISSING"
            assert reply.health.store_state == "UNVERIFIED"
            assert peer.recv(1) == b""
        else:
            try:
                response = peer.recv(1)
                assert response == b""
                denial = "EOF"
            except ConnectionResetError:
                denial = "ECONNRESET"
            assert not response
    after = fd_inventory()
    extras = {fd: target for fd, target in after.items() if baseline.get(fd) != target}
    assert extras == {}, ("owned descriptor leak", extras)
    return {
        "event": "CLIENT_ADMISSION_OBSERVATION",
        "identity": own,
        "server_peer": list(remote),
        "connect_complete": True,
        "sendall_complete": True,
        "offered_frame_sha256": hashlib.sha256(offered).hexdigest(),
        "offered_frame_bytes": len(offered),
        "response_bytes": len(response),
        "response_sha256": hashlib.sha256(response).hexdigest(),
        "denial": denial,
        "native_health_reply_decoded": allowed,
        "owned_fd_extras_after_close": extras,
        "wire_origin": origin(wire, "src/trader_domain/health_wire.py", ctx),
    }


def inventory():
    values = {}
    for path in sorted(SOURCE.rglob("*")):
        if path.is_symlink():
            raise Infra("private inventory symlink")
        if path.is_file():
            values[path.relative_to(SOURCE).as_posix()] = sha(path)
    return values


def ready_record(fd, seconds):
    if not select.select([fd], [], [], seconds)[0]:
        raise Infra("readiness timeout")
    value = os.read(fd, 65536)
    if not value:
        raise Infra("child closed readiness without a record")
    return json.loads(value)


def verify_child(record, process, uid):
    own = record["identity"]
    status = proc(process.pid)
    assert own["pid"] == process.pid == own["sid"] == own["pgid"]
    assert own["uid"] == uid and own["gid"] == uid and own["groups"] == [GID]
    assert [int(x) for x in status["Uid"].split()] == [uid] * 4
    assert [int(x) for x in status["Gid"].split()] == [uid] * 4
    assert [int(x) for x in status["Groups"].split()] == [GID]
    if uid:
        assert all(int(status[k], 16) == 0 for k in ("CapEff", "CapPrm", "CapInh", "CapAmb"))
    return status


def stop_owned(process, seconds):
    if process is None or process.poll() is not None:
        return []
    signals = []
    with suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGCONT)
    with suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGTERM)
        signals.append("SIGTERM")
    try:
        process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
            signals.append("SIGKILL")
        process.wait(timeout=seconds)
    return signals


def group_absent(pid):
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        return True
    return False


def root(plan_path):
    if sys.platform != "linux" or os.geteuid() != 0:
        raise Infra("official Linux container root only")
    if sys.version_info[:3] != (3, 14, 8):
        raise Infra("pinned runtime Python differs")
    if sys.flags.optimize != 0:
        raise Infra("assertion checking must be active")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    info = BASE.lstat()
    assert (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (0, 0, 0o700)
    assert any(
        line.split()[4] == str(BASE) and line.partition(" - ")[2].split()[0] == "tmpfs"
        for line in Path("/proc/self/mountinfo").read_text(encoding="ascii").splitlines()
    )
    assert not PRIVATE.exists() and not ENDPOINT.exists()
    assert (
        plan["client_uids"] == list(UIDS) and plan["core_uid"] == 1001 and plan["socket_gid"] == GID
    )
    for name, pin in plan["lock_pins"].items():
        assert sha(Path("/opt/locks") / name) == pin
    before = inventory()
    write(OUTPUT / "private-before.json", before)
    for name, pin in plan["manifest_files"].items():
        assert before.get(name) == pin
    PRIVATE.mkdir(mode=0o755)
    PRIVATE.chmod(0o755)
    copy = PRIVATE / "fixture.py"
    copy.write_bytes(Path(__file__).read_bytes())
    copy.chmod(0o444)
    assert sha(copy) == plan["fixture_sha256"]
    pidns = Path("/proc/self/ns/pid").stat().st_ino
    controller_fds = fd_inventory()
    cases = []
    all_pids = []
    try:
        os.chown(BASE, 1001, GID)
        BASE.chmod(0o750)
        for index, uid in enumerate(UIDS):
            assert not ENDPOINT.exists()
            folder = PRIVATE / str(index)
            folder.mkdir(mode=0o755)
            folder.chmod(0o755)
            core_r, core_w = os.pipe()
            client_r, client_w = os.pipe()
            ctx = {
                "plan": plan,
                "client_uid": uid,
                "pidns": pidns,
                "controller_pid": os.getpid(),
                "ready_fd": core_w,
                "core_peer": None,
            }
            context = folder / "core.json"
            write(context, ctx)
            context.chmod(0o444)
            handles = {
                name: (folder / name).open("xb", buffering=0)
                for name in ("core.stdout", "core.stderr", "client.stdout", "client.stderr")
            }
            for handle in handles.values():
                os.fchmod(handle.fileno(), 0o600)
            core_process = client_process = None
            core_ready = None
            raw = []
            cleanup = []
            cleanup_errors = []
            primary_failure = None
            env = {
                "PATH": "/opt/venv/bin:/usr/local/bin:/usr/bin:/bin",
                "HOME": str(PRIVATE),
                "LANG": "C.UTF-8",
                "LC_ALL": "C.UTF-8",
                "TZ": "UTC",
                "PYTHONUTF8": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            try:
                core_process = subprocess.Popen(
                    [sys.executable, "-I", "-B", str(copy), "core", str(context)],
                    stdin=subprocess.PIPE,
                    stdout=handles["core.stdout"],
                    stderr=handles["core.stderr"],
                    pass_fds=(core_w,),
                    start_new_session=True,
                    env=env,
                    cwd=PRIVATE,
                )
                os.close(core_w)
                core_w = -1
                core_ready = ready_record(core_r, plan["fixture_timeout_s"])
                os.close(core_r)
                core_r = -1
                assert core_ready["event"] == "CORE_LISTENING"
                core_kernel = verify_child(core_ready, core_process, 1001)
                assert core_ready["passive_profile_installed"] is True
                os.kill(core_process.pid, signal.SIGSTOP)
                from trader_domain.clock import SystemClock, NS_PER_S

                clock = SystemClock()
                deadline = clock.monotonic_ns() + plan["fixture_timeout_s"] * NS_PER_S
                while not proc(core_process.pid)["State"].startswith("T"):
                    if clock.monotonic_ns() >= deadline:
                        raise Infra("core native stop barrier timeout")
                    select.select([], [], [], 0.005)
                stopped = proc(core_process.pid)
                ctx.update({"ready_fd": client_w, "core_peer": [core_process.pid, 1001, 1001]})
                client_context = folder / "client.json"
                write(client_context, ctx)
                client_context.chmod(0o444)
                client_process = subprocess.Popen(
                    [sys.executable, "-I", "-B", str(copy), "client", str(client_context)],
                    stdin=subprocess.DEVNULL,
                    stdout=handles["client.stdout"],
                    stderr=handles["client.stderr"],
                    pass_fds=(client_w,),
                    start_new_session=True,
                    env=env,
                    cwd=PRIVATE,
                )
                os.close(client_w)
                client_w = -1
                client_ready = ready_record(client_r, plan["fixture_timeout_s"])
                os.close(client_r)
                client_r = -1
                assert client_ready["event"] == "CLIENT_FRAME_QUEUED"
                client_kernel = verify_child(client_ready, client_process, uid)
                assert (
                    client_ready["connect_complete"] is True
                    and client_ready["sendall_complete"] is True
                )
                os.kill(core_process.pid, signal.SIGCONT)
                client_process.wait(timeout=plan["fixture_timeout_s"])
                assert core_process.stdin is not None
                core_process.stdin.write(b"STOP\n")
                core_process.stdin.flush()
                core_process.wait(timeout=plan["fixture_timeout_s"])
            except BaseException as error:
                primary_failure = error
                raise
            finally:
                # Resume the owned Core before any other cleanup can wait or fail.
                try:
                    if core_process is not None:
                        with suppress(ProcessLookupError):
                            os.kill(core_process.pid, signal.SIGCONT)
                except BaseException as error:
                    cleanup_errors.append(("resume_core", error))
                for stage, child in (("client", client_process), ("core", core_process)):
                    try:
                        cleanup.extend(stop_owned(child, plan["fixture_timeout_s"]))
                    except BaseException as error:
                        cleanup_errors.append((stage, error))
                try:
                    if core_process is not None and core_process.stdin is not None:
                        core_process.stdin.close()
                    for handle in handles.values():
                        handle.close()
                    for fd in (core_r, core_w, client_r, client_w):
                        if fd >= 0:
                            with suppress(OSError):
                                os.close(fd)
                    for name in handles:
                        path = folder / name
                        size = path.stat().st_size
                        with path.open("rb") as stream:
                            data = stream.read(plan["child_log_cap_bytes"])
                        target = OUTPUT / f"{index}-{name}"
                        target.write_bytes(data)
                        raw.append(
                            {
                                "name": target.name,
                                "size": size,
                                "captured_bytes": len(data),
                                "sha256": sha(target),
                                "truncated": len(data) != size,
                            }
                        )
                    write(OUTPUT / f"{index}-raw-manifest.json", raw)
                    if ENDPOINT.exists() and core_ready is not None:
                        current = ENDPOINT.lstat()
                        bound = core_ready["socket"]
                        if (
                            (current.st_dev, current.st_ino) == (bound["dev"], bound["ino"])
                            and stat.S_ISSOCK(current.st_mode)
                            and current.st_uid == 1001
                        ):
                            ENDPOINT.unlink()
                except BaseException as error:
                    cleanup_errors.append(("capture_and_release", error))
                if cleanup_errors:
                    report = [
                        {"stage": stage, "exception": type(error).__name__}
                        for stage, error in cleanup_errors
                    ]
                    try:
                        write(OUTPUT / f"{index}-cleanup-errors.json", report)
                    except BaseException as error:
                        cleanup_errors.append(("cleanup_error_record", error))
                    if primary_failure is not None:
                        BaseException.add_note(
                            primary_failure,
                            "Owned fixture cleanup errors: "
                            + ", ".join(
                                stage + "=" + type(error).__name__
                                for stage, error in cleanup_errors
                            ),
                        )
                    else:
                        raise BaseExceptionGroup(
                            "owned fixture cleanup failures", [error for _, error in cleanup_errors]
                        )
            assert core_process is not None and client_process is not None
            assert core_process.returncode == client_process.returncode == 0
            assert cleanup == [] and not any(row["truncated"] for row in raw)
            assert group_absent(core_process.pid) and group_absent(client_process.pid)
            assert not (OUTPUT / f"{index}-core.stderr").read_bytes()
            assert not (OUTPUT / f"{index}-client.stderr").read_bytes()
            cv = json.loads((OUTPUT / f"{index}-core.stdout").read_text(encoding="utf-8"))
            uv = json.loads((OUTPUT / f"{index}-client.stdout").read_text(encoding="utf-8"))
            assert cv["peer"] == [client_process.pid, uid, uid]
            assert uv["server_peer"] == [core_process.pid, 1001, 1001]
            assert (
                cv["profile_installed"] is True
                and cv["observer_source_sha256"] == plan["fixture_sha256"]
            )
            assert cv["owned_fd_extras_after_close"] == uv["owned_fd_extras_after_close"] == {}
            assert not ENDPOINT.exists()
            all_pids.extend([core_process.pid, client_process.pid])
            cases.append(
                {
                    "uid": uid,
                    "core": cv,
                    "client": uv,
                    "core_kernel_ready": core_kernel,
                    "client_kernel_queued": client_kernel,
                    "core_stopped_before_send": stopped,
                    "scheduling_signals": ["SIGSTOP", "SIGCONT"],
                    "cleanup_signals": cleanup,
                    "exit_codes": {
                        "core": core_process.returncode,
                        "client": client_process.returncode,
                    },
                    "owned_sessions_gone": True,
                    "raw": raw,
                }
            )
        assert len(all_pids) == len(set(all_pids)) == 12
        assert fd_inventory() == controller_fds
        return {
            "status": "L8_GENUINE_PEER_MATRIX_PASS",
            "client_uids": list(UIDS),
            "core_uid": 1001,
            "socket_gid": GID,
            "cases": cases,
            "fixture_sha256": sha(copy),
            "same_pid_namespace_only": True,
            "forced_cleanup_signals": [],
            "actual_market_data_proven": False,
            "production_L8_phase6_or_router_accepted": False,
            "controller_pid": os.getpid(),
            "controller_uid": os.geteuid(),
            "controller_pidns": pidns,
            "python": sys.version,
            "python_executable": sys.executable,
            "flags": {
                "isolated": sys.flags.isolated,
                "utf8_mode": sys.flags.utf8_mode,
                "dont_write_bytecode": sys.dont_write_bytecode,
            },
            "environment": {
                key: os.environ.get(key)
                for key in ("LANG", "LC_ALL", "TZ", "PYTHONUTF8", "PATH", "HOME")
            },
            "controller_owned_fd_extras": {},
        }
    finally:
        os.chown(BASE, 0, 0)
        BASE.chmod(0o700)
        after = inventory()
        write(OUTPUT / "private-after.json", after)
        write(
            OUTPUT / "private-inventory-result.json",
            {"unchanged": before == after, "files": len(after)},
        )
        if before != after:
            raise Infra("full private source changed")


def main():
    try:
        if len(sys.argv) != 3:
            raise Infra("explicit role and context required")
        role, path = sys.argv[1], Path(sys.argv[2])
        if role == "root":
            sys.path[:0] = [str(SOURCE), str(SOURCE / "src")]
            result = root(path)
        else:
            ctx = json.loads(path.read_text(encoding="utf-8"))
            uid = 1001 if role == "core" else ctx["client_uid"]
            if role not in {"core", "client"}:
                raise Infra("unknown role")
            os.setgroups([GID])
            os.setgid(uid)
            os.setuid(uid)
            if sha(Path(__file__)) != ctx["plan"]["fixture_sha256"]:
                raise Infra("child helper changed")
            result = asyncio.run(core(ctx)) if role == "core" else client(ctx)
        emit(result)
        return 0
    except BaseException as error:
        traceback.print_exc(limit=12)
        emit({"status": "L8_GENUINE_PEER_FIXTURE_FAILURE", "exception": type(error).__name__})
        return 1 if isinstance(error, AssertionError) else 3


if __name__ == "__main__":
    raise SystemExit(main())
