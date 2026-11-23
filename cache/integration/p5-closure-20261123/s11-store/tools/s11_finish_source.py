import ast
from pathlib import Path
import re
import textwrap

root=Path(__file__).resolve().parents[1]
def src(text,node): return ''.join(text.splitlines(keepends=True)[node.lineno-1:node.end_lineno])
def edit(text,ops):
    lines=text.splitlines(keepends=True)
    for start,end,new in sorted(ops,reverse=True): lines[start-1:end]=[new.rstrip()+'\n' if new else '']
    result=''.join(lines); ast.parse(result); return result
def save(name,text):
    ast.parse(text); (root/name).write_text(text,encoding='utf-8',newline='\n')

name='src/trader/store/repos/paper.py'; text=(root/name).read_text(encoding='utf-8')
ops=[]
for node in ast.walk(ast.parse(text)):
    if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='issuer' for t in node.targets): ops.append((node.lineno,node.end_lineno,''))
    if isinstance(node,ast.Expr) and isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Attribute) and isinstance(node.value.func.value,ast.Name) and node.value.func.value.id=='issuer': ops.append((node.lineno,node.end_lineno,''))
    if isinstance(node,ast.For) and '_capture_source' in {n.id for n in ast.walk(node.target) if isinstance(n,ast.Name)}: ops.append((node.lineno,node.end_lineno,''))
    if isinstance(node,ast.For) and isinstance(node.iter,ast.Call) and 'initial_ports, 4' in ast.unparse(node.iter): ops.append((node.lineno,node.end_lineno,''))
