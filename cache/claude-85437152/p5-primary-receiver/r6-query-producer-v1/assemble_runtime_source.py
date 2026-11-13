"""Text-only assembly of the same closed QUERY producer; no product imports."""


def node_text(text, path):
    nodes = ast.parse(text).body
    node = None
    for name in path:
        node = next(n for n in nodes if getattr(n, "name", None) == name)
        nodes = getattr(node, "body", [])
    lines = text.splitlines(keepends=True)
    return "".join(lines[node.lineno - 1:node.end_lineno])


np_original = load(np_name)
input_start = np_original.index("@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)\nclass _NativePaperObservedInput:")
input_end = np_original.index("\n\n_JOURNAL_INPUT_CLASS", input_start)
query_input = np_original[input_start:input_end]
query_input = query_input.replace("_NativePaperObservedInput", "_NativePaperQueryInput").replace("_OBSERVED_INPUT", "_QUERY_INPUT")
query_input = query_input.replace("native_paper_observed_input_type", "native_paper_query_input_type").replace("_check_native_paper_observed", "_check_native_paper_query")
query_input = query_input.replace("    reception: object\n", "    served: PaperSaved\n    source_before: NativePaperSourceV2\n")
query_input = query_input.replace("_QUERY_INPUT_CLASS = _NativePaperQueryInput\n", 'vars(copyreg)["_slotnames"](_NativePaperQueryInput)\n\n_QUERY_INPUT_CLASS = _NativePaperQueryInput\n')
# Reuse the existing defining Store/source access function; no second owner resolver.
query_input = query_input[:query_input.index("\n\ndef _observed_source")] + query_input[query_input.index("\n\ndef _check_native_paper_query"):]
query_input = query_input.replace('operations["check_primary_observed_capture"]', 'operations["check_primary_query_capture"]')
query_input = query_input.replace("captured.reception, fields", "captured.lease, fields")
native = once(native, "\n\n_JOURNAL_INPUT_CLASS", "\n\n" + query_input + "\n\n_JOURNAL_INPUT_CLASS")
commit = node_text(np_original, ["NativePaperRiskRepository", "commit_primary_observed_async"])
commit = commit.replace("commit_primary_observed_async", "commit_primary_query_async").replace("reception: object", "handle: object")
commit = commit.replace('operations["primary_observation_capture"](source, self, reception, caller=True)', 'operations["primary_query_capture"](source, self, handle, caller=True)')
commit = commit.replace("native_paper_observed_input_type", "native_paper_query_input_type").replace("_OBSERVED_INPUTS", "_QUERY_INPUTS").replace("_check_native_paper_observed", "_check_native_paper_query")
commit = commit.replace('"native PAPER original JOURNAL horizon expired before queue"', '"PAPER_PRIMARY_QUERY_HORIZON_EXPIRED_BEFORE_QUEUE"')
native = once(native, "    async def commit_system_async(self, system: object) -> bool:\n", commit + "\n\n    async def commit_system_async(self, system: object) -> bool:\n")
native = once(native, ") -> _NativePaperJournalInput | _NativePaperObservedInput:\n", ") -> _NativePaperJournalInput | _NativePaperObservedInput | _NativePaperQueryInput:\n    if type(loan) is _QUERY_INPUT_CLASS:\n        return _check_native_paper_query(loan, caller=caller, current=current)\n")
native = once(native, "def _finish_native_paper_journal(loan: object) -> None:\n", "def _finish_native_paper_journal(loan: object) -> None:\n    if type(loan) is _QUERY_INPUT_CLASS:\n        query_captured = _check_native_paper_query(loan, caller=False, current=False)\n        del _QUERY_INPUTS[query_captured]\n        return\n")
native = once(native, '        "commit_primary_observed_async",\n', '        "commit_primary_observed_async",\n        "commit_primary_query_async",\n')
native = once(native, '        "_cleanup_owned",\n', '        "_cleanup_owned",\n        "native_query_boot",\n')
native = once(native, '        ("_native_primary_observed_value", False),\n', '        ("_native_primary_observed_value", False),\n        ("_native_primary_query_value", False),\n        ("_publish_native_primary_query", True),\n        ("_primary_read_check", True),\n        ("_read_native_primary_stage", True),\n        ("_native_primary_query_plan", True),\n        ("_primary_query_source", True),\n        ("_native_primary_stage_debts", True),\n        ("_native_primary_query_readback", True),\n        ("_primary_query_saved", True),\n')

