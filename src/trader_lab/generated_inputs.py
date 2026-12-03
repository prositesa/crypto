"""The single generated recipe connected to the original CRP3 driver.

Current context, entry-policy and incident facts must come from their original
publications. This adapter supplies no healthy defaults, old prices or prior
intents. Source gaps remain explicit while the original Core suppliers complete.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, override

from pydantic import TypeAdapter

from trader_domain import plan_eval as plan_module
from trader_domain.canonical_json import canonical_bytes, content_id
from trader_domain.clock import NS_PER_MS
from trader_domain.crp3_economics import Crp3Economics, build_crp3_economics
from trader_domain.crp3_entry import Crp3EntryUnavailable, select_crp3_maker_entry
from trader_domain.lab_input import (
    GeneratedContextPublication,
    GeneratedEconomicPublication,
    GeneratedJobInput,
    generated_plan_intent_ids,
)
from trader_domain.native_wire import decode_native_wire
from trader_domain.plan_eval import PlanContext, TriggerEvent
from trader_domain.plan_intent import PlanIntentIds, PlanIntentSeed
from trader_domain.plan_params import bind_plan_params
from trader_domain.replay_events import AggTradePrint, ReplayEvent, event_order_key
from trader_domain.risk_intent import AuthorityKind, PriceText, ProtectionSpec, SizingSpec
from trader_lab.generated_driver import GeneratedInputBindings, GeneratedSetupInputs
from trader_lab.plan_source import GeneratedPlanFire, OriginalFeatureAtBoundary
from trader_lab.risk_source import CausalRiskSource

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.candles import Candle
    from trader_domain.crp3_plan import Crp3Setup
    from trader_domain.latency_model import Profile
    from trader_domain.plan_vocab import AdmittedPlan
    from trader_domain.replay_merge import OrderKey
    from trader_lab.finance import ReferenceProfilePosition
    from trader_lab.generate import FreshKernelFacts, ProducedPlanIntent
    from trader_lab.runner import BacktestRunner

_CONTEXT = TypeAdapter(PlanContext)
_PRICE: TypeAdapter[Decimal] = TypeAdapter(PriceText)


class GeneratedInputsUnavailableError(ValueError):
    """A required original current source has not been published at this boundary."""


@dataclass(frozen=True, slots=True)
class _ContextSource:
    publication: GeneratedContextPublication
    context: PlanContext


def _ordered(keys: tuple[tuple[OrderKey, int], ...]) -> None:
    if keys != tuple(sorted(set(keys))):
        raise ValueError("generated original publications are distinct in causal order")


class RecipeGeneratedInputs(GeneratedInputBindings):
    """Consume actual Core publications in each independent financial profile."""

    def __init__(
        self,
        packet: GeneratedJobInput,
        runner: BacktestRunner,
        *,
        checkpoint: Callable[[], None],
    ) -> None:
        self.packet, self.runner, self.checkpoint = packet, runner, checkpoint
        if runner.finance is None:
            raise GeneratedInputsUnavailableError("GENERATED_ORIGINAL_FINANCIAL_SOURCE_REQUIRED")
        self.key = runner.finance.original.base.key
        self._contexts = tuple(
            _ContextSource(row, decode_native_wire(_CONTEXT, row.context_json))
            for row in packet.context_publications
        )
        _ordered(
            tuple(
                (row.publication.before_event, row.publication.available_ns)
                for row in self._contexts
            )
        )
        _ordered(
            tuple((row.before_event, row.available_ns) for row in packet.economic_publications)
        )
        self._features: dict[OrderKey, list[OriginalFeatureAtBoundary]] = {}
        for row in packet.feature_publications:
            checkpoint()
            adapter: TypeAdapter[TriggerEvent] = TypeAdapter(getattr(plan_module, row.kind))
            original = decode_native_wire(adapter, row.event_json)
            self._features.setdefault(row.before_event, []).append(
                OriginalFeatureAtBoundary(
                    row.before_event, row.source_ref, row.available_ns, original
                )
            )
        self.risk = CausalRiskSource.from_input(
            packet,
            max_publications=packet.max_risk_publications,
            max_publication_bytes=packet.max_risk_publication_bytes,
            checkpoint=checkpoint,
        )
        self._economics: dict[tuple[Profile, str], Crp3Economics] = {}

    def _context_source(self, event: ReplayEvent) -> _ContextSource | None:
        self.checkpoint()
        key = event_order_key(event)
        for source in reversed(self._contexts):
            self.checkpoint()
            row = source.publication
            if row.before_event == key and row.available_ns <= event.available_ns:
                return source
        return None

    def context_publication(self, event: ReplayEvent) -> GeneratedContextPublication | None:
        """Return the original current publication without decoding or renewing its facts."""
        source = self._context_source(event)
        return None if source is None else source.publication

    def _context(self, event: ReplayEvent) -> PlanContext:
        source = self._context_source(event)
        if source is not None:
            return source.context
        # CostFacts has no independent timestamp. An older context cannot attest
        # its G8 costs for this query merely because static parameters match.
        raise GeneratedInputsUnavailableError("GENERATED_CURRENT_PLAN_CONTEXT_UNAVAILABLE")

    def _entry(self, event: ReplayEvent) -> GeneratedEconomicPublication:
        self.checkpoint()
        key = event_order_key(event)
        for row in reversed(self.packet.economic_publications):
            self.checkpoint()
            if row.before_event == key and row.available_ns <= event.available_ns:
                return row
        raise GeneratedInputsUnavailableError("GENERATED_ORIGINAL_ENTRY_POLICY_UNAVAILABLE")

    @override
    def publications(
        self, profile: Profile, event: ReplayEvent, position: ReferenceProfilePosition
    ) -> tuple[OriginalFeatureAtBoundary, ...]:
        self.checkpoint()
        return tuple(self._features.get(event_order_key(event), ()))

    @override
    def setup_inputs(
        self,
        profile: Profile,
        event: ReplayEvent,
        candle: Candle,
        position: ReferenceProfilePosition,
    ) -> GeneratedSetupInputs:
        context = self._context(event)
        namespace = self.packet.strategy
        origin_id = content_id(
            "setup_",
            {
                "strategy_version_id": namespace.strategy_version_id,
                "definition_sha256": namespace.definition_sha256,
                "job_sha256": namespace.job_sha256,
                "profile": profile.value,
                "event_key": event_order_key(event),
                "setup_open_ms": candle.open_time_ms,
            },
        )
        return GeneratedSetupInputs(
            origin_id=origin_id,
            cell=self.packet.selected_cell,
            family=context.coverage.family,
            cluster=context.coverage.cluster,
            context=context,
            valid_until_ms=min(
                self.packet.authority.registered.valid_until_utc_ns,
                self.packet.job.experiment.window.end_ns,
            )
            // NS_PER_MS,
        )

    @override
    def context(
        self,
        profile: Profile,
        plan: AdmittedPlan,
        event: ReplayEvent,
        position: ReferenceProfilePosition,
    ) -> PlanContext:
        return bind_plan_params(
            plan.spec,
            self._context(event),
            self.packet.rule_version,
            specs=self.packet.definition.param_specs,
        )

    @override
    def ids(self, profile: Profile, fire: GeneratedPlanFire) -> PlanIntentIds:
        self.checkpoint()
        return generated_plan_intent_ids(
            self.packet,
            occurrence=fire.occurrence,
        )

    @override
    def seed(
        self,
        profile: Profile,
        fire: GeneratedPlanFire,
        position: ReferenceProfilePosition,
        *,
        setup: Crp3Setup | None = None,
    ) -> PlanIntentSeed:
        """Create economics only after the original driver supplies its actual setup."""
        self.checkpoint()
        event = fire.projection.raw_event
        if setup is None or not isinstance(event, AggTradePrint):
            raise GeneratedInputsUnavailableError("GENERATED_ORIGINAL_FIRED_SETUP_REQUIRED")
        row = self._entry(event)
        fields = row.economic_fields()
        sizing, protection = self._protection(fields)
        if protection.stop is None:
            raise GeneratedInputsUnavailableError("GENERATED_ORIGINAL_STOP_WORKING_TYPE_REQUIRED")
        original = self.risk.at(event_order_key(event), event.available_ns)
        selected = select_crp3_maker_entry(
            original.inputs.market(event.key),
            instrument=event.key,
            fire_available_ns=event.available_ns,
            max_price_age_ns=original.policy.book_terms.max_price_age_ns,
            source_ref=original.publication.source_ref,
        )
        if isinstance(selected, Crp3EntryUnavailable):
            raise GeneratedInputsUnavailableError(
                "GENERATED_ORIGINAL_ENTRY_QUOTE_UNAVAILABLE:" + selected.reason.value
            )
        entry_price = _PRICE.validate_python(format(selected.entry_price, "f"), strict=True)
        fields["entry_price"] = format(entry_price, "f")
        filters = self.runner.facts.filters(self.key)
        if filters is None or filters.snapshot.filters.tick_size is None:
            raise GeneratedInputsUnavailableError("GENERATED_ORIGINAL_PRICE_TICK_REQUIRED")
        economics = build_crp3_economics(
            setup,
            facts=self.runner.facts,
            clock=self.runner.clock,
            entry_anchor=entry_price,
            tick=Decimal(filters.snapshot.filters.tick_size),
            sizing=sizing,
            stop_working_type=protection.stop.working_type,
            take_profits=protection.take_profits,
            trailing=protection.trailing,
            policy_source_ref=row.source_ref,
        )
        fields.update(economics.economic_fields())
        self._economics[profile, fire.plan.plan_id] = economics
        return PlanIntentSeed(
            book=self.packet.job.context.book,
            instrument=event.key,
            authority_kind=AuthorityKind.LAB_ASSUMED_ARMED,
            economics=fields,
            now_utc_ns=event.available_ns,
            fire_ref_price=event.price,
            adapt_set_id=fire.decision.adapt_set_id,
            authority_margin_ns=original.policy.authority_margin_ns,
        )

    @staticmethod
    def _protection(fields: dict[str, object]) -> tuple[SizingSpec, ProtectionSpec]:
        sizing, protection = fields.get("sizing"), fields.get("protection")
        if sizing is None or protection is None:
            raise GeneratedInputsUnavailableError("GENERATED_ORIGINAL_FINANCIAL_TERMS_REQUIRED")
        return (
            SizingSpec.model_validate_json(canonical_bytes(sizing), strict=True),
            ProtectionSpec.model_validate_json(canonical_bytes(protection), strict=True),
        )

    def economics_for(self, profile: Profile, plan_id: str) -> Crp3Economics | None:
        """Original emitted protection/exit DATA; a record is never accepted-fill authority."""
        return self._economics.get((profile, plan_id))

    @override
    def kernel(
        self, profile: Profile, produced: ProducedPlanIntent, position: ReferenceProfilePosition
    ) -> FreshKernelFacts:
        self.checkpoint()
        finance = self.runner.finance
        if finance is None:
            raise GeneratedInputsUnavailableError("GENERATED_ORIGINAL_FINANCIAL_SOURCE_REQUIRED")
        snapshot = self.risk.at(
            produced.fire.projection.replay_boundary, self.runner.clock.now_utc_ns()
        )
        if snapshot.observation is None:
            raise GeneratedInputsUnavailableError("GENERATED_CURRENT_INCIDENT_SOURCE_REQUIRED")
        return self.risk.facts(
            produced,
            self.runner.clock,
            state=finance.state(profile),
            fill=None,
            statistics=None,
            deadline_mono_ns=self.runner.deadline_mono_ns,
        )


def bind_generated_inputs(
    packet: GeneratedJobInput, runner: BacktestRunner, *, checkpoint: Callable[[], None]
) -> GeneratedInputBindings:
    """Connect the one admitted recipe to original suppliers; source gaps stay visible."""
    return RecipeGeneratedInputs(packet, runner, checkpoint=checkpoint)