text=edit(text,ops).replace('_capture_source(self, journal, writer, post_cut)','_native_journal_source(self, journal, writer, post_cut)')
text=text.replace('_PAPER_SYSTEM_RETURN(_native_system_return_owner(self), work, result)','self._verify_native_system_return(work, result)')
text=text.replace('        _native_system_return_owner(self)\n','')
text=re.sub(r'^\s+or receipt._seal is not _CONFIGURATION_COMMIT_SEAL[^\n]*\n','\n',text,flags=re.M)
text=text.replace('    _CONFIGURATION_COMMIT_SEAL,\n','')
text=text.replace('object.__getattribute__(calculated, "after")','calculated.after').replace('object.__getattribute__(calculated, "step")','calculated.step')
text=text.replace('dict(tuple.__getitem__(initial_ports, 3))["operating_state_unit"](\n                        financial.source, operating, work, writer\n                    )','initial_ports.operating_state_unit(operating, work, writer)')
text=text.replace('dict(tuple.__getitem__(initial_ports, 3))["initial_state_unit"](\n                        financial.source,','initial_ports.initial_state_unit(')
# Retain the actual source-to-store check. No code image or arbitrary module scan.
text=text.replace('source = None if self.financial is None else self.financial.source\n        source = cast("_NativeFlatSource", source)','source = cast("_NativeFlatSource", None if self.financial is None else self.financial.source)')
text=re.sub(r'\n{4,}','\n\n\n',text)
# Real data method availability, not generated origin records.
pfs=ast.parse((root/'src/trader/sys/service/paper_financial_source.py').read_text(encoding='utf-8'))
kind=next(n for n in pfs.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperFinancialSource')
extra_names={'protection_checkpoint_delivery','protection_delivery_lent'}
decl=[]
for n in kind.body:
    if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in extra_names:
        fn=ast.parse(ast.unparse(n)).body[0]; fn.decorator_list=[]
        for arg in [*fn.args.posonlyargs,*fn.args.args,*fn.args.kwonlyargs]:
            if arg.arg!='self': arg.annotation=ast.Name(id='Any')
        fn.returns=ast.Name(id='Any'); fn.body=[ast.Expr(value=ast.Constant(value=Ellipsis))]
        decl.append(textwrap.indent(ast.unparse(fn),'    '))
at=text.index('\n\ndef _DECLARE_NATIVE_FLAT_SOURCE')
text=text[:at]+'\n'+'\n'.join(decl)+text[at:]
save(name,text)

name='src/trader/store/repos/paper_protection.py'; text=(root/name).read_text(encoding='utf-8')
text=re.sub(r'from trader.risk.native_paper import \(\n    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION as _ACCESS_TOKEN,\n\)\n','',text)
text=re.sub(r'from trader.risk.native_paper import \(\n    _require_native_paper_system_execution as _access_require,\n\)\n','',text)
text=text.replace('from typing import TYPE_CHECKING, Any, Literal','from typing import TYPE_CHECKING, Any, Literal, cast')
text=text.replace('    from trader.store.repos.paper import PaperRepository','    from trader.store.repos.paper import PaperRepository, _NativeFlatSource')
t=ast.parse(text); ops=[]
for n in t.body:
    if isinstance(n,ast.FunctionDef) and n.name=='protection_cover_kind':
        ops.append((n.lineno,n.end_lineno,'''def protection_cover_kind(paper: PaperRepository) -> type[object]:
    source = _checkpoint_source(paper)
    kind = source.protection_cover_kind()
    if type(kind) is not type:
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COVER_TYPE_REQUIRED")
    return kind
'''))
    if isinstance(n,ast.FunctionDef) and n.name=='_checkpoint_source':
        ops.append((n.lineno,n.end_lineno,'''def _checkpoint_source(paper: PaperRepository) -> _NativeFlatSource:
    if paper._native_flat_ports is None or paper.financial is None:
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_SOURCE_REQUIRED")
    return cast("_NativeFlatSource", paper.financial.source)
'''))
text=edit(text,ops)
text=text.replace('source, operations = _checkpoint_source(paper)','source = _checkpoint_source(paper)')
text=re.sub(r'operations\["([^"]+)"\]\(source,\s*',r'source.\1(',text)
start=text.index('    from trader.store.repos.paper import _NATIVE_FLAT_PORTS_CANONICAL',text.index('def publish_checkpoint'))
end=text.index('    budget = read_check(paper, writer, deadline)',start)
text=text[:start]+'''    source = _checkpoint_source(paper)
    payload = source.require_protection_checkpoint(captured, writer)
    deadline = source.protection_checkpoint_read_deadline(captured, writer)
'''+text[end:]
text=text.replace('check(source, captured, writer)','source.require_protection_checkpoint(captured, writer)')
save(name,text)

name='src/trader/store/repos/paper_risk.py';text=(root/name).read_text(encoding='utf-8')
text=text.replace('check_native_paper_setting','check_setting_change')
text=text.replace('import sys\n','').replace('from sys import _getframe\n','').replace('from types import BuiltinFunctionType, CodeType, FrameType, FunctionType, ModuleType\n','')
text=text.replace('''        The opaque delivery is checked by the defining read-only Store operation.
        It joins original Work/Writer/Source/Saved/actual Q and remains restrictive
        through rollback/COMMIT. No check_complete is legal after the Q STEP.
''','''        The caller supplies the validated same-FULL Q and its actual Saved predecessor.
        The overlay exists only for this transaction and is cleared through every exit.
        No check_complete is legal after the Q STEP.
''')
text=text.replace('        self._consuming_sequence = None\n','        self._consuming_sequence = None\n        self._consuming_event = None\n')
# Previous replacement also matched nested finally indentation suffix; normalize those two lines.
text=text.replace('            self._consuming_sequence = None\n        self._consuming_event = None\n            self._consuming_event = None','            self._consuming_sequence = None\n            self._consuming_event = None')
text=re.sub(r'\n{4,}','\n\n\n',text)
save(name,text)

name='src/trader/sys/service/paper_recovery.py';text=(root/name).read_text(encoding='utf-8')
text=text.replace('from dataclasses import dataclass','from dataclasses import dataclass, fields')
text=text.replace('from types import FunctionType\n','')
text=re.sub(r'from trader.admin.ctl.virtual_account import _LOCAL_FUNCTIONS as _SEGMENT_LOCAL_FUNCTIONS\n','',text)
text=re.sub(r'from trader.admin.ctl.virtual_account import _NATIVE_GLOBALS as _SEGMENT_NATIVE_GLOBALS\n','',text)
text=re.sub(r'from trader.recon.recovery import \(.*?\)\n','from trader.recon.recovery import BookFacts, restore_book\n',text,count=1,flags=re.S)
text=text.replace('    _economic_backend_originals,\n','').replace('    _native_paper_issuer,\n','').replace('from trader.risk.paper_config import PaperConfigurationUnavailable\n','')
text=text.replace('from trader_domain.contract_family import ContractVenue','from trader_domain.contract_family import ContractVenue\nfrom trader_domain.venues import margin_model_of, require_binance_segment')
text=text.replace('_RECOVERY_CHECK_ROLE_SIZE = 5\n','')
t=ast.parse(text); node=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='_original_recovery_math')
text=edit(text,[(node.lineno,node.end_lineno,'')])
text=text.replace('    facts_kind, _restore = _original_recovery_math()','    facts_kind = BookFacts')
text=text.replace('    _facts_kind, restore = _original_recovery_math()','    restore = restore_book')
# A direct segment API still rejects unsupported venues; VEN-1 remains at the joined census.
text=text.replace('    require_binance_segment, _ = _NATIVE_OPERATING_RECOVERY_COMPLETION.segment_operations()\n','')
t=ast.parse(text); node=next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperRecoveryOperations')
new='''@dataclass(frozen=True, slots=True, eq=False)
class NativePaperRecoveryOperations:
    """Plain recovery DATA operations consumed by the retained Source."""
    observation: type[NativePaperRecoveryObservation]
    cut: type[NativePaperRecoveryCut]
    prepare: Callable[[NativePaperRecoveryCut], PreparedStateEvents]
    check: Callable[[object], None]
    fields: tuple[str, ...]
    observation_fields: tuple[str, ...]

    def segment_operations(self) -> tuple[Callable[[ContractVenue], ContractVenue], Callable[[ContractVenue], MarginModel]]:
        return require_binance_segment, margin_model_of


def _check_recovery_cut(value: object) -> None:
    if not isinstance(value, NativePaperRecoveryCut):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_ISSUED_CUT_REQUIRED")


_NATIVE_OPERATING_RECOVERY_COMPLETION = NativePaperRecoveryOperations(
    NativePaperRecoveryObservation, NativePaperRecoveryCut, prepare_operating_recovery,
    _check_recovery_cut, tuple(field.name for field in fields(NativePaperRecoveryCut)),
    tuple(field.name for field in fields(NativePaperRecoveryObservation)),
)
'''
start=min(node.lineno,*[d.lineno for d in node.decorator_list]); text=edit(text,[(start,len(text.splitlines()),new)])
save(name,text)

