"""External study DATA bindings on explicitly synthetic native mathematical inputs.

The original shortfall/statistical kernels form these numerical operands. They
are not a FIRE, approved order, native capture, eligible report or extra trial.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.lab.test_retune_measurements import case, measure, ordinary_case
from trader.store.repos.lab import RegisteredBatch as StoreRegisteredBatch
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_batch import RegisteredBatch
from trader_domain.lab_bundle import decode_bundle
from trader_domain.lab_ledger import FailedTrial
from trader_domain.lab_result_document import FailedOutcomeBinding, SealedOutcomeBinding
from trader_domain.lab_study_measurements import (
    CompiledShortfallSource,
    RetuneBootstrapPolicy,
    RetuneMeasurementError,
    RetuneReplayCoverage,
    StudyCandidateInput,
    StudyCandidateMeasurement,
    StudyEpisodeRef,
    StudyFoldGroupInput,
    StudyMeasurementAllocation,
    StudyMeasurementInput,
    StudyMeasurementSpec,
    StudyMeasurementsProjection,
    StudyPairedInput,
    StudyPairInput,
    StudySealedJobInput,
    StudySourceUnavailable,
    build_study_measurement_delivery,
    decode_study_measurement_delivery,
    decode_study_measurement_input,
    decode_study_measurement_spec,
)
from trader_lab import retune_measurements as numerical
from trader_lab.report_source import ReportShortfallSource

if TYPE_CHECKING:
    from tests.unit.lab.test_retune_measurements import Case
    from trader_lab.retune_measurements import RetuneEpisodeSources

EXTERNAL_BYTES = 8 * 1024 * 1024
D = Decimal


def admitted_allocation(**limits: int) -> StudyMeasurementAllocation:
    """Independent engineering units, never inferred from an observed payload."""
    allocation = StudyMeasurementAllocation(
        max_bundle_bytes=1_048_576,
        max_total_bundle_bytes=4_194_304,
        max_records_per_bundle=64,
        max_total_records=256,
        max_finance_wire_bytes=4_194_304,
        max_total_finance_wire_bytes=8_388_608,
        max_total_finance_snapshots=8,
        max_episode_references=4096,
        max_fold_cells=4096,
        max_cpcv_paths=128,
        max_shortfall_source_bytes=16_777_216,
        max_bootstrap_draws=256,
        max_resampled_points=65_536,
        max_projection_bytes=8_388_608,
    )
    return StudyMeasurementAllocation.model_validate(allocation.model_dump() | limits)


def episode_ref(row: RetuneEpisodeSources) -> StudyEpisodeRef:
    return StudyEpisodeRef(job=row.record.document.job.digest(), sequence=row.record.sequence)


def study_inputs(
    value: Case | None = None,
    *,
    allocation: StudyMeasurementAllocation | None = None,
    finance_wire: str | None = None,
) -> tuple[Case, StudyMeasurementSpec, StudyMeasurementInput]:
    value = ordinary_case() if value is None else value
    spec = StudyMeasurementSpec(
        batch=value.batch,
        measurement_code_version=value.batch.jobs[0].context.code_version,
    )
    outcomes: dict[str, StudySealedJobInput | FailedTrial] = {}
    for outcome in value.outcomes:
        outcomes[outcome.job.digest()] = (
            outcome
            if isinstance(outcome, FailedTrial)
            else StudySealedJobInput(
                job=outcome.job.digest(),
                seal_sha256=outcome.seal.sha256,
                bundle_wire=b"".join(outcome.lines()).decode("utf-8"),
                finance_wire=finance_wire,
            )
        )
    sources = tuple(
        StudyCandidateInput(
            job=source.job.digest(),
            coverage=source.coverage,
            episodes=tuple(episode_ref(row) for row in source.episodes),
            fold_groups=tuple(
                StudyFoldGroupInput(
                    fold_index=group.fold_index,
                    group_index=group.group_index,
                    coverage=group.coverage,
                    episodes=tuple(episode_ref(row) for row in group.episodes),
                )
                for group in source.fold_groups
            ),
            paired=None
            if source.paired is None
            else StudyPairedInput(
                registration=source.paired.registration,
                variant_role_ref=source.paired.variant_role_ref,
                status_quo_role_ref=source.paired.status_quo_role_ref,
                coverage=source.paired.coverage,
                pairs=tuple(
                    StudyPairInput(
                        variant=episode_ref(pair.variant), status_quo=episode_ref(pair.status_quo)
                    )
                    for pair in source.paired.pairs
                ),
            ),
        )
        for source in value.sources
    )
    packet = StudyMeasurementInput(
        subject_sha256=spec.digest(),
        outcomes=tuple(outcomes[job.digest()] for job in value.batch.jobs),
        sources=sources,
        cpcv_policy=value.cpcv,
        cscv_windows=value.windows,
        bootstrap_policy=value.bootstrap,
        cost_policy=value.cost,
        allocation=admitted_allocation() if allocation is None else allocation,
    )
    return value, spec, packet


def declared_math_projection(value: Case) -> StudyMeasurementsProjection:
    """Project actual original math results and original source bytes, not native capture."""
    measured = measure(value)
    candidates = tuple(
        FailedOutcomeBinding(job=row.job.digest(), outcome=row.outcome, reason=row.reason)
        if isinstance(row, FailedTrial)
        else StudyCandidateMeasurement(
            binding=SealedOutcomeBinding(job=row.bundle.job.digest(), seal=row.bundle.seal.sha256),
            path_means=row.path_means,
            j=row.j,
            paired_differences=row.paired_differences,
            paired=row.paired,
            blocks=row.blocks,
            unavailable=row.unavailable,
        )
        for row in measured.candidates
    )
    return StudyMeasurementsProjection(
        design=measured.design,
        candidates=candidates,
        source_unavailable=(),
        compiled_sources=tuple(
            CompiledShortfallSource(
                ref=episode_ref(row),
                source_wire=row.shortfall.canonical_bytes().decode("ascii"),
            )
            for source in value.sources
            for row in source.episodes
        ),
    )


def decode_input(data: bytes, spec: StudyMeasurementSpec) -> StudyMeasurementInput:
    return decode_study_measurement_input(
        data,
        spec=spec,
        expected_sha256=hashlib.sha256(data).hexdigest(),
        max_bytes=EXTERNAL_BYTES,
        checkpoint=lambda: None,
    )


def test_original_registered_batch_wire_aliases_and_actual_code_version_are_preserved() -> None:
    value, spec, packet = study_inputs()
    original = value.batch.canonical_bytes()
    assert RegisteredBatch is StoreRegisteredBatch
    assert spec.batch is value.batch
    assert spec.measurement_code_version is value.batch.jobs[0].context.code_version
    assert RetuneBootstrapPolicy is numerical.RetuneBootstrapPolicy
    assert RetuneReplayCoverage is numerical.RetuneReplayCoverage
    decoded = decode_study_measurement_spec(
        spec.canonical_bytes(), expected_sha256=spec.digest(), max_bytes=EXTERNAL_BYTES, max_jobs=3
    )
    assert decoded.batch.canonical_bytes() == original
    assert decoded.batch.batch_id == value.batch.batch_id
    restored = decode_input(packet.canonical_bytes(), decoded)
    assert restored.canonical_bytes() == packet.canonical_bytes()
    assert len(restored.outcomes) == len(value.batch.jobs) == 3
    assert sum(isinstance(row, FailedTrial) for row in restored.outcomes) == 1
    for row in restored.outcomes:
        if isinstance(row, StudySealedJobInput):
            bundle = decode_bundle(row.bundle_wire.encode(), max_bytes=1_048_576, max_records=64)
            assert row.job == bundle.job.digest()
            assert row.seal_sha256 == bundle.seal.sha256
    assert value.batch.canonical_bytes() == original


def test_external_byte_hash_and_job_caps_precede_payload_interpretation() -> None:
    with pytest.raises(RetuneMeasurementError, match="BYTE_ALLOCATION"):
        decode_study_measurement_spec(b"{" * 17, expected_sha256="0" * 64, max_bytes=16, max_jobs=3)
    with pytest.raises(RetuneMeasurementError, match="HASH_MISMATCH"):
        decode_study_measurement_spec(
            b"not-json", expected_sha256="0" * 64, max_bytes=64, max_jobs=3
        )
    _, spec, _ = study_inputs()
    with pytest.raises(RetuneMeasurementError, match="JOB_ALLOCATION"):
        decode_study_measurement_spec(
            spec.canonical_bytes(),
            expected_sha256=spec.digest(),
            max_bytes=EXTERNAL_BYTES,
            max_jobs=1,
        )


@pytest.mark.parametrize("change", ["missing", "reordered"])
def test_external_recipe_requires_the_original_full_ordered_roster(change: str) -> None:
    _, spec, packet = study_inputs()
    payload = packet.model_dump(mode="json")
    outcomes = payload["outcomes"]
    assert isinstance(outcomes, list)
    payload["outcomes"] = outcomes[:-1] if change == "missing" else list(reversed(outcomes))
    with pytest.raises(RetuneMeasurementError, match="ROSTER"):
        decode_input(canonical_bytes(payload), spec)


def test_external_sealed_outcome_requires_its_actual_seal_field() -> None:
    _, spec, packet = study_inputs()
    payload = packet.model_dump(mode="json")
    outcomes = payload["outcomes"]
    assert isinstance(outcomes, list)
    row = next(row for row in outcomes if row.get("kind") == "SEALED_JOB_INPUT")
    del row["seal_sha256"]
    with pytest.raises(ValidationError, match="seal_sha256"):
        decode_input(canonical_bytes(payload), spec)


def test_exact_nonterminating_values_and_original_opaque_sources_survive_the_study_seal() -> None:
    value, spec, packet = study_inputs(
        case(
            quantity=D(3),
            stop=D(97),
            exits_cash=((D(101), D(3)),) * 8,
            cost_ref="synthetic-math-2x",
        )
    )
    projection = declared_math_projection(value)
    delivery = build_study_measurement_delivery(spec, packet, projection, max_bytes=EXTERNAL_BYTES)
    decoded = decode_study_measurement_delivery(
        delivery.canonical_bytes(), spec=spec, packet=packet, max_bytes=EXTERNAL_BYTES
    )
    first = decoded.measurement.candidates[0]
    assert isinstance(first, StudyCandidateMeasurement)
    assert first.paired_differences[0].fraction() == Fraction(1, 3)
    assert decoded.measurement.compiled_sources == projection.compiled_sources
    source = ReportShortfallSource.from_bytes(
        decoded.measurement.compiled_sources[0].source_wire.encode("ascii")
    )
    assert source.financial.net_r.fraction() == Fraction(1, 3)
    assert source.decomposition.observed_net_r is not None
    assert source.decomposition.observed_net_r.fraction() == Fraction(1, 3)
    payload = canonical_bytes(
        {
            "batch_id": spec.batch.batch_id,
            "outcomes": tuple(row.model_dump() for row in decoded.outcomes),
            "measurement": projection.model_dump(),
        }
    )
    expected = hashlib.sha256(
        b"lab-study-measurements-v1\n"
        + spec.canonical_bytes()
        + b"\n"
        + packet.canonical_bytes()
        + b"\n"
        + payload
    ).hexdigest()
    assert decoded.seal.sha256 == expected
    assert decoded.seal.payload_sha256 == hashlib.sha256(payload).hexdigest()


@pytest.mark.parametrize("changed", ["subject_sha256", "recipe_sha256", "payload", "job_seal"])
def test_external_delivery_binds_the_whole_subject_recipe_and_payload(changed: str) -> None:
    value, spec, packet = study_inputs()
    projection = declared_math_projection(value)
    delivered = build_study_measurement_delivery(spec, packet, projection, max_bytes=EXTERNAL_BYTES)
    payload = loads_strict(delivered.canonical_bytes())
    assert isinstance(payload, dict)
    if changed == "payload":
        payload["measurement"] = StudyMeasurementsProjection(
            design=None,
            candidates=(),
            compiled_sources=(),
            source_unavailable=(
                StudySourceUnavailable(
                    job=spec.batch.jobs[0].digest(),
                    sequence=None,
                    component="CANDIDATE",
                    reason="external-change",
                ),
            ),
        ).model_dump()
    elif changed == "job_seal":
        seal = payload["seal"]
        assert isinstance(seal, dict)
        seal["sha256"] = next(
            row.seal_sha256 for row in packet.outcomes if isinstance(row, StudySealedJobInput)
        )
    else:
        payload[changed] = "0" * 64
    with pytest.raises(RetuneMeasurementError):
        decode_study_measurement_delivery(
            canonical_bytes(payload), spec=spec, packet=packet, max_bytes=EXTERNAL_BYTES
        )


def test_completed_partial_prefix_and_opaque_cache_have_a_lossless_delivery() -> None:
    value, spec, packet = study_inputs()
    measured = declared_math_projection(value)
    partial = StudyMeasurementsProjection(
        design=measured.design,
        candidates=measured.candidates[:1],
        source_unavailable=(),
        compiled_sources=measured.compiled_sources,
    )
    delivered = build_study_measurement_delivery(spec, packet, partial, max_bytes=EXTERNAL_BYTES)
    reopened = decode_study_measurement_delivery(
        delivered.canonical_bytes(), spec=spec, packet=packet, max_bytes=EXTERNAL_BYTES
    )
    assert reopened.measurement == partial
    assert len(reopened.outcomes) == 3
    assert reopened.measurement.candidates[0] == measured.candidates[0]
    assert reopened.measurement.compiled_sources == measured.compiled_sources
    assert len(reopened.measurement.compiled_sources) == 16


def test_received_original_source_cache_respects_its_independent_byte_cap() -> None:
    value, spec, packet = study_inputs(allocation=admitted_allocation(max_shortfall_source_bytes=1))
    projection = declared_math_projection(value)
    delivered = build_study_measurement_delivery(spec, packet, projection, max_bytes=EXTERNAL_BYTES)
    with pytest.raises(RetuneMeasurementError, match="COMPILED_SOURCE_BYTES"):
        decode_study_measurement_delivery(
            delivered.canonical_bytes(), spec=spec, packet=packet, max_bytes=EXTERNAL_BYTES
        )
