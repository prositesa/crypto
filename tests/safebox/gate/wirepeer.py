"""A socketpair-backed admitted lease and the peer end that writes frames and reads answers.

The kernel-uid fixture's child peers only send bytes; where a test must read sbox's answers,
the peer end of a socketpair stands in for that matrix role (admission at accept itself is
shown on real uids in test_server.py and test_si5c_system.py).
"""

import json
import os
import socket
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from trader_safebox import wire
from trader_safebox.gate.admission import AcceptedConnection, Admission
from trader_safebox.gate.server import ConnectionHandler


def lease_for(socket_name: str, role: str) -> tuple[socket.socket, AcceptedConnection]:
    admission = Admission(socket_name, peer_auth="uid")
    peer_end, gate_end = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    policy = next(peer for peer in admission.policy.peers.values() if peer.role == role)
    lease = admission._reserve(gate_end, policy, os.getpid())  # noqa: SLF001 - test stand-in
    peer_end.settimeout(15)
    return peer_end, lease


def framed(body: bytes) -> bytes:
    return len(body).to_bytes(4, "big") + body


def request_frame(verb: str, payload: Mapping[str, object]) -> bytes:
    body = json.dumps(
        {"payload": dict(payload), "v": 1, "verb": verb}, sort_keys=True, separators=(",", ":")
    ).encode("ascii")
    return framed(body)


def write_frame(request: wire.WriteRequest) -> bytes:
    return framed(b'{"payload":' + wire.encode(request) + b',"v":1,"verb":"gate.write"}')


def read_frame(stream: socket.socket) -> dict[str, object] | None:
    """One answer frame's outer object, or None when sbox closed the connection."""

    def exact(count: int) -> bytes | None:
        data = b""
        while len(data) < count:
            part = stream.recv(count - len(data))
            if not part:
                return None
            data += part
        return data

    head = exact(4)
    if head is None:
        return None
    body = exact(int.from_bytes(head, "big"))
    if body is None:
        return None
    outer: dict[str, object] = json.loads(body)
    return outer


class Peer:
    """The peer end of a served lease."""

    def __init__(self, stream: socket.socket) -> None:
        self.stream = stream

    def ask(self, verb: str, payload: Mapping[str, object]) -> dict[str, object] | None:
        self.stream.sendall(request_frame(verb, payload))
        outer = read_frame(self.stream)
        if outer is None:
            return None
        assert outer["verb"] == verb
        answer: dict[str, object] = outer["payload"]  # type: ignore[assignment]
        return answer

    def write(self, request: wire.WriteRequest) -> dict[str, object]:
        self.stream.sendall(write_frame(request))
        outer = read_frame(self.stream)
        assert outer is not None, "the gate closed before its reply"
        answer: dict[str, object] = outer["payload"]  # type: ignore[assignment]
        return answer

    def closed(self) -> bool:
        return self.stream.recv(1) == b""


@contextmanager
def served(socket_name: str, role: str, handler: ConnectionHandler) -> Iterator[Peer]:
    peer_end, lease = lease_for(socket_name, role)
    thread = threading.Thread(target=handler, args=(lease,), daemon=True)
    thread.start()
    try:
        yield Peer(peer_end)
    finally:
        peer_end.close()
        thread.join(15)
        if not lease.closed:
            lease.close()
