"""Adversary harness (review copy only, scratch). Not part of the product tree."""
import asyncio
import ctypes
import gc
import logging
import socket
import sys
import tempfile
import warnings
from pathlib import Path

WORK = Path(__file__).resolve().parent.parent
for p in (str(WORK), str(WORK / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from tests.contract.stream.loopback_kit import (  # noqa: E402
    LOOPBACK_DEADLINES, LONG_CLOSE_DEADLINES, SHORT_CLOSE_DEADLINES, SHORT_CONNECT_DEADLINES,
    loopback, settings_for, subscribe, transport_closing,
)
from tests.contract.stream.scripted_server import (  # noqa: E402
    OP_TEXT, OP_CONT, OP_PING, OP_CLOSE, OP_BINARY, RawMode, RawWsServer, ScriptedWsServer, raw_frame,
)
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402
from trader_domain.stream_seam import (  # noqa: E402
    StreamClosedError, StreamDeadlines, StreamFault, StreamRefusedError, StreamRoute, StreamTarget,
)


def handle_count() -> int:
    count = ctypes.c_ulong(0)
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.GetProcessHandleCount(ctypes.c_void_p(k32.GetCurrentProcess()), ctypes.byref(count))
    return count.value


def live_sockets() -> int:
    n = 0
    for o in gc.get_objects():
        try:
            if isinstance(o, socket.socket) and o.fileno() != -1:
                n += 1
        except Exception:
            pass
    return n


def open_transports() -> int:
    """Proactor / SSL transports that are not closed (psutil-free)."""
    import asyncio.proactor_events as pe
    n = 0
    for o in gc.get_objects():
        try:
            if isinstance(o, pe._ProactorBasePipeTransport) and getattr(o, "_sock", None) is not None:
                n += 1
        except Exception:
            pass
    return n


def run_isolated(factory, *, debug: bool = True, name: str = "") -> dict:
    unraisables: list[str] = []
    old_hook = sys.unraisablehook

    def hook(u):  # noqa: ANN001
        unraisables.append(f"{u.exc_type.__name__}: {u.exc_value} in {u.object!r}")

    sys.unraisablehook = hook
    records: list[logging.LogRecord] = []

    class H(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    handler = H(level=logging.NOTSET)
    root = logging.getLogger()
    root.addHandler(handler)
    out: dict = {"name": name}
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            gc.collect()
            h0 = handle_count()
            s0 = live_sockets()

            async def main() -> None:
                try:
                    out["result"] = await factory()
                finally:
                    for _ in range(30):
                        await asyncio.sleep(0)
                    out["tasks_left"] = [repr(t) for t in asyncio.all_tasks() if t is not asyncio.current_task()]

            try:
                asyncio.run(main(), debug=debug)
            except BaseException as exc:  # noqa: BLE001
                out["exc"] = f"{type(exc).__name__}: {exc}"
            gc.collect()
            gc.collect()
            out["handles_delta"] = handle_count() - h0
            out["socks_delta"] = live_sockets() - s0
            out["open_transports"] = open_transports()
            out["warnings"] = [f"{w.category.__name__}: {w.message}" for w in caught]
    finally:
        sys.unraisablehook = old_hook
        root.removeHandler(handler)
    out["unraisables"] = unraisables
    out["logs"] = [f"{r.levelname} {r.name}: {r.getMessage()[:200]}" for r in records if r.levelno >= logging.WARNING]
    return out


def dirty(out: dict) -> bool:
    return bool(out.get("exc") or out.get("warnings") or out.get("unraisables") or out.get("tasks_left")
                or out.get("logs") or out.get("open_transports"))


def make_tls(directory: Path):
    from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
    ca = make_ca(directory, "adv")
    return make_server_certificate(directory, "adv", ca, loopback_names())


# ---------------------------------------------------------------------------------------------
# A flexible blocking raw server in a thread (hostile scripts)
# ---------------------------------------------------------------------------------------------
import base64  # noqa: E402
import hashlib  # noqa: E402
import struct  # noqa: E402
import threading  # noqa: E402

WS_GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def close_frame(code: int | None, reason: bytes = b"") -> bytes:
    payload = b"" if code is None else struct.pack("!H", code) + reason
    return raw_frame(OP_CLOSE, payload)


class AdvRaw:
    """Accepts ONE connection; optionally completes the handshake; runs script(conn, self)."""

    def __init__(self, script, *, handshake: bool = True, raw_answer: bytes | None = None) -> None:
        self.script = script
        self.handshake = handshake
        self.raw_answer = raw_answer
        self.port = 0
        self.ready = threading.Event()
        self.done = threading.Event()
        self.error: BaseException | None = None
        self.request = b""
        self.stop = threading.Event()
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()
        assert self.ready.wait(5)

    @property
    def origin(self) -> str:
        return f"ws://127.0.0.1:{self.port}"

    def _run(self) -> None:
        ls = socket.socket()
        try:
            ls.bind(("127.0.0.1", 0))
            ls.listen(1)
            ls.settimeout(15)
            self.port = ls.getsockname()[1]
            self.ready.set()
            try:
                conn, _ = ls.accept()
            except TimeoutError:
                return
            with conn:
                conn.settimeout(15)
                req = b""
                while b"\r\n\r\n" not in req:
                    chunk = conn.recv(4096)
                    if not chunk:
                        return
                    req += chunk
                self.request = req
                if self.raw_answer is not None:
                    conn.sendall(self.raw_answer)
                elif self.handshake:
                    key = next(l.split(b":", 1)[1].strip() for l in req.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key"))
                    acc = base64.b64encode(hashlib.sha1(key + WS_GUID).digest())  # noqa: S324
                    conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + acc + b"\r\n\r\n")
                try:
                    self.script(conn, self)
                except BaseException as exc:  # noqa: BLE001
                    self.error = exc
        finally:
            self.ready.set()
            ls.close()
            self.done.set()

    def join(self) -> None:
        self.stop.set()
        self.t.join(20)
        assert not self.t.is_alive(), "raw thread did not end"


def rst_close(conn: socket.socket) -> None:
    conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0))
