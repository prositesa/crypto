"""One real core process, killed without cleanup, then restarted on the same FULL DB.

This is a test-only synthetic gate, not SafeBox admission or LIVE authority.
BinanceTradeFace, StoreDispatchContexts, native Risk TX1, DbJournal, OMS and the
production single-use TLS transport are real. Only the parent FakeBinance is an
exchange. The explicit rehearsal selector is the only transport destination.
CP-C is post genuine QUERY/FULL ACK, before the original face result is consumed.
"""

import asyncio
import json
import os
import ssl
import sys
import threading
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import cast
from urllib.parse import parse_qsl, urlencode

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from tests.unit.adapters.binance.test_recon_reads import LISTING  # noqa: E402
from tests.unit.adapters.binance.test_trade_face import PIN, RegistryData  # noqa: E402
from tests.unit.execution.e11_support import (  # noqa: E402
    AnsweringGate,
    Crash,
    CrashPoint,
    Publisher,
    RowOrders,
    SimAdmission,
    SimPlans,
    Vacant,
)
from tests.unit.execution.face_support import face_entry  # noqa: E402
from tests.unit.execution.test_engine import (  # noqa: E402
    BOUNDS,
    DEADLINE,
    START_MONO,
    TIMING,
    NativeAdmission,
    NativePlans,
    Uncertainty,
)
from tests.unit.execution.test_reservations_handoff import (  # noqa: E402
    HandoffRig,
    HandoffSource,
    clock_config,
    live_world,
)
from tests.unit.risk.test_engine_evaluate import RELEASE  # noqa: E402
from trader.adapters.base.face_context import RegistryBinding, RegistryInput  # noqa: E402
from trader.adapters.base.sbox_verbs import GateReadRequest  # noqa: E402
from trader.adapters.binance.budget import WeightBudget  # noqa: E402
from trader.adapters.binance.recon_reads import BinanceReconReads  # noqa: E402
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for  # noqa: E402
from trader.adapters.binance.trade_face import BinanceTradeFace  # noqa: E402
from trader.execution.engine import ExecEngine  # noqa: E402
from trader.execution.intake import IntentIntake, OccupiedInstruments  # noqa: E402
from trader.execution.oms import OMS, OrderOutcomeTransition, OrderTransition  # noqa: E402
from trader.execution.rate import RateGovernor, VenueRatePolicy  # noqa: E402
from trader.risk.engine import RiskEngine  # noqa: E402
from trader.risk.memory_store import PreparedStateEvents, StateEventsCommitted  # noqa: E402
from trader.store import core_database_settings  # noqa: E402
from trader.store.audit_db import AuditLog  # noqa: E402
from trader.store.connection import WriterConnection  # noqa: E402
from trader.store.journal_db import DbJournal  # noqa: E402
from trader.store.repos.base import load_row  # noqa: E402
from trader.store.repos.models import OrderRow  # noqa: E402
from trader.store.repos.native import intent_copy  # noqa: E402
from trader.store.repos.reservations import ledger_data  # noqa: E402
from trader.store.runtime import ExecutionStoreRuntime  # noqa: E402
from trader.sys.power.boot import read_boot_id  # noqa: E402
from trader.sys.service.exec_wiring import compose_trade_face  # noqa: E402
from trader.sys.service.oms_publication import NativeOmsPublication  # noqa: E402
from trader.sys.service.production_ports import StoreDispatchContexts  # noqa: E402
from trader.sys.service.risk_wiring import DurableRiskPublication  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402
from trader_domain.exec_ids import DispatchKey, DispatchPurpose  # noqa: E402
from trader_domain.exec_journal import DispatchRecord  # noqa: E402
from trader_domain.exec_machine import (  # noqa: E402
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    OrderState,
)
from trader_domain.guard_wire import (  # noqa: E402
    GateOutcome,
    GateOutcomeKind,
    SentAnswer,
    WriteRequest,
)
from trader_domain.outcomes import OutcomeClass  # noqa: E402
from trader_domain.risk_intent import (  # noqa: E402
    RiskBook,
    TimeInForce,
    TradeIntent,
    parse_intent_json,
)
from trader_domain.risk_ports import GateAnswer  # noqa: E402
from trader_domain.risk_records import (  # noqa: E402
    UNSEALED,
    canonical_json,
    content_hash,
    plain_object,
)
from trader_domain.risk_reservations import empty_ledger  # noqa: E402
from trader_domain.risk_state import establish_restored, transition_records  # noqa: E402
from trader_domain.risk_verdict import ApprovedOrderIntent  # noqa: E402
from trader_domain.venue_models import (  # noqa: E402
    AlgoRequest,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    SettingRequest,
    VenueAlgo,
    VenueConfig,
    VenueOrder,
    VenueResult,
    VenueScope,
)
from trader_domain.venue_ports import DispatchToken, VenueWrites  # noqa: E402
from trader_domain.venue_write_binding import WriteOperation  # noqa: E402
from trader_domain.venues import VenueId  # noqa: E402
from trader_safebox import venues  # noqa: E402
from trader_safebox.gate.http import Connector, rehearsal_origins  # noqa: E402
from trader_safebox.gate.server import Delivered  # noqa: E402
from trader_safebox.sign import SignedRequest  # noqa: E402
from trader_safebox.wire import Venue  # noqa: E402

