"""Copy actual closed financial sources into the original L0 document and RunSeal row.

No PnL/R calculation, ledger, report metric or Core trade record is produced here.
The original finite lifecycle, accepted entry and native snapshot must join before
the shared deterministic trade-reference formula is used. Its string is DATA;
original missing bindings remain present, including any native trade-custody gap.
"""

from dataclasses import asdict, dataclass

from pydantic import TypeAdapter

from trader_domain.lab_financial_document import (
    FinancialEpisodeFill,
    FinancialEpisodeFunding,
    FinancialEpisodeMissing,
    LabFinancialEpisodeDocument,
)
from trader_domain.lab_records import FinancialEpisodeRecord
from trader_domain.lab_spec import JobSpec, RegistrationSource
from trader_domain.native_wire import native_wire
from trader_domain.replay_events import event_order_key
from trader_domain.risk_intent import trade_ref_of_intent
from trader_domain.risk_records import content_hash
from trader_domain.venue_content import core_content
from trader_domain.venue_core import CoreFill, CoreIncome
<<<<<<< HEAD
from trader_lab.finance import (
    ReferenceEpisodeCaptureSource,
    ReferenceEpisodeManagementSource,
    ReferenceFinanceSnapshot,
)
=======
from trader_lab.finance import ReferenceEpisodeManagementSource, ReferenceFinanceSnapshot
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from trader_lab.lifecycle import BoundReferenceClosureCandidate, reference_lifecycle_prefix
from trader_lab.report_marks import ReportDecisionMark


@dataclass(frozen=True, slots=True)
class FinancialEpisodeReferences:
    """Actual nullable source/registration facts, never inferred from BASE/STRESS."""

    registration_source: RegistrationSource | None
    paired_result_ref: str | None
    registered_pair_ref: str | None
    registered_pair_role_ref: str | None
    matched_stratum_ref: str | None
    cluster_ref: str | None
    dependence_lags: int | None
    cost_policy_ref: str | None
    source_ref: str | None
    source_sha256: str | None

    def missing_facts(self) -> tuple[FinancialEpisodeMissing, ...]:
        # Fee/funding references come from the original non-null VenueProfile;
        # trade_ref comes only after the actual closed native-entry join below.
        facts = (
            (FinancialEpisodeMissing.REGISTRATION_SOURCE, self.registration_source),
            (FinancialEpisodeMissing.PAIRED_RESULT_REFERENCE, self.paired_result_ref),
            (FinancialEpisodeMissing.REGISTERED_PAIR_REFERENCE, self.registered_pair_ref),
            (FinancialEpisodeMissing.REGISTERED_PAIR_ROLE_REFERENCE, self.registered_pair_role_ref),
            (FinancialEpisodeMissing.MATCHED_STRATUM_REFERENCE, self.matched_stratum_ref),
            (FinancialEpisodeMissing.CLUSTER_REFERENCE, self.cluster_ref),
            (FinancialEpisodeMissing.DEPENDENCE_LAGS, self.dependence_lags),
            (FinancialEpisodeMissing.COST_POLICY_REFERENCE, self.cost_policy_ref),
            (FinancialEpisodeMissing.SOURCE_REFERENCE, self.source_ref),
            (FinancialEpisodeMissing.SOURCE_SHA256, self.source_sha256),
        )
        return tuple(reason for reason, value in facts if value is None)


def _require_closure(
    job: JobSpec, closure: BoundReferenceClosureCandidate, snapshot: ReferenceFinanceSnapshot
) -> None:
    risk, source, profile = closure.original_risk, closure.source, snapshot.engine.profile
    policy = profile.external_match or profile.maker_queue
    if (
        risk.original.job_sha256 != job.digest()
        or risk.original.profile is not snapshot.profile
        or policy is None
        or policy.profile != snapshot.profile.value
        or risk.engine_profile_ref != profile.profile_id
        or risk.snapshot_sha256 != content_hash(core_content(snapshot.engine))
        or risk.original.key != profile.key
        or risk.original.settlement_asset != profile.margin_asset
        or risk.order_id != source.entry_order_id
        or risk.original.intent_id != source.accepted.intent.intent_id
        or risk.original.intent_sha256 != content_hash(source.accepted.intent)
    ):
        raise ValueError("financial episode requires its original job/profile/entry/snapshot join")
    if source not in reference_lifecycle_prefix(snapshot).closed:
        raise ValueError("financial episode requires an actual closed native lifecycle prefix")


