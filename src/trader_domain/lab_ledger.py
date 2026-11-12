"""P12 BT8 trial ledger of record (IP12-07) and the BundleIngest verdict (pure L0).

PLAN 4.5 "Trial ledger" and BT8. The ledger is an append-only chain of rows. A row's sha256
covers a domain tag, its predecessor's sha256 and its canonical body, so ``verify_chain`` refuses
a tampered, reordered or dropped row and a foreign genesis. Every row states N, the number of
distinct trials ledgered up to and including it.

* A trial is one distinct (rule_spec_sha256, parameters_sha256, window, universe_rule_sha256).
  Cost, fill and latency model versions, seeds, shards and split plans are not part of it, so
  model variants of one grid point are the same trial; a window change is a new trial.
* REGISTERED pre-registers one ExperimentSpec with its grid points; it is not a trial.
  RUN_COMPLETED, RUN_FAILED and RUN_ABORTED name a job of a registered grid point of that exact
  pre-registration (any other run row is refused); RESEARCH_IMPORT names a research-script trial
  directly. All four count: a failed or aborted run is a trial, and N never decreases.
* A rewritten chain is internally consistent again, so only the head the caller accepted before
  detects it: ``require_extension`` refuses rows that do not extend that head.
* N_eff is the number of complete-linkage clusters of ``lab_stats.correlation_clusters`` over
  supplied CandidateBlocks at an explicit |rho|.

``ingest_verdict`` judges one sealed bundle against the verified ledger, in this order:
UNREGISTERED_JOB (the job's exact pre-registration or grid point is not ledgered), SEAL_MISMATCH
(``RunSeal.verify``), TRIAL_COUNT_MISMATCH (the bundle holds exactly one TRIAL row and its PBO
candidates are exactly the registered grid), RECOMPUTE_MISMATCH (the report's stress.dsr_family,
stress.dsr_global or stress.pbo differs from ``deflation_report`` / ``pbo_cscv`` on the supplied
inputs; a kernel None must be reported as null), else ACCEPT. A broken ledger raises LedgerError.
The DSR search sizes are supplied inputs: binding them to this ledger's N or N_eff is the
caller's (LE12). ACCEPT writes nothing; the caller appends the RUN_COMPLETED row.

No database, I/O, clock, entropy, configuration or default lives here; the Store repository and
the SL-C1 research import are not part of this module. A hash references supplied evidence: it
proves neither that the evidence was executed nor who delivered it.
"""

import hashlib
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Final, Literal, Self

from pydantic import Field, StrictInt, model_validator

from trader_domain.lab_gate import LabGateMetric
from trader_domain.lab_records import (
    BacktestTradeRecord,
    ExperimentRecord,
    FillAuditRecord,
    LabRecord,
    ReportRecord,
    RunSeal,
    TrialRecord,
)
from trader_domain.lab_spec import ExperimentSpec, JobSpec, RunManifest, TimeWindow
from trader_domain.lab_stats import (
    MAX_CANDIDATES,
    CandidateBlocks,
    SearchSize,
    correlation_clusters,
    deflation_report,
    pbo_cscv,
)
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_records import LearningRawDecimal
from trader_domain.risk_records import Sha256Hex

LEDGER_DOMAIN: Final = b"lab-trial-ledger-v1\n"
GENESIS_SHA256: Final = hashlib.sha256(LEDGER_DOMAIN + b"genesis\n").hexdigest()
"""The predecessor of the first row, derived from the domain tag: no other chain's head."""
MAX_GRID_POINTS: Final = MAX_CANDIDATES
"""A registered grid is the PBO candidate set of its bundles (BT8), so it has the kernel bound."""
RECOMPUTED_METRICS: Final = (
    LabGateMetric.DSR_FAMILY,
    LabGateMetric.DSR_GLOBAL,
    LabGateMetric.PBO,
)
"""The report metrics BundleIngest recomputes with the L0 kernel, in this order."""


class TrialKey(LabModel):
    """One trial (PLAN 4.5); no model version, seed, shard or split plan takes part in it."""

    rule_spec_sha256: Sha256Hex
    parameters_sha256: Sha256Hex
    window: TimeWindow
    universe_rule_sha256: Sha256Hex


class GridPoint(LabModel):
    trial_ref: Ref
    parameters_sha256: Sha256Hex


class Registration(LabModel):
    """REGISTERED: one pre-registration and its grid, chained before any of its jobs runs."""

    kind: Literal["REGISTERED"]
    experiment: ExperimentSpec
    grid: Annotated[tuple[GridPoint, ...], Field(min_length=1, max_length=MAX_GRID_POINTS)]

    @model_validator(mode="after")
    def _grid_identity(self) -> Self:
        refs = tuple(point.trial_ref for point in self.grid)
        if tuple(sorted(dict.fromkeys(refs))) != refs:
            raise ValueError("grid points occur once each, ordered by trial_ref")
        if len(dict.fromkeys(point.parameters_sha256 for point in self.grid)) != len(refs):
            raise ValueError("two grid points of one experiment have distinct parameters")
        return self


