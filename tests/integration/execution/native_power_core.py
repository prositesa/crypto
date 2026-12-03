"""CP-PWR financial scenario: native TX1, real child kill and natural Recon FULL.

Only the loopback FakeBinance is an exchange. The GateWriter is the existing
declared functional transport; this proves no SafeBox signing, Guard, software
phase admission, LIVE authority, installed image or default readiness. Boot B
and the seven-minute ManualClock outage are explicit model inputs, not a kernel
reboot. NativeOrderRecords is constructed only under the real kernel boot A.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING, cast

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from tests.integration.execution.child_core import (  # noqa: E402
    WATCHDOG_S,
    Hold,
    LoopbackGate,
    emit,
    open_risk,
)
from tests.integration.execution.filled_core import (  # noqa: E402
    POWER_OUTAGE_NS,
    census,
    filled_engine,
    power_facts,
)
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from tests.unit.adapters.binance.test_recon_reads import LISTING  # noqa: E402
from tests.unit.adapters.binance.test_trade_face import PIN, RegistryData  # noqa: E402
from tests.unit.config.support import row, valid_bootstrap  # noqa: E402
from tests.unit.execution.e11_support import RowOrders, Vacant  # noqa: E402
from tests.unit.execution.test_engine import (  # noqa: E402
    BOUNDS,
    DEADLINE,
    TIMING,
    NativePlans,
    Uncertainty,
)
from tests.unit.execution.test_native_tx1 import publication  # noqa: E402
from trader.adapters.base.face_context import RegistryBinding, RegistryInput  # noqa: E402
from trader.adapters.binance.budget import WeightBudget  # noqa: E402
from trader.adapters.binance.recon_reads import BinanceReconReads  # noqa: E402
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for  # noqa: E402
from trader.config import build_settings, keys  # noqa: E402
from trader.execution.engine import ExecEngine, ExecStatus  # noqa: E402
from trader.execution.intake import IntentIntake, OccupiedInstruments  # noqa: E402
from trader.execution.rate import RateGovernor, VenueRatePolicy  # noqa: E402
from trader.recon.recon import Recon, ReconKeys  # noqa: E402
from trader.risk.inputs import RepositoryClock  # noqa: E402
from trader.store.journal_db import key_text  # noqa: E402
from trader.store.repos.base import load_row  # noqa: E402
from trader.store.repos.models import OrderMachineRow  # noqa: E402
from trader.store.repos.order_machine import OrderMachineRepository, decode_order  # noqa: E402
from trader.sys.power.boot import read_boot_id  # noqa: E402
from trader.sys.service.entry_admission import NativeEntryAdmission  # noqa: E402
from trader.sys.service.exec_wiring import compose_trade_face  # noqa: E402
from trader.sys.service.oms_runtime import ExecutionFactory, ExecutionInputs  # noqa: E402
from trader.sys.service.order_records import NativeOrderRecords  # noqa: E402
from trader.sys.service.production_ports import StoreDispatchContexts  # noqa: E402
from trader.sys.service.recon_runtime import (  # noqa: E402
    NativeLocalStateSource,
    NativeReconHeldError,
)
from trader.sys.venues.registry import RetainedAccountReader  # noqa: E402
from trader_domain.clock import NS_PER_MS, ManualClock  # noqa: E402
from trader_domain.exec_ids import DispatchKey, DispatchPurpose  # noqa: E402
from trader_domain.exec_machine import (  # noqa: E402
    EvidenceSource,
    OrderEvidence,
    OrderState,
    apply_evidence,
)
from trader_domain.recon_model import SegmentReads  # noqa: E402
from trader_domain.risk_codes import RiskCode  # noqa: E402
from trader_domain.risk_intent import RiskBook  # noqa: E402
from trader_domain.venue_models import VenueResult, VenueScope  # noqa: E402
from trader_domain.venue_write_binding import WriteOperation  # noqa: E402
from trader_domain.venues import VenueId  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from tests.unit.execution.test_reservations_handoff import HandoffRig
    from trader.adapters.base.face_context import BeforeSend, OutcomeObserver
    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.oms_runtime import OmsRuntime
    from trader_domain.guard_wire import GateOutcome, WriteRequest


def native_machine_facts(risk: HandoffRig) -> dict[str, object]:
    """Read actual TX1 baseline/current rows; never synthesize native history."""
    key = DispatchKey(risk.world.intents[0].intent_id, DispatchPurpose.PRIMARY, 0, 0)

    def read(writer: WriterConnection) -> dict[str, object]:
        saved = load_row(writer, OrderMachineRow, (key_text(key),), risk.runtime.clock)
        assert saved is not None, "CP_PWR_NATIVE_TX1_HISTORY_REQUIRED"
        baseline = decode_order(saved.baseline_json)
        current = decode_order(saved.current_json)
        assert baseline.state is OrderState.CREATED
        assert current.state is not None
        assert baseline.key == current.key
        assert baseline.client_id == current.client_id == saved.client_id
        assert baseline.quantity == current.quantity
        return {
            "baseline_state": baseline.state.value,
            "current_state": current.state.value,
            "baseline_hash": saved.baseline_hash,
            "baseline_financial_head": saved.baseline_financial_head,
            "request_hash": saved.request_hash,
            "boot_id": saved.boot_id,
            "stage": saved.stage,
        }

    return risk.runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


class NativePowerGate(LoopbackGate):
    """Hold the original functional write after actual native SENT is durable."""

    async def write(
        self,
        request: WriteRequest,
        *,
        send_by_ns: int,
        deadline_ns: int,
        before_send: BeforeSend | None = None,
        on_outcome: OutcomeObserver | None = None,
    ) -> GateOutcome:
        before = census(self.hold.risk)
        machine = native_machine_facts(self.hold.risk)
        assert before["dispatch_state"] == before["order_state"] == "SENT"
        assert machine["baseline_state"] == "CREATED"
        assert machine["current_state"] == "SENT"
        assert machine["boot_id"] == before["boot"]
        before["native_machine"] = machine
        emit({"boundary": "CP_PWR_SENT_BEFORE_SEND", "facts": before})
        sys.stdout.write(f"READY {os.getpid()}\n")
        sys.stdout.flush()
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            command = await asyncio.to_thread(sys.stdin.readline)
        assert command == "SEND\n"
        return await super().write(
            request,
            send_by_ns=send_by_ns,
            deadline_ns=deadline_ns,
            before_send=before_send,
            on_outcome=on_outcome,
        )


def scenario_settings() -> Settings:
    return build_settings(
        valid_bootstrap(),
        rows=(row(keys.EXEC_REPORT_WAIT_MS, str(FUNCTIONAL_JOURNAL_WAIT_MS)),),
    )


@asynccontextmanager
async def native_entry(
    settings: Settings, risk: HandoffRig, gate: NativePowerGate
) -> AsyncIterator[ExecEngine]:
    """The existing factory/startup-worker/native-entry composition, unchanged."""
    assert risk.durable.repository.clock_source()._clock is risk.runtime.clock
    boot = read_boot_id()
    intake = IntentIntake(risk.engine)
    engines: list[ExecEngine] = []

    def open_inputs(config: Settings, store: ExecutionStoreRuntime) -> ExecutionInputs:
        assert config is settings
        assert store is risk.runtime
        intent = risk.world.intents[0]
        scope = VenueScope(book=intent.book, venue_id=VenueId.BINANCE, segment=intent.venue)
        endpoint = row_for(scope.segment, WriteOperation.ORDER_NEW)
        face = compose_trade_face(
            scope,
            store.clock,
            gate=gate,
            registry=RegistryInput(RegistryData(RegistryBinding(endpoint, PIN)), PIN),
            contexts=StoreDispatchContexts(store.journal, boot_id=boot, bounds=BOUNDS),
            governor=RateGovernor(
                {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)},
                store.clock,
                WeightBudget,
            ),
        )
        records = NativeOrderRecords(config, store, risk.durable, face, boot_id=boot)
        admission = NativeEntryAdmission(store, risk.engine, publication(risk))

        def build(native: OmsRuntime) -> ExecEngine:
            engine = ExecEngine(
                clock=store.clock,
                journal=native._journal,
                writes=face,
                rows=WRITE_TABLE,
                admission=admission,
                plans=NativePlans(risk),
                uncertainty=Uncertainty(),
                orders=records,
                oms=native._oms,
                outcomes=native._publication,
                occupancy=Vacant(),
                intake=intake,
                timing=TIMING,
                boot_id=boot,
            )
            engines.append(engine)
            return engine

        return ExecutionInputs(risk.durable, build)

    factory = ExecutionFactory(open_inputs)
    owner = factory.create(settings, risk.runtime)
    try:
        await owner.start()
        factory.bind(owner)
        assert len(engines) == 1
        yield engines[0]
    finally:
        await owner.reap()
        assert owner.physical_reaped
        assert owner.disposal_ready


class CorrectedTime:
    """The original repository's exchange-corrected clock, without restamping."""

    def __init__(self, risk: HandoffRig) -> None:
        self._clock = RepositoryClock(risk.durable.repository)

    def corrected_utc_ns(self) -> int | None:
        return self._clock.now_utc_ns()