def _fill(index: int, original: CoreFill) -> FinancialEpisodeFill:
    return FinancialEpisodeFill(
        source_fill_index=index,
        fill_sha256=content_hash(core_content(original)),
        order_id=original.order_id,
        exchange_ns=original.utc_ns,
        quantity=original.quantity,
        price=original.price,
        maker=original.maker,
        commission=original.commission,
        realized_pnl=original.realized_pnl,
    )


def _funding(index: int, original: CoreIncome) -> FinancialEpisodeFunding:
    return FinancialEpisodeFunding(
        source_income_index=index,
        income_sha256=content_hash(asdict(original)),
        transaction_id=original.transaction_id,
        exchange_ns=original.utc_ns,
        amount=original.amount,
        income_type=original.income_type,
    )


def financial_management_source(
    job: JobSpec, closure: BoundReferenceClosureCandidate, snapshot: ReferenceFinanceSnapshot
) -> ReferenceEpisodeManagementSource | None:
    """Copy this original entry's actual source, including no-fill/error/cancel records."""
    _require_closure(job, closure, snapshot)
    source = closure.source
    states = tuple(
        row
        for row in snapshot.management_states
        if row.job_sha256 == job.digest()
        and row.profile is snapshot.profile
        and row.entry == source.accepted
        and row.entry_order_id == source.entry_order_id
    )
    if not states:
        return None
    executions = tuple(
        row for row in snapshot.management_executions if row.decision.produced.state in states
    )
    decisions = tuple(row for row in snapshot.management_decisions if row.produced.state in states)
    exit_orders = {snapshot.engine.fills[index].order_id for index in source.exit_fill_indices}
    native_orders = {row.order_id: row for row in snapshot.engine.orders}
    for execution in executions:
        # A submitted row remains its original immutable NEW/partial snapshot.
        # Classification uses the actual later native outcome without replacing
        # that source or applying any fill before its original matching boundary.
        native = (
            None
            if execution.native_order is None
            else native_orders.get(execution.native_order.order_id)
        )
        if (
            execution.error_type is None
            and native is not None
            and native.request.reduce_only
            and native.fills
            and native.order_id not in exit_orders
        ):
            raise ValueError("original successful management close joins its actual episode exits")
    algos = tuple(
        row
        for row in snapshot.engine.algos
        if row.request.key == source.accepted.intent.instrument_key
        and row.request.dispatch_key.intent_id == source.accepted.intent.intent_id
    )
    identities = {
        source.entry_order_id,
        *exit_orders,
        *(row.native_order.order_id for row in executions if row.native_order is not None),
        *(row.child_order_id for row in algos if row.child_order_id is not None),
    }
    orders = tuple(row for row in snapshot.engine.orders if row.order_id in identities)
    decision_boundaries = {event_order_key(row.event) for row in decisions}
    last = max(
        source.last_boundary,
        *(row.boundary_index for row in states),
        *(row.boundary_index for row in executions),
        *(
            index
            for index, row in enumerate(snapshot.boundaries)
            if row.source_event_key in decision_boundaries
        ),
    )
    return ReferenceEpisodeManagementSource(
        states,
        executions,
        tuple(
            (index, row)
            for index, row in enumerate(snapshot.boundaries)
            if source.first_boundary <= index <= last
        ),
        orders,
        algos,
        tuple(row for row in snapshot.management_prepared if row.state in states),
        decisions,
    )


<<<<<<< HEAD
def _episode_capture_source(
    job: JobSpec, closure: BoundReferenceClosureCandidate, snapshot: ReferenceFinanceSnapshot
) -> ReferenceEpisodeCaptureSource | None:
    source = closure.source
    decisions = tuple(
        row
        for row in snapshot.episode_decisions
        if row.registration.job == job
        and row.registration.batch_id == closure.original_risk.original.batch_id
        and row.profile is snapshot.profile
        and row.intent == source.accepted.intent
    )
    if not decisions:
        return None
    intent_ids = {
        source.accepted.intent.intent_id,
        *(
            row.produced.intent.intent_id
            for row in snapshot.management_decisions
            if row.produced.state.entry == source.accepted
            and row.produced.state.entry_order_id == source.entry_order_id
        ),
    }
    order_ids = {
        source.entry_order_id,
        *(snapshot.engine.fills[index].order_id for index in source.exit_fill_indices),
    }
    return ReferenceEpisodeCaptureSource(
        decisions,
        tuple(
            row
            for row in snapshot.episode_entries
            if row.decision in decisions and row.native_order_id == source.entry_order_id
        ),
        tuple(
            row
            for row in snapshot.report_marks
            if row.profile is snapshot.profile
            and (
                row.intent.intent_id in intent_ids
                if isinstance(row, ReportDecisionMark)
                else row.order_id in order_ids
            )
        ),
    )