store = once(store, "from trader_domain.exec_ids import DispatchPurpose\n", "from trader_domain.exec_ids import DispatchKey, DispatchPurpose\n")
store = once(store, "    from trader_domain.exec_ids import DispatchKey\n", "")
store = once(store, "    _NativePaperObservedInput,\n", "    _NativePaperObservedInput,\n    _NativePaperQueryInput,\n")
store = once(store, "    prepare_native_paper_observed,\n", "    prepare_native_paper_observed,\n    prepare_native_paper_query,\n")
store = once(store, "    _primary_query_data,\n", "    _primary_query_data,\n    _primary_reservation,\n")
store = once(store, "from trader_domain.exec_machine import TERMINAL, EvidenceSource, LocalAction, OrderRecord, PendingOp\n", "from trader_domain.exec_machine import TERMINAL, EffectKind, EvidenceSource, LocalAction, OrderRecord, PendingOp\n")
store = once(store, "from trader_domain.canonical_json import", "from trader_domain.risk_reservations import ReservationItem, ReservationPhase\nfrom trader_domain.canonical_json import")
store = once(store, "if TYPE_CHECKING:\n", "if TYPE_CHECKING:\n    from trader_domain.risk_reservations import ReservationLedger\n")
store = once(store, "_NATIVE_PAPER_ISSUER = _make_native_paper_issuer()\n", (E / "query_unknown_supplier.py.txt").read_text(encoding="utf-8") + "_NATIVE_PAPER_ISSUER = _make_native_paper_issuer()\n")
native = once(native, '        ("_primary_query_source", True),\n', '        ("_primary_query_source", True),\n        ("_primary_unknown_reservation", False),\n        ("_primary_reservation_originals", False),\n')
native = once(native, '\n                "_native_system_context",\n', '\n                "_native_system_context",\n                "_primary_unknown_reservation",\n                "_primary_reservation_originals",\n')
native = once(native, '\n            "_native_system_context",\n', '\n            "_native_system_context",\n            "_primary_unknown_reservation",\n            "_primary_reservation_originals",\n')
value_fn = node_text(load(store_name), ["_native_primary_observed_value"])
value_fn = value_fn.replace("_native_primary_observed_value", "_native_primary_query_value").replace("_NativePaperObservedInput", "_NativePaperQueryInput")
store = once(store, "\n\nclass PaperRepository:\n", "\n\n" + value_fn + "\n\nclass PaperRepository:\n")
query_arm = '''        if type(captured) is _NativePaperQueryInput:
            backend = self._native_backend
            if type(backend) is not NativePaperBackend:
                raise RepositoryError("PAPER_PRIMARY_ORIGINAL_BACKEND_REQUIRED")
            NativePaperBackend.check_metadata(backend)
            for name, _original, _code, _globals, bound in backend._issuer.economic:  # noqa: SLF001 -- Fixed original issuer methods, not dynamic publisher authority.
                if name == "_publish_native_primary_query" and bound:
                    break
            else:
                raise RepositoryError("PAPER_PRIMARY_ORIGINAL_QUERY_PUBLISHER_REQUIRED")
            query_result: PaperObservedCalculation = _original(self, work, captured)
            return query_result
'''
store = once(store, "        if type(captured) is _NativePaperObservedInput:\n", query_arm + "        if type(captured) is _NativePaperObservedInput:\n")
store = once(store, "    def _publish_native_primary_observed(", (E / "query_store_methods.py.txt").read_text(encoding="utf-8") + "\n    def _publish_native_primary_observed(")

