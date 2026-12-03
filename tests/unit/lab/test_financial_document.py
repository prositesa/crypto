"""Actual public finance closures become sealed DATA, never completed reports or custody.

All replay inputs/registration references here are explicitly synthetic fixtures;
the native rows and accepted decisions are produced by the original public path.
"""

from dataclasses import asdict, replace
from decimal import Decimal

import pytest

from tests.unit.lab.test_reference_finance import finance_case, next_case, runner
from tests.unit.lab.test_reference_lifecycle import closed_source
from trader_domain.canonical_json import canonical_bytes
from trader_domain.lab_bundle import JobBundle, decode_bundle
from trader_domain.lab_financial_document import FinancialEpisodeMissing
from trader_domain.lab_ledger import (
    GridPoint,
    IngestCode,
    Registration,
    TrialDelivery,
    ingest_verdict,
)
from trader_domain.lab_records import FinancialEpisodeRecord, RunSeal, parse_record
from trader_domain.lab_spec import JobSpec, RegistrationSource, RunManifest
from trader_domain.latency_model import Profile
from trader_domain.replay_events import event_order_key
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import trade_ref_of_intent
from trader_domain.risk_records import content_hash
from trader_domain.venue_content import core_content
from trader_domain.venue_core import LiquidityLevel, MarketFrame
from trader_lab.finance import ReferenceBook, ReferenceFinanceSnapshot
from trader_lab.financial_document import (
    FinancialEpisodeReferences,
    financial_episode_document,
    financial_episode_record,
)
from trader_lab.lifecycle import (
    BoundReferenceClosureCandidate,
    bind_reference_closure_candidate,
    reference_lifecycle_prefix,
)
from trader_lab.runner import AddressedCase

D = Decimal
BATCH = content_hash("synthetic independently registered financial-document batch")


def references() -> FinancialEpisodeReferences:
    return FinancialEpisodeReferences(
        registration_source=None,
        paired_result_ref=None,
        registered_pair_ref=None,
        registered_pair_role_ref=None,
        matched_stratum_ref=None,
        cluster_ref=None,
        dependence_lags=None,
        cost_policy_ref=None,
        source_ref=None,
        source_sha256=None,
    )


def closure(
    job: JobSpec, instrument: InstrumentRiskSpec, snapshot: ReferenceFinanceSnapshot, index: int = 0
) -> BoundReferenceClosureCandidate:
    source = reference_lifecycle_prefix(snapshot).closed[index]
    result = bind_reference_closure_candidate(
        source, snapshot, job=job, batch_id=BATCH, instrument=instrument
    )
    assert result is not None
    return result


def test_actual_original_closure_values_and_global_native_rows_are_copied_verbatim() -> None:
    job, instrument, snapshots = closed_source()
    for snapshot in snapshots:
        original = closure(job, instrument, snapshot)
        document = financial_episode_document(job, original, snapshot, references())
        assert document.original_risk == original.original_risk
        assert document.native_cash_change == original.native_cash_change
        assert document.net_r == original.net_r
        assert document.entry_quantity == original.source.entry_quantity
        assert document.exit_quantity == original.source.exit_quantity
        assert document.opening_wallet == original.source.opening_wallet
        assert document.ending_wallet == original.source.ending_wallet
        assert document.missing_bindings == original.missing_bindings
        assert "NATIVE_TRADE_REFERENCE_MISSING" in document.missing_bindings
        assert document.trade_ref == trade_ref_of_intent(original.source.accepted.intent)
        profile = snapshot.engine.profile
        assert document.cash_settlement_currency == profile.margin_asset
        assert document.commission_asset == profile.commission_asset
        assert document.fee_source_ref == profile.fee_source
        assert document.funding_source_ref == profile.funding_source
        assert document.paired_result_ref is None
        assert document.registered_pair_role_ref is None  # BASE/STRESS supplies no pair role.
        assert FinancialEpisodeMissing.REGISTERED_PAIR_ROLE_REFERENCE in document.missing_facts
        assert FinancialEpisodeMissing.MATCHED_STRATUM_REFERENCE in document.missing_facts
        for row in document.fills:
            native = snapshot.engine.fills[row.source_fill_index]
            assert row.fill_sha256 == content_hash(core_content(native))
            assert (row.order_id, row.exchange_ns, row.quantity, row.price) == (
                native.order_id,
                native.utc_ns,
                native.quantity,
                native.price,
            )
            assert (row.commission, row.realized_pnl) == (native.commission, native.realized_pnl)
        for income_row in document.funding:
            native_income = snapshot.engine.income[income_row.source_income_index]
            assert income_row.income_sha256 == content_hash(asdict(native_income))
            assert (
                income_row.transaction_id,
                income_row.exchange_ns,
                income_row.amount,
                income_row.income_type,
            ) == (
                native_income.transaction_id,
                native_income.utc_ns,
                native_income.amount,
                native_income.income_type,
            )