def financial_episode_capture_source(
    job: JobSpec, closure: BoundReferenceClosureCandidate, snapshot: ReferenceFinanceSnapshot
) -> ReferenceEpisodeCaptureSource | None:
    """Copy only the actual job/profile/entry's original captured native source prefixes."""
    _require_closure(job, closure, snapshot)
    return _episode_capture_source(job, closure, snapshot)


=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
def financial_episode_document(
    job: JobSpec,
    closure: BoundReferenceClosureCandidate,
    snapshot: ReferenceFinanceSnapshot,
    references: FinancialEpisodeReferences,
) -> LabFinancialEpisodeDocument:
    """Copy the existing candidate's exact financial outputs; missing metadata stays missing."""
    management = financial_management_source(job, closure, snapshot)
<<<<<<< HEAD
    episode = _episode_capture_source(job, closure, snapshot)
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    source, profile = closure.source, snapshot.engine.profile
    ending_wallet = source.ending_wallet
    if ending_wallet is None:
        raise ValueError("a closed financial episode retains its original ending wallet")
    return LabFinancialEpisodeDocument(
        schema_version=1,
        kind="LAB_CLOSED_FINANCIAL_EPISODE",
        job=job,
        batch_id=closure.original_risk.original.batch_id,
        profile=snapshot.profile,
        registration_source=references.registration_source,
        original_risk=closure.original_risk,
        entry_quantity=source.entry_quantity,
        exit_quantity=source.exit_quantity,
        native_cash_change=closure.native_cash_change,
        net_r=closure.net_r,
        cash_settlement_currency=profile.margin_asset,
        commission_asset=profile.commission_asset,
        trade_ref=trade_ref_of_intent(source.accepted.intent),
        first_boundary=source.first_boundary,
        last_boundary=source.last_boundary,
        entry_fill_indices=source.entry_fill_indices,
        exit_fill_indices=source.exit_fill_indices,
        funding_indices=source.funding_indices,
        fills=tuple(
            _fill(index, snapshot.engine.fills[index])
            for index in sorted((*source.entry_fill_indices, *source.exit_fill_indices))
        ),
        funding=tuple(
            _funding(index, snapshot.engine.income[index]) for index in source.funding_indices
        ),
        opening_wallet=source.opening_wallet,
        ending_wallet=ending_wallet,
        paired_result_ref=references.paired_result_ref,
        registered_pair_ref=references.registered_pair_ref,
        registered_pair_role_ref=references.registered_pair_role_ref,
        matched_stratum_ref=references.matched_stratum_ref,
        cluster_ref=references.cluster_ref,
        dependence_lags=references.dependence_lags,
        fee_source_ref=profile.fee_source,
        funding_source_ref=profile.funding_source,
        cost_policy_ref=references.cost_policy_ref,
        source_ref=references.source_ref,
        source_sha256=references.source_sha256,
        missing_bindings=closure.missing_bindings,
        missing_facts=references.missing_facts(),
        management_source_wire=None
        if management is None
        else native_wire(TypeAdapter(ReferenceEpisodeManagementSource), management),
<<<<<<< HEAD
        episode_source_wire=None
        if episode is None
        else native_wire(TypeAdapter(ReferenceEpisodeCaptureSource), episode),
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    )


def financial_episode_record(
    document: LabFinancialEpisodeDocument, *, sequence: int
) -> FinancialEpisodeRecord:
    """Put actual document DATA on the existing result envelope; no success row is added."""
    job = document.job
    return FinancialEpisodeRecord(
        experiment_ref=job.experiment.experiment_ref,
        trial_ref=job.trial_ref,
        sequence=sequence,
        context=job.context,
        document=document,
    )
