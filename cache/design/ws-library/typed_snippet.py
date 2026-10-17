"""Typing check of the three constructs the recommendation relies on (mypy --strict)."""

import collections
import socket
import ssl
from typing import Protocol

from websockets.asyncio.client import ClientConnection, connect
from websockets.frames import BINARY, CONT, PING, PONG, TEXT, Frame
from websockets.protocol import Event


class Clock(Protocol):
    def monotonic_ns(self) -> int: ...


def make_connection_class(clock: Clock) -> type[ClientConnection]:
    class StampedConnection(ClientConnection):
        stamps: collections.deque[int]
        last_rx_ns: int
        chunk_ns: int

        def data_received(self, data: bytes) -> None:
            self.chunk_ns = clock.monotonic_ns()
            super().data_received(data)

        def process_event(self, event: Event) -> None:
            super().process_event(event)
            if isinstance(event, Frame):
                self.last_rx_ns = self.chunk_ns
                if event.opcode in (TEXT, BINARY, CONT) and event.fin:
                    self.stamps.append(self.chunk_ns)
                elif event.opcode in (PING, PONG):
                    pass

    return StampedConnection


class NoRedirectConnect(connect):
    def process_redirect(self, exc: Exception) -> Exception | str:
        return exc


async def open_it(uri: str, clock: Clock, context: ssl.SSLContext) -> ClientConnection:
    return await NoRedirectConnect(
        uri,
        create_connection=make_connection_class(clock),
        ssl=context,
        proxy=None,
        compression=None,
        user_agent_header="trader-desktop",
        open_timeout=10,
        ping_interval=None,
        ping_timeout=None,
        close_timeout=2,
        max_size=4 * 2**20,
        max_queue=(64, 16),
        happy_eyeballs_delay=0.25,
        proto=socket.IPPROTO_TCP,
    )
