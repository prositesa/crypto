import ast
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-native-paper-system-settings"
Q = Path(__file__).parent
p = W / "src/trader/risk/native_paper.py"
before = p.read_bytes()
(Q / "ORIGINAL_NativePaper_before_SYSTEM.py").write_bytes(before)
text = before.decode("utf-8")
marker = "NativePaperPublicationResult = NativePaperOperationResult | PaperJournalCalculation"
assert text.count(marker) == 1
definitions = '''class NativePaperSystemPhase(Enum):
    TX1 = "TX1"
    TX2 = "TX2"
    O2 = "O2"
    SETTING_OUTCOME = "SETTING_OUTCOME"


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativePaperSystemInput:
    """Captured actor DATA; only the original actor's issued scope accepts it."""

    repository: NativePaperRiskRepository
    actor: ReferenceType[object]
    engine: ReferenceType[object]
    task: ReferenceType[asyncio.Task[object]]
    lease: object
    root: _Root
    machine: NativePaperMachineSnapshot
    record: DispatchRecord
    phase: NativePaperSystemPhase
    evidence: LocalEvidence | None
    origin_json: str
    outcome: object | None
    deadline_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperSystemCalculation:
    """No-order SYSTEM transition DATA; applied never means a physical FULL."""

    before: _Root
    record: DispatchRecord
    phase: NativePaperSystemPhase
    evidence: LocalEvidence | None
    origin_json: str | None
    outcome_json: str | None
    applied: bool
    after: None = None
    step: None = None


_SYSTEM_DATA_CLASSES = tuple(
    (kind, kind.__mro__, tuple(vars(kind).items()), tuple(
        (value, value.__code__, value.__globals__)
        for value in vars(kind).values() if type(value) is FunctionType
    ))
    for kind in (_NativePaperSystemInput, PaperSystemCalculation)
)
_SYSTEM_PHASE_CLASS = NativePaperSystemPhase
_SYSTEM_PHASE_MEMBERS = tuple((member, member.name, member.value) for member in NativePaperSystemPhase)


def _system_data_originals() -> None:
    if NativePaperSystemPhase is not _SYSTEM_PHASE_CLASS or any(
        member.name != name or member.value != value
        for member, name, value in _SYSTEM_PHASE_MEMBERS
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PHASE_REQUIRED")
    for kind, mro, layout, functions in _SYSTEM_DATA_CLASSES:
        if (
            globals().get(kind.__name__) is not kind
            or kind.__mro__ != mro
            or tuple(vars(kind)) != tuple(name for name, _value in layout)
            or any(vars(kind).get(name) is not value for name, value in layout)
            or any(operation.__code__ is not code or operation.__globals__ is not namespace
                   for operation, code, namespace in functions)
        ):
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_DATA_REQUIRED")


def native_paper_system_input_type() -> type[_NativePaperSystemInput]:
    _system_data_originals()
    return _NativePaperSystemInput


def native_paper_system_calculation_type() -> type[PaperSystemCalculation]:
    _system_data_originals()
    return PaperSystemCalculation


def _system_actor_operation(name: str) -> FunctionType:
    _journal_issuer_definition()
    module = sys.modules.get("trader.sys.service.paper_order_records")
    if type(module) is not ModuleType:
        raise InvalidCommit("PAPER_SYSTEM_ACTUAL_ACTOR_MODULE_REQUIRED")
    issuer = vars(module).get("_NATIVE_PAPER_JOURNAL_ISSUER")
    if type(issuer) is not _JOURNAL_ISSUER_CLASS:
        raise InvalidCommit("PAPER_SYSTEM_ACTUAL_ACTOR_ISSUER_REQUIRED")
    _JOURNAL_ISSUER_CHECK(issuer)
    operation = next((operation for label, operation, _code, _globals in issuer.operations
                      if label == name), None)
    if operation is None:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_ACTOR_OPERATION_UNAVAILABLE")
    return operation


def _check_native_paper_system(value: object, *, caller: bool) -> _NativePaperSystemInput:
    kind = native_paper_system_input_type()
    if type(value) is not kind:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CAPTURE_REQUIRED")
    captured = cast("_NativePaperSystemInput", value)
    if type(captured.phase) is not NativePaperSystemPhase or not any(
        captured.phase is member for member, _name, _value in _SYSTEM_PHASE_MEMBERS
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PHASE_REQUIRED")
    _system_actor_operation("_system_capture_current")(captured, caller=caller)
    return captured


def prepare_native_paper_system(
    captured: _NativePaperSystemInput,
    machine: NativePaperMachineSnapshot,
    *,
    parent: str,
) -> PaperSystemCalculation:
    """Validate a distinct no-order step; Store owns the ORIGINAL machine reducer."""
    _check_native_paper_system(captured, caller=False)
    if machine != captured.machine or parent != machine.risk_digest:
        raise InvalidCommit("PAPER_SYSTEM_CURRENT_MACHINE_REQUIRED")
    record, phase, evidence = captured.record, captured.phase, captured.evidence
    if (
        record.scope.book is not RiskBook.PAPER
        or record.key.purpose is not DispatchPurpose.SETTING_LEVERAGE
        or any(value is not None for value in (record.kind, record.client_id, record.side, record.quantity))
        or record.reduce_only
        or record.safety_exit
    ):
        raise InvalidCommit("PAPER_SYSTEM_EXACT_NO_ORDER_SETTING_REQUIRED")
    old = dict(machine.dispatches).get(record.key)
    state = dict(machine.dispatch_states).get(record.key)
    if old is not None and old != canonical_bytes(record.body()).decode("ascii"):
        raise InvalidCommit("PAPER_SYSTEM_IMMUTABLE_DISPATCH_CHANGED")
    outcome_json = None
    if phase is NativePaperSystemPhase.TX1:
        if evidence is not None or captured.outcome is not None:
            raise InvalidCommit("PAPER_SYSTEM_TX1_CANNOT_CARRY_OUTCOME")
        applied = old is None
    elif phase is NativePaperSystemPhase.TX2:
        if old is None or type(evidence) is not LocalEvidence or evidence.action is not LocalAction.TX2_COMMITTED:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_TX2_REQUIRED")
        if state not in {"CREATED", "SENT"}:
            raise InvalidCommit("PAPER_SYSTEM_TX2_FROM_STATE_REFUSED")
        applied = state == "CREATED"
    elif phase is NativePaperSystemPhase.O2:
        if (
            old is None or type(evidence) is not LocalEvidence
            or evidence.action not in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}
            or state not in {"CREATED", "NOT_SENT"}
        ):
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_O2_REQUIRED")
        applied = state == "CREATED"
    else:
        if old is None or state not in {"SENT", "OUTCOME"} or evidence is not None or captured.outcome is None:
            raise InvalidCommit("PAPER_SYSTEM_ACTUAL_SETTING_OUTCOME_REQUIRED")
        outcome_json = _system_actor_operation("_system_outcome_json")(captured)
        if type(outcome_json) is not str:
            raise InvalidCommit("PAPER_SYSTEM_CLOSED_SETTING_OUTCOME_REQUIRED")
        applied = state == "SENT"
    return PaperSystemCalculation(
        before=captured.root, record=record, phase=phase, evidence=evidence,
        origin_json=captured.origin_json, outcome_json=outcome_json, applied=applied,
    )


'''
text = text.replace(marker, definitions + "NativePaperPublicationResult = NativePaperOperationResult | PaperJournalCalculation | PaperSystemCalculation", 1)
text = text.replace("NativePaperPublicationCalculation = NativePaperCalculation | PaperJournalCalculation", "NativePaperPublicationCalculation = NativePaperCalculation | PaperJournalCalculation | PaperSystemCalculation", 1)
text = text.replace('    JOURNAL = "JOURNAL"\n', '    JOURNAL = "JOURNAL"\n    SYSTEM = "SYSTEM"\n', 1)
tree = ast.parse(text)
backend = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "NativePaperBackend")
line = min(n.lineno for n in backend.decorator_list)
position = sum(map(len, text.splitlines(keepends=True)[:line - 1]))
receipt = '''_NATIVE_PAPER_SYSTEM_COMMIT_SEAL: Final = object()


@dataclass(frozen=True, slots=True, init=False)
class NativePaperSystemCommitReceipt:
    """Actual SYSTEM FULL DATA; the original backend registry separately proves issuance."""

    work: NativePaperWork
    capture: _WorkCapture
    calculation: PaperSystemCalculation
    writer: object
    publication_id: str
    digest: str
    machine: NativePaperMachineSnapshot
    _seal: object

    def __init__(
        self, work: NativePaperWork, capture: _WorkCapture, calculation: PaperSystemCalculation,
        writer: object, publication_id: str, machine: NativePaperMachineSnapshot, *, seal: object,
    ) -> None:
        _system_receipt_originals()
        _system_data_originals()
        if (
            seal is not _NATIVE_PAPER_SYSTEM_COMMIT_SEAL
            or type(work) is not NativePaperWork
            or type(capture) is not _WorkCapture
            or type(calculation) is not PaperSystemCalculation
            or type(machine) is not NativePaperMachineSnapshot
        ):
            raise InvalidCommit("PAPER_SYSTEM_EXACT_PHYSICAL_RECEIPT_REQUIRED")
        work._issued()  # noqa: SLF001 -- Original actual work before captured fields.
        if (
            capture.seal is not _NATIVE_PAPER_WORK_SEAL
            or capture.registry.get(work) is not capture
            or work._capture is not capture  # noqa: SLF001
            or calculation.before is not capture.before
            or not calculation.applied
            or calculation.after is not None or calculation.step is not None
            or writer is not capture.backend._writer  # noqa: SLF001
            or not _digest_text(publication_id)
            or machine.publication_id != publication_id
            or machine.risk_digest != capture.risk_digest
            or work._physical_commit is not None  # noqa: SLF001
        ):
            raise InvalidCommit("PAPER_SYSTEM_PHYSICAL_JOINS_CHANGED")
        for name, value in (
            ("work", work), ("capture", capture), ("calculation", calculation),
            ("writer", writer), ("publication_id", publication_id),
            ("digest", capture.risk_digest), ("machine", machine), ("_seal", seal),
        ):
            object.__setattr__(self, name, value)


_SYSTEM_RECEIPT_KIND = NativePaperSystemCommitReceipt
_SYSTEM_RECEIPT_MRO = NativePaperSystemCommitReceipt.__mro__
_SYSTEM_RECEIPT_LAYOUT = tuple(vars(NativePaperSystemCommitReceipt).items())
_SYSTEM_RECEIPT_FUNCTIONS = tuple(
    (value, value.__code__, value.__globals__)
    for _name, value in _SYSTEM_RECEIPT_LAYOUT if type(value) is FunctionType
)


def _system_receipt_originals() -> None:
    kind = _SYSTEM_RECEIPT_KIND
    if (
        NativePaperSystemCommitReceipt is not kind
        or kind.__mro__ != _SYSTEM_RECEIPT_MRO
        or tuple(vars(kind)) != tuple(name for name, _value in _SYSTEM_RECEIPT_LAYOUT)
        or any(vars(kind).get(name) is not value for name, value in _SYSTEM_RECEIPT_LAYOUT)
        or any(operation.__code__ is not code or operation.__globals__ is not namespace
               for operation, code, namespace in _SYSTEM_RECEIPT_FUNCTIONS)
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_RECEIPT_REQUIRED")


def native_paper_system_commit_type() -> type[NativePaperSystemCommitReceipt]:
    _system_receipt_originals()
    return NativePaperSystemCommitReceipt


def _issue_native_paper_system_commit(
    work: NativePaperWork, calculated: PaperSystemCalculation, writer: object,
    publication_id: str, machine: NativePaperMachineSnapshot,
) -> NativePaperSystemCommitReceipt:
    kind = native_paper_system_commit_type()
    return kind(work, work._capture, calculated, writer, publication_id, machine,  # noqa: SLF001 -- Actual callback after FULL.
                seal=_NATIVE_PAPER_SYSTEM_COMMIT_SEAL)


'''
text = text[:position] + receipt + text[position:]
p.write_text(text, encoding="utf-8", newline="\n")
print("Added actual SYSTEM data/calculation/physical-receipt ABI; work/account integration still WIP")
