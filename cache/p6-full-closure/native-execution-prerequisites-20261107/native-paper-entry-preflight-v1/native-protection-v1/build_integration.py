"""Build exact leased-file proposals from Git, never edit leased files."""
from __future__ import annotations
import ast
import difflib
import hashlib
import json
import re
import subprocess
from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-protection')
E = Path(__file__).parent
BASE = '04e44aca2cf5d8800bfcb067523dabd0cea14058'
paths = (
    'src/trader/risk/native_paper.py',
    'src/trader/store/repos/paper.py',
    'src/trader/store/repos/paper_risk.py',
    'src/trader/sys/service/paper_financial_source.py',
    'src/trader/sys/service/paper_runtime.py',
    'src/trader/sys/service/paper_service.py',
)
original = {p: subprocess.run(['git','show',f'{BASE}:{p}'],cwd=W,check=True,capture_output=True).stdout.decode('utf-8') for p in paths}
texts = dict(original)
def replace(path, before, after, count=1):
    assert texts[path].count(before) == count, (path,before[:100],texts[path].count(before),count)
    texts[path] = texts[path].replace(before,after)
def edit(path, qualified, operation):
    nodes = ast.parse(texts[path]).body
    for name in qualified.split('.'):
        node = next(n for n in reversed(nodes) if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name == name)
        nodes = node.body
    lines = texts[path].splitlines(keepends=True)
    before=''.join(lines[node.lineno-1:node.end_lineno])
    after=operation(before)
    assert before!=after,(path,qualified)
    texts[path]=''.join(lines[:node.lineno-1])+after+''.join(lines[node.end_lineno:])
def once(before, old, new):
    pattern=('(?m)^' if old.startswith(' ') else '')+re.escape(old)
    assert len(re.findall(pattern,before))==1,(old[:100],len(re.findall(pattern,before)))
    return re.sub(pattern,lambda _match:new,before)

N=paths[0]
replace(N,'    SETTING_OUTCOME = "SETTING_OUTCOME"','    SETTING_OUTCOME = "SETTING_OUTCOME"\n    PROTECTION_OUTCOME = "PROTECTION_OUTCOME"')
replace(N,'def _system_actor_operation(name: str) -> FunctionType:\n', '''def _system_actor_operation(name: str, captured: object = None) -> FunctionType:
    if captured is not None:
        if type(captured) is not _NativePaperSystemInput:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SYSTEM_INPUT_REQUIRED")
        resolver = _require_native_paper_system_execution(_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_protection_risk_operation")
        selected = resolver("protection_actor_operation")(captured, name)
        if selected is not None:
            return cast("FunctionType", selected)
''')
for name, argument in [('_system_capture_current','captured'),('_system_outcome_json','captured'),('_system_runtime_storage','captured.system'),('_system_runtime_metadata','captured.system'),('_finish_system_capture','value')]:
    old=f'_system_actor_operation("{name}")'
    texts[N]=texts[N].replace(old,f'_system_actor_operation("{name}", {argument})')
