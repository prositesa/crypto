"""Local metadata on the original served read verb, without exchange/signing claims."""

from collections.abc import Mapping

import pytest

from tests.safebox.gate.test_verbs import World, sbox, world
from tests.safebox.gate.wirepeer import served
from trader_domain.canonical_json import canonical_bytes
from trader_domain.custody_inventory import CustodyState, decode_inventory
from trader_safebox.gate.verbs import GateRead

__all__ = ["world"]


class DeclaredCustody:
    """Only local protocol DATA; positive native custody is tested on the real vault."""

    def __init__(self, *, failure: bool = False) -> None:
        self.calls = 0
        self.failure = failure

    def custody_inventory(self) -> Mapping[str, str]:
        self.calls += 1
        if self.failure:
            raise ValueError("declared unavailable metadata")
        return {"BINANCE": "CONFIGURED", "BYBIT": "ABSENT", "OKX": "UNKNOWN", "KRAKEN": "ABSENT"}


def _payload() -> dict[str, object]:
    return {
        "request_id": "custody-1",
        "venue": "BINANCE",
        "segment": "USD_M",
        "read_id": "CORE-CUSTODY-V1",
        "params": {},
    }


def _bind(world: World, custody: DeclaredCustody | None) -> None:
    world.reads = GateRead(
        clocks=world.gate.clocks,
        weights=world.gate.weights,
        reader=world.reader,
        events=world.ledger,
        clock=world.clock,
        custody=custody,
    )


def test_original_read_verb_returns_local_custody_without_sending(world: World) -> None:
    custody = DeclaredCustody()
    _bind(world, custody)
    with served("sbox.sock", "core", sbox(world)) as core:
        answer = core.ask("gate.read", _payload())
    assert answer is not None
    result = decode_inventory(canonical_bytes(answer), "custody-1")
    assert tuple(row.state for row in result.venues) == (
        CustodyState.CONFIGURED,
        CustodyState.ABSENT,
        CustodyState.UNKNOWN,
        CustodyState.ABSENT,
    )
    assert "outcome" not in answer
    assert "sign_ts" not in answer
    assert world.reader.calls == []
    assert custody.calls == 1


@pytest.mark.parametrize("source", ["missing", "unavailable"])
def test_missing_or_unavailable_native_source_stays_unknown(world: World, source: str) -> None:
    custody = None if source == "missing" else DeclaredCustody(failure=True)
    _bind(world, custody)
    with served("sbox.sock", "core", sbox(world)) as core:
        answer = core.ask("gate.read", _payload())
    assert answer is not None
    result = decode_inventory(canonical_bytes(answer), "custody-1")
    assert all(row.state is CustodyState.UNKNOWN for row in result.venues)
    assert world.reader.calls == []


@pytest.mark.parametrize("fault", ["params", "segment", "venue", "method", "path"])
def test_local_custody_query_keeps_the_original_closed_request(world: World, fault: str) -> None:
    custody = DeclaredCustody()
    _bind(world, custody)
    payload = _payload()
    if fault == "params":
        payload["params"] = {"symbol": "BTCUSDT"}
    elif fault == "segment":
        payload["segment"] = "COIN_M"
    elif fault == "venue":
        payload["venue"] = "BYBIT"
    elif fault == "method":
        payload["method"] = "GET"
    else:
        payload["path"] = "/fapi/v1/openOrders"
    with served("sbox.sock", "core", sbox(world)) as core:
        assert core.ask("gate.read", payload) is None
    assert world.reader.calls == []
    assert custody.calls == 0


def test_local_custody_read_does_not_bypass_original_inflight_limit(world: World) -> None:
    custody = DeclaredCustody()
    _bind(world, custody)
    world.reads._busy["core"] = world.reads._cap
    try:
        with served("sbox.sock", "core", sbox(world)) as core:
            answer = core.ask("gate.read", _payload())
    finally:
        world.reads._busy.clear()
    assert answer is not None
    assert answer["outcome"] == "REFUSED"
    assert custody.calls == 0
    assert world.reader.calls == []
