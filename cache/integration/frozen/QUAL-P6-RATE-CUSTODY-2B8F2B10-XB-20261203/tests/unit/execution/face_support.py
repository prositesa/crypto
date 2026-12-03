"""P-file 2 rig: the real ExecEngine and the REAL BinanceTradeFace over the in-memory FakeBinance.

No LIVE authority, network, signing or exchange truth. The face is built from the production
parts the service composes (the pinned WRITE_TABLE rows, the core RateGovernor behind
GovernorRateSource, a pinned registry row); its gate is FakeBinanceGate, sbox's gate.write in
front of the E6 in-memory FakeBinance wire model (tests/contract/venue), and its durable context
comes from the in-memory sink (MemoryDispatchContexts, the StoreDispatchContexts rules over the
MemoryJournal). So the face's own frame rebuild against the stored gate_request_sha256 and its
send cutoff run on every write. The venue's request log (FakeBinance.log), the frames handed to
the gate and the venue's user stream (FakeBinance.events) are the oracle.

Two USD-M instruments (the captured E6 filter rows of BTCUSDT and ETHUSDT), LIVE-book MANUAL
entries alternating between them, and ownership facts read from the sink and the venue
(NettingOccupancy: a row holding its reservation, a working order or a position), so the
engine's one-way netting decides real cases. The OMS ports stay the recording E2 publisher of
e11_support: the real OMS needs the FULL Store and the risk publication (OMS.__init__ refuses
any journal but DbJournal), which the in-memory sink of this plan line cannot carry inside its
3 s budget; the real OMS on the real Store is test_crash_points' and test_engine's.
"""

from dataclasses import dataclass, field, replace
from decimal import Decimal
from functools import cache
from typing import cast

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.faults import Fault, FaultKind, WireFaultError
from tests.contract.venue.fixtures import SYNTHETIC_API, SYNTHETIC_MAC, captured_rules, profile
from tests.contract.venue.wire_facts import SymbolRules, SyntheticSettings, WireRequest
from tests.unit.adapters.binance.test_parse_instrument_risk import spec as captured_spec
from tests.unit.adapters.binance.test_trade_face import PIN, RegistryData
from tests.unit.execution import test_plan as plan_cases
from tests.unit.execution.e11_support import (
    TIMING,
    AnsweringGate,
    Crash,
    CrashJournal,
    CrashPoint,
    Events,
    MemoryJournal,
    Publisher,
    RowOrders,
    SimAdmission,
    Uncertainty,
)
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.support import make_intent, make_verdict
from trader.adapters.base.face_context import (
    BeforeSend,
    DispatchContext,
    OutcomeObserver,
    RegistryBinding,
    RegistryInput,
)
from trader.adapters.base.sbox_client import request_frame
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for
from trader.adapters.binance.trade_face import BinanceTradeFace
from trader.execution.dispatch import send_window
from trader.execution.engine import ExecEngine, ExecJournal, acceptance_bounds
from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.sys.service.production_ports import DispatchContextError
from trader.sys.service.trade_rates import GovernorRateSource
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_plan import DispatchPlan, PlanFacts, plan_dispatch
from trader_domain.guard_wire import (
    FaultPhase,
    GateOutcome,
    GateOutcomeKind,
    GateRefusal,
    GuardCode,
    NotReadyReason,
    RefusalKind,
    SentAnswer,
    WriteRequest,
    decode,
)
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import UNSEALED
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import OrderRequest, VenueOrder, VenueResult, VenueScope
from trader_domain.venue_ports import DispatchToken, VenueWrites
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
SYMBOLS = ("BTCUSDT", "ETHUSDT")
"""Serial n trades SYMBOLS[n % 2]: the two captured USD-M rows of the E6 FakeBinance world."""
ETH_ENTRY = D("3000.00")
ETH_STOP = D("2955.00")
SCOPE = VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
ORDER_PATH = row_for(ContractVenue.USD_M, WriteOperation.ORDER_NEW).path
BOUNDS = acceptance_bounds(TIMING)
OPEN_STATUSES = frozenset({"NEW", "PARTIALLY_FILLED"})


@dataclass(frozen=True, slots=True)
class FaceEntry:
    """One decision: the intent, its sealed approval and RiskGate answer, the plan inputs and
    the client id the E2 plan gives its PRIMARY dispatch."""

    intent: TradeIntent
    approved: ApprovedOrderIntent
    answer: GateAnswer
    spec: InstrumentRiskSpec
    facts: PlanFacts
    client_id: str

    @property
    def key(self) -> DispatchKey:
        return DispatchKey(self.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)


FACE_APPROVALS: dict[str, ApprovedOrderIntent] = {}
FACE_ANSWERS: dict[str, GateAnswer] = {}
_ENTRIES: dict[str, FaceEntry] = {}


