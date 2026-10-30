"""Independent wire assertions shared by E6 fidelity and later venue consumers.

``VenueContractSuite`` is the one contract every venue double answers (P5 E6/E8/E10/E15): its
``test_contract_*`` methods run, unchanged, on each subclass's ``make_venue`` fixture (FakeBinance,
SimExchange, and later PaperVenue and BinanceTradeFace). Each venue is driven through a small
adapter (``VenueUnderContract``) and every answer is classified by the E1 classifiers, so the
OMS-visible class and native code are compared, not a venue's private shape. A difference that
the contract allows is never silent: it is a field of ``AllowedDifferences`` that each subclass
states explicitly, and the test asserts the venue's own stated value.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal, Protocol

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.wire_facts import WireReply, WireRequest
from trader_domain.outcomes import OutcomeClass

Level = Literal["PASSIVE", "PASSIVE_2", "CROSSING"]
"""A price relative to the venue's own synthetic book: PASSIVE and PASSIVE_2 never execute at
once (PASSIVE_2 is a second, different passive price); CROSSING would execute at once."""
ContractFault = Literal["CONNECT_FAIL", "RATE_429", "DROP_RESPONSE", "ERROR_1006", "QUERY_LAG"]
"""RC 9.1 faults with the same name on every venue: the first four on the next placement,
QUERY_LAG on the next order query."""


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


@dataclass(frozen=True, slots=True)
class Answer:
    """One venue answer as the OMS sees it: E1 class, native code, native status if trusted."""

    outcome: OutcomeClass
    code: int | None
    status: str | None


@dataclass(frozen=True, slots=True)
class AllowedDifferences:
    """Every reviewed difference a venue may show under this contract (none is a vendor fact).

    ``reduce_only_without_position``: FakeBinance refuses at placement (-2022); the shared
    VenueCore accepts and expires the order when it would execute (PaperVenue relies on it).
    ``refused_order_queryable``: VenueCore keeps a matching refusal (-5022) as a queryable
    REJECTED row; FakeBinance keeps no row. ``adl_client_id_prefix``/``adl_execution_type``:
    plan section 8 names the synthetic exchange-generated rows; FakeBinance follows Binance's
    ``adl_autoclose-`` / CALCULATED form.

    ``client_id_reuse_switch``: FakeBinance and SimExchange take the closed-client-id reuse
    switch; PaperVenue has no such setting (no paper.* key, plan E15) and keeps VenueCore's
    conservative default, so only the non-reusable venue is run. ``fault_catalogue``: the
    contract faults the venue injects; PaperVenue's plan section 8 wire has only a not-sent
    connect failure (BEFORE_NOT_SENT) and a lost reply after the commit (AFTER_LOST_REPLY), no
    429, -1006 or query lag. ``trigger_reject``: the venue can script a conditional REJECTED
    at its trigger (FakeBinance/Sim ALGO_REJECT; the Paper wire has none). ``adl_modelled``:
    plan section 8, "ADL: not modelled in PAPER (documented); injected in SIM".
    """

    reduce_only_without_position: Literal["REJECTED_-2022", "EXPIRED_AFTER_ACCEPT"]
    refused_order_queryable: bool
    adl_client_id_prefix: str
    adl_execution_type: Literal["CALCULATED", "TRADE"]
    client_id_reuse_switch: bool
    fault_catalogue: frozenset[ContractFault]
    trigger_reject: bool
    adl_modelled: bool


class VenueUnderContract(Protocol):
    """One fresh synthetic venue with one instrument, a book around its mark, and no position.

    Orders are LIMIT with one fixed quantity; ``name`` maps to one fixed native client id.
    """

    reusable: bool
    allowed: AllowedDifferences

    def place(
        self,
        name: str,
        *,
        side: Literal["BUY", "SELL"] = "BUY",
        level: Level = "PASSIVE",
        tif: Literal["GTC", "GTX"] = "GTC",
        reduce_only: bool = False,
    ) -> Answer: ...

    def query(self, name: str) -> Answer: ...

    def cancel(self, name: str) -> Answer: ...

    def amend(self, name: str, *, level: Level) -> Answer: ...

    def rows(self, name: str) -> int: ...

    def fault_next(self, fault: ContractFault) -> None: ...

    def seed_long(self) -> None: ...

    def place_stop(self, name: str, *, reject_at_trigger: bool) -> Answer: ...

    def cross_stop(self) -> None: ...

    def algo_status(self, name: str) -> str | None: ...

    def inject_adl(self) -> tuple[str, str]:
        """Close the long by ADL; the ADL fill event's (client id, execution type)."""
        ...