HOST = "fapi.binance.com"
BODY_CAP = 32_768
WATCHDOG_S = FUNCTIONAL_JOURNAL_WAIT_MS * 3 / 1000


def emit(document: object) -> None:
    sys.stdout.write(json.dumps(document, sort_keys=True) + "\n")
    sys.stdout.flush()


@contextmanager
def open_risk(
    directory: Path, serial: int, *, restore: bool, clock_step_ns: int = 0
) -> Iterator[HandoffRig]:
    world = live_world()
    document = plain_object(intent_copy(world.intents[0]))
    document["leverage_request"] = 1
    document["trigger_ref"] = f"e19-real-child-{serial}"
    world = replace(world, intents=(parse_intent_json(canonical_json(document)),))
    clock = ManualClock(world.inputs.now_utc_ns)
    if clock_step_ns:
        clock.advance_ns(clock_step_ns)
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(
            core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            wait_for_dead_holder=True,
        )
        durable = DurableRiskPublication(
            runtime.journal.owner,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=clock_config(world),
        )
        repository = durable.repository
        before = repository.read(RiskBook.LIVE)
        assert before is not None
        if not restore:
            transition = establish_restored(
                world.state,
                ledger=world.state.ledger,
                day=world.state.day,
                now_ns=world.inputs.now_utc_ns,
                reconciled=True,
            )
            committed = repository.commit_state_events(
                PreparedStateEvents(
                    before.stamp,
                    (transition.state,),
                    transition_records(
                        transition,
                        at_utc_ns=world.inputs.now_utc_ns,
                        prev_hash=before.stamp.audit_head,
                    ),
                )
            )
            assert isinstance(committed, StateEventsCommitted)
        else:
            assert runtime.journal.load_keys(), "restart must load the killed child's real row"
        asyncio.run(repository.clock_source().probe_once())
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)
        risk = RiskEngine(repository, HandoffSource(world, repository), release_sha256=RELEASE)
        yield HandoffRig(runtime, durable, risk, world)
    finally:
        runtime.close()


