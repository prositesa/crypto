"""L4 probe: transport facts on the Linux selector loop (scratch, not part of the tree).

Run inside the runner image through scripts/linux_gate.py:
    python -I scripts/linux_gate.py run --label L4-probe -- python -I /src/.cache/l4/probe.py [section...]
Everything is on 127.0.0.1; nothing leaves the container's loopback.
"""

import asyncio
import fcntl
import gc
import json
import os
import socket
import ssl
import statistics
import struct
import sys
import termios
import threading
import time
from pathlib import Path

sys.path.insert(0, "/work")

from websockets.asyncio.client import connect as ws_connect  # noqa: E402

from tests.contract.stream.loopback_kit import loopback, settings_for, run  # noqa: E402
from tests.contract.stream.scripted_server import (  # noqa: E402
    RawMode,
    RawWsServer,
    ScriptedWsServer,
    raw_frame,
    OP_TEXT,
)
from tests.contract.transport.tls_material import (  # noqa: E402
    loopback_names,
    make_ca,
    make_server_certificate,
)
from trader.adapters.base.transport import ws_transport  # noqa: E402
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402
from trader_domain.stream_seam import StreamDeadlines, StreamFault, StreamRoute, StreamTarget  # noqa: E402

OUT = {}


def emit(name, value):
    OUT[name] = value
    print(f"PROBE {name} {json.dumps(value, default=str)}", flush=True)


def closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def summary(values):
    values = sorted(values)
    return {
        "n": len(values),
        "min": round(values[0], 6),
        "median": round(statistics.median(values), 6),
        "max": round(values[-1], 6),
    }


# --- 0. environment -------------------------------------------------------------------------------


def section_env():
    def read(path):
        try:
            return Path(path).read_text(encoding="ascii").strip()
        except OSError as exc:
            return f"unreadable: {exc}"

    emit("uname", list(os.uname()))
    emit("python", sys.version)
    emit("openssl", ssl.OPENSSL_VERSION)
    loop = asyncio.new_event_loop()
    emit("loop_class", type(loop).__name__)
    loop.close()
    for name in (
        "/proc/sys/net/ipv4/tcp_rmem",
        "/proc/sys/net/ipv4/tcp_wmem",
        "/proc/sys/net/core/rmem_max",
        "/proc/sys/net/core/wmem_max",
        "/proc/sys/net/core/rmem_default",
        "/proc/sys/net/core/wmem_default",
        "/proc/sys/net/ipv4/tcp_moderate_rcvbuf",
        "/proc/sys/net/ipv4/tcp_adv_win_scale",
    ):
        emit("sysctl " + name, read(name))
    bundle = Path("/etc/ssl/certs/ca-certificates.crt")
    emit("bundle_exists", bundle.is_file())
    if bundle.is_file():
        t0 = time.perf_counter()
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_verify_locations(cafile=str(bundle))
        emit("bundle_load_s", round(time.perf_counter() - t0, 4))
        emit("bundle_stats", context.cert_store_stats())
        emit("bundle_size", bundle.stat().st_size)
    emit("default_verify_paths", ssl.get_default_verify_paths())


# --- A. refused connect timing --------------------------------------------------------------------