edit(N,'prepare_native_paper_system',lambda s:once(s,'    record, phase, evidence = captured.record, captured.phase, captured.evidence\n','''    resolver = _require_native_paper_system_execution(_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_protection_risk_operation")
    if resolver("protection_actor_operation")(captured, "_system_capture_current") is not None:
        return cast("PaperSystemCalculation", resolver("prepare_protection_system")(captured, machine, parent=parent))
    record, phase, evidence = captured.record, captured.phase, captured.evidence
'''))
edit(N,'_make_system_execution_originals',lambda s:s.replace('            "_system_execution_current",','            "_system_execution_current",\n            "_protection_risk_operation",\n            "_native_paper_economic_access",').replace('            "_declare_operating_preparation",\n            "_declare_operating_runtime",\n            "_operating_runtime_operations",\n            "_operating_preparation_current",\n        }','            "_declare_operating_preparation",\n            "_declare_operating_runtime",\n            "_operating_runtime_operations",\n            "_operating_preparation_current",\n            "_protection_risk_operation",\n        }'))
risk_factory='''
def _make_protection_risk_operations() -> Callable[[str], FunctionType]:
    from trader.risk import paper_protection as module  # noqa: PLC0415 -- Separate issuer has no runtime import of this defining module.
    namespace = vars(module)
    functions = tuple((name, fn, fn.__code__, fn.__globals__, fn.__closure__, tuple(cell.cell_contents for cell in fn.__closure__ or ()), fn.__defaults__, fn.__kwdefaults__) for name, fn in namespace.items() if type(fn) is FunctionType and (fn.__globals__ is namespace or name == "protection_journal_data"))
    domain = sys.modules["trader_domain.paper_protection"]
    domain_scope = vars(domain)
    domain_functions = tuple((name, fn, fn.__code__, fn.__globals__) for name, fn in domain_scope.items() if type(fn) is FunctionType and fn.__globals__ is domain_scope)
    domain_classes = tuple((name, kind, kind.__mro__, tuple(vars(kind).items()), tuple((fn, fn.__code__, fn.__globals__) for fn in vars(kind).values() if type(fn) is FunctionType)) for name, kind in domain_scope.items() if type(kind) is type and kind.__module__ == domain.__name__)
    fixed = tuple((name, namespace[name]) for name in ("_ACTOR_MODULE", "_OPERATIONS", "_ISSUED", "_ISSUER_CLASS", "_ISSUER_NAMESPACE", "_ISSUER_MRO", "_ISSUER_FUNCTIONS"))
    def operation(name: str) -> FunctionType:
        if sys.modules.get("trader_domain.paper_protection") is not domain or any(domain_scope.get(label) is not fn or fn.__code__ is not code or fn.__globals__ is not globals_ for label, fn, code, globals_ in domain_functions):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_DOMAIN_CODEC_CHANGED")
        for label, kind, mro, layout, methods in domain_classes:
            if domain_scope.get(label) is not kind or kind.__mro__ != mro or any(vars(kind).get(key) is not value for key, value in layout) or any(key not in dict(layout) and not (key == "__slotnames__" and type(value) is list and tuple(value) == tuple(dict(layout).get("__slots__", ()))) for key, value in vars(kind).items()) or any(fn.__code__ is not code or fn.__globals__ is not globals_ for fn, code, globals_ in methods):
                raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_DOMAIN_DATA_CHANGED")
        if sys.modules.get("trader.risk.paper_protection") is not module or any(namespace.get(label) is not value for label, value in fixed):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_RISK_ISSUER_REQUIRED")
        for label, fn, code, globals_, closure, cells, defaults, kwdefaults in functions:
            if namespace.get(label) is not fn or fn.__code__ is not code or fn.__globals__ is not globals_ or fn.__closure__ is not closure or fn.__defaults__ is not defaults or fn.__kwdefaults__ is not kwdefaults or any(cell.cell_contents is not value for cell, value in zip(closure or (), cells, strict=True)):
                raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_RISK_OPERATION_CHANGED")
        operations = {label: fn for label, fn, *_rest in functions}
        operations["_issuer_originals"]()
        if name not in operations:
            raise InvalidCommit("PAPER_PROTECTION_UNKNOWN_RISK_OPERATION")
        return operations[name]
    return operation


_protection_risk_operation = _make_protection_risk_operations()

'''
needle='(\n    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION,\n'
position=texts[N].index(needle)
texts[N]=texts[N][:position]+risk_factory+texts[N][position:]
replace(N,'        ("_read_native_operating_recovery", True),','''        ("_read_native_operating_recovery", True),
        ("_read_native_protection_origin", True),
        ("_read_native_protection_checkpoint", True),
        ("_publish_native_protection_checkpoint", True),
        ("_read_native_protection_census", True),
        ("_recheck_native_protection_census", True),
        ("_native_protection_cover_type", True),
        ("_protection_store_operation", False),''')

P=paths[1]
replace(P,'_NATIVE_FLAT_PORTS_ISSUED: list[tuple[_NativeFlatSourcePorts, dict[str, Any], FunctionType]] = []','_NATIVE_FLAT_PORTS_ISSUED: list[tuple[_NativeFlatSourcePorts, dict[str, Any], FunctionType, tuple[Any, ...]]] = []')
edit(P,'_make_native_flat_declaration_factory',lambda s:once(s,'        _NATIVE_FLAT_PORTS_ISSUED.append((result, namespace, vars(source)["__init__"]))','''        protection_roles = tuple((name, fn, fn.__code__, fn.__globals__, fn.__closure__, tuple(cell.cell_contents for cell in fn.__closure__ or ()), fn.__defaults__, fn.__kwdefaults__) for name in ("_DECLARE_PROTECTION_SOURCE", "_protection_operation") for fn in (cast("FunctionType", namespace[name]),))
        _NATIVE_FLAT_PORTS_ISSUED.append((result, namespace, vars(source)["__init__"], protection_roles))'''))
