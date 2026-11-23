import ast
from pathlib import Path
import re

root=Path(__file__).resolve().parents[1]
name='src/trader/store/repos/paper.py';text=(root/name).read_text(encoding='utf-8')
start=text.index('class _NativeFlatSource(Protocol):')
end=text.index('\ndef _DECLARE_NATIVE_FLAT_SOURCE',start)
protocol='''class _NativeFlatSource(Protocol):
    """Store-to-Source lifecycle interface, without importing the service layer."""
    def require_policy(self, policy: PaperFinancialPolicy) -> None: ...
    def check_economic_store(self, paper: PaperRepository) -> None: ...
    def check_economic_operation(self, paper: PaperRepository, venue: _NativeEconomicVenue, operation: object, writer: WriterConnection) -> None: ...
    def check_economic_retirement(self, paper: PaperRepository, operation: object) -> None: ...
    def primary_delivery_owner(self, paper: PaperRepository, venue: object, *, caller: bool) -> tuple[object, VenueScope]: ...
    def check_primary_delivery(self, paper: PaperRepository, venue: object, operation: object, writer: WriterConnection) -> None: ...
    def primary_observation_saved(self, reception: object) -> PaperSaved: ...
    def retired_installed(self, paper: PaperRepository, saved: PaperSaved) -> None: ...
    def economic_commit_operation(self, paper: PaperRepository, original: PaperTransition, proposed: PaperTransition) -> object: ...
    async def prepare_commit(self, paper: PaperRepository, original: PaperTransition, proposed: PaperTransition) -> None: ...
    def finish_commit(self, proposed: PaperTransition) -> None: ...
    def before_full(self, paper: PaperRepository, proposed: PaperTransition, writer: WriterConnection) -> None: ...
    def economic_predecessor(self, paper: PaperRepository, operation: object, writer: WriterConnection) -> tuple[object, str, NativePaperBackend, NativePaperMachineSnapshot]: ...
    def account_economic_commit(self, paper: PaperRepository, operation: object, receipt: object, writer: WriterConnection) -> None: ...
    async def after_full(self, proposed: PaperTransition) -> None: ...
    def initial_state_unit(self, cut: object, work: NativePaperWork, writer: WriterConnection) -> PreparedStateEvents: ...
    def operating_state_unit(self, cut: object, work: NativePaperWork, writer: WriterConnection) -> PreparedStateEvents: ...
    def protection_cover_kind(self) -> type[object]: ...
    def require_protection_checkpoint(self, captured: object, writer: WriterConnection) -> JsonObject: ...
    def protection_checkpoint_read_deadline(self, captured: object, writer: WriterConnection) -> int: ...
    def protection_checkpoint_delivery(self, captured: object, writer: WriterConnection) -> ProtectionCheckpointDeliveryData | None: ...
    def protection_delivery_lent(self, captured: object) -> bool: ...


@dataclass(slots=True)
class _PrimaryQueryDelivery:
    writer: WriterConnection
    journal: PaperRiskRepository
    paper: PaperRepository
    work: NativePaperWork
    captured: _NativePaperQueryInput
    disposition: _QueryDisposition
    data: _PrimaryQueryFullData
    used: bool = False

'''
text=text[:start]+protocol+text[end:]
text=text.replace('from trader.risk.memory_store import PreparedDecision, Stale','from trader.risk.memory_store import PreparedDecision, PreparedStateEvents, Stale')
text=text.replace('from trader.store.repos import paper_delta','from trader.store.repos import paper_delta, paper_protection')
text=text.replace('    from trader.store.repos.paper_protection import NativePaperProtectionCensus','    from trader.store.repos.paper_protection import NativePaperProtectionCensus, ProtectionCheckpointDeliveryData')
text=text.replace('dict[NativePaperWork, tuple[Any, ...]]','dict[NativePaperWork, _PrimaryQueryDelivery]')
text=text.replace('def _validate_primary_query_delivery(self, record: tuple[Any, ...])','def _validate_primary_query_delivery(self, record: _PrimaryQueryDelivery)')
text=text.replace('        writer, journal, paper, work, captured, disposition, data, _used = record','''        writer, journal, paper = record.writer, record.journal, record.paper
        work, captured, disposition, data = record.work, record.captured, record.disposition, record.data''')
text=text.replace('record = (writer, journal, self, work, captured, disposition, data, False)','record = _PrimaryQueryDelivery(writer, journal, self, work, captured, disposition, data)')
text=text.replace('record[0] is not writer or record[1] is not self._risk or record[-1]','record.writer is not writer or record.journal is not self._risk or record.used')
text=text.replace('record[4].deadline_ns','record.captured.deadline_ns')
text=text.replace('self._primary_query_deliveries[delivery] = (*record[:-1], True)','record.used = True')
text=text.replace('return record[1]._complete_primary_effects_with_query_pending(writer, data, read_check=check)','return record.journal._complete_primary_effects_with_query_pending(writer, data, read_check=check)')
start=text.index('        # The existing completed issuer authenticates the fixed defining wrapper,')
end=text.index('        result = owner.call(',start)
tail=text.index('\n',end)
text=text[:start]+'''        work.check(caller=False)
        result = owner.call(_native_system_context(publish))'''+text[tail:]
text=re.sub(r'_protection_store_operation\("([^"]+)"\)',r'paper_protection.\1',text)
t=ast.parse(text);lines=text.splitlines(keepends=True)
for n in reversed(t.body):
    if isinstance(n,ast.FunctionDef) and n.name in {'_protection_store_operation','_native_system_return_owner'}:
        lines[n.lineno-1:n.end_lineno]=[]
text=''.join(lines)
text=text.replace('            window = _NativePaperEventWindow(scope, cursor, batches, before, weakref.ref(self), weakref.ref(operation), weakref.ref(writer))\n            return window','            return _NativePaperEventWindow(scope, cursor, batches, before, weakref.ref(self), weakref.ref(operation), weakref.ref(writer))')
text=text.replace('        self: PaperRepository,  # noqa: PLW0211 -- Installed original PaperRepository method.','        self,')
text='# ruff: noqa: SLF001 -- Same-package Writer, native Work and physical-result custody.\n'+text
ast.parse(text);(root/name).write_text(text,encoding='utf-8',newline='\n')
name='src/trader/store/repos/paper_risk.py';text=(root/name).read_text(encoding='utf-8')
text=text.replace('    def _complete_primary_effects_with_query_pending(\n','    def _complete_primary_effects_with_query_pending(  # noqa: PLR0912, PLR0915 -- Same FULL completion with unconditional overlay retirement.\n')
ast.parse(text);(root/name).write_text(text,encoding='utf-8',newline='\n')
