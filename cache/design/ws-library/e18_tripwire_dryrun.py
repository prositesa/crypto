"""Dry run (read-only): which existing project tripwires would a websockets-based stream seam trip? Nothing under src/tests is changed;
the sample source is a string scanned by the project's own scanners."""
import ast
import sys

sys.path.insert(0, r"C:\Users\NSDAA\CRYPTO")
from tests.architecture.rules import hygiene, imports, scope
from tests.architecture.rules.imports import installed_distributions, lock_closure, scan_process_boundary
from tests.architecture.rules.sources import Violation

SAMPLE_STREAM = '''
"""Sample stream seam module."""
import socket
import ssl
from collections import deque

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus, WebSocketException
from websockets.frames import BINARY, Frame
from websockets.uri import parse_uri

FSTREAM_PUBLIC = "wss://fstream.binance.com/public/stream"
DSTREAM_PUBLIC = "wss://dstream.binance.com/public/stream"


class StampedConnection(ClientConnection):
    def data_received(self, data: bytes) -> None:
        super().data_received(data)


class NoRedirectConnect(connect):
    def process_redirect(self, exc):
        return exc


async def open_stream(uri: str, context: ssl.SSLContext) -> ClientConnection:
    return await NoRedirectConnect(uri, ssl=context, proxy=None, proto=socket.IPPROTO_TCP, create_connection=StampedConnection)


async def subscribe_trades(ws):
    return None
'''

label = "src/trader/adapters/base/stream/link.py"
tree = ast.parse(SAMPLE_STREAM)
print("== SCOPE-law findings (tests/architecture/rules/scope.py) the sample would raise:")
for f in scope.scan_scope_law(tree, label):
    print("   ", f.render())

print("== IMP findings (process boundary, third-party closure) for package 'trader':")
closure = lock_closure("core")
print("    websockets in core lock closure:", "websockets" in closure)
findings = scan_process_boundary(tree, label, "trader", closure, installed_distributions())
print("   ", [f.render() for f in findings] or "none")

print("== same sample as it would look in package 'trader_ctl' (satellite, ctl lock):")
closure_ctl = lock_closure("ctl")
findings = scan_process_boundary(tree, label.replace("trader/", "trader_ctl/"), "trader_ctl", closure_ctl, installed_distributions())
print("   ", [f.render() for f in findings] or "none")

print("== hygiene scanners available:", [n for n in dir(hygiene) if n.startswith("scan_")])
