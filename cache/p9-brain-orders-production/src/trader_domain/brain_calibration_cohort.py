"""Pure L0 original-journal recorded-facts audit; no scoring or qualified rows.

Every observation remains TIMING_UNQUALIFIED and CLI_MAJOR_UNQUALIFIED. A verified
GENESIS chain binds submitted content/order, not source truth, time availability,
anchor continuity or exact role-visible input. Cutoff compares recorded UTC only.
Native typed pack graphs remain owner-trusted inputs. Serialization uses
warnings="error" before strict revalidation and refuses serialization warnings;
this is not arbitrary-object isolation or an unbounded-allocation guarantee.
"""

from collections import Counter
from dataclasses import asdict, dataclass
from typing import NoReturn

from pydantic import TypeAdapter

from trader_domain.brain_outputs import ForecastStatus, OutputSchemaId
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallRecord,
    BrainRecord,
    ChainError,
    ChainFault,
    CheckpointRecord,
    CheckpointRecordV2,
    CheckStatus,
    CycleFinishedRecord,
    CycleStartedRecord,
    CycleStartedRecordV2,
    DayAnchorRecord,
    DecisionRecord,
    DecisionRecordV3,
    JournalEntry,
    JournalRecord,
    LabelKind,
    NativeOutcomeLabel,
    OutcomeLabelRecord,
    OutcomeLabelRecordV2,
    OutcomeLabelRecordV3,
    PredictionRecord,
    verify_chain,
)
from trader_domain.brain_scoring import ScoreCell
from trader_domain.brain_targets import TARGET_VERSION
from trader_domain.brain_wire import CallOutcome, CallPurpose, UtcNs
from trader_domain.canonical_json import canonical_bytes, canonical_sha256

type Fact = str | int | bool | tuple[Fact, ...] | None
type Facts = tuple[tuple[str, Fact], ...]
_UTC = TypeAdapter(UtcNs)
_CODES = frozenset({"INPUT", "CHAIN", "HEAD", "UNAVAILABLE"})
_BASE = frozenset({"TIMING_UNQUALIFIED", "CLI_MAJOR_UNQUALIFIED"})
_H1, _H4 = 3600, 14400


@dataclass(frozen=True, slots=True)
class _Ref:
    position: int
    record_hash: str
    kind: str
    at_utc_ns: int
    flags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Group:
    kind: str
    logical_id: str
    body_hashes: tuple[str, ...]
    refs: tuple[_Ref, ...]

    @property
    def ambiguous(self) -> bool:
        """Whether the group has other than one distinct body hash."""
        return len(self.body_hashes) != 1


@dataclass(frozen=True, slots=True)
class _Pack:
    market_sha256: str
    pack_ref: str
    full_sha256: str
    as_of_exch_ms: int
    symbols: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Observation:
    prediction_id: str
    flags: tuple[str, ...]
    facts: Facts
    prediction_refs: tuple[_Ref, ...]
    cycle_refs: tuple[_Ref, ...]
    call_refs: tuple[_Ref, ...]
    label_refs: tuple[_Ref, ...]
    pack_variant_hashes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Diagnostic:
    logical_id: str
    flags: tuple[str, ...]
    facts: Facts
    refs: tuple[_Ref, ...]


@dataclass(frozen=True, slots=True)
class _Count:
    unit: str
    name: str
    count: int


@dataclass(frozen=True, slots=True)
class CohortAudit:
    """Deeply immutable recorded-fact report, with no fitted/scored/qualified row."""

    head_sha256: str
    cutoff_utc_ns: int
    declared_cell: Facts
    source_refs: tuple[_Ref, ...]
    groups: tuple[_Group, ...]
    packs: tuple[_Pack, ...]
    observations: tuple[_Observation, ...]
    call_attempts: tuple[_Diagnostic, ...]
    labels: tuple[_Diagnostic, ...]
    requested_scopes: tuple[_Diagnostic, ...]
    markers: tuple[_Diagnostic, ...]
    coverage: tuple[_Count, ...]

    def view(self) -> dict[str, object]:
        """A fresh native view, not a new journal/wire schema or original record dump."""
        return asdict(self)

    def sha256(self) -> str:
        """Hash a fresh canonical report view, without source-truth attestation."""
        return canonical_sha256(self.view())