def bind_model_machine(
    risk: HandoffRig, boot_id: str, settings: Settings
) -> OrderMachineRepository:
    machine = OrderMachineRepository(
        risk.runtime.core_writer,
        boot_id=boot_id,
        timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        settle_window_ns=settings.get(keys.EXEC_SETTLE_WINDOW_MS) * NS_PER_MS,
    )
    risk.durable._store.bind_order_machine(machine)
    risk.runtime.journal.bind_order_machine(machine)
    return machine


def facts(risk: HandoffRig, engine: ExecEngine) -> dict[str, object]:
    fills = risk.runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT trade_id,order_id,client_id,side,qty,price,commission,"
            "commission_asset,realized_pnl,event_time_ms FROM fill ORDER BY trade_id"
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    return dict(
        power_facts(risk, engine), native_machine=native_machine_facts(risk), fill_projection=fills
    )


def _native_fill_guard_diagnostic(error: NativeReconHeldError) -> dict[str, object]:
    """Read the original failed guard frame after unwinding; no extra read/pass."""
    if error.args != ("RECON_COMPLETE_NATIVE_FILLS_REQUIRED",):
        return {"grade": "ORIGINAL_NATIVE_FILL_GUARD_NOT_REACHED"}

    def result_metadata(value: object) -> dict[str, object]:
        if not isinstance(value, VenueResult):
            return {"type": type(value).__name__}
        snapshot = value.snapshot
        return {
            "type": type(value).__name__,
            "outcome_class": value.outcome.outcome_class.value,
            "outcome_rule": value.outcome.rule,
            "http_status": value.outcome.http_status,
            "exchange_code": value.outcome.exchange_code,
            "data_trustworthy": value.outcome.data_trustworthy,
            "snapshot_type": type(snapshot).__name__,
            "snapshot_present": snapshot is not None,
            "snapshot_count": len(snapshot) if isinstance(snapshot, tuple) else None,
        }

    trace = error.__traceback__
    while trace is not None:
        if trace.tb_frame.f_code is NativeLocalStateSource.adopt_native.__code__:
            values = trace.tb_frame.f_locals
            packet: object = values.get("packet")
            result: object = values.get("result")
            fills = packet.fills if isinstance(packet, SegmentReads) else None
            original: object = values.get("original")
            return {
                "grade": "ACTUAL_NATIVE_FILL_GUARD_TRACEBACK",
                "present": {
                    name: name in values
                    for name in ("packet", "result", "reader", "receipt", "original")
                },
                "types": {
                    name: type(values.get(name)).__name__
                    for name in ("packet", "result", "reader", "receipt", "original")
                },
                "original_receipt_count": len(original) if isinstance(original, tuple) else None,
                "predicates": {
                    "packet_present": packet is not None,
                    "packet_fills_present": fills is not None,
                    "packet_fills_complete": None if fills is None else fills.complete,
                    "result_data_trustworthy": result.outcome.data_trustworthy
                    if isinstance(result, VenueResult)
                    else None,
                    "result_snapshot_present": result.snapshot is not None
                    if isinstance(result, VenueResult)
                    else None,
                },
                "captured_result": result_metadata(result),
                "packet_fill_result": result_metadata(None if fills is None else fills.result),
            }
        trace = trace.tb_next
    return {"grade": "ORIGINAL_NATIVE_FILL_GUARD_FRAME_MISSING"}


