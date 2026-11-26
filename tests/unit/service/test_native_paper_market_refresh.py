"""Actual MARKET FULL, primary reception, protection and retained cleanup."""

from __future__ import annotations

import asyncio
import faulthandler
import json
import sys
import threading
from contextlib import asynccontextmanager, contextmanager, suppress
from decimal import Decimal
from fractions import Fraction
from functools import partial
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.input_support import make_reservation
from tests.unit.risk.support import make_intent
from tests.unit.risk.test_entry_predecessor import assert_committed_recheck_predecessor
from tests.unit.service import native_paper_market_peer as market_peer
from tests.unit.service import test_native_paper_economic_currentness as currentness
from tests.unit.service import test_native_paper_initial_state as initial_cases
from tests.unit.service import test_native_paper_operating_recovery as recovery_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_primary_effect_receiver as diagnostics
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_fresh_bootstrap import BTC
from tests.unit.service.test_native_paper_initial_state import physical_census
from tests.unit.service.test_paper_runtime import _started
from trader.admin.ctl.clock_service import BinanceNativeClockParts
from trader.execution.engine import ExecStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.risk.engine import retry_observation
from trader.risk.memory_store import EvaluationRequest, RecheckRequest, bound_decision_context
from trader.store.repos.paper import PaperRepository
from trader.sys.service import paper_financial_source as defining_source
from trader.sys.service.paper_clock import NativePaperClockBundle
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialUnavailableError,
    load_native_flat_financial_source,
)
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import EffectKind, OrderState
from trader_domain.market_quality import GlobalVerdict
from trader_domain.paper_financial import encode_financial, native_paper_projection
from trader_domain.paper_ports import encode_transition
from trader_domain.risk_book import RiskScope
from trader_domain.risk_ceilings import native_paper_guard_facts
from trader_domain.risk_inputs import GlobalQuality, NativePaperSourceV2, SymbolQuality
from trader_domain.risk_intent import IntentOrigin, RiskBook
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationSpec,
    apply_fill,
    empty_ledger,
    expire,
    mark_dispatched,
    reserve,
    revoke,
)
from trader_domain.risk_state import StateStatus
from trader_domain.venues import VenueId, venue_of

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterator
    from pathlib import Path
    from types import CodeType

    from tests.unit.service.test_native_paper_initial_state import InitialCase, InitialInputs
    from trader.risk.engine import PreviewPacket
    from trader.risk.memory_store import AdmissionStamp, BookSnapshot
    from trader.risk.native_paper import NativePaperMachineSnapshot
    from trader.store.repos.paper import _NativeFlatHistory
    from trader_domain.market_quality import InputVerdict, SymbolVerdict
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_reservations import ReservationLedger

initial_inputs = system_cases.initial_inputs
crossing_peer = market_peer.crossing_peer
__all__ = ["initial_inputs"]

_CALL_ONLY_COST_PROBE = False


def _initial_quality_facts(quality: GlobalQuality | SymbolQuality, now: int) -> dict[str, object]:
    return {
        "state": quality.state.value,
        "ntc_codes": tuple(code.value for code in quality.ntc_codes[:8]),
        "codes_truncated": len(quality.ntc_codes) > 8,
        "as_of_utc_ns": quality.as_of_utc_ns,
        "age_at_collected_now_ns": now - quality.as_of_utc_ns,
    }


def _initial_packet_facts(packet: PreviewPacket) -> dict[str, object]:
    inputs, policy = packet.inputs, packet.policy
    now = inputs.now_utc_ns
    return {
        "now_utc_ns": now,
        "stage_a_now_utc_ns": None if packet.stage_a is None else packet.stage_a.now_utc_ns,
        "method_verdict_max_age_ns": (
            None if policy is None else policy.method.verdict_max_age_ms * 1_000_000
        ),
        "policy_verdict_max_age_ns": None if policy is None else policy.verdict_max_age_ns,
        "global_quality": _initial_quality_facts(inputs.global_quality, now),
        "markets": [
            {
                "instrument": str(market.key),
                "quality": _initial_quality_facts(market.quality, now),
                "gate_open": market.quality.gate_open,
                "book_judged": market.quality.book_judged,
                "excluded": market.quality.excluded,
                "provisional": market.quality.provisional,
                "mark_as_of_utc_ns": None if market.mark is None else market.mark.as_of_utc_ns,
                "mark_age_ns": None if market.mark is None else now - market.mark.as_of_utc_ns,
                "top_as_of_utc_ns": (
                    None if market.liquidity.top is None else market.liquidity.top.as_of_utc_ns
                ),
                "top_age_ns": (
                    None
                    if market.liquidity.top is None
                    else now - market.liquidity.top.as_of_utc_ns
                ),
                "last_price_as_of_utc_ns": market.last_price_as_of_utc_ns,
                "last_price_age_ns": (
                    None
                    if market.last_price_as_of_utc_ns is None
                    else now - market.last_price_as_of_utc_ns
                ),
            }
            for market in inputs.markets[:4]
        ],
        "markets_truncated": len(inputs.markets) > 4,
    }


def _initial_input_verdict_facts(verdict: InputVerdict) -> dict[str, object]:
    return {
        "kind": verdict.kind.value,
        "state": verdict.state.value,
        "status": verdict.status.value,
        "reasons": tuple(reason.value for reason in verdict.reasons[:16]),
        "reasons_truncated": len(verdict.reasons) > 16,
        "since_mono_ns": verdict.since_mono_ns,
        "evidence": verdict.evidence[:16],
        "evidence_truncated": len(verdict.evidence) > 16,
        "enter_hold_ms": verdict.enter_hold_ms,
    }


def _initial_verdict_facts(verdict: GlobalVerdict | SymbolVerdict) -> dict[str, object]:
    facts: dict[str, object] = {
        "state": verdict.state.value,
        "reasons": tuple(reason.value for reason in verdict.reasons[:16]),
        "reasons_truncated": len(verdict.reasons) > 16,
        "ntc_codes": tuple(code.value for code in verdict.ntc_codes[:8]),
        "codes_truncated": len(verdict.ntc_codes) > 8,
        "inputs": tuple(_initial_input_verdict_facts(row) for row in verdict.inputs[:16]),
        "inputs_truncated": len(verdict.inputs) > 16,
        "as_of_mono_ns": verdict.as_of_mono_ns,
    }
    if isinstance(verdict, GlobalVerdict):
        facts.update(
            kind="GLOBAL",
            connections=tuple(
                {
                    "connection_id": row.connection_id,
                    "verdict": _initial_input_verdict_facts(row.verdict),
                }
                for row in verdict.connections[:16]
            ),
            connections_truncated=len(verdict.connections) > 16,
            clock_state=None if verdict.clock_state is None else verdict.clock_state.value,
            rest_state=verdict.rest_state.value,
            symbol_floor=verdict.symbol_floor.value,
            floor_reasons=tuple(reason.value for reason in verdict.floor_reasons[:16]),
            floor_reasons_truncated=len(verdict.floor_reasons) > 16,
        )
    else:
        facts.update(
            kind="SYMBOL",
            symbol=verdict.symbol[:48],
            symbol_truncated=len(verdict.symbol) > 48,
            family=verdict.family.value,
            session_group=verdict.session_group.value,
            own_state=verdict.own_state.value,
            status=verdict.status.value,
            excluded=verdict.excluded,
            provisional=verdict.provisional,
            gate_open=verdict.gate_open,
            book_judged=verdict.book_judged,
        )
    return facts