class CohortContractError(ValueError):
    """Fixed refusal; foreign chain detail/record/model output is never included."""

    __slots__ = ("code", "fault", "position")

    def __init__(self, code: str, position: int | None = None, fault: str | None = None) -> None:
        self.code = code if type(code) is str and code in _CODES else "INPUT"
        self.position = position if type(position) is int and position >= 0 else None
        self.fault = (
            fault if type(fault) is str and any(fault == f.value for f in ChainFault) else None
        )
        super().__init__("cohort audit refused: " + self.code)


def _refuse(code: str, position: int | None, fault: str | None) -> NoReturn:
    raise CohortContractError(code, position, fault)


def _tuple(value: object) -> bool:
    return type(value) is tuple


def _sha(value: object) -> bool:
    return (
        type(value) is str
        and len(value) == len(GENESIS_HASH)
        and all(c in "0123456789abcdef" for c in value)
    )


def _logical(record: JournalRecord) -> str | None:
    if isinstance(record, (CycleStartedRecord, CycleStartedRecordV2)):
        return record.cycle_id
    if type(record) is AiCallRecord:
        return record.request_id
    if type(record) is PredictionRecord:
        return record.prediction_id
    if isinstance(record, (OutcomeLabelRecord, OutcomeLabelRecordV2, OutcomeLabelRecordV3)):
        return record.label_id
    return None


def _references(entries: tuple[JournalEntry, ...], cutoff: int) -> tuple[_Ref, ...]:
    result = []
    previous = None
    for position, entry in enumerate(entries):
        flags = set()
        at = entry.record.at_utc_ns
        if at > cutoff:
            flags.add("AFTER_CUTOFF")
        if previous is not None and at < previous:
            flags.add("UTC_BACKSTEP")
        result.append(
            _Ref(position, entry.record_hash, entry.record.kind.value, at, tuple(sorted(flags)))
        )
        previous = at
    return tuple(result)


def _groups(
    entries: tuple[JournalEntry, ...], refs: tuple[_Ref, ...]
) -> tuple[tuple[_Group, ...], dict[str, JournalRecord]]:
    pending: dict[tuple[str, str], list[tuple[bytes, _Ref, JournalRecord]]] = {}
    for entry, ref in zip(entries, refs, strict=True):
        logical = _logical(entry.record)
        if logical is not None and isinstance(
            entry.record,
            (BrainRecord, CycleStartedRecordV2, OutcomeLabelRecordV2, OutcomeLabelRecordV3),
        ):
            pending.setdefault((entry.record.kind.value, logical), []).append(
                (canonical_bytes(entry.record.body()), ref, entry.record)
            )
    groups = []
    unique: dict[str, JournalRecord] = {}
    for (kind, logical), offered in sorted(pending.items()):
        bodies = {body for body, _, _ in offered}
        hashes = tuple(sorted({canonical_sha256(record.body()) for _, _, record in offered}))
        group = _Group(kind, logical, hashes, tuple(ref for _, ref, _ in offered))
        groups.append(group)
        # Selection is allowed only after complete canonical bodies are identical.
        if len(bodies) == 1:
            unique[logical] = offered[0][2]
    return tuple(groups), unique


def _pack_lookup(
    packs: tuple[EvidencePack, ...],
) -> tuple[tuple[_Pack, ...], dict[tuple[str, str], tuple[EvidencePack, ...]]]:
    native: dict[str, tuple[_Pack, EvidencePack]] = {}
    for offered in packs:
        pack = EvidencePack.model_validate(
            offered.model_dump(mode="python", warnings="error"), strict=True
        )
        full = canonical_sha256(pack.model_dump(mode="python", warnings="error"))
        native[full] = (
            _Pack(
                pack.content_sha256(), pack.pack_ref, full, pack.as_of_exch_ms, pack.symbol_names()
            ),
            pack,
        )
    lookup: dict[tuple[str, str], tuple[EvidencePack, ...]] = {}
    for full in sorted(native):
        fact, pack = native[full]
        key = fact.market_sha256, fact.pack_ref
        lookup[key] = (*lookup.get(key, ()), pack)
    return tuple(native[full][0] for full in sorted(native)), lookup


