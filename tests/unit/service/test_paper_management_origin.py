"""New scripted AI entry into the original native PAPER management writer.

Only provider responses, external health transport and the loopback exchange's
market frames are scripted DATA. The original output checker/quorum/journal,
authority source, Service, Risk, PRIMARY, fill, protection and Writer run. This
does not attest provider access, native safe-box isolation or phase acceptance.
No MANUAL trade is relabelled, and no execution or Risk result is supplied here.
"""

from __future__ import annotations

import asyncio
from contextlib import ExitStack
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.discussion_builders import full_quorum, ruling
from tests.unit.risk.support import STRATEGY_VERSION
from tests.unit.service import native_paper_market_peer as market_peer
from tests.unit.service import test_default_paper_execution as execution_cases
from tests.unit.service import test_paper_brain_authority as authority_cases
from trader.execution.engine import ExecStatus
from trader.execution.protection import ProtectionStatus, book_letter
from trader.execution.settings_writes import SettingsVerdict
from trader.execution.system import SystemStatus
from trader.positions.manager import ManagedTrade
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
from trader_domain.manage_eval import management_intent, start_state
from trader_domain.manage_params import default_values
from trader_domain.manage_vocab import (
    ExitCategory,
    ExitProfile,
    ExitStyle,
    ManageAction,
    ManageFilters,
    ManageReason,
    ManageStep,
)
from trader_domain.management_command import ManagementRequest
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_money import FundingModel
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venue_models import (
    OrderRequest,
    OrderType,
    RespType,
    StpMode,
)

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from trader.config.settings import Settings
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.brain_ensemble import RoleAnswer
    from trader_domain.learn_adapt import ParamValue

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
            "condition": "a closed 1h candle below 81600.00",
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
        retained: list[tuple[_ScriptedAgent, BrainOrderAuthorities, str]] = []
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
                    (replace(script, decision=published_decision), authorities, decision_id)
                )
                return NativePaperService(
                    settings, store, authorities=authorities.for_book(RiskBook.PAPER), **kwargs
                )

            # Only supply the actual optional authority constructor port. The
            # original helper's Service, native bootstrap and MANUAL path stay unchanged.
            patch.setattr(execution_cases, "NativePaperService", service_with_original_authority)
            async with execution_cases._owner_case(
                tmp_path / "native", monkeypatch, declared=True, healthy_brain=True
            ) as (service, owner):
                await service.start_execution()
                (published_script, authorities, decision_id) = retained[0]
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
                state = start_state(profile, fill_ns=trade.fill_ns)
                step = ManageStep(
                    action=ManageAction.CLOSE,
                    reason=ManageReason.PLAN_INVALIDATED,
                    category=ExitCategory.THESIS_INVALIDATED,
                    style=ExitStyle.REDUCE_ONLY_MARKET,
                    stop=None,
                    quantity=cover.trade.open_quantity,
                    activate_price=None,
                    callback_rate=None,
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
                intent = management_intent(
                    trade.entry,
                    trade_ref=trade.trade_ref,
                    entry_client_id=trade.entry_client_id,
                    state=state,
                    step=step,
                    trigger_ref="p11-scripted-invalidation",
                    now_ns=issued_utc,
                )
                command = ManagementRequest(
                    intent=intent,
                    state_ver=state.state_ver,
                    step=step,
                    event_ref=intent.trigger_ref,
                    created_ns=issued_utc,
                    parent_decision_id=decision_id,
                    decision_step=0,
                    operation_horizon=horizon,
                )
                answer = await owner.risk.evaluate(command.intent)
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
                        "P11_NORMAL_MANAGEMENT_ORIGINAL_AI_ENTRY_FILLED_PROFILE_RISK_APPROVED; "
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
