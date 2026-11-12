"""BT8 trial ledger and BundleIngest verdict: chain goldens, counting rules and source mutants.

Synthetic pre-registrations, jobs and bundles only: no dataset, research file or calibration
claim. Every control runs the ledger on concrete rows and compares the actual codes and counts
with literals. Each control also runs against mutants of the module's own source text (compiled
in memory, never written to disk) and turns RED for every mutant ``KILLED_BY`` names for it:

* M12-15, failed trials not ledgered (``failed-not-counted``, with ``aborted-not-counted``):
  ``test_failed_and_aborted_runs_count_and_n_never_decreases``;
* M12-27, unregistered JobSpec ingested (``unregistered-ingested``):
  ``test_ingest_refuses_an_unregistered_job``;
* recompute skipped (``recompute-skipped``): ``test_ingest_recomputes_dsr_and_pbo``;
* window change deduped (``window-deduped``): ``test_a_window_change_is_a_new_trial``;
* prev-link check dropped (``prev-link-dropped``):
  ``test_verify_chain_refuses_a_broken_prev_link_and_a_wrong_genesis``;
* N allowed to decrease: a row recording a lower N (``n-decrease:recorded``),
  ``test_a_row_cannot_record_another_n``, and a rewritten ledger with a lower N accepted
  (``n-decrease:rewrite``), ``test_a_rewritten_ledger_is_not_an_extension``;
* cost variant counted as a new trial (``cost-variant-new-trial``):
  ``test_cost_and_model_variants_of_one_point_are_one_trial``.

The other guards (tamper, sequence, duplicate registration, unregistered run row, exact
pre-registration, seal, trial count) have their own mutants and controls in ``KILLED_BY``.
"""

import ast
import hashlib
import inspect
import sys
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import pytest
from pydantic import ValidationError

from tests.unit.lab import HASH_A, HASH_B, make_context
from trader_domain import lab_ledger
from trader_domain.lab_gate import LabGateMetric
from trader_domain.lab_records import ReportMetric, ReportRecord, RunSeal, TrialRecord
from trader_domain.lab_spec import ExperimentSpec, JobSpec, RunManifest, TimeWindow
from trader_domain.lab_stats import CandidateBlocks, SearchSize, deflation_report, pbo_cscv
from trader_domain.lab_vocab import ModelVersions, Origin

D = Decimal
SOURCE = Path(lab_ledger.__file__).read_text(encoding="utf-8")
# sha256(b"lab-trial-ledger-v1\ngenesis\n"), computed with the stdlib outside product imports.
GENESIS_LITERAL = "58614dafef0b1d0154a5549157e6de9ff443cc37ea28ff9a0da8b23f681e1230"
HASH_C = "c" * 64
HASH_D = "d" * 64
HASH_E = "e" * 64
HASH_F = "f" * 64
P1 = ("trial-0001", HASH_B)
P2 = ("trial-0002", HASH_C)
P3 = ("trial-0003", HASH_F)
GRID_REFS = ("trial-0001", "trial-0002")
WINDOW = TimeWindow(start_ns=0, end_ns=1000)
LATER = TimeWindow(start_ns=0, end_ns=2000)
EARLIER = TimeWindow(start_ns=500, end_ns=1000)
STEP = D("1e-12")
ALL_RECOMPUTED = ("stress.dsr_family", "stress.dsr_global", "stress.pbo")

# The BT7 CSCV oracle rows A and B (tests/unit/lab/test_stats_golden.py) under grid trial refs.
SCORES: Final = {
    "trial-0001": ("-1", "0", "2", "2"),
    "trial-0002": ("3", "0", "-1", "-4"),
    "trial-0003": ("1", "1", "0", "-2"),
}
SHARPE = D("0.158")
FAMILY = SearchSize(trials=2, variance=D("0.002"))
GLOBAL = SearchSize(trials=10, variance=D("0.002"))
EFFECTIVE_T = D(1250)
SKEWNESS = D(-3)
KURTOSIS = D(10)
CASH_DOMINANCE_MAX = D("0.5")


# --------------------------------------------------------------------------- fixtures


def models(cost: str = "cost-v1", fill: str = "fill-v1") -> ModelVersions:
    return ModelVersions(
        fill_model_version=fill, cost_model_version=cost, latency_model_version="latency-v1"
    )


def experiment(
    ref: str, *, window: TimeWindow = WINDOW, versions: ModelVersions | None = None
) -> ExperimentSpec:
    return ExperimentSpec(
        experiment_ref=ref,
        hypothesis="closed-bar fixture only",
        rule_spec_sha256=HASH_A,
        param_spec_sha256=HASH_B,
        grid_sha256=HASH_A,
        universe_rule_sha256=HASH_B,
        window=window,
        split_plan_sha256=HASH_A,
        models=models() if versions is None else versions,
        seeds=(7,),
        success_keys=("expectancy_r",),
        origin=Origin.USER,
    )