def _group_map(groups: tuple[_Group, ...], kind: str) -> dict[str, _Group]:
    return {g.logical_id: g for g in groups if g.kind == kind}


def _flags(refs: tuple[_Ref, ...]) -> set[str]:
    return {flag for ref in refs for flag in ref.flags}


def _prediction_facts(record: PredictionRecord) -> list[tuple[str, Fact]]:
    return [
        ("cycle_id", record.cycle_id),
        ("request_id", record.request_id),
        ("provider", record.provider.value),
        ("account_id", record.account_id),
        ("model_id", record.model_id),
        ("role", record.role.value),
        ("symbol", record.symbol),
        ("pack_ref", record.pack_ref),
        ("status", record.status.value),
        ("prediction_at_utc_ns", record.at_utc_ns),
        ("as_of_exch_ms", record.as_of_exch_ms),
        ("receipt_exch_ms", record.receipt_exch_ms),
    ]


def _known_cell_flags(cell: ScoreCell) -> set[str]:
    flags = set(_BASE)
    if cell.target_version != TARGET_VERSION:
        flags.add("UNSUPPORTED_TARGET_VERSION")
    if cell.horizon_s not in (_H1, _H4):
        flags.add("UNSUPPORTED_FORECAST_HORIZON")
    return flags


class _Join:
    """Ephemeral mutable work only; never retained by the frozen returned report."""

    __slots__ = ("call_refs", "cycle_refs", "facts", "flags", "label_refs", "pack_hashes")

    def __init__(self, record: PredictionRecord, refs: tuple[_Ref, ...], cell: ScoreCell) -> None:
        self.flags = _known_cell_flags(cell) | _flags(refs)
        self.facts = _prediction_facts(record)
        self.call_refs: tuple[_Ref, ...] = ()
        self.cycle_refs: tuple[_Ref, ...] = ()
        self.label_refs: tuple[_Ref, ...] = ()
        self.pack_hashes: tuple[str, ...] = ()


def _cycle(
    record: PredictionRecord,
    work: _Join,
    groups: dict[str, _Group],
    unique: dict[str, JournalRecord],
) -> CycleStartedRecord | CycleStartedRecordV2 | None:
    group = groups.get(record.cycle_id)
    if group is None:
        work.flags.add("MISSING_CYCLE")
        return None
    work.cycle_refs = group.refs
    work.flags |= _flags(group.refs)
    cycle = unique.get(group.logical_id)
    if not isinstance(cycle, (CycleStartedRecord, CycleStartedRecordV2)):
        work.flags.add("AMBIGUOUS_CYCLE")
        return None
    if record.provider not in cycle.providers or record.symbol not in cycle.symbols:
        work.flags.add("CYCLE_MEMBERSHIP_MISMATCH")
    if record.as_of_exch_ms != cycle.boundary_exch_ms or record.pack_ref != cycle.pack_ref:
        work.flags.add("CYCLE_CONTEXT_MISMATCH")
    work.facts.extend(
        (("cycle_at_utc_ns", cycle.at_utc_ns), ("boundary_exch_ms", cycle.boundary_exch_ms))
    )
    return cycle


