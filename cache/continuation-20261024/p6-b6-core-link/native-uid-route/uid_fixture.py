"""Supplemental ROOT private-container fixture: genuine core1001 and runner1134.

Never run on the host/router. No vendor CLI, account, prompt, attestation, fake
peer or private client-state mutation. Ordinary30 tests remain separate. The
fixed synthetic HELLO and InstallEvent below are protocol test data only.
"""

from __future__ import annotations
import asyncio
import hashlib
import json
import os
import select
import socket
import stat
import struct
import subprocess
import sys
import traceback
from contextlib import suppress
from pathlib import Path
from typing import Any

SOURCE = Path("/work")
BASE = Path("/run/brain")
PRIVATE = BASE / ".b6-link-fixture"
ENDPOINT = BASE / "core-link.sock"
OUTPUT = Path("/uid-output")
CREDENTIALS = struct.Struct("3i")
CASES = (
    "EXACT_ECHO_APPLICATION_AND_CANCEL",
    "MISMATCHED_ECHO",
    "APPLICATION_BEFORE_ACK",
    "LATE_HELLO",
    "mixed_direction_rate",
)
sys.dont_write_bytecode = True


class FixtureInfra(RuntimeError):
    pass


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def emit(value, fd=1, *, atomic=False):
    data = (json.dumps(value, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")
    if atomic:
        if len(data) > os.fpathconf(fd, "PC_PIPE_BUF") or os.write(fd, data) != len(
            data
        ):
            raise FixtureInfra("fixture ready record exceeds atomic bound/incomplete")
    else:
        offset = 0
        while offset < len(data):
            written = os.write(fd, data[offset:])
            if written <= 0:
                raise FixtureInfra("fixture output write incomplete")
            offset += written


def proc(pid):
    result = {}
    for line in Path(f"/proc/{pid}/status").read_text(encoding="ascii").splitlines():
        key, _, value = line.partition(":")
        if key in {"Uid", "Gid", "Groups", "CapEff", "CapPrm", "CapInh", "CapAmb"}:
            result[key] = value.strip()
    return result


def identity(uid, namespace):
    status = proc(os.getpid())
    if (
        os.getresuid() != (uid, uid, uid)
        or os.getresgid() != (uid, uid, uid)
        or os.getgroups()
        or Path("/proc/self/ns/pid").stat().st_ino != namespace
        or any(
            int(status.get(key, "-1"), 16) != 0
            for key in ("CapEff", "CapPrm", "CapInh", "CapAmb")
        )
    ):
        raise FixtureInfra("actual UID/GID/groups/capabilities/PID namespace differ")
    return {
        "pid": os.getpid(),
        "uid": uid,
        "gid": uid,
        "groups": [],
        "status": status,
        "pidns": namespace,
    }


def imports(ctx):
    for relative, wanted in ctx["plan"]["source_files"].items():
        if sha(SOURCE / relative) != wanted:
            raise FixtureInfra("frozen private product source differs")
    sys.path[:0] = [str(SOURCE), str(SOURCE / "src")]


def origin(module, relative, ctx):
    path = Path(module.__file__).resolve(strict=True)
    if (
        path != (SOURCE / relative).resolve(strict=True)
        or sha(path) != ctx["plan"]["source_files"][relative]
    ):
        raise FixtureInfra("actual module origin differs")
    return {"path": str(path), "sha256": sha(path)}


def hello(ctx, wire, catalog):
    return wire.RunnerHello(
        provider_id=catalog.ProviderId.GROK_CLI,
        cli_version="1.0.52",
        tree_sha256=ctx["code_sha256"],
        start_nonce=f"{ctx['index'] + 1:032x}",
    )


async def frame(reader, wire, seconds):
    async with asyncio.timeout(seconds):
        header = await reader.readexactly(wire.FRAME_HEADER_BYTES)
        return header + await reader.readexactly(wire.frame_length(header))


async def core(ctx):
    own = identity(1001, ctx["pidns"])
    imports(ctx)
    from trader_domain import brain_wire as wire, brain_catalog as catalog, brain_ids

    origins = {"wire": origin(wire, "src/trader_domain/brain_wire.py", ctx)}
    expected = wire.encode_frame(
        wire.LinkFrame(wire.LinkVerb.HELLO, hello(ctx, wire, catalog))
    )
    cycle = brain_ids.cycle_id_of(1_792_000_800_000)
    request = brain_ids.request_id_of(
        cycle, catalog.Role.FINAL, catalog.ProviderId.GROK_CLI, 0
    )
    cancel = wire.encode_frame(
        wire.LinkFrame(wire.LinkVerb.CALL_CANCEL, wire.CallCancel(request_id=request))
    )
    seconds = ctx["plan"]["fixture_timeout_ms"] / 1000
    done = asyncio.Event()
    result = {}
    errors = []

    async def accept(reader, writer):
        try:
            peer = CREDENTIALS.unpack(
                writer.get_extra_info("socket").getsockopt(
                    socket.SOL_SOCKET, socket.SO_PEERCRED, CREDENTIALS.size
                )
            )
            if peer[0] <= 0 or peer[1:] != (1134, 1134):
                raise FixtureInfra(
                    "actual runner credentials differ in controlled sameNS fixture"
                )
            raw = await frame(reader, wire, seconds)
            decoded = wire.decode_frame(raw, accept=wire.LINK_VERBS_TO_CORE)
            assert decoded.verb is wire.LinkVerb.HELLO
            assert raw == expected, (
                "core fixture HELLO differs from its explicit expected context"
            )
            result.update(
                {"peer": list(peer), "hello_sha256": hashlib.sha256(raw).hexdigest()}
            )
            case = ctx["case"]
            if case == "MISMATCHED_ECHO":
                bad = hello(ctx, wire, catalog).model_copy(
                    update={"start_nonce": "f" * 32}
                )
                writer.write(
                    wire.encode_frame(wire.LinkFrame(wire.LinkVerb.HELLO, bad))
                )
            elif case == "APPLICATION_BEFORE_ACK":
                writer.write(cancel)
            elif case == "LATE_HELLO":
                writer.write(expected + expected)
            elif case == "mixed_direction_rate":
                writer.write(expected)
            else:
                writer.write(expected + cancel)
            await writer.drain()
            if case == "mixed_direction_rate":
                for _ in range(4):
                    app = wire.decode_frame(
                        await frame(reader, wire, seconds),
                        accept=wire.LINK_VERBS_TO_CORE,
                    )
                    assert app.verb is wire.LinkVerb.INSTALL_EVENT
                    assert app.body.provider_id is catalog.ProviderId.GROK_CLI
                    assert app.body.tree_sha256 == ctx["code_sha256"]
                    writer.write(cancel)
                    await writer.drain()
                result["known_frames_before_probe"] = 10
                result["application_received"] = 4
                result["application_sent"] = 4
                async with asyncio.timeout(seconds):
                    extra = await reader.read()
                result["extra_runner_bytes_after_ten"] = len(extra)
                result["extra_runner_sha256"] = hashlib.sha256(extra).hexdigest()
                result["actual_eof"] = True
            elif case == "EXACT_ECHO_APPLICATION_AND_CANCEL":
                app = wire.decode_frame(
                    await frame(reader, wire, seconds), accept=wire.LINK_VERBS_TO_CORE
                )
                assert app.verb is wire.LinkVerb.INSTALL_EVENT
                assert app.body.provider_id is catalog.ProviderId.GROK_CLI
                assert app.body.tree_sha256 == ctx["code_sha256"]
                result["application_received"] = (
                    "install.event synthetic fixture metadata only"
                )
            if case != "mixed_direction_rate":
                async with asyncio.timeout(seconds):
                    assert await reader.read(1) == b"", (
                        "unexpected extra runner bytes/retry"
                    )
                result["actual_eof"] = True
        except BaseException as error:
            errors.append(error)
        finally:
            closed = False
            try:
                writer.close()
                async with asyncio.timeout(seconds):
                    await writer.wait_closed()
                closed = True
            except BaseException as error:
                errors.append(error)
            finally:
                if not closed:
                    writer.transport.abort()
                done.set()

    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        listener.bind(str(ENDPOINT))
        ENDPOINT.chmod(0o666)
        listener.listen()
        listener.setblocking(False)
        emit({"event": "READY", "identity": own}, ctx["ready_fd"], atomic=True)
        os.close(ctx["ready_fd"])
        if sys.stdin.buffer.read(1) != b"G":
            raise FixtureInfra("fixture GO absent")
        server = await asyncio.start_unix_server(accept, sock=listener)
        async with server:
            async with asyncio.timeout(seconds):
                await done.wait()
        if errors:
            raise errors[0]
        return {
            "event": "CORE_RESULT",
            "identity": own,
            "case": ctx["case"],
            "observed": result,
            "origins": origins,
        }
    finally:
        listener.close()


async def runner(ctx):
    own = identity(1134, ctx["pidns"])
    imports(ctx)
    from trader_domain import (
        brain_wire as wire,
        brain_catalog as catalog,
        brain_ids,
        clock,
    )
    from trader_harness.supervisor import link

    origins = {
        "link": origin(link, "src/trader_harness/supervisor/link.py", ctx),
        "wire": origin(wire, "src/trader_domain/brain_wire.py", ctx),
    }
    native_clock = clock.SystemClock()

    class FixedWindowClock:
        # Explicit trusted fixture clock for the rate window ONLY. Kernel
        # credentials and asyncio wall-time deadlines are never replaced.
        def now_utc_ns(self):
            return native_clock.now_utc_ns()

        def now_utc(self):
            return native_clock.now_utc()

        def monotonic_ns(self):
            return 0

    rate_clock = (
        FixedWindowClock() if ctx["case"] == "mixed_direction_rate" else native_clock
    )
    client = link.BrainLinkClient(
        hello(ctx, wire, catalog),
        rate_clock,
        frame_timeout_ms=ctx["plan"]["fixture_timeout_ms"],
        endpoint=ENDPOINT,
    )
    case = ctx["case"]
    result = {
        "event": "RUNNER_RESULT",
        "identity": own,
        "case": case,
        "origins": origins,
        "clock_mode": "fixed-monotonic0-window-only"
        if case == "mixed_direction_rate"
        else "actualSystemClock",
    }
    try:
        if case == "mixed_direction_rate":
            await client.connect()
            assert client.acknowledged
            result["actual_acknowledged"] = True
            cycle = brain_ids.cycle_id_of(1_792_000_800_000)
            rid = brain_ids.request_id_of(
                cycle, catalog.Role.FINAL, catalog.ProviderId.GROK_CLI, 0
            )
            event = wire.LinkFrame(
                wire.LinkVerb.INSTALL_EVENT,
                wire.InstallEvent(
                    provider_id=catalog.ProviderId.GROK_CLI,
                    cli_version="1.0.52",
                    tree_sha256=ctx["code_sha256"],
                    observed_utc_ns=native_clock.now_utc_ns(),
                ),
            )
            for _ in range(4):
                await client.send(event)
                item = await client.receive()
                assert (
                    item.verb is wire.LinkVerb.CALL_CANCEL
                    and item.body.request_id == rid
                )
            result["known_frames_before_probe"] = 10
            try:
                await client.send(event)
            except link.LinkRefusedError:
                result["mixed_direction_11th_refused"] = True
            else:
                raise AssertionError(
                    "mixed 11th frame escaped combined ten-per-runner cap"
                )
            assert not client.acknowledged
        elif case in {"MISMATCHED_ECHO", "APPLICATION_BEFORE_ACK"}:
            try:
                await client.connect()
            except link.LinkRefusedError:
                result["connect_refused"] = True
            else:
                raise AssertionError("invalid ACK opened actual public client")
            assert not client.acknowledged
        else:
            await client.connect()
            assert client.acknowledged
            result["actual_acknowledged"] = True
            if case == "LATE_HELLO":
                try:
                    await client.receive()
                except link.LinkRefusedError:
                    result["late_hello_refused"] = True
                else:
                    raise AssertionError(
                        "late HELLO was accepted as an application frame"
                    )
                assert not client.acknowledged
            else:
                item = await client.receive()
                cycle = brain_ids.cycle_id_of(1_792_000_800_000)
                rid = brain_ids.request_id_of(
                    cycle, catalog.Role.FINAL, catalog.ProviderId.GROK_CLI, 0
                )
                assert (
                    item.verb is wire.LinkVerb.CALL_CANCEL
                    and item.body.request_id == rid
                )
                await client.send(
                    wire.LinkFrame(
                        wire.LinkVerb.INSTALL_EVENT,
                        wire.InstallEvent(
                            provider_id=catalog.ProviderId.GROK_CLI,
                            cli_version="1.0.52",
                            tree_sha256=ctx["code_sha256"],
                            observed_utc_ns=native_clock.now_utc_ns(),
                        ),
                    )
                )
                pending = asyncio.create_task(client.receive())
                await asyncio.sleep(0)
                pending.cancel()
                try:
                    await pending
                except asyncio.CancelledError:
                    result["public_receive_cancel_propagated"] = True
                else:
                    raise AssertionError("public receive swallowed cancellation")
                assert not client.acknowledged
        result["final_acknowledged"] = client.acknowledged
        return result
    finally:
        await client.aclose()


def full_inventory():
    result = {}
    for path in sorted(SOURCE.rglob("*")):
        if path.is_symlink():
            raise FixtureInfra("private source symlink unsupported")
        if path.is_file():
            result[path.relative_to(SOURCE).as_posix()] = sha(path)
    return result


def stop_owned(process, seconds):
    if process.poll() is not None:
        return False
    process.terminate()
    try:
        process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=seconds)
    return True


def root(plan_path):
    if os.geteuid() != 0:
        raise FixtureInfra("container ROOT fixture only")
    plan = json.loads(plan_path.read_text())
    status = BASE.lstat()
    if (status.st_uid, status.st_gid, stat.S_IMODE(status.st_mode)) != (0, 0, 0o700):
        raise FixtureInfra("bounded private tmpfs must initially be root0700")
    if not any(
        line.split()[4] == str(BASE) and line.partition(" - ")[2].split()[0] == "tmpfs"
        for line in Path("/proc/self/mountinfo").read_text().splitlines()
    ):
        raise FixtureInfra("required private bounded tmpfs missing")
    if PRIVATE.exists() or ENDPOINT.exists():
        raise FixtureInfra("fresh fixture paths required")
    for name, wanted in plan["lock_pins"].items():
        if sha(Path("/opt/locks") / name) != wanted:
            raise FixtureInfra("runtime lock differs")
    before = full_inventory()
    write(OUTPUT / "private-before.json", before)
    PRIVATE.mkdir(mode=0o755)
    PRIVATE.chmod(0o755)
    copy = PRIVATE / "fixture.py"
    copy.write_bytes(Path(__file__).read_bytes())
    copy.chmod(0o444)
    if sha(copy) != plan["fixture_sha256"]:
        raise FixtureInfra("fixture code differs")
    namespace = Path("/proc/self/ns/pid").stat().st_ino
    seconds = plan["fixture_timeout_ms"] / 1000
    observed = []
    forced = False
    try:
        selected = plan["selected_controls"]
        if (
            type(selected) is not list
            or not selected
            or len(set(selected)) != len(selected)
            or any(case not in CASES for case in selected)
        ):
            raise FixtureInfra("exact known selected controls required")
        for index, case in enumerate(selected):
            folder = PRIVATE / str(index)
            folder.mkdir(mode=0o755)
            folder.chmod(0o755)
            ready_r, ready_w = os.pipe()
            ctx = {
                "case": case,
                "index": index,
                "plan": plan,
                "pidns": namespace,
                "code_sha256": sha(copy),
                "ready_fd": ready_w,
            }
            context = folder / "context.json"
            write(context, ctx)
            context.chmod(0o444)
            handles = {
                name: (folder / name).open("xb", buffering=0)
                for name in (
                    "core.stdout",
                    "core.stderr",
                    "runner.stdout",
                    "runner.stderr",
                )
            }
            for stream in handles.values():
                os.fchmod(stream.fileno(), 0o600)
            core_process = None
            runner_process = None
            try:
                os.chown(BASE, 1001, 1001)
                BASE.chmod(0o755)
                env = {
                    "PATH": "/opt/venv/bin:/usr/local/bin:/usr/bin:/bin",
                    "HOME": str(PRIVATE),
                    "LANG": "C.UTF-8",
                    "TZ": "UTC",
                }
                core_process = subprocess.Popen(
                    [
                        sys.executable,
                        "-I",
                        "-X",
                        "utf8",
                        str(copy),
                        "core",
                        str(context),
                    ],
                    stdin=subprocess.PIPE,
                    stdout=handles["core.stdout"],
                    stderr=handles["core.stderr"],
                    pass_fds=(ready_w,),
                    user=1001,
                    group=1001,
                    extra_groups=[],
                    env=env,
                    cwd=PRIVATE,
                )
                os.close(ready_w)
                ready_w = -1
                if not select.select([ready_r], [], [], seconds)[0]:
                    raise FixtureInfra("core readiness timeout")
                ready = os.read(ready_r, 65536)
                os.close(ready_r)
                ready_r = -1
                ready_value = json.loads(ready)
                if (
                    ready_value["event"] != "READY"
                    or ready_value["identity"]["pid"] != core_process.pid
                ):
                    raise FixtureInfra("native core PID/ready differs")
                kernel = proc(core_process.pid)
                for field in ("Uid", "Gid"):
                    assert [int(v) for v in kernel[field].split()] == [1001] * 4
                assert kernel["Groups"] == ""
                assert all(
                    int(kernel[key], 16) == 0
                    for key in ("CapEff", "CapPrm", "CapInh", "CapAmb")
                )
                write(
                    OUTPUT / f"{index}-core-ready-kernel.json",
                    {"ready": ready_value, "kernel": kernel},
                )
                assert core_process.stdin is not None
                core_process.stdin.write(b"G")
                core_process.stdin.flush()
                runner_process = subprocess.Popen(
                    [
                        sys.executable,
                        "-I",
                        "-X",
                        "utf8",
                        str(copy),
                        "runner",
                        str(context),
                    ],
                    stdout=handles["runner.stdout"],
                    stderr=handles["runner.stderr"],
                    user=1134,
                    group=1134,
                    extra_groups=[],
                    env=env,
                    cwd=PRIVATE,
                )
                runner_process.wait(timeout=seconds)
                core_process.wait(timeout=seconds)
            finally:
                for child in (runner_process, core_process):
                    if child is not None:
                        forced = stop_owned(child, seconds) or forced
                for stream in handles.values():
                    stream.close()
                for fd in (ready_r, ready_w):
                    if fd >= 0:
                        with suppress(OSError):
                            os.close(fd)
                if core_process is not None and core_process.stdin is not None:
                    core_process.stdin.close()
                os.chown(BASE, 0, 0)
                BASE.chmod(0o700)
                if ENDPOINT.exists():
                    if not stat.S_ISSOCK(ENDPOINT.lstat().st_mode):
                        raise FixtureInfra("owned socket type changed")
                    ENDPOINT.unlink()
                raw = []
                for name in handles:
                    original = folder / name
                    cap = plan["child_log_cap_bytes"]
                    size = original.stat().st_size
                    with original.open("rb") as stream:
                        data = stream.read(cap)
                    target = OUTPUT / f"{index}-{name}"
                    target.write_bytes(data)
                    raw.append(
                        {
                            "path": target.name,
                            "size": size,
                            "captured_bytes": len(data),
                            "sha256": sha(target),
                            "truncated": size > cap,
                        }
                    )
                write(OUTPUT / f"{index}-raw-manifest.json", raw)
            if forced or any(row["truncated"] for row in raw):
                raise FixtureInfra("forced cleanup/truncated raw; zero credit")
            if core_process is None or runner_process is None:
                raise FixtureInfra("child startup incomplete; raw retained")
            if core_process.returncode or runner_process.returncode:
                if core_process.returncode == 0 and runner_process.returncode == 1:
                    raise AssertionError(
                        "controlled public-client assertion failed; child raw retained"
                    )
                raise FixtureInfra("child nonzero; complete bounded raw retained")
            if (OUTPUT / f"{index}-core.stderr").read_bytes() or (
                OUTPUT / f"{index}-runner.stderr"
            ).read_bytes():
                raise FixtureInfra("child stderr nonempty; raw retained")
            core_value = json.loads((OUTPUT / f"{index}-core.stdout").read_text())
            runner_value = json.loads((OUTPUT / f"{index}-runner.stdout").read_text())
            assert core_value["observed"]["peer"] == [runner_process.pid, 1134, 1134]
            assert core_value["identity"]["pid"] == core_process.pid
            assert runner_value["identity"]["pid"] == runner_process.pid
            if case == "mixed_direction_rate":
                assert core_value["observed"]["known_frames_before_probe"] == 10
                assert core_value["observed"]["extra_runner_bytes_after_ten"] == 0
                assert runner_value["mixed_direction_11th_refused"] is True
            observed.append(
                {"case": case, "core": core_value, "runner": runner_value, "raw": raw}
            )
        return {
            "status": "B6_CORE_UID_ROUTE_PASS",
            "controls": selected,
            "cases": observed,
            "fixture_sha256": sha(copy),
            "production_startup_core_B6_P6_Router_accepted": False,
        }
    finally:
        os.chown(BASE, 0, 0)
        BASE.chmod(0o700)
        after = full_inventory()
        write(OUTPUT / "private-after.json", after)
        write(
            OUTPUT / "private-inventory-result.json",
            {"unchanged": before == after, "files": len(after)},
        )
        if before != after:
            raise FixtureInfra("full private source inventory changed")


def main():
    try:
        if len(sys.argv) != 3:
            raise FixtureInfra("expected explicitrole and context/plan")
        role, path = sys.argv[1], Path(sys.argv[2])
        if role == "root":
            value = root(path)
        else:
            ctx = json.loads(path.read_text())
            if sha(Path(__file__)) != ctx["code_sha256"]:
                raise FixtureInfra("child helper differs")
            if role not in {"core", "runner"}:
                raise FixtureInfra("unknown child role")
            value = asyncio.run(core(ctx) if role == "core" else runner(ctx))
        emit(value)
        return 0
    except BaseException as error:
        traceback.print_exc(limit=20)
        emit(
            {
                "status": "B6_UID_FIXTURE_INFRA_OR_ASSERTION",
                "exception": type(error).__name__,
            }
        )
        return 1 if isinstance(error, AssertionError) else 3


if __name__ == "__main__":
    raise SystemExit(main())
