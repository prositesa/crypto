"""Source-only S11 transformation; never imports product modules."""
import ast
from pathlib import Path
import re
import textwrap

root = Path(__file__).resolve().parents[1]

def node_source(text, node):
    return ''.join(text.splitlines(keepends=True)[node.lineno-1:node.end_lineno])

def rewrite(text, operations):
    lines = text.splitlines(keepends=True)
    for start, end, replacement in sorted(operations, reverse=True):
        lines[start-1:end] = [replacement.rstrip()+'\n' if replacement else '']
    result = ''.join(lines)
    ast.parse(result)
    return result

def save(relative, text):
    path = root/relative
    ast.parse(text)
    path.write_text(text, encoding='utf-8', newline='\n')

paper_path = 'src/trader/store/repos/paper.py'
paper = (root/paper_path).read_text(encoding='utf-8')
tree = ast.parse(paper)
nodes = {node.name:node for node in tree.body if isinstance(node,(ast.ClassDef,ast.FunctionDef))}
repo = nodes['PaperRepository']
methods = {node.name:node for node in repo.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
edits = []
def replace(name,text):
    node = nodes[name]
    edits.append((node.lineno,node.end_lineno,text))
def method(name,text):
    node = methods[name]
    edits.append((min([node.lineno,*[v.lineno for v in node.decorator_list]]),node.end_lineno,textwrap.indent(textwrap.dedent(text).strip(),'    ')))

# Plain DATA carries the actual read's resource association. No minted-instance registry.
replace('_NativeFlatHistory', '''@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativeFlatHistory:
    """Startup census and its actual Writer/fingerprint."""
    scopes: tuple[VenueScope, ...]
    latest: tuple[PaperSaved | None, ...]
    financial: PaperFinancialCut | None
    risk: NativePaperSourceV2 | None
    fingerprint: tuple[int, int]
    writer: weakref.ReferenceType[WriterConnection] | None = None
''')
# Include decorator line in replacement, avoiding duplicate dataclass decoration.
edits[-1]=(nodes['_NativeFlatHistory'].decorator_list[0].lineno,nodes['_NativeFlatHistory'].end_lineno,edits[-1][2])
replace('_NativePaperEventWindow','''@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativePaperEventWindow:
    """Owned event read associated with its retained delivery operation."""
    scope: VenueScope
    cursor: tuple[int, int] | None
    batches: tuple[PaperSaved, ...]
    fingerprint: tuple[int, int]
    paper: weakref.ReferenceType[PaperRepository] | None = None
    operation: weakref.ReferenceType[object] | None = None
    writer: weakref.ReferenceType[WriterConnection] | None = None
''')
edits[-1]=(nodes['_NativePaperEventWindow'].decorator_list[0].lineno,nodes['_NativePaperEventWindow'].end_lineno,edits[-1][2])
start = next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='_NATIVE_EVENT_WINDOW_CLASS' for x in n.targets))
edits.append((start.lineno,nodes['_NativeFlatSourcePorts'].end_lineno,''))