def snapshot(risk: HandoffRig) -> dict[str, object]:
    journal = risk.runtime.journal
    keys = journal.load_keys()
    assert len(keys) == 1
    record = journal.record(keys[0])
    assert record is not None
    assert record.client_id is not None
    order = journal.owner.call(
        lambda writer: load_row(writer, OrderRow, (record.client_id,), journal.clock)
    )
    assert order is not None
    financial = risk.durable.repository.read(RiskBook.LIVE)
    assert financial is not None
    assert len(financial.ledger.items) == 1
    reservation = financial.ledger.items[0]
    pragmas = journal.owner.call(
        lambda writer: (
            writer.query("PRAGMA synchronous"),
            writer.query("PRAGMA journal_mode"),
            writer.query("PRAGMA integrity_check"),
        )
    )
    assert pragmas == ([(2,)], [("wal",)], [("ok",)])
    return {
        "pid": os.getpid(),
        "session": os.getsid(0),
        "boot": read_boot_id(),
        "client_id": record.client_id,
        "record_sha256": record.gate_request_sha256,
        "state": journal.dispatch_state(keys[0]),
        "order_state": order.state,
        "quantity": str(record.quantity),
        "retained": str(reservation.retained_units),
        "reservation_phase": reservation.phase.value,
        "full_wal_integrity": True,
    }


class Hold:
    def __init__(self, risk: HandoffRig, point: CrashPoint | None) -> None:
        self.risk, self.point = risk, point

    def hit(self, point: CrashPoint) -> None:
        if point is self.point:
            emit(snapshot(self.risk))
            sys.stdout.write(f"REACHED {point.value}\nREADY {os.getpid()}\n")
            sys.stdout.flush()
            sys.stdin.read()
            raise AssertionError("parent released a child that must be SIGKILLed")


class KillingJournal:
    def __init__(self, journal: DbJournal, hold: Hold) -> None:
        self.journal, self.hold = journal, hold

    def reserve(self, record: DispatchRecord) -> None:
        self.journal.reserve(record)

    def claim_sent(self, record: DispatchRecord) -> bool:
        self.hold.hit(CrashPoint.CP1)
        result = self.journal.claim_sent(record)
        if result:
            self.hold.hit(CrashPoint.CP2A)
        return result

    def dispatch_state(self, key: DispatchKey) -> str | None:
        return self.journal.dispatch_state(key)

    def load_keys(self) -> tuple[DispatchKey, ...]:
        return self.journal.load_keys()

    def record(self, key: DispatchKey) -> DispatchRecord | None:
        return self.journal.record(key)


class KillingOms:
    def __init__(self, oms: OMS, publication: NativeOmsPublication, hold: Hold) -> None:
        self.oms, self.publication, self.hold = oms, publication, hold

    def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition:
        self.hold.hit(CrashPoint.CP3)
        result = self.oms.acknowledge(key, order, evidence)
        self.hold.hit(CrashPoint.CPC)
        return result

    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition:
        never_sent = type(evidence) is LocalEvidence and evidence.action is LocalAction.NOT_SENT
        if not never_sent:
            self.hold.hit(CrashPoint.CP3)
        return self.publication.outcome(key, order, evidence)