def _call(
    record: PredictionRecord,
    work: _Join,
    groups: dict[str, _Group],
    unique: dict[str, JournalRecord],
    cycle: CycleStartedRecord | CycleStartedRecordV2 | None,
) -> None:
    group = groups.get(record.request_id)
    if group is None:
        work.flags.add("MISSING_ACCEPTED_CALL")
        return
    work.call_refs = group.refs
    work.flags |= _flags(group.refs)
    call = unique.get(group.logical_id)
    if type(call) is not AiCallRecord:
        work.flags.add("AMBIGUOUS_CALL")
        return
    if (
        call.cycle_id,
        call.role,
        call.result.provider_id,
        call.result.account_id,
        call.result.model,
    ) != (record.cycle_id, record.role, record.provider, record.account_id, record.model_id):
        work.flags.add("CALL_IDENTITY_MISMATCH")
    if (
        call.purpose is not CallPurpose.DECISION
        or call.check is not CheckStatus.PARSED
        or call.result.outcome is not CallOutcome.OK
        or call.output_schema_id != OutputSchemaId.FORECAST.value
    ):
        work.flags.add("CALL_NOT_PARSED_DECISION")
    if call.pack_ref != record.pack_ref or (
        cycle is not None and call.pack_sha256 != cycle.pack_sha256
    ):
        work.flags.add("CALL_PACK_MISMATCH")
    if call.result.received_utc_ns > call.deadline_utc_ns:
        work.flags.add("CALL_AFTER_DEADLINE")
    work.facts.extend(
        (
            ("cli_version", call.result.cli_version),
            ("call_at_utc_ns", call.at_utc_ns),
            ("call_received_utc_ns", call.result.received_utc_ns),
            ("deadline_utc_ns", call.deadline_utc_ns),
            ("call_attempt", call.attempt),
            ("recorded_check", call.check.value),
        )
    )


def _original_pack(
    record: PredictionRecord,
    work: _Join,
    cycle: CycleStartedRecord | CycleStartedRecordV2 | None,
    lookup: dict[tuple[str, str], tuple[EvidencePack, ...]],
    cell: ScoreCell,
) -> None:
    if cycle is None:
        work.flags.add("MISSING_PACK")
        return
    packs = lookup.get((cycle.pack_sha256, cycle.pack_ref), ())
    if not packs:
        work.flags.add("MISSING_PACK")
        return
    work.pack_hashes = tuple(
        sorted(canonical_sha256(p.model_dump(mode="python", warnings="error")) for p in packs)
    )
    work.flags.add("ROLE_VISIBLE_INPUT_UNQUALIFIED")
    counts = set()
    for pack in packs:
        if pack.as_of_exch_ms != record.as_of_exch_ms or pack.symbol_names() != cycle.symbols:
            work.flags.add("PACK_CONTEXT_MISMATCH")
        facts = pack.facts_of(record.symbol)
        if facts is None or facts.stats is None:
            work.flags.add("MISSING_CLIMATOLOGY")
        elif cell.horizon_s in (_H1, _H4):
            clim = facts.stats.clim_1h if cell.horizon_s == _H1 else facts.stats.clim_4h
            counts.add((clim.up, clim.flat, clim.down))
    if len(counts) == 1 and "MISSING_CLIMATOLOGY" not in work.flags:
        work.facts.append(("climatology_counts", next(iter(counts))))
    elif len(counts) > 1:
        work.flags.add("AMBIGUOUS_CLIMATOLOGY")


