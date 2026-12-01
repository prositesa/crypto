"""New scripted AI entry into the original native PAPER management writer.

Provider responses, external health transport, loopback market frames and the
management predicate/ancillary facts are scripted DATA. The Core journal owner
and pre-write capture port are declared fixtures over the original Writer and
PositionManager. The output checker/quorum/journal, authority source, Service,
Risk, PRIMARY, fill, profile producer and protection run. This does not attest
provider access, native safe-box isolation or phase acceptance. No MANUAL trade
is relabelled, and no execution or Risk result is supplied here.
"""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack, ExitStack, asynccontextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.discussion_builders import full_quorum, ruling
from tests.unit.position import test_native_journal as journal_cases
from tests.unit.risk.support import STRATEGY_VERSION
from tests.unit.service import native_paper_market_peer as market_peer
from tests.unit.service import test_default_paper_execution as execution_cases
from tests.unit.service import test_paper_brain_authority as authority_cases
from trader.execution.engine import ExecStatus
from trader.execution.protection import ProtectionStatus, book_letter
from trader.execution.settings_writes import SettingsVerdict
from trader.execution.system import SystemStatus
from trader.positions.manager import (
    EventKind,
    ExecutionAvailability,
    ExecutionProgress,
    ManagedTrade,
    ManagementEvent,
    PositionManager,
)
from trader.positions.native_journal import NativeManagementJournal
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import EvaluationRequest, RecheckRequest
from trader.sys.service import paper_protection_records
from trader.sys.service.brain import _CoreContextIdentityReader
from trader.sys.service.paper_service import NativePaperService
from trader_domain.brain_catalog import Role
from trader_domain.brain_outputs import DecisionV1
from trader_domain.brain_records import AiCallRecord
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.exec_ids import ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.guard_wire import GateOrigin
from trader_domain.manage_entry import entry_exit_profile
from trader_domain.manage_params import KEY_TRAIL_MIN_INTERVAL_S, default_values
from trader_domain.manage_vocab import (
    EvidenceKind,
    ExitProfile,
    InvalidationReading,
    ManageAction,
    ManageFacts,
    ManageFilters,
    ManageReason,
    Truth,
)
from trader_domain.management_command import ManagementRequest
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_money import FundingModel
from trader_domain.risk_records import RiskCheckRecord, plain_object
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venue_models import (
    OrderRequest,
    OrderType,
    RespType,
    StpMode,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.config.settings import Settings
    from trader.risk.native_paper import NativePaperRiskRepository
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.brain_ensemble import RoleAnswer
    from trader_domain.clock import Clock
    from trader_domain.learn_adapt import ParamValue
    from trader_domain.risk_ports import GateAnswer

crossing_peer = market_peer.crossing_peer
__all__ = ["crossing_peer"]


@dataclass(frozen=True)
class _ScriptedAgent:
    """An original plan and parameter snapshot authored before any entry I/O."""

    decision: DecisionV1
    values: tuple[ParamValue, ...]

    @classmethod
    def original(cls) -> _ScriptedAgent:
        document = ruling().model_dump(mode="json")
        document["entry"] = {
            "order_kind": "LIMIT",
            "price": "82760.00",
            "price_low": "82750.00",
            "price_high": "82770.00",
            "time_in_force": "GTC",
            "ttl_min": 30,
        }
        document["stop"] = {"price": "81518.60", "working_type": "MARK_PRICE"}
        document["take_profits"] = [
            {"price": "84000.00", "fraction_pct": 60},
            {"price": "85000.00", "fraction_pct": 40},
        ]
        document["sizing"] = {"basis": "RISK_FRACTION", "value": "0.001"}
        document["invalidation"] = {
            "price": "81600.00",
            "condition": "the scripted post-fill DATA invalidation event is TRUE",
        }
        decision = DecisionV1.model_validate_json(canonical_bytes(document), strict=True)
        return cls(decision, default_values())

    def quorum(self, *args: Any, **kwargs: Any) -> list[RoleAnswer]:
        return [
            replace(row, answer=self.decision) if row.role is Role.FINAL else row
            for row in full_quorum(*args, **kwargs)
        ]

    def intent(
        self, authorities: BrainOrderAuthorities, decision_id: str, *, created_ns: int
    ) -> TradeIntent:
        authority = authorities.for_book(RiskBook.PAPER).registered_authorities()[decision_id]
        decision = self.decision
        return TradeIntent.model_validate_json(
            canonical_bytes(
                {
                    "book": "PAPER",
                    "origin": "AI",
                    "strategy_version_id": STRATEGY_VERSION,
                    "decision_id": decision_id,
                    "opportunity_id": None,
                    "venue": "USD_M",
                    "symbol": decision.symbol,
                    "reference_symbol": decision.symbol,
                    "action": decision.action.value,
                    "trade_ref": "NEW",
                    "target_ref": "NONE",
                    "trigger_ref": decision_id,
                    "leg": 0,
                    "order_kind": decision.entry.order_kind.value,
                    "entry_price": decision.entry.price,
                    "time_in_force": decision.entry.time_in_force.value,
                    "sizing": decision.sizing.model_dump(mode="json"),
                    "reduce_fraction": None,
                    "leverage_request": decision.leverage_request,
                    "margin_type_pref": None,
                    "protection": {
                        "stop": {
                            "trigger_price": decision.stop.price,
                            "working_type": decision.stop.working_type.value,
                        },
                        "take_profits": [
                            {
                                "trigger_price": target.price,
                                "fraction_of_position": str(Decimal(target.fraction_pct) / 100),
                            }
                            for target in decision.take_profits
                        ],
                        "trailing": None,
                    },
                    "invalidation_price": decision.invalidation.price,
                    "timeframe": decision.horizon.timeframe.value,
                    "raw_confidence": str(Decimal(decision.confidence_pct) / 100),
                    "risk_reward": decision.stated_risk_reward,
                    "expected_value_r": decision.stated_ev_r,
                    "evidence_refs": [decision.pack_hash],
                    "authority_ref": decision_id,
                    "authority_kind": authority.kind.value,
                    "authority_valid_until_utc_ns": authority.valid_until_utc_ns,
                    "authority_scope": {
                        "symbols": list(authority.symbols),
                        "clusters": [],
                        "families": [family.value for family in authority.families],
                        "excluded_symbols": list(authority.excluded_symbols),
                        "sides": [side.value for side in authority.sides],
                    },
                    "created_utc_ns": created_ns,
                }
            ),
            strict=True,
        )


class _ExchangeClock:
    """The genuine corrected repository clock; unavailable never means host UTC."""

    def __init__(self, repository: NativePaperRiskRepository) -> None:
        self.original = RepositoryClock(repository)

    def corrected_utc_ns(self) -> int:
        now = self.original.now_utc_ns()
        if now is None:
            raise RuntimeError("original exchange-corrected management clock unavailable")
        return now


class _BeforePhysicalWriteError(RuntimeError):
    """Deliberate fixture boundary: no physical send or synthetic progress occurred."""


class _CaptureExecution:
    """Fixture port observes the real manager's durable command and real Risk answer."""

    def __init__(self) -> None:
        self.calls: list[tuple[ManagementRequest, GateAnswer]] = []

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        self.calls.append((command, answer))
        raise _BeforePhysicalWriteError("fixture retained pending before physical write")

    async def status(self, _command: ManagementRequest) -> ExecutionProgress:
        raise AssertionError("this first-attempt witness performs no transport recovery")


@asynccontextmanager
async def _actual_core_journal(
    writer: WriterThread, clock: Clock
) -> AsyncIterator[tuple[NativeManagementJournal, journal_cases._CoreOwner]]:
    """Borrow the actual Core Writer; collect only this fixture's retained work."""
    owner = journal_cases._CoreOwner(writer, clock)
    try:
        yield NativeManagementJournal(owner), owner
    finally:
        owner.release.set()
        job = owner._job
        if job is not None:
            cancelled: asyncio.CancelledError | None = None
            try:
                while True:
                    try:
                        await asyncio.shield(job)
                        break
                    except asyncio.CancelledError as error:
                        if job.cancelled():
                            raise
                        cancelled = error
            finally:
                if job.done() and owner._job is job:
                    owner._job = owner._key = None
            if cancelled is not None:
                raise cancelled
        # The Service's Core lifetime owns writer.close(), never this borrower.


async def _cross_actual_entry(owner: NativePaperExecution, peer: market_peer._CrossingPeer) -> None:
    saved = owner._plans._owned().venue._saved
    assert saved is not None
    assert saved.transition.operation == "SUBMIT_ORDER"
    (engine,) = saved.transition.state.engines
    (order,) = engine.orders
    assert order.status.value == "NEW"
    assert order.request.price is not None
    before = owner._hub.view.book("BTCUSDT", 1)
    assert before is not None
    bid, ask = peer.arm(order.request.price, engine.profile.price_tick)
    assert bid < ask < order.request.price
    deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    while True:
        observed = owner._hub.view.book("BTCUSDT", 1)
        if (
            observed is not None
            and observed.last_update_id > before.last_update_id
            and observed.bids[0][0] == bid
            and observed.asks[0][0] == ask
        ):
            return
        assert owner._clock.monotonic_ns() < deadline, "original peer crossing was not delivered"
        await asyncio.sleep(0.01)


def test_original_ai_primary_reaches_ordinary_management_writer(  # noqa: PLR0915 -- One causal original entry/fill/profile/Risk/Source refusal, without manufactured downstream state.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    script = _ScriptedAgent.original()

    async def scenario() -> None:  # noqa: PLR0915 -- Preserve the single physical original entry/fill/profile/management lifetime.
        retained: list[tuple[_ScriptedAgent, BrainOrderAuthorities, str, WriterThread]] = []
        with ExitStack() as journals, monkeypatch.context() as patch:
            patch.setattr(authority_cases, "full_quorum", script.quorum)

            def service_with_original_authority(
                settings: Settings, store: ExecutionStoreRuntime, **kwargs: Any
            ) -> NativePaperService:
                authorities, decision_id = journals.enter_context(
                    authority_cases.published_authorities(tmp_path / "scripted-orders", store.clock)
                )
                assert decision_id is not None
                (final,) = (
                    item.record
                    for item in authorities._journal.replay()
                    if isinstance(item.record, AiCallRecord) and item.record.role is Role.FINAL
                )
                assert final.result.output_json is not None
                final_document = loads_strict(final.result.output_json.encode("ascii"))
                assert isinstance(final_document, dict)
                # The publisher adds the current pack/book/authority to the
                # original scripted V1 output. Retain that exact FINAL geometry;
                # this V1 DATA view is only the existing profile producer's input.
                view = dict(final_document)
                view.pop("book")
                view.pop("authority")
                view["schema_id"] = "brain.decision.v1"
                published_decision = DecisionV1.model_validate_json(
                    canonical_bytes(view), strict=True
                )
                assert published_decision.model_dump(exclude={"pack_hash"}) == (
                    script.decision.model_dump(exclude={"pack_hash"})
                )
                retained.append(
                    (
                        replace(script, decision=published_decision),
                        authorities,
                        decision_id,
                        store.core_writer,
                    )
                )
                return NativePaperService(
                    settings, store, authorities=authorities.for_book(RiskBook.PAPER), **kwargs
                )

            # Only supply the actual optional authority constructor port. The
            # original helper's Service, native bootstrap and MANUAL path stay unchanged.
            patch.setattr(execution_cases, "NativePaperService", service_with_original_authority)
            async with (
                execution_cases._owner_case(
                    tmp_path / "native", monkeypatch, declared=True, healthy_brain=True
                ) as (service, owner),
                AsyncExitStack() as journal_jobs,
            ):
                await service.start_execution()
                (published_script, authorities, decision_id, core_writer) = retained[0]
                entry = published_script.intent(
                    authorities, decision_id, created_ns=owner._clock.now_utc_ns()
                )
                assert entry.origin is IntentOrigin.AI
                deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                settings = await service.prepare_settings(entry, deadline_ns=deadline)
                assert settings.verdict is SettingsVerdict.READY, settings
                submitted = await service.submit_tool(entry, deadline_ns=deadline)
                assert submitted.report.status is ExecStatus.RECORDED, (
                    "ORIGINAL_AI_PRIMARY_API",
                    submitted.report,
                    submitted.verdict,
                )
                await _cross_actual_entry(owner, crossing_peer)
                async with owner._lock:
                    await owner._observe_market(
                        owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                    )
                protection = owner._runtime.require_native_protection()
                (cover,) = protection._owner.desk._covers.values()
                assert cover.status is ProtectionStatus.VERIFIED
                assert cover.trade.open_quantity > 0
                assert cover.algo is not None
                assert cover.trade.first_fill_mono_ns is not None
                assert cover.fills
                quantity = sum((fill.quantity for fill in cover.fills), Decimal(0))
                price = (
                    sum((fill.price * fill.quantity for fill in cover.fills), Decimal(0)) / quantity
                )
                profile = entry_exit_profile(
                    published_script.decision,
                    fill_price=price,
                    fill_quantity=quantity,
                    fill_side=PositionDirection.LONG,
                    values=published_script.values,
                )
                assert isinstance(profile, ExitProfile), profile
                spec = cover.binding.spec
                filters = ManageFilters(
                    tick=spec.tick,
                    step=spec.market_step,
                    min_qty=spec.market_min_qty,
                    min_notional=spec.min_notional if spec.min_notional is not None else Decimal(0),
                    contract_size=spec.contract_size,
                )
                trade = ManagedTrade(
                    trade_ref=cover.trade.trade_id,
                    entry=entry,
                    profile=profile,
                    funding_model=FundingModel.DISCRETE,
                    filters=filters,
                    fill_ns=min(fill.event_time_ms for fill in cover.fills) * 1_000_000,
                    entry_client_id=cover.trade.entry_client_id,
                )
                identity = _CoreContextIdentityReader().measure()
                issued_utc = owner._clock.now_utc_ns()
                issued_mono = owner._clock.monotonic_ns()
                duration = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                horizon = ManagementOperationHorizonV1(
                    original_request_ref="p11-scripted-management-close",
                    issued_utc_ns=issued_utc,
                    deadline_utc_ns=issued_utc + duration,
                    issued_mono_ns=issued_mono,
                    deadline_mono_ns=issued_mono + duration,
                    boot_id=identity.boot_id,
                    time_namespace=identity.time_namespace,
                )
                # Reuse the declared retained fixture owner over this Service's
                # SAME actual Core Writer. It appends the existing action with
                # revision CAS/FULL; no state row is authored by the witness.
                journal, journal_owner = await journal_jobs.enter_async_context(
                    _actual_core_journal(core_writer, owner._clock)
                )
                capture = _CaptureExecution()
                exchange_clock = _ExchangeClock(owner._repository)
                interval = next(
                    value.value
                    for value in published_script.values
                    if value.name == KEY_TRAIL_MIN_INTERVAL_S
                )
                manager = PositionManager(
                    clock=exchange_clock,
                    risk=owner.risk,
                    execution=capture,
                    journal=journal,
                    stop_interval_ns=int(interval * 1_000_000_000),
                )
                opened = await manager.open(
                    trade, journal_deadline_ns=owner._clock.monotonic_ns() + duration
                )
                observed = owner._hub.view.symbol(entry.symbol)
                assert observed is not None
                assert observed.mark is not None
                facts = ManageFacts(
                    now_ns=exchange_clock.corrected_utc_ns(),
                    mark=observed.mark.mark,
                    atr=Decimal(100),
                    spread=Decimal("0.0001"),
                    cost_rt=Decimal("0.0012"),
                    bar_closed=False,
                    invalidation=(
                        InvalidationReading(truth=Truth.TRUE, evidence=EvidenceKind.DATA),
                    ),
                    funding=None,
                    session_close_ns=None,
                    session_close_weekend=False,
                    btc_shock_down=False,
                    cluster_longs=1,
                    cluster_cap_drift=False,
                    liquidation=None,
                    entry_working=False,
                )
                # Only the original invalidation predicate/quiet ancillary
                # facts are scripted DATA. PositionManager makes the command.
                event = ManagementEvent(
                    trade_ref=trade.trade_ref,
                    sequence=0,
                    event_ref="p11-scripted-invalidation",
                    kind=EventKind.POSITION_UPDATED,
                    expected_state_ver=opened.state.state_ver,
                    facts=facts,
                    availability=ExecutionAvailability.ACTIVE,
                )
                with pytest.raises(_BeforePhysicalWriteError):
                    await manager.handle(
                        event,
                        journal_deadline_ns=owner._clock.monotonic_ns() + duration,
                        operation_horizon=horizon,
                    )
                (captured_command, answer) = capture.calls[0]
                persisted = await manager.snapshot_async(
                    trade.trade_ref, journal_deadline_ns=owner._clock.monotonic_ns() + duration
                )
                (pending,) = persisted.pending
                command = pending.command
                assert type(command) is ManagementRequest
                assert command == captured_command
                assert command.operation_horizon == horizon
                assert command.parent_decision_id == decision_id
                assert command.step.action is ManageAction.CLOSE
                assert command.step.reason is ManageReason.PLAN_INVALIDATED
                assert command.created_ns >= facts.now_ns
                assert not manager._attempts
                assert journal_owner._job is None
                receipt = owner._repository.lookup(EvaluationRequest(command.intent))
                assert receipt is not None, "actual management Risk FULL receipt is required"
                while True:
                    following = owner._repository.lookup(
                        RecheckRequest(command.intent, receipt.records[-1].record_hash)
                    )
                    if following is None:
                        break
                    receipt = following
                assert receipt.answer == answer
                check = receipt.records[-1]
                assert isinstance(check, RiskCheckRecord)
                check.verify()
                assert receipt.request_content == canonical_bytes(plain_object(command.intent))
                assert canonical_bytes(check.intent) == receipt.request_content
                assert canonical_bytes(check.verdict) == canonical_bytes(answer.verdict.to_record())
                assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict
                assert answer.verdict.intent_id == command.intent.intent_id
                assert command.step.quantity is not None
                key = DispatchKey(command.intent.intent_id, DispatchPurpose.MANAGEMENT_CLOSE, 0, 0)
                request = OrderRequest(
                    scope=cover.trade.scope,
                    key=cover.trade.key,
                    dispatch_key=key,
                    envelope=cover.binding.envelope,
                    client_id=client_id(
                        key, ClientIdRole.CLS, book_letter(cover.trade.scope.book), spec.venue, 0
                    ),
                    side=Side.SELL,
                    stp=StpMode.EXPIRE_MAKER,
                    resp_type=RespType.ACK,
                    order_type=OrderType.MARKET,
                    quantity=command.step.quantity,
                    price=None,
                    tif=None,
                    good_till_date_ms=None,
                    reduce_only=True,
                )
                before = paper_protection_records.cover_bytes(cover)
                try:
                    report = await protection._owner.writer.submit_system(
                        request,
                        family=cover.trade.family,
                        envelope=request.envelope,
                        origin=GateOrigin.SYSTEM,
                        trade_id=trade.trade_ref,
                        safety_exit=False,
                        deadline_ns=horizon.deadline_mono_ns,
                    )
                except Exception as error:
                    assert paper_protection_records.cover_bytes(cover) == before
                    assert key not in dict(owner._repository.machine_snapshot().dispatches)
                    error.add_note(
                        "P11_NORMAL_MANAGEMENT_ORIGINAL_AI_ENTRY_FILLED_PROFILE_CORE_PENDING_FULL_"
                        "PAPER_RISK_RECEIPT_APPROVED; "
                        "ordinary MANAGEMENT_CLOSE/CLS safety_exit=False; actual cover preserved"
                    )
                    raise
                assert report.key == key
                assert report.status is SystemStatus.RECORDED, report
                record = protection._owner.records.record(key)
                assert record is not None
                assert record.origin is GateOrigin.SYSTEM
                assert record.key.purpose is DispatchPurpose.MANAGEMENT_CLOSE
                assert record.safety_exit is False
                assert protection._owner.records.dispatch_state(key) == "OUTCOME"

    asyncio.run(scenario())
