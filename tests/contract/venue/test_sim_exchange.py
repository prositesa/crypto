"""E10 VenueContractSuite subclass exercises the actual typed Sim producer."""

import asyncio
from collections.abc import Coroutine
from decimal import Decimal
from typing import Literal

import pytest

from tests.contract.venue.suite import (
    ALL_FAULTS,
    AllowedDifferences,
    Answer,
    ContractFault,
    Level,
    VenueContractSuite,
    VenueFactory,
)
from tests.unit.execution.oms_normal_inputs import HORIZON, READ1, READ2, SETTLE
from tests.unit.execution.oms_normal_inputs import order as oms_order
from tests.unit.execution.oms_normal_inputs import position as oms_position
from tests.unit.sim import frame, order, simulation
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader_domain import exec_machine as machine
from trader_domain.exchange_models import Side, TimeInForce
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass, classify_read_outcome
from trader_domain.user_events import OrderEvent
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    OrderStore,
    RespType,
    StpMode,
    VenueOrder,
    VenueResult,
    WorkingType,
)
from trader_domain.venue_ports import DispatchToken

D = Decimal
DEADLINE = 10**15
SIM_DIFFERENCES = AllowedDifferences(
    reduce_only_without_position="EXPIRED_AFTER_ACCEPT",
    refused_order_queryable=True,
    adl_client_id_prefix="adl-SIM-",
    adl_execution_type="TRADE",
    client_id_reuse_switch=True,
    fault_catalogue=ALL_FAULTS,
    trigger_reject=True,
    adl_modelled=True,
)
# The Sim book is bid 99 / ask 101 around mark 100 (tests.unit.sim.frame).
_PRICES: dict[tuple[str, Level], str] = {
    ("BUY", "PASSIVE"): "98",
    ("BUY", "PASSIVE_2"): "97",
    ("BUY", "CROSSING"): "102",
    ("SELL", "PASSIVE"): "102",
    ("SELL", "PASSIVE_2"): "103",
    ("SELL", "CROSSING"): "98",
}
_OPERATION: dict[ContractFault, str] = {
    "CONNECT_FAIL": "submit_order",
    "RATE_429": "submit_order",
    "DROP_RESPONSE": "submit_order",
    "ERROR_1006": "submit_order",
    "QUERY_LAG": "order_by_client_id",
}


def _run[T](call: Coroutine[object, object, T]) -> T:
    return asyncio.run(call)


def _answer[T](result: VenueResult[T]) -> Answer:
    snapshot = result.snapshot
    status = getattr(snapshot, "status", None)
    return Answer(
        result.outcome.outcome_class,
        result.outcome.exchange_code,
        None if status is None else status.value,
    )