class VenueFactory(Protocol):
    def __call__(self, *, reusable: bool) -> VenueUnderContract: ...


ALL_FAULTS: frozenset[ContractFault] = frozenset(
    {"CONNECT_FAIL", "RATE_429", "DROP_RESPONSE", "ERROR_1006", "QUERY_LAG"}
)


def _both(make_venue: VenueFactory) -> Iterator[VenueUnderContract]:
    first = make_venue(reusable=False)
    yield first
    if first.allowed.client_id_reuse_switch:
        yield make_venue(reusable=True)


ACCEPTED = OutcomeClass.ACCEPTED
STATE_CONFLICT = OutcomeClass.STATE_CONFLICT


class VenueContractSuite:
    """Contract-level observations, independent of OMS/risk/reducer decisions.

    A subclass defines the fixture ``make_venue`` (a ``VenueFactory``).
    """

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

    def test_contract_working_client_id_is_a_4116_state_conflict(
        self, make_venue: VenueFactory
    ) -> None:
        for venue in _both(make_venue):
            assert venue.place("A") == Answer(ACCEPTED, None, "NEW")
            assert venue.place("A") == Answer(STATE_CONFLICT, -4116, None)
            assert venue.rows("A") == 1

    def test_contract_terminal_client_id_reuse_follows_the_switch(
        self, make_venue: VenueFactory
    ) -> None:
        for venue in _both(make_venue):
            venue.place("A")
            assert venue.cancel("A") == Answer(ACCEPTED, None, "CANCELED")
            again = venue.place("A")
            if venue.reusable:
                # The resend executes again; the id then answers with its latest row.
                assert again == Answer(ACCEPTED, None, "NEW")
                assert venue.rows("A") == 2
                assert venue.query("A") == Answer(ACCEPTED, None, "NEW")
                assert venue.cancel("A") == Answer(ACCEPTED, None, "CANCELED")
                assert venue.query("A") == Answer(ACCEPTED, None, "CANCELED")
            else:
                assert again == Answer(STATE_CONFLICT, -4116, None)
                assert venue.rows("A") == 1
                assert venue.query("A") == Answer(ACCEPTED, None, "CANCELED")

    def test_contract_unknown_client_id_is_a_2013_not_found(self, make_venue: VenueFactory) -> None:
        venue = make_venue(reusable=False)
        assert venue.query("Z") == Answer(STATE_CONFLICT, -2013, None)
        assert venue.cancel("Z") == Answer(STATE_CONFLICT, -2013, None)

    def test_contract_query_lag_is_a_not_found_before_the_order(
        self, make_venue: VenueFactory
    ) -> None:
        venue = make_venue(reusable=False)
        venue.place("A")
        if "QUERY_LAG" in venue.allowed.fault_catalogue:
            venue.fault_next("QUERY_LAG")
            assert venue.query("A") == Answer(STATE_CONFLICT, -2013, None)
        assert venue.query("A") == Answer(ACCEPTED, None, "NEW")

    def test_contract_cancel_of_a_terminal_order_is_a_2011_state_conflict(
        self, make_venue: VenueFactory
    ) -> None:
        venue = make_venue(reusable=False)
        venue.place("A")
        assert venue.cancel("A") == Answer(ACCEPTED, None, "CANCELED")
        assert venue.cancel("A") == Answer(STATE_CONFLICT, -2011, None)
        assert venue.query("A") == Answer(ACCEPTED, None, "CANCELED")

    def test_contract_amend_unchanged_moved_crossing_and_terminal(
        self, make_venue: VenueFactory
    ) -> None:
        venue = make_venue(reusable=False)
        assert venue.place("A", tif="GTX") == Answer(ACCEPTED, None, "NEW")
        assert venue.amend("A", level="PASSIVE") == Answer(STATE_CONFLICT, -5027, None)
        assert venue.amend("A", level="PASSIVE_2") == Answer(ACCEPTED, None, "NEW")
        # Binance modify: a post-only price that would execute at once cancels the order.
        assert venue.amend("A", level="CROSSING") == Answer(ACCEPTED, None, "CANCELED")
        assert venue.query("A") == Answer(ACCEPTED, None, "CANCELED")
        assert venue.amend("A", level="PASSIVE") == Answer(STATE_CONFLICT, -2011, None)

    def test_contract_new_crossing_post_only_is_a_5022_refusal(
        self, make_venue: VenueFactory
    ) -> None:
        venue = make_venue(reusable=False)
        assert venue.place("A", tif="GTX", level="CROSSING") == Answer(
            OutcomeClass.REJECTED, -5022, None
        )
        if venue.allowed.refused_order_queryable:
            assert venue.query("A") == Answer(ACCEPTED, None, "REJECTED")
        else:
            assert venue.query("A") == Answer(STATE_CONFLICT, -2013, None)

    def test_contract_reduce_only_without_a_position(self, make_venue: VenueFactory) -> None:
        venue = make_venue(reusable=False)
        answer = venue.place("A", reduce_only=True)
        if venue.allowed.reduce_only_without_position == "REJECTED_-2022":
            assert answer == Answer(OutcomeClass.REJECTED, -2022, None)
        else:
            assert answer == Answer(ACCEPTED, None, "EXPIRED")

    def test_contract_unsent_faults_leave_no_order(self, make_venue: VenueFactory) -> None:
        expected: tuple[tuple[ContractFault, OutcomeClass], ...] = (
            ("CONNECT_FAIL", OutcomeClass.NOT_SENT),
            ("RATE_429", OutcomeClass.RATE_LIMITED),
        )
        ran = 0
        for fault, outcome in expected:
            venue = make_venue(reusable=False)
            if fault not in venue.allowed.fault_catalogue:
                continue
            ran += 1
            venue.fault_next(fault)
            assert venue.place("A").outcome is outcome, fault
            assert venue.rows("A") == 0
            assert venue.query("A") == Answer(STATE_CONFLICT, -2013, None)
        assert ran, "every venue models at least one fault that leaves no order"

    def test_contract_unknown_outcome_faults_keep_the_executed_order(
        self, make_venue: VenueFactory
    ) -> None:
        faults: tuple[tuple[ContractFault, int | None], ...] = (
            ("DROP_RESPONSE", None),
            ("ERROR_1006", -1006),
        )
        ran = 0
        for fault, code in faults:
            venue = make_venue(reusable=False)
            if fault not in venue.allowed.fault_catalogue:
                continue
            ran += 1
            venue.fault_next(fault)
            assert venue.place("A") == Answer(OutcomeClass.INDETERMINATE, code, None), fault
            assert venue.rows("A") == 1
            assert venue.query("A") == Answer(ACCEPTED, None, "NEW")
        assert ran, "every venue models at least one fault after which the order exists"

    def test_contract_conditional_reject_happens_at_its_trigger(
        self, make_venue: VenueFactory
    ) -> None:
        for reject in (False, True):
            venue = make_venue(reusable=False)
            if reject and not venue.allowed.trigger_reject:
                continue
            venue.seed_long()
            assert venue.place_stop("S", reject_at_trigger=reject) == Answer(ACCEPTED, None, "NEW")
            assert venue.algo_status("S") == "NEW"
            venue.cross_stop()
            assert venue.algo_status("S") == ("REJECTED" if reject else "TRIGGERED")

    def test_contract_adl_row_never_answers_an_own_client_id(
        self, make_venue: VenueFactory
    ) -> None:
        venue = make_venue(reusable=False)
        venue.seed_long()
        assert venue.place("A", side="SELL", reduce_only=True) == Answer(ACCEPTED, None, "NEW")
        if venue.allowed.adl_modelled:
            client_id, execution = venue.inject_adl()
            assert client_id.startswith(venue.allowed.adl_client_id_prefix)
            assert execution == venue.allowed.adl_execution_type
        assert venue.rows("A") == 1
        assert venue.cancel("A") == Answer(ACCEPTED, None, "CANCELED")
        assert venue.query("A") == Answer(ACCEPTED, None, "CANCELED")