edit(P,'_native_flat_ports_canonical',lambda s:s+'''
    for name, fn, code, globals_, closure, cells, defaults, kwdefaults in witness[3]:
        if type(fn) is not FunctionType or fn.__code__ is not code or fn.__globals__ is not globals_ or fn.__closure__ is not closure or fn.__defaults__ is not defaults or fn.__kwdefaults__ is not kwdefaults or namespace.get(name) is not fn or any(cell.cell_contents is not value for cell, value in zip(closure or (), cells, strict=True)):
            raise RepositoryError("PAPER_PROTECTION_SOURCE_RESOLVER_CHANGED")
''')
replace(P,'    def _consume(self, writer: WriterConnection) -> None:\n','''    def _read_native_protection_origin(self, writer: WriterConnection, publication_id: str, event_ordinal: int, *, deadline_ns: int) -> object:
        with writer.read_budget(_protection_store_operation("read_check")(self, writer, deadline_ns)):
            return _protection_store_operation("capture_protection_origin")(self, writer, publication_id, event_ordinal)

    def _read_native_protection_checkpoint(self, writer: WriterConnection, origin: object, *, deadline_ns: int) -> object:
        self._verify_native_owner()
        if writer.transaction_active or not self.owner.audit_connection_is_owned(writer):
            raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COMMITTED_WRITER_REQUIRED")
        with writer.read_budget(_protection_store_operation("read_check")(self, writer, deadline_ns)):
            self._sync(writer, self._financial_scopes)
            return _protection_store_operation("latest_checkpoint")(self, writer, origin)

    def _publish_native_protection_checkpoint(self, writer: WriterConnection, captured: object) -> str:
        return cast("str", _protection_store_operation("publish_checkpoint")(self, writer, captured))

    def _read_native_protection_census(self, writer: WriterConnection, *, deadline_ns: int) -> object:
        with writer.read_budget(_protection_store_operation("read_check")(self, writer, deadline_ns)):
            return _protection_store_operation("read_protection_census")(self, writer)

    def _recheck_native_protection_census(self, writer: WriterConnection, *, deadline_ns: int) -> object:
        with writer.read_budget(_protection_store_operation("read_check")(self, writer, deadline_ns)):
            return _protection_store_operation("recheck_protection_census")(self, writer)

    def _native_protection_cover_type(self) -> type[object]:
        return cast("type[object]", _protection_store_operation("protection_cover_kind")(self))

    def _consume(self, writer: WriterConnection) -> None:
''')
edit(P,'PaperRepository._consume',lambda s:once(s,'                    self._risk_publication = self._risk.verify(\n','''                    protection_text = event.payload.get("plan_origin_json")
                    if type(protection_text) is str:
                        protection_origin = loads_strict(protection_text.encode("ascii"))
                        if type(protection_origin) is dict and protection_origin.get("format") == "trader.native-paper-protection-origin.v1":
                            _protection_store_operation("check_system_origin")(self, writer, protection_text)
                    self._risk_publication = self._risk.verify(
''').replace('                elif event.kind == PAPER_CONFIGURATION_EVENT_KIND:', '''                elif event.kind == "PAPER_PROTECTION_CHECKPOINT_V1":
                    _protection_store_operation("consume_checkpoint")(self, writer, event)
                elif event.kind == PAPER_CONFIGURATION_EVENT_KIND:'''))
edit(P,'PaperRepository._publish_native_system',lambda s:once(s,'            with writer.transaction():\n','''            if origin.get("format") == "trader.native-paper-protection-origin.v1":
                _protection_store_operation("check_system_origin")(self, writer, calculated.origin_json)
            with writer.transaction():
'''))
edit(P, 'PaperRepository._publish_native_system', lambda text: text.replace(
    '            self._sync(writer, self._financial_scopes)\n',
    '            if _protection_store_operation("system_origin_is_protection")(captured.origin_json):\n'
    '                with writer.read_budget(_protection_store_operation("read_check")(self, writer, captured.deadline_ns)):\n'
    '                    self._sync(writer, self._financial_scopes)\n'
    '            else:\n'
    '                self._sync(writer, self._financial_scopes)\n'
).replace(
    '                _protection_store_operation("check_system_origin")(self, writer, calculated.origin_json)\n',
    '                with writer.read_budget(_protection_store_operation("read_check")(self, writer, captured.deadline_ns)):\n'
    '                    _protection_store_operation("check_system_origin")(self, writer, calculated.origin_json)\n'
))
edit(P, 'PaperRepository._publish_native_system', lambda text: once(text,
    '        def publish(writer: WriterConnection) -> PaperSystemCalculation:',
    '        def publish(writer: WriterConnection) -> PaperSystemCalculation:  # noqa: C901, PLR0912, PLR0915 -- Preserve original SYSTEM/FULL body plus protection-only physical read budgets.'))
