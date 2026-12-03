"""Actual native PAPER protection coordinator using the original Guard and Desk.

The public input is an existing durable effect coordinate.  Neither completion
of this coroutine nor a venue acknowledgement is an effect-completion receipt.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Concrete original native owners, never a caller-supplied port.
import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Never, cast

from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values
from trader.config.keys import EXEC_SETTLE_WINDOW_MS, REGISTERED_KEYS
from trader.execution.engine import ExecEngine, ExecTiming
from trader.execution.guard import Guard, GuardJob, GuardJobKind
from trader.execution.intake import IntentIntake
from trader.execution.protection import (
    ProtectionDesk,
    ProtectionKeys,
    ProtectionStatus,
)
from trader.risk.memory_store import InvalidCommit
from trader.sys.power.boot import read_boot_id
from trader.sys.service import paper_financial_source
from trader.sys.service import paper_protection_records as records_module
from trader.sys.service import paper_protection_source as source_module
from trader.sys.service.paper_protection_records import NativePaperProtectionRecords
from trader_domain.exec_plan import plan_management_order, plan_management_take_profit
from trader_domain.guard_wire import GateOrigin
from trader_domain.manage_vocab import ManageAction
from trader_domain.management_command import TakeProfitRequest

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.config.settings import Settings
    from trader.execution.system import SystemReport, SystemWrite
    from trader.sys.service.management_runtime import (
        NativeManagementAdmission,
        NativeManagementJournalOwner,
        NativeManagementRuntime,
    )
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.contract_family import ContractFamily
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.exec_machine import LocalEvidence, OrderEvidence, OrderRecord
    from trader_domain.guard_wire import GateEnvelope
    from trader_domain.management_command import ManagementCommand
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_ports import GateAnswer
    from trader_domain.risk_verdict import ApprovedOrderIntent


class _NoEntry:
    """The system-only Engine has no risk evaluation or PRIMARY composition."""

    @asynccontextmanager
    async def admit(self, _intent: TradeIntent) -> AsyncIterator[Never]:
        raise InvalidCommit("PAPER_PROTECTION_CANNOT_ADMIT_ENTRY")
        yield  # type: ignore[unreachable]  # pragma: no cover -- Async contextmanager's protocol, always refuses before yield.

    async def inputs(
        self,
        _approved: ApprovedOrderIntent,
        _key: DispatchKey,
        *,
        deadline_ns: int,
    ) -> Never:
        del deadline_ns
        raise InvalidCommit("PAPER_PROTECTION_CANNOT_PLAN_ENTRY")

    async def evaluate(self, _intent: TradeIntent) -> Never:
        raise InvalidCommit("PAPER_PROTECTION_CANNOT_EVALUATE_ENTRY")

    async def dry_run(self, _intent: TradeIntent) -> Never:
        raise InvalidCommit("PAPER_PROTECTION_CANNOT_EVALUATE_ENTRY")

    async def recheck(self, _intent: TradeIntent, _prior: GateAnswer) -> Never:
        raise InvalidCommit("PAPER_PROTECTION_CANNOT_EVALUATE_ENTRY")

    async def feasibility(self, _intent: TradeIntent) -> Never:
        raise InvalidCommit("PAPER_PROTECTION_CANNOT_EVALUATE_ENTRY")

    def occupied(self, _intent: TradeIntent) -> Never:
        raise InvalidCommit("PAPER_PROTECTION_CANNOT_ADMIT_ENTRY")

    def acknowledge(
        self, _key: DispatchKey, _order: OrderRecord, _evidence: OrderEvidence
    ) -> Never:
        raise InvalidCommit("PAPER_PROTECTION_CANNOT_ACK_PRIMARY")

    def outcome(
        self, _key: DispatchKey, _order: OrderRecord, _evidence: OrderEvidence | LocalEvidence
    ) -> Never:
        raise InvalidCommit("PAPER_PROTECTION_CANNOT_SETTLE_PRIMARY")


class _Uncertainty:
    def __init__(self, clock_bundle: NativePaperClockBundle) -> None:
        self._bundle = clock_bundle

    def uncertainty_ns(self) -> int | None:
        # Actual original native clock metadata is rechecked before its reader.
        values = native_paper_market_bundle_values(self._bundle)
        if values["_clock"] is None:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_CLOCK_REQUIRED")
        estimate = self._bundle.exchange_time.estimate()
        return estimate.uncertainty_ns if estimate.usable_for_signing else None


class _Writer:
    def __init__(self, records: NativePaperProtectionRecords, engine: ExecEngine) -> None:
        self._records, self._engine = records, engine

    async def submit_system(
        self,
        request: SystemWrite,
        *,
        family: ContractFamily,
        envelope: GateEnvelope | None,
        origin: GateOrigin,
        trade_id: str | None,
        safety_exit: bool,
        deadline_ns: int,
    ) -> SystemReport:
        stage = source_module.protection_stage(self._records)
        if stage.request is not None:
            raise InvalidCommit("PAPER_PROTECTION_ONE_ORIGINAL_REQUEST_REQUIRED")
        await source_module.recheck_management(stage)
        source_module.prepare_request(stage, request)
        try:
            result = await self._engine.submit_system(
                request,
                family=family,
                envelope=envelope,
                origin=origin,
                trade_id=trade_id,
                safety_exit=safety_exit,
                deadline_ns=deadline_ns,
            )
            # Only a genuine paired Source FULL has an outcome to publish.
            await source_module.finish_dispatch(stage, result)
            return result
        finally:
            source_module.retire_request(stage)


@dataclass(slots=True)
class _Owner:
    records: NativePaperProtectionRecords
    binding: source_module._ProtectionBinding
    engine: ExecEngine
    desk: ProtectionDesk
    guard: Guard
    keys: ProtectionKeys
    writer: _Writer
    reads: source_module.ProtectionReads
    pending: dict[asyncio.Task[object], asyncio.Task[object]] = field(default_factory=dict)
    failures: list[BaseException] = field(default_factory=list)
    closed: bool = False


class NativePaperProtection:
    def __init__(
        self,
        runtime: NativePaperRuntime,
        *,
        clock_bundle: NativePaperClockBundle,
        market: BinanceMarketSource,
    ) -> None:
        records = NativePaperProtectionRecords(runtime)
        actor = records_module._owned(records)
        source = actor.runtime._open_source
        if type(source) is not paper_financial_source.NativePaperFinancialSource:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SOURCE_REQUIRED")
        original, binding = paper_financial_source._economic_bound(source)
        # Native PAPER's admitted market scope is currently one USD-M venue.
        # Multiple scopes require separately bound actors, never guessed routing.
        if len(binding.venues) != 1:
            raise InvalidCommit("PAPER_PROTECTION_ONE_ORIGINAL_SCOPE_REQUIRED")
        native = source_module.bind_protection(
            records,
            clock_bundle=clock_bundle,
            market=market,
            scope=binding.venues[0].scope,
        )
        settings = original.settings
        timing = ExecTiming(
            recv_window_write_ms=_registered(settings, "exec.recv_window_write_ms"),
            acceptance_margin_ms=_registered(settings, "exec.acceptance_margin_ms"),
            gate_write_timeout_ms=_registered(settings, "exec.gate.write_timeout_ms"),
            max_clock_uncertainty_ms=clock_bundle.service.policy.max_uncertainty_ms,
        )
        refusal = _NoEntry()
        engine = ExecEngine(
            clock=actor.clock,
            journal=records,
            writes=native.economic.venue,
            rows=WRITE_TABLE,
            admission=refusal,
            plans=refusal,
            uncertainty=_Uncertainty(clock_bundle),
            orders=records,
            oms=refusal,
            outcomes=refusal,
            occupancy=refusal,
            intake=IntentIntake(refusal),
            timing=timing,
            boot_id=read_boot_id(),
            system=records.system_ledger(),
            settlement=records,
        )
        records.bind_engine(engine)
        keys = ProtectionKeys.from_settings(
            settings,
            settle_window_ms=settings.get(EXEC_SETTLE_WINDOW_MS),
            handoff_ms=timing.gate_write_timeout_ms,
        )
        writer = _Writer(records, engine)
        reads = source_module.ProtectionReads(native)
        desk = ProtectionDesk(clock=actor.clock, writer=writer, reads=reads, keys=keys)
        desk._bind_native_checkpoint(records)
        guard = Guard(clock=actor.clock, desk=desk, writer=writer, keys=keys)
        self._owner = _Owner(records, native, engine, desk, guard, keys, writer, reads)

    async def execute_management(  # noqa: PLR0913 -- Original command/Core row and caller DB bound stay explicit.
        self,
        command: ManagementCommand,
        *,
        core: NativeManagementJournalOwner,
        runtime: NativeManagementRuntime,
        financial_task: asyncio.Task[object],
        entry_intent_id: str,
        risk_record_hash: str,
        core_record_ref: str,
        core_record_revision: int,
        core_record_sha256: str,
        journal_deadline_ns: int,
    ) -> tuple[SystemReport, int]:
        """Retain one normal SYSTEM operation in the existing protection owner."""
        owner = _owner(self)
        actor = records_module._owned(owner.records)
        caller = asyncio.current_task()
        if caller is None or caller is not financial_task or owner.closed or owner.pending:
            raise InvalidCommit("PAPER_MANAGEMENT_FRESH_RETAINED_CALL_REQUIRED")
        retained = asyncio.create_task(
            self._run_management(
                command,
                core=core,
                runtime=runtime,
                financial_task=financial_task,
                entry_intent_id=entry_intent_id,
                risk_record_hash=risk_record_hash,
                core_record_ref=core_record_ref,
                core_record_revision=core_record_revision,
                core_record_sha256=core_record_sha256,
                journal_deadline_ns=journal_deadline_ns,
            )
        )
        owner.pending[retained] = caller
        retained.add_done_callback(_observe_task)
        try:
            async with asyncio.timeout(
                (journal_deadline_ns - actor.clock.monotonic_ns()) / 1_000_000_000
            ):
                return await asyncio.shield(retained)
        except BaseException:
            source_module.revoke(owner.binding, retained)
            await _join_market_retirement(retained)
            raise

    async def _run_management(  # noqa: PLR0913 -- Same immutable original observation, no second operation repository.
        self,
        command: ManagementCommand,
        *,
        core: NativeManagementJournalOwner,
        runtime: NativeManagementRuntime,
        financial_task: asyncio.Task[object],
        entry_intent_id: str,
        risk_record_hash: str,
        core_record_ref: str,
        core_record_revision: int,
        core_record_sha256: str,
        journal_deadline_ns: int,
    ) -> tuple[SystemReport, int]:
        owner, stage = _owner(self), None
        admission: NativeManagementAdmission | None = None
        failure: BaseException | None = None
        try:
            child = asyncio.current_task()
            if child is None or owner.pending.get(child) is not financial_task:
                raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_CHILD_REQUIRED")  # noqa: TRY301 -- Keep the original failure and retirement together.
            horizon = command.operation_horizon
            if horizon is None:
                raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_HORIZON_REQUIRED")  # noqa: TRY301 -- Retain failure and finish the original child cleanup.
            admission = await core.admit_pending(
                command,
                core_record_ref,
                runtime=runtime,
                financial_task=financial_task,
                journal_deadline_ns=journal_deadline_ns,
            )
            origin = await source_module.read_origin(
                owner.binding,
                None,
                None,
                deadline_ns=journal_deadline_ns,
                management_command=command,
                risk_record_hash=risk_record_hash,
                core_record_ref=core_record_ref,
                core_record_revision=core_record_revision,
                core_record_sha256=core_record_sha256,
            )
            if origin.dispatch.key.intent_id != entry_intent_id:
                raise InvalidCommit("PAPER_MANAGEMENT_ORIGINAL_CORE_ENTRY_CHANGED")  # noqa: TRY301 -- Retain failure and finish the original child cleanup.
            stage = await source_module.begin_stage(
                owner.binding,
                origin,
                owner.desk,
                deadline_ns=horizon.deadline_mono_ns,
                verify_deadline_ms=records_module.original_verify_deadline_ms(origin),
                management_core=core,
                management_admission=admission,
                journal_deadline_ns=journal_deadline_ns,
            )
            cover = stage.cover
            if isinstance(command, TakeProfitRequest):
                if cover is None or origin.request.envelope is None:
                    raise InvalidCommit("PAPER_MANAGEMENT_NATIVE_ACTION_FACTS_UNAVAILABLE")  # noqa: TRY301 -- Retain the physical failure and finish the original child cleanup.
                request = plan_management_take_profit(
                    original_request=origin.request,
                    intent=command.intent,
                    plan=command.plan,
                    kind=command.kind,
                    scope=cover.trade.scope,
                    key=cover.trade.key,
                    entry_side=cover.trade.entry_side,
                )
                report = await owner.desk.add_take_profit(
                    origin.trade_id,
                    price=command.plan.target.price,
                    quantity=command.plan.target.quantity,
                    prepared_request=request,
                    deadline_ns=horizon.deadline_mono_ns,
                )
                return report, source_module.management_sequence(stage)
            quantity = command.step.quantity
            if (
                cover is None
                or quantity is None
                or command.step.action not in {ManageAction.CLOSE, ManageAction.REDUCE}
                or origin.request.envelope is None
            ):
                raise InvalidCommit("PAPER_MANAGEMENT_NATIVE_ACTION_FACTS_UNAVAILABLE")  # noqa: TRY301 -- Retain failure and finish the original child cleanup.
            request = plan_management_order(
                original_request=origin.request,
                intent=command.intent,
                step=command.step,
                scope=cover.trade.scope,
                key=cover.trade.key,
                entry_side=cover.trade.entry_side,
            )
            report = await owner.writer.submit_system(
                request,
                family=cover.trade.family,
                envelope=request.envelope,
                origin=GateOrigin.SYSTEM,
                trade_id=origin.trade_id,
                safety_exit=False,
                deadline_ns=horizon.deadline_mono_ns,
            )
            return report, source_module.management_sequence(stage)
        except BaseException as error:
            failure = error
            owner.failures.append(error)
            raise
        finally:
            try:
                try:
                    await _drain_management_original(core)
                except BaseException as cleanup:
                    owner.failures.append(cleanup)
                    if failure is None or cleanup is failure:
                        raise
                    raise BaseExceptionGroup(
                        "management action and original Core work failed", [failure, cleanup]
                    ) from None
            finally:
                await _retire_protection(
                    owner, stage, asyncio.current_task(), failure, admission=admission
                )

    async def protect_primary(
        self, publication_id: str, event_ordinal: int, *, deadline_ns: int
    ) -> None:
        owner = _owner(self)
        actor = records_module._owned(owner.records)
        caller = asyncio.current_task()
        if (
            caller is None
            or owner.closed
            or owner.pending
            or type(deadline_ns) is not int
            or actor.clock.monotonic_ns() >= deadline_ns
        ):
            raise InvalidCommit("PAPER_PROTECTION_FRESH_RETAINED_CALL_REQUIRED")
        retained = asyncio.create_task(self._run(publication_id, event_ordinal, deadline_ns))
        owner.pending[retained] = caller
        retained.add_done_callback(_observe_task)
        try:
            async with asyncio.timeout((deadline_ns - actor.clock.monotonic_ns()) / 1_000_000_000):
                await asyncio.shield(retained)
        except BaseException:
            source_module.revoke(owner.binding, retained)
            await _join_market_retirement(retained)
            raise

    async def recover_primary(
        self, publication_id: str, event_ordinal: int, *, deadline_ns: int
    ) -> None:
        """Retain the original debt's cold QUERY/Guard work before S9, never an entry."""
        owner = _owner(self)
        actor = records_module._owned(owner.records)
        caller = asyncio.current_task()
        if (
            caller is None
            or owner.closed
            or owner.pending
            or type(deadline_ns) is not int
            or actor.clock.monotonic_ns() >= deadline_ns
        ):
            raise InvalidCommit("PAPER_PROTECTION_FRESH_RETAINED_CALL_REQUIRED")
        retained = asyncio.create_task(
            self._run(publication_id, event_ordinal, deadline_ns, recovery=True)
        )
        owner.pending[retained] = caller
        retained.add_done_callback(_observe_task)
        try:
            async with asyncio.timeout((deadline_ns - actor.clock.monotonic_ns()) / 1_000_000_000):
                await asyncio.shield(retained)
        except BaseException:
            source_module.revoke(owner.binding, retained)
            await _join_market_retirement(retained)
            raise

    async def _run(
        self, publication_id: str, event_ordinal: int, deadline_ns: int, *, recovery: bool = False
    ) -> None:
        owner = _owner(self)
        stage = None
        failure: BaseException | None = None
        try:
            origin = await source_module.read_origin(
                owner.binding,
                publication_id,
                event_ordinal,
                deadline_ns=deadline_ns,
            )
            # A settings default upgrade cannot reinterpret an approved old
            # origin, including a resting PRIMARY that fills after the upgrade.
            verify_deadline_ms = records_module.original_verify_deadline_ms(origin)
            if not recovery:
                deadline_ns = min(
                    deadline_ns,
                    origin.first_fill_mono_ns + verify_deadline_ms * 1_000_000,
                )
            # Cold QUERY uses its caller's configured READ budget. The restored
            # cover's first-fill deadline and every TX/send cap remain original.
            binding, fills = records_module.initial_binding(
                origin,
                current_boot_id=owner.engine._boot_id,
                verify_deadline_ms=verify_deadline_ms,
            )
            stage = await source_module.begin_stage(
                owner.binding,
                origin,
                owner.desk,
                deadline_ns=deadline_ns,
                verify_deadline_ms=verify_deadline_ms,
            )
            if recovery:
                await source_module.recover_stop(stage)
                source_module._stage_current(stage)
                # Replay retires the dead process's placement call stack after
                # its real CID/FULL projection. SENT and already-OUTCOME cuts
                # keep every financial/pending/retry duty and original deadline.
                owner.desk.cover(origin.trade_id).depth = 0
            owner.guard.enqueue(
                GuardJob(
                    kind=GuardJobKind.PROTECT,
                    due_mono_ns=owner.engine._clock.monotonic_ns(),
                    binding=binding,
                    fills=fills,
                )
            )
            results = await owner.guard.run_due()
            if (
                len(results) != 1
                or results[0].error is not None
                or results[0].status not in {ProtectionStatus.VERIFIED, ProtectionStatus.FLAT}
            ):
                raise InvalidCommit("PAPER_PROTECTION_VERIFIED_COVER_OR_FLAT_STILL_OWED")  # noqa: TRY301 -- Preserve real retained failure until physical retirement.
        except BaseException as error:
            failure = error
            owner.failures.append(error)
            raise
        finally:
            await _retire_protection(owner, stage, asyncio.current_task(), failure)

    async def receive_market(self, captured: object) -> None:
        """Retain one original MARKET delivery; only durable rows can acknowledge it."""
        owner = _owner(self)
        caller = asyncio.current_task()
        if caller is None or owner.closed or owner.pending:
            raise InvalidCommit("PAPER_PROTECTION_FRESH_RETAINED_CALL_REQUIRED")
        # The genuine lender owns the fixed reception deadline and cancellation.
        # No caller value starts a fresh protection window here.
        retained = asyncio.create_task(self._run_market(captured))
        owner.pending[retained] = caller
        retained.add_done_callback(_observe_task)
        try:
            owner.binding.source.bind_protection_delivery(captured, retained)
            await asyncio.shield(retained)
        except BaseException:
            try:
                source_module.revoke(owner.binding, retained)
            except InvalidCommit as retirement_error:
                owner.failures.append(retirement_error)
            finally:
                # The lender cannot retire this delivery while our child may
                # still enqueue Writer work. Even a failed revocation must
                # join this exact task's existing finally before leaving.
                await _join_market_retirement(retained)
            raise

    async def _run_market(self, captured: object) -> None:
        owner = _owner(self)
        retained = asyncio.current_task()
        if retained is None or retained not in owner.pending:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_RETAINED_RECEIVER_REQUIRED")
        stage = None
        failure: BaseException | None = None
        try:
            if await source_module.delivery_receipt(owner.binding, captured) is not None:
                return
            stage, event, fills = await source_module.begin_market_stage(
                owner.binding,
                captured,
                owner.desk,
            )
            await owner.desk.on_native_event(
                stage.origin.trade_id,
                event,
                fills,
                management_dispatch=stage.origin.delivery_dispatch,
            )
            # Desk's intermediate checkpoints never consume this delivery. The
            # original Source issues its terminal capture only after processing.
            await source_module.finish_market_stage(stage, captured)
        except BaseException as error:
            failure = error
            owner.failures.append(error)
            raise
        finally:
            await _retire_protection(owner, stage, retained, failure)

    async def close(self) -> None:
        owner = self._owner
        owner.closed = True
        for task in owner.pending:
            source_module.revoke(owner.binding, task)
        results = await asyncio.gather(
            *(asyncio.shield(task) for task in tuple(owner.pending)), return_exceptions=True
        )
        await source_module.quiesce(owner.binding.source)
        if owner.pending or any(isinstance(result, BaseException) for result in results):
            raise InvalidCommit("PAPER_PROTECTION_PHYSICAL_RETIREMENT_DEBT")


