"""Read-only risk previews (Phase 4; ARCHITECTURE AR-P-04, task R11).

This component is not a complete RiskGate.

The injected provider is declared read-only, not authenticated or isolated.
Packets and previews establish no native ENTRY, current fee/source evidence,
temporal admission, lifecycle execution or durable authority.
"""

from dataclasses import dataclass, replace
from typing import Protocol

from trader.risk.inputs import NativeStageA
from trader.risk.memory_store import AdmissionStamp, BookSnapshot, MemoryRiskRepository, _model
from trader_domain.candles import parse_timeframe
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import (
    DerivedInputs,
    EvaluationPolicy,
    classify_effect,
    evaluate,
    evaluate_minimum,
)
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import IntentAction, IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import content_hash
from trader_domain.risk_reservations import reservation_views
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import FeasibilityAnswer, GateReport, RiskVerdict, VerdictDecision
from trader_domain.venues import venue_of


@dataclass(frozen=True, slots=True, kw_only=True)
class PreviewPacket:
    """Detached historical inputs; no approval, donated state or source grant."""

    intent: TradeIntent
    expected: AdmissionStamp
    inputs: RiskInputs
    limits: RiskLimitSet | None
    policy: EvaluationPolicy | None
    derived: DerivedInputs | None
    stage_a: NativeStageA | None


class PreviewSource(Protocol):
    """Supply detached, schema-valid original domain facts without any writes.

    No clock refresh, IDs, expiry or lifecycle ingestion. Reductions deliberately
    do not traverse and revalidate the whole entry graph supplied by this port.
    """

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        """Receive request/stamp copies, never the engine's private book view."""
        ...


def _require(condition: object) -> None:
    if not condition:
        raise ValueError("preview association or repository view is unavailable")


def _stamp(repository: MemoryRiskRepository, book: RiskBook) -> tuple[object, AdmissionStamp]:
    root = repository._capture_root()  # noqa: SLF001 - immutable pointer capture only
    return root, repository._current(root, book)  # noqa: SLF001 - scalar coordinates, no graph read


def _increasing_view(repository: MemoryRiskRepository, book: RiskBook) -> BookSnapshot:
    snapshot = repository.read(book)
    if snapshot is None:
        raise ValueError("book snapshot is unavailable")
    return snapshot


def _public(answer: GateAnswer) -> GateAnswer:
    """Normalize reductions and early faults too, preserving calculated economics."""
    verdict = RiskVerdict.model_validate(
        {
            **answer.verdict.model_dump(exclude_computed_fields=True),
            "dry_run": True,
            "reservation_id": None,
        }
    )
    return GateAnswer(verdict=verdict, approval=None, protection_approval=None)


def _fault(intent: TradeIntent, stage: str) -> GateAnswer:
    """A labelled request identity; no fabricated RiskInputs or clock reading."""
    code = RiskCode.CALC_FAILURE
    return GateAnswer(
        verdict=RiskVerdict(
            intent_id=intent.intent_id,
            book=intent.book,
            venue=intent.venue,
            effect=IntentEffect.RISK_INCREASING,
            decision=VerdictDecision.REJECTED,
            reason_codes=(code,),
            binding_constraint=None,
            approved_quantity=None,
            approved_notional_usd=None,
            approved_notional_fraction=None,
            effective_leverage=None,
            margin_type=None,
            margin_asset=None,
            max_loss_fraction=None,
            worst_case_loss_r=None,
            risk_reward_net=None,
            liq_price_estimate=None,
            liq_distance_fraction=None,
            liq_required_fraction=None,
            cvar_contribution_fraction=None,
            utilization=(),
            limit_set_hash=None,
            limit_set_status=None,
            valid_until_utc_ns=None,
            inputs_hash=content_hash(
                {"kind": "DRY_RUN_COLLECTION_FAULT", "stage": stage, "intent": intent}
            ),
            derived_hash=None,
            engine_version="p4-r11-preview",
            dry_run=True,
            reservation_id=None,
            gates=GateReport(
                codes=(code,),
                notes=(f"DRY_RUN_FAULT/{stage}: fault identity hash, not source evidence",),
            ),
        ),
        approval=None,
    )


