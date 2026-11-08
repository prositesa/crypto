"""Readonly dependency qualification after original-function expectation capture."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
BASE='ecb37b90aced5073879c9e0363824428fd0643e0'
HEAD='d8628f1846e575566f3770a601e36cfd61bbf7f0'
TEST='tests/unit/service/test_native_recon_algo_receiver.py'
TARGET='test_original_native_source_refuses_class_replaced_fill_capture_before_any_authority'
PRODUCT='src/trader/sys/service/recon_runtime.py'
proposal=json.loads((Q/'PROP2.json').read_text(encoding='utf-8'))
aliases=proposal['precise_product_delta']['aliases_to_original_methods']
names=set(aliases)
def sha(data): return hashlib.sha256(data).hexdigest()
def original(path): return subprocess.check_output(['git','-C',str(WT),'show',BASE+':'+path])
def parse(path):
    body=(WT/path).read_text(encoding='utf-8')
    return body,ast.parse(body)
body,tree=parse(TEST)
parents={child:node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
def scope(node):
    while node in parents:
        node=parents[node]
        if isinstance(node,ast.FunctionDef|ast.AsyncFunctionDef): return node.name
    return '<module>'

dynamic=[]
shadow=[]
supplied=[]
for n in ast.walk(tree):
    if isinstance(n,ast.Call):
        fn=ast.unparse(n.func)
        if fn.rsplit('.',1)[-1] in ('setattr','__setattr__','delattr','__delattr__','MethodType','__get__','wraps','update_wrapper') or fn.endswith('patch.object') or fn in ('vars','eval','exec'):
            dynamic.append({'line':n.lineno,'scope':scope(n),'call':ast.get_source_segment(body,n)})
        for arg in [*n.args,*[v.value for v in n.keywords]]:
            if isinstance(arg,ast.Attribute) and arg.attr in names:
                supplied.append({'line':n.lineno,'scope':scope(n),'call':ast.get_source_segment(body,n),'bound_attribute':ast.unparse(arg)})
    if isinstance(n,ast.Assign|ast.AnnAssign|ast.AugAssign|ast.Delete):
        targets=getattr(n,'targets',[getattr(n,'target',None)])
        for target in targets:
            if isinstance(target,ast.Attribute) and target.attr in names:
                shadow.append({'line':n.lineno,'scope':scope(n),'write':ast.get_source_segment(body,n)})
            elif isinstance(target,ast.Subscript) and any(token in ast.unparse(target) for token in ('__dict__','vars(')):
                shadow.append({'line':n.lineno,'scope':scope(n),'write':ast.get_source_segment(body,n)})
assert not shadow
actual_class_mutations=[n for n in dynamic if 'NativeLocalStateSource' in n['call']]
assert len(actual_class_mutations)==1 and actual_class_mutations[0]['scope']==TARGET
other_dynamic=[n for n in dynamic if n not in actual_class_mutations]
# Existing object.__setattr__ mutations belong to closed stage DATA, not Source.
assert all(n['call'].startswith('object.__setattr__(') or n['call'] in ('vars(before.request)','vars(result.snapshot)') for n in other_dynamic)
assert not supplied

support=set()
for n in ast.walk(tree):
    if not isinstance(n,ast.ImportFrom) or not n.module or not n.module.startswith('tests.'):
        continue
    path=Path(*n.module.split('.')).with_suffix('.py')
    if (WT/path).is_file():
        support.add(path.as_posix())
    else:
        for alias in n.names:
            path=Path(*n.module.split('.'))/(alias.name+'.py')
            if (WT/path).is_file(): support.add(path.as_posix())
support_rows=[]
for path in sorted(support):
    source,t=parse(path)
    assert original(path)==(WT/path).read_bytes()
    source_names={'NativeLocalStateSource'}
    for n in ast.walk(t):
        if isinstance(n,ast.ImportFrom):
            source_names.update(a.asname or a.name for a in n.names if a.name=='NativeLocalStateSource')
    hits=[]
    for n in ast.walk(t):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute|ast.Name):
            op=ast.unparse(n.func)
            if op.endswith(('setattr','delattr','patch.object','MethodType','__get__','wraps','update_wrapper')):
                text=ast.get_source_segment(source,n)
                if any(name in text for name in source_names): hits.append({'line':n.lineno,'call':text})
        if isinstance(n,ast.Assign|ast.AnnAssign|ast.AugAssign|ast.Delete):
            targets=getattr(n,'targets',[getattr(n,'target',None)])
            for target in targets:
                if isinstance(target,ast.Attribute) and target.attr in names:
                    hits.append({'line':n.lineno,'write':ast.get_source_segment(source,n)})
    support_rows.append({'path':path,'sha256':sha((WT/path).read_bytes()),'bytes_exact_to_actual_base':True,'source_related_function_mutations':hits})
assert all(not row['source_related_function_mutations'] for row in support_rows)

source,source_tree=parse(PRODUCT)
old_tree=ast.parse(original(PRODUCT).decode('utf-8'))
cls=next(n for n in source_tree.body if isinstance(n,ast.ClassDef) and n.name=='NativeLocalStateSource')
oldcls=next(n for n in old_tree.body if isinstance(n,ast.ClassDef) and n.name=='NativeLocalStateSource')
assert not cls.bases and not cls.keywords
oldmethods={n.name:n for n in oldcls.body if isinstance(n,ast.FunctionDef|ast.AsyncFunctionDef)}
methods={n.name:n for n in cls.body if isinstance(n,ast.FunctionDef|ast.AsyncFunctionDef)}
table={n.targets[0].id:n.value for n in source_tree.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)}
equality=[]
for name,alias in aliases.items():
    value=table[alias]
    assert isinstance(value,ast.Attribute) and isinstance(value.value,ast.Name)
    assert (value.value.id,value.attr)==('NativeLocalStateSource',name)
    assert not methods[name].decorator_list
    assert ast.dump(methods[name],include_attributes=False)==ast.dump(oldmethods[name],include_attributes=False)
    equality.append({'method':name,'alias':alias,'actual_method_ast_exact_to_ecb':True,'static_healthy_descriptor_identity':True})

remaining=[]
for n in tree.body:
    if not isinstance(n,ast.FunctionDef) or not n.name.startswith('test_') or n.name==TARGET:
        continue
    count=1
    for d in n.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize': count*=len(d.args[1].elts)
    remaining.append({'selector':TEST+'::'+n.name,'original_case_count':count})
assert len(remaining)==23 and sum(r['original_case_count'] for r in remaining)==86
packet={
    'grade':'STATIC_INPUT_QUALIFICATION_NOT_ADDITIONAL_NATIVE_OR_WHOLE_GATE',
    'source':HEAD,'actual_historical_base':BASE,
    'other86_exact_test_body_proof_sha256':sha((Q/'PROOF.json').read_bytes()),
    'whole_receiver_module_shadow_writes_to29':shadow,
    'supplied_bound29_operations_as_call_arguments':supplied,
    'only_source_class_mutation':actual_class_mutations,
    'other_dynamic_DATA_writes':other_dynamic,
    'dynamic_DATA_classification':'object.__setattr__ targets declared closed stage DATA, never Source. vars(before.request)/vars(result.snapshot) read declared request/venue-row DATA into closed copies; no Source.__dict__ mutation or function supply. Initial conservative classifier stopped on these legitimate vars reads before classification; no product/native failure inferred.',
    'direct_imported_fixture_modules_conservatively_scanned_whole':support_rows,
    'healthy_original_function_identity':equality,
    'identity_reason':'For ordinary unchanged class instances, each checked bound method __func__ is the same actual class-defined function object assigned directly to its alias at module initialization. No custom metaclass/base/descriptor decorator, fixture class swap outside the already qualified29node, Source instance shadow write or supplied wrapper was found. Original29 method ASTs are unchanged. Native30 includes an actual Source SQL healthy path exercising the complete new shared guard.',
    'concrete_remaining_selectors_affected_by_found_class_wrapping_or_shadowing':[],
    'original86_selector_inventory':remaining,
    'limits':'Do not call115 current whole-gate GREEN. Actualecb aggregate86PASS1FAIL remains historicalRED; currentd862 focused30PASS is bounded. Imported fixture inputs are unchanged and conservative whole-module mutation scan is negative; no claim about arbitrary future dynamic code.',
    'next':'Inspect existing UNRUN Source/QUERY/STREAM/census causal packets for smallest genuine native scope; no new source feature or blind115 replay.',
}
(Q/'QUALIFY.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8',newline='\n')
print('QUALIFY_SHA',sha((Q/'QUALIFY.json').read_bytes()))
print('Other86 Source wrapping/shadowing affected selectors NONE;29healthy original functions statically equal; no extra native claimed')