async def _retire_protection(
    owner: _Owner,
    stage: source_module._ProtectionStage | None,
    task: asyncio.Task[object] | None,
    failure: BaseException | None,
    *,
    admission: NativeManagementAdmission | None = None,
) -> None:
    try:
        await source_module.retire_stage(owner.binding, stage)
    except BaseException as cleanup:
        owner.failures.append(cleanup)
        if failure is None:
            raise
    else:
        # Only the actual physical barrier/retirement permits this admission's
        # release. A cleanup failure retains the same visible operation debt.
        if admission is not None:
            admission.release()
    finally:
        if task is not None:
            owner.pending.pop(cast("asyncio.Task[None]", task), None)


async def _drain_management_original(core: NativeManagementJournalOwner) -> None:
    """Retire only this child's original work; observations keep their own result."""
    if core._job is None or core._caller is asyncio.current_task():
        await core.drain_original()


async def _join_market_retirement(retained: asyncio.Task[object]) -> None:
    """Drain the original child despite repeated observer cancellation.

    This is the loan-return boundary, not another caller timeout. The retained
    child's original deadline, Writer barrier and pending/failure accounting
    remain its own; finishing here grants no successful delivery or ACK.
    """
    while not retained.done():
        try:
            await asyncio.shield(retained)
        except asyncio.CancelledError:
            # A repeated cancellation of this observer must not cancel the
            # child or release its loan before its actual finally has returned.
            continue
        except BaseException:
            if not retained.done():
                raise
    _observe_task(retained)


def _observe_task(task: asyncio.Task[object]) -> None:
    if not task.cancelled():
        task.exception()


def _registered(settings: Settings, name: str) -> int:
    matches = tuple(key for key in REGISTERED_KEYS if key.name == name)
    if len(matches) != 1:
        raise InvalidCommit("PAPER_PROTECTION_REGISTERED_SETTING_REQUIRED")
    value = settings.get(matches[0])
    if type(value) is not int or value <= 0:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SETTING_VALUE_REQUIRED")
    return value


def _owner(producer: NativePaperProtection) -> _Owner:
    owner = producer._owner
    records_module._cleanup_owned(owner.records)
    return owner