def _derived(packet: PreviewPacket, inputs: RiskInputs) -> DerivedInputs | None:
    retained = packet.stage_a
    result = packet.derived
    if retained is None:
        return result
    policy = packet.policy
    if (
        type(retained) is not NativeStageA
        or policy is None
        or retained.now_utc_ns != inputs.now_utc_ns
        or retained.timeframe is not parse_timeframe(packet.intent.timeframe)
        or retained.method != policy.method
    ):
        raise ValueError("retained Stage A association differs")
    if any(
        content_hash(inputs.coin_mapping(row.key)) != content_hash(row) for row in retained.mappings
    ):
        raise ValueError("retained Stage A mapping differs")
    if result is not None and result.derived_hash != retained.derived.derived_hash:
        raise ValueError("two supplied derived graphs disagree")
    return retained.derived


class RiskEngine:
    """Historical dry-run/minimum previews; executable evaluate/recheck are not delivered."""

    def __init__(self, repository: MemoryRiskRepository, source: PreviewSource) -> None:
        self._repository = repository
        self._source = source

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        """Judge the original request without effects or an executable payload."""
        return await self._preview(intent)

    async def feasibility(self, intent: TradeIntent) -> FeasibilityAnswer:
        """Check an ENTER opportunity at its exchange minimum, without effects."""
        return FeasibilityAnswer.of((await self._preview(intent, minimum_query=True)).verdict)

    async def _preview(self, intent: TradeIntent, *, minimum_query: bool = False) -> GateAnswer:
        """Read one coherent view, preserving minimal reductions and cancellation.

        Call with a schema-valid exact TradeIntent. A provider sees separate
        copies of that request and scalar stamp, never the private state/H1 view.
        """
        if type(intent) is not TradeIntent:
            raise TypeError("dry_run requires a schema-valid TradeIntent")
        original = intent
        stage = "request"
        try:
            # PriceText requires strings; this proven copier roundtrips canonical
            # JSON and verifies exact native shape instead of bypassing validation.
            original = _model(TradeIntent, intent)
            if minimum_query and original.action not in {
                IntentAction.ENTER_LONG,
                IntentAction.ENTER_SHORT,
            }:
                return _fault(original, "minimum-action")
            request_hash = content_hash(original)
            repository = self._repository
            stage = "snapshot"
            root, expected = _stamp(repository, original.book)
            supplied_intent = _model(TradeIntent, original)
            supplied_stamp = AdmissionStamp(expected.book, expected.revision, expected.audit_head)
            stage = "collection"
            packet = await self._source.collect(supplied_intent, supplied_stamp)
            stage = "binding"
            _require(
                type(packet) is PreviewPacket
                and packet.expected == expected
                and type(packet.intent) is TradeIntent
                and content_hash(packet.intent) == request_hash
                and type(packet.inputs) is RiskInputs
                and packet.inputs.book is original.book
                and repository._capture_root() is root  # noqa: SLF001
            )
            if classify_effect(original, packet.inputs) is IntentEffect.RISK_REDUCING:
                # Do not read full state/H1, limits, market, guard or statistics.
                stage = "reduction"
                answer = evaluate(original, packet.inputs, None, None, None, None)
            else:
                stage = "increasing-view"
                # This separate detached copy was never exposed to the provider.
                snapshot = _increasing_view(repository, original.book)
                _require(
                    snapshot.stamp == expected and repository._capture_root() is root  # noqa: SLF001
                )
                inputs = packet.inputs.canonical_snapshot()
                projection = reservation_views(snapshot.ledger)
                _require(
                    not projection.blocks_new_increases
                    and content_hash(inputs.reservations) == content_hash(projection.views)
                )
                scope = RiskScope.of_venue(venue_of(original.venue))
                state = next(
                    (
                        item
                        for item in snapshot.states
                        if item.book is original.book and item.scope == scope
                    ),
                    None,
                )
                if state is not None:
                    state = _model(RiskState, state)
                limits = packet.limits
                if limits is not None:
                    limits = _model(RiskLimitSet, limits)
                policy = packet.policy
                if policy is not None:
                    policy = replace(policy, dry_run=True, reservation_id=None)
                stage = "evaluation"
                # Stage B verifies its internal candidate, then strips it. Do
                # not call verify_approval on the resulting public dry-run.
                if minimum_query:
                    answer = evaluate_minimum(
                        original, inputs, limits, state, _derived(packet, inputs), policy
                    )
                else:
                    answer = evaluate(
                        original, inputs, limits, state, _derived(packet, inputs), policy, prior=None
                    )
            stage = "result"
            result = _public(answer)
            _require(repository._capture_root() is root)  # noqa: SLF001
        except Exception:  # noqa: BLE001 - decision boundary; BaseException/cancellation propagate
            return _fault(original, stage)
        else:
            return result