def section_refused():
    async def raw_refusals():
        loop = asyncio.get_running_loop()
        times = []
        kinds = set()
        for _ in range(20):
            port = closed_port()
            t0 = loop.time()
            try:
                transport, _ = await loop.create_connection(asyncio.Protocol, "127.0.0.1", port)
                transport.close()
                kinds.add("connected?!")
            except OSError as exc:
                kinds.add(f"{type(exc).__name__} errno={exc.errno}")
            times.append(loop.time() - t0)
        return summary(times), sorted(kinds)

    emit("refused_create_connection_127", run(raw_refusals()))

    async def transport_refusals(host):
        loop = asyncio.get_running_loop()
        times = []
        reasons = set()
        for _ in range(10):
            port = closed_port()
            origin = f"ws://{host}:{port}"
            transport = WebSocketStreamTransport(settings_for(origin), ManualClock(0))
            t0 = loop.time()
            try:
                await transport.connect(
                    StreamTarget(origin, StreamRoute.PUBLIC),
                    StreamDeadlines(connect_ms=8_000, close_ms=1_000),
                )
                reasons.add("connected?!")
            except StreamFault as fault:
                reasons.add(f"{fault.phase}/{fault.fault_class}/{fault.reason}")
            times.append(loop.time() - t0)
            await transport.aclose()
        return summary(times), sorted(reasons)

    emit("refused_ws_transport_127", run(transport_refusals("127.0.0.1")))
    infos = socket.getaddrinfo("localhost", 80, type=socket.SOCK_STREAM)
    emit("getaddrinfo_localhost", [(int(i[0]), int(i[1]), i[2], i[4][0]) for i in infos])
    try:
        emit("refused_ws_transport_localhost", run(transport_refusals("localhost")))
    except Exception as exc:  # noqa: BLE001
        emit("refused_ws_transport_localhost", f"error {exc!r}")


# --- B. FIN versus RST ----------------------------------------------------------------------------


def section_fin_rst():
    # B1: the scripted server aborts its transport (ScriptedPeer.abort, the suite's peer_kill_tcp).
    async def server_abort():
        reasons = []
        for _ in range(10):
            async with loopback() as kit:
                session = await kit.connect()
                kit.server.latest.abort()
                try:
                    await session.receive()
                    reasons.append("frame?!")
                except StreamFault as fault:
                    reasons.append(str(fault.reason))
        return {r: reasons.count(r) for r in set(reasons)}

    emit("server_transport_abort_client_sees", run(server_abort()))

    # B1b: the same through a plain asyncio server and a blocking client socket.
    def plain_abort(unread_on_server):
        result = {}

        async def main():
            loop = asyncio.get_running_loop()
            done = asyncio.Event()

            class P(asyncio.Protocol):
                def connection_made(self, transport):
                    self.t = transport
                    if unread_on_server:
                        transport.pause_reading()
                    loop.call_later(0.1, self.go)

                def go(self):
                    self.t.abort()
                    done.set()

                def data_received(self, data):
                    pass

            server = await loop.create_server(P, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]

            def client():
                c = socket.create_connection(("127.0.0.1", port))
                c.settimeout(3)
                if unread_on_server:
                    c.sendall(b"unread bytes")
                try:
                    data = c.recv(100)
                    result["client"] = "EOF (FIN)" if data == b"" else f"data {data!r}"
                except ConnectionResetError:
                    result["client"] = "ConnectionResetError (RST)"
                except OSError as exc:
                    result["client"] = f"{type(exc).__name__} {exc.errno}"
                c.close()

            thread = threading.Thread(target=client)
            thread.start()
            await done.wait()
            await asyncio.sleep(0.3)
            thread.join(5)
            server.close()
            await server.wait_closed()

        asyncio.run(main())
        return result

    emit("plain_transport_abort_nothing_unread", plain_abort(False))
    emit("plain_transport_abort_with_unread_data", plain_abort(True))

    # B2: SO_LINGER as two shorts (the Windows layout) and as two ints (the Linux layout).
    s = socket.socket()
    for layout in ("hh", "ii"):
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack(layout, 1, 0))
            emit(f"so_linger_{layout}", "accepted")
        except OSError as exc:
            emit(f"so_linger_{layout}", f"{type(exc).__name__} errno={exc.errno}")
    s.close()

    # B3: the raw reset server with the struct the Linux kernel accepts.
    original = struct.pack

    def linux_pack(fmt, *args):
        return original("ii" if fmt == "hh" else fmt, *args)

    async def reset_scenario(raw):
        async with loopback(ScriptedWsServer(), origin=raw.origin) as kit:
            session = await kit.connect(origin=raw.origin)
            first = (await session.receive()).text
            try:
                await session.receive()
                return first, "frame?!"
            except StreamFault as fault:
                return first, f"{fault.reason}/{fault.close_code}"

    outcomes = []
    struct.pack = linux_pack
    try:
        for _ in range(10):
            raw = RawWsServer(RawMode.RESET_AFTER_FRAME)
            raw.start()
            outcomes.append(run(reset_scenario(raw)))
            raw.join()
    finally:
        struct.pack = original
    emit("raw_reset_with_ii_linger", {str(o): outcomes.count(o) for o in set(outcomes)})

    # B4: the client aborts (session.abort): what does the server see?
    async def client_abort():
        seen = []
        for _ in range(10):
            async with loopback() as kit:
                session = await kit.connect()
                peer = kit.server.latest
                session.abort()
                await peer.wait_finished()
                end = peer.end
                seen.append(
                    "no exception"
                    if end is None
                    else f"{type(end).__name__} rcvd={end.rcvd} cause={type(end.__cause__).__name__}"
                )
        return {r: seen.count(r) for r in set(seen)}

    emit("client_session_abort_server_sees", run(client_abort()))

    # B5: client abort seen by a blocking raw server.
    def raw_server_sees_client_abort():
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        result = {}

        def serve():
            conn, _ = listener.accept()
            conn.settimeout(3)
            try:
                data = conn.recv(100)
                result["server"] = "EOF (FIN)" if data == b"" else f"data {data!r}"
            except ConnectionResetError:
                result["server"] = "ConnectionResetError (RST)"
            conn.close()

        thread = threading.Thread(target=serve)
        thread.start()

        async def main():
            loop = asyncio.get_running_loop()
            transport, _ = await loop.create_connection(asyncio.Protocol, "127.0.0.1", port)
            await asyncio.sleep(0.05)
            transport.abort()
            await asyncio.sleep(0.1)

        asyncio.run(main())
        thread.join(5)
        listener.close()
        return result

    emit("asyncio_client_abort_raw_server_sees", raw_server_sees_client_abort())