def job(spec: ExperimentSpec, point: tuple[str, str], *, shard: int = 0) -> JobSpec:
    return JobSpec(
        experiment=spec,
        trial_ref=point[0],
        parameters_sha256=point[1],
        shard=shard,
        context=make_context().model_copy(update={"models": spec.models}),
    )


def registered(m: ModuleType, spec: ExperimentSpec, *points: tuple[str, str]) -> Any:
    grid = tuple(m.GridPoint(trial_ref=ref, parameters_sha256=sha) for ref, sha in points)
    return m.Registration(kind="REGISTERED", experiment=spec, grid=grid)


def ran(m: ModuleType, kind: str, spec: ExperimentSpec, point: tuple[str, str]) -> Any:
    seal = HASH_D if kind == "RUN_COMPLETED" else None
    return m.RunEntry(kind=kind, job=job(spec, point), seal_sha256=seal)


def imported(
    m: ModuleType,
    *,
    window: TimeWindow = WINDOW,
    parameters: str = HASH_B,
    ref: str = "research run 1 config 1 long",
) -> Any:
    key = m.TrialKey(
        rule_spec_sha256=HASH_A,
        parameters_sha256=parameters,
        window=window,
        universe_rule_sha256=HASH_B,
    )
    return m.ResearchImport(
        kind="RESEARCH_IMPORT", trial=key, research_ref=ref, evidence_sha256=HASH_E
    )


def chain(m: ModuleType, *entries: Any) -> tuple[Any, ...]:
    return tuple(m.extend_ledger((), entries))


def grown(m: ModuleType, rows: tuple[Any, ...], *entries: Any) -> tuple[Any, ...]:
    return (*rows, *m.extend_ledger(rows, entries))


def counts(rows: tuple[Any, ...]) -> list[int]:
    return [int(row.body.trial_count) for row in rows]


def resealed(m: ModuleType, row: Any, **changes: Any) -> Any:
    """A row whose body is changed and whose own sha256 is recomputed (a forger's row)."""
    body = row.body.model_copy(update=changes)
    return m.LedgerRow(body=body, sha256=m.row_sha256(body))


def refusal(m: ModuleType, call: Callable[..., object], *args: Any) -> str | None:
    """The LedgerError code the call raises, or None when it is accepted."""
    try:
        call(*args)
    except m.LedgerError as error:
        return str(error.code.value)
    return None


def candidates(*refs: str) -> tuple[CandidateBlocks, ...]:
    return tuple(
        CandidateBlocks(candidate_ref=ref, scores=tuple(D(x) for x in SCORES[ref])) for ref in refs
    )


def inputs(m: ModuleType, refs: tuple[str, ...]) -> Any:
    return m.RecomputeInputs(
        sharpe=SHARPE,
        family=FAMILY,
        global_search=GLOBAL,
        effective_t=EFFECTIVE_T,
        skewness=SKEWNESS,
        kurtosis=KURTOSIS,
        candidates=candidates(*refs),
        minimum_candidates=2,
        cash_dominance_max=CASH_DOMINANCE_MAX,
    )


def honest(refs: tuple[str, ...] = GRID_REFS) -> dict[str, Decimal | None]:
    """What an honest producer reports: the BT7 kernel itself on the same inputs."""
    deflation = deflation_report(
        SHARPE,
        family=FAMILY,
        global_search=GLOBAL,
        effective_t=EFFECTIVE_T,
        skewness=SKEWNESS,
        kurtosis=KURTOSIS,
    )
    pbo = pbo_cscv(candidates(*refs), minimum_candidates=2, cash_dominance_max=CASH_DOMINANCE_MAX)
    assert deflation.family is not None
    assert deflation.global_search is not None
    return {
        "stress.dsr_family": deflation.family.probability,
        "stress.dsr_global": deflation.global_search.probability,
        "stress.pbo": pbo.probability,
    }


def records(
    the_job: JobSpec, metrics: dict[str, Decimal | None], *, trials: int, reports: int
) -> tuple[TrialRecord | ReportRecord, ...]:
    common: dict[str, Any] = {
        "experiment_ref": the_job.experiment.experiment_ref,
        "trial_ref": the_job.trial_ref,
        "context": the_job.context,
    }
    rows: list[TrialRecord | ReportRecord] = [
        TrialRecord(**common, sequence=n, job_sha256=the_job.digest(), outcome="COMPLETED")
        for n in range(trials)
    ]
    stated = tuple(ReportMetric(name=name, value=metrics[name]) for name in sorted(metrics))
    rows.extend(
        ReportRecord(**common, sequence=trials + n, trade_count=2, metrics=stated)
        for n in range(reports)
    )
    return tuple(rows)


@dataclass(frozen=True)
class Bundle:
    """One bundle variant; each default is the honest, completely sealed bundle of the job."""

    metrics: dict[str, Decimal | None] | None = None
    sealed_metrics: dict[str, Decimal | None] | None = None
    trials: int = 1
    reports: int = 1
    refs: tuple[str, ...] = GRID_REFS
    manifest: RunManifest | None = None


