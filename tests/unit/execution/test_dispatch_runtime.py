"""Actual native Store TX2 exclusivity and Domain-only handoff, no LIVE authority.

The port is an observation spy: its asynchronous call independently reads actual
SENT/audit/context before a simulated byte. It never grants risk/LiveLock or returns
an exchange-verified state. All race, rollback and restart facts use the real Store.
"""

import asyncio
import hashlib
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_dispatch import BOUNDS, ContextRig, context_rig
from tests.unit.execution.test_journal_model import make_record
from tests.unit.execution.test_native_tx1 import dispatch_data, publication
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.execution.test_venue_models import algo, order
from trader.execution.dispatch import (
    AcceptanceBounds,
    DispatchBindingError,
    DispatchObservation,
    DispatchStage,
    NativeResult,
    NativeWrite,
    dispatch,
    send_window,
)
from trader.risk.prepared import EntryCommitted
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.journal_db import DbJournal, key_text
from trader.store.repos.base import load_row
from trader.store.repos.models import DispatchRow
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.production_ports import StoreDispatchContexts
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import MarginType, OrderKind, Side
from trader_domain.exec_journal import DispatchRecord, JournalConflictError, SinkFailureError
from trader_domain.guard_wire import WriteRequest, decode, encode
from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass
from trader_domain.venue_models import (
    AlgoRequest,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    OrderStore,
    OrderType,
    SettingRequest,
    Tif,
    VenueResult,
    VenueScope,
)
from trader_domain.venue_ports import DispatchToken, VenueWrites
from trader_domain.venue_write_binding import WriteOperation, WriteRow


class ObservedWrites:
    """No exchange truth: witness durable SENT before the first synthetic byte."""

    def __init__(self, current: ContextRig, *, fail: bool = False, cancel: bool = False) -> None:
        self.current = current
        self.calls: list[tuple[str, NativeWrite]] = []
        self.fail = fail
        self.cancel = cancel

    @property
    def scope(self) -> VenueScope:
        return self.current.record.scope

    async def observed(
        self, verb: str, token: DispatchToken, command: NativeWrite, deadline_ns: int
    ) -> NativeResult:
        assert (
            self.current.clock.monotonic_ns() < deadline_ns <= self.current.record.horizon_local_ns
        )
        row = stored(self.current)
        assert row.state == "SENT"
        assert row.sent_utc_ns is not None
        assert row.revision == 2
        assert token.key == command.dispatch_key == self.current.record.key
        context = await self.current.source.context(token.key, deadline_ns=deadline_ns)
        assert context is not None
        assert context.gate_request_sha256 == self.current.record.request_hash
        assert (
            context.client_id
            == decode(WriteRequest, self.current.record.canonical_request).client_id
        )
        assert (
            self.current.journal.owner.call(
                lambda writer: AuditLog(writer, self.current.clock).verify()
            )
            is not None
        )
        self.calls.append((verb, command))
        await asyncio.sleep(0)
        if self.cancel:
            raise asyncio.CancelledError
        if self.fail:
            raise OSError("synthetic lost reply after observed byte")
        return VenueResult(
            ClassifiedWriteOutcome(
                OutcomeClass.INDETERMINATE, "synthetic:observed_byte", segment=self.scope.segment
            ),
            None,
        )

    async def submit_order(
        self, token: DispatchToken, command: OrderRequest, *, deadline_ns: int
    ) -> NativeResult:
        return await self.observed("submit_order", token, command, deadline_ns)

    async def submit_algo(
        self, token: DispatchToken, command: AlgoRequest, *, deadline_ns: int
    ) -> NativeResult:
        return await self.observed("submit_algo", token, command, deadline_ns)

    async def cancel_order(
        self, token: DispatchToken, command: CancelRequest, *, deadline_ns: int
    ) -> NativeResult:
        return await self.observed("cancel_order", token, command, deadline_ns)

    async def cancel_algo(
        self, token: DispatchToken, command: CancelRequest, *, deadline_ns: int
    ) -> NativeResult:
        return await self.observed("cancel_algo", token, command, deadline_ns)

    async def amend_order(
        self, token: DispatchToken, command: AmendRequest, *, deadline_ns: int
    ) -> NativeResult:
        return await self.observed("amend_order", token, command, deadline_ns)

    async def set_leverage(
        self, token: DispatchToken, command: SettingRequest, *, deadline_ns: int
    ) -> NativeResult:
        return await self.observed("set_leverage", token, command, deadline_ns)

    async def set_margin_type(
        self, token: DispatchToken, command: SettingRequest, *, deadline_ns: int
    ) -> NativeResult:
        return await self.observed("set_margin_type", token, command, deadline_ns)


