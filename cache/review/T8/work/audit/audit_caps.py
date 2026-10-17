"""Body caps and hostile framing on both transports (stdlib and httpx2), against a raw loopback
server. Reports the fault, the charge, and how many bytes the client pulled before it gave up."""
import asyncio
import gc
import socket
import struct
import threading
import time

from trader.adapters.base.transport import PatternScrubber, TransportKind, create_transport
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import BinanceMarketClient, ExchangeNow
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError

U = ContractVenue.USD_M


class RawServer:
    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self.sent = 0
        self.stop = threading.Event()
        self.t = threading.Thread(target=self.run, daemon=True)
        self.t.start()

    def run(self):
        self.sock.settimeout(0.2)
        while not self.stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except (TimeoutError, OSError):
                continue
            threading.Thread(target=self.handle, args=(conn,), daemon=True).start()

    def handle(self, conn):
        try:
            conn.settimeout(5)
            data = b""
            while b"\r\n\r\n" not in data:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                data += chunk
            self.behaviour(self, conn)
        except OSError:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def write(self, conn, payload):
        conn.sendall(payload)
        self.sent += len(payload)

    def close(self):
        self.stop.set()
        self.sock.close()


def huge_length(srv, conn):
    srv.write(conn, b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 104857600\r\nConnection: close\r\n\r\n[")
    time.sleep(0.5)


def chunked_endless(srv, conn):
    srv.write(conn, b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n")
    block = b"[" + b"1," * 100_000
    frame = f"{len(block):x}\r\n".encode() + block + b"\r\n"
    for _ in range(400):  # up to ~80 MB offered
        srv.write(conn, frame)


def length_matches_but_over_cap(srv, conn):
    body = b"[" + b"1," * 2_000_000 + b"1]"  # 4 MB + a bit, more than the 4 MiB ordinary cap? (4_000_003 bytes)
    body = body + b" " * 600_000
    srv.write(conn, b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: " + str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n")
    srv.write(conn, body)


def gzip_declared(srv, conn):
    body = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x03\x03\x00\x00\x00\x00\x00\x00\x00\x00\x00"
    srv.write(conn, b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nContent-Length: " + str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n" + body)


def short_body(srv, conn):
    srv.write(conn, b"HTTP/1.1 200 OK\r\nContent-Length: 500\r\nConnection: close\r\n\r\n[]")


def drip(srv, conn):
    srv.write(conn, b"HTTP/1.1 200 OK\r\nContent-Length: 200000\r\nConnection: close\r\n\r\n")
    for _ in range(100):
        srv.write(conn, b"[")
        time.sleep(0.3)


def two_content_lengths(srv, conn):
    srv.write(conn, b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nContent-Length: 5\r\nConnection: close\r\n\r\n[]xxx")


def redirect(srv, conn):
    srv.write(conn, b"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1:1/x\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")


def status_999(srv, conn):
    srv.write(conn, b"HTTP/1.1 999 Odd\r\nContent-Length: 2\r\nConnection: close\r\n\r\n[]")


def http10_no_length(srv, conn):
    srv.write(conn, b"HTTP/1.0 200 OK\r\nConnection: close\r\n\r\n" + b"[" * 6_000_000)


CASES = [
    ("declared 100 MB Content-Length", huge_length),
    ("chunked endless (80 MB offered)", chunked_endless),
    ("Content-Length ok but 4.6 MB (> 4 MiB cap)", length_matches_but_over_cap),
    ("Content-Encoding gzip", gzip_declared),
    ("body shorter than Content-Length", short_body),
    ("drip feed (read deadline)", drip),
    ("two Content-Length headers", two_content_lengths),
    ("302 redirect", redirect),
    ("status 999", status_999),
    ("HTTP/1.0 body until close, 6 MB", http10_no_length),
]


async def run_case(kind, label, behaviour):
    server = RawServer(behaviour)
    try:
        origin = f"http://127.0.0.1:{server.port}"
        clock = SystemClock()
        settings = BinanceReadSettings(futures_origin=origin, coin_m_origin=origin, connect_ms=2000, write_ms=2000,
                                       read_ms=1000, total_ms=6000, sync_clock_on_connect=False)
        transport = create_transport(kind, settings.transport_settings(allow_plaintext_loopback=True), clock,
                                     PatternScrubber(secrets=()))
        budgets = default_budgets(settings, clock)
        read_client = ReadClient(settings=settings, transport=transport, budgets=budgets, signer=None,
                                 on_clock_refused=lambda: None)
        client = BinanceMarketClient(read_client, budgets=budgets, clock=clock,
                                     exchange_now=lambda: ExchangeNow(now_ms=1, uncertainty_ms=1))
        t0 = time.time()
        try:
            await client.fetch_depth(U, "BTCUSDT", 5)
            res = "OK(!)"
        except MarketRestError as e:
            res = f"{e.fault.name} ({e})"
        except Exception as e:  # noqa: BLE001
            res = f"!!! FOREIGN {type(e).__name__}: {e}"
        dt = time.time() - t0
        charged = budgets[HostKind.FUTURES].snapshot().own_in_window
        print(f"{kind.value:7s} {label:46s} -> {res[:75]:75s} charged={charged} server_wrote={server.sent/1e6:6.2f} MB in {dt:4.1f}s")
        await transport.aclose()
    finally:
        server.close()
        gc.collect()


async def main():
    for kind in (TransportKind.STDLIB, TransportKind.HTTPX2):
        for label, behaviour in CASES:
            await run_case(kind, label, behaviour)


if __name__ == "__main__":
    asyncio.run(main())