def verdict(
    m: ModuleType, rows: tuple[Any, ...], the_job: JobSpec, bundle: Bundle
) -> tuple[str, tuple[str, ...]]:
    claimed = honest(bundle.refs) if bundle.metrics is None else bundle.metrics
    shipped = records(the_job, claimed, trials=bundle.trials, reports=bundle.reports)
    sealed = shipped
    if bundle.sealed_metrics is not None:
        sealed = records(
            the_job, bundle.sealed_metrics, trials=bundle.trials, reports=bundle.reports
        )
    seal = RunSeal.build(the_job, RunManifest.for_job(the_job), sealed)
    manifest = RunManifest.for_job(the_job) if bundle.manifest is None else bundle.manifest
    result = m.ingest_verdict(rows, the_job, manifest, shipped, seal, inputs(m, bundle.refs))
    return str(result.code.value), tuple(str(name.value) for name in result.mismatched)


# --------------------------------------------------------------------------- controls


def control_failed_and_aborted_count(m: ModuleType) -> None:
    spec = experiment("exp-a")
    rows = chain(
        m,
        registered(m, spec, P1, P2, P3),
        ran(m, "RUN_FAILED", spec, P1),
        ran(m, "RUN_ABORTED", spec, P2),
        ran(m, "RUN_COMPLETED", spec, P1),
        ran(m, "RUN_COMPLETED", spec, P3),
    )
    assert counts(rows) == [0, 1, 2, 2, 3]
    assert m.verify_chain(rows).trial_count == 3


def control_window_change(m: ModuleType) -> None:
    first, second = experiment("exp-a"), experiment("exp-b", window=LATER)
    rows = chain(
        m,
        registered(m, first, P1),
        registered(m, second, P1),
        ran(m, "RUN_COMPLETED", first, P1),
        ran(m, "RUN_FAILED", second, P1),
        imported(m),
        imported(m, window=EARLIER),
    )
    # exp-a's P1 and the first import are one key; LATER and EARLIER are two more trials.
    assert counts(rows) == [0, 0, 1, 2, 2, 3]


def control_cost_variant(m: ModuleType) -> None:
    base = experiment("exp-a")
    cost = experiment("exp-c", versions=models(cost="cost-v2"))
    fill = experiment("exp-f", versions=models(fill="fill-v2"))
    rows = chain(
        m,
        registered(m, base, P1),
        registered(m, cost, P1),
        registered(m, fill, P1),
        ran(m, "RUN_COMPLETED", base, P1),
        ran(m, "RUN_FAILED", cost, P1),
        ran(m, "RUN_ABORTED", fill, P1),
    )
    assert counts(rows) == [0, 0, 0, 1, 1, 1]


def control_prev_link(m: ModuleType) -> None:
    rows = chain(m, imported(m), imported(m, parameters=HASH_C), imported(m, parameters=HASH_F))
    assert counts(rows) == [1, 2, 3]
    forged = resealed(m, rows[1], prev_sha256=HASH_E)
    assert refusal(m, m.verify_chain, (rows[0], forged, rows[2])) == "BROKEN_LINK"
    foreign = resealed(m, rows[0], prev_sha256="0" * 64)
    assert refusal(m, m.verify_chain, (foreign,)) == "WRONG_GENESIS"


def control_recorded_count(m: ModuleType) -> None:
    rows = chain(m, imported(m), imported(m, parameters=HASH_C))
    for recorded in (0, 1, 3):
        forged = resealed(m, rows[1], trial_count=recorded)
        assert refusal(m, m.verify_chain, (rows[0], forged)) == "COUNT_MISMATCH", recorded


def control_rewrite(m: ModuleType) -> None:
    kept = chain(m, imported(m), imported(m, parameters=HASH_C), imported(m, parameters=HASH_F))
    accepted = m.verify_chain(kept)
    rewrite = chain(m, *(imported(m, ref=f"research rerun {n}") for n in range(4)))
    assert (accepted.trial_count, m.verify_chain(rewrite).trial_count) == (3, 1)
    assert refusal(m, m.require_extension, rewrite, accepted) == "NOT_EXTENSION"
    assert refusal(m, m.require_extension, kept[:2], accepted) == "NOT_EXTENSION"
    tail = resealed(m, kept[2], entry=imported(m, parameters=HASH_D))
    assert m.verify_chain((*kept[:2], tail)).trial_count == 3
    assert refusal(m, m.require_extension, (*kept[:2], tail), accepted) == "NOT_EXTENSION"
    head = m.require_extension(grown(m, kept, imported(m, parameters=HASH_D)), accepted)
    assert (head.row_count, head.trial_count) == (4, 4)