# --- C. loop turns --------------------------------------------------------------------------------


def make_tls(directory):
    ca = make_ca(directory, "probe")
    return make_server_certificate(directory, "probe", ca, loopback_names())


RACED_MODES = (False, True)
TURN_ROWS = True


def section_turns():
    tls_dir = Path("/scratch/l4-tls")
    tls_dir.mkdir(parents=True, exist_ok=True)
    material = make_tls(tls_dir)

    async def one(secure):
        loop = asyncio.get_running_loop()
        turn = 0
        marks = {}

        def tick():
            nonlocal turn
            turn += 1
            loop.call_soon(tick)

        real_sock_connect = loop.sock_connect

        async def sock_connect(sock, address):
            await real_sock_connect(sock, address)
            marks.setdefault("tcp_connected", turn)

        loop.sock_connect = sock_connect

        def accept(connection, request):
            marks.setdefault("server_got_request", turn)
            return None

        server = ScriptedWsServer(tls=material if secure else None, script=accept)
        options = {"trust_anchor_file": material.ca_file} if secure else {}
        async with loopback(server, **options) as kit:
            loop.call_soon(tick)
            await asyncio.sleep(0)
            start = turn
            session = await kit.connect()
            marks["connect_returned"] = turn
            await session.close()
        return {k: v - start for k, v in marks.items()}

    for secure in ((False, True) if TURN_ROWS else ()):
        rows = [run(one(secure)) for _ in range(20)]
        keys = sorted({k for r in rows for k in r})
        emit(
            f"turns_{'wss' if secure else 'ws'}",
            {k: sorted({r.get(k) for r in rows}, key=lambda v: (v is None, v)) for k in keys},
        )

    # The cancel suite: what each cancel turn hits, and leaks with a raced connect (the pre-fix).
    async def cancel_at(turns, secure, raced):
        server = ScriptedWsServer(tls=material if secure else None)
        options = {"trust_anchor_file": material.ca_file} if secure else {}
        async with loopback(server, **options) as kit:
            task = asyncio.create_task(kit.connect())
            for _ in range(turns):
                await asyncio.sleep(0)
            task.cancel()
            try:
                session = await task
                outcome = "connected"
                await session.close()
            except asyncio.CancelledError:
                outcome = "cancelled"
            await asyncio.sleep(0.1)
            for _ in range(150):
                if not server.open_connections:
                    break
                await asyncio.sleep(0.02)
            leaked = server.open_connections
            return outcome, len(server.requests), leaked

    original_connect = ws_transport._NoRedirectConnect

    for raced in RACED_MODES:
        if raced:
            # The pre-fix connect: asyncio's happy-eyeballs race (any delay engages staggered_race).
            class Raced(ws_transport._NoRedirectConnect):
                def __init__(self, *args, **kwargs):
                    kwargs["happy_eyeballs_delay"] = 0.25
                    super().__init__(*args, **kwargs)

            ws_transport._NoRedirectConnect = Raced
        try:
            for secure in (False, True):
                table = {}
                for turns in range(16):
                    results = []
                    for _ in range(3):
                        with_warnings = []
                        import warnings

                        with warnings.catch_warnings(record=True) as caught:
                            warnings.simplefilter("always")
                            try:
                                results.append(run(cancel_at(turns, secure, raced)))
                            except Exception as exc:  # noqa: BLE001
                                results.append(("error", type(exc).__name__))
                            gc.collect()
                            with_warnings = [str(w.category.__name__) for w in caught]
                        if with_warnings:
                            results[-1] = (*results[-1], sorted(set(with_warnings)))
                    table[turns] = results
                emit(f"cancel_{'raced' if raced else 'sequential'}_{'wss' if secure else 'ws'}", table)
        finally:
            ws_transport._NoRedirectConnect = original_connect


