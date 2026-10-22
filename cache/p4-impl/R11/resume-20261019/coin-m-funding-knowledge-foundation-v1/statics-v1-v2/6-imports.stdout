"""Optional supplied body facts: real loopback mechanics, never native owner authority."""

import builtins
from datetime import datetime
from typing import Any

import pytest
from pydantic import ValidationError

from tests.contract.transport.conftest import Harness, deadlines, get, run, settings_for
from tests.contract.transport.fake_server import respond
from trader.adapters.base.transport import (
    HttpResponse,
    PatternScrubber,
    TransportFault,
    TransportKind,
    create_transport,
)
from trader_domain.clock import NS_PER_MS, SystemClock


def reply(**changes: Any) -> HttpResponse:
    """A legacy-shaped native response, with no implied source or clock lineage."""
    values: dict[str, Any] = {
        "status": 200,
        "reason": "OK",
        "http_version": "HTTP/1.1",
        "headers": (),
        "body": b"PRIVATE-PAYLOAD",
        "elapsed_ms": 0,
    }
    values.update(changes)
    return HttpResponse(**values)


def test_legacy_unknown_metadata_preserves_repr_and_serialization_shape() -> None:
    value = reply()
    assert value.body_available_mono_ns is None
    assert repr(value) == "HttpResponse(status=200, body_bytes=15)"
    assert "body_available_mono_ns" not in value.model_dump()
    assert "body_available_mono_ns" not in value.model_dump_json()
    supplied = reply(body_available_mono_ns=-3)
    assert supplied.model_dump()["body_available_mono_ns"] == -3
    assert repr(supplied) == repr(value)


@pytest.mark.parametrize("bad", [True, False, 1.0, "1", object()])
def test_optional_mono_refuses_foreign_types_without_coercion(bad: object) -> None:
    with pytest.raises(ValidationError):
        reply(body_available_mono_ns=bad)


def test_real_loopback_response_has_a_sample_within_the_call(harness: Harness) -> None:
    server = harness.server(respond(body=b"actual-bounded-body"))
    clock = SystemClock()

    async def fetch() -> HttpResponse:
        transport = harness.transport(settings_for(server.origin))
        try:
            return await transport.send(get(server.origin), deadlines())
        finally:
            await transport.aclose()

    before = clock.monotonic_ns()
    value = run(fetch())
    after = clock.monotonic_ns()
    assert value.body == b"actual-bounded-body"
    assert type(value.body_available_mono_ns) is int
    assert value.body_available_mono_ns is not None
    assert before <= value.body_available_mono_ns <= after
    assert len(server.requests) == 1


class MechanicalClock:
    """Instrument original host monotonic calls; this is a test clock, not provenance."""

    def __init__(self, events: list[tuple[str, object]]) -> None:
        """Keep only bounded event observations for this single call."""
        self.events = events
        self.original = SystemClock()

    def monotonic_ns(self) -> int:
        """Record each read; keep original host progress for transport deadlines."""
        value = self.original.monotonic_ns()
        self.events.append(("mono", value))
        return value

    def now_utc_ns(self) -> int:
        """No UTC read belongs to body-availability collection."""
        raise AssertionError("unexpected UTC read")

    def now_utc(self) -> datetime:
        """No datetime conversion belongs to this mechanical observation."""
        raise AssertionError("unexpected UTC read")


@pytest.mark.parametrize("oversize", [False, True])
def test_mechanical_freeze_then_one_end_read_reused_for_elapsed(
    harness: Harness, monkeypatch: pytest.MonkeyPatch, oversize: bool
) -> None:
    events: list[tuple[str, object]] = []
    clock = MechanicalClock(events)
    server = harness.server(respond(body=b"body" if not oversize else b"x" * 65))
    module = (
        "trader.adapters.base.transport.httpx2_transport"
        if harness.kind is TransportKind.HTTPX2
        else "trader.adapters.base.transport.stdlib_transport"
    )

    def freeze(value: Any) -> bytes:
        result = builtins.bytes(value)
        events.append(("freeze", result))
        return result

    def construct(**values: Any) -> HttpResponse:
        events.append(("response", values))
        return HttpResponse(**values)

    monkeypatch.setattr(module + ".bytes", freeze, raising=False)
    monkeypatch.setattr(module + ".HttpResponse", construct)

    async def fetch() -> HttpResponse:
        transport = create_transport(
            harness.kind, settings_for(server.origin, cap=64), clock, PatternScrubber()
        )
        try:
            return await transport.send(get(server.origin), deadlines())
        finally:
            await transport.aclose()

    if oversize:
        with pytest.raises(TransportFault):
            run(fetch())
        assert not any(kind in {"freeze", "response"} for kind, _ in events)
        return
    value = run(fetch())
    indexes = [index for index, event in enumerate(events) if event[0] == "freeze"]
    assert len(indexes) == 1
    index = indexes[0]
    assert [kind for kind, _ in events[index : index + 3]] == ["freeze", "mono", "response"]
    assert events[index][1] is value.body
    assert events[index + 1][1] == value.body_available_mono_ns
    first = next(data for kind, data in events if kind == "mono")
    assert type(first) is int
    assert value.body_available_mono_ns is not None
    assert value.elapsed_ms == (value.body_available_mono_ns - first) // NS_PER_MS