class RunEntry(LabModel):
    """A run of one registered grid point; a failed or aborted run is a trial too."""

    kind: Literal["RUN_COMPLETED", "RUN_FAILED", "RUN_ABORTED"]
    job: JobSpec
    seal_sha256: Sha256Hex | None

    @model_validator(mode="after")
    def _completed_cites_its_seal(self) -> Self:
        if (self.kind == "RUN_COMPLETED") != (self.seal_sha256 is not None):
            raise ValueError("a completed run cites its RunSeal; a failed or aborted run has none")
        return self


class ResearchImport(LabModel):
    """RESEARCH_IMPORT: a research-script trial run outside the lab, counted all the same."""

    kind: Literal["RESEARCH_IMPORT"]
    trial: TrialKey
    research_ref: Ref
    evidence_sha256: Sha256Hex


type LedgerEntry = Registration | RunEntry | ResearchImport

_ENTRY_TYPES: Final = (Registration, RunEntry, ResearchImport)
_RECORD_TYPES: Final = (
    ExperimentRecord,
    TrialRecord,
    BacktestTradeRecord,
    ReportRecord,
    FillAuditRecord,
)


class LedgerBody(LabModel):
    sequence: Nanoseconds
    prev_sha256: Sha256Hex
    trial_count: Nanoseconds
    entry: Annotated[Registration | RunEntry | ResearchImport, Field(discriminator="kind")]


class LedgerRow(LabModel):
    body: LedgerBody
    sha256: Sha256Hex


class LedgerHead(LabModel):
    """What a verified chain states: its length, its last sha256 and N."""

    row_count: Nanoseconds
    head_sha256: Sha256Hex
    trial_count: Nanoseconds


class LedgerCode(StrEnum):
    TAMPERED = "TAMPERED"
    SEQUENCE_GAP = "SEQUENCE_GAP"
    WRONG_GENESIS = "WRONG_GENESIS"
    BROKEN_LINK = "BROKEN_LINK"
    DUPLICATE_REGISTRATION = "DUPLICATE_REGISTRATION"
    UNREGISTERED = "UNREGISTERED"
    COUNT_MISMATCH = "COUNT_MISMATCH"
    NOT_EXTENSION = "NOT_EXTENSION"


class LedgerError(ValueError):
    """A refused ledger: ``sequence`` is the first refused row, or the accepted head's length."""

    def __init__(self, code: LedgerCode, sequence: int) -> None:
        super().__init__(f"trial ledger {code.value} at row {sequence}")
        self.code = code
        self.sequence = sequence


def row_sha256(body: LedgerBody) -> str:
    """sha256 of the domain tag, the predecessor's sha256 and the canonical body."""
    checked = LedgerBody.model_validate(body)
    digest = hashlib.sha256(LEDGER_DOMAIN)
    digest.update(checked.prev_sha256.encode("ascii") + b"\n")
    digest.update(checked.canonical_bytes())
    return digest.hexdigest()


def trial_key(job: JobSpec) -> TrialKey:
    """The trial one job runs; its model versions, seed and shard are not part of it."""
    checked = JobSpec.model_validate(job)
    return TrialKey(
        rule_spec_sha256=checked.experiment.rule_spec_sha256,
        parameters_sha256=checked.parameters_sha256,
        window=checked.experiment.window,
        universe_rule_sha256=checked.experiment.universe_rule_sha256,
    )


def trial_id(key: TrialKey) -> str:
    """One trial's identity: the content digest of its whole key."""
    return TrialKey.model_validate(key).digest()


def effective_trial_count(candidates: tuple[CandidateBlocks, ...], *, rho: Decimal) -> int:
    """N_eff (PLAN 4.5): complete-linkage clusters of the supplied series at the explicit |rho|."""
    return len(correlation_clusters(candidates, rho=rho))


@dataclass(slots=True)
class _State:
    sequence: int
    head: str
    registrations: dict[str, Registration]
    trials: set[str]


def _grid(state: _State, experiment: ExperimentSpec) -> tuple[GridPoint, ...]:
    """The grid of exactly this pre-registration; empty when it is not ledgered."""
    registration = state.registrations.get(experiment.experiment_ref)
    if registration is None or registration.experiment.digest() != experiment.digest():
        return ()
    return registration.grid


def _point(job: JobSpec) -> GridPoint:
    return GridPoint(trial_ref=job.trial_ref, parameters_sha256=job.parameters_sha256)


def _registered(state: _State, job: JobSpec) -> bool:
    return _point(job) in _grid(state, job.experiment)


