"""Actual original DATA retention/registration/FULL; no forward gate or HUMAN claim."""

from __future__ import annotations

import hashlib
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn import test_adapt as data
from tests.unit.learn.runtime.test_adapt_runtime import genesis
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_strategy_registration import _definition, _rule, runtime
from trader.store import WriterConnection
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.learn_adapt import LearnAdaptRepository
from trader.store.repos.promotion_family import ForwardCohortError, ForwardCohortRepository
from trader.store.repos.strategy import StrategyRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.lab_retune_design import RetuneStudyDesign
from trader_domain.lab_retune_grid import RetuneAxis, retune_grid
from trader_domain.lab_retune_grid_codec import grid_payload
from trader_domain.lab_retune_jobs import parameters_for_candidate
from trader_domain.lab_retune_plan import RetuneStudyPlan
from trader_domain.lab_retune_schedule import RetuneReason
from trader_domain.lab_spec import RegistrationSource
from trader_domain.learn_adapt import ChallengerBinding, ParamValue
from trader_domain.promotion_family import ForwardCohortMember, ForwardCohortRequest

if TYPE_CHECKING:
    from trader.store.connection import Params, WriteResult
    from trader.store.writer_thread import WriterThread

__all__ = ["runtime"]
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


def repository(owner: WriterThread, *, rows: int = 1000) -> ForwardCohortRepository:
    return ForwardCohortRepository(
        owner, max_definition_bytes=262_144, max_payload_bytes=262_144, max_audit_rows=rows
    )


async def original_candidates(
    store: ExecutionStoreRuntime,
    *,
    baseline_parameters: tuple[ParamValue, ...] | None = None,
    baseline_wire: Literal["present", "absent", "null"] = "present",
    ungridded_override: ParamValue | None = None,
) -> tuple[RegistrationSource, tuple[ForwardCohortMember, ...]]:
    grid = retune_grid((RetuneAxis("n", Decimal(2), Decimal(1), Decimal(1), Decimal(3)),))
    plan = RetuneStudyPlan(
        lineage_id="lineage",
        reason=RetuneReason.THROTTLE,
        slot_start_ns=None,
        window_end_ns=400 * 86_400_000_000_000,
        design=RetuneStudyDesign(),
        candidate_ids=tuple(candidate.candidate_id for candidate in grid.candidates),
        status_quo_id=grid.status_quo.candidate_id,
    )
    payload: dict[str, object] = {
        "format": "retune-source-v1",
        "plan": plan.to_payload(),
        "grid": grid_payload(grid),
    }
    if baseline_parameters is not None and baseline_wire == "present":
        payload["baseline_parameters"] = tuple(row.model_dump() for row in baseline_parameters)
    elif baseline_wire == "null":
        payload["baseline_parameters"] = None
    document = canonical_bytes(payload)
    source = RegistrationSource(
        kind="RETUNE_STUDY",
        ref=plan.study_id,
        document_json=document.decode("ascii"),
        sha256=hashlib.sha256(document).hexdigest(),
    )
    specs = tuple(
        data.changed(data.spec(), name=parameter.name)
        for parameter in baseline_parameters or ()
        if parameter.name != "n"
    )
    originals = []
    for index, candidate in enumerate(grid.candidates):
        parameters = parameters_for_candidate(candidate, baseline_parameters=baseline_parameters)
        if index == 0 and ungridded_override is not None:
            parameters = tuple(
                ungridded_override if parameter.name == ungridded_override.name else parameter
                for parameter in parameters
            )
        originals.append(
            data.changed(
                _rule(),
                rule_version_id="rv_" + str(index).zfill(26),
                params=parameters,
                spec_hash=canonical_sha256(tuple(spec.model_dump() for spec in specs)),
            )
        )
    rules = tuple(originals)
    manifest = data.changed(
        genesis(),
        challengers=(
            ChallengerBinding(
                lineage_id="lineage",
                rule_version_ids=tuple(rule.rule_version_id for rule in rules[1:]),
            ),
        ),
    )
    owner = store.core_writer
    await LearnAdaptRepository(owner).retain_definition_set(
        manifest, rules, source_ref=source.ref, source_json=document, deadline_ns=WAIT_NS
    )
    registrations = StrategyRepository(owner, max_definition_bytes=262_144)
    members: list[ForwardCohortMember] = []
    for candidate, rule in zip(grid.candidates, rules, strict=True):
        receipt = await registrations.register(
            _definition(rule, param_specs=specs),
            adapt_set_id=manifest.adapt_set_id,
            parent_strategy_version_id=None,
            deadline_ns=WAIT_NS,
        )
        members.append(
            ForwardCohortMember(
                candidate_id=candidate.candidate_id,
                strategy_version_id=receipt.registration.strategy_version_id,
            )
        )
    return source, tuple(members)


