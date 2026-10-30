import ast
import copy
import difflib
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9')
CACHE=Path(__file__).parent
PROD='deploy/router/brain_startup_coordinator.py'
TEST='tests/unit/deploy/test_brain_version_cold_start.py'
def sha(data):
    return hashlib.sha256(data).hexdigest()
def dump(node):
    return ast.dump(node,include_attributes=False)
def functions(tree):
    return {n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
def save(name,value):
    (CACHE/name).write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8',newline='\n')
sources={}
for relative in (PROD,TEST):
    before=(CACHE/'preimages'/relative).read_bytes()
    after=(ROOT/relative).read_bytes()
    assert b'\r' not in after
    old,new=ast.parse(before.decode('utf-8')),ast.parse(after.decode('utf-8'))
    original,current=functions(old),functions(new)
    changed=sorted(n for n in original if dump(original[n])!=dump(current[n]))
    added=sorted(set(current)-set(original))
    sources[relative]={'before_sha256':sha(before),'after_sha256':sha(after),'changed_existing_functions':changed,'added_functions':added,'utf8_lf':True}
    if relative==PROD:
        assert changed==['_publish','coordinate_installed'],changed
        assert added==['_projection_absent','_projection_bytes','_publication_directory','_publication_parent','_withdraw_expected','_withdraw_installed_projection','_withdraw_removed','verify_installed_projection_absence'],added
        publish=copy.deepcopy(current['_publish'])
        parents=[n for n in ast.walk(publish) if isinstance(n,ast.With) and isinstance(n.items[0].context_expr,ast.Call) and isinstance(n.items[0].context_expr.func,ast.Name) and n.items[0].context_expr.func.id=='_publication_parent']
        assert len(parents)==1
        parents[0].items[0].context_expr=ast.Call(func=ast.Name(id='_parent',ctx=ast.Load()),args=[ast.Name(id='PUBLIC_PATH',ctx=ast.Load())],keywords=[])
        assert dump(publish)==dump(original['_publish'])
        class StripRepair(ast.NodeTransformer):
            def visit_Expr(self,node):
                call=node.value
                if isinstance(call,ast.Call):
                    if isinstance(call.func,ast.Name) and call.func.id=='_withdraw_installed_projection':
                        assert dump(call.args[0])==dump(ast.Name(id='retained',ctx=ast.Load()))
                        return None
                    if isinstance(call.func,ast.Attribute) and isinstance(call.func.value,ast.Name) and call.func.value.id=='rows' and call.func.attr=='pop':
                        assert dump(call.args[0])==dump(ast.Name(id='provider',ctx=ast.Load()))
                        assert isinstance(call.args[1],ast.Constant) and call.args[1].value is None
                        return None
                return self.generic_visit(node)
        stripped=StripRepair().visit(copy.deepcopy(current['coordinate_installed']))
        assert dump(stripped)==dump(original['coordinate_installed'])
        for index,node in enumerate(new.body):
            if isinstance(node,ast.FunctionDef) and node.name in changed:
                new.body[index]=copy.deepcopy(original[node.name])
        new.body=[n for n in new.body if not(isinstance(n,ast.FunctionDef) and n.name in added)]
        assert dump(old)==dump(new)
    else:
        assert changed==['_publication_data_profile','coordinated'],changed
        tests=[n for n in original if n.startswith('test_')]
        assert len(tests)==25,len(tests)
        assert all(dump(original[n])==dump(current[n]) for n in tests)
        assert added==['publication','test_all_publication_operations_use_same_nonblocking_directory_lock','test_withdrawal_and_absence_verifier_preserve_unexpected_public_entry','test_withdrawal_fsyncs_absence_is_idempotent_and_next_actual_publish_recovers','test_withdrawal_post_unlink_requires_custody_and_full_new_snapshot_stability','test_withdrawal_preserves_newer_target_replaced_after_expected_read'],added
        coordinated=copy.deepcopy(current['coordinated'])
        coordinated.body=[n for n in coordinated.body if not(isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='_publication_data_profile')]
        assert dump(coordinated)==dump(original['coordinated'])
        profile=copy.deepcopy(current['_publication_data_profile'])
        profile.body=[n for n in profile.body if not((isinstance(n,ast.FunctionDef) and n.name=='directory') or (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute) and n.value.func.attr=='setattr' and len(n.value.args)>1 and isinstance(n.value.args[1],ast.Constant) and n.value.args[1].value=='_directory'))]
        assert dump(profile)==dump(original['_publication_data_profile'])
        for index,node in enumerate(new.body):
            if isinstance(node,ast.FunctionDef) and node.name in changed:
                new.body[index]=copy.deepcopy(original[node.name])
        new.body=[n for n in new.body if not((isinstance(n,ast.FunctionDef) and n.name in added) or (isinstance(n,ast.ImportFrom) and len(n.names)==1 and n.names[0].asname=='_public_projection'))]
        assert dump(old)==dump(new)
    target=CACHE/'frozen-source'/relative
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(after)
    (CACHE/(Path(relative).name+'.patch')).write_text(''.join(difflib.unified_diff(before.decode('utf-8').splitlines(keepends=True),after.decode('utf-8').splitlines(keepends=True),fromfile=relative+'.before',tofile=relative)),encoding='utf-8',newline='\n')

tree=ast.parse((ROOT/TEST).read_text(encoding='utf-8'))
nodes=functions(tree)
new_names=sources[TEST]['added_functions']
selectors=[]
for name in new_names:
    if not name.startswith('test_'):
        continue
    cases=None
    for dec in nodes[name].decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
            assert isinstance(ast.literal_eval(dec.args[0]),str)
            cases=ast.literal_eval(dec.args[1])
    selectors.extend([TEST+'::'+name] if cases is None else [TEST+'::'+name+'['+str(case)+']' for case in cases])
assert len(selectors)==13,len(selectors)
for node in ast.walk(tree):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
        names=ast.literal_eval(node.args[0])
        assert 'request' not in (names.replace(' ','').split(',') if isinstance(names,str) else names)
causal=[TEST+'::test_completed_failed_due_renewal_removes_only_its_retained_provider['+c+']' for c in ('CLI_VERSION_MISMATCH','CLI_VERSION_UNOBSERVED','CLI_EXIT_NONZERO')]
causal.append(TEST+'::test_confirmed_failed_sole_provider_renewal_withdraws_public_core_admission')
old_affected=[TEST+'::test_all_clean_row_failures_leave_no_qualified_projection',TEST+'::test_one_cli_operational_failure_leaves_other_observed_provider_usable']
save('selectors.json',{'source_pins':{p:v['after_sha256'] for p,v in sources.items()},'previous_actual_red':causal,'new_controls':selectors,'genuinely_affected_old':old_affected,'counts':{'failed':4,'new':13,'old_affected':2,'total':19},'literal_ast_checked':True,'reserved_request_clear':True,'no_pytest_import':True})
save('source-proof.json',{'sources':sources,'all_old_25_test_function_ast_exact':True,'all_four_causal_function_decorators_args_payload_assertions_ast_exact':True,'production_only_existing_changes':'_publish parent call replaced by shared protected lock context; coordinate_installed adds exactly rows.pop after valid receipt and withdrawal before NoQualified; all other original module AST exact','test_only_existing_changes':'coordinated actual DATA profile call and profile actual tester-directory guard only; all other original AST exact','no_clock_logic_or_schema_constant_change':True})
print(json.dumps({'sources':sources,'selectors':19}))