class LoopbackGate:
    """Synthetic unsigned gate seam; actual production single-use TLS sender.

    This creates no LiveLockOpen, signer, credential, SafeBox approval or product
    transport permission. Each call is sent exactly once to the supplied parent.
    """

    def __init__(self, clock: ManualClock, port: int, ca_file: Path, hold: Hold) -> None:
        self.clock, self.hold = clock, hold
        self.connector = Connector(
            context=ssl.create_default_context(cafile=str(ca_file)),
            origins=rehearsal_origins({HOST: ("127.0.0.1", port)}),
            clock=clock,
        )

    async def exchange(self, request_id: str, signed: SignedRequest) -> GateOutcome:
        connection = await asyncio.to_thread(self.connector.open, Venue.BINANCE, HOST)
        pending = asyncio.create_task(
            asyncio.to_thread(
                connection.exchange,
                signed,
                timeout_s=TIMING.gate_write_timeout_ms / 1000,
                body_cap=BODY_CAP,
            )
        )
        if signed.method == "POST" and self.hold.point is CrashPoint.CP2B:
            signal = await asyncio.to_thread(sys.stdin.readline)
            assert signal == "VENUE_HELD\n"
            assert not pending.done(), "response completed before the CP-2b kill boundary"
            self.hold.hit(CrashPoint.CP2B)
        result = await pending
        assert isinstance(result, Delivered), "synthetic loopback exchange failed"
        return GateOutcome(
            request_id=request_id,
            outcome=GateOutcomeKind.SENT,
            refusal=None,
            not_ready=None,
            fault_phase=None,
            sent=SentAnswer(
                status=result.status,
                rate_headers=result.headers,
                body=result.body.decode("utf-8"),
                sign_ts=self.clock.now_utc_ns() // 1_000_000,
            ),
        )

    async def write(
        self, request: WriteRequest, *, send_by_ns: int, deadline_ns: int
    ) -> GateOutcome:
        assert self.clock.monotonic_ns() < send_by_ns <= deadline_ns
        row = next(item for item in WRITE_TABLE if item.endpoint_id == request.endpoint_id)
        return await self.exchange(
            request.request_id,
            SignedRequest(row.method, HOST, row.path, urlencode(request.params), b"", ()),
        )

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        assert self.clock.monotonic_ns() < deadline_ns
        canonical = venues.build_read(
            Venue.BINANCE, request.segment, request.read_id, dict(request.params)
        )
        assert canonical.host == HOST
        assert canonical.method == "GET"
        assert parse_qsl(canonical.query, keep_blank_values=True)
        return await self.exchange(
            request.request_id,
            SignedRequest("GET", HOST, canonical.path, canonical.query, b"", ()),
        )


async def query_ack(
    risk: HandoffRig, gate: LoopbackGate, request: OrderRequest, *, deadline_ns: int
) -> OrderTransition:
    """Read actual venue truth while the original write result is still unconsumed."""
    journal = risk.runtime.journal
    record = journal.record(request.dispatch_key)
    assert record is not None
    assert record.key == request.dispatch_key
    assert record.client_id == request.client_id
    assert journal.dispatch_state(record.key) == "SENT"
    order = RowOrders(journal).order(record.key)
    assert order is not None
    reader = BinanceReconReads(record.scope, reader=gate, clock=gate.clock, listing=LISTING)
    assert gate.clock.monotonic_ns() < deadline_ns
    result = await reader.order_by_client_id(
        record.instrument, order.client_id, deadline_ns=deadline_ns
    )
    received = gate.clock.monotonic_ns()
    assert received < deadline_ns
    assert result.outcome.data_trustworthy
    assert result.snapshot is not None
    assert result.snapshot.scope == request.scope == record.scope
    assert result.snapshot.key == request.key == record.instrument
    assert result.snapshot.family == record.family
    assert result.snapshot.client_id == request.client_id == record.client_id
    assert result.snapshot.quantity == request.quantity == record.quantity
    assert result.snapshot.status.value == "NEW"
    committed = OMS(journal).acknowledge(
        record.key,
        order,
        OrderEvidence(
            source=EvidenceSource.QUERY,
            scope=record.scope,
            key=record.instrument,
            family=record.family,
            client_id=order.client_id,
            observed_mono_ns=received,
            result=result,
        ),
    )
    assert committed.order.state is OrderState.ACKED

    def audited(writer: WriterConnection) -> None:
        AuditLog(writer, journal.clock).verify()
        assert writer.query("SELECT action FROM audit_log ORDER BY seq DESC LIMIT 1") == [
            ("OMS_ORDER_ACKNOWLEDGED",)
        ]

    journal.owner.call(audited, wait_timeout_ms=journal.timeout_ms)
    return committed


