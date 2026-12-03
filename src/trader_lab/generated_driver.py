"""Single-pass original CRP3/risk/finance composition in independent profile worlds.

The actual Core input/identity publisher supplies structured original facts, never
an approval callback. This driver owns real rule materialization, original plan
evaluation, the sole intent producer and the existing per-profile kernels. Shared
market history is consumed once; financial G3 comes from each original engine.
No recipe or alternate input grammar is defined here.
"""

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Annotated, Protocol

from pydantic import Field

from trader_domain.candles import Candle, CandleKind
from trader_domain.clock import NS_PER_MS
from trader_domain.crp3_economics import Crp3Economics
from trader_domain.crp3_plan import Crp3Setup, compose_crp3_plan
from trader_domain.data_manifest import DataManifest
from trader_domain.lab_input import GeneratedContextPublication
from trader_domain.latency_model import Profile
from trader_domain.learn_adapt import AdaptationSet, CellKey, RuleVersion
from trader_domain.manage_vocab import ManageAction, ManageReason
from trader_domain.plan_eval import GuardName, GuardUpdate, PlanContext
from trader_domain.plan_intent import PlanIntentIds, PlanIntentSeed
from trader_domain.plan_records import RuleRecord, RuleRefusal
from trader_domain.plan_vocab import AdmittedPlan
from trader_domain.replay_events import BarClosed, ReplayEvent, event_order_key
from trader_domain.replay_merge import ReplayLoop
from trader_domain.risk_records import content_hash
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.rule_materialize import prepare_rule
from trader_domain.rule_specs import K_F, Crp3RuleSpec
from trader_domain.scan_features import ATR_WINDOW_BARS
from trader_domain.strategy_definition import CodeRuleDefinition
from trader_domain.venues import InstrumentKey
<<<<<<< HEAD
from trader_lab.episode_source import (
    EpisodeDecisionSource,
    EpisodeSourceRegistration,
    capture_episode_decision,
)
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from trader_lab.finance import (
    ManagementRiskDecision,
    ProducedManagementIntent,
    ReferenceFinance,
    ReferenceManagementExecution,
    ReferenceProfilePosition,
)
from trader_lab.generate import (
    FreshKernelFacts,
    GeneratedStrategyBinding,
    ProducedPlanIntent,
    address_generated_intent,
    produce_generated_intent,
    validate_generated_registration,
)
from trader_lab.management import evaluate_management, management_intents_of_exit
from trader_lab.plan_source import (
    GeneratedPlanFire,
    NativeReferenceBinding,
    OriginalFeatureAtBoundary,
    PreparedCrp3Binding,
    RawPlanReplay,
    RawPlanSource,
)
<<<<<<< HEAD
from trader_lab.risk_source import CausalRiskSource, RiskSourceUnavailableError
=======
from trader_lab.risk_source import CausalRiskSource
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from trader_lab.runner import (
    BacktestRunner,
    KernelResult,
    ReplayResult,
    RunnerBinding,
    RunnerCancelledError,
    RunnerDeadlineError,
    RunnerExecutionError,
    completed_with_prefix,
)

PROFILES = (Profile.BASE, Profile.STRESS)