@cache
def face_entry(serial: int) -> FaceEntry:
    """A LIVE-book MANUAL entry on SYMBOLS[serial % 2] with a distinct trigger reference."""
    symbol = SYMBOLS[serial % 2]
    changes: dict[str, object] = {"symbol": symbol, "reference_symbol": symbol}
    if symbol == "ETHUSDT":
        changes |= {
            "entry_price": str(ETH_ENTRY),
            "invalidation_price": "2950.00",
            "protection": {
                "stop": {"trigger_price": str(ETH_STOP), "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        }
    intent = make_intent(
        book=RiskBook.LIVE.value,
        trigger_ref=f"face-entry-{serial}",
        origin=IntentOrigin.MANUAL.value,
        decision_id=None,
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        **changes,
    )
    verdict = make_verdict(intent_id=intent.intent_id, book=intent.book, venue=intent.venue)
    template = plan_cases.approval()
    update: dict[str, object] = {
        "intent_id": intent.intent_id,
        "book": RiskBook.LIVE,
        "verdict_hash": verdict.verdict_hash,
        "approval_hash": UNSEALED,
    }
    spec = make_spec()
    if symbol == "ETHUSDT":
        spec = captured_spec(symbol)
        assert template.provenance is not None
        update |= {
            "symbol": symbol,
            "family": spec.family,
            "quantity_step": spec.step,
            "price_tick": spec.tick,
            "entry_price": ETH_ENTRY,
            "margin_asset": spec.margin_asset,
            "stop": template.stop.model_copy(update={"trigger_price": ETH_STOP}),
            "provenance": template.provenance.model_copy(
                update={"worst_entry_price": ETH_ENTRY, "declared_stop": ETH_STOP}
            ),
        }
    approved = ApprovedOrderIntent.model_validate(
        template.model_copy(update=update).model_dump()
    ).sealed()
    assert approved.provenance is not None
    assert approved.provenance.origin is intent.origin
    assert approved.entry_price is not None
    facts = plan_cases.facts(approved)
    if symbol == "ETHUSDT":
        facts = replace(facts, liquidation_price=ETH_ENTRY * D("0.8"))
    planned = plan_dispatch(approved, spec, facts)
    assert isinstance(planned, DispatchPlan)
    assert planned.request.client_id is not None
    assert planned.request.key == InstrumentKey(ContractVenue.USD_M, symbol)
    answer = GateAnswer(verdict=verdict, approval=approved)
    entry = FaceEntry(intent, approved, answer, spec, facts, planned.request.client_id)
    FACE_APPROVALS[intent.intent_id] = approved
    FACE_ANSWERS[intent.intent_id] = answer
    _ENTRIES[intent.intent_id] = entry
    return entry


def entry_of(key: DispatchKey) -> FaceEntry:
    """The decision of a stored row."""
    return _ENTRIES[key.intent_id]


class FacePlans:
    """The decision's own instrument spec and market facts (always fresh here)."""

    async def inputs(
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        assert deadline_ns >= 0
        entry = _ENTRIES[approved.intent_id]
        assert entry.approved == approved
        assert entry.facts.dispatch_key == key
        return entry.spec, entry.facts


@cache
def _rules() -> tuple[SymbolRules, ...]:
    return captured_rules()


def fake_binance(clock: ManualClock) -> FakeBinance:
    """The E6 in-memory FakeBinance with the captured filter rows; marks at the entry prices
    (so the PERCENT_PRICE filter admits the IOC limits). Without a scripted fill the venue
    expires an IOC entry at placement."""
    settings = SyntheticSettings(
        wallet="100000",
        signature_key=SYNTHETIC_MAC,
        api_key=SYNTHETIC_API,
        require_signatures=False,
        initial_leverage=20,
        bracket_notional="1000000",
        ip_limit=2400,
        order_limit_10s=300,
        order_limit_1m=1200,
    )
    venue = FakeBinance(clock, switches=profile(), rules=_rules(), settings=settings)
    btc = plan_cases.approval().entry_price
    assert btc is not None
    venue.set_prices("fapi", "BTCUSDT", mark=str(btc), contract=str(btc))
    venue.set_prices("fapi", "ETHUSDT", mark=str(ETH_ENTRY), contract=str(ETH_ENTRY))
    return venue


class GateAnswerKind:
    """The gate-level answers the machine can ask for, beside the venue's own faults."""

    REFUSED = "GATE_REFUSED"
    NOT_READY = "GATE_NOT_READY_CLOCK"


def request_key(frame: WriteRequest) -> DispatchKey:
    """The dispatch key of a frame's deterministic request id (engine.request_id)."""
    intent_id, purpose, attempt, slice_ = frame.request_id.rsplit(".", 3)
    return DispatchKey(intent_id, DispatchPurpose(purpose), int(attempt), int(slice_))


class FakeBinanceGate:
    """sbox's gate.write over the in-memory FakeBinance (no signing; the fake checks none).

    The structured frame becomes the raw request of its pinned row (method, path, params); the
    fake's reply is the SENT answer; a wire fault is the gate FAULT of its phase. Every frame
    handed here is recorded as the WRITE event of its key with the engine instance (DP-1..DP-9);
    the face must hand it before its send cutoff.
    """

    def __init__(self, venue: FakeBinance, clock: ManualClock, events: Events) -> None:
        self.venue, self.clock, self.events = venue, clock, events
        self.rows = {row.endpoint_id: row for row in WRITE_TABLE}
        self.instance = ""
        self.next: str | None = None
        self.frames: list[tuple[WriteRequest, int]] = []

    async def write(
        self,
        proposed: WriteRequest,
        *,
        send_by_ns: int,
        deadline_ns: int,
        before_send: BeforeSend | None = None,
        on_outcome: OutcomeObserver | None = None,
    ) -> GateOutcome:
        del on_outcome  # This fixture has no suspension after constructing its reply.
        now = self.clock.monotonic_ns()
        assert now < send_by_ns <= deadline_ns  # DP-8 at the face: never at or after the cutoff
        if before_send is not None:
            before_send.consume(request_frame(proposed)[0])
        self.frames.append((proposed, now))
        self.events.add("WRITE", request_key(proposed), self.instance, now)
        answer, self.next = self.next, None
        if answer == GateAnswerKind.REFUSED:
            return _gate(
                proposed,
                GateOutcomeKind.REFUSED,
                refusal=GateRefusal(
                    code=GuardCode.ALLOWLIST, kind=RefusalKind.CATEGORICAL, retry_after_ms=None
                ),
            )
        if answer == GateAnswerKind.NOT_READY:
            return _gate(proposed, GateOutcomeKind.NOT_READY, not_ready=NotReadyReason.CLOCK)
        row = self.rows[proposed.endpoint_id]
        try:
            reply = self.venue.handle(
                WireRequest(row.method, row.path, tuple(proposed.params.items()))
            )
        except WireFaultError as error:
            return _gate(proposed, GateOutcomeKind.FAULT, fault_phase=FaultPhase(error.phase))
        sent = SentAnswer(
            status=reply.status,
            rate_headers=dict(reply.headers),
            body=reply.body.decode("utf-8"),
            sign_ts=self.clock.now_utc_ns() // NS_PER_MS,
        )
        return _gate(proposed, GateOutcomeKind.SENT, sent=sent)

    def fault_next(self, kind: str) -> None:
        """The next frame meets this fault: a FakeBinance fault on the order route, or a gate
        refusal or NOT_READY answer."""
        if kind in {GateAnswerKind.REFUSED, GateAnswerKind.NOT_READY}:
            self.next = kind
            return
        self.venue.faults.append(Fault(FaultKind(kind), ORDER_PATH, "POST"))


def _gate(
    proposed: WriteRequest,
    outcome: GateOutcomeKind,
    *,
    sent: SentAnswer | None = None,
    refusal: GateRefusal | None = None,
    not_ready: NotReadyReason | None = None,
    fault_phase: FaultPhase | None = None,
) -> GateOutcome:
    return GateOutcome(
        request_id=proposed.request_id,
        outcome=outcome,
        sent=sent,
        refusal=refusal,
        not_ready=not_ready,
        fault_phase=fault_phase,
    )


class MemoryDispatchContexts:
    """The face's durable context from the in-memory sink, under the StoreDispatchContexts
    rules: only a SENT row of the CURRENT kernel boot, never at or after the dispatcher's send
    cutoff, and the cutoff is the face's frame-write deadline."""

    def __init__(self, sink: MemoryJournal, clock: ManualClock, *, boot_id: str) -> None:
        self.sink, self.clock, self.boot_id = sink, clock, boot_id

    async def context(self, key: DispatchKey, *, deadline_ns: int) -> DispatchContext | None:
        now = self.clock.monotonic_ns()
        if deadline_ns <= now:
            raise DispatchContextError("DISPATCH_CONTEXT_DEADLINE_REFUSED")
        record = self.sink.record(key)
        if record is None or self.sink.dispatch_state(key) != "SENT":
            return None
        cutoff, _ = send_window(record, BOUNDS)
        if record.tx2_boot_id != self.boot_id or cutoff <= now:
            raise DispatchContextError("DISPATCH_CONTEXT_STALE_TX2")
        wire = decode(WriteRequest, record.canonical_request)
        return DispatchContext(
            key=record.key,
            scope=record.scope,
            instrument=record.instrument,
            request_id=wire.request_id,
            client_id=wire.client_id,
            envelope=wire.envelope,
            gate_request_sha256=record.gate_request_sha256,
            send_by_ns=cutoff,
        )


class NettingOccupancy:
    """One-way netting facts (P5 E11): an instrument is owned while a row on it holds its
    reservation (CREATED, or SENT with its outcome open) or the venue holds a working order or
    a position on it. Every owner here is MANUAL, the machine's only origin."""

    def __init__(self, sink: MemoryJournal, venue: FakeBinance) -> None:
        self.sink, self.venue = sink, venue

    def owners(self) -> dict[InstrumentKey, IntentOrigin]:
        owned: dict[InstrumentKey, IntentOrigin] = {}
        for key in self.sink.load_keys():
            record = self.sink.record(key)
            assert record is not None
            if self.sink.dispatch_state(key) in {"CREATED", "SENT"}:
                owned[record.instrument] = IntentOrigin.MANUAL
        for (segment, symbol), quantity in self.venue.positions.items():
            if segment == "fapi" and quantity != 0:
                owned[InstrumentKey(ContractVenue.USD_M, symbol)] = IntentOrigin.MANUAL
        for order in self.venue.orders.values():
            if order.segment == "fapi" and order.status in OPEN_STATUSES:
                owned[InstrumentKey(ContractVenue.USD_M, order.symbol)] = IntentOrigin.MANUAL
        return owned

    def occupied(self, intent: TradeIntent) -> OccupiedInstruments:
        assert type(intent) is TradeIntent
        return OccupiedInstruments(self.owners())


class AnswerCrash:
    """The face as VenueWrites; CP-2b crashes after its answer came back, before it is read."""

    def __init__(self, face: BinanceTradeFace, crash: Crash) -> None:
        self.face, self.crash = face, crash

    @property
    def scope(self) -> VenueScope:
        return self.face.scope

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        result = await self.face.submit_order(token, request, deadline_ns=deadline_ns)
        self.crash.hit(CrashPoint.CP2B)
        return result


@dataclass
class FaceRig:
    """The machine's world: one clock, the FakeBinance, the in-memory sink, the gate."""

    clock: ManualClock
    venue: FakeBinance
    sink: MemoryJournal
    events: Events = field(default_factory=Events)
    crash: Crash = field(default_factory=Crash)
    uncertainty: Uncertainty = field(default_factory=Uncertainty)
    intake: IntentIntake = field(default_factory=lambda: IntentIntake(AnsweringGate(FACE_ANSWERS)))
    boots: int = 0
    instances: int = 0
    admission: SimAdmission | None = None
    publisher: Publisher | None = None
    gate: FakeBinanceGate = field(init=False)
    occupancy: NettingOccupancy = field(init=False)

    def __post_init__(self) -> None:
        self.gate = FakeBinanceGate(self.venue, self.clock, self.events)
        self.occupancy = NettingOccupancy(self.sink, self.venue)

    def boot_id(self) -> str:
        """The current KERNEL boot id (the row's tx2_boot_id)."""
        return f"boot-face-{self.boots}"

    def instance(self) -> str:
        return f"{self.boot_id()}#{self.instances}"

    def engine(self, *, reboot: bool = False) -> ExecEngine:
        """A NEW engine instance and face (a restart of core: a fresh local rate governor) over
        the same sink and venue; the kernel boot id stays unless ``reboot``."""
        self.instances += 1
        if reboot or self.boots == 0:
            self.boots += 1
        boot, instance = self.boot_id(), self.instance()
        self.gate.instance = instance
        journal = CrashJournal(self.sink, self.crash, self.events, self.clock, instance)
        self.admission = SimAdmission(journal)
        self.admission.override = FACE_APPROVALS
        self.publisher = Publisher(self.sink, self.crash)
        row = row_for(ContractVenue.USD_M, WriteOperation.ORDER_NEW)
        face = BinanceTradeFace(
            SCOPE,
            self.clock,
            rows=WRITE_TABLE,
            gate=self.gate,
            registry=RegistryInput(RegistryData(RegistryBinding(row, PIN)), PIN),
            contexts=MemoryDispatchContexts(self.sink, self.clock, boot_id=boot),
            rates=GovernorRateSource(
                RateGovernor(
                    {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)},
                    self.clock,
                    WeightBudget,
                )
            ),
        )
        return ExecEngine(
            clock=self.clock,
            journal=cast("ExecJournal", journal),
            writes=cast("VenueWrites", AnswerCrash(face, self.crash)),
            rows=WRITE_TABLE,
            admission=self.admission,
            plans=FacePlans(),
            uncertainty=self.uncertainty,
            orders=RowOrders(self.sink),
            oms=self.publisher,
            outcomes=self.publisher,
            occupancy=self.occupancy,
            intake=self.intake,
            timing=TIMING,
            boot_id=boot,
        )