# The defining factory retains originals before any instance or arbitrary callback exists.
store_factory='''
def _make_protection_store_operations() -> object:
    from trader.store.repos import paper_protection as module
    namespace = vars(module)
    resolver = namespace["_access_require"]
    if type(resolver) is not FunctionType:
        raise RepositoryError("PAPER_PROTECTION_ORIGINAL_SOURCE_RESOLVER_REQUIRED")
    resolver_token = namespace["_ACCESS_TOKEN"]
    resolver_code, resolver_scope = resolver.__code__, resolver.__globals__
    resolver_closure = resolver.__closure__
    resolver_cells = tuple(cell.cell_contents for cell in resolver_closure or ())
    resolver_defaults, resolver_kwdefaults = resolver.__defaults__, resolver.__kwdefaults__
    functions = tuple((name, fn, fn.__code__, fn.__globals__) for name, fn in namespace.items() if type(fn) is FunctionType and (fn.__globals__ is namespace or name in {"protection_journal_data", "_NATIVE_STORE_HEALTH_CONNECTION"}))
    ordering = tuple((name, namespace[name]) for name in ("heappush", "heappop"))
    domain = sys.modules["trader_domain.paper_protection"]
    domain_scope = vars(domain)
    domain_functions = tuple((name, fn, fn.__code__, fn.__globals__) for name, fn in domain_scope.items() if type(fn) is FunctionType and fn.__globals__ is domain_scope)
    classes = tuple((name, kind, kind.__mro__, tuple(vars(kind).items()), tuple((fn, fn.__code__, fn.__globals__) for fn in vars(kind).values() if type(fn) is FunctionType)) for name, kind in namespace.items() if type(kind) is type and kind.__module__ == module.__name__)
    def operation(name: str) -> FunctionType:
        if (resolver.__code__ is not resolver_code or resolver.__globals__ is not resolver_scope
            or resolver.__closure__ is not resolver_closure or resolver.__defaults__ is not resolver_defaults
            or resolver.__kwdefaults__ is not resolver_kwdefaults
            or any(cell.cell_contents is not value for cell, value in zip(resolver_closure or (), resolver_cells, strict=True))
            or namespace.get("_access_require") is not resolver or namespace.get("_ACCESS_TOKEN") is not resolver_token):
            raise RepositoryError("PAPER_PROTECTION_ORIGINAL_SOURCE_RESOLVER_CHANGED")
        if (sys.modules.get("trader.store.repos.paper_protection") is not module
            or any(namespace.get(label) is not original for label, original in ordering)):
            raise RepositoryError("PAPER_PROTECTION_ORIGINAL_STORE_HELPER_REQUIRED")
        if sys.modules.get("trader_domain.paper_protection") is not domain or any(domain_scope.get(label) is not fn or fn.__code__ is not code or fn.__globals__ is not globals_ for label, fn, code, globals_ in domain_functions):
            raise RepositoryError("PAPER_PROTECTION_ORIGINAL_DOMAIN_CODEC_CHANGED")
        for label, fn, code, globals_ in functions:
            if fn.__code__ is not code or fn.__globals__ is not globals_ or namespace.get(label) is not fn:
                raise RepositoryError("PAPER_PROTECTION_ORIGINAL_STORE_OPERATION_CHANGED")
        for label, kind, mro, layout, methods in classes:
            if namespace.get(label) is not kind or kind.__mro__ != mro or any(vars(kind).get(key) is not value for key, value in layout) or any(key not in dict(layout) and not (key == "__slotnames__" and type(value) is list and tuple(value) == tuple(dict(layout).get("__slots__", ()))) for key, value in vars(kind).items()):
                raise RepositoryError("PAPER_PROTECTION_ORIGINAL_CENSUS_CLASS_CHANGED")
            if any(fn.__code__ is not code or fn.__globals__ is not globals_ for fn, code, globals_ in methods):
                raise RepositoryError("PAPER_PROTECTION_ORIGINAL_CENSUS_METHOD_CHANGED")
        matches = tuple(fn for label, fn, _code, _globals in functions if label == name)
        if len(matches) != 1:
            raise RepositoryError("PAPER_PROTECTION_UNKNOWN_STORE_OPERATION")
        return matches[0]
    return operation


_protection_store_operation = cast("Callable[[str], FunctionType]", _make_protection_store_operations())

'''
needle='_NATIVE_PAPER_ISSUER = '
position=texts[P].index(needle)
texts[P]=texts[P][:position]+store_factory+texts[P][position:]

J=paths[2]
edit(J,'PaperRiskEvent.origin_bindings',lambda s:once(s,'            expected = {\n','''            if isinstance(origin, dict) and origin.get("format") == "trader.native-paper-protection-origin.v1":
                from trader.store.repos.paper_protection import validate_protection_event
                validate_protection_event(self)
                return self
            expected = {
'''))
edit(J,'_native_system_journal_value',lambda s:once(s,'    if (\n','''    if type(origin_json) is str:
        protection_origin = loads_strict(origin_json.encode("ascii"))
        if type(protection_origin) is dict and protection_origin.get("format") == "trader.native-paper-protection-origin.v1":
            from trader.store.repos.paper_protection import protection_journal_value
            value = protection_journal_value(current, cut, record, evidence, origin_json=origin_json)
            _next_machine(value, current.machine)
            return value
    if (
'''))
edit(J,'_setting_dispatch_outcome',lambda s:once(s,'    if (\n','''    if isinstance(origin, dict) and origin.get("format") == "trader.native-paper-protection-origin.v1" and origin.get("phase") == "PROTECTION_OUTCOME":
        from trader.store.repos.paper_protection import validate_protection_event
        validate_protection_event(value)
        if old_dispatch is None or states.get(record.key) != "SENT":
            raise AuditIntegrityError("PAPER_PROTECTION_OUTCOME_FROM_STATE_REFUSED")
        states[record.key] = "OUTCOME"
        return True
    if (
'''))