def profile_position_publication(
    finance: ReferenceFinance,
    profile: Profile,
    event: ReplayEvent,
    *,
    reference_symbol: str,
    sequence: int,
) -> OriginalFeatureAtBoundary:
    """Publish actual per-world position flatness; pending risk remains original finance DATA."""
    position = finance.position(profile)
    if position.at_ns != event.available_ns:
        raise ValueError("profile publication uses its actual current financial boundary")
    return OriginalFeatureAtBoundary(
        event_order_key(event),
        "ephemeral-position:" + content_hash(asdict(position)),
        position.at_ns,
        GuardUpdate(
            sequence,
            position.at_ns // NS_PER_MS,
            position.at_ns // NS_PER_MS,
            reference_symbol,
            GuardName.FLAT,
            position.quantity == 0,
        ),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class GeneratedAllocation:
    max_events: int
    max_projections: int
    max_plans: int
    max_rule_observations: int
    max_setups: int
    max_cases: int

    def __post_init__(self) -> None:
        if any(type(value) is not int or value <= 0 for value in asdict(self).values()):
            raise ValueError("each generated input/output unit has its own positive admitted bound")


@dataclass(frozen=True, slots=True)
class GeneratedSetupInputs:
    origin_id: str
    cell: CellKey
    family: str
    cluster: str
    context: PlanContext
    valid_until_ms: int


class GeneratedInputBindings(Protocol):
    """Actual Core registrations and current original market/risk/P5 facts.

    Implementations must obtain these from their real registered sources. The
    wire is the one independently verified GeneratedJobInput, not this Protocol.
    Missing facts remain missing/errors; this driver creates no healthy defaults.
    """

    risk: CausalRiskSource

<<<<<<< HEAD
    def context_publication(self, event: ReplayEvent) -> GeneratedContextPublication | None: ...

=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    def economics_for(self, profile: Profile, plan_id: str) -> Crp3Economics | None: ...

    def publications(
        self, profile: Profile, event: ReplayEvent, position: ReferenceProfilePosition
    ) -> tuple[OriginalFeatureAtBoundary, ...]: ...

    def setup_inputs(
        self,
        profile: Profile,
        event: ReplayEvent,
        candle: Candle,
        position: ReferenceProfilePosition,
    ) -> GeneratedSetupInputs: ...

    def context(
        self,
        profile: Profile,
        plan: AdmittedPlan,
        event: ReplayEvent,
        position: ReferenceProfilePosition,
    ) -> PlanContext: ...

    def ids(self, profile: Profile, fire: GeneratedPlanFire) -> PlanIntentIds: ...

    def seed(
        self,
        profile: Profile,
        fire: GeneratedPlanFire,
        position: ReferenceProfilePosition,
        *,
        setup: Crp3Setup | None = None,
    ) -> PlanIntentSeed: ...

    def kernel(
        self, profile: Profile, produced: ProducedPlanIntent, position: ReferenceProfilePosition
    ) -> FreshKernelFacts: ...


@dataclass(frozen=True, slots=True)
class GeneratedDecisionPair:
    pairing_key: str
    profiles: tuple[Profile, ...]
    missing_profiles: tuple[Profile, ...]


@dataclass(frozen=True, slots=True)
class GeneratedDriverSnapshot:
    profiles: tuple[tuple[Profile, RawPlanReplay], ...]
    records: tuple[tuple[Profile, tuple[RuleRecord, ...]], ...]
    setups: tuple[tuple[Profile, Crp3Setup], ...]
    intents: tuple[tuple[Profile, ProducedPlanIntent], ...]
    decision_pairs: tuple[GeneratedDecisionPair, ...]
    events_consumed: int
    management_intents: Annotated[
        tuple[ProducedManagementIntent, ...], Field(exclude_if=lambda value: not value)
    ] = ()
    management_decisions: Annotated[
        tuple[ManagementRiskDecision, ...], Field(exclude_if=lambda value: not value)
    ] = ()
    management_executions: Annotated[
        tuple[ReferenceManagementExecution, ...], Field(exclude_if=lambda value: not value)
    ] = ()
    management_pending_cancels: Annotated[
        tuple[ProducedManagementIntent, ...], Field(exclude_if=lambda value: not value)
    ] = ()
<<<<<<< HEAD
    episode_source_missing: Annotated[
        tuple[str, ...], Field(exclude_if=lambda value: not value)
    ] = ()
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973


@dataclass(frozen=True, slots=True)
class GeneratedExecution:
    replay: ReplayResult
    generated: GeneratedDriverSnapshot


class GeneratedCaseDriver:
    """Actual generation; source states/accounts are private to each selected profile."""

    def __init__(  # noqa: PLR0913 -- Original independent registration, archive and allocation inputs.
        self,
        runner: BacktestRunner,
        definition: CodeRuleDefinition,
        version: RuleVersion,
        adaptation: AdaptationSet,
        manifest: DataManifest,
        bindings: GeneratedInputBindings,
        *,
        key: InstrumentKey,
        allocation: GeneratedAllocation,
        family_rule_spec: bytes,
        strategy: GeneratedStrategyBinding,
        episode_registration: EpisodeSourceRegistration | None = None,
        max_episode_source_bytes: int | None = None,
    ) -> None:
        validate_generated_registration(
            runner.job, definition, family_rule_spec=family_rule_spec, strategy=strategy
        )
        if (
            runner.finance is None
            or manifest.data_manifest_hash != runner.job.context.data_manifest_hash
            or definition.param_values != version.params
            or key != runner.finance.original.base.key
            or runner.facts.bar_capacity
            < (ATR_WINDOW_BARS + 1) * definition.timeframe.one_minute_bars
        ):
            raise ValueError(
                "generated execution retains its actual original job/finance/registration"
            )
        self.runner, self.definition, self.version, self.adaptation = (
            runner,
            definition,
            version,
            adaptation,
        )
        self.manifest, self.bindings, self.key, self.allocation = (
            manifest,
            bindings,
            key,
            allocation,
        )
        self.family_rule_spec, self.strategy = family_rule_spec, strategy
        self._episode_registration = episode_registration
        self._max_episode_source_bytes = max_episode_source_bytes
        self._epochs = {row.epoch_id: row for row in manifest.epochs}
        self._completed: tuple[KernelResult, ...] = ()
        self._consumed, self._case_count = 0, 0
        self._statistics_complete = True
        self._sources = {
            profile: RawPlanSource(
                runner.job,
                runner.clock,
                bar_capacity=runner.facts.bar_capacity,
                plans=(),
                contexts={},
                bindings=(NativeReferenceBinding(key, key.symbol, (definition.timeframe,)),),
                features=(),
                max_events=allocation.max_events,
                max_projections=allocation.max_projections,
                max_rule_observations=allocation.max_rule_observations,
                max_plans=allocation.max_plans,
                checkpoint=self._checkpoint,
                facts=runner.facts,
            )
            for profile in PROFILES
        }
        self._records: dict[Profile, dict[str, RuleRecord]] = {p: {} for p in PROFILES}
        self._last_setup: dict[Profile, int] = {}
        self._setup_by_plan: dict[tuple[Profile, str], Crp3Setup] = {}
        self._setups: list[tuple[Profile, Crp3Setup]] = []
        self._intents: list[tuple[Profile, ProducedPlanIntent]] = []
        self._pairs: dict[str, set[Profile]] = {}
        self._financial_seq = dict.fromkeys(PROFILES, 0)
        self._management_intents: list[ProducedManagementIntent] = []
        self._management_decisions: list[ManagementRiskDecision] = []
        self._management_seen: set[tuple[Profile, str, int, ManageReason, ManageAction]] = set()
        self._management_pending_cancels: list[ProducedManagementIntent] = []
<<<<<<< HEAD
        if episode_registration is not None and max_episode_source_bytes is not None:
            runner.finance.configure_episode_sources(max_episode_source_bytes, self._checkpoint)
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973

    def _checkpoint(self) -> None:
        self.runner.checkpoint(self._completed)

    @property
    def completed(self) -> tuple[KernelResult, ...]:
        """The exact completed original cases, also retained if input cleanup fails."""
        return self._completed

    def snapshot(self) -> GeneratedDriverSnapshot:
        return GeneratedDriverSnapshot(
            tuple((p, self._sources[p].snapshot()) for p in PROFILES),
            tuple((p, tuple(self._records[p].values())) for p in PROFILES),
            tuple(self._setups),
            tuple(self._intents),
            tuple(
                GeneratedDecisionPair(
                    key,
                    tuple(p for p in PROFILES if p in profiles),
                    tuple(p for p in PROFILES if p not in profiles),
                )
                for key, profiles in self._pairs.items()
            ),
            self._consumed,
            tuple(self._management_intents),
            tuple(self._management_decisions),
            tuple(
                item
                for profile in PROFILES
                for item in (
                    ()
                    if self.runner.finance is None
                    else self.runner.finance.management_executions(profile)
                )
            ),
            tuple(self._management_pending_cancels),
<<<<<<< HEAD
            ()
            if not self._intents
            else tuple(
                reason
                for reason, absent in (
                    (
                        "ORIGINAL_EPISODE_SOURCE_REGISTRATION_UNAVAILABLE",
                        self._episode_registration is None,
                    ),
                    (
                        "ORIGINAL_EPISODE_SOURCE_ALLOCATION_UNAVAILABLE",
                        self._max_episode_source_bytes is None,
                    ),
                )
                if absent
            ),
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        )

    def capture_at(
        self,
        profile: Profile,
        produced: ProducedPlanIntent,
        setup: Crp3Setup,
        *,
        pairing_ref: str | None,
    ) -> EpisodeDecisionSource | None:
        """Capture the actual completed setup/FIRE before current risk input can fail."""
        registration, finance = self._episode_registration, self.runner.finance
        if registration is None or self._max_episode_source_bytes is None:
            return None
        if finance is None:
            raise ValueError("original generated financial engines are missing")
        event = produced.fire.projection.raw_event
        if event.available_ns != self.runner.clock.now_utc_ns():
            raise ValueError("episode capture retains the actual current FIRE boundary")
        context = self.bindings.context_publication(event)
        try:
            risk = self.bindings.risk.at(
                produced.fire.projection.replay_boundary, event.available_ns
            )
        except RiskSourceUnavailableError:
            risk = None
        source = capture_episode_decision(
            registration,
            profile,
            produced,
            setup,
            context_publication=context,
            risk=risk,
            pairing_ref=pairing_ref,
            max_source_bytes=finance.remaining_episode_source_bytes(),
            checkpoint=self._checkpoint,
        )
        finance.retain_episode_decision(source)
        if risk is not None:
            finance.capture_report_decision(
                profile,
                produced.intent,
                risk,
                boundary=produced.fire.projection.replay_boundary,
                query_utc_ns=event.available_ns,
            )
        return source

    def _position(self, profile: Profile, event: ReplayEvent) -> ReferenceProfilePosition:
        finance = self.runner.finance
        if finance is None:
            raise ValueError("original generated financial engines are missing")
        position = finance.position(profile)
        if position.at_ns != event.available_ns or position.key != self.key:
            raise ValueError("profile position is its actual current original financial state")
        return position

    def _flat(self, profile: Profile, event: ReplayEvent) -> OriginalFeatureAtBoundary:
        seq = self._financial_seq[profile]
        self._financial_seq[profile] += 1
        finance = self.runner.finance
        if finance is None:
            raise ValueError("original generated financial engines are missing")
        return profile_position_publication(
            finance,
            profile,
            event,
            reference_symbol=self.key.symbol,
            sequence=seq,
        )

    def _setup(self, profile: Profile, event: ReplayEvent) -> tuple[GeneratedPlanFire, ...]:
        if (
            not isinstance(event, BarClosed)
            or event.key != self.key
            or event.candle.kind is not CandleKind.TRADE
        ):
            return ()
        bars = self.runner.facts.stamped_candles(
            self.key, CandleKind.TRADE, self.definition.timeframe, 1, event.available_ns
        )
        if not bars or self._last_setup.get(profile) == bars[-1].candle.open_time_ms:
            return ()
        self._last_setup[profile] = bars[-1].candle.open_time_ms
        self._checkpoint()
        if len(self._setups) >= self.allocation.max_setups:
            raise ValueError("generated setups reached their independently admitted allocation")
        position = self._position(profile, event)
        original = self.bindings.setup_inputs(profile, event, bars[-1].candle, position)
        self._checkpoint()
        setup = compose_crp3_plan(
            self.definition,
            self.version,
            key=self.key,
            facts=self.runner.facts,
            clock=self.runner.clock,
            origin_id=original.origin_id,
            cell=original.cell,
            family=original.family,
            cluster=original.cluster,
            valid_until_ms=original.valid_until_ms,
            params=original.context.params,
        )
        self._setups.append((profile, setup))
        self._checkpoint()
        if setup.request is None:
            return ()
        records = self._records[profile]
        prepared = prepare_rule(
            setup.request,
            manifest=self.adaptation,
            now_exch_ms=event.available_ns // NS_PER_MS,
            registrations=self.definition.param_specs,
            existing=records.get(setup.request.origin_id),
            records=tuple(records.values()),
            max_records=self.allocation.max_plans,
        )
        if prepared.stored is not None:
            records[prepared.stored.request.origin_id] = prepared.stored
        self._checkpoint()
        if isinstance(prepared.result, RuleRefusal):
            return ()
        record, source = prepared.result, self._sources[profile]
        if record.admitted.plan_id in source.contexts:
            return ()
        fires = source.add_prepared_rule(
            PreparedCrp3Binding(
                self.key,
                record,
                Crp3RuleSpec(
                    plan=record.admitted.spec,
                    version=self.version,
                    registration=next(
                        spec for spec in self.definition.param_specs if spec.name == K_F
                    ),
                    timeframe=self.definition.timeframe,
                    tick=self._tick(),
                ),
            ),
            original.context,
        )
        self._setup_by_plan[profile, record.admitted.plan_id] = setup
        self._checkpoint()
        return fires

    def _tick(self) -> Decimal:
        filters = self.runner.facts.filters(self.key)
        if filters is None or filters.snapshot.filters.tick_size is None:
            raise ValueError("actual original price tick is missing")
        return Decimal(filters.snapshot.filters.tick_size)

    def _management_decision(
        self, original: ProducedManagementIntent, event: ReplayEvent
    ) -> ManagementRiskDecision:
        self._checkpoint()
        if self._case_count >= self.allocation.max_cases:
            raise ValueError("generated cases reached their independently admitted allocation")
        self._case_count += 1
        decision = evaluate_management(
            original,
            self.bindings.risk,
            self.runner,
            event,
            completed=self._completed,
        )
        self._management_decisions.append(decision)
        finance = self.runner.finance
        if finance is None:
            raise ValueError("original generated financial engines are missing")
        finance.retain_management_decision(decision)
        return decision

    def _cancel_management_entries(self, profile: Profile, event: ReplayEvent) -> None:
        finance = self.runner.finance
        if finance is None:
            raise ValueError("original generated financial engines are missing")
        if finance.working_management_orders(profile):
            return
        for original in tuple(self._management_pending_cancels):
            if original.state.profile is not profile:
                continue
            # The original positive view was consumed before closing. P4 now
            # reads this world's actual working entry, including after flat;
            # no held position or new positive view is manufactured.
            decision = self._management_decision(original, event)
            if decision.answer.verdict.decision is VerdictDecision.REJECTED:
                self._management_pending_cancels.remove(original)
                self._checkpoint()
                continue
            self._checkpoint()
            request = finance.management_entry_cancel(decision)
            finance.apply_management(decision, request, checkpoint=self._checkpoint)
            self._management_pending_cancels.remove(original)
            self._checkpoint()

    def manage_at(self, profile: Profile, event: ReplayEvent) -> None:
        """Consume original held-entry exits at this actual replay boundary."""
        self._checkpoint()
        finance = self.runner.finance
        if finance is None:
            raise ValueError("original generated financial engines are missing")
        if finance.working_management_orders(profile):
            return
        self._cancel_management_entries(profile, event)
        state = finance.management_state(profile)
        if state is None:
            return
        plan_id = state.entry.intent.plan_id
        economic = None if plan_id is None else self.bindings.economics_for(profile, plan_id)
        if economic is None:
            raise ValueError("ORIGINAL_HELD_ENTRY_EXIT_ECONOMICS_UNAVAILABLE")
        observation = economic.exit_condition.observe(
            facts=self.runner.facts,
            clock=self.runner.clock,
            initial_fill_ref=state.first_fill_sha256,
            initial_fill_ns=state.first_fill.utc_ns,
        )
        produced = management_intents_of_exit(state, observation, trigger_ref=event.digest())
        closing: list[ProducedManagementIntent] = []
        retained: list[ProducedManagementIntent] = []
        for original in produced:
            occurrence = (
                profile,
                state.entry_order_id,
                state.state_ver,
                original.step.reason,
                original.step.action,
            )
            if occurrence in self._management_seen:
                continue
            self._management_seen.add(occurrence)
            self._management_intents.append(original)
            retained.append(original)
            if original.step.action is ManageAction.CANCEL_ENTRY:
                self._management_pending_cancels.append(original)
            else:
                closing.append(original)
        finance.retain_management_intents(tuple(retained))
        self._checkpoint()
        for original in closing:
            decision = self._management_decision(original, event)
            self._checkpoint()
            if decision.answer.verdict.decision is VerdictDecision.REJECTED:
                continue
            request = finance.management_order(decision)
            finance.apply_management(decision, request, checkpoint=self._checkpoint)
        self._cancel_management_entries(profile, event)

    def _profile(self, profile: Profile, event: ReplayEvent) -> None:
        source, position = self._sources[profile], self._position(profile, event)
        for bound in source.prepared_rules:
            plan = bound.record.admitted
            current = self.bindings.context(profile, plan, event, position)
            source.refresh_context(plan.plan_id, current)
        publications = self.bindings.publications(profile, event, position)
        if any(
            isinstance(row.event, GuardUpdate) and row.event.guard is GuardName.FLAT
            for row in publications
        ):
            raise ValueError("generated G3 comes only from this actual profile account")
        fires = source.step(event, publications=(*publications, self._flat(profile, event)))
        fires = (*fires, *self._setup(profile, event))
        for fire in fires:
            self._checkpoint()
            if self._case_count >= self.allocation.max_cases:
                raise ValueError("generated cases reached their independently admitted allocation")
            self._case_count += 1
            position = self._position(profile, event)
            virtual = source.contexts[fire.plan.plan_id].virtual_rule_authority
            if virtual is None:
                raise ValueError("actual original registered BACKTEST grant is missing")
            setup = self._setup_by_plan[profile, fire.plan.plan_id]
            seed = self.bindings.seed(profile, fire, position, setup=setup)
            self._checkpoint()
            ids = self.bindings.ids(profile, fire)
            self._checkpoint()
            produced = produce_generated_intent(
                source,
                fire,
                definition=self.definition,
                family_rule_spec=self.family_rule_spec,
                strategy=self.strategy,
                authority=virtual.authority,
                seed=seed,
                ids=ids,
            )
            self._intents.append((profile, produced))
            if setup.candle is None or setup.available_ns is None:
                raise ValueError("the completed FIRE retains its original setup operands")
            pair = content_hash(
                (
                    source.job_sha256,
                    setup.definition_sha256,
                    self.key.text,
                    setup.candle.open_time_ms,
                    setup.available_ns,
                    fire.projection.replay_boundary,
                    fire.occurrence,
                )
            )
            profiles = self._pairs.setdefault(pair, set())
            if profile in profiles:
                raise ValueError("one actual generated occurrence per profile and pairing key")
            profiles.add(profile)
            self.capture_at(profile, produced, setup, pairing_ref=pair)
            self._checkpoint()
            facts = self.bindings.kernel(profile, produced, position)
            self._checkpoint()
            case = address_generated_intent(source, produced, facts)
            self._statistics_complete &= facts.statistics is not None
            result = self.runner.execute_profile_case(event, case, profile, self._completed)
            self._completed = (*self._completed, result)
            self._checkpoint()

    def _execute_checked(self, streams: Sequence[Iterable[ReplayEvent]]) -> GeneratedExecution:
        self.runner.begin_generated()
        events = iter(ReplayLoop(streams, self.runner.clock))
        while True:
            self._checkpoint()
            try:
                event = next(events)
            except StopIteration:
                break
            self._checkpoint()
            if self._consumed >= self.allocation.max_events:
                raise ValueError("generated raw events reached their admitted allocation")
            epoch = self._epochs.get(event.epoch_id)
            if (
                epoch is None
                or epoch.key != event.key
                or epoch.family is not event.family
                or not epoch.listed_at(event.exchange_ns)
            ):
                raise ValueError("generated event retains its actual registered manifest epoch")
            self.runner.ingest_replay_event(event, self._completed)
            self._consumed += 1
            for profile in PROFILES:
                self._checkpoint()
                self.manage_at(profile, event)
                self._checkpoint()
                self._profile(profile, event)
        self._checkpoint()
        for source in self._sources.values():
            source.finish()
        finance = self.runner.finance
        if finance is None:
            raise ValueError("original generated financial engines are missing")
        finance.finish()
        self._checkpoint()
        bindings = tuple(
            binding
            for binding in RunnerBinding
            if binding is not RunnerBinding.BOOK_RANKING
            and not (binding is RunnerBinding.PLAN_TO_INTENT and self._intents)
            and not (
                binding is RunnerBinding.REPLAY_STATISTICS
                and self._completed
                and self._statistics_complete
            )
        )
        return GeneratedExecution(
            ReplayResult(self._completed, self._consumed, bindings, finance.snapshots()),
            self.snapshot(),
        )

    def _error_completed(self, partial: tuple[KernelResult, ...]) -> tuple[KernelResult, ...]:
        # Shared checkpoints already include the prior prefix; per-case failures
        # carry only their own just-completed results. Preserve either exactly once.
        return completed_with_prefix(self._completed, partial)

    def execute(self, streams: Sequence[Iterable[ReplayEvent]]) -> GeneratedExecution:
        """Keep actual completed outputs and independent source prefixes on every error."""
        try:
            return self._execute_checked(streams)
        except (RunnerDeadlineError, RunnerCancelledError) as error:
            raise type(error)(
                self._error_completed(error.completed),
                finance=error.finance,
                generated=self.snapshot(),
            ) from error
        except RunnerExecutionError as error:
            raise RunnerExecutionError(
                self._error_completed(error.completed),
                None,
                error.cause,
                finance=error.finance,
                generated=self.snapshot(),
            ) from error.cause
        except Exception as error:
            raise RunnerExecutionError(
                self._completed,
                None,
                error,
                finance=() if self.runner.finance is None else self.runner.finance.snapshots(),
                generated=self.snapshot(),
            ) from error