def _initial_quality_projection(quality: GlobalQuality | SymbolQuality) -> dict[str, object]:
    facts: dict[str, object] = {
        "state": quality.state.value,
        "ntc_codes": tuple(code.value for code in quality.ntc_codes),
        "as_of_utc_ns": quality.as_of_utc_ns,
    }
    if isinstance(quality, SymbolQuality):
        facts.update(
            symbol=quality.symbol,
            venue=quality.venue.value,
            excluded=quality.excluded,
            provisional=quality.provisional,
            gate_open=quality.gate_open,
            book_judged=quality.book_judged,
        )
    return facts


def _initial_quality_associations(
    quality: GlobalQuality | SymbolQuality, packets: list[PreviewPacket]
) -> list[dict[str, object]]:
    matches: list[dict[str, object]] = []
    for packet_index, packet in enumerate(packets):
        candidates: list[tuple[str, GlobalQuality | SymbolQuality]] = [
            ("GLOBAL", packet.inputs.global_quality)
        ]
        candidates.extend((str(market.key), market.quality) for market in packet.inputs.markets[:4])
        for location, candidate in candidates:
            if candidate is quality:
                match = "IDENTITY"
            elif type(candidate) is type(quality) and _initial_quality_projection(
                candidate
            ) == _initial_quality_projection(quality):
                match = "COMPLETE_PROJECTION_AND_AS_OF_ONLY_NOT_IDENTITY"
            else:
                continue
            matches.append({"packet_index": packet_index, "location": location, "match": match})
    return matches


def _initial_quality_call_facts(
    quality_calls: list[
        tuple[
            GlobalVerdict | SymbolVerdict, GlobalQuality | SymbolQuality, int, ContractVenue | None
        ]
    ],
    packets: list[PreviewPacket],
) -> list[dict[str, object]]:
    return [
        {
            "capture_index": index,
            "as_of_utc_ns_argument": as_of,
            "venue_argument": None if venue is None else venue.value,
            "input": _initial_verdict_facts(verdict),
            "result": _initial_quality_projection(result),
            "returned_packet_associations": _initial_quality_associations(result, packets),
        }
        for index, (verdict, result, as_of, venue) in enumerate(quality_calls)
    ]


@contextmanager
def _initial_intake_returned_facts(  # noqa: C901, PLR0915 - one restored diagnostic context
    actual: system_cases._ActualSettingChain, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[[], str]]:
    """Observe this instance's unchanged collect returns; no new read or clock."""
    collector = actual.original.risk._source
    original_collect = collector.collect
    packets: list[PreviewPacket] = []
    original_global_of = cast("Callable[..., GlobalQuality]", GlobalQuality.__dict__["of"].__func__)
    original_symbol_of = cast("Callable[..., SymbolQuality]", SymbolQuality.__dict__["of"].__func__)
    quality_calls: list[
        tuple[
            GlobalVerdict | SymbolVerdict, GlobalQuality | SymbolQuality, int, ContractVenue | None
        ]
    ] = []
    dropped_quality_calls = 0
    dropped = 0
    faults: list[str] = []

    async def collect(intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        nonlocal dropped
        packet = await original_collect(intent, expected)
        try:
            if len(packets) < 8:
                packets.append(packet)
            else:
                dropped += 1
        except (AttributeError, RuntimeError, TypeError, ValueError) as error:
            if len(faults) < 4:
                faults.append(type(error).__qualname__)
        return packet

    def capture_quality(
        verdict: GlobalVerdict | SymbolVerdict,
        result: GlobalQuality | SymbolQuality,
        as_of_utc_ns: int,
        venue: ContractVenue | None,
    ) -> None:
        nonlocal dropped_quality_calls
        try:
            if len(quality_calls) < 16:
                quality_calls.append((verdict, result, as_of_utc_ns, venue))
            else:
                dropped_quality_calls += 1
        except (AttributeError, RuntimeError, TypeError, ValueError) as error:
            faults.append("QUALITY_CAPTURE:" + type(error).__qualname__)
            del faults[4:]

    def global_of(
        cls: type[GlobalQuality], verdict: GlobalVerdict, *, as_of_utc_ns: int
    ) -> GlobalQuality:
        result = original_global_of(cls, verdict, as_of_utc_ns=as_of_utc_ns)
        capture_quality(verdict, result, as_of_utc_ns, None)
        return result

    def symbol_of(
        cls: type[SymbolQuality],
        verdict: SymbolVerdict,
        *,
        venue: ContractVenue,
        as_of_utc_ns: int,
    ) -> SymbolQuality:
        result = original_symbol_of(cls, verdict, venue=venue, as_of_utc_ns=as_of_utc_ns)
        capture_quality(verdict, result, as_of_utc_ns, venue)
        return result

    def report() -> str:
        try:
            return "INITIAL-INTAKE-RETURNED-FACTS " + json.dumps(
                {
                    "scope": "DIAGNOSTIC_ONLY_NOT_ACCEPTANCE_OR_PERFORMANCE",
                    "association": "RETURN_ORDER_ONLY_NOT_PROVEN_FINAL_JUDGED_PACKET",
                    "packet_cap": 8,
                    "market_cap": 4,
                    "ntc_code_cap": 8,
                    "packets": [_initial_packet_facts(packet) for packet in packets],
                    "dropped_packets": dropped,
                    "quality_call_cap": 16,
                    "quality_input_cap": 16,
                    "quality_connection_cap": 16,
                    "quality_reason_and_evidence_cap": 16,
                    "quality_calls": _initial_quality_call_facts(quality_calls, packets),
                    "dropped_quality_calls": dropped_quality_calls,
                    "symbol_coverage": "UNKNOWN_RETAINED_BOUND_ALIAS_MAY_BYPASS_CLASSMETHOD_PATCH",
                    "capture_faults": faults.copy(),
                    "completeness": (
                        "PARTIAL; only observed original calls, returned packets and bounded fields"
                    ),
                    "caveats": (
                        "Existing packet UTC moments only; report age is not quote freshness. "
                        "No new clock/query/freshness decision/re-evaluation/retry. "
                        "Probe overhead NOT_ISOLATED; no packets or any fault/cap is incomplete. "
                        "Identity associations are exact; full projection/as-of matches "
                        "are not identity. "
                        "Unassociated or absent quality calls and retained-alias symbol "
                        "inputs are UNKNOWN."
                    ),
                },
                sort_keys=True,
            )
        except (AttributeError, RuntimeError, TypeError, ValueError) as error:
            return "INITIAL-INTAKE-RETURNED-FACTS UNKNOWN_FORMAT_FAULT " + type(error).__qualname__

    with monkeypatch.context() as patch:
        try:
            patch.setattr(collector, "collect", collect)
        except (AttributeError, RuntimeError, TypeError, ValueError) as error:
            faults.append("UNKNOWN_REGISTRATION_FAULT:" + type(error).__qualname__)
        try:
            patch.setattr(GlobalQuality, "of", classmethod(global_of))
            patch.setattr(SymbolQuality, "of", classmethod(symbol_of))
        except (AttributeError, RuntimeError, TypeError, ValueError) as error:
            faults.append("UNKNOWN_QUALITY_REGISTRATION_FAULT:" + type(error).__qualname__)
            del faults[4:]
        try:
            yield report
        finally:
            packets.clear()
            quality_calls.clear()


@asynccontextmanager
async def _actual_primary(
    inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    *,
    observe_cost: bool = True,
    observe_pages: bool = False,
) -> AsyncIterator[system_cases._ActualSettingChain]:
    async with (
        read_cases._active_case(inputs, monkeypatch) as active,
        system_cases._actual_setting_chain(
            active, inputs, observe_cost=observe_cost, observe_pages=observe_pages
        ) as actual,
        system_cases._live_setting_peer(actual),
    ):
        original, case = actual.original, active.case
        assert original.intent.origin is IntentOrigin.MANUAL
        deadline = case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        # NativePaperExecution observes through the real Source before first intake.
        await actor_cases._observe_market_as_production(original, deadline)
        async with diagnostics._live_actual_manual_canaries(actual, deadline):
            with _initial_intake_returned_facts(actual, monkeypatch) as intake_facts:
                intake = await original.intake.evaluate(
                    original.intent,
                    actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
                )
                assert intake.answer is not None, ("BEFORE_MARKET_P4", intake.refusal)
                assert intake.answer.approval is not None, intake_facts()
        intake.answer.approval.verify()
        setting = await actual.coordinator.prepare(original.intent, deadline_ns=deadline)
        assert setting.verdict is SettingsVerdict.READY
        # The separate submit action uses NativePaperExecution._submit's original
        # observation/retry boundary. evaluate replays this intent's prior answer;
        # the engine's real recheck owns any reservation replacement.
        deadline = _deadline(actual)
        latest: dict[str, object] = {}
        await actor_cases._observe_market_as_production(original, deadline, latest)
        with retry_observation(
            partial(actor_cases._observe_market_as_production, original, deadline, latest),
            before_tx1=partial(
                actor_cases._observe_market_unless_current_as_production,
                original,
                deadline,
                latest,
            ),
        ):
            replayed = await original.intake.evaluate(
                original.intent,
                actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
            )
            assert replayed.replayed
            await actor_cases._observe_market_as_production(original, deadline, latest)
            report = await actual.engine.submit(original.intent, deadline_ns=deadline)
        assert report.status is ExecStatus.RECORDED, (report.status, report.code)
        assert report.order_state is OrderState.ACKED
        saved = actual.original.plans._owned().venue._saved
        assert saved is not None
        assert saved.transition.operation == "SUBMIT_ORDER"
        assert saved.transition.fills == ()
        rows = tuple(row for engine in saved.transition.state.engines for row in engine.orders)
        assert rows
        assert all(row.status is OrderStatus.NEW for row in rows)
        assert all(row.ready_ns > saved.transition.utc_ns for row in rows)
        case.runtime.bind_native_protection(
            clock_bundle=case.clock, market=original.plans._owned().market
        )
        try:
            yield actual
        finally:
            # Actual Source tasks are a separate physical owner from Runtime._job.
            await case.financial.quiesce_economic()


def _deadline(actual: system_cases._ActualSettingChain) -> int:
    return (
        actual.original.active.case.paper.owner.clock.monotonic_ns()
        + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    )


@contextmanager
def _original_market_horizon(
    actual: system_cases._ActualSettingChain, requested: int
) -> Iterator[list[int]]:
    source = actual.original.active.case.financial
    origin, binding = defining_source._economic_bound(source)
    original = defining_source._market_current
    code = original.__code__
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    seen: list[int] = []

    def entered(actual_code: CodeType, offset: int) -> None:
        del offset
        if actual_code is code:
            assert binding.economic is not None
            rows = tuple(binding.economic.operations.values())
            assert len(rows) == 1
            operation = rows[0]
            assert type(operation) is defining_source._MarketOperation
            remaining = operation.deadline_ns - origin.clock.monotonic_ns()
            assert 0 < remaining <= origin.read_wait_ns
            assert operation.deadline_ns <= requested
            assert operation.pending.deadline_ns == operation.deadline_ns
            # A2-CLOCK-AT-READ-20261120: the clock is the funding cut taken once at the
            # venue's market read; before it neither exists, after it they are one pair.
            clock, cut = operation.phase.clock, operation.phase.funding
            assert (clock is None) is (cut is None)
            assert (
                clock is None
                or cut is None
                or ((clock.now_utc_ns(), clock.monotonic_ns()) == (cut.utc_ns, cut.mono_ns))
            )
            assert len(seen) < 128
            seen.append(operation.deadline_ns)

    sys.monitoring.use_tool_id(tool, "actual-market-once-original-read-ceiling")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, entered)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        yield seen
        assert len(set(seen)) == 1
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert defining_source._market_current is original