def stored(current: ContextRig) -> DispatchRow:
    row = current.journal.owner.call(
        lambda writer: load_row(writer, DispatchRow, (key_text(current.record.key),), current.clock)
    )
    assert row is not None
    return row


def ready(current: ContextRig) -> ContextRig:
    value = replace(current.record, gate_request_sha256=current.record.request_hash)
    return replace(current, record=value)


def command(current: ContextRig) -> OrderRequest:
    return order(
        dispatch_key=current.record.key,
        client_id=current.record.client_id,
        quantity=current.record.quantity,
        side=current.record.side,
    )


def native_row(current: ContextRig) -> WriteRow:
    wire = decode(WriteRequest, current.record.canonical_request)
    return WriteRow(
        wire.endpoint_id,
        current.record.scope.segment,
        WriteOperation.ORDER_NEW,
        "POST",
        "/synthetic",
        None,
    )


async def handoff(
    current: ContextRig,
    ports: ObservedWrites,
    *,
    record: DispatchRecord | None = None,
    deadline_ns: int = 1_000_000_000,
) -> DispatchObservation:
    return await dispatch(
        current.journal,
        cast("VenueWrites", ports),
        WriteOperation.ORDER_NEW,
        native_row(current),
        command(current),
        current.record if record is None else record,
        current.clock,
        boot_id=current.record.tx2_boot_id,
        deadline_ns=deadline_ns,
        bounds=BOUNDS,
    )


def test_real_tx2_commits_before_one_native_token_first_write(tmp_path: Path) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        ports = ObservedWrites(current)
        result = asyncio.run(handoff(current, ports))
        assert result.stage is DispatchStage.OBSERVED
        assert result.result is not None
        assert result.result.outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert result.result.snapshot is None
        assert len(ports.calls) == 1
        assert stored(current).state == "SENT"


