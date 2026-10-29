"""root.sock: the private socket of the root wrappers (task SI5).

Owner document: .cache/si-design/PLAN.md 4.4 ("The root wrappers at /container/shell trader-sbox
    ... reach sbox over a second private socket, /run/sbox-local/root.sock (root 0700; uid 0 and
    pid != 0 only)", PC2-17, U26) and the root.sock row of data/peers.toml.

The listener is the same as sbox.sock's (admission at accept: only uid 0 with a pid inside sbox's
PID namespace; one connection). Each frame is the generic v1 request; its verb must be in root's
matrix row and have a registered handler, else the connection closes with no answer. The
handlers themselves (pairing, the phrase, the mail identity, trust-repin, init, restore, the
vault) belong to their own tasks; a handler can only be registered for a verb of root's row.
"""

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

from trader_safebox.gate.admission import AcceptedConnection, AdmissionError
from trader_safebox.gate.conn import FrameError, read_request, send_answer
from trader_safebox.gate.peers import socket_policy
from trader_safebox.gate.server import ConnectionHandler, ServerError
from trader_safebox.vault.clock import Clock

ROOT_SOCKET: Final = "root.sock"
ROOT_UID: Final = 0
ROOT_MODE: Final = 0o700

RootHandler = Callable[[Mapping[str, object]], Mapping[str, object]]


def root_verbs() -> frozenset[str]:
    """The verbs of root's row on root.sock (pinned matrix DATA)."""
    peer = socket_policy(ROOT_SOCKET).peers.get(ROOT_UID)
    if peer is None or not peer.pid_in_namespace:
        raise ServerError("root.sock matrix row missing")
    return peer.verbs


def root_handlers(handlers: Mapping[str, RootHandler]) -> Mapping[str, RootHandler]:
    """A closed handler table: a verb outside root's row is refused at composition."""
    if not set(handlers) <= root_verbs():
        raise ServerError("a handler for a verb outside root.sock's row")
    return MappingProxyType(dict(handlers))


def serve_root(handlers: Mapping[str, RootHandler], clock: Clock) -> ConnectionHandler:
    """One generic request after another on the admitted root connection."""
    table = root_handlers(handlers)

    def handle(lease: AcceptedConnection) -> None:
        while True:
            try:
                request = read_request(lease, clock=clock)
            except (FrameError, AdmissionError):
                return
            handler = table.get(request.verb)
            if handler is None:
                lease.close()
                return
            answer = handler(request.payload)
            try:
                send_answer(lease, request.verb, answer)
            except FrameError:
                return

    return handle