def control_ledger_unregistered(m: ModuleType) -> None:
    spec = experiment("exp-a")
    rows = chain(m, registered(m, spec, P1))
    for entry in (
        ran(m, "RUN_FAILED", experiment("exp-z"), P1),
        ran(m, "RUN_COMPLETED", spec, P2),
        ran(m, "RUN_ABORTED", experiment("exp-a", window=LATER), P1),
    ):
        assert refusal(m, m.extend_ledger, rows, (entry,)) == "UNREGISTERED"
    early = (ran(m, "RUN_FAILED", spec, P1), registered(m, spec, P1))
    assert refusal(m, m.extend_ledger, (), early) == "UNREGISTERED"
    body = m.LedgerBody(
        sequence=1,
        prev_sha256=rows[0].sha256,
        trial_count=1,
        entry=ran(m, "RUN_FAILED", spec, P2),
    )
    forged = m.LedgerRow(body=body, sha256=m.row_sha256(body))
    assert refusal(m, m.verify_chain, (*rows, forged)) == "UNREGISTERED"


def control_duplicate_registration(m: ModuleType) -> None:
    rows = chain(m, registered(m, experiment("exp-a"), P1))
    for again in (
        registered(m, experiment("exp-a"), P1, P2),
        registered(m, experiment("exp-a", window=LATER), P2),
    ):
        assert refusal(m, m.extend_ledger, rows, (again,)) == "DUPLICATE_REGISTRATION"


def control_tamper_and_order(m: ModuleType) -> None:
    rows = chain(m, imported(m), imported(m, parameters=HASH_C), imported(m, parameters=HASH_F))
    edited = rows[1].body.model_copy(
        update={"entry": imported(m, parameters=HASH_C, ref="edited after sealing")}
    )
    tampered = m.LedgerRow(body=edited, sha256=rows[1].sha256)
    assert refusal(m, m.verify_chain, (rows[0], tampered, rows[2])) == "TAMPERED"
    assert refusal(m, m.verify_chain, (rows[0], rows[2], rows[1])) == "SEQUENCE_GAP"
    assert refusal(m, m.verify_chain, (rows[0], rows[2])) == "SEQUENCE_GAP"
    assert refusal(m, m.verify_chain, (rows[1], rows[2])) == "SEQUENCE_GAP"
    renumbered = resealed(m, rows[2], sequence=1)
    assert refusal(m, m.verify_chain, (rows[0], renumbered)) == "BROKEN_LINK"
    assert m.verify_chain(rows) == m.LedgerHead(
        row_count=3, head_sha256=rows[2].sha256, trial_count=3
    )


def control_ingest_unregistered(m: ModuleType) -> None:
    spec = experiment("exp-a")
    rows = chain(m, registered(m, spec, P1, P2))
    refused = ("UNREGISTERED_JOB", ())
    assert verdict(m, rows, job(experiment("exp-z"), P1), Bundle()) == refused
    assert verdict(m, rows, job(spec, ("trial-0001", HASH_F)), Bundle()) == refused
    assert verdict(m, rows, job(experiment("exp-a", window=LATER), P1), Bundle()) == refused
    assert verdict(m, rows, job(spec, P1), Bundle()) == ("ACCEPT", ())


def control_ingest_seal(m: ModuleType) -> None:
    spec = experiment("exp-a")
    rows = chain(m, registered(m, spec, P1, P2))
    the_job = job(spec, P1)
    refused = ("SEAL_MISMATCH", ())
    other = {**honest(), "stress.pbo": D("0.5")}
    assert verdict(m, rows, the_job, Bundle(sealed_metrics=other)) == refused
    sibling = RunManifest.for_job(job(spec, P2))
    assert verdict(m, rows, the_job, Bundle(manifest=sibling)) == refused
    assert verdict(m, rows, the_job, Bundle()) == ("ACCEPT", ())


def control_ingest_trial_count(m: ModuleType) -> None:
    spec = experiment("exp-a")
    rows = chain(m, registered(m, spec, P1, P2))
    the_job = job(spec, P1)
    for bundle in (
        Bundle(trials=0),
        Bundle(trials=2),
        Bundle(refs=("trial-0001",)),
        Bundle(refs=(*GRID_REFS, "trial-0003")),
        Bundle(refs=("trial-0001", "trial-0003")),
    ):
        assert verdict(m, rows, the_job, bundle) == ("TRIAL_COUNT_MISMATCH", ()), bundle
    assert verdict(m, rows, the_job, Bundle()) == ("ACCEPT", ())


def control_ingest_recompute(m: ModuleType) -> None:
    spec = experiment("exp-a")
    rows = chain(m, registered(m, spec, P1, P2))
    the_job = job(spec, P1)
    truth = honest()
    assert verdict(m, rows, the_job, Bundle(metrics=truth)) == ("ACCEPT", ())
    for name, value in truth.items():
        assert value is not None
        respelled = {**truth, name: value.quantize(D("1e-14"))}
        assert verdict(m, rows, the_job, Bundle(metrics=respelled)) == ("ACCEPT", ())
        off = {**truth, name: value + STEP}
        assert verdict(m, rows, the_job, Bundle(metrics=off)) == ("RECOMPUTE_MISMATCH", (name,))
    nulled = {**truth, "stress.dsr_global": None}
    expected = ("RECOMPUTE_MISMATCH", ("stress.dsr_global",))
    assert verdict(m, rows, the_job, Bundle(metrics=nulled)) == expected
    absent = {name: value for name, value in truth.items() if name != "stress.pbo"}
    expected = ("RECOMPUTE_MISMATCH", ("stress.pbo",))
    assert verdict(m, rows, the_job, Bundle(metrics=absent)) == expected
    for reports in (0, 2):
        found = verdict(m, rows, the_job, Bundle(reports=reports))
        assert found == ("RECOMPUTE_MISMATCH", ALL_RECOMPUTED), reports