def test_actual_positive_rtt_market_full_fills_once_and_completes_primary_protection(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    async def scenario() -> None:
        async with _actual_primary(
            initial_inputs, monkeypatch, observe_cost=_CALL_ONLY_COST_PROBE, observe_pages=True
        ) as actual:
            active = actual.original.active
            case, venue = active.case, actual.original.plans._owned().venue
            before = venue._saved
            assert before is not None
            await market_peer._cross_for_next_market(actual, crossing_peer)
            machine = case.owner.machine_snapshot()
            epoch = case.owner._configuration
            debts = await actual.records.pending_primary_effects(deadline_ns=_deadline(actual))
            assert debts
            source = case.financial
            _origin, _binding = defining_source._economic_bound(source)
            requested = case.paper.owner.clock.monotonic_ns() + 2 * _origin.read_wait_ns
            with _original_market_horizon(actual, requested) as seen:
                saved = await source.refresh_market(case.runtime, deadline_ns=requested)
            assert seen
            assert venue._saved is not None
            assert venue._saved.revision >= saved.revision
            assert saved.transition.operation == "MARKET"
            assert saved.revision == before.revision + 1
            assert saved.transition.fills
            assert any(
                row.fill.commission is not None and row.fill.commission > 0
                for row in saved.transition.fills
            )
            assert all(row.fill.quantity > 0 for row in saved.transition.fills)
            assert saved.transition.utc_ns > before.transition.utc_ns
            assert all(
                row.status is OrderStatus.FILLED
                for engine in saved.transition.state.engines
                for row in engine.orders
            )
            assert case.owner._configuration is epoch
            current = case.owner.machine_snapshot()
            assert current.orders != machine.orders
            orders = tuple(actual.records.order(key) for key, _body in current.orders)
            assert orders
            assert all(order is not None and order.state is OrderState.FILLED for order in orders)
            remaining = await actual.records.pending_primary_effects(deadline_ns=_deadline(actual))
            assert all(
                effect.kind is not EffectKind.PROTECT_FILL
                for debt in remaining
                for effect in debt.effects
            )
            producer = case.runtime.require_native_protection()
            assert producer._owner.desk._covers
            assert not producer._owner.pending
            # Actual reception and protection finish before the MARKET window is acknowledged.
            assert saved.transition.events
            financial = (await case.paper.native_flat_history()).financial
            assert financial is not None
            assert financial.inputs.intents
            assert financial.fill_ids
            assert len(financial.fill_ids) == len(set(financial.fill_ids))
            assert case.owner.machine_snapshot().risk_digest != machine.risk_digest
            assert case.owner.machine_snapshot().publication_id != machine.publication_id
            await _assert_actual_market_repeat(actual, saved, financial)

    asyncio.run(scenario())


async def _assert_actual_market_repeat(
    actual: system_cases._ActualSettingChain, saved: PaperSaved, financial: PaperFinancialCut
) -> None:
    case, venue = actual.original.active.case, actual.original.plans._owned().venue
    source = case.financial
    before = venue._saved
    assert before is not None
    again = await source.refresh_market(case.runtime, deadline_ns=_deadline(actual))
    assert again.revision == before.revision + 1
    assert again.transition.fills == saved.transition.fills
    assert venue._saved is not None
    assert venue._saved.revision >= again.revision
    history = await case.paper.native_flat_history()
    assert history.latest == (venue._saved,)
    assert history.financial is not None
    assert history.financial.fill_ids == financial.fill_ids
    assert history.risk is not None
    assert history.risk.risk_publication_id == case.owner.machine_snapshot().publication_id
    assert encode_transition(history.latest[0].transition) == encode_transition(
        venue._saved.transition
    )
    assert not venue._lock.locked()
    _origin, binding = defining_source._economic_bound(source)
    assert binding.economic is not None
    assert not binding.economic.operations
    assert not binding.economic.issued
    assert not binding.economic.failures


@contextmanager
def _cancel_original_market_pre_effect() -> Iterator[None]:
    original = defining_source._market_current
    code = original.__code__
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    seen = False

    def started(actual: CodeType, offset: int) -> None:
        nonlocal seen
        del offset
        if actual is code and not seen:
            seen = True
            raise asyncio.CancelledError

    sys.monitoring.use_tool_id(tool, "actual-market-pre-effect-cancel")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        yield
        assert seen
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert defining_source._market_current is original
        assert original.__code__ is code


def test_actual_market_pre_effect_cancel_has_no_full_and_releases_only_after_barrier(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_primary(initial_inputs, monkeypatch) as actual:
            case, venue = actual.original.active.case, actual.original.plans._owned().venue
            saved = venue._saved
            events = await actor_cases._actual_paper_risk_events(actual.original.active)
            with _cancel_original_market_pre_effect(), pytest.raises(asyncio.CancelledError):
                await case.financial.refresh_market(case.runtime, deadline_ns=_deadline(actual))
            await case.financial.quiesce_economic()
            assert venue._saved is saved
            assert await actor_cases._actual_paper_risk_events(actual.original.active) == events
            assert not venue._lock.locked()
            healthy = await case.financial.refresh_market(
                case.runtime, deadline_ns=_deadline(actual)
            )
            assert healthy.transition.operation == "MARKET"

    asyncio.run(scenario())


def test_actual_market_observer_cancel_after_full_retains_install_lock_and_accounting(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_primary(initial_inputs, monkeypatch) as actual:
            case, venue = actual.original.active.case, actual.original.plans._owned().venue
            before = venue._saved
            with system_cases._pause_actual_setting_full() as (entered, release):
                pending = asyncio.create_task(
                    case.financial.refresh_market(case.runtime, deadline_ns=_deadline(actual))
                )
                try:
                    if not await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await pending
                        pytest.fail("actual original MARKET FULL was not reached")
                    assert venue._lock.locked()
                    pending.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await pending
                    assert venue._lock.locked()
                    _origin, binding = defining_source._economic_bound(case.financial)
                    assert binding.economic is not None
                    assert binding.economic.operations
                    issued = next(iter(binding.economic.operations.values()))
                    assert type(issued) is defining_source._MarketOperation
                    assert (
                        defining_source._market_issued(case.financial, case.paper, issued) is issued
                    )
                finally:
                    release.set()
                    if not pending.done():
                        pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)
            await case.financial.quiesce_economic()
            assert venue._saved is not before
            assert venue._saved is not None
            assert venue._saved.transition.operation == "MARKET"
            assert (await case.paper.native_flat_history()).latest == (venue._saved,)
            assert not venue._lock.locked()

    asyncio.run(scenario())


def test_actual_market_refresh_expired_horizon_refuses_before_effect_and_restores(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_primary(initial_inputs, monkeypatch) as actual:
            case, venue = actual.original.active.case, actual.original.plans._owned().venue
            before = venue._saved
            with pytest.raises(
                NativePaperFinancialUnavailableError, match="PAPER_MARKET_HORIZON_REQUIRED"
            ):
                await case.financial.refresh_market(case.runtime, deadline_ns=0)
            assert venue._saved is before
            assert not venue._lock.locked()
            healthy = await case.financial.refresh_market(
                case.runtime, deadline_ns=_deadline(actual)
            )
            assert healthy.transition.operation == "MARKET"

    asyncio.run(scenario())


@contextmanager
def _pause_original_market_read() -> Iterator[tuple[threading.Event, threading.Event]]:
    original = PaperRepository._capture_native_work
    code = original.__code__
    entered, release = threading.Event(), threading.Event()
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]

    def started(actual: CodeType, offset: int) -> None:
        del offset
        if actual is code and not entered.is_set():
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    sys.monitoring.use_tool_id(tool, "actual-market-initial-read-observer-loss")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        yield entered, release
    finally:
        release.set()
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert PaperRepository._capture_native_work is original


def test_actual_market_initial_read_observer_loss_retains_read_work_until_barrier(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_primary(initial_inputs, monkeypatch) as actual:
            case, venue = actual.original.active.case, actual.original.plans._owned().venue
            before = venue._saved
            with _pause_original_market_read() as (entered, release):
                observer = asyncio.create_task(
                    case.financial.refresh_market(case.runtime, deadline_ns=_deadline(actual))
                )
                try:
                    if not await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await observer
                        pytest.fail("actual original MARKET READ was not reached")
                    assert case.owner._works
                    observer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observer
                    _origin, binding = defining_source._economic_bound(case.financial)
                    assert binding.economic is not None
                    assert binding.economic.market_pending
                    assert not binding.economic.operations
                    assert case.owner._works
                    assert not case.owner._closed
                    assert venue._saved is before
                finally:
                    release.set()
                    if not observer.done():
                        observer.cancel()
                    await asyncio.gather(observer, return_exceptions=True)
            await case.financial.quiesce_economic()
            assert not case.owner._closed
            assert not case.owner._works
            assert venue._saved is before
            assert not venue._lock.locked()
            healthy = await case.financial.refresh_market(
                case.runtime, deadline_ns=_deadline(actual)
            )
            assert healthy.transition.operation == "MARKET"

    asyncio.run(scenario())


def diag_actual_positive_rtt_market_call_cost_diagnostic(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    """The original scenario with explicit inclusive call timing, never acceptance."""
    try:
        with monkeypatch.context() as mode:
            mode.setitem(globals(), "_CALL_ONLY_COST_PROBE", value=True)
            test_actual_positive_rtt_market_full_fills_once_and_completes_primary_protection(
                initial_inputs, monkeypatch, crossing_peer
            )
    finally:
        assert _CALL_ONLY_COST_PROBE is False


def diag_actual_positive_rtt_market_copy_contributor_diagnostic(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    """Same original scenario; bounded type/caller costs are diagnostic DATA only."""
    try:
        with monkeypatch.context() as mode:
            mode.setitem(globals(), "_CALL_ONLY_COST_PROBE", value=True)
            mode.setattr(actor_cases, "_COPY_CONTRIBUTOR_PROBE", True)
            test_actual_positive_rtt_market_full_fills_once_and_completes_primary_protection(
                initial_inputs, monkeypatch, crossing_peer
            )
    finally:
        assert _CALL_ONLY_COST_PROBE is False
        assert actor_cases._COPY_CONTRIBUTOR_PROBE is False


def diag_actual_positive_rtt_market_stack_location_diagnostic(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    """Bounded Python stack locations around the unchanged cost-OFF original case."""
    stop = threading.Event()
    output = tmp_path / "paper-stack-locations.txt"
    errors: list[str] = []
    snapshots: list[int] = []
    byte_bound, snapshot_bound = 131_072, 24

    def sample() -> None:
        try:
            # This thread alone owns the descriptor, including exceptional exit.
            with output.open("wb") as stream:
                for ordinal in range(1, snapshot_bound + 1):
                    if stop.wait(2.0):
                        break
                    stream.write(f"PAPER-STACK-SNAPSHOT {ordinal}\n".encode("ascii"))
                    stream.flush()
                    faulthandler.dump_traceback(file=stream, all_threads=True)
                    stream.flush()
                    snapshots.append(ordinal)
                    if stream.tell() > byte_bound:
                        break
        except Exception as error:  # noqa: BLE001 - observer cannot replace original failure
            errors.append(type(error).__name__)

    worker = threading.Thread(target=sample, name="paper-stack-observer", daemon=True)
    try:
        worker.start()
    except RuntimeError as error:
        errors.append(type(error).__name__)
    try:
        assert _CALL_ONLY_COST_PROBE is False
        assert actor_cases._COPY_CONTRIBUTOR_PROBE is False
        test_actual_positive_rtt_market_full_fills_once_and_completes_primary_protection(
            initial_inputs, monkeypatch, crossing_peer
        )
    finally:
        stop.set()
        if worker.ident is not None:
            worker.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        original_error = sys.exception()
        try:
            if worker.is_alive():
                sys.stdout.write("PAPER-STACK-UNKNOWN retirement_unconfirmed\n")
            elif errors:
                sys.stdout.write(f"PAPER-STACK-UNKNOWN observer_error {tuple(errors)!r}\n")
            else:
                with output.open("rb") as stream:
                    payload = stream.read(byte_bound + 1)
                overflow = len(payload) > byte_bound or len(snapshots) == snapshot_bound
                sys.stdout.write(
                    f"PAPER-STACK-BEGIN {len(snapshots)} overflow_UNKNOWN {overflow}\n"
                    + payload[:byte_bound].decode("utf-8", errors="replace")
                    + "\nPAPER-STACK-END\n"
                )
        except Exception as error:
            if original_error is None:
                raise
            with suppress(Exception):
                sys.stdout.write(f"PAPER-STACK-UNKNOWN output_error {type(error).__name__}\n")


@asynccontextmanager
async def _actual_never_primary_flat(
    inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[system_cases._ActualSettingChain]:
    async with (
        read_cases._active_case(inputs, monkeypatch) as active,
        system_cases._actual_setting_chain(active, inputs, observe_cost=False) as actual,
    ):
        try:
            await diagnostics._fresh_actual_manual_funding(actual, active.case)
            assert not active.case.owner.machine_snapshot().orders
            yield actual
        finally:
            await active.case.financial.quiesce_economic()


async def _assert_flat_market_pair(
    actual: system_cases._ActualSettingChain, saved: PaperSaved
) -> PaperFinancialCut:
    case = actual.original.active.case
    venue = actual.original.plans._owned().venue
    history = await case.paper.native_flat_history()
    assert history.latest == (saved,)
    assert venue._saved is saved
    assert saved.transition.operation == "MARKET"
    assert not saved.transition.fills
    assert history.financial is not None
    assert history.risk is not None
    projection = native_paper_projection(history.risk)
    assert encode_financial(projection.cut) == encode_financial(history.financial)
    assert history.financial.inputs.utc_ns == saved.transition.utc_ns
    assert projection.cut.account_graph.as_of_ns == saved.transition.utc_ns
    facts = native_paper_guard_facts(history.risk, None)
    assert facts.as_of_ns == saved.transition.utc_ns
    machine = case.owner.machine_snapshot()
    assert not machine.orders
    assert not machine.dispatches
    assert not machine.dispatch_states
    assert history.risk.risk_publication_id == machine.publication_id
    assert not projection.reservation_ledger.items
    assert not case.owner._works
    assert not venue._lock.locked()
    _origin, binding = defining_source._economic_bound(case.financial)
    assert binding.economic is not None
    assert not binding.economic.market_pending
    assert not binding.economic.operations
    assert not binding.economic.issued
    assert not binding.economic.failures
    return history.financial


def test_actual_never_primary_flat_market_full_keeps_legacy_refusal_and_pairs_guard_account(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_never_primary_flat(initial_inputs, monkeypatch) as actual:
            case = actual.original.active.case
            venue = actual.original.plans._owned().venue
            saved = venue._saved
            assert saved is not None
            census = await physical_census(case)
            machine = case.owner.machine_snapshot()
            with pytest.raises(
                NativePaperFinancialUnavailableError, match="PAPER_MARKET_EXISTING_PRIMARY_REQUIRED"
            ):
                await case.financial.refresh_market(case.runtime, deadline_ns=_deadline(actual))
            with pytest.raises(
                NativePaperFinancialUnavailableError,
                match=r"^PAPER_SETTINGS_MARKET_CONFIRMED_LEVERAGE_ONLY_REQUIRED$",
            ):
                await case.financial.observe_settings_market(
                    case.runtime, deadline_ns=_deadline(actual)
                )
            assert venue._saved is saved
            assert await physical_census(case) == census
            deadline = _deadline(actual)
            with _original_market_horizon(actual, deadline) as seen:
                observed = await case.financial.observe_flat_market(
                    case.runtime, deadline_ns=deadline
                )
            assert seen
            assert observed.revision == saved.revision + 1
            assert observed.transition.expected_revision == saved.revision
            installed = case.owner.machine_snapshot()
            assert installed.publication_id != machine.publication_id
            assert installed.orders == machine.orders
            assert installed.dispatches == machine.dispatches
            assert installed.dispatch_states == machine.dispatch_states
            await _assert_flat_market_pair(actual, observed)

    asyncio.run(scenario())


async def _assert_settings_market_pair(
    actual: system_cases._ActualSettingChain,
    saved: PaperSaved,
    previous: _NativeFlatHistory,
    machine: NativePaperMachineSnapshot,
    book: BookSnapshot,
) -> None:
    case = actual.original.active.case
    saved_before = previous.latest[0]
    cut = previous.financial
    assert saved_before is not None
    assert cut is not None
    assert saved is actual.original.plans._owned().venue._saved
    assert saved.transition.operation == "MARKET"
    assert saved.revision == saved_before.revision + 1
    assert saved.transition.state.contexts == saved_before.transition.state.contexts
    assert saved.transition.state.wire_counter == saved_before.transition.state.wire_counter + 1
    assert tuple(
        (row.profile.key, row.leverage, row.native_allocation)
        for row in saved.transition.state.engines
    ) == tuple(
        (row.profile.key, row.leverage, row.native_allocation)
        for row in saved_before.transition.state.engines
    )
    assert not saved.transition.orders
    assert not saved.transition.fills
    installed = case.owner.machine_snapshot()
    assert installed.publication_id != machine.publication_id
    assert installed.risk_digest == machine.risk_digest
    assert installed.dispatches == machine.dispatches
    assert installed.dispatch_states == machine.dispatch_states
    assert installed.orders == machine.orders
    after = case.owner.read(RiskBook.PAPER)
    assert after is not None
    assert after.stamp == book.stamp
    assert after.ledger == book.ledger
    current = await case.paper.native_flat_history()
    assert current.financial is not None
    assert current.risk is not None
    assert current.financial.inputs.intents == cut.inputs.intents
    assert current.financial.inputs.reservation_ledger == book.ledger
    assert current.financial.inputs.utc_ns == saved.transition.utc_ns
    projection = native_paper_projection(current.risk)
    assert projection.cut == current.financial
    assert projection.cut.account_graph.as_of_ns == saved.transition.utc_ns
    assert not any(row.positions or row.working_entries for row in projection.accounts)
    facts = native_paper_guard_facts(current.risk, None)
    assert facts.as_of_ns == saved.transition.utc_ns
    assert not case.owner._works
    assert not actual.original.plans._owned().venue._lock.locked()
    _origin, binding = defining_source._economic_bound(case.financial)
    assert binding.economic is not None
    assert not binding.economic.market_pending
    assert not binding.economic.operations
    assert not binding.economic.issued
    assert not binding.economic.failures


def test_actual_confirmed_leverage_market_keeps_original_provenance_and_undispatched_approval(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            system_cases._actual_setting_chain(
                active, initial_inputs, observe_cost=False
            ) as actual,
            system_cases._live_setting_peer(actual),
        ):
            original, case = actual.original, active.case
            deadline = _deadline(actual)
            await actor_cases._observe_market_as_production(original, deadline)
            admitted = await original.intake.evaluate(
                original.intent,
                actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
            )
            assert admitted.answer is not None, admitted.refusal
            approval = admitted.answer.approval
            assert approval is not None
            approval.verify()
            setting = await actual.coordinator.prepare(original.intent, deadline_ns=deadline)
            assert setting.verdict is SettingsVerdict.READY
            assert tuple(row.value for row in setting.writes) == ("LEVERAGE",)
            assert setting.leverage is not None
            key = DispatchKey(original.intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
            machine = case.owner.machine_snapshot()
            assert machine.dispatch_states == ((key, "OUTCOME"),)
            assert not machine.orders
            events = await actor_cases._actual_paper_risk_events(active)
            system_cases._assert_actual_setting_history(events, key, setting.leverage)
            before = case.owner.read(RiskBook.PAPER)
            assert before is not None
            venue = original.plans._owned().venue
            saved_before = venue._saved
            assert saved_before is not None
            history = await case.paper.native_flat_history()
            cut = history.financial
            assert cut is not None
            assert cut.inputs.intents
            contexts = saved_before.transition.state.contexts
            assert len(contexts) == 1
            assert contexts[0].dispatch_key == key
            assert contexts[0].origin == original.intent.origin.value
            assert contexts[0].reservation_id is None
            census = await physical_census(case)
            for legacy, reason in (
                (case.financial.observe_flat_market, "PAPER_FLAT_MARKET_NEVER_TRADED_REQUIRED"),
                (case.financial.refresh_market, "PAPER_MARKET_EXISTING_PRIMARY_REQUIRED"),
            ):
                with pytest.raises(NativePaperFinancialUnavailableError, match=rf"^{reason}$"):
                    await legacy(case.runtime, deadline_ns=deadline)
            assert venue._saved is saved_before
            assert await physical_census(case) == census
            with _original_market_horizon(actual, deadline) as seen:
                saved = await case.financial.observe_settings_market(
                    case.runtime, deadline_ns=deadline
                )
            assert seen
            await _assert_settings_market_pair(actual, saved, history, machine, before)
            assert original.intake.latest(original.intent) is admitted
            assert admitted.answer.approval is approval
            unchanged_settings = tuple(row for row in events if row[1].operation == "JOURNAL")
            assert (
                tuple(
                    row
                    for row in await actor_cases._actual_paper_risk_events(active)
                    if row[1].operation == "JOURNAL"
                )
                == unchanged_settings
            )

    asyncio.run(scenario())


def test_actual_committed_settings_recheck_native_predecessor_keeps_financial_guards(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            system_cases._actual_setting_chain(
                active, initial_inputs, observe_cost=False
            ) as actual,
            system_cases._live_setting_peer(actual),
        ):
            original, case = actual.original, active.case
            deadline = _deadline(actual)
            try:
                await actor_cases._observe_market_as_production(original, deadline)
                admitted = await original.intake.evaluate(
                    original.intent,
                    actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
                )
                assert admitted.answer is not None, admitted.refusal
                assert admitted.answer.approval is not None
                setting = await actual.coordinator.prepare(original.intent, deadline_ns=deadline)
                assert setting.verdict is SettingsVerdict.READY
                await actor_cases._observe_market_as_production(original, deadline)
                prior = case.owner.lookup(EvaluationRequest(original.intent))
                assert prior is not None
                answer = await original.risk.recheck(original.intent, admitted.answer)
                assert answer.approval is not None
                known = case.owner.lookup(
                    RecheckRequest(original.intent, prior.records[-1].record_hash)
                )
                assert known is not None
                assert known.answer == answer
                assert known.context is not None
                before = bound_decision_context(known.context).payload.decision.inputs.native_paper
                assert isinstance(before, NativePaperSourceV2)
                await actor_cases._observe_market_as_production(original, deadline)
                book = case.owner.read(RiskBook.PAPER)
                assert book is not None
                current = await case.owner.capture_source_async(book.stamp, deadline_ns=deadline)
                root = case.owner._capture_root()
                census = await physical_census(case)
                assert_committed_recheck_predecessor(
                    before.economic_source,
                    current.economic_source,
                    known,
                    book.ledger,
                    root.receipts,
                )
                assert case.owner.read(RiskBook.PAPER) == book
                assert await physical_census(case) == census
                assert not case.owner.machine_snapshot().orders
            finally:
                await case.financial.quiesce_economic()

    asyncio.run(scenario())


def _pure_recheck_ledgers(case: str) -> tuple[ReservationLedger, ReservationLedger]:
    """Original reservation math only; no Root, receipt, actor or publication substitute."""
    original = ReservationSpec(
        make_reservation(reservation_id="prior", valid_until_utc_ns=200),
        RiskScope.of_venue(VenueId.BINANCE),
    )
    cut = reserve(empty_ledger(RiskBook.PAPER), original).ledger
    retired = (
        expire(cut, 200).ledger if case == "natural-expiry" else revoke(cut, "prior", 100).ledger
    )
    if case == "no-replacement":
        return cut, retired
    fields: dict[str, object] = {"reservation_id": "replacement", "valid_until_utc_ns": 400}
    variations: dict[str, dict[str, object]] = {
        "different-scope": {"venue": ContractVenue.BYBIT_LINEAR},
        "different-key": {"symbol": "ETHUSDT"},
        "different-asset": {"margin_asset": "USDC"},
        "different-quantity": {"quantity": Decimal("0.040")},
        "different-entry": {"entry_price": Decimal(82761)},
        "different-stop": {"stop_price": Decimal(81500)},
        "different-margin": {"margin": Decimal("1242.4")},
    }
    fields.update(variations.get(case, {}))
    if case == "different-intent":
        distinct = make_intent(strategy_version_id="brk_vol@v1.3#9f3a1c22")
        assert distinct.leg == 0
        assert distinct.intent_id != original.original.intent_id
        fields["intent_id"] = distinct.intent_id
    raw = make_reservation(**fields)
    replacement = ReservationSpec(raw, RiskScope.of_venue(venue_of(raw.venue)))
    current = reserve(retired, replacement).ledger
    if case == "removed-original":
        current = reserve(empty_ledger(RiskBook.PAPER), replacement).ledger
    if case in {"bound", "consumed"}:
        binding = OrderBinding(raw.book, raw.key, raw.trade_ref, "replacement-order")
        sent = ReservationEvent(ReservationEventKind.DISPATCH, "send", binding, None, "a" * 64)
        current = mark_dispatched(current, raw.reservation_id, sent).ledger
        if case == "consumed":
            fill = ReservationEvent(
                ReservationEventKind.FILL, "fill", binding, Fraction(raw.quantity), "b" * 64
            )
            current = apply_fill(current, raw.reservation_id, fill).ledger
    if case == "conflict":
        fields["margin"] = Decimal("1242.4")
        conflict = ReservationSpec(make_reservation(**fields), replacement.scope)
        current = reserve(current, conflict).ledger
    if case == "unrelated-change":
        extra = ReservationSpec(make_reservation(reservation_id="extra"), original.scope)
        current = reserve(current, extra).ledger
    return cut, current


def test_conserving_presend_recheck_data_needs_the_original_committed_association() -> None:
    cut, current = _pure_recheck_ledgers("conserving")
    before = (cut, current)
    assert not defining_source._cut_reservations_still_reserved(cut, current)
    pair = defining_source._conserving_recheck_items(cut, current)
    assert pair is not None
    assert pair[0].spec.original.reservation_id == "prior"
    assert pair[1].expired_at_ns == 100
    assert pair[2].spec.original.reservation_id == "replacement"
    assert not defining_source._one_committed_presend_recheck(cut, current, {})
    assert (cut, current) == before


@pytest.mark.parametrize(
    "case",
    [
        "natural-expiry",
        "no-replacement",
        "different-intent",
        "different-scope",
        "different-key",
        "different-asset",
        "different-quantity",
        "different-entry",
        "different-stop",
        "different-margin",
        "bound",
        "consumed",
        "conflict",
        "removed-original",
        "unrelated-change",
    ],
)
def test_presend_recheck_financial_boundary_refuses_nonconserving_changes(case: str) -> None:
    cut, current = _pure_recheck_ledgers(case)
    before = (cut, current)
    assert defining_source._conserving_recheck_items(cut, current) is None
    assert (cut, current) == before


class _FlatMarketRollbackError(Exception):
    """One original-Writer transaction failure, never a replacement receipt."""


@contextmanager
def _rollback_original_flat_pair(error: _FlatMarketRollbackError) -> Iterator[list[bool]]:
    original = PaperRepository._pair_native_economic
    code = original.__code__
    monitor = sys.monitoring
    prior = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i, value in enumerate(prior) if value is None)
    seen: list[bool] = []

    def returned(actual: CodeType, _offset: int, _value: object) -> None:
        assert actual is code
        frame = sys._getframe(1)
        assert frame.f_code is code
        writer = frame.f_locals["writer"]
        assert writer.transaction_active
        assert not seen
        seen.append(True)
        raise error

    monitor.use_tool_id(tool, "never-primary-flat-original-pair-rollback")
    try:
        monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield seen
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert PaperRepository._pair_native_economic is original
        assert original.__code__ is code
        assert tuple(monitor.get_tool(i) for i in range(6)) == prior


def test_actual_never_primary_flat_market_pair_rollback_has_no_full_then_restores(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_never_primary_flat(initial_inputs, monkeypatch) as actual:
            case = actual.original.active.case
            venue = actual.original.plans._owned().venue
            saved, machine = venue._saved, case.owner.machine_snapshot()
            financial = case.paper._financial_cut
            root = case.owner._capture_root()
            census = await physical_census(case)
            error = _FlatMarketRollbackError("actual paired append must roll back")
            with _rollback_original_flat_pair(error) as seen:
                with pytest.raises(_FlatMarketRollbackError) as caught:
                    await case.financial.observe_flat_market(
                        case.runtime, deadline_ns=_deadline(actual)
                    )
                assert caught.value is error
            assert seen == [True]
            await case.financial.quiesce_economic()
            assert venue._saved is saved
            assert case.paper._financial_cut is financial
            assert case.owner._capture_root() is root
            assert case.owner.machine_snapshot() == machine
            assert await physical_census(case) == census
            healthy = await case.financial.observe_flat_market(
                case.runtime, deadline_ns=_deadline(actual)
            )
            await _assert_flat_market_pair(actual, healthy)

    asyncio.run(scenario())


def test_actual_never_primary_flat_market_expiry_refuses_before_work_and_restores(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_never_primary_flat(initial_inputs, monkeypatch) as actual:
            case = actual.original.active.case
            before = await physical_census(case)
            with pytest.raises(
                NativePaperFinancialUnavailableError, match="PAPER_MARKET_HORIZON_REQUIRED"
            ):
                await case.financial.observe_flat_market(case.runtime, deadline_ns=0)
            assert not case.owner._works
            assert await physical_census(case) == before
            healthy = await case.financial.observe_flat_market(
                case.runtime, deadline_ns=_deadline(actual)
            )
            await _assert_flat_market_pair(actual, healthy)

    asyncio.run(scenario())


async def _reopen_original_flat_market(
    case: InitialCase, inputs: InitialInputs, expected: _NativeFlatHistory
) -> None:
    base = case.public_source
    assert base._controller is not case.owner.market_source()
    await case.financial.quiesce_economic()
    await case.clock.quiesce()
    await case.runtime.close()
    assert case.runtime._job.physical_reaped
    assert case.clock.release_ready
    case.peer_quiet[0], case.peer_emitting[0] = False, True
    with system_cases._same_actual_sqlite_store(inputs) as reopened:
        rig, _streams, settings, store = reopened
        deadline = rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        await case.public_funding.refresh(BTC, deadline_ns=deadline, max_age_ns=3_000_000_000)
        financial = await asyncio.to_thread(
            load_native_flat_financial_source,
            settings,
            store,
            base,
            (BTC,),
            deadline_ns=deadline,
        )
        parts = BinanceNativeClockParts(
            settings=base._bundle._settings,
            transport=base._bundle._transport,
            clock=rig.clock,
            budgets=base._bundle._budgets,
        )
        runtime = NativePaperRuntime(
            settings,
            store,
            parts.clock_config,
            financial_policy=financial.policy,
            financial_source=financial,
        )
        try:
            owner = await _started(runtime)
            clock = NativePaperClockBundle(parts=parts, runtime=runtime)
            try:
                assert (await clock.service.calibrate_adapter()).usable_for_signing
                paper = runtime._paper
                assert type(paper) is PaperRepository
                cold = initial_cases.InitialCase(
                    runtime,
                    owner,
                    paper,
                    financial,
                    clock,
                    case.wiring,
                    base,
                    case.public_funding,
                    case.peer_emitting,
                    case.peer_quiet,
                )
                await _assert_original_flat_reopen(case, cold, expected)
            finally:
                await clock.quiesce()
        finally:
            await runtime.close()
            assert runtime._job.physical_reaped


async def _assert_original_flat_reopen(
    before: InitialCase, cold: InitialCase, expected: _NativeFlatHistory
) -> None:
    assert cold.paper.owner is not before.paper.owner
    assert cold.paper.owner._writer is not before.paper.owner._writer
    history = await cold.paper.native_flat_history()
    assert history.latest == expected.latest
    assert history.financial == expected.financial
    assert history.risk == expected.risk
    assert any(
        saved is not None and saved.transition.operation == "MARKET" for saved in history.latest
    )
    machine = cold.owner.machine_snapshot()
    assert not machine.orders
    assert not machine.dispatches
    assert not machine.dispatch_states
    with recovery_cases._observe_startup_route(cold) as routes:
        states = await cold.runtime.restore_startup_risk(
            deadline_ns=cold.paper.owner.clock.monotonic_ns()
            + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        )
    assert routes == ["OPERATING"]
    assert states
    assert all(row.status is StateStatus.RESTORED for row in states)
    after = await cold.paper.native_flat_history()
    assert after.latest == expected.latest
    assert after.financial == expected.financial
    assert not cold.owner.machine_snapshot().orders
    assert not cold.owner._works
    assert not cold.paper._native_commits


def test_actual_never_primary_flat_market_cold_writer_reopens_without_genesis_or_primary(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            async with system_cases._actual_setting_chain(
                active, initial_inputs, observe_cost=False
            ) as actual:
                await diagnostics._fresh_actual_manual_funding(actual, case)
                saved = await case.financial.observe_flat_market(
                    case.runtime, deadline_ns=_deadline(actual)
                )
                await _assert_flat_market_pair(actual, saved)
                expected = await case.paper.native_flat_history()
            # The manual Native hub is stopped before its old repository closes.
            # The original public Memory-source remains alive for fresh startup.
            await _reopen_original_flat_market(case, initial_inputs, expected)

    asyncio.run(scenario())


def test_actual_market_refresh_refuses_another_real_runtime_and_keeps_saved(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """refresh_market and observe_flat_market act only for the Source's bound runtime. A second
    real NativePaperRuntime over the same Store and Source refuses before any work and leaves
    venue._saved unchanged. Deleting the bound-runtime check turns this RED (refresh_market then
    refuses for the missing PRIMARY, observe_flat_market runs)."""

    async def scenario() -> None:
        async with _actual_never_primary_flat(initial_inputs, monkeypatch) as actual:
            case = actual.original.active.case
            venue = actual.original.plans._owned().venue
            saved, census = venue._saved, await physical_census(case)
            bound = case.runtime
            assert bound._store is not None
            other = NativePaperRuntime(
                bound._settings,
                bound._store,
                bound._clock_config,
                financial_policy=case.financial.policy,
                financial_source=case.financial,
            )
            try:
                for operation in (
                    case.financial.refresh_market,
                    case.financial.observe_flat_market,
                    case.financial.observe_settings_market,
                ):
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match=r"^PAPER_MARKET_BOUND_CALLER_REQUIRED$",
                    ):
                        await operation(other, deadline_ns=_deadline(actual))
            finally:
                await other.close()
            assert venue._saved is saved
            assert await physical_census(case) == census
            assert not case.owner._works

    asyncio.run(scenario())


@contextmanager
def _at_first_pending_check(change: Callable[[], None]) -> Iterator[list[str]]:
    """Run one producer change at the first original _market_pending_current, and record
    whether the original operation constructor (_new_market_operation) is entered after it."""
    pending = defining_source._market_pending_current.__code__
    constructor = defining_source.NativePaperFinancialSource._new_market_operation.__code__
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    seen: list[str] = []

    def started(actual: CodeType, offset: int) -> None:
        del offset
        if actual is pending and not seen:
            seen.append("pending")
            change()
        elif actual is constructor:
            seen.append("constructor")

    sys.monitoring.use_tool_id(tool, "actual-market-pending-currentness")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        for code in (pending, constructor):
            sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        yield seen
    finally:
        for code in (pending, constructor):
            sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)


@pytest.mark.parametrize("publication", ["clock", "economic"])
def test_actual_market_pending_check_ignores_a_clock_publication_and_refuses_a_new_machine(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, publication: str
) -> None:
    """PRICE-MOVES at _market_pending_current: a clock-only Root publication after the pending
    capture is not a refusal (the operation is constructed), while a machine installed as an
    economic FULL installs it refuses before any operation exists. Re-adding the Root pointer
    check turns the clock case RED; deleting the machine CAS turns the economic case RED."""

    async def scenario() -> None:
        async with _actual_never_primary_flat(initial_inputs, monkeypatch) as actual:
            case = actual.original.active.case
            venue = actual.original.plans._owned().venue
            saved, repository = venue._saved, case.owner
            successor = currentness._SuccessorMachine(repository)

            def clock_only() -> None:
                # The bound clock service's own synchronous publication: a new clock part over
                # the same financial parts (a copied clock part is not a genuine publication).
                before = repository._capture_root()
                case.clock.service.invalidate()
                after = repository._capture_root()
                assert after.clock is not before.clock
                assert after.head == before.head
                assert all(
                    getattr(after, name) is getattr(before, name)
                    for name in ("books", "receipts", "contexts", "records")
                )

            change = clock_only if publication == "clock" else successor.install
            try:
                with _at_first_pending_check(change) as seen:
                    (result,) = await asyncio.gather(
                        case.financial.observe_flat_market(
                            case.runtime, deadline_ns=_deadline(actual)
                        ),
                        return_exceptions=True,
                    )
            finally:
                successor.restore()
                if publication == "clock":
                    assert (await case.clock.service.calibrate_adapter()).usable_for_signing
            await case.financial.quiesce_economic()
            if publication == "clock":
                assert seen == ["pending", "constructor"], (seen, repr(result))
                assert str(result) != "PAPER_MARKET_ADMISSION_CHANGED"
            else:
                assert seen == ["pending"], (seen, repr(result))
                assert type(result) is NativePaperFinancialUnavailableError, repr(result)
                assert str(result) == "PAPER_MARKET_ADMISSION_CHANGED"
                assert venue._saved is saved
            assert not venue._lock.locked()

    asyncio.run(scenario())


@contextmanager
def _capture_market_operation() -> Iterator[list[defining_source._MarketOperation]]:
    code = defining_source._market_current.__code__
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    captured: list[defining_source._MarketOperation] = []

    def started(actual: CodeType, offset: int) -> None:
        del offset
        frame = sys._getframe(1)
        assert frame.f_code is actual
        assert actual is code
        if not captured:
            captured.append(frame.f_locals["operation"])

    sys.monitoring.use_tool_id(tool, "actual-market-operation-capture")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        yield captured
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)


def test_actual_retired_market_operation_is_no_longer_issued(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Debt-registry membership is the issuance: once its own cleanup retired it, a genuine
    market operation refuses as PAPER_MARKET_OPERATION_ORIGIN_CHANGED. Deleting the
    issued-membership check turns this RED (its retired pending then refuses instead)."""

    async def scenario() -> None:
        async with _actual_never_primary_flat(initial_inputs, monkeypatch) as actual:
            case = actual.original.active.case
            with _capture_market_operation() as captured:
                await asyncio.gather(
                    case.financial.observe_flat_market(case.runtime, deadline_ns=_deadline(actual)),
                    return_exceptions=True,
                )
            await case.financial.quiesce_economic()
            assert len(captured) == 1, "the original market operation was never issued"
            operation = captured[0]
            assert type(operation) is defining_source._MarketOperation
            assert operation.phase.reaped
            with pytest.raises(
                NativePaperFinancialUnavailableError,
                match=r"^PAPER_MARKET_OPERATION_ORIGIN_CHANGED$",
            ):
                defining_source._market_issued(case.financial, case.paper, operation)

    asyncio.run(scenario())