def _labels(
    record: PredictionRecord,
    work: _Join,
    groups: tuple[_Group, ...],
    unique: dict[str, JournalRecord],
    cell: ScoreCell,
    entries: dict[str, tuple[NativeOutcomeLabel, ...]],
) -> None:
    related = [
        g
        for g in groups
        if any(r.subject_id == record.prediction_id for r in entries[g.logical_id])
    ]
    work.label_refs = tuple(
        sorted((ref for group in related for ref in group.refs), key=lambda ref: ref.position)
    )
    selected = None
    for group in related:
        work.flags |= _flags(group.refs)
        if group.ambiguous:
            work.flags.add("AMBIGUOUS_LABEL")
            continue
        label = unique.get(group.logical_id)
        if isinstance(label, (OutcomeLabelRecord, OutcomeLabelRecordV2, OutcomeLabelRecordV3)):
            if label.label_kind is not LabelKind.DIRECTION:
                work.flags.add("WRONG_LABEL_KIND")
            elif label.horizon_s != cell.horizon_s:
                work.flags.add("OTHER_LABEL_HORIZON")
            elif label.target_version != cell.target_version:
                work.flags.add("OTHER_LABEL_TARGET")
            else:
                selected = label
    if selected is None:
        work.flags.add("MISSING_LABEL")
    else:
        work.flags.add("LABEL_" + selected.status.value)
        if not isinstance(selected, OutcomeLabelRecordV2):
            work.flags.add("LABEL_AVAILABILITY_UNKNOWN")
        part = selected.direction
        work.facts.extend(
            (
                ("label_id", selected.label_id),
                ("label_kind", selected.label_kind.value),
                ("label_status", selected.status.value),
                ("label_horizon_s", selected.horizon_s),
                ("label_target_version", selected.target_version),
                ("label_at_utc_ns", selected.at_utc_ns),
                ("label_ready_ms", selected.ready_ms),
                ("label_available_ms", _label_available_ms(selected)),
            )
        )
        if part is not None:
            work.facts.extend(
                (
                    ("label_ref_open_ms", part.ref_open_ms),
                    ("label_end_ms", part.end_ms),
                    ("recorded_outcome", None if part.outcome is None else part.outcome.value),
                )
            )


def _observation(
    group: _Group,
    groups: tuple[_Group, ...],
    unique: dict[str, JournalRecord],
    lookup: dict[tuple[str, str], tuple[EvidencePack, ...]],
    cell: ScoreCell,
    label_entries: dict[str, tuple[NativeOutcomeLabel, ...]],
) -> _Observation:
    record = unique.get(group.logical_id)
    if type(record) is not PredictionRecord:
        return _Observation(
            group.logical_id,
            tuple(sorted(_known_cell_flags(cell) | _flags(group.refs) | {"AMBIGUOUS_PREDICTION"})),
            (),
            group.refs,
            (),
            (),
            (),
            (),
        )
    work = _Join(record, group.refs, cell)
    for field, actual, wanted in (
        ("PROVIDER", record.provider, cell.provider),
        ("MODEL", record.model_id, cell.model_id),
        ("ROLE", record.role, cell.role),
    ):
        if actual != wanted:
            work.flags.add("OTHER_CELL_" + field)
    if cell.horizon_s in (_H1, _H4):
        triplet = record.h1 if cell.horizon_s == _H1 else record.h4
        if triplet is not None:
            work.facts.append(
                ("probability_percentages", (triplet.up_pct, triplet.flat_pct, triplet.down_pct))
            )
    if record.status is ForecastStatus.ABSTAIN:
        work.flags.add("AI_ABSTAIN")
    cycle = _cycle(record, work, _group_map(groups, "CYCLE_STARTED"), unique)
    _call(record, work, _group_map(groups, "AI_CALL"), unique, cycle)
    _original_pack(record, work, cycle, lookup, cell)
    _labels(
        record,
        work,
        tuple(g for g in groups if g.kind == "OUTCOME_LABEL"),
        unique,
        cell,
        label_entries,
    )
    return _Observation(
        group.logical_id,
        tuple(sorted(work.flags)),
        tuple(sorted(work.facts)),
        group.refs,
        work.cycle_refs,
        work.call_refs,
        work.label_refs,
        work.pack_hashes,
    )


def _label_available_ms(record: NativeOutcomeLabel) -> int | None:
    """Recorded publication only; theoretical ready is never learned availability."""
    return (
        record.available.exchange_ms
        if isinstance(record, (OutcomeLabelRecordV2, OutcomeLabelRecordV3))
        else None
    )