# --------------------------------------------------------------------------- mutants


def _swap(old: str, new: str) -> Callable[[str], str]:
    def apply(source: str) -> str:
        if source.count(old) != 1:
            raise LookupError(f"mutation anchor {old!r} occurs {source.count(old)}x")
        return source.replace(old, new)

    return apply


def _uncounted(kind: str) -> Callable[[str], str]:
    anchor = "if isinstance(entry, Registration):\n        return None"
    return _swap(
        anchor,
        f'if isinstance(entry, Registration) or entry.kind == "{kind}":\n        return None',
    )


_WINDOW_FREE = (
    'TrialKey.model_validate(key).model_copy(update={"window": TimeWindow(start_ns=0, end_ns=1)})'
)
_MODELS_IN_KEY = "hashlib.sha256(checked.experiment.models.canonical_bytes()).hexdigest()"
_GRID_MATCH = "candidates == tuple(point.trial_ref for point in grid)"
MUTANTS: dict[str, Callable[[str], str]] = {
    "identity": lambda source: source,
    "failed-not-counted": _uncounted("RUN_FAILED"),
    "aborted-not-counted": _uncounted("RUN_ABORTED"),
    "unregistered-ingested": _swap("if _point(job) not in grid:", "if False:"),
    "recompute-skipped": _swap("if mismatched:", "if False:"),
    "window-deduped": _swap(
        "return TrialKey.model_validate(key).digest()", f"return {_WINDOW_FREE}.digest()"
    ),
    "prev-link-dropped": _swap("if body.prev_sha256 != state.head:", "if False:"),
    "n-decrease:recorded": _swap(
        "if body.trial_count != _count_after(state.trials, trial):",
        "if body.trial_count > _count_after(state.trials, trial):",
    ),
    "n-decrease:rewrite": _swap(
        "if verify_chain(rows[: accepted.row_count]) != accepted:", "if False:"
    ),
    "cost-variant-new-trial": _swap(
        "universe_rule_sha256=checked.experiment.universe_rule_sha256,",
        f"universe_rule_sha256={_MODELS_IN_KEY},",
    ),
    "tamper-unchecked": _swap("if row.sha256 != row_sha256(body):", "if False:"),
    "sequence-unchecked": _swap("if body.sequence != state.sequence:", "if False:"),
    "duplicate-registration": _swap(
        "if entry.experiment.experiment_ref in state.registrations:", "if False:"
    ),
    "unregistered-run-row": _swap(
        "elif isinstance(entry, RunEntry) and not _registered(state, entry.job):", "elif False:"
    ),
    "any-pre-registration": _swap(
        "if registration is None or registration.experiment.digest() != experiment.digest():",
        "if registration is None:",
    ),
    "seal-skipped": _swap("if not _sealed(seal, job, manifest, records):", "if False:"),
    "trial-count-skipped": _swap("if not _complete(grid, records, inputs):", "if False:"),
    "trial-count:candidates-ignored": _swap(
        f"return len(trials) == 1 and {_GRID_MATCH}", "return len(trials) == 1"
    ),
    "trial-count:records-ignored": _swap(
        f"return len(trials) == 1 and {_GRID_MATCH}", f"return {_GRID_MATCH}"
    ),
}

KILLED_BY: Final[dict[str, tuple[Callable[[ModuleType], None], tuple[str, ...]]]] = {
    "test_failed_and_aborted_runs_count_and_n_never_decreases": (
        control_failed_and_aborted_count,
        ("failed-not-counted", "aborted-not-counted"),
    ),
    "test_ingest_refuses_an_unregistered_job": (
        control_ingest_unregistered,
        ("unregistered-ingested", "any-pre-registration"),
    ),
    "test_ingest_recomputes_dsr_and_pbo": (control_ingest_recompute, ("recompute-skipped",)),
    "test_a_window_change_is_a_new_trial": (control_window_change, ("window-deduped",)),
    "test_verify_chain_refuses_a_broken_prev_link_and_a_wrong_genesis": (
        control_prev_link,
        ("prev-link-dropped",),
    ),
    "test_a_row_cannot_record_another_n": (control_recorded_count, ("n-decrease:recorded",)),
    "test_a_rewritten_ledger_is_not_an_extension": (control_rewrite, ("n-decrease:rewrite",)),
    "test_cost_and_model_variants_of_one_point_are_one_trial": (
        control_cost_variant,
        ("cost-variant-new-trial",),
    ),
    "test_verify_chain_refuses_a_tampered_reordered_or_dropped_row": (
        control_tamper_and_order,
        ("tamper-unchecked", "sequence-unchecked"),
    ),
    "test_a_run_row_needs_its_exact_registered_grid_point": (
        control_ledger_unregistered,
        ("unregistered-run-row", "any-pre-registration"),
    ),
    "test_an_experiment_is_registered_once": (
        control_duplicate_registration,
        ("duplicate-registration",),
    ),
    "test_ingest_refuses_a_seal_mismatch": (control_ingest_seal, ("seal-skipped",)),
    "test_ingest_requires_exactly_the_registered_grid_of_trials": (
        control_ingest_trial_count,
        ("trial-count-skipped", "trial-count:candidates-ignored", "trial-count:records-ignored"),
    ),
}
"""Each named test runs its control on the module and on every mutant it names."""