async def recover(  # noqa: PLR0915 -- Keep one natural QUERY/FULL scenario and its resource lifetime together.
    risk: HandoffRig, gate: LoopbackGate, boot_id: str, settings: Settings
) -> None:
    machine = bind_model_machine(risk, boot_id, settings)
    engine, _observed = filled_engine(risk, gate, boot_id=boot_id)
    before = facts(risk, engine)
    assert before["execution_boot"] != before["tx2_boot"]
    assert before["dispatch_state"] == before["order_state"] == "SENT"
    first, second = await engine.resume(), await engine.resume()
    assert [item.status for item in first] == [ExecStatus.UNKNOWN_OUTCOME]
    assert [item.status for item in second] == [ExecStatus.UNKNOWN_OUTCOME]
    deadline = gate.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    duplicate = await engine.submit(risk.world.intents[0], deadline_ns=deadline)
    assert (duplicate.status, duplicate.code) == (
        ExecStatus.DUPLICATE,
        RiskCode("RISK.DUPLICATE_INTENT"),
    )
    assert facts(risk, engine) == before
    record = risk.runtime.journal.record(
        DispatchKey(risk.world.intents[0].intent_id, DispatchPurpose.PRIMARY, 0, 0)
    )
    assert record is not None
    assert record.client_id is not None
    reader = BinanceReconReads(record.scope, reader=gate, clock=gate.clock, listing=LISTING)
    queried = await reader.order_by_client_id(
        record.instrument, record.client_id, deadline_ns=deadline
    )
    assert queried.outcome.data_trustworthy
    assert queried.snapshot is not None
    assert queried.snapshot.quantity == queried.snapshot.executed_quantity == record.quantity
    assert queried.snapshot.status.value == "FILLED"
    evidence = OrderEvidence(
        source=EvidenceSource.QUERY,
        scope=record.scope,
        key=record.instrument,
        family=record.family,
        client_id=record.client_id,
        observed_mono_ns=gate.clock.monotonic_ns(),
        result=queried,
    )
    order = RowOrders(risk.runtime.journal).order(record.key)
    assert order is not None
    candidate, effects = apply_evidence(order, evidence)
    assert candidate.state is OrderState.FILLED
    corrected = CorrectedTime(risk)
    corrected_ns = corrected.corrected_utc_ns()
    estimate = risk.durable.repository.clock_source().estimate()
    clock_preflight = {
        "host_utc_ns": gate.clock.now_utc_ns(),
        "monotonic_ns": gate.clock.monotonic_ns(),
        "corrected_utc_ns": corrected_ns,
        "state": estimate.state.value,
        "reasons": [reason.value for reason in estimate.reasons],
        "offset_ns": estimate.offset_ns,
        "samples_usable": estimate.samples_usable,
    }
    assert corrected_ns is not None, ("CP_PWR_MODEL_CLOCK_UNUSABLE", clock_preflight)
    emit(
        {
            "boundary": "CP_PWR_ACTUAL_QUERY_FILLED_BEFORE_PUBLICATION",
            "facts": before,
            "query_source": evidence.source.value,
            "query_state": queried.snapshot.status.value,
            "query_quantity": str(queried.snapshot.executed_quantity),
            "machine_candidate": candidate.state.value,
            "clock_preflight": clock_preflight,
            "effects": [item.kind.value for item in effects],
            "resume": [item.status.value for item in first],
            "resume_again": [item.status.value for item in second],
            "duplicate": duplicate.status.value,
        }
    )
    source = NativeLocalStateSource(
        risk.runtime, risk.durable, machine, book=RiskBook.LIVE, venue_id=VenueId.BINANCE
    )
    try:
        policy = ReconKeys.from_settings(
            settings,
            settle_window_ms=settings.get(keys.EXEC_SETTLE_WINDOW_MS),
            indeterminate_recheck_ms=settings.get(keys.EXEC_INDETERMINATE_RECHECK_MS),
            reduce_only_attempts=settings.get(keys.EXEC_RETRY_REDUCE_ONLY_ATTEMPTS),
        )
        account = RetainedAccountReader(
            venue=VenueId.BINANCE, clock=gate.clock, max_age_ms=policy.account_max_age_ms
        )
        recon = Recon(
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
            reads={record.scope.segment: reader},
            clock=gate.clock,
            corrected=corrected,
            local=source,
            keys=policy,
            boot_id=boot_id,
            account=account,
            async_local=source,
        )
        source.bind_recon(recon, account, settings=settings)
        await source.start(settings)
        report = await recon.full("CP_PWR_RECOVERY", boot=True, execute=False)
        assert report is not None, recon.incidents
        assert report.read.full
        after = facts(risk, engine)
        emit(
            {
                "boundary": "CP_PWR_PRODUCTION_QUERY_CONSUMER_RESULT",
                "consumer": "Recon.full/NativeLocalStateSource.adopt_native",
                "settled_state": after["order_state"],
                "facts": after,
            }
        )
        assert after["order_state"] == "FILLED", report.verdicts
        assert after["dispatch_state"] == "OUTCOME"
        assert after["financial_sha256"] != before["financial_sha256"]
        assert len(cast("list[object]", after["fill_rows"])) == 1
        emit({"boundary": "CP_PWR_QUERY_FILL_COMMITTED_FULL", "facts": after})
    except NativeReconHeldError as error:
        try:
            error.add_note(
                "CP_PWR_NATIVE_FILL_GUARD "
                + json.dumps(_native_fill_guard_diagnostic(error), sort_keys=True)
            )
        except Exception as diagnostic_error:  # noqa: BLE001 -- A diagnostic cannot replace the original product refusal.
            error.add_note(
                "CP_PWR_NATIVE_FILL_GUARD_DIAGNOSTIC_ERROR " + type(diagnostic_error).__name__
            )
        raise
    finally:
        await source.quiesce()