S=paths[3]
replace(S,'from trader_domain.venue_models import (\n','from trader_domain.venue_models import (\n    AlgoRequest,\n    CancelRequest,\n')
replace(S,'    from trader.sys.service.paper_plans import _Owners','''    from trader.sys.service.paper_plans import _Owners
    from trader.sys.service.paper_protection_source import _ProtectionPlanOwners, _ProtectionStage
    from trader.sys.service.paper_protection_records import _ProtectionOwner''')
replace(S,'    owners: _Owners','    owners: _Owners | _ProtectionPlanOwners')
replace(S,'    setting: object | None = None','    setting: object | None = None\n    protection: _ProtectionStage | None = None')
source_methods='''    async def submit_protection(self, venue: PaperVenue, token: DispatchToken, request: AlgoRequest | OrderRequest | CancelRequest, *, deadline_ns: int) -> object:
        return await _protection_operation("submit_protection")(self, venue, token, request, deadline_ns=deadline_ns)

    def protection_in_task(self, venue: PaperVenue, token: DispatchToken, request: AlgoRequest | OrderRequest | CancelRequest, deadline_ns: int) -> bool:
        return cast("bool", _protection_operation("protection_in_task")(self, venue, token, request, deadline_ns))

    def require_protection_envelope(self, venue: PaperVenue, token: DispatchToken, request: AlgoRequest | OrderRequest | CancelRequest, deadline_ns: int) -> None:
        _protection_operation("require_protection_envelope")(self, venue, token, request, deadline_ns)

    def protection_algo_data(self, venue: PaperVenue, token: DispatchToken, request: AlgoRequest, deadline_ns: int) -> AlgoRequest:
        return cast("AlgoRequest", _protection_operation("protection_algo_data")(self, venue, token, request, deadline_ns))

    def protection_order_data(self, venue: PaperVenue, token: DispatchToken, request: OrderRequest, deadline_ns: int) -> OrderRequest:
        return cast("OrderRequest", _protection_operation("protection_order_data")(self, venue, token, request, deadline_ns))

    def require_protection_checkpoint(self, captured: object, writer: WriterConnection) -> dict[str, Any]:
        return cast("dict[str, Any]", _protection_operation("require_protection_checkpoint")(self, captured, writer))

    def protection_checkpoint_read_deadline(self, captured: object, writer: WriterConnection) -> int:
        return cast("int", _protection_operation("checkpoint_read_deadline")(self, captured, writer))

    def protection_stage_for(self, actor: object, *, cleanup: bool = False) -> object:
        return _protection_operation("protection_stage")(actor, cleanup=cleanup)

    async def checkpoint_protection_for(self, actor: object, desk: object, trade_id: str) -> None:
        await _protection_operation("checkpoint_protection")(actor, desk, trade_id)

    def protection_outcome_payload(self, actor: object, proof: object) -> str:
        return cast("str", _protection_operation("outcome_payload")(actor, proof))

    def protection_cover_kind(self) -> type[object]:
        return cast("type[object]", _protection_operation("protection_cover_kind")())

    def construct_protection(self, runtime: NativePaperRuntime, clock_bundle: object, market: object) -> object:
        return _protection_operation("construct_protection")(self, runtime, clock_bundle, market)

    def require_protection_producer(self, runtime: NativePaperRuntime, producer: object) -> object:
        return _protection_operation("require_protection")(self, runtime, producer)

'''
replace(S,'    def capture_economic_clock(self, venue: PaperVenue, clock: PaperOperationClock) -> None:\n',source_methods+'    def capture_economic_clock(self, venue: PaperVenue, clock: PaperOperationClock) -> None:\n')
# Existing ENTRY/SETTING selection is untouched at its public admissions. Only
# consumers of already-issued economic custody include the separate actor.
for qualified in (
    'NativePaperFinancialSource.context',
    'NativePaperFinancialSource._economic_contract_price',
    '_economic_operation_current',
):
    edit(S,qualified,lambda s:once(s,'economic = binding.economic','economic = _protection_operation("select_economic")(' + ('self' if qualified.startswith('NativePaper') else 'source') + ')'))
for qualified in ('NativePaperFinancialSource.economic_install_clock','NativePaperFinancialSource.economic_installed'):
    edit(S,qualified,lambda s:s.replace(' or origin.bound[0].economic is None','').replace('economic = binding.economic','economic = _protection_operation("select_economic")(self, saved=saved)'))
edit(S,'_economic_issued',lambda s:once(s,'    economic = binding.economic','    economic = _protection_operation("select_economic")(source, operation)'))
edit(S,'_economic_worker_current',lambda s:once(s,'    if binding.economic is not operation.binding:', '    if _protection_operation("select_economic")(source, operation) is not operation.binding:').replace('if operation.setting is None and (','if operation.setting is None and operation.protection is None and ('))
edit(S,'_economic_operation_current',lambda s:once(s,'if operation.setting is None and (','if operation.setting is None and operation.protection is None and ('))
for function in ('_economic_operation_current','_economic_worker_current'):
    edit(S,function,lambda s:once(s,'    if operation.setting is None and operation.protection is None and (','    if operation.protection is not None:\n        _protection_operation("check_economic_stage")(source, operation)\n    if operation.setting is None and operation.protection is None and ('))