@cache
def mutant(name: str) -> ModuleType:
    """The ledger's source with one mutation, compiled in memory under a private module name."""
    module_name = "lab_ledger_mutant_" + "".join(c if c.isalnum() else "_" for c in name)
    module = ModuleType(module_name)
    sys.modules[module_name] = module
    try:
        exec(compile(MUTANTS[name](SOURCE), lab_ledger.__file__, "exec"), module.__dict__)  # noqa: S102
    finally:
        del sys.modules[module_name]
    return module


def killed(test_name: str) -> None:
    """The control passes on the unmutated copy; every named mutant turns it RED."""
    control, names = KILLED_BY[test_name]
    control(mutant("identity"))
    for name in names:
        with pytest.raises(AssertionError):
            control(mutant(name))


# --------------------------------------------------------------------------- killing tests


def test_failed_and_aborted_runs_count_and_n_never_decreases() -> None:
    killed("test_failed_and_aborted_runs_count_and_n_never_decreases")


def test_ingest_refuses_an_unregistered_job() -> None:
    killed("test_ingest_refuses_an_unregistered_job")


def test_ingest_recomputes_dsr_and_pbo() -> None:
    killed("test_ingest_recomputes_dsr_and_pbo")


def test_a_window_change_is_a_new_trial() -> None:
    killed("test_a_window_change_is_a_new_trial")


def test_verify_chain_refuses_a_broken_prev_link_and_a_wrong_genesis() -> None:
    killed("test_verify_chain_refuses_a_broken_prev_link_and_a_wrong_genesis")


def test_a_row_cannot_record_another_n() -> None:
    killed("test_a_row_cannot_record_another_n")


def test_a_rewritten_ledger_is_not_an_extension() -> None:
    killed("test_a_rewritten_ledger_is_not_an_extension")


def test_cost_and_model_variants_of_one_point_are_one_trial() -> None:
    killed("test_cost_and_model_variants_of_one_point_are_one_trial")


def test_verify_chain_refuses_a_tampered_reordered_or_dropped_row() -> None:
    killed("test_verify_chain_refuses_a_tampered_reordered_or_dropped_row")


def test_a_run_row_needs_its_exact_registered_grid_point() -> None:
    killed("test_a_run_row_needs_its_exact_registered_grid_point")


def test_an_experiment_is_registered_once() -> None:
    killed("test_an_experiment_is_registered_once")


def test_ingest_refuses_a_seal_mismatch() -> None:
    killed("test_ingest_refuses_a_seal_mismatch")


def test_ingest_requires_exactly_the_registered_grid_of_trials() -> None:
    killed("test_ingest_requires_exactly_the_registered_grid_of_trials")


def test_every_mutant_changes_the_source_and_is_killed_by_a_named_test() -> None:
    for name, transform in MUTANTS.items():
        assert (transform(SOURCE) == SOURCE) == (name == "identity"), name
    named = {name for _, names in KILLED_BY.values() for name in names}
    assert named == set(MUTANTS) - {"identity"}
    for test_name in KILLED_BY:
        assert callable(globals()[test_name]), test_name


# --------------------------------------------------------------------------- goldens and rules


def test_genesis_and_domain_are_pinned_literals() -> None:
    assert lab_ledger.LEDGER_DOMAIN == b"lab-trial-ledger-v1\n"
    assert lab_ledger.GENESIS_SHA256 == GENESIS_LITERAL
    assert lab_ledger.verify_chain(()) == lab_ledger.LedgerHead(
        row_count=0, head_sha256=GENESIS_LITERAL, trial_count=0
    )


def test_row_sha256_is_domain_separated_over_prev_and_canonical_body() -> None:
    m = lab_ledger
    spec = experiment("exp-a")
    rows = chain(
        m,
        registered(m, spec, P1),
        ran(m, "RUN_COMPLETED", spec, P1),
        imported(m, parameters=HASH_C),
    )
    prev = GENESIS_LITERAL
    for row in rows:
        body = row.body.canonical_bytes()
        expected = hashlib.sha256(
            b"lab-trial-ledger-v1\n" + prev.encode("ascii") + b"\n" + body
        ).hexdigest()
        assert (row.body.prev_sha256, row.sha256) == (prev, expected)
        assert row.sha256 != hashlib.sha256(body).hexdigest()
        prev = row.sha256
    assert counts(rows) == [0, 1, 2]