# publish_pending owns sequential read-only checks, followed by its original appends.
risk = once(risk, "from contextlib import contextmanager\n", "from contextlib import contextmanager, nullcontext\n")
risk = once(risk, "        query_served: PaperSaved | None = None,\n    ) -> str:\n", "        query_served: PaperSaved | None = None,\n        read_check: Callable[[], None] | None = None,\n    ) -> str:\n")
publish_start = risk.index("    def publish_pending(\n")
checks_start = risk.index("        checked = PaperRiskEvent.from_bytes(value.to_bytes())\n", publish_start)
checks_end = risk.index("        payload = loads_strict(checked.to_bytes())\n", checks_start)
block = risk[checks_start:checks_end]
risk = risk[:checks_start] + "        with nullcontext() if read_check is None else writer.read_budget(read_check):\n" + "".join("    " + line if line.strip() else line for line in block.splitlines(keepends=True)) + risk[checks_end:]

runtime_name = "src/trader/sys/service/paper_runtime.py"
runtime = load(runtime_name)
runtime = once(runtime, "import asyncio\n", "import asyncio\nimport sys\n")
runtime = once(runtime, "from trader.sys.service.retained_job import RetainedJob\n", "from trader.sys.power.boot import read_boot_id, valid_boot_id\nfrom trader.sys.service.retained_job import RetainedJob\n")
runtime = once(runtime, "class NativePaperRuntime:\n", (E / "query_runtime_boot.py.txt").read_text(encoding="utf-8") + "class NativePaperRuntime:\n")
runtime = once(runtime, "        self._loop = asyncio.get_running_loop()\n", "        _RuntimeMetadata.check(_NATIVE_PAPER_PREPARATION_METADATA)\n        _ISSUE_NATIVE_QUERY_BOOT(self)\n        self._loop = asyncio.get_running_loop()\n")
runtime_methods = '''    def native_primary_boot(self) -> str:
        _RuntimeMetadata.check(_NATIVE_PAPER_PREPARATION_METADATA)
        NativePaperRuntime.require_current_metadata(self)
        return cast("str", _REQUIRE_NATIVE_QUERY_BOOT(self))

    async def _retire_primary_failure(self) -> None:
        self._revoke_exposure()
        await asyncio.shield(self._begin_retirement())

    def _primary_physical_reaped(self) -> bool:
        return self._retired and self._job.physical_reaped and not (
            self.repository is not None and self.repository._works  # noqa: SLF001 -- Original Runtime owns physical retirement observation.
        )

'''
runtime = once(runtime, "    def _retain(self) -> None:\n", runtime_methods + "    def _retain(self) -> None:\n")