def _counted(entry: LedgerEntry) -> str | None:
    """The trial a row adds to N: every run outcome and research import, never a registration."""
    if isinstance(entry, Registration):
        return None
    if isinstance(entry, ResearchImport):
        return trial_id(entry.trial)
    return trial_id(trial_key(entry.job))


def _count_after(trials: set[str], trial: str | None) -> int:
    """N after a row: one more only for a trial not ledgered before."""
    if trial is None or trial in trials:
        return len(trials)
    return len(trials) + 1


def _admit(state: _State, entry: LedgerEntry, sequence: int) -> None:
    """One registration per experiment; a run only for a registered grid point."""
    if isinstance(entry, Registration):
        if entry.experiment.experiment_ref in state.registrations:
            raise LedgerError(LedgerCode.DUPLICATE_REGISTRATION, sequence)
    elif isinstance(entry, RunEntry) and not _registered(state, entry.job):
        raise LedgerError(LedgerCode.UNREGISTERED, sequence)


def _step(state: _State, row: LedgerRow) -> None:
    """Admit one row after the verified rows before it, or raise its first refusal."""
    body = row.body
    if row.sha256 != row_sha256(body):
        raise LedgerError(LedgerCode.TAMPERED, body.sequence)
    if body.sequence != state.sequence:
        raise LedgerError(LedgerCode.SEQUENCE_GAP, body.sequence)
    if body.prev_sha256 != state.head:
        code = LedgerCode.WRONG_GENESIS if state.sequence == 0 else LedgerCode.BROKEN_LINK
        raise LedgerError(code, body.sequence)
    _admit(state, body.entry, body.sequence)
    trial = _counted(body.entry)
    if body.trial_count != _count_after(state.trials, trial):
        raise LedgerError(LedgerCode.COUNT_MISMATCH, body.sequence)
    if trial is not None:
        state.trials.add(trial)
    if isinstance(body.entry, Registration):
        state.registrations[body.entry.experiment.experiment_ref] = body.entry
    state.sequence += 1
    state.head = row.sha256


def _replay(rows: tuple[LedgerRow, ...]) -> _State:
    if type(rows) is not tuple:
        raise TypeError("the ledger is an immutable tuple of rows")
    state = _State(sequence=0, head=GENESIS_SHA256, registrations={}, trials=set())
    for row in rows:
        if type(row) is not LedgerRow:
            raise TypeError("ledger rows are exact LedgerRow values")
        _step(state, LedgerRow.model_validate(row))
    return state


def verify_chain(rows: tuple[LedgerRow, ...]) -> LedgerHead:
    """The head the rows state, or LedgerError for their first refused row."""
    state = _replay(rows)
    return LedgerHead(
        row_count=state.sequence, head_sha256=state.head, trial_count=len(state.trials)
    )


def require_extension(rows: tuple[LedgerRow, ...], accepted: LedgerHead) -> LedgerHead:
    """The verified head of rows that extend the head accepted before, so N never decreases."""
    if type(accepted) is not LedgerHead:
        raise TypeError("the accepted head is an exact LedgerHead")
    if verify_chain(rows[: accepted.row_count]) != accepted:
        raise LedgerError(LedgerCode.NOT_EXTENSION, accepted.row_count)
    return verify_chain(rows)


def extend_ledger(
    rows: tuple[LedgerRow, ...], entries: tuple[LedgerEntry, ...]
) -> tuple[LedgerRow, ...]:
    """The sealed rows that append ``entries`` to the verified ``rows``; the caller stores them."""
    state = _replay(rows)
    if type(entries) is not tuple:
        raise TypeError("ledger entries are an immutable tuple")
    sealed: list[LedgerRow] = []
    for entry in entries:
        if type(entry) not in _ENTRY_TYPES:
            raise TypeError("a ledger entry is an exact Registration, RunEntry or ResearchImport")
        body = LedgerBody(
            sequence=state.sequence,
            prev_sha256=state.head,
            trial_count=_count_after(state.trials, _counted(entry)),
            entry=entry,
        )
        row = LedgerRow(body=body, sha256=row_sha256(body))
        _step(state, row)
        sealed.append(row)
    return tuple(sealed)


class IngestCode(StrEnum):
    ACCEPT = "ACCEPT"
    UNREGISTERED_JOB = "UNREGISTERED_JOB"
    SEAL_MISMATCH = "SEAL_MISMATCH"
    TRIAL_COUNT_MISMATCH = "TRIAL_COUNT_MISMATCH"
    RECOMPUTE_MISMATCH = "RECOMPUTE_MISMATCH"