def test_rows_round_trip_through_canonical_bytes() -> None:
    m = lab_ledger
    spec = experiment("exp-a")
    rows = chain(
        m,
        registered(m, spec, P1, P2),
        ran(m, "RUN_FAILED", spec, P2),
        ran(m, "RUN_COMPLETED", spec, P1),
        imported(m, window=LATER),
    )
    decoded = tuple(lab_ledger.LedgerRow.from_bytes(row.canonical_bytes()) for row in rows)
    assert decoded == rows
    assert lab_ledger.verify_chain(decoded) == lab_ledger.verify_chain(rows)
    assert [row.body.entry.kind for row in decoded] == [
        "REGISTERED",
        "RUN_FAILED",
        "RUN_COMPLETED",
        "RESEARCH_IMPORT",
    ]


def test_registration_grid_and_run_entry_rules() -> None:
    spec = experiment("exp-a")
    point = lab_ledger.GridPoint
    first = point(trial_ref="trial-0001", parameters_sha256=HASH_B)
    second = point(trial_ref="trial-0002", parameters_sha256=HASH_C)
    same_parameters = point(trial_ref="trial-0002", parameters_sha256=HASH_B)
    for grid, message in (
        ((second, first), "ordered by trial_ref"),
        ((first, first), "ordered by trial_ref"),
        ((first, same_parameters), "distinct parameters"),
    ):
        with pytest.raises(ValidationError, match=message):
            lab_ledger.Registration(kind="REGISTERED", experiment=spec, grid=grid)
    oversized = tuple(
        point(trial_ref=f"t-{n:04d}", parameters_sha256=f"{n:064x}")
        for n in range(lab_ledger.MAX_GRID_POINTS + 1)
    )
    assert lab_ledger.MAX_GRID_POINTS == 256
    for size_refused in ((), oversized):
        with pytest.raises(ValidationError):
            lab_ledger.Registration(kind="REGISTERED", experiment=spec, grid=size_refused)
    for kind, seal in (("RUN_COMPLETED", None), ("RUN_FAILED", HASH_D), ("RUN_ABORTED", HASH_D)):
        run = {"kind": kind, "job": job(spec, P1), "seal_sha256": seal}
        with pytest.raises(ValidationError, match="cites its RunSeal"):
            lab_ledger.RunEntry.model_validate(run)


def test_trial_identity_ignores_shard_and_model_versions_but_not_parameters() -> None:
    spec = experiment("exp-a")
    base = lab_ledger.trial_key(job(spec, P1))
    assert base == lab_ledger.TrialKey(
        rule_spec_sha256=HASH_A,
        parameters_sha256=HASH_B,
        window=WINDOW,
        universe_rule_sha256=HASH_B,
    )
    assert lab_ledger.trial_key(job(spec, P1, shard=3)) == base
    cost = experiment("exp-c", versions=models(cost="cost-v2"))
    assert lab_ledger.trial_key(job(cost, P1)) == base
    assert lab_ledger.trial_key(job(spec, P2)) != base
    assert lab_ledger.trial_key(job(experiment("exp-a", window=LATER), P1)) != base
    assert lab_ledger.trial_id(base) == base.digest()


def test_research_imports_count_by_trial_key() -> None:
    """Synthetic shape of the SL-C1 import (runs x configurations x signs), not its data."""
    m = lab_ledger

    def entry(run: int, config: int, sign: str, window: TimeWindow) -> Any:
        parameters = hashlib.sha256(f"config {config} {sign}".encode("ascii")).hexdigest()
        ref = f"research run {run} config {config} {sign}"
        return imported(m, window=window, parameters=parameters, ref=ref)

    grid = [(run, config, sign) for run in range(3) for config in range(2) for sign in ("+", "-")]
    shared = chain(m, *(entry(*cell, WINDOW) for cell in grid))
    per_run = chain(
        m,
        *(
            entry(run, config, sign, TimeWindow(start_ns=run * 1000, end_ns=run * 1000 + 1000))
            for run, config, sign in grid
        ),
    )
    assert (len(shared), lab_ledger.verify_chain(shared).trial_count) == (12, 4)
    assert (len(per_run), lab_ledger.verify_chain(per_run).trial_count) == (12, 12)


def test_effective_trial_count_is_complete_linkage_at_an_explicit_rho() -> None:
    rows = (
        CandidateBlocks(candidate_ref="a", scores=(D(1), D(2), D(3), D(4))),
        CandidateBlocks(candidate_ref="b", scores=(D(2), D(4), D(6), D(8))),
        CandidateBlocks(candidate_ref="c", scores=(D(1), D(-1), D(1), D(-1))),
    )
    # corr(a, b) = 1 and |corr(a, c)| = |corr(b, c)| = 2 / sqrt(20), about 0.447.
    assert lab_ledger.effective_trial_count(rows, rho=D("0.8")) == 2
    assert lab_ledger.effective_trial_count(rows, rho=D("0.45")) == 2
    assert lab_ledger.effective_trial_count(rows, rho=D("0.4")) == 1
    parameter = inspect.signature(lab_ledger.effective_trial_count).parameters["rho"]
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter.default is inspect.Parameter.empty