source_name = "src/trader/sys/service/paper_financial_source.py"
source = load(source_name)
source = once(source, "from hashlib import sha256\n", "from hashlib import sha256\nfrom threading import Lock\n")
source = once(source, "from trader.risk.native_paper import (\n    _JOURNAL_ISSUER_CHECK,\n", "from trader.risk.native_paper import (\n    NativePaperPrimaryQueryPreQueueDeadlineError,\n    _JOURNAL_ISSUER_CHECK,\n")
source = once(source, "from trader.store.repos.paper_risk import PaperRiskPublication\n", "from trader.store.repos.paper_risk import NativePaperPrimaryReadDeadlineError, PaperRiskPublication\n")
source = once(source, "from trader_domain.venues import InstrumentKey, VenueId\n", "from trader_domain.outcomes import OutcomeClass\nfrom trader_domain.venues import InstrumentKey, VenueId\n")
source = once(source, "_PRIMARY_CAPTURE_FIELDS = (\n", "_PRIMARY_ORDER_NOT_FOUND_CODE = -2013\n\n_PRIMARY_CAPTURE_FIELDS = (\n")
source = once(source, "    from collections.abc import ", "    from collections.abc import Awaitable, ")
source = once(source, "    from trader.risk.paper_prepared import _RuntimeMetadata\n", "    from trader.risk.paper_prepared import _RuntimeMetadata\n    from trader_domain.risk_inputs import NativePaperSourceV2\n")
source = once(source, "        PaperPrimaryEffectDebt,\n", "        PaperPrimaryEffectDebt,\n        PaperPrimaryQueryDisposition,\n")
source = once(source, "from trader.config.settings import Settings\nfrom trader.execution.dispatch import (\n", "from trader.config.settings import Settings\nfrom trader.execution.tools import query_order as _query_order\nfrom trader.execution.dispatch import (\n")
source = once(source, "    EvidenceSource,\n", "    EffectKind,\n    EvidenceSource,\n")
source = once(source, "    operating_cuts: dict[paper_recovery.NativePaperRecoveryCut, tuple[object, ...]] = field(\n        default_factory=dict\n    )\n", "    operating_cuts: dict[paper_recovery.NativePaperRecoveryCut, tuple[object, ...]] = field(\n        default_factory=dict\n    )\n    primary: _PrimaryLifecycle | None = None\n    s9_started: PaperPrimaryStageTerminal | None = None\n")
source = once(source, "@dataclass(slots=True)\nclass _OperatingRecoveryPending:", (E / "query_source_types.py.txt").read_text(encoding="utf-8") + "@dataclass(slots=True)\nclass _OperatingRecoveryPending:")
source = once(source, "_ECONOMIC_HOLDERS = tuple(\n", (E / "query_order_original.py.txt").read_text(encoding="utf-8") + "_ECONOMIC_HOLDERS = tuple(\n")
source = once(source, "_ECONOMIC_HOLDERS = tuple(\n", (E / "query_disposition_kind.py.txt").read_text(encoding="utf-8") + "_ECONOMIC_HOLDERS = tuple(\n")
source = once(source, '                "_READS_SURFACE",\n', '                "_READS_SURFACE",\n                "_RECEIVER_QUERIES",\n')
source = once(source, "    def bind_entry(self, records: object, plans: object, prices: object) -> None:\n", (E / "query_source_methods.py.txt").read_text(encoding="utf-8") + "\n    def bind_entry(self, records: object, plans: object, prices: object) -> None:\n")
source = once(source, "            binding.economic is not None\n            or binding.task is not None\n", "            binding.economic is not None\n            or binding.task is not None\n            or (binding.primary is not None and binding.primary.state in {\"OPENING\", \"OPEN\", \"HELD\", \"FAULTED\"})\n")
source = once(source, '        ("_RuntimeBinding", _RuntimeBinding),\n', '        ("_RuntimeBinding", _RuntimeBinding),\n        ("_PrimaryReadLoan", _PrimaryReadLoan),\n        ("_PrimaryKey", _PrimaryKey),\n        ("_PrimaryLifecycle", _PrimaryLifecycle),\n        ("PaperPrimaryStageTerminal", PaperPrimaryStageTerminal),\n        ("NativePaperPrimaryReceiver", NativePaperPrimaryReceiver),\n')
source = once(source, '        ("_PrimaryReadLoan", _PrimaryReadLoan),\n', '        ("NativePaperPrimaryHorizonNotSentError", NativePaperPrimaryHorizonNotSentError),\n        ("NativePaperPrimaryPublicationError", NativePaperPrimaryPublicationError),\n        ("NativePaperPrimaryCommittedThenRefusedError", NativePaperPrimaryCommittedThenRefusedError),\n        ("NativePaperPrimaryNotSentError", NativePaperPrimaryNotSentError),\n        ("NativePaperPrimaryOutcomeUnknownError", NativePaperPrimaryOutcomeUnknownError),\n        ("_PrimaryReadLoan", _PrimaryReadLoan),\n')
store = once(store, 'for name in ("_DECLARE_PROTECTION_SOURCE", "_protection_operation")\n', 'for name in ("_DECLARE_PROTECTION_SOURCE", "_protection_operation", "_primary_query_order", "_CHECK_SOURCE")\n')
source = once(source, '    def check(source: NativePaperFinancialSource, *, allow_closed: bool = False) -> _SourceOrigin:\n', '''    primary_fixed = tuple((name, globals()[name]) for name in (
        "_PRIMARY_RECEIVERS", "_PRIMARY_READ_LOANS", "_PRIMARY_QUERY_CAPTURES",
    ))

    def check(source: NativePaperFinancialSource, *, allow_closed: bool = False) -> _SourceOrigin:
        if any(globals().get(name) is not value for name, value in primary_fixed):
            raise NativePaperFinancialUnavailableError("PAPER_PRIMARY_ORIGINAL_REGISTRIES_REQUIRED")
''')

