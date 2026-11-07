"""Bounded loopback-only HTTP/TLS bridge for the independent E6 raw wire model.

Uses the retained transport harness; this test bridge grants no production POST capability.
All request parameters are in the query and request bodies are empty, as E7 requires.
"""

import ssl
from typing import Self
from urllib.parse import parse_qsl, urlsplit

from tests.contract.transport.fake_server import (
    Conn,
    LoopbackServer,
    RecordedRequest,
    http_response,
)
from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.faults import WireFaultError
from tests.contract.venue.wire_facts import WireRequest, json_bytes


class VenueServer:
    def __init__(self, venue: FakeBinance, *, tls: ssl.SSLContext | None = None) -> None:
        self.venue = venue
        self.server = LoopbackServer(self._serve, tls=tls)

    @property
    def origin(self) -> str:
        return self.server.origin

    def _serve(self, conn: Conn) -> None:
        try:
            self._serve_request(conn)
        finally:
            conn.close()

    def _serve_request(self, conn: Conn) -> None:
        head = conn.read_head()
        if head is None:
            return
        try:
            request = self._parse(head)
            reply = self.venue.handle(request)
            status, body, headers = reply.status, reply.body, reply.headers
        except WireFaultError:
            conn.server.end_request()
            conn.close()
            return
        except (ValueError, UnicodeError):
            status, body, headers = (
                400,
                json_bytes({"code": -1100, "msg": "Malformed synthetic request"}),
                (),
            )
        conn.server.end_request()
        conn.send(http_response(status, "Synthetic", body, headers))

    @staticmethod
    def _parse(head: RecordedRequest) -> WireRequest:
        parts = urlsplit(head.target)
        if (
            parts.scheme
            or parts.netloc
            or parts.fragment
            or len(head.target) > 8192
            or head.header("transfer-encoding") is not None
            or head.header("content-length") not in {None, "0"}
        ):
            raise ValueError("query-only local request required")
        params = tuple(
            parse_qsl(
                parts.query,
                keep_blank_values=True,
                strict_parsing=True,
                encoding="utf-8",
                errors="strict",
                max_num_fields=64,
            )
        )
        return WireRequest(head.method, parts.path, params, head.headers)

    def __enter__(self) -> Self:
        self.server.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.server.stop()
