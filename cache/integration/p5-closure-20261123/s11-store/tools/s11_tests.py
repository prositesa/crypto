import ast
from pathlib import Path
import re

root=Path(__file__).resolve().parents[1]
def remove_nodes(text,names):
    lines=text.splitlines(keepends=True)
    ops=[]
    for n in ast.walk(ast.parse(text)):
        node_names={n.name} if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) else {v.id for v in n.targets if isinstance(v,ast.Name)} if isinstance(n,ast.Assign) else set()
        if node_names & names:
            start=min([n.lineno,*[d.lineno for d in getattr(n,'decorator_list',[])]])
            ops.append((start,n.end_lineno))
    for start,end in sorted(ops,reverse=True): lines[start-1:end]=[]
    result=''.join(lines); ast.parse(result); return result
def save(name,text):
    ast.parse(text);(root/name).write_text(text,encoding='utf-8',newline='\n')

for name in ('tests/unit/store/test_native_paper_flat_root.py','tests/unit/service/test_native_paper_initial_port_custody.py'):
    (root/name).unlink(missing_ok=True) # Entire file tests only canceled minted-port authentication.
name='tests/unit/service/test_native_paper_nonflat_recovery.py';text=(root/name).read_text(encoding='utf-8')
text=remove_nodes(text,{'test_foreign_census_is_rejected_before_any_donated_field'});save(name,text)
name='tests/unit/service/test_native_paper_operating_recovery.py';text=(root/name).read_text(encoding='utf-8')
retired={
'_COLD_RECOVERY_ORIGIN','_COLD_OPERATING_CAPTURE','_COLD_OPERATING_RUNTIME','_COLD_OPERATING_EXECUTION_ORIGIN',
'test_native_recovery_math_defining_completion_before_first_consumer',
'test_operating_capture_defining_origin_before_source_consumer',
'test_actual_source_refuses_unissued_recovery_before_donated_fields',
'test_operating_runtime_defining_completion_before_callbacks',
'test_actual_operating_runtime_requires_original_constructor_before_callback',
'test_operating_execution_origin_before_first_preparation_import',
}
text=remove_nodes(text,retired);save(name,text)

name='tests/unit/store/test_paper_primary_effect_index.py';text=(root/name).read_text(encoding='utf-8')
start=text.index('        # A real Writer/journal alone cannot donate an original _consume frame.')
end=text.index('        # Reset is an original operation,',start)
text=text[:start]+'''        # Entering a replay without an event does not expose cached predecessor debt.
        with journal.replay_primary_effects(writer, paper._after):
            assert journal._effect_index_state == "REPLAYING"
            assert journal._consuming_event is None
            with pytest.raises(RepositoryConflictError, match="PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED"):
                journal._replaying_effects_pending(writer)
        assert journal._effect_index_state == "COMPLETE"
        assert journal._consuming_sequence is None
'''+text[end:]
save(name,text)

name='tests/unit/store/test_paper_primary_effect_completion_v2_full.py';text=(root/name).read_text(encoding='utf-8')
text=remove_nodes(text,{'guard','guard_code','_retained','_length_alias_refuses','_invoke_guard_boundary'})
text=text.replace('    guarded: set[str] = field(default_factory=set)\n','')
text=text.replace('    delivery: object | None = None','    delivery: NativePaperWork | None = None')
text=text.replace('        delivery, check = frame.f_locals["delivery"], frame.f_locals["read_check"]','''        data, check = frame.f_locals["data"], frame.f_locals["read_check"]
        producer = _frame(PaperRepository._complete_primary_effects_with_query.__code__)
        assert producer is not None
        delivery = producer.f_locals["delivery"]
        assert type(delivery) is NativePaperWork''')
text=text.replace('            data = journal._query_completion_data(writer, delivery)\n            assert data is not None','''            assert journal._query_completion_data(writer) is None
            assert journal._query_full is None
            # The normal method's finally retired its overlay before returning, while the
            # actual Writer transaction and one-use producer delivery remain active.''')
start=text.index('            pending = journal.primary_effects_pending(writer, data.current)')
end=text.index('            assert journal._effect_index == indexed',start)
text=text[:start]+text[end:]
start=text.index('            for foreign in (object(), copy.copy(delivery)):')
end=text.index('        with pytest.raises(',start)
# The first nested raises belongs to old foreign loop; find end via known length helper.
end=text.index('        with pytest.raises(\n            RepositoryConflictError,\n            match=r"^PAPER_PRIMARY_QUERY_UNISSUED_OR_USED_COMPLETION_DELIVERY$",',start)
text=text[:start]+text[end:]
text=text.replace('defining_paper._PRIMARY_QUERY_COMPLETE(self.case.paper, writer, delivery)','self.case.paper._complete_primary_effects_with_query(writer, delivery)')
start=text.index('    reader = defining_paper._native_query_completion_inputs',text.index('def _observe_full'))
end=text.index('    before = tuple(sys.monitoring.get_tool',start)
text=text[:start]+'''    def started(actual: CodeType, offset: int) -> None:
        assert actual is budget
        observation.budget(actual, offset)

'''+text[end:]
text=re.sub(r'        for boundary in boundaries:\n            sys.monitoring.set_local_events\(tool, boundary.__code__, sys.monitoring.events.PY_START\)\n','',text)
text=re.sub(r'        for boundary in boundaries:\n            sys.monitoring.set_local_events\(tool, boundary.__code__, 0\)\n','',text)
text=text.replace('            assert seen.guarded == {"issue", "validate"}\n','''            assert not case.paper._primary_query_deliveries
            assert case.paper._risk is not None
            assert case.paper._risk._query_full is None
''')
start=text.index('        with pytest.raises(\n            RepositoryConflictError, match=r"^PAPER_PRIMARY_QUERY_UNISSUED_COMPLETION_DELIVERY$"')
end=text.index('        return result',start)
text=text[:start]+'''        assert not case.paper._primary_query_deliveries
        with pytest.raises(
            RepositoryConflictError, match=r"^PAPER_PRIMARY_QUERY_UNISSUED_OR_USED_COMPLETION_DELIVERY$"
        ):
            case.paper._complete_primary_effects_with_query(writer, seen.delivery)
'''+text[end:]
text=text.replace('from trader.store.repos import paper as defining_paper\n','from trader.store.repos.paper import PaperRepository\n')
save(name,text)
print('Retired donor-only flat/initial port files, recovery six tests/four cold programs, nonflat donor case; preserved real query FULL/rollback/budget/retirement checks')