name='src/trader/store/repos/configuration.py';text=(root/name).read_text(encoding='utf-8')
text=text.replace('from types import MethodType\n','').replace('_ORIGINAL_CALL: Final = WriterThread.call\n','')
t=ast.parse(text); cls=next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name=='NativeConfigurationRepository');fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='capture')
text=edit(text,[(fn.lineno,fn.end_lineno,'''    def capture(self) -> ConfigurationCapture | None:
        return self.owner.call(self._capture)
''')])
save(name,text)

name='src/trader/store/repos/risk_publication.py';text=(root/name).read_text(encoding='utf-8')
text=text.replace('    native_method_matches,\n','')
text=text.replace('''        if type(self) is not RiskPublicationRepository or set(vars(self)) != {
            "owner",
            "_machine",
            "_original_machine",
        }:''','''        if type(self) is not RiskPublicationRepository:''')
text=text.replace('''        operation = self.owner.call
        if not native_method_matches(operation, self.owner, WriterThread.call):
            raise AuditWriteError("DB_FINANCIAL_NATIVE_WRITER_OPERATION_CHANGED")
        operation(require_full)''','''        self.owner.call(require_full)''')
start=text.index('        originals = (',text.index('    def native_binding'))
end=text.index('        return _issue_native_financial_store(*methods)',start)
text=text[:start]+text[end:]
save(name,text)

name='src/trader/store/repos/order_machine.py';text=(root/name).read_text(encoding='utf-8')
text=text.replace('from trader.risk.durable_repository import DurableRiskRepository, native_method_matches','from trader.risk.durable_repository import DurableRiskRepository')
text=text.replace('''        if type(repository) is not DurableRiskRepository or not native_method_matches(
            repository.clock_source, repository, DurableRiskRepository.clock_source
        ):''','''        if type(repository) is not DurableRiskRepository:''')
text=re.sub(r'^\s+from trader.risk.durable_repository import native_method_matches[^\n]*\n','\n',text,flags=re.M)
text=text.replace('''            or not native_method_matches(
                journal.mark_sent_pending, journal, DbJournal.mark_sent_pending
            )
''','')
save(name,text)
print('S11 source transformation complete')