def test_actual_pair_metadata_is_explicit_and_is_not_derived_from_profile() -> None:
    job, instrument, snapshots = closed_source()
    registration_wire = canonical_bytes({"synthetic_original_registration": job.digest()})
    actual = replace(
        references(),
        registration_source=RegistrationSource(
            kind="synthetic-fixture-registration",
            ref="original-fixture-registration",
            document_json=registration_wire.decode("ascii"),
            sha256=content_hash({"synthetic_original_registration": job.digest()}),
        ),
        paired_result_ref="original-synthetic-paired-result",
        registered_pair_ref="original-synthetic-registered-pair",
        registered_pair_role_ref="original-synthetic-variant-role",
        matched_stratum_ref="original-synthetic-stratum",
        cluster_ref="original-synthetic-cluster",
        dependence_lags=0,
        cost_policy_ref="original-synthetic-cost-policy",
        source_ref="original-synthetic-source",
        source_sha256=content_hash("original-synthetic-source-content"),
    )
    for snapshot in snapshots:
        document = financial_episode_document(
            job, closure(job, instrument, snapshot), snapshot, actual
        )
        assert document.registration_source == actual.registration_source
        assert document.registered_pair_role_ref == actual.registered_pair_role_ref
        assert document.matched_stratum_ref == actual.matched_stratum_ref
        assert document.source_sha256 == actual.source_sha256
        assert document.missing_facts == ()


def test_original_profile_and_admitted_lifecycle_are_required_without_cross_pairing() -> None:
    job, instrument, snapshots = closed_source()
    base, stress = snapshots
    assert base.profile is Profile.BASE
    assert stress.profile is Profile.STRESS
    original = closure(job, instrument, base)
    with pytest.raises(ValueError, match="job/profile/entry/snapshot"):
        financial_episode_document(job, original, stress, references())
    # A genuine legacy snapshot can lack the admitted financial source history.
    unbound = replace(base, boundaries=(), boundary_limit=None)
    with pytest.raises(ValueError, match="closed native lifecycle prefix"):
        financial_episode_document(job, original, unbound, references())


def test_original_document_roundtrips_in_bundle_and_seal_without_a_completed_report() -> None:
    job, instrument, snapshots = closed_source()
    rows = tuple(
        financial_episode_record(
            financial_episode_document(
                job, closure(job, instrument, snapshot), snapshot, references()
            ),
            sequence=index,
        )
        for index, snapshot in enumerate(snapshots)
    )
    bundle = JobBundle.build(job, rows)
    raw = b"".join(bundle.lines())
    assert decode_bundle(raw, max_bytes=len(raw), max_records=len(rows)) == bundle
    for row in rows:
        assert isinstance(row, FinancialEpisodeRecord)
        assert parse_record(row.canonical_bytes()) == row
        row.require_job(job)
    manifest = RunManifest.for_job(job)
    first = RunSeal.build(job, manifest, (rows[0],))
    other_profile = rows[1].model_copy(update={"sequence": rows[0].sequence})
    assert not first.verify(job, manifest, (other_profile,))
    registration = Registration(
        experiment=job.experiment,
        grid=(GridPoint(trial_ref=job.trial_ref, parameters_sha256=job.parameters_sha256),),
    )
    delivery = TrialDelivery(job=job, manifest=manifest, records=rows, seal=bundle.seal)
    assert ingest_verdict(registration, delivery) is IngestCode.TRIAL_COUNT_MISMATCH
    other_job = job.model_copy(
        update={"parameters_sha256": content_hash("other original parameters")}
    )
    with pytest.raises(ValueError, match="document belongs to the exact sealed job"):
        rows[0].require_job(other_job)


def two_closed_sources() -> tuple[
    JobSpec, InstrumentRiskSpec, tuple[ReferenceFinanceSnapshot, ...]
]:
    job, first, operands, finance = finance_case()
    assert operands.limits is not None
    job = job.model_copy(
        update={
            "context": job.context.model_copy(
                update={"limit_set_hash": operands.limits.content_hash}
            )
        }
    )
    stop_event, _ = next_case(first, operands)
    second, second_operands = next_case(stop_event, operands)
    last, _ = next_case(second, second_operands)
    assert operands.intent.protection is not None
    assert operands.intent.protection.stop is not None
    stop, tick = D(operands.intent.protection.stop.trigger_price), finance.base.price_tick
    original_book = finance.books[0].frame
    books = list(finance.books)
    for index, event in enumerate((stop_event, second, last), 2):
        frame = (
            replace(original_book, sequence=index, utc_ns=event.available_ns)
            if event is second
            else MarketFrame(
                index,
                event.available_ns,
                stop - tick,
                stop - tick,
                (LiquidityLevel(stop - 2 * tick, D(1)),),
                (LiquidityLevel(stop, D(1)),),
            )
        )
        books.append(ReferenceBook(event_order_key(event), frame, 499 + index))
    result = runner(job, operands, replace(finance, books=tuple(books))).replay(
        ((first, stop_event, second, last),),
        (
            AddressedCase(event_order_key(first), operands),
            AddressedCase(event_order_key(second), second_operands),
        ),
    )
    return job, operands.inputs.instruments[0], result.financial


def test_later_actual_episode_keeps_global_ledger_indices_separate_from_order_ordinals() -> None:
    job, instrument, snapshots = two_closed_sources()
    for snapshot in snapshots:
        prefix = reference_lifecycle_prefix(snapshot)
        assert not prefix.issues
        assert len(prefix.closed) == 2
        original = closure(job, instrument, snapshot, 1)
        document = financial_episode_document(job, original, snapshot, references())
        assert document.entry_fill_indices[0] > 0
        assert document.original_risk.entry_fills[0].fill_index == 0
        entry = next(
            row for row in document.fills if row.order_id == original.source.entry_order_id
        )
        assert entry.source_fill_index == document.entry_fill_indices[0]
        assert entry.fill_sha256 == document.original_risk.entry_fills[0].fill_sha256
