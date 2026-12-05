"""Actual native parent-query lifetime; controls remain UNRUN on the candidate."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution import test_native_protection_events as event_cases
from tests.unit.execution import test_trade_completed_publication as publication_cases
from tests.unit.execution.e12_support import TRADE_ID, E12Rig, filled_rig
from tests.unit.service import native_paper_market_peer as market_peer
from tests.unit.service import test_native_paper_market_refresh as market_cases
from trader.execution import settings_writes
from trader.execution.engine import ExecEngine
from trader.execution.protection import ProtectionError, ProtectionStatus
from trader.execution.settings_writes import SettingsWriter
from trader.sys.service import paper_protection_source, paper_settings
from trader_domain.exec_machine import TradeState
from trader_domain.venue_models import SettingRequest
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.adapters.sim import SimExchange
    from trader.execution.protection import ProtectionDesk
    from trader.execution.settings_writes import SettingsOutcome, SettingTarget
    from trader.execution.system import SystemReport, SystemWrite
    from trader.sys.service.paper_protection import NativePaperProtection
    from trader_domain.contract_family import ContractFamily
    from trader_domain.exchange_models import MarginType
    from trader_domain.guard_wire import GateEnvelope, GateOrigin
    from trader_domain.risk_codes import RiskCode
    from trader_domain.venue_models import VenueAlgo, VenueConfig, VenuePosition, VenueResult
    from trader_domain.venues import InstrumentKey

initial_inputs = market_cases.initial_inputs
crossing_peer = market_peer.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]

_WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


async def _wait(event: asyncio.Event) -> None:
    async with asyncio.timeout(_WAIT_SECONDS):
        await event.wait()


@dataclass(slots=True)
class _SettingSetupWitness:
    """Passive scalars from the original factory; no extra venue read or changed result."""

    rows: list[dict[str, object]] = field(default_factory=list)
    primary_entered: bool = False

    def record(self, phase: str, **facts: object) -> None:
        if len(self.rows) < 12:
            self.rows.append({"phase": phase, **facts})

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        original_prepare = SettingsWriter.prepare
        original_config = SettingsWriter._config
        original_check = paper_settings._SettingCheck.check
        original_submit = ExecEngine.submit_system

        async def prepare(writer: SettingsWriter, target: SettingTarget) -> SettingsOutcome:
            self.record(
                "target",
                symbol=str(target.key.symbol),
                segment=target.key.segment.value,
                family=target.family.value,
                requested=target.leverage,
                family_cap=target.family_cap,
                bracket_cap=target.bracket_cap,
                planned=target.planned_leverage,
                original_deadline_ns=writer._deadline_ns,
            )
            result = await original_prepare(writer, target)
            self.record(
                "outcome",
                verdict=result.verdict.value,
                code=None if result.code is None else result.code.value,
                leverage=result.leverage,
                writes=[operation.value for operation in result.writes],
            )
            return result

        async def config(writer: SettingsWriter, key: InstrumentKey) -> VenueConfig | None:
            result = await original_config(writer, key)
            self.record(
                "original_config",
                present=result is not None,
                kind=None if result is None else result.kind.value,
                leverage=None if result is None else result.leverage,
                margin=None
                if result is None or result.margin_type is None
                else result.margin_type.value,
                observed_mono_ns=writer._clock.monotonic_ns(),
            )
            return result

        def check(
            setting: paper_settings._SettingCheck,
            key: InstrumentKey,
            *,
            leverage: int,
            margin_type: MarginType,
        ) -> tuple[RiskCode, ...]:
            result = original_check(setting, key, leverage=leverage, margin_type=margin_type)
            inputs, limits = setting.inputs.inputs.inputs, setting.inputs.inputs.limits
            spec = inputs.instrument(key)
            account = inputs.account(venue_of(key.segment))
            held = () if account is None else tuple(p for p in account.positions if p.key == key)
            self.record(
                "original_H5",
                codes=[code.value for code in result],
                book=inputs.book.value,
                input_utc_ns=inputs.now_utc_ns,
                spec_family=None if spec is None else spec.family.value,
                maximum=limits.max_leverage,
                family_maximum=None
                if spec is None
                else limits.family_limits(spec.family).max_leverage,
                account_present=account is not None,
                position_count=len(held),
                positions=[
                    {
                        "quantity": str(p.quantity),
                        "entry_price": str(p.entry_price),
                        "leverage": p.leverage,
                        "margin": p.margin_type.value,
                    }
                    for p in held[:4]
                ],
            )
            return result

        async def submit(  # noqa: PLR0913 -- Preserve the original system-write signature.
            engine: ExecEngine,
            request: SystemWrite,
            *,
            family: ContractFamily,
            envelope: GateEnvelope | None,
            origin: GateOrigin,
            trade_id: str | None,
            safety_exit: bool,
            deadline_ns: int,
        ) -> SystemReport:
            result = await original_submit(
                engine,
                request,
                family=family,
                envelope=envelope,
                origin=origin,
                trade_id=trade_id,
                safety_exit=safety_exit,
                deadline_ns=deadline_ns,
            )
            if isinstance(request, SettingRequest):
                self.record(
                    "original_system_report",
                    requested=request.leverage,
                    status=result.status.value,
                    code=None if result.code is None else result.code.value,
                    row_state=result.row_state,
                    exchange_code=settings_writes._exchange_code(result),
                    native_outcome=None
                    if result.result is None
                    else result.result.outcome.outcome_class.value,
                    deadline_ns=deadline_ns,
                )
            return result

        monkeypatch.setattr(SettingsWriter, "prepare", prepare)
        monkeypatch.setattr(SettingsWriter, "_config", config)
        monkeypatch.setattr(paper_settings._SettingCheck, "check", check)
        monkeypatch.setattr(ExecEngine, "submit_system", submit)

    def note(self, error: BaseException) -> None:
        if not self.primary_entered:
            # Never render the joined native owner, requests, headers or bootstrap.
            text = json.dumps(self.rows, separators=(",", ":"), ensure_ascii=True)
            error.add_note("P14_ORIGINAL_SETTINGS_SETUP " + text[:8000])


@dataclass(slots=True)
class _NativeQueryBlock:
    protection: NativePaperProtection
    entered: asyncio.Event = field(default_factory=asyncio.Event)
    release: asyncio.Event = field(default_factory=asyncio.Event)
    revoked: asyncio.Event = field(default_factory=asyncio.Event)
    observed: list[tuple[asyncio.Task[object], int, int]] = field(default_factory=list)

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        owner = self.protection._owner
        original = paper_protection_source.ProtectionReads.algo_by_client_id

        async def query(
            reads: paper_protection_source.ProtectionReads,
            key: InstrumentKey,
            client_id: str,
            *,
            deadline_ns: int,
        ) -> VenueResult[VenueAlgo]:
            task = asyncio.current_task()
            if not self.observed and task in owner.pending:
                assert task is not None
                stage = paper_protection_source.protection_stage(owner.binding.records)
                self.observed.append((task, deadline_ns, stage.deadline_ns))
                self.entered.set()
                await _wait(self.release)
            return await original(reads, key, client_id, deadline_ns=deadline_ns)

        original_revoke = paper_protection_source.revoke

        def revoke(
            binding: paper_protection_source._ProtectionBinding, task: asyncio.Task[object]
        ) -> None:
            original_revoke(binding, task)
            if binding is owner.binding and self.observed and task is self.observed[0][0]:
                self.revoked.set()

        monkeypatch.setattr(paper_protection_source, "revoke", revoke)
        monkeypatch.setattr(paper_protection_source.ProtectionReads, "algo_by_client_id", query)

    async def probe(self, desk: ProtectionDesk, trade_id: str) -> None:
        await _wait(self.entered)
        retained, supplied_horizon, source_horizon = self.observed[0]
        pending_before = retained in self.protection._owner.pending
        done_before = retained.done()
        assert pending_before
        assert not done_before
        # Exercise the actual mutex, rather than merely inspect .locked().
        async with asyncio.timeout(_WAIT_SECONDS):
            async with desk._locks[trade_id]:
                pending_during = retained in self.protection._owner.pending
                done_during = retained.done()
                actual_trade_id = desk.cover(trade_id).trade.trade_id
                assert pending_during
                assert not done_during
                assert actual_trade_id == trade_id
        assert supplied_horizon <= source_horizon

    async def cancel_native_observer(self, outer_waiter: asyncio.Task[None]) -> None:
        retained = self.observed[0][0]
        # Cancel the actual receive_market observer, not the outer refresh waiter.
        (native_observer,) = (
            observer
            for retained_task, observer in self.protection._owner.pending.items()
            if retained_task is retained
        )
        is_outer_waiter = native_observer is outer_waiter
        assert not is_outer_waiter
        native_observer.cancel()
        await _wait(self.revoked)
        pending_after_revoke = retained in self.protection._owner.pending
        done_after_revoke = retained.done()
        assert pending_after_revoke
        assert not done_after_revoke


@pytest.mark.parametrize("cancel_observer", [False, True])
def test_actual_native_parent_query_leaves_metadata_lock_free_until_source_settles(  # noqa: PLR0915 -- One original native scenario and its bounded setup witness.
    initial_inputs: InitialInputs,
    crossing_peer: market_peer._CrossingPeer,
    monkeypatch: pytest.MonkeyPatch,
    cancel_observer: bool,
) -> None:
    witness = _SettingSetupWitness()
    witness.install(monkeypatch)

    async def scenario() -> None:
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            witness.primary_entered = True
            trade_id = await publication_cases._open_protected(actual, crossing_peer)
            case = actual.original.active.case
            protection = case.runtime.require_native_protection()
            owner, desk = protection._owner, protection._owner.desk
            block = _NativeQueryBlock(protection)
            block.install(monkeypatch)
            await publication_cases._cross_stop(actual, crossing_peer, monkeypatch, trade_id)
            closing = asyncio.create_task(publication_cases._close(actual, trade_id))
            try:
                await block.probe(desk, trade_id)
                complete_before, checkpoints_before = await publication_cases._rows(actual)
                counts_before = len(complete_before), len(checkpoints_before)
                assert counts_before == (0, 0)
                if cancel_observer:
                    await block.cancel_native_observer(closing)
            finally:
                block.release.set()
                if not closing.done() and not block.observed:
                    closing.cancel()
                if cancel_observer:
                    with pytest.raises(asyncio.CancelledError):
                        await closing
                else:
                    await closing
            pending_count = len(owner.pending)
            source_pending = paper_protection_source.has_pending(case.financial)
            operation_count = len(desk._native_operations)
            assert pending_count == 0
            assert not source_pending
            assert operation_count == 0
            if cancel_observer:
                complete_after, checkpoints_after = await publication_cases._rows(actual)
                counts_after = len(complete_after), len(checkpoints_after)
                assert counts_after == (0, 0)
                failure_count = len(owner.failures)
                assert failure_count > 0  # Preserve the actual revocation/query error.
            else:
                complete, checkpoints = await publication_cases._rows(actual)
                complete_count, checkpoint_count = len(complete), len(checkpoints)
                state = desk.cover(trade_id).trade.state
                assert complete_count == 1
                assert checkpoint_count > 0
                assert state is TradeState.CLOSED

    try:
        asyncio.run(scenario())
    except BaseException as error:
        witness.note(error)
        raise


@dataclass(slots=True)
class _SimQueryBlock:
    rig: E12Rig
    outcome: str = "success"
    entered: asyncio.Event = field(default_factory=asyncio.Event)
    release: asyncio.Event = field(default_factory=asyncio.Event)
    verifying: asyncio.Event = field(default_factory=asyncio.Event)
    delivery: asyncio.Task[None] | None = None
    position_readers: list[asyncio.Task[object] | None] = field(default_factory=list)

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        original_query = type(self.rig.venue).algo_by_client_id
        original_positions = type(self.rig.venue).positions

        async def query(
            venue: SimExchange,
            key: InstrumentKey,
            client_id: str,
            *,
            deadline_ns: int,
        ) -> VenueResult[VenueAlgo]:
            if asyncio.current_task() is self.delivery:
                self.entered.set()
                await _wait(self.release)
                result = await original_query(venue, key, client_id, deadline_ns=deadline_ns)
                if self.outcome == "error_owner":
                    raise OSError("original parent query observer failed")
                return result
            return await original_query(venue, key, client_id, deadline_ns=deadline_ns)

        async def positions(
            venue: SimExchange, key: InstrumentKey | None, *, deadline_ns: int
        ) -> VenueResult[tuple[VenuePosition, ...]]:
            self.position_readers.append(asyncio.current_task())
            return await original_positions(venue, key, deadline_ns=deadline_ns)

        monkeypatch.setattr(type(self.rig.venue), "algo_by_client_id", query)
        monkeypatch.setattr(type(self.rig.venue), "positions", positions)

    async def verify(self) -> ProtectionStatus:
        self.verifying.set()
        return await self.rig.desk.verify(TRADE_ID)

    async def finish_delivery(self) -> None:
        assert self.delivery is not None
        self.release.set()
        if self.outcome == "cancel_owner":
            with pytest.raises(asyncio.CancelledError):
                await self.delivery
        elif self.outcome == "error_owner":
            with pytest.raises(OSError, match="original parent query observer failed"):
                await self.delivery
        else:
            await self.delivery


@pytest.mark.parametrize("owner_outcome", ["success", "cancel_owner", "error_owner"])
def test_original_sim_child_query_defers_competing_verification_without_duplicate_send(
    monkeypatch: pytest.MonkeyPatch, owner_outcome: str
) -> None:
    rig = filled_rig()

    async def scenario() -> None:
        child, fills = await event_cases._stop_child(rig)
        block = _SimQueryBlock(rig, owner_outcome)
        block.install(monkeypatch)
        writes = tuple(rig.executed("submit_order")), tuple(rig.executed("submit_algo"))
        before = rig.desk.cover(TRADE_ID).trade
        block.delivery = asyncio.create_task(rig.desk.on_native_event(TRADE_ID, child, fills))
        competing: asyncio.Task[ProtectionStatus] | None = None
        try:
            await _wait(block.entered)
            competing = asyncio.create_task(block.verify())
            await _wait(block.verifying)
            assert not competing.done()
            assert rig.desk.cover(TRADE_ID).trade == before
            assert not block.position_readers
            assert (
                tuple(rig.executed("submit_order")),
                tuple(rig.executed("submit_algo")),
            ) == writes
            if owner_outcome == "cancel_owner":
                block.delivery.cancel()
        finally:
            await block.finish_delivery()
            if competing is not None:
                result = await competing
                assert not competing.cancelled()
                assert competing.cancelling() == 0
                assert isinstance(result, ProtectionStatus)
                assert competing in block.position_readers  # Fresh original position query.
        assert not rig.desk._native_operations
        if owner_outcome == "success":
            assert result is ProtectionStatus.FLAT
            assert rig.desk.cover(TRADE_ID).trade.state is TradeState.CLOSED
            assert (
                tuple(rig.executed("submit_order")),
                tuple(rig.executed("submit_algo")),
            ) == writes

    asyncio.run(scenario())


def test_cancelling_a_waiter_leaves_original_native_retirement_and_owner_intact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = filled_rig()

    async def scenario() -> None:
        child, fills = await event_cases._stop_child(rig)
        block = _SimQueryBlock(rig)
        block.install(monkeypatch)
        block.delivery = asyncio.create_task(rig.desk.on_native_event(TRADE_ID, child, fills))
        competing: asyncio.Task[ProtectionStatus] | None = None
        try:
            await _wait(block.entered)
            competing = asyncio.create_task(block.verify())
            await _wait(block.verifying)
            pending = rig.desk._native_operations[TRADE_ID]
            competing.cancel()
            with pytest.raises(asyncio.CancelledError):
                await competing
            assert competing.cancelling() > 0
            assert not pending.retired.done()
            assert not pending.retired.cancelled()
            assert not block.delivery.done()
        finally:
            await block.finish_delivery()
            if competing is not None and not competing.done():
                await competing
        assert not rig.desk._native_operations
        assert pending.retired.done()
        assert not pending.retired.cancelled()
        assert rig.desk.cover(TRADE_ID).trade.state is TradeState.CLOSED

    asyncio.run(scenario())


def test_original_sim_parent_result_cannot_apply_after_its_original_horizon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = filled_rig()

    async def scenario() -> None:
        child, fills = await event_cases._stop_child(rig)
        original = type(rig.venue).algo_by_client_id
        observed: list[int] = []
        before = rig.desk.cover(TRADE_ID).trade, rig.desk.cover(TRADE_ID).algo

        async def query(
            venue: SimExchange,
            key: InstrumentKey,
            client_id: str,
            *,
            deadline_ns: int,
        ) -> VenueResult[VenueAlgo]:
            result = await original(venue, key, client_id, deadline_ns=deadline_ns)
            observed.append(deadline_ns)
            rig.clock.advance_ns(deadline_ns - rig.clock.monotonic_ns())
            return result

        monkeypatch.setattr(type(rig.venue), "algo_by_client_id", query)
        with pytest.raises(ProtectionError, match="PROTECTION_NATIVE_OPERATION_EXPIRED"):
            await rig.desk.on_native_event(TRADE_ID, child, fills)
        assert len(observed) == 1
        assert (rig.desk.cover(TRADE_ID).trade, rig.desk.cover(TRADE_ID).algo) == before
        assert not rig.desk._native_operations

    asyncio.run(scenario())