def test_honest_bundle_statistics_are_the_bt7_kernel_values() -> None:
    truth = honest()
    family, total = truth["stress.dsr_family"], truth["stress.dsr_global"]
    assert truth["stress.pbo"] == D("0.666666666667")
    assert family is not None
    assert total is not None
    assert family > total


def test_ingest_accept_is_appended_by_the_caller_and_a_broken_ledger_raises() -> None:
    m = lab_ledger
    spec = experiment("exp-a")
    rows = chain(m, registered(m, spec, P1, P2))
    the_job = job(spec, P1)
    manifest = RunManifest.for_job(the_job)
    bundle = records(the_job, honest(), trials=1, reports=1)
    seal = RunSeal.build(the_job, manifest, bundle)
    stated = inputs(m, GRID_REFS)
    accepted = lab_ledger.ingest_verdict(rows, the_job, manifest, bundle, seal, stated)
    assert accepted == lab_ledger.IngestVerdict(code=lab_ledger.IngestCode.ACCEPT, mismatched=())
    completed = lab_ledger.RunEntry(kind="RUN_COMPLETED", job=the_job, seal_sha256=seal.sha256)
    assert counts(grown(m, rows, completed)) == [0, 1]
    broken = (resealed(m, rows[0], prev_sha256=HASH_E),)
    with pytest.raises(lab_ledger.LedgerError, match="WRONG_GENESIS"):
        lab_ledger.ingest_verdict(broken, the_job, manifest, bundle, seal, stated)
    listed: Any = list(bundle)
    with pytest.raises(TypeError, match="immutable tuple"):
        lab_ledger.ingest_verdict(rows, the_job, manifest, listed, seal, stated)


def test_ledger_inputs_are_exact_typed_tuples() -> None:
    m = lab_ledger
    rows = chain(m, imported(m))
    as_list: Any = list(rows)
    head: Any = lab_ledger.verify_chain(rows).model_dump()
    not_an_entry: Any = (imported(m).trial,)
    with pytest.raises(TypeError, match="immutable tuple"):
        lab_ledger.verify_chain(as_list)
    with pytest.raises(TypeError, match="immutable tuple"):
        lab_ledger.extend_ledger(rows, as_list)
    with pytest.raises(TypeError, match="exact Registration"):
        lab_ledger.extend_ledger(rows, not_an_entry)
    with pytest.raises(TypeError, match="exact LedgerHead"):
        lab_ledger.require_extension(rows, head)
    empty = lab_ledger.verify_chain(())
    assert lab_ledger.require_extension(rows, empty) == lab_ledger.verify_chain(rows)


def test_ingest_verdict_names_only_recompute_mismatches_in_table_order() -> None:
    code, metric = lab_ledger.IngestCode, LabGateMetric
    assert lab_ledger.RECOMPUTED_METRICS == ALL_RECOMPUTED
    cases: tuple[tuple[lab_ledger.IngestCode, tuple[LabGateMetric, ...]], ...] = (
        (code.ACCEPT, (metric.PBO,)),
        (code.SEAL_MISMATCH, (metric.DSR_FAMILY,)),
        (code.RECOMPUTE_MISMATCH, ()),
        (code.RECOMPUTE_MISMATCH, (metric.PBO, metric.DSR_FAMILY)),
        (code.RECOMPUTE_MISMATCH, (metric.PBO, metric.PBO)),
    )
    for refused_code, named in cases:
        with pytest.raises(ValidationError, match="table order"):
            lab_ledger.IngestVerdict(code=refused_code, mismatched=named)
    named_pbo = lab_ledger.IngestVerdict(
        code=code.RECOMPUTE_MISMATCH, mismatched=(metric.DSR_GLOBAL, metric.PBO)
    )
    assert named_pbo.mismatched == ("stress.dsr_global", "stress.pbo")


def test_the_module_is_pure_and_holds_no_default() -> None:
    tree = ast.parse(SOURCE)
    imported_modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            imported_modules.add(node.module)
        elif isinstance(node, ast.FunctionDef):
            assert not node.args.defaults, node.name
            assert not any(node.args.kw_defaults), node.name
        elif isinstance(node, ast.ClassDef):
            fields = [item for item in node.body if isinstance(item, ast.AnnAssign)]
            assert all(item.value is None for item in fields), node.name
    assert imported_modules == {
        "hashlib",
        "dataclasses",
        "decimal",
        "enum",
        "typing",
        "pydantic",
        "trader_domain.lab_gate",
        "trader_domain.lab_records",
        "trader_domain.lab_spec",
        "trader_domain.lab_stats",
        "trader_domain.lab_vocab",
        "trader_domain.learn_records",
        "trader_domain.risk_records",
    }
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not calls & {"open", "float", "print", "input", "hash", "id", "round", "exec", "eval"}
