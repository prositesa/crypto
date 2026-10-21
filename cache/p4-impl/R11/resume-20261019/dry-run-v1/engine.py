"""Read-only risk previews; this component is not a complete RiskGate.

An injected provider supplies detached historical facts. It is declared read-only,
not authenticated or isolated from this process. No packet or preview establishes
native ENTRY, fee/source currentness, temporal admission or durable authority.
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
)
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import content_hash
from trader_domain.risk_reservations import reservation_views
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import GateReport, RiskVerdict, VerdictDecision
from trader_domain.venues import venue_of


@dataclass(frozen=True, slots=True, kw_only=True)
class PreviewPacket:
    """Detached provider originals, never an approval or a donated RiskState.

    Unknown operands stay explicit None. A retained Stage A graph may supply
    derived values; accepting that graph is not source authentication or a new
    assertion that the facade recalculated its original bars.
    """

    intent: TradeIntent
    expected: AdmissionStamp
    inputs: RiskInputs
    limits: RiskLimitSet | None
    policy: EvaluationPolicy | None
    derived: DerivedInputs | None
    stage_a: NativeStageA | None


class PreviewSource(Protocol):
    """Collect without writes, clock refresh, IDs, expiry or lifecycle ingestion."""

    async def collect(self, intent: TradeIntent, snapshot: BookSnapshot) -> PreviewPacket:
        """Bind the exact request and supplied view; do not alter either object."""
        ...


def _require(condition: bool) -> None:
    if not condition:
        raise ValueError("preview association or repository view is unavailable")


def _snapshot(repository: MemoryRiskRepository, book: RiskBook) -> tuple[object, BookSnapshot]:
    root = repository._capture_root()  # noqa: SLF001 - same repository snapshot boundary
    snapshot = repository.read(book)
    if snapshot is None or repository._capture_root() is not root:  # noqa: SLF001
        raise ValueError("book snapshot changed or unavailable")
    return root, snapshot


def _public(answer: GateAnswer) -> GateAnswer:
    """Normalize every kernel branch, including minimal reductions and faults."""
    verdict = RiskVerdict.model_validate(
        {
            **answer.verdict.model_dump(exclude_computed_fields=True),
            "dry_run": True,
            "reservation_id": None,
        }
    )
    return GateAnswer(verdict=verdict, approval=None, protection_approval=None)


def _fault(intent: TradeIntent, stage: str) -> GateAnswer:
    """A labelled identity hash, with no fabricated RiskInputs or clock reading."""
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
    if any(content_hash(inputs.coin_mapping(row.key)) != content_hash(row) for row in retained.mappings):
        raise ValueError("retained Stage A mapping differs")
    if result is not None and result.derived_hash != retained.derived.derived_hash:
        raise ValueError("two supplied derived graphs disagree")
    return retained.derived


class RiskEngine:
    """Bounded preview facade; evaluate/recheck/feasibility are not delivered here."""

    def __init__(self, repository: MemoryRiskRepository, source: PreviewSource) -> None:
        self._repository = repository
        self._source = source

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        """Evaluate one coherent copied view without any mutation or ID allocation.

        The API accepts a schema-valid TradeIntent. Ordinary collection/decision
        faults become labelled non-executable answers; cancellation propagates.
        """
        if type(intent) is not TradeIntent:
            raise TypeError("dry_run requires a schema-valid TradeIntent")
        original = intent
        stage = "request"
        try:
            # Reuse the repository's proven canonical JSON roundtrip and exact
            # native-shape check; PriceText inputs require decimal strings.
            original = _model(TradeIntent, intent)
            stage = "snapshot"
            repository = self._repository
            root, snapshot = _snapshot(repository, original.book)
            stage = "collection"
            packet = await self._source.collect(original, snapshot)
            stage = "binding"
            _require(
                type(packet) is PreviewPacket
                and packet.expected == snapshot.stamp
                and type(packet.intent) is TradeIntent
                and content_hash(packet.intent) == content_hash(original)
                and type(packet.inputs) is RiskInputs
                and packet.inputs.book is original.book
                and repository._capture_root() is root  # noqa: SLF001
            )
            # Classification and the reducing kernel path read own account/stop
            # facts only. Missing entry policy, statistics and H1 are irrelevant.
            if classify_effect(original, packet.inputs) is IntentEffect.RISK_REDUCING:
                stage = "reduction"
                answer = evaluate(original, packet.inputs, None, None, None, None)
            else:
                stage = "increasing-inputs"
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
                # Stage B independently verifies its internal candidate before
                # stripping it. Public previews are not verifier candidates.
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
