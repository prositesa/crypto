"""Independent wire assertions shared by E6 fidelity and later venue consumers."""

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.wire_facts import WireReply, WireRequest


def object_body(reply: WireReply) -> dict[str, object]:
    raw = reply.json()
    assert type(raw) is dict
    assert all(type(key) is str for key in raw)
    return raw


def placed(venue: FakeBinance, request: WireRequest) -> int:
    reply = venue.handle(request)
    assert reply.status == 200, object_body(reply)
    identity = object_body(reply)["orderId"]
    assert type(identity) is int
    assert identity > 0
    assert venue.log[-1].executed
    assert venue.log[-1].method == request.method
    assert venue.log[-1].params_sha256 == request.params_hash
    return identity


def refused(venue: FakeBinance, request: WireRequest, code: int) -> None:
    before = len(venue.orders), len(venue.algos)
    reply = venue.handle(request)
    assert reply.status >= 400
    assert object_body(reply)["code"] == code
    assert not venue.log[-1].executed
    assert (len(venue.orders), len(venue.algos)) == before


class VenueContractSuite:
    """Contract-level observations, independent of OMS/risk/reducer decisions."""

    @staticmethod
    def no_reexecution(venue: FakeBinance, client_id: str) -> None:
        requests = [row for row in venue.log if row.client_id == client_id and row.method == "POST"]
        assert sum(row.executed for row in requests) <= 1

    @staticmethod
    def no_financial_float(value: object) -> None:
        if isinstance(value, dict):
            for nested in value.values():
                VenueContractSuite.no_financial_float(nested)
        elif isinstance(value, (list, tuple)):
            for nested in value:
                VenueContractSuite.no_financial_float(nested)
        else:
            assert type(value) is not float
