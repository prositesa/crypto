"""pytest plugin: record and refuse any socket target that is not loopback (review scratch)."""
import socket
import threading

LOG = []
_lock = threading.Lock()
LOOP = {"127.0.0.1", "::1", "localhost", "[::1]"}

def _host_of(address):
    if isinstance(address, tuple) and address:
        return str(address[0])
    return str(address)

def _check(kind, host):
    with _lock:
        LOG.append((kind, host))
    if host not in LOOP and not host.startswith("127."):
        raise OSError(f"netguard: refused {kind} to {host}")

_orig_connect = socket.socket.connect
_orig_connect_ex = socket.socket.connect_ex
_orig_gai = socket.getaddrinfo

def connect(self, address):
    _check("connect", _host_of(address)); return _orig_connect(self, address)
def connect_ex(self, address):
    _check("connect_ex", _host_of(address)); return _orig_connect_ex(self, address)
def gai(host, *a, **k):
    _check("getaddrinfo", str(host)); return _orig_gai(host, *a, **k)

socket.socket.connect = connect
socket.socket.connect_ex = connect_ex
socket.getaddrinfo = gai

def pytest_sessionfinish(session, exitstatus):
    refused = [x for x in LOG if x[1] not in LOOP and not x[1].startswith("127.")]
    from collections import Counter
    c = Counter(LOG)
    print("\nNETGUARD total events:", len(LOG), "non-loopback:", len(refused), dict(c.most_common(6)))
