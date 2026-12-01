"""A parent-owned exchange survives every child; no real venue or signing authority.

The production TLS Connector is redirected to this loopback listener. FakeBinance
owns exchange truth, and the parent appends its actual request log before holding
the CP-2b response. The child has no access to that truth or the log writer.
"""

import json
import os
import threading
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit

from cryptography import x509

from tests.contract.transport.fake_server import Conn, LoopbackServer, http_response
from tests.contract.transport.tls_material import make_ca, make_server_certificate
from tests.contract.venue.venue_server import VenueServer
from tests.contract.venue.wire_facts import RequestLog
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.face_support import fake_binance
from tests.unit.execution.test_reservations_handoff import live_world
from trader_domain.clock import ManualClock

HOST = "fapi.binance.com"
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


class ParentVenue:
    def __init__(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        material = make_server_certificate(
            directory, "e19", make_ca(directory, "e19"), [x509.DNSName(HOST)]
        )
        self.ca_file = material.ca_file
        world = live_world()
        self.venue = fake_binance(ManualClock(world.inputs.now_utc_ns))
        self.log_path = directory / "parent-requests.jsonl"
        self.log_path.touch(exist_ok=False)
        self._lock = threading.Lock()
        self._hold = False
        self.arrived = threading.Event()
        self.release = threading.Event()
        self.reply_count = 0
        self.rows: list[RequestLog] = []
        self.server = LoopbackServer(self._serve, tls=material.server_context())

    @property
    def port(self) -> int:
        port = urlsplit(self.server.origin).port
        assert port is not None
        return port

    def arm(self, *, hold_reply: bool) -> None:
        with self._lock:
            self._hold = hold_reply
            self.arrived.clear()
            self.release.clear()

    def snapshot(self) -> tuple[RequestLog, ...]:
        with self._lock:
            return tuple(self.rows)

    def _record(self, row: RequestLog) -> None:
        self.rows.append(row)
        document = {
            "ordinal": len(self.rows),
            "method": row.method,
            "path": row.path,
            "client_id": row.client_id,
            "executed": row.executed,
            "phase": row.phase,
            "params_sha256": row.params_sha256,
        }
        with self.log_path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(document, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    def _serve(self, conn: Conn) -> None:
        try:
            head = conn.read_head()
            if head is None:
                return
            request = VenueServer._parse(head)
            with self._lock:
                previous = len(self.venue.log)
                reply = self.venue.handle(request)
                assert len(self.venue.log) == previous + 1
                self._record(self.venue.log[-1])
                hold = self._hold and request.method == "POST"
                if hold:
                    self._hold = False
                    self.arrived.set()  # real venue operation and parent log finished
            if hold:
                assert self.release.wait(WAIT_S), "parent did not retire held response"
            conn.server.end_request()
            conn.send(http_response(reply.status, "Synthetic", reply.body, reply.headers))
            with self._lock:
                self.reply_count += 1
        finally:
            conn.close()

    def __enter__(self) -> Self:
        self.server.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.release.set()
        self.server.stop()