def full_baseline() -> tuple[ParamValue, ...]:
    """Nine explicit unit DATA values; native codecs/retention/registration stay real."""
    return (
        ParamValue(name="n", value=Decimal(2)),
        *(ParamValue(name=f"threshold_{index}", value=Decimal(10)) for index in range(1, 9)),
    )


async def _case_test_full_original_baseline_closes_exact_native_parameters_and_reopens(
    runtime: ExecutionStoreRuntime,
) -> None:
    baseline = full_baseline()
    source, members = await original_candidates(runtime, baseline_parameters=baseline)
    saved = await repository(runtime.core_writer).publish_retune(
        source=source,
        niche_id="niche-original",
        policy_ref="policy-original",
        champion_version_id=None,
        members=members,
        deadline_ns=WAIT_NS,
    )
    original_source = loads_strict(saved.artifact.request.source.document_json.encode("ascii"))
    assert isinstance(original_source, dict)
    assert canonical_bytes(original_source["baseline_parameters"]) == canonical_bytes(
        tuple(row.model_dump() for row in baseline)
    )
    definitions = StrategyRepository(runtime.core_writer, max_definition_bytes=262_144)
    for member in members:
        native = await definitions.read(member.strategy_version_id, deadline_ns=WAIT_NS)
        assert native is not None
        body = loads_strict(native.definition_bytes)
        assert isinstance(body, dict)
        assert isinstance(body["param_values"], list)
        assert len(body["param_values"]) == 9
        actual = tuple(ParamValue.from_bytes(canonical_bytes(row)) for row in body["param_values"])
        assert actual[1:] == baseline[1:]
    settings, clock = runtime.core_writer.settings, runtime.clock
    runtime.close()
    reopened = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        reopened.open_writer(settings, wait_for_dead_holder=True)
        assert (
            await repository(reopened.core_writer).read_at(
                saved.audit.sequence, deadline_ns=WAIT_NS
            )
            == saved
        )
    finally:
        reopened.close()


def test_full_original_baseline_closes_exact_native_parameters_and_reopens(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_full_original_baseline_closes_exact_native_parameters_and_reopens(runtime))


async def _case_test_native_ungridded_parameter_mismatch_cannot_close_full_baseline(
    runtime: ExecutionStoreRuntime,
) -> None:
    source, members = await original_candidates(
        runtime,
        baseline_parameters=full_baseline(),
        ungridded_override=ParamValue(name="threshold_8", value=Decimal(11)),
    )
    native = await StrategyRepository(runtime.core_writer, max_definition_bytes=262_144).read(
        members[0].strategy_version_id, deadline_ns=WAIT_NS
    )
    assert native is not None
    body = loads_strict(native.definition_bytes)
    assert isinstance(body, dict)
    assert isinstance(body["param_values"], list)
    actual = tuple(ParamValue.from_bytes(canonical_bytes(row)) for row in body["param_values"])
    assert len(actual) == 9
    assert actual[0] == ParamValue(name="n", value=Decimal(1))
    assert actual[-1] == ParamValue(name="threshold_8", value=Decimal(11))
    assert full_baseline()[-1] == ParamValue(name="threshold_8", value=Decimal(10))
    before = runtime.core_writer.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"))
    with pytest.raises(ForwardCohortError, match="CANDIDATE_DEFINITION_MISMATCH"):
        await repository(runtime.core_writer).publish_retune(
            source=source,
            niche_id="niche-original",
            policy_ref="policy-original",
            champion_version_id=None,
            members=members,
            deadline_ns=WAIT_NS,
        )
    assert (
        runtime.core_writer.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"))
        == before
    )