# --- D. TCP_NODELAY -------------------------------------------------------------------------------


def section_nodelay():
    async def main():
        server = ScriptedWsServer()
        await server.start()
        results = {}
        try:
            for host in ("127.0.0.1", "localhost"):
                for proto in (None, 6):
                    kwargs = {} if proto is None else {"proto": proto}
                    connection = await ws_connect(
                        f"ws://{host}:{server.port}/x",
                        proxy=None,
                        happy_eyeballs_delay=None,
                        family=socket.AF_INET,
                        **kwargs,
                    )
                    sock = connection.transport.get_extra_info("socket")
                    results[f"{host} proto={proto}"] = {
                        "nodelay": sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY),
                        "sock_proto": sock.proto,
                    }
                    await connection.close()
        finally:
            await server.stop()
        return results

    emit("tcp_nodelay", run(main()))


# --- E. stalled consumer --------------------------------------------------------------------------


def ioctl_int(sock, request):
    buf = fcntl.ioctl(sock.fileno(), request, b"\0\0\0\0")
    return struct.unpack("i", buf)[0]


def section_stall():
    SIXTEEN_KIB = 16 * 1024

    async def stall(frames, server_sndbuf=None, client_rcvbuf=None):
        async with loopback() as kit:
            session = await kit.connect()
            peer = kit.server.latest
            server_sock = peer.connection.transport.get_extra_info("socket")
            client_sock = session._connection.transport.get_extra_info("socket")
            if server_sndbuf is not None:
                server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, server_sndbuf)
            if client_rcvbuf is not None:
                client_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, client_rcvbuf)
            sent = 0

            async def blast():
                nonlocal sent
                for number in range(frames):
                    await peer.send_text(f"{number:06d}" + "x" * (SIXTEEN_KIB - 6))
                    sent += 1

            blaster = asyncio.create_task(blast())
            previous, steady = sent, 0
            for _ in range(100):
                await asyncio.sleep(0.1)
                steady = steady + 1 if sent == previous else 0
                previous = sent
                if steady >= 3:
                    break
            assembler = session._connection.recv_messages
            facts = {
                "frames": frames,
                "server_sndbuf_set": server_sndbuf,
                "client_rcvbuf_set": client_rcvbuf,
                "blocked_at": sent,
                "blocked_bytes": sent * SIXTEEN_KIB,
                "blaster_done": blaster.done(),
                "library_queue_frames": len(assembler.frames),
                "library_paused": assembler.paused,
                "client_SO_RCVBUF": client_sock.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF),
                "client_SIOCINQ": ioctl_int(client_sock, termios.FIONREAD),
                "server_SO_SNDBUF": server_sock.getsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF),
                "server_SIOCOUTQ": ioctl_int(server_sock, termios.TIOCOUTQ),
                "server_transport_buffer": peer.connection.transport.get_write_buffer_size(),
            }
            t0 = asyncio.get_running_loop().time()
            got = [(await session.receive()).text[:6] for _ in range(frames)]
            await blaster
            facts["drain_s"] = round(asyncio.get_running_loop().time() - t0, 3)
            facts["in_order"] = got == [f"{n:06d}" for n in range(frames)]
            return facts

    for frames, sndbuf, rcvbuf in (
        (200, None, None),
        (1000, None, None),
        (2000, None, None),
        (200, 65536, None),
        (400, 65536, None),
        (200, 65536, 65536),
        (400, 65536, 65536),
    ):
        try:
            emit(f"stall_{frames}_{sndbuf}_{rcvbuf}", run(stall(frames, sndbuf, rcvbuf)))
        except Exception as exc:  # noqa: BLE001
            emit(f"stall_{frames}_{sndbuf}_{rcvbuf}", f"error {exc!r}")