edit(S,'_economic_task_operation',lambda s:s.replace(' or origin.bound[0].economic is None','').replace('    economic = origin.bound[0].economic\n','    economic = _protection_operation("select_economic")(source)\n    if economic is None:\n        return None\n'))
edit(S,'_economic_transition_operation',lambda s:s.replace(' or origin.bound[0].economic is None','').replace('    economic = binding.economic\n    if economic is None:\n        return None\n','').replace('        for operation, _witness in economic.issued.values()','        for economic in _protection_operation("economic_bindings")(source)\n        for operation, _witness in economic.issued.values()'))
edit(S,'_economic_actor',lambda s:once(s,'    _journal_issuer_definition()\n','''    protection = _protection_operation("actor_operations")(binding)
    if protection is not None:
        return cast("tuple[_ActorOwner, ExecEngine, dict[str, FunctionType]]", protection)
    _journal_issuer_definition()
'''))
edit(S,'NativePaperFinancialSource.capture_economic_clock',lambda s:once(s,'            or clock.now_utc_ns() >= approval.valid_until_utc_ns','            or (operation.protection is None and clock.now_utc_ns() >= approval.valid_until_utc_ns)'))
edit(S,'NativePaperFinancialSource.context',lambda s:once(s,'            reservation_id=approval.reservation_id,','            reservation_id=approval.reservation_id if operation.protection is None else None,'))
edit(S,'NativePaperFinancialSource._check_primary_core_data',lambda s:once(s,'        if operation.setting is not None or transition.reply_kind != "ORDER":','''        if operation.protection is not None:
            _protection_operation("check_core_data")(self, operation, transition)
            return
        if operation.setting is not None or transition.reply_kind != "ORDER":'''))
edit(S,'NativePaperFinancialSource.enroll_economic',lambda s:once(s,'            or transition.operation != ("SUBMIT_ORDER" if operation.setting is None else "LEVERAGE")','''            or transition.operation != (
                _protection_operation("transition_operation")(operation)
                if operation.protection is not None
                else "SUBMIT_ORDER" if operation.setting is None else "LEVERAGE"
            )'''))
edit(S,'NativePaperFinancialSource._run_economic',lambda s:once(s,'            if operation.setting is None:\n','''            if operation.protection is not None:
                outcome.value = await _protection_operation("dispatch_economic")(operation)
                if operation.phase.physical is not None:
                    _protection_operation("retain_outcome")(operation, outcome.value)
            elif operation.setting is None:
''').replace('if operation.setting is None and operation.phase.physical is not None:', 'if operation.setting is None and operation.protection is None and operation.phase.physical is not None:').replace('                self._retire_primary_completion(operation)','                if operation.protection is None:\n                    self._retire_primary_completion(operation)'))
edit(S,'NativePaperFinancialSource._prepare_economic_commit',lambda s:once(s,'            source="NATIVE_ORIGINAL_PRIMARY_SENT_OPERATION"','            source="NATIVE_ORIGINAL_PROTECTION_SENT_OPERATION" if operation.protection is not None else "NATIVE_ORIGINAL_PRIMARY_SENT_OPERATION"'))
edit(S,'NativePaperFinancialSource.latest',lambda s:once(s,'        if (\n','''        if _protection_operation("query_current")(self, venue) is not None:
            return cast("PaperSaved", await _protection_operation("query_latest")(self, venue))
        if (
'''))
edit(S,'NativePaperFinancialSource.install',lambda s:once(s,'        setting = _setting_read_current(self, venue, optional=True)','''        if _protection_operation("query_current")(self, venue) is not None:
            await _protection_operation("query_install")(self, venue, saved)
            return
        setting = _setting_read_current(self, venue, optional=True)'''))
edit(S,'NativePaperFinancialSource.quiesce_economic',lambda s:once(s,'        binding = origin.bound[0]\n','        await _protection_operation("quiesce")(self)\n        binding = origin.bound[0]\n'))
edit(S,'NativePaperFinancialSource.close',lambda s:once(s,'        retained = False','        retained = bool(_protection_operation("close_pending")(self))'))
# Early check: startup cannot observe initial/operating while protection work is
# retained. Merely having an idle protection binding does not block recovery.
for qualified in ('NativePaperFinancialSource.restore_startup_state','NativePaperFinancialSource.restore_operating_state'):
    try:
        edit(S,qualified,lambda s:once(s,'            or binding.operating_cuts\n','            or binding.operating_cuts\n            or _protection_operation("has_pending")(self)\n'))
    except StopIteration:
        raise RuntimeError('required recovery selector name changed: '+qualified)