class SimUnderContract:
    """The contract adapter over the actual SimExchange ports (no private state is read)."""

    def __init__(self, *, reusable: bool) -> None:
        self.reusable = reusable
        self.allowed = SIM_DIFFERENCES
        self.exchange, self.profile = simulation(closed_client_id_reusable=reusable)
        self._serials: dict[str, int] = {}

    def _serial(self, name: str) -> int:
        return self._serials.setdefault(name, len(self._serials) + 1)

    def _request(
        self,
        name: str,
        *,
        side: Literal["BUY", "SELL"] = "BUY",
        level: Level | None = "PASSIVE",
        tif: Literal["GTC", "GTX"] = "GTC",
        reduce_only: bool = False,
    ) -> OrderRequest:
        return order(
            self.profile,
            serial=self._serial(name),
            side=Side(side),
            price=None if level is None else _PRICES[side, level],
            tif=None if level is None else TimeInForce(tif),
            reduce_only=reduce_only,
        )

    def _cid(self, name: str) -> str:
        return self._request(name).client_id

    def place(
        self,
        name: str,
        *,
        side: Literal["BUY", "SELL"] = "BUY",
        level: Level = "PASSIVE",
        tif: Literal["GTC", "GTX"] = "GTC",
        reduce_only: bool = False,
    ) -> Answer:
        req = self._request(name, side=side, level=level, tif=tif, reduce_only=reduce_only)
        return _answer(
            _run(
                self.exchange.submit_order(
                    DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
                )
            )
        )

    def query(self, name: str) -> Answer:
        return _answer(
            _run(
                self.exchange.order_by_client_id(
                    self.profile.key, self._cid(name), deadline_ns=DEADLINE
                )
            )
        )

    def cancel(self, name: str) -> Answer:
        req = self._request(name)
        cancel = CancelRequest(
            scope=req.scope,
            key=req.key,
            dispatch_key=req.dispatch_key,
            client_id=req.client_id,
            venue_order_id=None,
            store=OrderStore.ORDER,
        )
        return _answer(
            _run(
                self.exchange.cancel_order(
                    DispatchToken(cancel.dispatch_key), cancel, deadline_ns=DEADLINE
                )
            )
        )

    def amend(self, name: str, *, level: Level) -> Answer:
        req = self._request(name)
        amend = AmendRequest(
            scope=req.scope,
            key=req.key,
            dispatch_key=req.dispatch_key,
            envelope=None,
            client_id=req.client_id,
            venue_order_id=None,
            quantity=req.quantity,
            price=D(_PRICES["BUY", level]),
        )
        return _answer(
            _run(
                self.exchange.amend_order(
                    DispatchToken(amend.dispatch_key), amend, deadline_ns=DEADLINE
                )
            )
        )

    def rows(self, name: str) -> int:
        cid = self._cid(name)
        orders = _run(
            self.exchange.orders_since(self.profile.key, 0, until_ms=None, deadline_ns=DEADLINE)
        )
        assert orders.snapshot is not None
        return sum(row.client_id == cid for row in orders.snapshot)

    def fault_next(self, fault: ContractFault) -> None:
        self._schedule(Fault(FaultKind(fault), _OPERATION[fault], 0, None))

    def _schedule(self, fault: Fault) -> None:
        self.exchange.faults = FaultScript((*self.exchange.faults.remaining, fault))

    def seed_long(self) -> None:
        req = self._request("LONG", level=None)
        placed = _run(
            self.exchange.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
        )
        assert placed.snapshot is not None
        assert placed.snapshot.executed_quantity == 1

    def _stop(self, name: str) -> AlgoRequest:
        base = self._request(name)
        return AlgoRequest(
            scope=base.scope,
            key=base.key,
            dispatch_key=base.dispatch_key,
            envelope=None,
            client_id=base.client_id,
            side=Side.SELL,
            stp=StpMode.NONE,
            resp_type=RespType.RESULT,
            algo_type=AlgoType.STOP_MARKET,
            quantity=None,
            trigger_price=D(95),
            limit_price=None,
            tif=None,
            good_till_date_ms=None,
            working_type=WorkingType.MARK_PRICE,
            reduce_only=False,
            close_position=True,
            price_protect=False,
            callback_rate=None,
            activation_price=None,
        )

    def place_stop(self, name: str, *, reject_at_trigger: bool) -> Answer:
        if reject_at_trigger:
            self._schedule(Fault(FaultKind.ALGO_REJECT, "submit_algo", 0, None))
        stop = self._stop(name)
        return _answer(
            _run(
                self.exchange.submit_algo(
                    DispatchToken(stop.dispatch_key), stop, deadline_ns=DEADLINE
                )
            )
        )

    def cross_stop(self) -> None:
        now = self.exchange.clock.now_utc_ns() + 1
        current = self.exchange.cores[self.profile.key].frame
        assert current is not None
        self.exchange.observe(
            self.profile.key,
            frame(
                sequence=current.sequence + 1,
                now=now,
                mark="94",
                contract="94",
                bids=(("93", "100"),),
                asks=(("95", "100"),),
            ),
        )

    def algo_status(self, name: str) -> str | None:
        found = _run(
            self.exchange.algo_by_client_id(
                self.profile.key, self._stop(name).client_id, deadline_ns=DEADLINE
            )
        )
        return None if found.snapshot is None else found.snapshot.status.value

    def inject_adl(self) -> tuple[str, str]:
        row = self.exchange.inject_adl(self.profile.key, D(1), D(99), D(0))

        async def drain() -> list[OrderEvent]:
            return [
                event
                async for event in self.exchange.events()
                if isinstance(event, OrderEvent)
                and event.order_id == row.order_id
                and event.last_quantity is not None
            ]

        (event,) = _run(drain())
        assert event.client_id is not None
        return event.client_id, event.execution_type