def test_native_ungridded_parameter_mismatch_cannot_close_full_baseline(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_native_ungridded_parameter_mismatch_cannot_close_full_baseline(runtime))


async def _case_test_legacy_baseline_absent_or_null_preserves_grid_subset_binding(
    runtime: ExecutionStoreRuntime, baseline_wire: Literal["absent", "null"]
) -> None:
    source, members = await original_candidates(
        runtime,
        baseline_parameters=full_baseline(),
        baseline_wire=baseline_wire,
        ungridded_override=ParamValue(name="threshold_8", value=Decimal(11)),
    )
    saved = await repository(runtime.core_writer).publish_retune(
        source=source,
        niche_id="niche-original",
        policy_ref="policy-original",
        champion_version_id=None,
        members=members,
        deadline_ns=WAIT_NS,
    )
    assert saved.artifact.request.source == source


@pytest.mark.parametrize("baseline_wire", ["absent", "null"])
def test_legacy_baseline_absent_or_null_preserves_grid_subset_binding(
    runtime: ExecutionStoreRuntime, baseline_wire: Literal["absent", "null"]
) -> None:
    run_case(
        _case_test_legacy_baseline_absent_or_null_preserves_grid_subset_binding(
            runtime, baseline_wire
        )
    )


async def _case_test_actual_full_closes_every_original_candidate_and_recovers_exact_receipt(
    runtime: ExecutionStoreRuntime,
) -> None:
    source, members = await original_candidates(runtime)
    repo = repository(runtime.core_writer)
    saved = await repo.publish_retune(
        source=source,
        niche_id="niche-original",
        policy_ref="policy-original",
        champion_version_id=None,
        members=members,
        deadline_ns=WAIT_NS,
    )
    assert len(saved.artifact.registered_members) == 3
    assert tuple(member.strategy_version_id for member in saved.artifact.registered_members) == (
        tuple(member.strategy_version_id for member in members)
    )
    assert saved.artifact.request.source == source
    assert not hasattr(saved.artifact.request, "complete")
    assert not hasattr(saved.artifact.request.members[0], "paper_reference")
    assert saved.payload_sha256 == hashlib.sha256(saved.artifact.canonical_bytes()).hexdigest()
    assert await repo.read_at(saved.audit.sequence, deadline_ns=WAIT_NS) == saved
    runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).append(
            "UNRELATED_COHORT_DATA", {}, AuditContext("SYSTEM", "unit.cohort")
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert (
        await repo.publish_retune(
            source=source,
            niche_id="niche-original",
            policy_ref="policy-original",
            champion_version_id=None,
            members=members,
            deadline_ns=WAIT_NS,
        )
        == saved
    )
    settings = runtime.core_writer.settings
    runtime.close()
    reopened = ExecutionStoreRuntime(runtime.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        reopened.open_writer(settings, wait_for_dead_holder=True)
        assert (
            await repository(reopened.core_writer).read_at(
                saved.audit.sequence, deadline_ns=WAIT_NS
            )
            == saved
        )
        assert (
            reopened.core_writer.call(lambda writer: writer.query("SELECT key FROM config")) == []
        )
    finally:
        reopened.close()


def test_actual_full_closes_every_original_candidate_and_recovers_exact_receipt(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_actual_full_closes_every_original_candidate_and_recovers_exact_receipt(runtime)
    )


async def _case_test_original_plan_rejects_winner_subset_reordering_or_duplicate_version(
    runtime: ExecutionStoreRuntime, change: str
) -> None:
    source, members = await original_candidates(runtime)
    changed = members[1:] if change == "omit" else tuple(reversed(members))
    if change == "duplicate":
        changed = (
            members[0],
            members[1].model_copy(update={"strategy_version_id": members[0].strategy_version_id}),
            members[2],
        )
    with pytest.raises(ValueError, match=r"WHOLE_ORIGINAL_ROSTER|DISTINCT_REGISTERED_MEMBERS"):
        ForwardCohortRequest(
            source=source,
            niche_id="niche-original",
            policy_ref="policy-original",
            champion_version_id=None,
            members=changed,
        )


@pytest.mark.parametrize("change", ["omit", "reorder", "duplicate"])
def test_original_plan_rejects_winner_subset_reordering_or_duplicate_version(
    runtime: ExecutionStoreRuntime, change: str
) -> None:
    run_case(
        _case_test_original_plan_rejects_winner_subset_reordering_or_duplicate_version(
            runtime, change
        )
    )


async def _case_test_registered_member_must_match_its_actual_grid_parameters(
    runtime: ExecutionStoreRuntime,
) -> None:
    source, members = await original_candidates(runtime)
    changed = (
        members[0].model_copy(update={"strategy_version_id": members[1].strategy_version_id}),
        members[1].model_copy(update={"strategy_version_id": members[0].strategy_version_id}),
        members[2],
    )
    with pytest.raises(ForwardCohortError, match="CANDIDATE_DEFINITION_MISMATCH"):
        await repository(runtime.core_writer).publish_retune(
            source=source,
            niche_id="niche-original",
            policy_ref="policy-original",
            champion_version_id=None,
            members=changed,
            deadline_ns=WAIT_NS,
        )


def test_registered_member_must_match_its_actual_grid_parameters(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_registered_member_must_match_its_actual_grid_parameters(runtime))


async def _case_test_pending_original_full_rolls_back_the_cohort_with_its_caller(
    runtime: ExecutionStoreRuntime,
) -> None:
    source, members = await original_candidates(runtime)
    owner, repo = runtime.core_writer, repository(runtime.core_writer)
    before = owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"))

    def fail(writer: WriterConnection) -> None:
        with writer.transaction():
            repo.publish_retune_pending(
                writer,
                source=source,
                niche_id="niche-original",
                policy_ref="policy-original",
                champion_version_id=None,
                members=members,
                deadline_ns=WAIT_NS,
            )
            raise RuntimeError("original caller rollback")

    with pytest.raises(RuntimeError, match="original caller rollback"):
        owner.call(fail, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log")) == before


def test_pending_original_full_rolls_back_the_cohort_with_its_caller(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_pending_original_full_rolls_back_the_cohort_with_its_caller(runtime))


async def _case_test_deadline_after_original_append_rolls_back_new_cohort(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, members = await original_candidates(runtime)
    owner = runtime.core_writer
    before = owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"))
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    original = WriterConnection.execute

    def expire(writer: WriterConnection, sql: str, params: Params = ()) -> WriteResult:
        result = original(writer, sql, params)
        if sql.startswith("INSERT INTO audit_log"):
            clock.advance_ns(max(0, WAIT_NS - clock.monotonic_ns()))
        return result

    monkeypatch.setattr(WriterConnection, "execute", expire)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await repository(owner).publish_retune(
            source=source,
            niche_id="niche-original",
            policy_ref="policy-original",
            champion_version_id=None,
            members=members,
            deadline_ns=WAIT_NS,
        )
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log")) == before


def test_deadline_after_original_append_rolls_back_new_cohort(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(_case_test_deadline_after_original_append_rolls_back_new_cohort(runtime, monkeypatch))


async def _case_test_exhausted_original_audit_allocation_does_not_publish_or_claim_absence(
    runtime: ExecutionStoreRuntime,
) -> None:
    source, members = await original_candidates(runtime)
    with pytest.raises(ForwardCohortError, match="SEARCH_ALLOCATION_EXHAUSTED"):
        await repository(runtime.core_writer, rows=1).publish_retune(
            source=source,
            niche_id="niche-original",
            policy_ref="policy-original",
            champion_version_id=None,
            members=members,
            deadline_ns=WAIT_NS,
        )


def test_exhausted_original_audit_allocation_does_not_publish_or_claim_absence(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_exhausted_original_audit_allocation_does_not_publish_or_claim_absence(runtime)
    )