async def verify(risk: HandoffRig, gate: LoopbackGate, boot_id: str, settings: Settings) -> None:
    bind_model_machine(risk, boot_id, settings)
    engine, _observed = filled_engine(risk, gate, boot_id=boot_id)
    before = facts(risk, engine)
    assert before["dispatch_state"] == "OUTCOME"
    assert before["order_state"] == "FILLED"
    assert await engine.resume() == ()
    assert await engine.resume() == ()
    deadline = gate.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    assert (
        await engine.submit(risk.world.intents[0], deadline_ns=deadline)
    ).status is ExecStatus.DUPLICATE
    assert facts(risk, engine) == before
    emit({"boundary": "CP_PWR_FILLED_FULL_COLD_REOPEN", "facts": before})


async def send(risk: HandoffRig, gate: NativePowerGate, settings: Settings) -> None:
    async with native_entry(settings, risk, gate) as engine:
        intent = risk.world.intents[0]
        answer = await engine._intake.evaluate(intent, OccupiedInstruments({}))
        assert answer.answer is not None
        assert answer.answer.approval is not None
        await engine.submit(intent, deadline_ns=DEADLINE)
        raise AssertionError("the held original write escaped the CP-PWR kill boundary")


def main() -> None:
    directory, port, ca_file, mode, serial, *extra = sys.argv[1:]
    assert mode in {"power-send", "power-recover", "power-verify"}
    restoring = mode != "power-send"
    assert len(extra) == (1 if restoring else 0)
    watchdog = threading.Timer(WATCHDOG_S, os._exit, args=(3,))
    watchdog.daemon = True
    watchdog.start()
    try:
        with open_risk(
            Path(directory),
            int(serial),
            restore=restoring,
            clock_step_ns=POWER_OUTAGE_NS if restoring else 0,
            native_clock=True,
        ) as risk:
            settings = scenario_settings()
            clock = cast("ManualClock", risk.runtime.clock)
            if mode == "power-send":
                gate = NativePowerGate(clock, int(port), Path(ca_file), Hold(risk, None))
                asyncio.run(send(risk, gate, settings))
            else:
                reader = LoopbackGate(clock, int(port), Path(ca_file), Hold(risk, None))
                if mode == "power-recover":
                    asyncio.run(recover(risk, reader, extra[0], settings))
                else:
                    asyncio.run(verify(risk, reader, extra[0], settings))
    finally:
        watchdog.cancel()


if __name__ == "__main__":
    main()