class TestSimExchange(VenueContractSuite):
    @pytest.fixture
    def make_venue(self) -> VenueFactory:
        return SimUnderContract

    def test_native_result_is_exact_data_without_financial_float(self) -> None:
        async def scenario() -> None:
            exchange, p = simulation()
            req = order(p)
            result = await exchange.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=10**15
            )
            assert result.outcome.data_trustworthy
            assert result.snapshot is not None
            self.no_financial_float(result.snapshot.model_dump(mode="python"))
            assert result.snapshot.executed_quantity == 1
            assert result.snapshot.average_price == 101
            again = await exchange.submit_order(
                DispatchToken(req.dispatch_key), req, deadline_ns=10**15
            )
            assert not again.outcome.data_trustworthy
            assert again.snapshot is None
            assert (
                sum(call.executed for call in exchange.log if call.client_id == req.client_id) == 1
            )

        asyncio.run(scenario())


def _absence_facts(
    own: machine.OrderRecord, first: VenueResult[VenueOrder], second: VenueResult[VenueOrder]
) -> machine.AbsenceFacts:
    accepted = classify_read_outcome(http_status=200)

    def read[T](at: int, result: VenueResult[T]) -> machine.ReadObservation[T]:
        return machine.ReadObservation(own.scope, own.key, own.family, own.client_id, at, result)

    return machine.AbsenceFacts(
        not_found_first=read(READ1, first),
        not_found_second=read(READ2, second),
        open_orders=read(READ2, VenueResult(accepted, ())),
        all_orders=read(READ2, VenueResult(accepted, ())),
        trades=read(READ2, VenueResult(accepted, ())),
        position=read(READ2, VenueResult(accepted, own.pre_dispatch_position)),
        all_orders_since_exchange_ms=0,
        fills_cursor=own.fills_cursor,
        observed_mono_ns=READ2,
    )


def test_sim_not_found_answers_satisfy_the_e2_two_not_found_absence_rule() -> None:
    async def scenario() -> None:
        exchange, p = simulation(
            faults=(Fault(FaultKind.QUERY_LAG, "order_by_client_id", 0, None),)
        )
        absent = order(p)
        family = p.family
        own = oms_order(
            scope=p.capabilities.scope,
            key=p.key,
            family=family,
            client_id=absent.client_id,
            pre_dispatch_position=oms_position(
                p.capabilities.scope, key=p.key, family=family, margin_asset=p.margin_asset
            ),
            settle_window_ns=SETTLE,
        )
        # Two actual Sim reads of a client id it never received: the scheduled QUERY_LAG
        # answer, then the plain not-found answer. Each is the E1 -2013 STATE_CONFLICT.
        lag = await exchange.order_by_client_id(p.key, absent.client_id, deadline_ns=DEADLINE)
        missing = await exchange.order_by_client_id(p.key, absent.client_id, deadline_ns=DEADLINE)
        for result in (lag, missing):
            assert result.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
            assert result.outcome.exchange_code == -2013
            assert result.snapshot is None
        assert machine._two_not_found(own, _absence_facts(own, lag, missing), HORIZON)
        # The former Sim form (REJECTED with -2013) can never prove absence.
        old: VenueResult[VenueOrder] = VenueResult(
            ClassifiedOutcome(OutcomeClass.REJECTED, "sim:not_found", exchange_code=-2013), None
        )
        assert not machine._two_not_found(own, _absence_facts(own, old, old), HORIZON)

    asyncio.run(scenario())