def _label_facts(record: NativeOutcomeLabel) -> Facts:
    facts: list[tuple[str, Fact]] = [
        ("subject_id", record.subject_id),
        ("kind", record.label_kind.value),
        ("status", record.status.value),
        ("horizon_s", record.horizon_s),
        ("target_version", record.target_version),
        ("ready_ms", record.ready_ms),
        ("available_ms", _label_available_ms(record)),
        (
            "availability",
            "RECORDED"
            if isinstance(record, (OutcomeLabelRecordV2, OutcomeLabelRecordV3))
            else "UNKNOWN",
        ),
        ("at_utc_ns", record.at_utc_ns),
        ("void_reason", None if record.void_reason is None else record.void_reason.value),
    ]
    if isinstance(record, OutcomeLabelRecordV3):
        facts.extend(
            (
                ("interpretation", record.interpretation),
                ("decision_record_hash", record.decision_record_hash),
                ("final_call_record_hash", record.final_call_record_hash),
                ("target_sha256", record.target_sha256),
                ("completion_mono_ns", record.evidence.completion_mono_ns),
            )
        )
    if record.direction is not None:
        part = record.direction
        facts.extend(
            (
                ("ref_open_ms", part.ref_open_ms),
                ("end_ms", part.end_ms),
                (
                    "recorded_direction_outcome",
                    None if part.outcome is None else part.outcome.value,
                ),
            )
        )
    if record.barrier is not None:
        facts.append(
            (
                "recorded_barrier_outcome",
                None if record.barrier.outcome is None else record.barrier.outcome.value,
            )
        )
    return tuple(sorted(facts))


def _label_diagnostic(
    group: _Group,
    variants: tuple[NativeOutcomeLabel, ...],
    predictions: set[str],
    decisions: set[str],
) -> _Diagnostic:
    flags = _flags(group.refs)
    if any(isinstance(record, OutcomeLabelRecordV3) for record in variants):
        flags.add("FINAL_HYPOTHETICAL_RECORDED_ONLY")
    if group.ambiguous:
        flags.add("AMBIGUOUS_RECORD")
    bodies = {canonical_bytes(record.body()): record for record in variants}
    subjects = {record.subject_id for record in variants}
    if all(subject not in predictions for subject in subjects):
        flags.add(
            "NON_PREDICTION_LABEL"
            if all(subject in decisions for subject in subjects)
            else "ORPHAN_LABEL"
        )
    facts: Facts = (
        ("recorded_variants", tuple(_label_facts(bodies[body]) for body in sorted(bodies))),
    )
    return _Diagnostic(group.logical_id, tuple(sorted(flags)), facts, group.refs)


def _diagnostics(
    groups: tuple[_Group, ...],
    unique: dict[str, JournalRecord],
    used_calls: set[str],
    predictions: set[str],
    decisions: set[str],
    label_entries: dict[str, tuple[NativeOutcomeLabel, ...]],
) -> tuple[tuple[_Diagnostic, ...], tuple[_Diagnostic, ...], tuple[_Diagnostic, ...]]:
    calls, labels, scopes = [], [], []
    for group in groups:
        flags = _flags(group.refs)
        facts: list[tuple[str, Fact]] = []
        record = unique.get(group.logical_id)
        if group.ambiguous:
            flags.add("AMBIGUOUS_RECORD")
        if group.kind == "AI_CALL":
            if group.logical_id not in used_calls:
                flags.add("UNREFERENCED_CALL_ATTEMPT")
            if type(record) is AiCallRecord:
                facts.extend(
                    (
                        ("cycle_id", record.cycle_id),
                        ("role", record.role.value),
                        ("provider", record.result.provider_id.value),
                        ("outcome", record.result.outcome.value),
                        ("check", record.check.value),
                        ("attempt", record.attempt),
                        ("cli_version", record.result.cli_version),
                    )
                )
                if (
                    record.result.outcome is not CallOutcome.OK
                    or record.check is not CheckStatus.PARSED
                ):
                    flags.add("TECHNICAL_OR_REJECTED_ATTEMPT")
            calls.append(
                _Diagnostic(
                    group.logical_id, tuple(sorted(flags)), tuple(sorted(facts)), group.refs
                )
            )
        elif group.kind == "OUTCOME_LABEL":
            labels.append(
                _label_diagnostic(group, label_entries[group.logical_id], predictions, decisions)
            )
        elif group.kind == "CYCLE_STARTED":
            flags.add("REQUESTED_SCOPE_NOT_COMPLETION_PROOF")
            if isinstance(record, (CycleStartedRecord, CycleStartedRecordV2)):
                facts.extend(
                    (
                        ("providers", tuple(p.value for p in record.providers)),
                        ("symbols", record.symbols),
                        ("boundary_exch_ms", record.boundary_exch_ms),
                        ("pack_sha256", record.pack_sha256),
                        ("pack_ref", record.pack_ref),
                    )
                )
            scopes.append(
                _Diagnostic(
                    group.logical_id, tuple(sorted(flags)), tuple(sorted(facts)), group.refs
                )
            )
    return tuple(calls), tuple(labels), tuple(scopes)