class IngestVerdict(LabModel):
    """ACCEPT or the first refusal; a recompute mismatch names the metrics that differ."""

    code: IngestCode
    mismatched: tuple[LabGateMetric, ...]

    @model_validator(mode="after")
    def _named_mismatches(self) -> Self:
        ordered = tuple(metric for metric in RECOMPUTED_METRICS if metric in self.mismatched)
        recompute = self.code is IngestCode.RECOMPUTE_MISMATCH
        if ordered != self.mismatched or recompute != bool(self.mismatched):
            raise ValueError("only a recompute mismatch names its metrics, once, in table order")
        return self


class RecomputeInputs(LabModel):
    """The explicit lab_stats inputs a report's gate statistics claim; nothing is defaulted."""

    sharpe: LearningRawDecimal
    family: SearchSize
    global_search: SearchSize
    effective_t: LearningRawDecimal
    skewness: LearningRawDecimal
    kurtosis: LearningRawDecimal
    candidates: Annotated[
        tuple[CandidateBlocks, ...], Field(min_length=1, max_length=MAX_CANDIDATES)
    ]
    minimum_candidates: Annotated[StrictInt, Field(ge=1, le=MAX_CANDIDATES)]
    cash_dominance_max: Annotated[LearningRawDecimal, Field(ge=0, le=1)]


def _sealed(
    seal: RunSeal, job: JobSpec, manifest: RunManifest, records: tuple[LabRecord, ...]
) -> bool:
    try:
        return seal.verify(job, manifest, records)
    except ValueError:
        return False


def _complete(
    grid: tuple[GridPoint, ...], records: tuple[LabRecord, ...], inputs: RecomputeInputs
) -> bool:
    """One TRIAL row, and the PBO candidates are exactly the registered grid."""
    trials = tuple(record for record in records if isinstance(record, TrialRecord))
    candidates = tuple(sorted(row.candidate_ref for row in inputs.candidates))
    return len(trials) == 1 and candidates == tuple(point.trial_ref for point in grid)


def _recomputed(inputs: RecomputeInputs) -> tuple[tuple[LabGateMetric, Decimal | None], ...]:
    deflation = deflation_report(
        inputs.sharpe,
        family=inputs.family,
        global_search=inputs.global_search,
        effective_t=inputs.effective_t,
        skewness=inputs.skewness,
        kurtosis=inputs.kurtosis,
    )
    pbo = pbo_cscv(
        inputs.candidates,
        minimum_candidates=inputs.minimum_candidates,
        cash_dominance_max=inputs.cash_dominance_max,
    )
    family = None if deflation.family is None else deflation.family.probability
    total = None if deflation.global_search is None else deflation.global_search.probability
    return (
        (LabGateMetric.DSR_FAMILY, family),
        (LabGateMetric.DSR_GLOBAL, total),
        (LabGateMetric.PBO, pbo.probability),
    )


def _mismatches(
    records: tuple[LabRecord, ...], inputs: RecomputeInputs
) -> tuple[LabGateMetric, ...]:
    """The recomputed metrics the bundle's one report does not state exactly (absent included)."""
    expected = _recomputed(inputs)
    reports = tuple(record for record in records if isinstance(record, ReportRecord))
    if len(reports) != 1:
        return RECOMPUTED_METRICS
    observed = {metric.name: metric.value for metric in reports[0].metrics}
    return tuple(
        name for name, value in expected if name not in observed or observed[name] != value
    )


def ingest_verdict(
    rows: tuple[LedgerRow, ...],
    job: JobSpec,
    manifest: RunManifest,
    records: tuple[LabRecord, ...],
    seal: RunSeal,
    inputs: RecomputeInputs,
) -> IngestVerdict:
    """Judge one sealed bundle against the verified ledger; the verdict writes nothing."""
    checked = ((JobSpec, job), (RunManifest, manifest), (RunSeal, seal), (RecomputeInputs, inputs))
    for model, value in checked:
        if type(value) is not model:
            raise TypeError("ingest takes its exact typed job, manifest, seal and inputs")
        model.model_validate(value)
    if type(records) is not tuple or any(type(row) not in _RECORD_TYPES for row in records):
        raise TypeError("bundle records are an immutable tuple of exact lab records")
    grid = _grid(_replay(rows), job.experiment)
    if _point(job) not in grid:
        return IngestVerdict(code=IngestCode.UNREGISTERED_JOB, mismatched=())
    if not _sealed(seal, job, manifest, records):
        return IngestVerdict(code=IngestCode.SEAL_MISMATCH, mismatched=())
    if not _complete(grid, records, inputs):
        return IngestVerdict(code=IngestCode.TRIAL_COUNT_MISMATCH, mismatched=())
    mismatched = _mismatches(records, inputs)
    if mismatched:
        return IngestVerdict(code=IngestCode.RECOMPUTE_MISMATCH, mismatched=mismatched)
    return IngestVerdict(code=IngestCode.ACCEPT, mismatched=())