def test_two_actual_journal_facades_and_twenty_callers_handoff_only_once(tmp_path: Path) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        other = DbJournal(current.journal.owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        ports = ObservedWrites(current)

        async def run() -> list[DispatchObservation]:
            return await asyncio.gather(
                *(
                    dispatch(
                        current.journal if index % 2 else other,
                        cast("VenueWrites", ports),
                        WriteOperation.ORDER_NEW,
                        native_row(current),
                        command(current),
                        current.record,
                        current.clock,
                        boot_id=current.record.tx2_boot_id,
                        deadline_ns=1_000_000_000,
                        bounds=BOUNDS,
                    )
                    for index in range(20)
                )
            )

        results = asyncio.run(run())
        assert sum(row.stage is DispatchStage.OBSERVED for row in results) == 1
        assert sum(row.stage is DispatchStage.ALREADY_HANDED for row in results) == 19
        assert len(ports.calls) == 1
        assert stored(current).revision == 2


def test_missing_actual_tx1_refuses_without_native_write(tmp_path: Path) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        ports = ObservedWrites(current)
        with pytest.raises(JournalConflictError, match="DB_UNRESERVED_KEY"):
            asyncio.run(handoff(current, ports))
        assert ports.calls == []


def test_actual_tx2_sql_failure_rolls_back_and_emits_zero_calls(tmp_path: Path) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        owner = current.journal.owner
        head = owner.call(lambda writer: AuditLog(writer, current.clock).verify())
        owner.call(
            lambda writer: writer.execute(
                "CREATE TRIGGER synthetic_tx2_failure BEFORE UPDATE ON dispatch "
                "BEGIN SELECT RAISE(ABORT,'synthetic TX2 failure'); END"
            )
        )
        ports = ObservedWrites(current)
        with pytest.raises(SinkFailureError, match="DB_CONSTRAINT_FAILED"):
            asyncio.run(handoff(current, ports))
        assert ports.calls == []
        assert stored(current).state == "CREATED"
        assert stored(current).revision == 1
        assert owner.call(lambda writer: AuditLog(writer, current.clock).verify()) == head


def test_changed_original_record_is_refused_by_actual_store_even_with_same_key(
    tmp_path: Path,
) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        changed = replace(current.record, recv_window_ms=current.record.recv_window_ms + 1)
        ports = ObservedWrites(current)
        with pytest.raises(JournalConflictError, match="DB_DISPATCH_ORIGINAL_CHANGED"):
            asyncio.run(handoff(current, ports, record=changed))
        assert ports.calls == []
        assert stored(current).state == "CREATED"


@pytest.mark.parametrize("fault", ["gate_hash", "boot", "scope", "quantity"])
def test_native_binding_faults_refuse_before_actual_tx2(tmp_path: Path, fault: str) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        ports = ObservedWrites(current)
        proposed = command(current)
        record = current.record
        boot = record.tx2_boot_id
        if fault == "gate_hash":
            record = replace(record, gate_request_sha256="b" * 64)
        elif fault == "boot":
            boot = "next-boot"
        elif fault == "scope":
            proposed = order(
                dispatch_key=record.key,
                client_id=record.client_id,
                key=type(record.instrument)(record.instrument.segment, "ETHUSDT"),
            )
        else:
            proposed = command(current).model_copy(update={"quantity": Decimal(2)})
        with pytest.raises(DispatchBindingError):
            asyncio.run(
                dispatch(
                    current.journal,
                    cast("VenueWrites", ports),
                    WriteOperation.ORDER_NEW,
                    native_row(current),
                    proposed,
                    record,
                    current.clock,
                    boot_id=boot,
                    deadline_ns=1_000_000_000,
                    bounds=BOUNDS,
                )
            )
        assert ports.calls == []
        assert stored(current).state == "CREATED"


def test_expired_local_horizon_emits_zero_calls_and_no_tx2(tmp_path: Path) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        current.clock.advance_ns(current.record.horizon_local_ns)
        ports = ObservedWrites(current)
        result = asyncio.run(handoff(current, ports))
        assert result.stage is DispatchStage.NOT_SENT
        assert ports.calls == []
        assert stored(current).state == "CREATED"


def test_send_window_keeps_the_stored_horizon_after_any_possible_acceptance() -> None:
    record = make_record()
    cutoff, latest_sign = send_window(record, BOUNDS)
    assert latest_sign - cutoff == BOUNDS.gate_timeout_ns
    assert (
        latest_sign
        + record.recv_window_ms * 1_000_000
        + BOUNDS.clock_uncertainty_ns
        + BOUNDS.acceptance_margin_ns
        == record.horizon_local_ns
    )
    assert cutoff + record.recv_window_ms * 1_000_000 < record.horizon_local_ns
    assert (cutoff, latest_sign) == (2_500_000_000, 4_500_000_000)


@pytest.mark.parametrize(
    "fields",
    [
        {"clock_uncertainty_ns": -1},
        {"acceptance_margin_ns": True},
        {"gate_timeout_ns": 1.0},
    ],
)
def test_acceptance_bounds_must_be_explicit_non_negative_integers(
    fields: dict[str, object],
) -> None:
    values: dict[str, object] = {
        "clock_uncertainty_ns": 0,
        "acceptance_margin_ns": 0,
        "gate_timeout_ns": 0,
        **fields,
    }
    with pytest.raises(DispatchBindingError, match="DISPATCH_ACCEPTANCE_BOUNDS_REFUSED"):
        AcceptanceBounds(**cast("dict[str, int]", values))
    with pytest.raises(DispatchBindingError, match="DISPATCH_ACCEPTANCE_BOUNDS_REFUSED"):
        send_window(make_record(), cast("AcceptanceBounds", object()))


@pytest.mark.parametrize("offset_ns", [0, 1, 1_000_000_000])
def test_handoff_at_or_after_the_send_cutoff_is_not_sent_without_tx2(
    tmp_path: Path, offset_ns: int
) -> None:
    """The horizon is not the send deadline: a handoff at the cutoff could still be accepted
    after the horizon, so nothing is claimed and no byte is offered."""
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        cutoff, _ = send_window(current.record, BOUNDS)
        assert cutoff < current.record.horizon_local_ns
        current.clock.advance_ns(cutoff + offset_ns)
        ports = ObservedWrites(current)
        result = asyncio.run(handoff(current, ports, deadline_ns=current.record.horizon_local_ns))
        assert result.stage is DispatchStage.NOT_SENT
        assert result.result is not None
        assert result.result.outcome.outcome_class is OutcomeClass.NOT_SENT
        assert ports.calls == []
        assert stored(current).state == "CREATED"


def test_handoff_before_the_cutoff_writes_with_a_deadline_inside_the_signing_window(
    tmp_path: Path,
) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        cutoff, latest_sign = send_window(current.record, BOUNDS)
        current.clock.advance_ns(cutoff - 1)
        seen: list[int] = []

        class Recording(ObservedWrites):
            async def observed(
                self, verb: str, token: DispatchToken, command: NativeWrite, deadline_ns: int
            ) -> NativeResult:
                seen.append(deadline_ns)
                return await super().observed(verb, token, command, deadline_ns)

        ports = Recording(current)
        result = asyncio.run(handoff(current, ports, deadline_ns=current.record.horizon_local_ns))
        assert result.stage is DispatchStage.OBSERVED
        assert len(ports.calls) == 1
        assert seen == [latest_sign]
        assert seen[0] < current.record.horizon_local_ns - current.record.recv_window_ms * 1_000_000
        assert stored(current).state == "SENT"


def test_claim_that_ends_at_the_cutoff_offers_no_byte(tmp_path: Path) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        cutoff, _ = send_window(current.record, BOUNDS)
        ports = ObservedWrites(current)

        class SlowClaim:
            def claim_sent(self, value: DispatchRecord) -> bool:
                result = current.journal.claim_sent(value)
                current.clock.advance_ns(cutoff)
                return result

        result = asyncio.run(
            dispatch(
                SlowClaim(),
                cast("VenueWrites", ports),
                WriteOperation.ORDER_NEW,
                native_row(current),
                command(current),
                current.record,
                current.clock,
                boot_id=current.record.tx2_boot_id,
                deadline_ns=current.record.horizon_local_ns,
                bounds=BOUNDS,
            )
        )
        # TX2 committed SENT, so this is not the never-sent CREATED case (O2): its own
        # stage leaves the SENT row for reconciliation and offers no byte.
        assert result.stage is DispatchStage.CLAIMED_NOT_SENT
        assert result.result is not None
        assert result.result.outcome.outcome_class is OutcomeClass.NOT_SENT
        assert stored(current).state == "SENT"
        assert ports.calls == []


def test_actual_slow_tx2_expires_before_any_native_write(tmp_path: Path) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        ports = ObservedWrites(current)

        class DelayedOriginal:
            def claim_sent(self, value: DispatchRecord) -> bool:
                result = current.journal.claim_sent(value)
                current.clock.advance_ns(1_000_000_000)
                return result

        result = asyncio.run(
            dispatch(
                DelayedOriginal(),
                cast("VenueWrites", ports),
                WriteOperation.ORDER_NEW,
                native_row(current),
                command(current),
                current.record,
                current.clock,
                boot_id=current.record.tx2_boot_id,
                deadline_ns=1_000_000_000,
                bounds=BOUNDS,
            )
        )
        # TX2 committed SENT before the window closed: never the CREATED O2 case.
        assert result.stage is DispatchStage.CLAIMED_NOT_SENT
        assert ports.calls == []
        assert stored(current).state == "SENT"


def test_lost_reply_never_retries_or_returns_verified_state(tmp_path: Path) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        ports = ObservedWrites(current, fail=True)
        first = asyncio.run(handoff(current, ports))
        second = asyncio.run(handoff(current, ports))
        assert first.result is not None
        assert first.result.outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert first.result.snapshot is None
        assert second.stage is DispatchStage.ALREADY_HANDED
        assert len(ports.calls) == 1


def test_cancellation_and_actual_store_reopen_cannot_resend_old_tx2(tmp_path: Path) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        ports = ObservedWrites(current, cancel=True)
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(handoff(current, ports))
        assert stored(current).state == "SENT"
        current.runtime.close()
        later = ExecutionStoreRuntime(
            ManualClock(0, 0), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        try:
            later.open_writer(
                core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
            )
            assert later.journal.claim_sent(current.record) is False
        finally:
            later.close()
        assert len(ports.calls) == 1


@pytest.mark.parametrize("operation", tuple(WriteOperation))
def test_all_seven_native_verbs_handoff_only_after_actual_tx2(
    tmp_path: Path, operation: WriteOperation
) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        base = current.record
        wire = replace(
            decode(WriteRequest, base.canonical_request),
            endpoint_id="SYNTHETIC_" + operation.value,
        )
        if operation is WriteOperation.ALGO_NEW:
            proposed: NativeWrite = algo(dispatch_key=base.key, client_id=base.client_id)
            base = replace(base, kind=OrderKind.ALGO, side=Side.SELL, quantity=None)
        elif operation in {WriteOperation.ORDER_CANCEL, WriteOperation.ALGO_CANCEL}:
            proposed = CancelRequest(
                scope=base.scope,
                key=base.instrument,
                dispatch_key=base.key,
                client_id=None,
                venue_order_id="42",
                store=OrderStore.ORDER
                if operation is WriteOperation.ORDER_CANCEL
                else OrderStore.ALGO,
            )
            base = replace(base, client_id=None, kind=None, side=None, quantity=None)
        elif operation is WriteOperation.ORDER_AMEND:
            proposed = AmendRequest(
                scope=base.scope,
                key=base.instrument,
                dispatch_key=base.key,
                client_id=None,
                venue_order_id="42",
                envelope=None,
                quantity=None,
                price=Decimal(101),
            )
            base = replace(base, client_id=None, kind=None, side=None, quantity=None)
        elif operation in {WriteOperation.LEVERAGE, WriteOperation.MARGIN_TYPE}:
            proposed = SettingRequest(
                scope=base.scope,
                key=base.instrument,
                dispatch_key=base.key,
                leverage=5 if operation is WriteOperation.LEVERAGE else None,
                margin_type=MarginType.ISOLATED
                if operation is WriteOperation.MARGIN_TYPE
                else None,
            )
            base = replace(base, client_id=None, kind=None, side=None, quantity=None)
        else:
            proposed = command(current)
        payload = encode(wire)
        record = replace(
            base,
            canonical_request=payload,
            request_hash=hashlib.sha256(payload).hexdigest(),
            gate_request_sha256=hashlib.sha256(payload).hexdigest(),
        )
        current = replace(current, record=record)
        current.journal.reserve(record)
        row = WriteRow(
            wire.endpoint_id, record.scope.segment, operation, "POST", "/synthetic", None
        )
        ports = ObservedWrites(current)
        result = asyncio.run(
            dispatch(
                current.journal,
                cast("VenueWrites", ports),
                operation,
                row,
                proposed,
                record,
                current.clock,
                boot_id=record.tx2_boot_id,
                deadline_ns=1_000_000_000,
                bounds=BOUNDS,
            )
        )
        expected = {
            WriteOperation.ORDER_NEW: "submit_order",
            WriteOperation.ALGO_NEW: "submit_algo",
            WriteOperation.ORDER_CANCEL: "cancel_order",
            WriteOperation.ALGO_CANCEL: "cancel_algo",
            WriteOperation.ORDER_AMEND: "amend_order",
            WriteOperation.LEVERAGE: "set_leverage",
            WriteOperation.MARGIN_TYPE: "set_margin_type",
        }
        assert result.stage is DispatchStage.OBSERVED
        assert [verb for verb, _ in ports.calls] == [expected[operation]]
        assert result.result is not None
        assert result.result.snapshot is None


def test_actual_risk_prepared_native_tx1_then_exclusive_tx2_and_one_handoff(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as original:
        service = publication(original)

        async def commit() -> DispatchRecord:
            async with original.engine.prepare_entry(original.world.intents[0]) as prepared:
                record = dispatch_data(prepared)
                result = service.commit(prepared, record)
                assert isinstance(result, EntryCommitted)
                assert result.dispatch == record
                return record

        record = asyncio.run(commit())
        clock = original.runtime.journal.clock
        assert isinstance(clock, ManualClock)
        current = ContextRig(
            original.runtime,
            original.runtime.journal,
            clock,
            record,
            StoreDispatchContexts(
                original.runtime.journal, boot_id=record.tx2_boot_id, bounds=BOUNDS
            ),
        )
        wire = decode(WriteRequest, record.canonical_request)
        proposed = order(
            dispatch_key=record.key,
            client_id=record.client_id,
            side=record.side,
            quantity=record.quantity,
            envelope=wire.envelope,
            order_type=OrderType(wire.params["type"]),
            price=Decimal(wire.params["price"]) if "price" in wire.params else None,
            tif=Tif(wire.params["timeInForce"]) if "timeInForce" in wire.params else None,
        )
        ports = ObservedWrites(current)
        result = asyncio.run(
            dispatch(
                current.journal,
                cast("VenueWrites", ports),
                WriteOperation.ORDER_NEW,
                native_row(current),
                proposed,
                record,
                clock,
                boot_id=record.tx2_boot_id,
                deadline_ns=1_000_000_000,
                bounds=BOUNDS,
            )
        )
        assert result.stage is DispatchStage.OBSERVED
        assert len(ports.calls) == 1
        assert stored(current).state == "SENT"
        assert original.durable.is_durable() is True