source_factory='''
def _make_protection_operations() -> tuple[Callable[[], object], Callable[[str], FunctionType]]:
    issued: list[tuple[object, object, tuple[Any, ...], tuple[tuple[str, object], ...]]] = []
    frame = sys._getframe
    def declare() -> object:
        module = sys.modules.get("trader.sys.service.paper_protection_source")
        if type(module) is not ModuleType or issued:
            raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_ONCE_SOURCE_DECLARATION_REQUIRED")
        namespace = vars(module)
        caller = frame(1)
        if caller.f_globals is not namespace or caller.f_code.co_name != "<module>" or "_PROTECTION_SOURCE_DECLARED" in namespace:
            raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_DEFINING_SOURCE_EOF_REQUIRED")
        functions = tuple((name, fn, fn.__code__, fn.__globals__) for name, fn in namespace.items() if type(fn) is FunctionType and (fn.__globals__ is namespace or name == "_risk_require"))
        if not any(name == "_originals" for name, *_rest in functions):
            raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_COMPLETE_SOURCE_REQUIRED")
        marker = object()
        fixed = tuple((name, namespace[name]) for name in ("_BINDINGS", "_PENDING", "_ORIGINS", "_STAGES", "_CHECKPOINTS", "_OUTCOMES", "_FUNCTIONS", "_SURFACES", "_STAGE_SURFACE", "_READS_SURFACE", "source_module", "records_module", "_RISK_TOKEN"))
        issued.append((marker, module, functions, fixed))
        return marker
    def operation(name: str) -> FunctionType:
        module = sys.modules.get("trader.sys.service.paper_protection_source")
        if type(module) is not ModuleType or len(issued) != 1 or issued[0][1] is not module:
            raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_ORIGINAL_SOURCE_HELPER_REQUIRED")
        marker, _module, functions, fixed = issued[0]
        namespace = vars(module)
        if namespace.get("_PROTECTION_SOURCE_DECLARED") is not marker or any(namespace.get(label) is not value for label, value in fixed):
            raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_SOURCE_COMPLETION_CHANGED")
        for label, fn, code, globals_ in functions:
            if type(fn) is not FunctionType or fn.__code__ is not code or fn.__globals__ is not globals_ or namespace.get(label) is not fn:
                raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_ORIGINAL_SOURCE_OPERATION_CHANGED")
        originals = {label: fn for label, fn, _code, _globals in functions}
        originals["_originals"]()
        if name not in originals:
            raise NativePaperFinancialUnavailableError("PAPER_PROTECTION_UNKNOWN_SOURCE_OPERATION")
        return cast("FunctionType", originals[name])
    return declare, operation


_DECLARE_PROTECTION_SOURCE, _protection_operation = _make_protection_operations()

'''
position=texts[S].index('_NATIVE_FLAT_SOURCE_PORTS = _DECLARE_NATIVE_FLAT_SOURCE()')
texts[S]=texts[S][:position]+source_factory+texts[S][position:]
texts[S]+='\nfrom trader.sys.service import paper_protection_source as _protection_source_definition  # noqa: E402, F401 -- Complete the fixed helper after Source ports exist.\n'
texts[S]=texts[S].replace('economic = _protection_operation("select_economic")','economic: _EconomicBinding | None = _protection_operation("select_economic")')
texts[S]=texts[S].replace('for economic in _protection_operation("economic_bindings")(source)','for economic in cast("tuple[_EconomicBinding, ...]", _protection_operation("economic_bindings")(source))')

R=paths[4]
replace(R,'if TYPE_CHECKING:\n','''if TYPE_CHECKING:
    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_protection import NativePaperProtection
''')
replace(R,'        self._startup_result: NativePaperRiskRepository | None = None','        self._startup_result: NativePaperRiskRepository | None = None\n        self._protection: object | None = None')
runtime_methods='''    def bind_native_protection(self, *, clock_bundle: NativePaperClockBundle, market: BinanceMarketSource) -> NativePaperProtection:
        self._current()
        if self._protection is not None:
            raise RuntimeError("PAPER_PROTECTION_ONCE_RUNTIME_BINDING_REQUIRED")
        source, methods = self._native_protection_source()
        self._protection = methods["construct_protection"](source, self, clock_bundle, market)
        return self.require_native_protection()

    def require_native_protection(self) -> NativePaperProtection:
        self._current()
        source, methods = self._native_protection_source()
        return cast("NativePaperProtection", methods["require_protection_producer"](source, self, self._protection))

    def _native_protection_source(self) -> tuple[object, dict[str, FunctionType]]:
        self.require_configuration_store()
        operation = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_native_paper_economic_access"
        )
        source, methods = operation(self._paper)
        if source is not self._open_source:
            raise RuntimeError("PAPER_PROTECTION_SAME_RUNTIME_SOURCE_REQUIRED")
        return source, methods

'''
replace(R,'    def require_started_repository(self) -> NativePaperRiskRepository:\n',runtime_methods+'    def require_started_repository(self) -> NativePaperRiskRepository:\n')

