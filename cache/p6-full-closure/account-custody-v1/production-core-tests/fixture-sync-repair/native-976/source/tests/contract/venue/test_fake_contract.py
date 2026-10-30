"""E6 FakeBinance under the shared VenueContractSuite (the same tests SimExchange runs).

The adapter speaks the synthetic wire only and classifies each reply with the E1 classifiers,
as a Binance adapter would; nothing here is a verified vendor fact.
"""

from typing import Literal

import pytest

from tests.contract.venue.faults import Fault, FaultKind, WireFaultError
from tests.contract.venue.fixtures import profile, request, world
from tests.contract.venue.suite import (
    ALL_FAULTS,
    AllowedDifferences,
    Answer,
    ContractFault,
    Level,
    VenueContractSuite,
    VenueFactory,
)
from tests.contract.venue.wire_facts import WireRequest
from trader_domain.contract_family import ContractVenue
from trader_domain.outcomes import classify_read_outcome, classify_write_outcome

FAKE_DIFFERENCES = AllowedDifferences(
    reduce_only_without_position="REJECTED_-2022",
    refused_order_queryable=False,
    adl_client_id_prefix="adl_autoclose-",
    adl_execution_type="CALCULATED",
    client_id_reuse_switch=True,
    fault_catalogue=ALL_FAULTS,
    trigger_reject=True,
    adl_modelled=True,
)
SYMBOL = "BTCUSDT"
QUANTITY = "0.01"
# The fixture world's BTCUSDT mark is 60000; FakeBinance checks post-only against the mark.
_PRICES: dict[tuple[str, Level], str] = {
    ("BUY", "PASSIVE"): "59000",
    ("BUY", "PASSIVE_2"): "58000",
    ("BUY", "CROSSING"): "61000",
    ("SELL", "PASSIVE"): "61000",
    ("SELL", "PASSIVE_2"): "62000",
    ("SELL", "CROSSING"): "59000",
}
_ORDER_PATH = "/fapi/v1/order"


class FakeUnderContract:
    def __init__(self, *, reusable: bool) -> None:
        self.reusable = reusable
        self.allowed = FAKE_DIFFERENCES
        self.venue, _ = world(switches=profile(closed_client_id_reusable=reusable))

    @staticmethod
    def _cid(name: str) -> str:
        return f"contract-{name}"

    def _write(self, wire: WireRequest) -> Answer:
        try:
            reply = self.venue.handle(wire)
        except WireFaultError as fault:
            lost = classify_write_outcome(segment=ContractVenue.USD_M, fault_phase=fault.phase)
            return Answer(lost.outcome_class, lost.exchange_code, None)
        body = reply.json()
        assert isinstance(body, dict)
        code, message = body.get("code"), body.get("msg")
        assert code is None or type(code) is int
        assert message is None or type(message) is str
        outcome = classify_write_outcome(
            segment=ContractVenue.USD_M,
            http_status=reply.status,
            exchange_code=code,
            message=message,
        )
        status = body.get("status", body.get("algoStatus"))
        return Answer(
            outcome.outcome_class,
            outcome.exchange_code,
            status if outcome.data_trustworthy and type(status) is str else None,
        )

    def _read(self, wire: WireRequest, field: str) -> Answer:
        try:
            reply = self.venue.handle(wire)
        except WireFaultError as fault:
            lost = classify_read_outcome(fault_phase=fault.phase)
            return Answer(lost.outcome_class, lost.exchange_code, None)
        body = reply.json()
        assert isinstance(body, dict)
        code, message = body.get("code"), body.get("msg")
        assert code is None or type(code) is int
        assert message is None or type(message) is str
        outcome = classify_read_outcome(
            http_status=reply.status, exchange_code=code, message=message
        )
        status = body.get(field)
        return Answer(
            outcome.outcome_class,
            outcome.exchange_code,
            status if outcome.data_trustworthy and type(status) is str else None,
        )

    def place(
        self,
        name: str,
        *,
        side: Literal["BUY", "SELL"] = "BUY",
        level: Level = "PASSIVE",
        tif: Literal["GTC", "GTX"] = "GTC",
        reduce_only: bool = False,
    ) -> Answer:
        params = {
            "symbol": SYMBOL,
            "side": side,
            "type": "LIMIT",
            "timeInForce": tif,
            "newOrderRespType": "RESULT",
            "quantity": QUANTITY,
            "price": _PRICES[side, level],
            "newClientOrderId": self._cid(name),
        }
        if reduce_only:
            params["reduceOnly"] = "true"
        return self._write(request("POST", "order", params))

    def query(self, name: str) -> Answer:
        return self._read(
            request("GET", "order", {"symbol": SYMBOL, "origClientOrderId": self._cid(name)}),
            "status",
        )

    def cancel(self, name: str) -> Answer:
        return self._write(
            request("DELETE", "order", {"symbol": SYMBOL, "origClientOrderId": self._cid(name)})
        )

    def amend(self, name: str, *, level: Level) -> Answer:
        params = {
            "symbol": SYMBOL,
            "origClientOrderId": self._cid(name),
            "side": "BUY",
            "quantity": QUANTITY,
            "price": _PRICES["BUY", level],
        }
        return self._write(request("PUT", "order", params))

    def rows(self, name: str) -> int:
        return sum(row.client_id == self._cid(name) for row in self.venue.orders.values())

    def fault_next(self, fault: ContractFault) -> None:
        method = "GET" if fault == "QUERY_LAG" else "POST"
        self.venue.faults.append(Fault(FaultKind(fault), _ORDER_PATH, method))

    def seed_long(self) -> None:
        self.venue.seed_position("fapi", SYMBOL, QUANTITY, entry_price="60000")

    def place_stop(self, name: str, *, reject_at_trigger: bool) -> Answer:
        if reject_at_trigger:
            self.venue.faults.append(Fault(FaultKind.ALGO_REJECT))
        params = {
            "algoType": "CONDITIONAL",
            "symbol": SYMBOL,
            "side": "SELL",
            "type": "STOP_MARKET",
            "quantity": QUANTITY,
            "triggerPrice": "59000",
            "clientAlgoId": self._cid(name),
            "reduceOnly": "true",
            "workingType": "MARK_PRICE",
        }
        return self._write(request("POST", "algoOrder", params))

    def cross_stop(self) -> None:
        self.venue.trigger("fapi", SYMBOL, mark="58000", contract="58000")

    def algo_status(self, name: str) -> str | None:
        return self._read(
            request("GET", "algoOrder", {"symbol": SYMBOL, "clientAlgoId": self._cid(name)}),
            "algoStatus",
        ).status

    def inject_adl(self) -> tuple[str, str]:
        self.venue.external_close("fapi", SYMBOL, reason="ADL")
        trades = [
            event["o"]
            for event in self.venue.events["fapi"]
            if event.get("e") == "ORDER_TRADE_UPDATE"
        ]
        last = trades[-1]
        assert isinstance(last, dict)
        client_id, execution = last["c"], last["x"]
        assert type(client_id) is str
        assert type(execution) is str
        return client_id, execution


class TestFakeBinanceContract(VenueContractSuite):
    @pytest.fixture
    def make_venue(self) -> VenueFactory:
        return FakeUnderContract