# Keep the preexisting UNOPENED path and consume a real READY only at admission.
for method_name, marker in (
    ("restore_initial_state", '        task = asyncio.current_task()\n'),
    ("restore_startup_state", '        repository = runtime.require_started_repository()\n'),
    ("restore_operating_state", '        repository = runtime.require_started_repository()\n'),
):
    original_method = node_text(source, ["NativePaperFinancialSource", method_name])
    changed_method = once(original_method, marker, '        NativePaperFinancialSource._primary_admit_s9(self)\n' + marker)
    source = once(source, original_method, changed_method)
source = once(source, '        binding = origin.bound[0]\n        operating_tasks = tuple(binding.operating_pending)\n', '        binding = origin.bound[0]\n        await NativePaperFinancialSource._quiesce_primary_stage(self, binding)\n        operating_tasks = tuple(binding.operating_pending)\n')
source = once(source, '        for binding in origin.bound:\n            for operating_pending, _witness in binding.operating_pending.values():\n', '        for binding in origin.bound:\n            life = binding.primary\n            if life is not None:\n                life.revoked = True\n                for key in life.keys.values():\n                    with key.lock:\n                        key.revoked = True\n                retained = retained or bool(life.tasks or life.errors or any(\n                    key.loan is not None or key.capture is not None for key in life.keys.values()\n                ))\n            for operating_pending, _witness in binding.operating_pending.values():\n')

source = once(source, "retained = retained or bool(life.tasks or life.errors or any(", "retained = retained or bool(life.tasks or any(")
source = once(source, "key.loan is not None or key.capture is not None for key in life.keys.values()\n                ))", "key.loan is not None or key.capture is not None\n                    or (key.resources_started and not key.resources_closed) for key in life.keys.values()\n                ))")
outputs.update({np_name:native,risk_name:risk,store_name:store,runtime_name:runtime,source_name:source})
records_name = "src/trader/sys/service/paper_order_records.py"
records = load(records_name)
records = once(records, "def _engine(actor: object, owner: _ActorOwner) -> ExecEngine:\n", '''def native_query_boot(records: NativePaperOrderRecords) -> str:
    """Original registered engine boot; DATA equality cannot bind an engine."""
    owner = _cleanup_owned(records)
    engine = _engine(records, owner)
    return engine._boot_id


def _engine(actor: object, owner: _ActorOwner) -> ExecEngine:
''')
outputs[records_name] = records
effects_name = "src/trader/sys/service/paper_primary_effects.py"
effects = load(effects_name)
effects = once(effects, "from trader.store.repos.base import RepositoryError\n", "from trader.sys.service.paper_financial_source import NativePaperPrimaryReceiver\nfrom trader.store.repos.base import RepositoryError\n")
effects = once(effects, "@dataclass(frozen=True, slots=True)\nclass PaperPrimaryEffectRefusal:", '__all__ = ["NativePaperPrimaryReceiver", "PaperPrimaryEffectReceipt", "PaperPrimaryEffectRefusal", "complete_primary_effects_pending"]\n\n\n@dataclass(frozen=True, slots=True)\nclass PaperPrimaryEffectRefusal:')
outputs[effects_name] = effects
exec(compile((E / "assemble_query_disposition.py").read_text(encoding="utf-8"), str(E / "assemble_query_disposition.py"), "exec"))
exec(compile((E / "assemble_closed_stage_census.py").read_text(encoding="utf-8"), str(E / "assemble_closed_stage_census.py"), "exec"))
exec(compile((E / "assemble_boot_custody.py").read_text(encoding="utf-8"), str(E / "assemble_boot_custody.py"), "exec"))