def _markers(entries: tuple[JournalEntry, ...], refs: tuple[_Ref, ...]) -> tuple[_Diagnostic, ...]:
    result = []
    for entry, ref in zip(entries, refs, strict=True):
        record = entry.record
        facts: list[tuple[str, Fact]] = []
        if type(record) is DayAnchorRecord:
            facts = [
                ("utc_day", record.utc_day),
                ("previous_last_hash", record.previous_last_hash),
                ("previous_records", record.previous_records),
            ]
        elif isinstance(record, (CheckpointRecord, CheckpointRecordV2)):
            facts = [
                ("utc_day", record.utc_day),
                ("records", record.records),
                ("state_sha256", record.state_sha256),
                (
                    "kind_counts",
                    tuple((item.kind.value, item.count) for item in record.kind_counts),
                ),
            ]
        elif type(record) is CycleFinishedRecord:
            # Submitted declarations, not verified completion/reference/clock facts.
            # The cycle producer owns its actual prefix relation checks; this audit
            # never derives observations, labels or authority from these fields.
            facts = [
                ("cycle_id", record.cycle_id),
                ("declared_state", record.state.value),
                ("started_record_hash", record.started_record_hash),
                ("pack_sha256", record.pack_sha256),
                (
                    "declared_requests",
                    tuple(
                        (
                            row.provider_id.value,
                            row.request_id,
                            row.attempt,
                            row.state.value,
                            row.result_record_hash,
                            row.reason_code,
                        )
                        for row in record.requests
                    ),
                ),
                ("declared_prediction_ids", record.prediction_ids),
            ]
        elif isinstance(record, (DecisionRecord, DecisionRecordV3)):
            facts = [
                ("decision_id", record.decision_id),
                ("mode", record.mode.value),
                (
                    "recorded_action",
                    None if record.outcome.action is None else record.outcome.action.value,
                ),
            ]
        if facts:
            result.append(
                _Diagnostic(
                    ref.record_hash,
                    ("METADATA_NOT_QUALIFICATION", *ref.flags),
                    tuple(facts),
                    (ref,),
                )
            )
    return tuple(result)


def _coverage(
    refs: tuple[_Ref, ...],
    groups: tuple[_Group, ...],
    observations: tuple[_Observation, ...],
    calls: tuple[_Diagnostic, ...],
    labels: tuple[_Diagnostic, ...],
    pack_inputs: int,
    variants: int,
) -> tuple[_Count, ...]:
    rows = [
        _Count("raw_lines", "all", len(refs)),
        _Count("logical_groups", "all", len(groups)),
        _Count("prediction_groups", "observations", len(observations)),
        _Count("call_attempt_groups", "all", len(calls)),
        _Count("label_groups", "all", len(labels)),
        _Count("pack_inputs", "submitted", pack_inputs),
        _Count("pack_variants", "unique_content", variants),
        _Count("logical_groups", "ambiguous", sum(g.ambiguous for g in groups)),
        _Count(
            "repeated_record_refs",
            "beyond_first_body",
            sum(len(g.refs) - len(g.body_hashes) for g in groups),
        ),
    ]
    for kind, count in sorted(Counter(ref.kind for ref in refs).items()):
        rows.append(_Count("raw_lines_by_kind", kind, count))
    for flag, count in sorted(Counter(f for obs in observations for f in obs.flags).items()):
        rows.append(_Count("overlapping_prediction_flags", flag, count))
    for flag, count in sorted(Counter(f for call in calls for f in call.flags).items()):
        rows.append(_Count("overlapping_attempt_flags", flag, count))
    for flag, count in sorted(Counter(f for label in labels for f in label.flags).items()):
        rows.append(_Count("overlapping_label_flags", flag, count))
    return tuple(rows)