# Complete typing boundary for the actual Source calls consumed here. Signatures are copied
# from their defining implementation, replacing unavailable upper-layer types with Any.
pfs = ast.parse((root/'src/trader/sys/service/paper_financial_source.py').read_text(encoding='utf-8'))
pfs_kind = next(n for n in pfs.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperFinancialSource')
source_names = set(re.findall(r'methods\["([^"]+)"\]',paper)) | {
    'require_policy','initial_state_unit','operating_state_unit','protection_cover_kind',
    'require_protection_checkpoint','protection_checkpoint_read_deadline',
}
adapter = (root/'src/trader/adapters/paper/venue.py').read_text(encoding='utf-8')
adapter_names = set(re.findall(r'methods\["([^"]+)"\]',adapter))
source_names |= adapter_names
source_names.discard('_economic_metadata_check')
declarations=[]
for n in pfs_kind.body:
    if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or n.name not in source_names:
        continue
    new = ast.parse(ast.unparse(n)).body[0]
    new.decorator_list=[]
    for arg in [*new.args.posonlyargs,*new.args.args,*new.args.kwonlyargs]:
        if arg.arg != 'self': arg.annotation = ast.Name(id='Any')
    for arg in (new.args.vararg,new.args.kwarg):
        if arg: arg.annotation = ast.Name(id='Any')
    new.returns=ast.Name(id='Any')
    new.body=[ast.Expr(value=ast.Constant(value=Ellipsis))]
    declarations.append(textwrap.indent(ast.unparse(new),'    '))
assert source_names <= {n.name for n in pfs_kind.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
protocol = 'class _NativeFlatSource(Protocol):\n    """Store-to-Source interface, without importing the service layer."""\n'+ '\n'.join(declarations)
replace('_make_native_flat_ports_canonical',protocol+'''

def _DECLARE_NATIVE_FLAT_SOURCE() -> None:
    """Compatibility for the old Source EOF declaration; no runtime authority."""


def _native_flat_source_ports(source: object, policy: PaperFinancialPolicy) -> _NativeFlatSource:
    result = cast("_NativeFlatSource", source)
    result.require_policy(policy)
    return result
''')
for name in ('_make_native_flat_declaration_factory','_complete_native_flat_source_declaration','_make_native_operating_recovery_completion','_native_flat_source_ports','_make_primary_unknown_reservation'):
    replace(name,'')
stage = nodes['_make_primary_stage_census']
stage_method = next(n for n in stage.body if isinstance(n,ast.FunctionDef))
stage_text = textwrap.dedent(node_source(paper,stage_method))
stage_text = stage_text[stage_text.index('def _native_primary_stage_debts'):]
start=stage_text.index('    for fn, code, scope, closure, cells, defaults, keywords in roles:')
end=stage_text.index('    if writer.transaction_active:',start)
stage_text=stage_text[:start]+stage_text[end:]
stage_text=stage_text.replace('if supplied(root.books[RiskBook.PAPER].ledger, record, order):','if _primary_reservation(root.books[RiskBook.PAPER].ledger, record, order).phase is ReservationPhase.UNKNOWN:')
replace('_make_primary_stage_census','')
method('_check_native_flat_history','''
def _check_native_flat_history(self, snapshot: _NativeFlatHistory, writer: WriterConnection) -> None:
    """Recheck the same physical reader, scopes and persisted predecessor."""
    if (
        snapshot.writer is None
        or snapshot.writer() is not writer
        or not self.owner.audit_connection_is_owned(writer)
        or snapshot.scopes != self._financial_scopes
        or self._fingerprint(writer) != snapshot.fingerprint
    ):
        raise RepositoryConflictError("PAPER_NATIVE_FLAT_ORIGINAL_CURRENT_READ_REQUIRED")
''')
method('native_binding','''
def native_binding(self) -> NativePaperBackend:
    """Bind one backend to this actual paper.db owner."""
    self._verify_native_owner()
    with self._native_binding_lock:
        if self._native_backend is None:
            self._native_backend = _issue_native_paper_backend(self)
        return self._native_backend
''')
method('_check_native_event_window','''
def _check_native_event_window(self, window: object, operation: object) -> _NativePaperEventWindow:
    if (
        not isinstance(window, _NativePaperEventWindow)
        or window.paper is None or window.paper() is not self
        or window.operation is None or window.operation() is not operation
        or window.writer is None or window.writer() is None
    ):
        raise RepositoryError("PAPER_NATIVE_EVENT_WINDOW_CHANGED")
    return window
''')
replace('_make_native_system_context','''def _native_system_context(
    publish: Callable[[WriterConnection], PaperSystemCalculation],
) -> Callable[[WriterConnection], PaperSystemCalculation]:
    context = copy_context()
    return lambda writer: context.run(publish, writer)
''')
replace('_make_protection_store_operations','''def _protection_store_operation(name: str) -> Callable[..., Any]:
    from trader.store.repos import paper_protection
    return cast("Callable[..., Any]", getattr(paper_protection, name))
''')
replace('_make_native_query_disposition_writer','')
replace('_make_native_journal_source_capture','''def _native_journal_source(
    paper: PaperRepository, journal: PaperRiskRepository, writer: WriterConnection,
    cut: PaperFinancialCut,
) -> NativePaperSourceV2:
    if (paper._risk is not journal or paper._financial_cut is not cut
        or journal.owner is not paper.owner or not paper.owner.audit_connection_is_owned(writer)):
        raise RepositoryError("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")
    return journal.capture_source(writer, cut)
''')
replace('_make_primary_query_completion_guard','')

# Same-FULL completion is ordinary data flow. A per-repository delivery records one consumption
# until the publisher's finally releases it, and all durable joins remain checked.
validate_builder=nodes['_build_primary_query_validate']
implementation=next(n for n in validate_builder.body if isinstance(n,ast.ClassDef))
validate=next(n for n in implementation.body if isinstance(n,ast.FunctionDef))
v=textwrap.dedent(node_source(paper,validate))
v=v[v.index('def validate'):]
begin=v.index('    if (')
end=v.index('    if (\n        kind_of(writer)',begin)
v=v[:begin]+'''    work.check(caller=False)
'''+v[end:]
v=v.replace('def validate(record:', 'def _validate_primary_query_delivery(self, record:')
aliases={'kind_of':'type','connection_kind':'WriterConnection','paper_kind':'PaperRepository','data_kind':'_PrimaryQueryFullData','error_kind':'RepositoryConflictError','writer_owns':'WriterThread.audit_connection_is_owned','saved_fn':'PaperRepository._primary_query_saved'}
for old,new in aliases.items(): v=re.sub(r'\b'+old+r'\b',new,v)
v=v.replace('own_fields(paper, "__dict__").get("_risk")','paper._risk')

publish_builder=nodes['_build_primary_query_publish_native_primary_query']
imp=next(n for n in publish_builder.body if isinstance(n,ast.ClassDef))
pub=next(n for n in imp.body if isinstance(n,ast.FunctionDef))
pubtext=textwrap.dedent(node_source(paper,pub))
pubtext=pubtext[pubtext.index('def _publish_native_primary_query'):]
begin=pubtext.index('    if (')
end=pubtext.index('    if (\n        type(work)',begin)
pubtext=pubtext[:begin]+pubtext[end:]
pubtext=pubtext.replace('_native_query_disposition_writer(work, captured)','native_paper_query_disposition_writer(work, captured)')
pubtext=pubtext.replace('delivery = issue(\n                                self,','delivery = self._issue_primary_query_delivery(')
pubtext=pubtext.replace('_complete_primary_effects_with_query(self, writer, delivery)','self._complete_primary_effects_with_query(writer, delivery)')
pubtext=pubtext.replace('release(delivery)','self._release_primary_query_delivery(delivery)')
start=pubtext.index('            issuer = work._capture.backend._issuer')
end=pubtext.index('            with writer.read_budget(check):',start)
pubtext=pubtext[:start]+pubtext[end:]
pubtext=pubtext.replace('_capture_source(self, journal, writer, post_cut)','_native_journal_source(self, journal, writer, post_cut)')

delivery_methods='''
def _issue_primary_query_delivery(
    self, writer: WriterConnection, work: NativePaperWork, captured: _NativePaperQueryInput,
    disposition: _QueryDisposition,
    plan: tuple[PaperRiskPublication, str, tuple[PaperPrimaryEffectDebt, ...]],
) -> NativePaperWork:
    work.check(caller=False)
    if work in self._primary_query_deliveries:
        raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_DELIVERY_ALREADY_ISSUED")
    journal = self._risk
    if journal is None:
        raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_ORIGINAL_JOURNAL_REQUIRED")
    current, publication_id, planned = plan
    actual = journal._event(writer, publication_id)
    data = _PrimaryQueryFullData(current, VerifiedPrimaryQuery(actual, canonical_bytes(actual.payload), captured.record.key), captured.served, planned)
    record = (writer, journal, self, work, captured, disposition, data, False)
    self._validate_primary_query_delivery(record)
    self._primary_query_deliveries[work] = record
    return work

def _complete_primary_effects_with_query(self, writer: WriterConnection, delivery: NativePaperWork) -> tuple[tuple[str, str], ...]:
    record = self._primary_query_deliveries.get(delivery)
    if record is None or record[0] is not writer or record[1] is not self._risk or record[-1]:
        raise RepositoryConflictError("PAPER_PRIMARY_QUERY_UNISSUED_OR_USED_COMPLETION_DELIVERY")
    check = self._primary_read_check(writer, record[4].deadline_ns)
    with writer.read_budget(check):
        data = self._validate_primary_query_delivery(record)
        self._primary_query_deliveries[delivery] = (*record[:-1], True)
    return record[1]._complete_primary_effects_with_query_pending(writer, data, read_check=check)

def _release_primary_query_delivery(self, delivery: NativePaperWork | None) -> None:
    if delivery is not None:
        self._primary_query_deliveries.pop(delivery, None)
'''
for name in ('_build_primary_query_validate','_build_primary_query_issue','_build_primary_query_native_query_completion_inputs','_build_primary_query_complete_primary_effects_with_query','_build_primary_query_release','_build_primary_query_publish_native_primary_query','_make_primary_query_completion_family'):
    replace(name,'')
# Add normal methods at class end; no method installation after class creation.
edits.append((repo.end_lineno+1,repo.end_lineno,textwrap.indent('\n'+stage_text+'\n'+v+'\n'+delivery_methods+'\n'+pubtext,'    ')))
paper=rewrite(paper,edits)

# Delete top-level declarations/installations belonging only to removed factories.
parsed=ast.parse(paper); removed=[]
obsolete={'_NATIVE_FLAT_PORTS_KIND','_native_flat_ports_canonical','_DECLARE_NATIVE_FLAT_SOURCE','_NATIVE_FLAT_PORTS_CANONICAL','_DECLARE_NATIVE_OPERATING_RECOVERY','_NATIVE_OPERATING_RECOVERY_CANONICAL','_primary_reservation_originals','_primary_unknown_reservation','_ECONOMIC_RECEIPT_LAYOUTS','_NATIVE_SYSTEM_CONTEXT_RUN','_native_system_context','_protection_store_operation','_native_query_disposition_writer','_PRIMARY_QUERY_PUBLISH','_PRIMARY_QUERY_COMPLETE','_native_query_completion_inputs','_primary_query_completion_originals','_native_journal_source','_NATIVE_PAPER_ISSUER','_NATIVE_FLAT_HISTORY','_NATIVE_FLAT_CHECK_HISTORY','_PAPER_JOURNAL_CLASS','_PAPER_JOURNAL_PUBLISH','_PAPER_JOURNAL_CODE','_PAPER_JOURNAL_GLOBALS','_PAPER_SYSTEM_PUBLISH','_PAPER_SYSTEM_CODE','_PAPER_SYSTEM_GLOBALS','_PAPER_SYSTEM_RETURN','_PAPER_SYSTEM_RETURN_CODE','_PAPER_SYSTEM_RETURN_GLOBALS','_PAPER_SYSTEM_SOURCE_MRO','_PAPER_SYSTEM_SOURCE_LOOKUPS'}
for node in parsed.body:
    names={n.id for n in ast.walk(node) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store)} if isinstance(node,(ast.Assign,ast.AnnAssign)) else set()
    if names & obsolete or isinstance(node,ast.Delete): removed.append((node.lineno,node.end_lineno,''))
    if isinstance(node,ast.Expr) and isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id=='_DECLARE_PRIMARY_EFFECT_REPLAY': removed.append((node.lineno,node.end_lineno,''))
paper=rewrite(paper,removed)
# Delete former method-image verifier; owner checks remain at actual use boundaries.
parsed=ast.parse(paper); n=next(n for n in parsed.body if isinstance(n,ast.FunctionDef) and n.name=='_native_system_return_owner')
paper=rewrite(paper,[(n.lineno,n.end_lineno,'def _native_system_return_owner(value: PaperRepository) -> PaperRepository:\n    return value\n')])
paper=paper.replace('import _contextvars\n','').replace('from sys import _getframe\n','').replace('from contextvars import Context, copy_context','from contextvars import copy_context')
paper=paper.replace('from typing import TYPE_CHECKING, Any, Final, cast','from typing import TYPE_CHECKING, Any, Final, Protocol, cast\nfrom threading import Lock')
paper=paper.replace('    from typing import Protocol\n','')
paper=paper.replace('from trader.risk.durable_repository import native_method_matches\n','')
paper=paper.replace('    _DECLARE_NATIVE_PRIMARY_QUERY_COMPLETION,\n','').replace('    _DECLARE_PRIMARY_EFFECT_REPLAY,\n','')
for name in ('_journal_receipt_originals','_journal_repository_definition','_system_receipt_originals'):
    paper=re.sub(r'^\s{4}'+name+r',\n','',paper,flags=re.M)
    paper=re.sub(r'^\s+'+name+r'\([^\n]*\)\n','\n',paper,flags=re.M)
paper=paper.replace('            or not native_method_matches(self.owner.call, self.owner, WriterThread.call)\n','')
paper=re.sub(r'^\s+NativePaperBackend.check_metadata\(backend\)\n','\n',paper,flags=re.M)
paper=re.sub(r'^\s+or receipt.capture.registry.get\(work\) is not receipt.capture\n','\n',paper,flags=re.M)
paper=paper.replace('        self._native_backend: NativePaperBackend | None = None','        self._native_binding_lock = Lock()\n        self._primary_query_deliveries: dict[NativePaperWork, tuple[Any, ...]] = {}\n        self._native_backend: NativePaperBackend | None = None')
paper=re.sub(r'        self._native_flat_reads: weakref.WeakKeyDictionary\[.*?        \] = weakref.WeakKeyDictionary\(\)\n','',paper,count=1,flags=re.S)
paper=paper.replace('self._financial_scopes, latest, self._financial_cut, risk, fingerprint\n','self._financial_scopes, latest, self._financial_cut, risk, fingerprint, weakref.ref(writer)\n')
paper=re.sub(r'                    self._native_flat_reads\[snapshot\] = \(.*?                    \)\n','',paper,count=1,flags=re.S)
paper=paper.replace('    _native_primary_stage_debts = _make_primary_stage_census()\n','')
paper=re.sub(r'_protection_store_operation\("([^"]+)"\)',r'_protection_store_operation("\1")',paper)
paper=paper.replace('_native_query_disposition_writer(work, captured)','native_paper_query_disposition_writer(work, captured)')
paper=re.sub(r'^\s+_economic_receipt_originals\(\)\n','\n',paper,flags=re.M)
# Use direct real query/observed methods instead of compatibility issuer rows.
start=paper.index('        if type(captured) is _NativePaperQueryInput:\n',paper.index('    def _publish_native_journal'))
end=paper.index('        captured = cast("_NativePaperJournalInput", captured)',start)
paper=paper[:start]+'''        if type(captured) is _NativePaperQueryInput:
            return self._publish_native_primary_query(work, captured)
        if type(captured) is _NativePaperObservedInput:
            return self._publish_native_primary_observed(work, captured)
'''+paper[end:]
# Remaining journal/system publication direct routing.
for kind,name in [('SYSTEM','_publish_native_system'),('JOURNAL','_publish_native_journal')]:
    marker=f'        if work._kind is NativePaperWorkKind.{kind}:'
    start=paper.index(marker,paper.index('    def _publish_native_decision'))
    result=paper.index(f'            result = _PAPER_{kind}_PUBLISH(self, work)',start)
    line_end=paper.index('\n',result)
    paper=paper[:start]+marker+'  # noqa: SLF001 -- Route the actual retained work.\n'+f'            result = self.{name}(work)'+paper[line_end:]
# Direct Source state checks before FULL.
start=paper.index('                            _NATIVE_FLAT_PORTS_CANONICAL(initial_ports)')
end=paper.index('                        if admission is not None or entry_admission is not None:',start)
paper=paper[:start]+'''                            operating = work._capture.operating_state
                            if operating is not None:
                                initial_ports.operating_state_unit(operating, work, writer)
                            else:
                                initial_ports.initial_state_unit(work._initial_state, work, writer)
'''+paper[end:]
# Local Source uses direct interface calls, including open/policy check at commit.
paper=paper.replace('methods = {} if ports is None else dict(tuple.__getitem__(ports, 3))','source = cast("_NativeFlatSource", source)')
paper=re.sub(r'methods\["([^"]+)"\]\(source,\s*',r'source.\1(',paper)
paper=re.sub(r'methods\["([^"]+)"\]\(source\)',r'source.\1()',paper)
paper=paper.replace('tuple.__getitem__(ports, 1)(source)','source.require_policy(self.financial.policy)')
paper=paper.replace('source, methods = _native_economic_source_for(self)','source, _methods = _native_economic_source_for(self)')
# Native window resource association replaces all immutable metadata images.
start=paper.index('            _native_event_window_originals()')
end=paper.index('            return window',start)
paper=paper[:start]+'''            window = _NativePaperEventWindow(scope, cursor, batches, before, weakref.ref(self), weakref.ref(operation), weakref.ref(writer))
'''+paper[end:]
# Replace economic source resolver. Compatibility table serves existing adapter direct calls only.
parsed=ast.parse(paper); econ=next(n for n in parsed.body if isinstance(n,ast.FunctionDef) and n.name=='_native_economic_source_for')
compat_names=sorted(adapter_names|{'protection_cover_kind'})
body='''def _native_economic_source_for(paper: object) -> tuple[_NativeFlatSource | None, dict[str, Any]]:
    if not isinstance(paper, PaperRepository) or paper._native_flat_ports is None:
        return None, {}
    if paper.financial is None or paper._native_backend is None:
        raise RepositoryError("PAPER_ECONOMIC_ORIGINAL_FINANCIAL_REPOSITORY_REQUIRED")
    source = cast("_NativeFlatSource", paper.financial.source)
    source.check_economic_store(paper)
    return source, {name: getattr(type(source), name) for name in '''+repr(tuple(compat_names))+'''}
'''
paper=rewrite(paper,[(econ.lineno,econ.end_lineno,body)])
# Receipt records retain actual operation debt, no duplicate anti-forgery witness tuples.
parsed=ast.parse(paper); receipt=next(n for n in parsed.body if isinstance(n,ast.FunctionDef) and n.name=='_economic_receipt_originals')
paper=rewrite(paper,[(receipt.lineno,receipt.end_lineno,'')])
paper=paper.replace('dict[int, tuple[object, _NativeEconomicFull, tuple[object, ...]]]','dict[int, tuple[object, _NativeEconomicFull]]').replace('dict[int, tuple[object, _NativeEconomicCommit, tuple[object, ...], bytes]]','dict[int, tuple[object, _NativeEconomicCommit]]')
start=paper.index('            or any(\n                actual is not original',paper.index('    def verify_economic_commit'))
end=paper.index('        ):\n            raise RepositoryError("PAPER_ECONOMIC_UNISSUED_OR_CHANGED_COMMIT")',start)
paper=paper[:start]+paper[end:]
start=paper.index('                _ECONOMIC_FULLS.setdefault(self, {})[id(economic)] = (')
end=paper.index('            if self._trust is not None:',start)
paper=paper[:start]+'''                _ECONOMIC_FULLS.setdefault(self, {})[id(economic)] = (economic, full)
'''+paper[end:]
start=paper.index('                _ECONOMIC_COMMITS.setdefault(self, {})[id(economic)] = (')
end=paper.index('                source.account_economic_commit(',start)
paper=paper[:start]+'''                _ECONOMIC_COMMITS.setdefault(self, {})[id(economic)] = (economic, receipt)
'''+paper[end:]
save(paper_path,paper)

# Store effect replay keeps its real state machine with an explicit active event.
risk_path='src/trader/store/repos/paper_risk.py'
risk=(root/risk_path).read_text(encoding='utf-8'); t=ast.parse(risk)
edits=[]
for n in t.body:
    if isinstance(n,ast.FunctionDef) and n.name in {'_make_primary_query_completion_access','_make_primary_effect_replay_frame'}: edits.append((n.lineno,n.end_lineno,''))
    if isinstance(n,(ast.Assign,ast.Delete)) and any(isinstance(x,ast.Name) and (x.id.startswith('_DECLARE_') or x.id in {'_native_primary_query_full_data','_require_primary_effect_replay_frame','_make_primary_query_completion_access','_make_primary_effect_replay_frame'}) for x in ast.walk(n)): edits.append((n.lineno,n.end_lineno,''))
risk=rewrite(risk,edits)
risk=risk.replace('        self._consuming_sequence: int | None = None','        self._consuming_sequence: int | None = None\n        self._consuming_event: OutboxEvent | None = None\n        self._query_full: tuple[WriterConnection, _PrimaryQueryFullData] | None = None')
risk=re.sub(r'^\s+_require_primary_effect_replay_frame\(self, writer\)\n','\n',risk,flags=re.M)
risk=risk.replace('        frame = _require_primary_effect_replay_frame(self, writer)\n','')
risk=risk.replace('event = frame.f_locals.get("event")','event = self._consuming_event')
risk=risk.replace('self._enter_effect_event(writer, event.sequence)','self._enter_effect_event(writer, event)')
risk=risk.replace('def _enter_effect_event(self, writer: WriterConnection, sequence: int)','def _enter_effect_event(self, writer: WriterConnection, event: OutboxEvent)')
marker='    def _enter_effect_event(self, writer: WriterConnection, event: OutboxEvent) -> None:\n'
risk=risk.replace(marker,marker+'        sequence = event.sequence\n')
risk=risk.replace('        self._consuming_sequence = sequence','        self._consuming_sequence = sequence\n        self._consuming_event = event')
risk=risk.replace('            self._consuming_sequence = None','            self._consuming_sequence = None\n            self._consuming_event = None')
# Direct H5 function (name imported from its real definition).
t=ast.parse(risk); n=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='_native_setting_h5')
old=node_source(risk,n); begin=old.index('    # The defining completion'); end=old.index('    if original(',begin)
old=old[:begin]+old[end:].replace('if original(', 'if check_native_paper_setting(')
risk=rewrite(risk,[(n.lineno,n.end_lineno,old)])
risk=risk.replace('    _NATIVE_PAPER_SETTING_CHECK_COMPLETION,\n','').replace('    _require_native_paper_setting_check,\n','    check_native_paper_setting,\n')
# Data is explicitly installed only inside this method and retired in finally.
t=ast.parse(risk); cls=next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name=='PaperRiskRepository')
access=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_query_completion_data')
risk=rewrite(risk,[(access.lineno,access.end_lineno,'''    def _query_completion_data(self, writer: WriterConnection) -> _PrimaryQueryFullData | None:
        current = self._query_full
        if current is None or current[0] is not writer or not writer.transaction_active:
            return None
        self._home(writer)
        return current[1]
''')])
risk=risk.replace('self, writer: WriterConnection, delivery: object, *, read_check: Callable[[], None]','self, writer: WriterConnection, data: _PrimaryQueryFullData, *, read_check: Callable[[], None]')
risk=risk.replace('            data = self._query_completion_data(writer, delivery)\n','')
risk=risk.replace('self._query_completion_data(writer, delivery)','self._query_completion_data(writer)')
# Scope real full DATA across completion overlays, including failures.
t=ast.parse(risk); cls=next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name=='PaperRiskRepository'); fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_complete_primary_effects_with_query_pending')
old=node_source(risk,fn); start=old.index('        self._home(writer)')
body=old[start:]
new=old[:start]+'''        if self._query_full is not None:
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_ONE_ORIGINAL_FULL_REQUIRED")
        self._query_full = (writer, data)
        try:
'''+textwrap.indent(body,'    ')+'''        finally:
            self._query_full = None
'''
risk=rewrite(risk,[(fn.lineno,fn.end_lineno,new)])
save(risk_path,risk)
print('paper lines',len(paper.splitlines()),'paper_risk lines',len(risk.splitlines()))
