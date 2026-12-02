"""Fixed H2-only JSON bridge to ONE surviving E11 SimExchange, never LIVE.

Only the real child's submit_order crosses this loopback link. Its original
DispatchToken/request/deadline and the model's classified reply are copied through
their native schemas; the bridge issues no production capability or classification.
"""

import asyncio
import hashlib
import http.client
import json
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Self
from urllib.parse import parse_qs, urlencode, urlsplit

from pydantic import BaseModel, ConfigDict, Field

from tests.contract.transport.fake_server import Conn, LoopbackServer, http_response
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e11_support import sim_clock, sim_venue
from tests.unit.sim import profile
from trader_domain.outcomes import ClassifiedWriteOutcome
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import OrderRequest, VenueOrder, VenueResult, VenueScope
from trader_domain.venue_ports import DispatchToken

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
BODY_CAP = 32_768
PATH = "/h2-simulation-order"


class _Submit(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")
    token: DispatchToken
    request: OrderRequest
    deadline_ns: int = Field(ge=0)


class _Reply(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")
    outcome: ClassifiedWriteOutcome
    snapshot: VenueOrder | None
    native_code: int | str | None


class RemoteSimulationWrites:
    """The child's sole venue verb; no retry, query, local model or authority."""

    def __init__(self, port: int, before_send: Callable[[], None] | None = None) -> None:
        self.port, self.before_send = port, before_send

    @property
    def scope(self) -> VenueScope:
        return profile().capabilities.scope

    def _request(self, data: str) -> _Reply:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=WAIT_S)
        try:
            connection.request("POST", PATH + "?" + urlencode({"data": data}))
            response = connection.getresponse()
            body = response.read(BODY_CAP + 1)
            assert response.status == 200
            assert len(body) <= BODY_CAP
            return _Reply.model_validate_json(body, strict=True)
        finally:
            connection.close()

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        assert request.scope.book is RiskBook.SIMULATION
        data = _Submit(token=token, request=request, deadline_ns=deadline_ns).model_dump_json()
        if self.before_send is not None:
            self.before_send()  # CP2b metadata is pre-wire; parent arrival proves execution.
        reply = await asyncio.to_thread(self._request, data)
        return VenueResult(reply.outcome, reply.snapshot, native_code=reply.native_code)


class ParentSimulation:
    """The same model, clock and fsynced request-log inode outlive every child."""

    def __init__(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=False)
        self.clock = sim_clock()
        self.venue = sim_venue(self.clock, liquid=False)
        self.log_path = directory / "simulation-requests.jsonl"
        self.log_path.touch(exist_ok=False)
        self.rows: list[dict[str, object]] = []
        self._lock = threading.Lock()
        self._hold = False
        self.arrived, self.release = threading.Event(), threading.Event()
        self.held_reply_retired = threading.Event()
        self.server = LoopbackServer(self._serve)

    @property
    def port(self) -> int:
        return self.server.port

    def arm(self, *, hold_reply: bool) -> None:
        with self._lock:
            self._hold = hold_reply
            self.arrived.clear()
            self.release.clear()
            self.held_reply_retired.clear()

    def snapshot(self) -> tuple[dict[str, object], ...]:
        with self._lock:
            return tuple(dict(row) for row in self.rows)

    def _serve(self, conn: Conn) -> None:
        hold = False
        try:
            head = conn.read_head()
            assert head is not None
            assert head.method == "POST"
            target = urlsplit(head.target)
            assert target.path == PATH
            query = parse_qs(target.query, strict_parsing=True)
            assert set(query) == {"data"}
            assert len(query["data"]) == 1
            submit = _Submit.model_validate_json(query["data"][0], strict=True)
            assert submit.request.scope.book is RiskBook.SIMULATION
            with self._lock:
                count = len(self.venue.log)
                result = asyncio.run(
                    self.venue.submit_order(
                        submit.token, submit.request, deadline_ns=submit.deadline_ns
                    )
                )
                assert len(self.venue.log) == count + 1
                actual = self.venue.log[-1]
                row: dict[str, object] = {
                    "ordinal": len(self.rows) + 1,
                    "operation": actual.operation,
                    "client_id": actual.client_id,
                    "executed": actual.executed,
                    "outcome": actual.outcome.value,
                    "request_sha256": hashlib.sha256(
                        submit.request.model_dump_json().encode()
                    ).hexdigest(),
                }
                self.rows.append(row)
                with self.log_path.open("a", encoding="utf-8", newline="\n") as stream:
                    stream.write(json.dumps(row, sort_keys=True) + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                assert isinstance(result.outcome, ClassifiedWriteOutcome)
                assert result.liquidation_status is None  # This fixed ordinary E11 verb only.
                body = (
                    _Reply(
                        outcome=result.outcome,
                        snapshot=result.snapshot,
                        native_code=result.native_code,
                    )
                    .model_dump_json()
                    .encode()
                )
                hold, self._hold = self._hold, False
                if hold:
                    self.arrived.set()  # Actual model operation AND durable parent log completed.
            if hold:
                assert self.release.wait(WAIT_S), "H2 parent did not retire held reply"
            conn.server.end_request()
            conn.send(http_response(200, "Simulation", body))
        finally:
            conn.close()
            if hold:
                self.held_reply_retired.set()

    def __enter__(self) -> Self:
        self.server.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.release.set()
        self.server.stop()
