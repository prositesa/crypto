"""The actual keyless Paper native adapter, not a copied Sim/FakeBinance producer.

``TestPaperVenue`` runs the shared ``VenueContractSuite`` on PaperVenue (plan E15, its
"VenueContractSuite subclass"). The adapter uses the D-37 parity configuration (measured latency 0,
faults only when a test schedules one, a static book) and only the public Paper ports; every
answer is the E1 classification PaperVenue returns. The differences PaperVenue shows are stated in
``PAPER_DIFFERENCES``, each with its plan reason.
"""

import asyncio
from collections.abc import Coroutine, Iterator
from contextlib import ExitStack
from decimal import Decimal
from itertools import count
from pathlib import Path
from typing import Literal

import pytest

from tests.contract.venue.suite import (
    AllowedDifferences,
    Answer,
    ContractFault,
    Level,
    VenueContractSuite,
    VenueFactory,
)
from tests.unit.paper import DEADLINE, Rig, order, rig
from trader.adapters.paper.wire import Fault
from trader_domain.exchange_models import Side, TimeInForce
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    client_id,
)
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    OrderStatus,
    OrderStore,
    RespType,
    StpMode,
    VenueResult,
    WorkingType,
)
from trader_domain.venue_ports import DispatchToken

D = Decimal
PAPER_DIFFERENCES = AllowedDifferences(
    # The shared VenueCore accepts a reduce-only order and expires it (er REDUCE_ONLY) when it
    # would execute without a position; the OMS handles that EXPIRED (plan O14, er 4).
    reduce_only_without_position="EXPIRED_AFTER_ACCEPT",
    refused_order_queryable=True,
    # Read only when adl_modelled; plan section 8: "ADL: not modelled in PAPER".
    adl_client_id_prefix="",
    adl_execution_type="TRADE",
    client_id_reuse_switch=False,
    fault_catalogue=frozenset({"CONNECT_FAIL", "DROP_RESPONSE"}),
    trigger_reject=False,
    adl_modelled=False,
)
# The Paper wire faults of plan section 8 that are the contract's connect failure and lost reply.
_WIRE: dict[ContractFault, Fault] = {
    "CONNECT_FAIL": "BEFORE_NOT_SENT",
    "DROP_RESPONSE": "AFTER_LOST_REPLY",
}
# The Paper rig's book is bid 99 / ask 101 around mark 100 (tests.unit.paper.Inputs).
_PRICES: dict[tuple[str, Level], str] = {
    ("BUY", "PASSIVE"): "98",
    ("BUY", "PASSIVE_2"): "97",
    ("BUY", "CROSSING"): "102",
    ("SELL", "PASSIVE"): "102",
    ("SELL", "PASSIVE_2"): "103",
    ("SELL", "CROSSING"): "98",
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


class _NextFault:
    """The one wire fault a test scheduled for the next Paper write, then none."""

    def __init__(self) -> None:
        self.pending: Fault = "NONE"

    def choose(self, *, seed: int, counter: int, rate: Decimal) -> Fault:
        del seed, counter, rate
        fault, self.pending = self.pending, "NONE"
        return fault


class PaperUnderContract:
    """The contract adapter over the actual PaperVenue ports (no private state is read).

    A name is one fixed native client id; every operation is a new dispatch identity (a new
    attempt), as the OMS sends a resend, so a resend reaches the venue instead of answering
    from Paper's durable dispatch replay.
    """

    def __init__(self, stack: ExitStack, directory: Path, *, reusable: bool) -> None:
        if reusable:
            raise AssertionError("PaperVenue states no client id reuse switch")
        self.reusable: bool = reusable
        self.allowed = PAPER_DIFFERENCES
        self.rig: Rig = stack.enter_context(rig(directory, rtt_ms=0.0))
        self.faults = _NextFault()
        self.rig.wire.faults = self.faults
        self.profile = self.rig.settings.profiles[0]
        self._serials: dict[str, int] = {}
        self._attempts = count()

    def _serial(self, name: str) -> int:
        return self._serials.setdefault(name, len(self._serials) + 1)

    def _key(self, name: str, purpose: DispatchPurpose) -> DispatchKey:
        intent = "ti_" + "0" * 25 + str(self._serial(name))
        return DispatchKey(intent, purpose, next(self._attempts), 0)

    def _request(
        self,
        name: str,
        *,
        side: Literal["BUY", "SELL"] = "BUY",
        level: Level | None = "PASSIVE",
        tif: Literal["GTC", "GTX"] = "GTC",
        reduce_only: bool = False,
    ) -> OrderRequest:
        base = order(
            self.profile,
            serial=self._serial(name),
            side=Side(side),
            price=None if level is None else _PRICES[side, level],
            reduce_only=reduce_only,
        )
        return OrderRequest.model_validate(
            {
                **dict(base),
                "dispatch_key": self._key(name, DispatchPurpose.PRIMARY),
                "tif": None if level is None else TimeInForce(tif),
            },
            strict=True,
        )

    def _cid(self, name: str) -> str:
        return order(self.profile, serial=self._serial(name)).client_id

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
                self.rig.venue.submit_order(
                    DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
                )
            )
        )

    def query(self, name: str) -> Answer:
        return _answer(
            _run(
                self.rig.venue.order_by_client_id(
                    self.profile.key, self._cid(name), deadline_ns=DEADLINE
                )
            )
        )

    def cancel(self, name: str) -> Answer:
        cancel = CancelRequest(
            scope=self.profile.capabilities.scope,
            key=self.profile.key,
            dispatch_key=self._key(name, DispatchPurpose.CANCEL_ENTRY),
            client_id=self._cid(name),
            venue_order_id=None,
            store=OrderStore.ORDER,
        )
        return _answer(
            _run(
                self.rig.venue.cancel_order(
                    DispatchToken(cancel.dispatch_key), cancel, deadline_ns=DEADLINE
                )
            )
        )

    def amend(self, name: str, *, level: Level) -> Answer:
        amend = AmendRequest(
            scope=self.profile.capabilities.scope,
            key=self.profile.key,
            dispatch_key=self._key(name, DispatchPurpose.AMEND),
            envelope=None,
            client_id=self._cid(name),
            venue_order_id=None,
            quantity=D(1),
            price=D(_PRICES["BUY", level]),
        )
        return _answer(
            _run(
                self.rig.venue.amend_order(
                    DispatchToken(amend.dispatch_key), amend, deadline_ns=DEADLINE
                )
            )
        )

    def rows(self, name: str) -> int:
        cid = self._cid(name)
        orders = _run(
            self.rig.venue.orders_since(self.profile.key, 0, until_ms=None, deadline_ns=DEADLINE)
        )
        assert orders.snapshot is not None
        return sum(row.client_id == cid for row in orders.snapshot)

    def fault_next(self, fault: ContractFault) -> None:
        assert fault in self.allowed.fault_catalogue, fault
        self.faults.pending = _WIRE[fault]

    def seed_long(self) -> None:
        req = self._request("LONG", level=None)
        placed = _run(
            self.rig.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
        )
        assert placed.snapshot is not None
        assert placed.snapshot.executed_quantity == 1

    def _stop(self, name: str) -> AlgoRequest:
        identity = DispatchKey(
            "ti_" + "0" * 25 + str(self._serial(name)), DispatchPurpose.PROTECT_STOP, 0, 0
        )
        return AlgoRequest(
            scope=self.profile.capabilities.scope,
            key=self.profile.key,
            dispatch_key=identity,
            envelope=None,
            client_id=client_id(
                identity, ClientIdRole.STP, BookLetter.PAPER, self.profile.key.segment, 0
            ),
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
        assert not reject_at_trigger, "the Paper wire scripts no reject at trigger"
        stop = self._stop(name)
        return _answer(
            _run(
                self.rig.venue.submit_algo(
                    DispatchToken(stop.dispatch_key), stop, deadline_ns=DEADLINE
                )
            )
        )

    def cross_stop(self) -> None:
        inputs = self.rig.inputs
        self.rig.clock.advance_ns(1_000_000)
        inputs.mark = D(94)
        inputs.bids = ((D(93), D(100)),)
        inputs.asks = ((D(95), D(100)),)
        inputs.publish(new_book=True)
        _run(self.rig.venue.refresh())

    def algo_status(self, name: str) -> str | None:
        found = _run(
            self.rig.venue.algo_by_client_id(
                self.profile.key, self._stop(name).client_id, deadline_ns=DEADLINE
            )
        )
        return None if found.snapshot is None else found.snapshot.status.value

    def inject_adl(self) -> tuple[str, str]:
        raise AssertionError("plan section 8: ADL is not modelled in PAPER")


class TestPaperVenue(VenueContractSuite):
    @pytest.fixture
    def make_venue(self, tmp_path: Path) -> Iterator[VenueFactory]:
        with ExitStack() as stack:
            directories = count()

            def factory(*, reusable: bool) -> PaperUnderContract:
                directory = tmp_path / f"paper-{next(directories)}"
                return PaperUnderContract(stack, directory, reusable=reusable)

            yield factory

    def test_committed_paper_native_result_has_no_financial_float(self, tmp_path: Path) -> None:
        async def scenario() -> None:
            with rig(tmp_path / "paper") as r:
                req = order(r.settings.profiles[0])
                answer = await r.venue.submit_order(
                    DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
                )
                assert answer.outcome.data_trustworthy
                assert answer.snapshot is not None
                assert answer.snapshot.scope.book is RiskBook.PAPER
                self.no_financial_float(answer.snapshot.model_dump(mode="python"))
                r.restart()
                found = await r.venue.order_by_client_id(
                    req.key, req.client_id, deadline_ns=DEADLINE
                )
                assert found.snapshot == answer.snapshot

        asyncio.run(scenario())

    def test_liquidation_row_never_answers_an_own_client_id(self, tmp_path: Path) -> None:
        """The Paper counterpart of the ADL contract: the exchange liquidation row's typed
        template copies the last own request, yet only the own row answers that client id."""

        async def scenario() -> None:
            with rig(tmp_path / "paper", collateral="20") as r:
                p = r.settings.profiles[0]
                entry = order(p)
                await r.venue.submit_order(
                    DispatchToken(entry.dispatch_key), entry, deadline_ns=DEADLINE
                )
                r.inputs.publish()
                await r.venue.refresh()
                close = order(p, serial=2, price="120", side=Side.SELL, reduce_only=True)
                working = await r.venue.submit_order(
                    DispatchToken(close.dispatch_key), close, deadline_ns=DEADLINE
                )
                assert working.snapshot is not None
                assert working.snapshot.status is OrderStatus.NEW
                r.inputs.mark = D(70)
                r.inputs.publish()
                await r.venue.refresh()
                rows = await r.venue.orders_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE)
                assert rows.snapshot is not None
                (liquidation,) = (
                    row for row in rows.snapshot if row.ownership is Ownership.EXCHANGE_LIQUIDATION
                )
                assert liquidation.client_id == liquidation.order_id
                assert liquidation.client_id.startswith("autoclose-PAPER-")
                assert sum(row.client_id == close.client_id for row in rows.snapshot) == 1
                found = await r.venue.order_by_client_id(
                    p.key, close.client_id, deadline_ns=DEADLINE
                )
                assert found.snapshot is not None
                assert found.snapshot.order_id == working.snapshot.order_id
                assert found.snapshot.ownership is Ownership.OWN
                assert found.snapshot.status is OrderStatus.CANCELED
                cancel = CancelRequest(
                    scope=close.scope,
                    key=close.key,
                    dispatch_key=DispatchKey(
                        close.dispatch_key.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, 0
                    ),
                    client_id=close.client_id,
                    venue_order_id=None,
                    store=OrderStore.ORDER,
                )
                refused = await r.venue.cancel_order(
                    DispatchToken(cancel.dispatch_key), cancel, deadline_ns=DEADLINE
                )
                assert refused.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
                assert refused.outcome.exchange_code == -2011
                assert refused.snapshot is None

        asyncio.run(scenario())