class QueryAcknowledgedWrites:
    """Hold an unchanged real face result across one explicit query/ACK observer.

    This is a test receiver boundary, not UNKNOWN-to-ACK native Recon adoption.
    Original face calls run once; return objects and raised errors are unchanged.
    """

    def __init__(
        self,
        face: BinanceTradeFace,
        gate: LoopbackGate,
        risk: HandoffRig,
        after_ack: Callable[[OrderTransition, int], Awaitable[None]],
    ) -> None:
        self.face, self.gate, self.risk, self.after_ack = face, gate, risk, after_ack

    @property
    def scope(self) -> VenueScope:
        return self.face.scope

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        original = await self.face.submit_order(token, request, deadline_ns=deadline_ns)
        if original.outcome.outcome_class is OutcomeClass.ACCEPTED and original.snapshot is None:
            ack = await query_ack(self.risk, self.gate, request, deadline_ns=deadline_ns)
            await self.after_ack(ack, deadline_ns)
        return original

    async def submit_algo(
        self, token: DispatchToken, request: AlgoRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        return await self.face.submit_algo(token, request, deadline_ns=deadline_ns)

    async def cancel_order(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        return await self.face.cancel_order(token, request, deadline_ns=deadline_ns)

    async def cancel_algo(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        return await self.face.cancel_algo(token, request, deadline_ns=deadline_ns)

    async def amend_order(
        self, token: DispatchToken, request: AmendRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        return await self.face.amend_order(token, request, deadline_ns=deadline_ns)

    async def set_leverage(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return await self.face.set_leverage(token, request, deadline_ns=deadline_ns)

    async def set_margin_type(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return await self.face.set_margin_type(token, request, deadline_ns=deadline_ns)


def build_engine(risk: HandoffRig, gate: LoopbackGate, hold: Hold) -> ExecEngine:
    journal = risk.runtime.journal
    clock = cast("ManualClock", journal.clock)
    intent = risk.world.intents[0]
    venue_scope = VenueScope(book=intent.book, venue_id=VenueId.BINANCE, segment=intent.venue)
    row = row_for(intent.venue, WriteOperation.ORDER_NEW)
    face = compose_trade_face(
        venue_scope,
        clock,
        gate=gate,
        registry=RegistryInput(RegistryData(RegistryBinding(row, PIN)), PIN),
        contexts=StoreDispatchContexts(journal, boot_id=read_boot_id(), bounds=BOUNDS),
        governor=RateGovernor(
            {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, clock, WeightBudget
        ),
    )
    oms = OMS(journal)
    hooked = KillingOms(oms, NativeOmsPublication(oms, risk.durable), hold)
    writes: VenueWrites = face
    if hold.point is CrashPoint.CPC:

        async def after_ack(_transition: OrderTransition, _deadline_ns: int) -> None:
            hold.hit(CrashPoint.CPC)

        writes = QueryAcknowledgedWrites(face, gate, risk, after_ack)
    return ExecEngine(
        clock=clock,
        journal=KillingJournal(journal, hold),
        writes=writes,
        rows=WRITE_TABLE,
        admission=NativeAdmission(risk),
        plans=NativePlans(risk),
        uncertainty=Uncertainty(),
        orders=RowOrders(journal),
        oms=hooked,
        outcomes=hooked,
        occupancy=Vacant(),
        intake=IntentIntake(risk.engine),
        timing=TIMING,
        boot_id=read_boot_id(),
    )


async def recover(risk: HandoffRig, engine: ExecEngine, gate: LoopbackGate) -> None:
    first = await engine.resume()
    after_first = snapshot(risk)
    second = await engine.resume()
    after_second = snapshot(risk)
    assert after_first == after_second
    intent = risk.world.intents[0]
    repeated = await engine.submit(intent, deadline_ns=DEADLINE)
    emit(
        {
            "resume": [item.status.value for item in first],
            "resume_again": [item.status.value for item in second],
            "duplicate": repeated.status.value,
            "after_resume": after_second,
        }
    )
    record = risk.runtime.journal.record(
        DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    )
    assert record is not None
    assert record.client_id is not None
    reader = BinanceReconReads(record.scope, reader=gate, clock=gate.clock, listing=LISTING)
    result = await reader.order_by_client_id(
        record.instrument, record.client_id, deadline_ns=DEADLINE
    )
    if result.snapshot is not None:
        assert result.snapshot.client_id == record.client_id
        assert result.snapshot.quantity == record.quantity
        assert result.snapshot.status.value == "NEW"
        if after_second["order_state"] == "SENT":
            order = RowOrders(risk.runtime.journal).order(record.key)
            assert order is not None
            transition = OMS(risk.runtime.journal).acknowledge(
                record.key,
                order,
                OrderEvidence(
                    source=EvidenceSource.QUERY,
                    scope=record.scope,
                    key=record.instrument,
                    family=record.family,
                    client_id=record.client_id,
                    observed_mono_ns=gate.clock.monotonic_ns(),
                    result=result,
                ),
            )
            assert transition.order.state is OrderState.ACKED
    else:
        assert result.outcome.exchange_code == -2013
    emit(
        {
            "query_found": result.snapshot is not None,
            "query_exchange_code": result.outcome.exchange_code,
            "after_query": snapshot(risk),
        }
    )


def execution_entry(serial: int) -> tuple[TradeIntent, ApprovedOrderIntent, GateAnswer]:
    """Reuse the original declared execution-only approval fixture, never Risk.

    Even face serials choose BTC. Only IOC -> GTC changes so the parent keeps a
    working zero-fill order for the original actual QUERY/FULL ACK CP-C boundary.
    Every monetary/provenance field stays the original sealed fixture's DATA.
    This grants no SafeBox, LIVE venue, native financial or risk acceptance.
    """
    original = face_entry(serial * 2)
    approved = ApprovedOrderIntent.model_validate(
        {
            **original.approved.model_dump(),
            "time_in_force": TimeInForce.GTC,
            "approval_hash": UNSEALED,
        },
        strict=True,
    ).sealed()
    assert original.intent.time_in_force is TimeInForce.GTC
    return original.intent, approved, GateAnswer(verdict=original.answer.verdict, approval=approved)


def execution_history(risk: HandoffRig) -> dict[str, object]:
    """Read actual verified rows and all existing finances, with no mutation."""
    journal = risk.runtime.journal
    financial = risk.durable.repository.read(RiskBook.LIVE)
    assert financial is not None

    def read(writer: WriterConnection) -> dict[str, object]:
        audit = AuditLog(writer, journal.clock).verify()
        rows: list[dict[str, object]] = []
        for key in journal.load_keys():
            record = journal.record(key)
            assert record is not None
            assert record.client_id is not None
            order = load_row(writer, OrderRow, (record.client_id,), journal.clock)
            assert order is not None
            rows.append(
                {
                    "intent_id": key.intent_id,
                    "client_id": record.client_id,
                    "record_sha256": content_hash(record.body()),
                    "order_sha256": content_hash(order),
                    "state": journal.dispatch_state(key),
                    "order_state": order.state,
                    "reservation_id": order.reservation_id,
                    "cumulative_quantity": str(order.cum_qty),
                }
            )
        return {
            "rows": rows,
            "ledger_sha256": content_hash(ledger_data(financial.ledger)),
            "audit": writer.query("SELECT seq,row_hash FROM audit_log ORDER BY seq"),
            "financial": writer.query(
                "SELECT seq,snapshot_sha256,previous_snapshot_sha256 "
                "FROM risk_publication ORDER BY seq"
            ),
            "verified_audit_sequence": audit.sequence,
        }

    return journal.owner.call(read, wait_timeout_ms=journal.timeout_ms)


def execution_facts(risk: HandoffRig, serial: int) -> dict[str, object]:
    intent = execution_entry(serial)[0]
    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    journal = risk.runtime.journal
    record = journal.record(key)
    assert record is not None
    assert record.client_id is not None
    order = journal.owner.call(
        lambda writer: load_row(writer, OrderRow, (record.client_id,), journal.clock)
    )
    assert order is not None
    pragmas = journal.owner.call(
        lambda writer: (
            writer.query("PRAGMA synchronous"),
            writer.query("PRAGMA journal_mode"),
            writer.query("PRAGMA integrity_check"),
        )
    )
    assert pragmas == ([(2,)], [("wal",)], [("ok",)])
    return {
        "pid": os.getpid(),
        "session": os.getsid(0),
        "boot": read_boot_id(),
        "client_id": record.client_id,
        "record_sha256": record.gate_request_sha256,
        "quantity": str(record.quantity),
        "state": journal.dispatch_state(key),
        "order_state": order.state,
        "full_wal_integrity": True,
        "scope": "EXECUTION_ONLY; no native Risk/financial200 or SafeBox authority",
        "history": execution_history(risk),
    }


class ExecutionHold(Hold, Crash):
    """Same actual kill boundary; original native pair Hold remains unchanged."""

    def __init__(self, risk: HandoffRig, point: CrashPoint | None, serial: int) -> None:
        Hold.__init__(self, risk, point)
        self.serial = serial

    def hit(self, point: CrashPoint) -> None:
        if point is self.point:
            emit(execution_facts(self.risk, self.serial))
            sys.stdout.write(f"REACHED {point.value}\nREADY {os.getpid()}\n")
            sys.stdout.flush()
            sys.stdin.read()
            raise AssertionError("parent released a child that must be SIGKILLed")


def execution_engine(risk: HandoffRig, gate: LoopbackGate, hold: ExecutionHold) -> ExecEngine:
    """Original execution fixture over real DbJournal and actual loopback TLS.

    No PRIMARY O2 is delegated to the SYSTEM-only journal.never_sent leaf. The
    sole CREATED row of the shared campaign was already settled by the genuine
    native Risk/OMS first CP1 pair. This branch only kills SENT rows before any
    outcome publication. Existing fixture Publisher supplies the CP3 hook only.
    """
    intent, approved, answer = execution_entry(hold.serial)
    journal = risk.runtime.journal
    row = row_for(intent.venue, WriteOperation.ORDER_NEW)
    face = compose_trade_face(
        VenueScope(book=intent.book, venue_id=VenueId.BINANCE, segment=intent.venue),
        journal.clock,
        gate=gate,
        registry=RegistryInput(RegistryData(RegistryBinding(row, PIN)), PIN),
        contexts=StoreDispatchContexts(journal, boot_id=read_boot_id(), bounds=BOUNDS),
        governor=RateGovernor(
            {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, journal.clock, WeightBudget
        ),
    )
    admission = SimAdmission(journal)
    admission.override = {intent.intent_id: approved}
    writes: VenueWrites = face
    if hold.point is CrashPoint.CPC:

        async def after_ack(_transition: OrderTransition, _deadline_ns: int) -> None:
            hold.hit(CrashPoint.CPC)

        writes = QueryAcknowledgedWrites(face, gate, risk, after_ack)
    return ExecEngine(
        clock=journal.clock,
        journal=KillingJournal(journal, hold),
        writes=writes,
        rows=WRITE_TABLE,
        admission=admission,
        plans=SimPlans(),
        uncertainty=Uncertainty(),
        orders=RowOrders(journal),
        oms=OMS(journal),
        outcomes=Publisher(journal, hold),
        occupancy=Vacant(),
        intake=IntentIntake(AnsweringGate({intent.intent_id: answer})),
        timing=TIMING,
        boot_id=read_boot_id(),
    )


async def execution_recover(
    risk: HandoffRig, engine: ExecEngine, gate: LoopbackGate, serial: int
) -> None:
    before = execution_facts(risk, serial)
    first = await engine.resume()
    second = await engine.resume()
    expected = {
        cast("str", row["intent_id"])
        for row in cast(
            "list[dict[str, object]]", cast("dict[str, object]", before["history"])["rows"]
        )
        if row["state"] == "SENT"
    }
    for reports in (first, second):
        assert len(reports) == len(expected)
        assert {item.intent_id for item in reports} == expected
        assert all(item.status.value == "UNKNOWN_OUTCOME" for item in reports)
    repeated = await engine.submit(execution_entry(serial)[0], deadline_ns=DEADLINE)
    assert repeated.status.value == "DUPLICATE"
    assert repeated.code is not None
    assert repeated.code.value == "RISK.DUPLICATE_INTENT"
    assert execution_facts(risk, serial) == before
    emit(
        {"resumed_all_sent": sorted(expected), "duplicate": repeated.status.value, "facts": before}
    )
    key = DispatchKey(execution_entry(serial)[0].intent_id, DispatchPurpose.PRIMARY, 0, 0)
    record = risk.runtime.journal.record(key)
    assert record is not None
    assert record.client_id is not None
    result = await BinanceReconReads(
        record.scope, reader=gate, clock=gate.clock, listing=LISTING
    ).order_by_client_id(record.instrument, record.client_id, deadline_ns=DEADLINE)
    if result.snapshot is None:
        assert result.outcome.exchange_code == -2013
    else:
        assert result.outcome.data_trustworthy
        assert result.snapshot.client_id == record.client_id
        assert result.snapshot.quantity == record.quantity
        assert result.snapshot.executed_quantity == 0
        assert result.snapshot.status.value == "NEW"
    after = execution_facts(risk, serial)
    assert after == before  # read truth, never convert SENT to NOT_SENT or release money
    emit({"query_found": result.snapshot is not None, "facts": after})


def execution_child(directory: Path, port: int, ca_file: Path, mode: str, serial: int) -> None:
    assert mode == "recover" or CrashPoint(mode) is not CrashPoint.CP1
    # Native CP1 already created this exact financial DB. Preserve that owner,
    # state and real tombstone; never reinitialize or fund a later fake account.
    with open_risk(directory, 0, restore=True) as risk:
        hold = ExecutionHold(risk, None if mode == "recover" else CrashPoint(mode), serial)
        gate = LoopbackGate(cast("ManualClock", risk.runtime.journal.clock), port, ca_file, hold)
        engine = execution_engine(risk, gate, hold)
        if mode == "recover":
            asyncio.run(execution_recover(risk, engine, gate, serial))
            return
        answer = asyncio.run(
            engine._intake.evaluate(execution_entry(serial)[0], OccupiedInstruments({}))
        )
        assert answer.answer is not None
        assert answer.answer.approval is not None
        asyncio.run(engine.submit(execution_entry(serial)[0], deadline_ns=DEADLINE))
        raise AssertionError("shared execution-only crash point was not reached")


def main() -> None:
    directory, port, ca_file, mode, serial = sys.argv[1:]
    watchdog = threading.Timer(WATCHDOG_S, os._exit, args=(3,))
    watchdog.daemon = True
    watchdog.start()
    try:
        if mode.startswith("h2:"):
            execution_child(
                Path(directory), int(port), Path(ca_file), mode.removeprefix("h2:"), int(serial)
            )
            return
        restore = mode == "recover"
        point = None if restore else CrashPoint(mode)
        with open_risk(Path(directory), int(serial), restore=restore) as risk:
            hold = Hold(risk, point)
            gate = LoopbackGate(
                cast("ManualClock", risk.runtime.journal.clock), int(port), Path(ca_file), hold
            )
            engine = build_engine(risk, gate, hold)
            if restore:
                asyncio.run(recover(risk, engine, gate))
                return
            intake = engine._intake
            answer = asyncio.run(intake.evaluate(risk.world.intents[0], OccupiedInstruments({})))
            assert answer.answer is not None
            assert answer.answer.approval is not None
            asyncio.run(engine.submit(risk.world.intents[0], deadline_ns=DEADLINE))
            raise AssertionError("crash point was not reached")
    finally:
        watchdog.cancel()


if __name__ == "__main__":
    main()