def _build(
    entries: tuple[JournalEntry, ...],
    packs: tuple[EvidencePack, ...],
    cell: ScoreCell,
    cutoff: int,
    head: str,
) -> CohortAudit:
    refs = _references(entries, cutoff)
    groups, unique = _groups(entries, refs)
    variants, lookup = _pack_lookup(packs)
    label_entries: dict[str, tuple[NativeOutcomeLabel, ...]] = {}
    used_calls, predictions, decisions = set(), set(), set()
    for entry in entries:
        record = entry.record
        if isinstance(record, (OutcomeLabelRecord, OutcomeLabelRecordV2, OutcomeLabelRecordV3)):
            label_entries[record.label_id] = (*label_entries.get(record.label_id, ()), record)
        elif type(record) is PredictionRecord:
            used_calls.add(record.request_id)
            predictions.add(record.prediction_id)
        elif isinstance(record, (DecisionRecord, DecisionRecordV3)):
            decisions.add(record.decision_id)
    observations = tuple(
        _observation(g, groups, unique, lookup, cell, label_entries)
        for g in groups
        if g.kind == "PREDICTION"
    )
    calls, labels, scopes = _diagnostics(
        groups, unique, used_calls, predictions, decisions, label_entries
    )
    declared: Facts = (
        ("provider", cell.provider.value),
        ("model_id", cell.model_id),
        ("cli_major", cell.cli_major),
        ("role", cell.role.value),
        ("target_version", cell.target_version),
        ("horizon_s", cell.horizon_s),
    )
    return CohortAudit(
        head,
        cutoff,
        declared,
        refs,
        groups,
        variants,
        observations,
        calls,
        labels,
        scopes,
        _markers(entries, refs),
        _coverage(refs, groups, observations, calls, labels, len(packs), len(variants)),
    )


def reduce_original_calibration_records(
    lines: tuple[bytes, ...],
    packs: tuple[EvidencePack, ...],
    *,
    expected_head_sha256: str,
    cell: ScoreCell,
    cutoff_utc_ns: int,
) -> CohortAudit:
    """Audit one supplied GENESIS stream and original typed packs, without fitting."""
    result = entries = held_cell = cutoff = head = None
    code, position, fault = "INPUT", None, None
    try:
        if (
            _tuple(lines)
            and all(type(line) is bytes for line in lines)
            and _tuple(packs)
            and all(type(p) is EvidencePack for p in packs)
            and _sha(expected_head_sha256)
            and type(cell) is ScoreCell
        ):
            held_cell = ScoreCell.model_validate(
                {n: getattr(cell, n) for n in ScoreCell.model_fields}, strict=True
            )
            cutoff = _UTC.validate_python(cutoff_utc_ns, strict=True)
            code = "CHAIN"
            entries = verify_chain(lines)
            head = entries[-1].record_hash if entries else GENESIS_HASH
            code = "HEAD"
            if head == expected_head_sha256:
                code = "INPUT"
                result = _build(entries, packs, held_cell, cutoff, head)
    except ChainError as error:
        code = "CHAIN"
        if (
            type(error) is ChainError
            and type(error.fault) is ChainFault
            and type(error.position) is int
        ):
            position, fault = error.position, error.fault.value
    except Exception:  # noqa: BLE001 -- No raw line/model/output/foreign detail escapes.
        result = None
    finally:
        del lines, packs, expected_head_sha256, cell, cutoff_utc_ns
        entries = held_cell = cutoff = head = None
    if result is None:
        _refuse(code, position, fault)
    return result
