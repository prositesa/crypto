"""Real study assembly boundaries on declared mathematical source records.

Finance is explicitly absent. These controls prove truthful unavailable/partial
DATA and original seal/resource checks, not a completed native numeric producer.
The fresh native RetuneStudy-to-finance fixture remains a separate obligation.
"""

from __future__ import annotations

from asyncio import CancelledError
from typing import TYPE_CHECKING

import pytest

from tests.unit.domain.test_lab_study_measurements import (
    admitted_allocation,
    decode_input,
    study_inputs,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.lab_batch import RegisteredBatch
from trader_domain.lab_ledger import FailedTrial
from trader_domain.lab_result_document import FailedOutcomeBinding
from trader_domain.lab_study_measurements import (
    CompiledShortfallSource,
    RetuneMeasurementError,
    StudyCandidateMeasurement,
    StudyEpisodeRef,
    StudyMeasurementInput,
    StudyMeasurementSpec,
    StudyMeasurementsProjection,
    study_outcome_bindings,
)
from trader_lab import retune_measurement_wire as wire
from trader_lab.retune_measurement_wire import (
    StudyMeasurementCancelledError,
    StudyMeasurementStoppedError,
    execute_study_measurements,
)
from trader_lab.retune_measurements import measure_retune_study

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Never

    from trader_lab.retune_measurements import RetuneMeasurements


def forbidden_work(*_args: object, **_kwargs: object) -> Never:
    pytest.fail("original resource/reference admission must precede this work")


def test_original_full_roster_runs_once_and_missing_finance_never_invents_observations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    value, spec, packet = study_inputs()
    calculate: Callable[..., RetuneMeasurements] = measure_retune_study
    calls = 0

    def observed(*args: object, **kwargs: object) -> RetuneMeasurements:
        nonlocal calls
        calls += 1
        return calculate(*args, **kwargs)

    monkeypatch.setattr(wire, "measure_retune_study", observed)
    result = execute_study_measurements(spec, packet, checkpoint=lambda: None)
    assert calls == 1
    assert result.design is not None
    assert len(result.candidates) == len(value.batch.jobs) == 3
    assert result.compiled_sources == ()
    originals = {
        (source.job.digest(), episode.record.sequence)
        for source in value.sources
        for episode in source.episodes
    }
    assert {(row.job, row.sequence) for row in result.source_unavailable} == originals
    assert all(
        row.component == "SHORTFALL" and row.reason == "ORIGINAL_FINANCE_SNAPSHOT_UNAVAILABLE"
        for row in result.source_unavailable
    )
    measured = tuple(row for row in result.candidates if isinstance(row, StudyCandidateMeasurement))
    assert len(measured) == 2
    assert all(row.j is None and row.paired is None and row.blocks is None for row in measured)
    assert all(value is None for row in measured for value in row.path_means)
    (failed,) = tuple(row for row in result.candidates if isinstance(row, FailedOutcomeBinding))
    original = next(row for row in value.outcomes if isinstance(row, FailedTrial))
    assert (failed.job, failed.outcome, failed.reason) == (
        original.job.digest(),
        original.outcome,
        original.reason,
    )


@pytest.mark.parametrize(
    "limit",
    [
        "max_bundle_bytes",
        "max_total_bundle_bytes",
        "max_records_per_bundle",
        "max_total_records",
        "max_episode_references",
        "max_fold_cells",
        "max_bootstrap_draws",
        "max_resampled_points",
    ],
)
def test_independent_admitted_limits_refuse_before_bundle_or_numeric_work(
    limit: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, spec, packet = study_inputs(allocation=admitted_allocation(**{limit: 1}))
    monkeypatch.setattr(wire, "decode_bundle", forbidden_work)
    monkeypatch.setattr(wire, "measure_retune_study", forbidden_work)
    with pytest.raises(RetuneMeasurementError, match=r"ALLOCATION|EXHAUSTED"):
        execute_study_measurements(spec, packet, checkpoint=lambda: None)


@pytest.mark.parametrize("limit", ["max_finance_wire_bytes", "max_total_finance_wire_bytes"])
def test_finance_wire_has_its_own_independent_predecode_byte_admission(
    limit: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The native empty tuple is explicit absent finance, never an empty episode.
    _, spec, packet = study_inputs(allocation=admitted_allocation(**{limit: 1}), finance_wire="[]")
    monkeypatch.setattr(wire, "decode_bundle", forbidden_work)
    with pytest.raises(RetuneMeasurementError, match="FINANCE"):
        execute_study_measurements(spec, packet, checkpoint=lambda: None)


def test_original_cpcv_path_allocation_refuses_before_shortfall_or_numeric_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, spec, packet = study_inputs(allocation=admitted_allocation(max_cpcv_paths=1))
    monkeypatch.setattr(wire, "compile_report_shortfall", forbidden_work)
    monkeypatch.setattr(wire, "measure_retune_study", forbidden_work)
    with pytest.raises(RetuneMeasurementError, match="CPCV_WORK"):
        execute_study_measurements(spec, packet, checkpoint=lambda: None)


@pytest.mark.parametrize("fault", ["seal", "record-reference"])
def test_external_changed_seal_or_record_reference_is_refused_before_compilation(
    fault: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, spec, packet = study_inputs()
    payload = packet.model_dump(mode="json")
    if fault == "seal":
        outcomes = payload["outcomes"]
        assert isinstance(outcomes, list)
        row = next(row for row in outcomes if row.get("kind") == "SEALED_JOB_INPUT")
        row["seal_sha256"] = "0" * 64
    else:
        sources = payload["sources"]
        assert isinstance(sources, list)
        sources[0]["episodes"][0]["sequence"] = 999
    external = decode_input(canonical_bytes(payload), spec)
    monkeypatch.setattr(wire, "compile_report_shortfall", forbidden_work)
    monkeypatch.setattr(wire, "measure_retune_study", forbidden_work)
    with pytest.raises(RetuneMeasurementError, match=r"BINDING|REFERENCE"):
        execute_study_measurements(spec, external, checkpoint=lambda: None)


@pytest.mark.parametrize("stop", [CancelledError, TimeoutError])
def test_original_observer_stop_retains_completed_unavailable_candidate_and_source_prefix(
    stop: type[CancelledError | TimeoutError], monkeypatch: pytest.MonkeyPatch
) -> None:
    value, spec, packet = study_inputs()
    calculate: Callable[..., RetuneMeasurements] = measure_retune_study
    started = False
    visits = 0

    def observed(*args: object, **kwargs: object) -> RetuneMeasurements:
        nonlocal started
        started = True
        return calculate(*args, **kwargs)

    def checkpoint() -> None:
        nonlocal visits
        if started:
            visits += 1
            if visits == 2:
                raise stop("synthetic observer stop after first actual candidate")

    monkeypatch.setattr(wire, "measure_retune_study", observed)
    expected = (
        StudyMeasurementCancelledError if stop is CancelledError else StudyMeasurementStoppedError
    )
    with pytest.raises(expected) as caught:
        execute_study_measurements(spec, packet, checkpoint=checkpoint)
    assert isinstance(caught.value, (StudyMeasurementCancelledError, StudyMeasurementStoppedError))
    partial = caught.value.result
    assert caught.value.admitted_result is partial
    assert caught.value.pending_result is None
    assert partial.design is not None
    assert len(partial.candidates) == 1
    first = partial.candidates[0]
    assert isinstance(first, StudyCandidateMeasurement)
    assert first.binding.job == next(
        job.digest() for job in value.batch.jobs if job.trial_ref == value.plan.candidate_ids[0]
    )
    assert first.j is None
    assert first.paired is None
    assert first.blocks is None
    assert partial.compiled_sources == ()
    assert len(partial.source_unavailable) == 16
    assert caught.value.__cause__ is not None


def test_minimum_projection_cap_retains_actual_data_before_any_work_or_observer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, spec, packet = study_inputs(allocation=admitted_allocation(max_projection_bytes=1))
    monkeypatch.setattr(wire, "decode_bundle", forbidden_work)
    monkeypatch.setattr(wire, "compile_report_shortfall", forbidden_work)
    monkeypatch.setattr(wire, "measure_retune_study", forbidden_work)
    with pytest.raises(StudyMeasurementStoppedError) as caught:
        execute_study_measurements(spec, packet, checkpoint=forbidden_work)
    result = caught.value.result
    assert result.design is None
    assert result.candidates == ()
    assert result.source_unavailable == ()
    assert result.compiled_sources == ()
    assert caught.value.admitted_result is None
    assert caught.value.pending_result is result
    assert len(result.canonical_bytes()) > 1


def test_external_finance_array_count_is_bounded_before_native_snapshot_decoding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Deliberately invalid external items prove admission precedes native decoding;
    # no working snapshot or financial fact is constructed from this wire.
    _, spec, packet = study_inputs(
        allocation=admitted_allocation(max_total_finance_snapshots=1), finance_wire="[{},{}]"
    )
    monkeypatch.setattr(wire, "decode_native_wire", forbidden_work)
    with pytest.raises(RetuneMeasurementError, match="SNAPSHOT_ALLOCATION"):
        execute_study_measurements(spec, packet, checkpoint=lambda: None)


@pytest.mark.parametrize("projection_bytes", [1, 400, 8_388_608])
def test_missing_retune_source_preserves_full_failed_roster_and_same_output_cap(
    projection_bytes: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, original, packet = study_inputs()
    batch = RegisteredBatch(
        registration=original.batch.registration,
        jobs=original.batch.jobs,
        policy=original.batch.policy,
        deadline_utc_ns=original.batch.deadline_utc_ns,
        source=None,
    )
    spec = StudyMeasurementSpec(
        batch=batch, measurement_code_version=original.measurement_code_version
    )
    failures = tuple(
        FailedTrial(job=job, outcome="ABORTED", reason="DECLARED_ORIGINAL_ABORT")
        for job in batch.jobs
    )
    admitted = StudyMeasurementInput(
        subject_sha256=spec.digest(),
        outcomes=failures,
        sources=(),
        cpcv_policy=packet.cpcv_policy,
        cscv_windows=packet.cscv_windows,
        bootstrap_policy=packet.bootstrap_policy,
        cost_policy=packet.cost_policy,
        allocation=admitted_allocation(max_projection_bytes=projection_bytes),
    )
    monkeypatch.setattr(wire, "compile_report_shortfall", forbidden_work)
    monkeypatch.setattr(wire, "measure_retune_study", forbidden_work)
    if projection_bytes in (1, 400):
        with pytest.raises(StudyMeasurementStoppedError) as caught:
            execute_study_measurements(spec, admitted, checkpoint=lambda: None)
        result = caught.value.result
        assert caught.value.pending_result is result
        assert len(result.canonical_bytes()) > projection_bytes
        bounded = caught.value.admitted_result
        if projection_bytes == 1:
            assert bounded is None
            assert result.source_unavailable == ()
        else:
            assert bounded is not None
            assert len(bounded.canonical_bytes()) <= projection_bytes
            assert bounded.source_unavailable == result.source_unavailable[:-1]
            assert bounded.source_unavailable
    else:
        result = execute_study_measurements(spec, admitted, checkpoint=lambda: None)
        assert len(result.canonical_bytes()) <= projection_bytes
    assert result.design is None
    assert result.compiled_sources == ()
    assert result.candidates == ()
    assert study_outcome_bindings(admitted) == tuple(
        FailedOutcomeBinding(job=row.job.digest(), outcome=row.outcome, reason=row.reason)
        for row in failures
    )
    expected = tuple(
        (job.digest(), "CANDIDATE", "RETUNE_REGISTRATION_SOURCE_REQUIRED") for job in batch.jobs
    )
    actual = tuple((row.job, row.component, row.reason) for row in result.source_unavailable)
    assert actual == expected[: len(actual)]
    if projection_bytes == 8_388_608:
        assert actual == expected


def test_projection_overflow_keeps_the_last_bounded_prefix_and_all_actual_debt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, spec, packet = study_inputs(allocation=admitted_allocation(max_projection_bytes=400))
    monkeypatch.setattr(wire, "compile_report_shortfall", forbidden_work)
    monkeypatch.setattr(wire, "measure_retune_study", forbidden_work)
    with pytest.raises(StudyMeasurementStoppedError) as caught:
        execute_study_measurements(spec, packet, checkpoint=lambda: None)
    result, bounded = caught.value.result, caught.value.admitted_result
    assert caught.value.pending_result is result
    assert bounded is not None
    assert len(bounded.canonical_bytes()) <= 400 < len(result.canonical_bytes())
    assert bounded.source_unavailable == result.source_unavailable[:-1]
    assert bounded.source_unavailable
    assert result.design is None
    assert result.candidates == ()
    assert result.compiled_sources == ()
    assert all(
        row.reason == "ORIGINAL_FINANCE_SNAPSHOT_UNAVAILABLE" for row in result.source_unavailable
    )


@pytest.mark.parametrize("stop", [CancelledError, TimeoutError])
def test_observer_stop_after_real_admitted_missing_prefix_keeps_same_bounded_data(
    stop: type[CancelledError | TimeoutError],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, spec, packet = study_inputs()
    retain = wire._ProjectionAdmission.retain
    observed: list[StudyMeasurementsProjection] = []

    def observe(admission: wire._ProjectionAdmission, result: StudyMeasurementsProjection) -> bool:
        accepted = retain(admission, result)
        if accepted:
            assert admission.admitted_result is result
            observed.append(result)
        return accepted

    def checkpoint() -> None:
        if observed and observed[-1].source_unavailable:
            raise stop("declared observer stop after real bounded admission")

    monkeypatch.setattr(wire._ProjectionAdmission, "retain", observe)
    monkeypatch.setattr(wire, "compile_report_shortfall", forbidden_work)
    monkeypatch.setattr(wire, "measure_retune_study", forbidden_work)
    expected = (
        StudyMeasurementCancelledError if stop is CancelledError else StudyMeasurementStoppedError
    )
    with pytest.raises(expected) as caught:
        execute_study_measurements(spec, packet, checkpoint=checkpoint)
    assert isinstance(caught.value, (StudyMeasurementCancelledError, StudyMeasurementStoppedError))
    result = caught.value.result
    assert len(result.source_unavailable) == 1
    assert result.source_unavailable[0].reason == "ORIGINAL_FINANCE_SNAPSHOT_UNAVAILABLE"
    assert result.design is None
    assert result.candidates == ()
    assert result.compiled_sources == ()
    assert caught.value.admitted_result is result
    assert caught.value.pending_result is None
    assert observed[-1] is result
    assert len(result.canonical_bytes()) <= packet.allocation.max_projection_bytes
    assert isinstance(caught.value.__cause__, stop)


def test_unit_projection_admission_retains_original_math_source_wire_as_pending_debt() -> None:
    """Synthetic economic DATA tests admission, without a native compiler/capture claim."""
    value, _, _ = study_inputs()
    original = value.sources[0].episodes[0]
    cached = CompiledShortfallSource(
        ref=StudyEpisodeRef(
            job=original.record.document.job.digest(), sequence=original.record.sequence
        ),
        source_wire=original.shortfall.canonical_bytes().decode("ascii"),
    )
    initial = StudyMeasurementsProjection(
        design=None, candidates=(), source_unavailable=(), compiled_sources=()
    )
    completed = StudyMeasurementsProjection(
        design=None, candidates=(), source_unavailable=(), compiled_sources=(cached,)
    )
    admission = wire._ProjectionAdmission(400)
    admission.admit(initial)
    with pytest.raises(StudyMeasurementStoppedError) as caught:
        admission.admit(completed)
    assert caught.value.result is completed
    assert caught.value.admitted_result is initial
    assert caught.value.pending_result is completed
    assert caught.value.pending_result.compiled_sources == (cached,)
    assert cached.source_wire == original.shortfall.canonical_bytes().decode("ascii")
    assert len(initial.canonical_bytes()) <= 400 < len(completed.canonical_bytes())
