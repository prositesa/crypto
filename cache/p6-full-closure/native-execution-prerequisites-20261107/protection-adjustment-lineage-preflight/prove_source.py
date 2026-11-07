from pathlib import Path
import ast
import copy
import hashlib
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p5-native-protection-adjustment-lineage'
Q=Path(__file__).resolve().parent
def dump(node): return ast.dump(node,include_attributes=False)
old_text=(Q/'BASE_protection.py').read_text(encoding='utf-8')
new_text=(WORK/'src/trader/execution/protection.py').read_text(encoding='utf-8')
old,new=ast.parse(old_text),ast.parse(new_text)
old_desk=next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name=='ProtectionDesk')
new_desk=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='ProtectionDesk')
om={n.name:n for n in old_desk.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
nm={n.name:n for n in new_desk.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
assert set(nm)-set(om)=={'_checkpoint_adjustment'}
assert all(dump(v)==dump(nm[k]) for k,v in om.items() if k!='_move_stop')
for old_node in old.body:
    if isinstance(old_node,(ast.FunctionDef,ast.ClassDef)) and old_node.name!='ProtectionDesk':
        matching=next(n for n in new.body if type(n) is type(old_node) and n.name==old_node.name)
        assert dump(old_node)==dump(matching),old_node.name
inverse=copy.deepcopy(nm['_move_stop'])
attempt=next(n for n in inverse.body if isinstance(n,ast.Try))
assert len(attempt.body)==2
evidence,move=attempt.body
assert isinstance(evidence,ast.Assign) and evidence.targets[0].id=='evidence'
assert isinstance(move,ast.Assign) and move.value.func.id=='trade_step'
assert move.value.args[1].id=='evidence'
move.value.args[1]=evidence.value
attempt.body=[move]
hooks=[n for n in inverse.body if isinstance(n,ast.Expr) and isinstance(n.value,ast.Await) and isinstance(n.value.value,ast.Call) and isinstance(n.value.value.func,ast.Attribute) and n.value.value.func.attr=='_checkpoint_adjustment']
assert len(hooks)==1
hook=hooks[0]; index=inverse.body.index(hook)
assert isinstance(inverse.body[index-1],ast.Assign) and inverse.body[index-1].targets[0].id=='window'
assert [a.id for a in hook.value.value.args]==['before','evidence','moved']
assert [(k.arg,k.value.id) for k in hook.value.value.keywords]==[('deadline_ns','window')]
assert isinstance(inverse.body[index+1],ast.Assign) and isinstance(inverse.body[index+1].targets[0],ast.Attribute) and inverse.body[index+1].targets[0].attr=='trade'
inverse.body.remove(hook)
assert dump(inverse)==dump(om['_move_stop'])
ot=(Q/'BASE_test_protection.py').read_text(encoding='utf-8')
nt=(WORK/'tests/unit/execution/test_protection.py').read_text(encoding='utf-8')
ots={n.name:n for n in ast.parse(ot).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
nts={n.name:n for n in ast.parse(nt).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
assert all(dump(n)==dump(nts[k]) and ast.get_source_segment(ot,n)==ast.get_source_segment(nt,nts[k]) for k,n in ots.items())
for node in ast.walk(ast.parse(nt)):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args and isinstance(node.args[0],ast.Constant) and isinstance(node.args[0].value,str):
        assert 'request' not in [s.strip() for s in node.args[0].value.split(',')]
rows=json.loads((WORK/'tests/hardening/h5/rows/protect.json').read_text(encoding='utf-8'))
anchors=[]
for row in rows:
    if row.get('module')=='trader.execution.protection' and row.get('anchor'):
        before,after=old_text.count(row['anchor']),new_text.count(row['anchor'])
        assert before==after,(row['id'],before,after)
        anchors.append({'row':row['id'],'before':before,'after':after})
selectors=[
 'tests/unit/execution/test_protection.py::test_adjustment_data_port_retains_the_actual_command_before_cover_or_venue_change',
 'tests/unit/execution/test_protection.py::test_adjustment_checkpoint_unknown_never_changes_cover_or_sends_and_keeps_debt',
 'tests/unit/execution/test_protection.py::test_adjustment_checkpoint_wait_does_not_renew_the_original_replacement_window',
 'tests/unit/execution/test_protection.py::test_looser_stop_is_refused_under_refuse_and_nothing_is_sent',
 'tests/unit/execution/test_protection.py::test_looser_stop_without_approval_is_refused_even_when_risk_decides',
 'tests/unit/execution/test_protection.py::test_crossed_stop_move_is_refused',
 'tests/unit/execution/test_protection.py::test_replace_campaign_tighter_stops_are_placed_verified_then_the_old_canceled',
 'tests/unit/execution/test_protection.py::test_tighter_stop_with_coexistence_has_no_gap_and_cancels_the_old_after_verify',
 'tests/unit/execution/test_protection.py::test_checkpoint_data_port_observes_actual_cover_before_any_system_write',
 'tests/unit/execution/test_protection.py::test_failed_checkpoint_keeps_original_error_and_refuses_before_system_write',
 'tests/unit/execution/test_protection_closes.py::test_a_matching_sealed_approval_loosens_the_stop_when_the_risk_chain_decides',
 'tests/unit/execution/test_protection_closes.py::test_refuse_policy_refuses_a_looser_stop_even_with_a_matching_sealed_approval',
]
case_count=0
for selector in selectors:
    path,name=selector.split('::')
    module=ast.parse((WORK/path).read_text(encoding='utf-8'))
    fn=next(n for n in module.body if isinstance(n,ast.FunctionDef) and n.name==name)
    count=1
    for dec in fn.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
            assert len(dec.args)>1 and isinstance(dec.args[1],(ast.List,ast.Tuple))
            count*=len(dec.args[1].elts)
    case_count+=count
assert case_count==15
proof={'status':'SOURCE_PREFLIGHT_PASS_ONLY_NATIVE_UNRUN','all_old_test_functions_source_AST':'EXACT','old_test_functions':len(ots),'all_old_desk_methods_except_move':'EXACT','move_inverse':'EXACT after removing only same-command retention+pre-effect hook; original ValueError boundary restored exactly','no_existing_function_move_split':True,'hook_before_first_cover_mutation':True,'same_original_window_no_renewal':True,'anchors':anchors,'new_tests':sorted(set(nts)-set(ots)),'selectors':selectors,'literal_test_cases':case_count,'reserved_request':False,'source_sha256':hashlib.sha256(new_text.encode('utf-8')).hexdigest(),'test_sha256':hashlib.sha256(nt.encode('utf-8')).hexdigest(),'limits':'E12 protocol/Sim DATA; actual native Store/receipt/replay/full acceptance stays P6. No tests executed by this preflight.'}
(Q/'SOURCE_INVERSE_AND_LITERAL_SCOPE.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
(Q/'SELECTORS.json').write_text(json.dumps({'selectors':selectors,'literal_cases':15},indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in proof.items() if k not in ('anchors','selectors')},indent=2))