edit(R, '_make_store_paper_origin', lambda text: once(text,
    '    issued: weakref.WeakKeyDictionary[',
    '    resolver = _require_native_paper_system_execution\n    resolver_token = _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION\n    resolver_code, resolver_scope = resolver.__code__, resolver.__globals__\n    resolver_closure = resolver.__closure__\n    resolver_cells = tuple(cell.cell_contents for cell in resolver_closure or ())\n    resolver_defaults, resolver_kwdefaults = resolver.__defaults__, resolver.__kwdefaults__\n    issued: weakref.WeakKeyDictionary[').replace(
    '    def require_original(runtime: NativePaperRuntime) -> ExecutionStoreRuntime:\n',
    '    def require_original(runtime: NativePaperRuntime) -> ExecutionStoreRuntime:\n        if (_require_native_paper_system_execution is not resolver\n            or _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION is not resolver_token\n            or resolver.__code__ is not resolver_code or resolver.__globals__ is not resolver_scope\n            or resolver.__closure__ is not resolver_closure or resolver.__defaults__ is not resolver_defaults\n            or resolver.__kwdefaults__ is not resolver_kwdefaults\n            or any(cell.cell_contents is not value for cell, value in zip(resolver_closure or (), resolver_cells, strict=True))):\n            raise RuntimeError("PAPER_PROTECTION_ORIGINAL_SOURCE_RESOLVER_CHANGED")\n'))
V=paths[5]
edit(V,'NativePaperService._start',lambda s:once(s,'        # Starting/watching the actual native Hub belongs to the production','''        _runtime_operation(runtime, "bind_native_protection")(
            runtime, clock_bundle=self._clock,
            market=wiring.operations["native_source"](wiring.declaration, self._market),
        )
        self._current()
        # Starting/watching the actual native Hub belongs to the production'''))

# Retain original guarded function structure; no original move/rename/split.
replace(N,'            "_native_system_context",\n','            "_native_system_context",\n            "_protection_store_operation",\n', count=2)
for path, qualified, before, after in (
    (N,'prepare_native_paper_system','def prepare_native_paper_system(', 'def prepare_native_paper_system(  # noqa: C901, PLR0912 -- Keep original SETTINGS guards plus a distinct protection issuer.'),
    (P,'PaperRepository._consume','    def _consume(self, writer: WriterConnection) -> None:', '    def _consume(self, writer: WriterConnection) -> None:  # noqa: C901, PLR0912 -- Preserve original replay branches and add authenticated protection consumers.'),
    (S,'NativePaperFinancialSource._run_economic','    async def _run_economic(', '    async def _run_economic(  # noqa: C901, PLR0912 -- Preserve original worker/retirement and add protection outcome.'),
):
    edit(path,qualified,lambda s:once(s,before,after))
for qualified in ('NativePaperFinancialSource.context','NativePaperFinancialSource._economic_contract_price','_economic_worker_current'):
    edit(S,qualified,lambda s:s.replace('origin, binding = _economic_bound(', 'origin, _binding = _economic_bound('))
for path, imported, reason in (
    (N,'from trader.risk.paper_protection import protection_actor_operation','Distinct actor completes after original native types.'),
    (N,'from trader.risk.paper_protection import protection_actor_operation, prepare_protection_system','Distinct actor completes after original native types.'),
    (P,'from trader.store.repos import paper_protection as module','Defining Store class completes before the closed helper capture.'),
    (J,'from trader.store.repos.paper_protection import validate_protection_event','Recursive defining event schema completes before its helper import.'),
    (J,'from trader.store.repos.paper_protection import protection_journal_value','Recursive defining event schema completes before its helper import.'),
    (R,'from trader.risk.native_paper import _NATIVE_PAPER_ECONOMIC_ACCESS','Original completed Source access; no supplied callbacks.'),
):
    texts[path]=texts[path].replace(imported+'\n',imported+'  # noqa: PLC0415 -- '+reason+'\n')

# Proposed-only source graph. The original leased files remain byte-identical.
def finish():
    output=E/'integration-shadows'
    output.mkdir(exist_ok=True)
    proof={'base':BASE,'status':'INCOMPLETE_SOURCE_WIP','files':{}}
    patch=[]
    for path,text in texts.items():
        ast.parse(text,filename=path)
        # Ruff sees the real logical repository path, never a second source tree.
        for args in (('check','--select','I,F401','--fix'),('format',)):
            result=subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-I','-B','-m','ruff',*args,'--config',str(W/'pyproject.toml'),'--stdin-filename',path,'-'],cwd=W,input=text.encode('utf-8'),capture_output=True,check=True)
            text=result.stdout.decode('utf-8')
        ast.parse(text,filename=path)
        target=output/path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(text,encoding='utf-8',newline='\n')
        proof['files'][path]={'base_sha256':hashlib.sha256(original[path].encode()).hexdigest(),'proposed_sha256':hashlib.sha256(text.encode()).hexdigest()}
        patch.extend(difflib.unified_diff(original[path].splitlines(keepends=True),text.splitlines(keepends=True),fromfile='a/'+path,tofile='b/'+path))
    (E/'integration.patch').write_text(''.join(patch),encoding='utf-8',newline='\n')
    (E/'INTEGRATION_WIP.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':
    finish()