# --- F. send_control against a peer that stops reading ---------------------------------------------


def section_send_block():
    async def main():
        async with loopback() as kit:
            session = await kit.connect()
            peer = kit.server.latest
            peer.connection.transport.pause_reading()
            connection = session._connection
            message = "x" * 1000
            total = 0
            while True:
                try:
                    async with asyncio.timeout(0.5):
                        await connection.send(message)
                except TimeoutError:
                    break
                total += len(message)
                if total > 64 * 1024 * 1024:
                    break
            peer.connection.transport.resume_reading()
            session.abort()
            return {"bytes_before_send_blocked": total}

    emit("send_control_blocks_after", run(main()))


# --- G. ping flood --------------------------------------------------------------------------------


def section_ping_flood():
    async def main():
        async with loopback() as kit:
            session = await kit.connect()
            peer = kit.server.latest
            loop = asyncio.get_running_loop()
            lag = 0.0
            stop = False

            async def ticker():
                nonlocal lag
                while not stop:
                    t0 = loop.time()
                    await asyncio.sleep(0.01)
                    lag = max(lag, loop.time() - t0 - 0.01)

            tick_task = asyncio.create_task(ticker())
            await asyncio.sleep(0.1)
            flood = bytes([0x89, 0x00]) * 200_000
            peer.write_raw(flood)
            peer.write_raw(raw_frame(OP_TEXT, b"after"))
            frame = await session.receive()
            await asyncio.sleep(0.2)
            stop = True
            await tick_task
            return {"max_loop_lag_s": round(lag, 3), "frame": frame.text}

    emit("ping_flood", run(main()))


SECTIONS = {
    "env": section_env,
    "refused": section_refused,
    "finrst": section_fin_rst,
    "turns": section_turns,
    "raced": lambda: (globals().update(RACED_MODES=(True,), TURN_ROWS=False), section_turns()),
    "nodelay": section_nodelay,
    "stall": section_stall,
    "send": section_send_block,
    "ping": section_ping_flood,
}

if __name__ == "__main__":
    names = sys.argv[1:] or list(SECTIONS)
    for name in names:
        print(f"===== section {name}", flush=True)
        try:
            SECTIONS[name]()
        except Exception as exc:  # noqa: BLE001
            import traceback

            traceback.print_exc()
            emit(f"section_{name}_error", repr(exc))
