from pathlib import Path
import ast,hashlib,json,difflib
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-e11-config-controls-20261104'
def sha(x):return hashlib.sha256(x).hexdigest()
def tree(path):return ast.parse(path.read_text(encoding='utf-8'))
def funcs(t):return {n.name:ast.dump(n,include_attributes=False) for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
proof={}
for name,old_dir in [('src/trader/config/keys.py','originals'),('src/trader/config/deferred.py','originals'),('src/trader/config/registry.py','readonly-inputs'),('tests/unit/config/test_properties.py','originals')]:
    old=tree(out/old_dir/name);new=tree(out/'files'/name);oldf=funcs(old);newf=funcs(new);assert all(newf[name]==body for name,body in oldf.items()),name
    proof[name]={'all_original_function_class_AST_held':len(oldf)}
old=tree(out/'readonly-inputs/src/trader/config/consistency.py');new=tree(out/'files/src/trader/config/consistency.py');oldf=funcs(old);newf=funcs(new)
assert all(newf[name]==body for name,body in oldf.items() if name!='check_consistency')
old_call=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name=='check_consistency');new_call=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name=='check_consistency')
filtered=[n for n in new_call.body if '_execution_windows(values)' not in ast.unparse(n)]
assert ast.dump(ast.Module(body=old_call.body,type_ignores=[]),include_attributes=False)==ast.dump(ast.Module(body=filtered,type_ignores=[]),include_attributes=False)
proof['src/trader/config/consistency.py']={'original_other_function_AST_held':len(oldf)-1,'existing_check_consistency_only_added_call':'issues += _execution_windows(values)','new_helper':'_execution_windows'}
old=tree(out/'originals/src/trader/config/keys.py');new=tree(out/'files/src/trader/config/keys.py')
def assignments(t):return {n.target.id:n for n in t.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
old_a=assignments(old);new_a=assignments(new)
for name in ['EXEC_REPORT_WAIT_MS','PHASE_5_REPORT_KEYS']:assert ast.dump(old_a[name],include_attributes=False)==ast.dump(new_a[name],include_attributes=False)
proof['report_wait_8000_tuple_AST_exact']=True
removed=json.loads((out/'removed-promoted-rows.json').read_text(encoding='utf-8'))
base=(out/'originals/docs/evidence/step-1b/config-deferred-keys-and-bounds.md').read_text(encoding='utf-8');actual=(out/'files/docs/evidence/step-1b/config-deferred-keys-and-bounds.md').read_text(encoding='utf-8')
for row in removed:assert base.count(row)==1;base=base.replace(row,'')
assert base==actual
proof['evidence_table_exactly_7_promoted_row_deletions']=True
p=out/'files/tests/unit/config/test_e11_control_keys.py';t=tree(p);default_node=next(n for n in t.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='DEFAULTS');defaults=ast.literal_eval(default_node.value)
selectors=[];total=0
for node in t.body:
    if not isinstance(node,ast.FunctionDef) or not node.name.startswith('test_'):continue
    count=1
    for deco in node.decorator_list:
        if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='parametrize':
            names=ast.literal_eval(deco.args[0]);cols=names.split(',') if isinstance(names,str) else names;assert all(x.strip()!='request' for x in cols)
            values=deco.args[1]
            if isinstance(values,ast.Call) and isinstance(values.func,ast.Name) and values.func.id=='tuple' and isinstance(values.args[0],ast.Name) and values.args[0].id=='DEFAULTS':length=len(defaults)
            elif isinstance(values,(ast.Tuple,ast.List)):length=len(values.elts)
            else:raise AssertionError(ast.dump(values))
            count*=length
    total+=count;selectors.append({'selector':'tests/unit/config/test_e11_control_keys.py::'+node.name,'cases':count})
assert total==45,total
proof['literal_selectors_parsed_without_import']=selectors;proof['reserved_request_absent']=True;proof['case_count']=45
proof['source_code_native_imports_executed']=False
proof['field_data_semantics']='N3 strictint0 only; max_revisions0 disables revision allowance per GL2.11; reduce_only_attempts>=0 configured count; existing MAX_SAFE_INT; backoff actual strict positive int tuple and exact original(200,400,800). Native consumer/dispatch policy remains OPEN.'
proof['known_affected_old_fixture']={'path':'tests/unit/config/test_protection_keys.py','selector':'test_desk_keys_are_built_from_the_settings_snapshot','status':'Predicted contradiction protect4000/new settledefault5000; exact DATA adaptation requested from ROOT before any child edit; no native test executed'}
path=out/'PROOF-before-fixture-disposition.json';assert not path.exists();path.write_bytes((json.dumps(proof,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
print(json.dumps({'proof_sha256':sha(path.read_bytes()),'cases':total,'tracked_candidate_material':264,'known_fixture_dependency':'OPEN, not silently downgraded or edited'},indent=2))
