from pathlib import Path
from datetime import datetime, timezone
import ast
import base64
import copy
import difflib
import hashlib
import json
import sys

J=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/retained-startup-join-v1')
A=J/'author-v1';F=J.parent/'proposal/freeze-v1';O=A/sys.argv[1];O.mkdir()
def sha(raw):return hashlib.sha256(raw).hexdigest()
def dump(tree):return ast.dump(tree,include_attributes=False)
def function_index(raw):
    tree=ast.parse(raw.decode('utf-8'));lines=raw.splitlines(keepends=True);found={}
    def walk(nodes,prefix=''):
        for node in nodes:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                key=prefix+node.name
                if not isinstance(node,ast.ClassDef):
                    start=min([node.lineno]+[d.lineno for d in node.decorator_list])
                    found[key]={'raw_sha256':sha(b''.join(lines[start-1:node.end_lineno])),'AST_sha256':sha(dump(node).encode()),'lines':[start,node.end_lineno]}
                walk(node.body,key+'.')
            elif hasattr(node,'body'):
                walk(node.body,prefix)
                if hasattr(node,'orelse'):walk(node.orelse,prefix)
                if hasattr(node,'finalbody'):walk(node.finalbody,prefix)
                for handler in getattr(node,'handlers',[]):walk(handler.body,prefix)
    walk(tree.body)
    return tree,found
def put(name,data):
    path=O/name;path.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8');return {'path':str(path),'sha256':sha(path.read_bytes())}
lease=json.loads((A/'LEASE.json').read_text(encoding='utf-8'))
rows={};patch={};changes={}
for name,expected in lease['exact_cache_paths_before_sha256'].items():
    before=(A/'base'/name).read_bytes();after=(A/'target'/name).read_bytes();assert sha(before)==expected
    btree,bfunc=function_index(before);atree,afunc=function_index(after)
    chunks=[];rebuilt=[];cursor=0
    for tag,a,b,c,d in difflib.SequenceMatcher(None,before.splitlines(keepends=True),after.splitlines(keepends=True),autojunk=False).get_opcodes():
        if tag=='equal':continue
        blines=before.splitlines(keepends=True);alines=after.splitlines(keepends=True)
        bstart=sum(map(len,blines[:a]));bend=sum(map(len,blines[:b]));astart=sum(map(len,alines[:c]));aend=sum(map(len,alines[:d]))
        chunks.append({'before_offset':bstart,'after_offset':astart,'before_b64':base64.b64encode(before[bstart:bend]).decode(),'after_b64':base64.b64encode(after[astart:aend]).decode()})
    forward=before
    inverse=after
    for chunk in reversed(chunks):
        old=base64.b64decode(chunk['before_b64']);new=base64.b64decode(chunk['after_b64']);at=chunk['before_offset'];assert forward[at:at+len(old)]==old;forward=forward[:at]+new+forward[at+len(old):]
        at=chunk['after_offset'];assert inverse[at:at+len(new)]==new;inverse=inverse[:at]+old+inverse[at+len(new):]
    assert forward==after and inverse==before
    assert dump(ast.parse(inverse.decode('utf-8')))==dump(btree)
    changed=[key for key in bfunc if key in afunc and bfunc[key]!=afunc[key] and (bfunc[key]['raw_sha256']!=afunc[key]['raw_sha256'] or bfunc[key]['AST_sha256']!=afunc[key]['AST_sha256'])]
    removed=sorted(bfunc.keys()-afunc.keys());new=sorted(afunc.keys()-bfunc.keys())
    assert not removed,(name,removed)
    rows[name]={'before_sha256':sha(before),'after_sha256':sha(after),'byte_inverse_exact':True,'whole_module_AST_inverse_exact':True,'hunks':len(chunks),'changed_original_functions':changed,'new_functions':new,'before_functions':len(bfunc),'after_functions':len(afunc),'actual_functions':afunc}
    patch[name]=chunks;changes[name]={'before':bfunc,'after':afunc}
    out=O/(name.replace('/','_')+'.patch');out.write_text(''.join(difflib.unified_diff(before.decode('utf-8').splitlines(keepends=True),after.decode('utf-8').splitlines(keepends=True),fromfile='before/'+name,tofile='after/'+name)),encoding='utf-8')
runtime='src/trader/store/runtime.py';bootstrap='src/trader/sys/service/execution_bootstrap.py';tests='tests/unit/service/test_production_execution_inputs.py'
print('Runtime changed original:', rows[runtime]['changed_original_functions'])
assert set(rows[runtime]['changed_original_functions'])=={'ExecutionStoreRuntime.__init__','ExecutionStoreRuntime.close','ExecutionStoreRuntime.market_schema_fact'}
print('Bootstrap changed original:', rows[bootstrap]['changed_original_functions'])
assert set(rows[bootstrap]['changed_original_functions'])=={'ProductionExecutionBootstrap.prepare','ProductionExecutionBootstrap.prepare.original_preflight'}
assert rows[tests]['changed_original_functions']==[]
old_tests=[n for n in changes[tests]['before'] if n.startswith('test_') and '.' not in n]
new_tests=[n for n in rows[tests]['new_functions'] if n.startswith('test_') and '.' not in n]
assert len(old_tests)==4 and len(new_tests)==5
# All R16 original helper function bodies are byte-held, not merely AST equal.
r16=[n for n in changes[runtime]['before'] if n.startswith('_make_paper_service_provider_completions')]
assert r16 and all(changes[runtime]['before'][n]['raw_sha256']==changes[runtime]['after'][n]['raw_sha256'] for n in r16)
actual=(A/'target'/bootstrap).read_text(encoding='utf-8')
tree=ast.parse(actual)
def original(root):
    return next(n for n in ast.walk(root) if isinstance(n,ast.FunctionDef) and n.name=='original_preflight')
def called(stmt,method):
    return any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr==method for n in ast.walk(stmt))
def qualify(root):
    node=original(root);body=node.body
    core=next(i for i,n in enumerate(body) if called(n,'open_writer'))
    grade=next(i for i,n in enumerate(body) if called(n,'grade'))
    market=next(i for i,n in enumerate(body) if called(n,'open_market_schema'))
    state=next(i for i,n in enumerate(body) if called(n,'state'))
    returned=next(i for i,n in enumerate(body) if isinstance(n,ast.Return))
    assert core<grade<market<state<returned
    gate=body[market];assert isinstance(gate,ast.If)
    expected=ast.parse('grade.grade.value != "BLOCKER" and not self.closed_now()',mode='eval').body
    assert dump(gate.test)==dump(expected)
    call=next(n for n in ast.walk(gate) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='open_market_schema')
    assert dump(call.func.value)==dump(ast.parse('self._store',mode='eval').body)
    assert len(call.args)==1 and isinstance(call.args[0],ast.Call) and isinstance(call.args[0].func,ast.Name) and call.args[0].func.id=='market_database_settings'
    assert len(call.keywords)==1 and call.keywords[0].arg=='wait_for_dead_holder' and isinstance(call.keywords[0].value,ast.Constant) and call.keywords[0].value.value is True
    returned_node=body[returned];assert isinstance(returned_node.value,ast.Call)
    assert dump(returned_node.value)==dump(ast.parse('NativePreflight(schema, grade, state)',mode='eval').body)
    return {'core':core,'grade':grade,'guarded_market':market,'vault_state':state,'NativePreflight':returned}
positive=qualify(tree);assert qualify(ast.parse(ast.unparse(tree)))==positive
mutants=[]
for mode in ('market_before_core','market_after_vault','missing_revocation_gate','missing_grade_gate','recovery_wait_false','foreign_runtime'):
    mutant=copy.deepcopy(tree);body=original(mutant).body;m=next(i for i,n in enumerate(body) if called(n,'open_market_schema'));gate=body[m];assert isinstance(gate,ast.If)
    if mode=='market_before_core':body.insert(1,body.pop(m))
    elif mode=='market_after_vault':body.insert(m+1,body.pop(m))
    elif mode=='missing_revocation_gate':gate.test=ast.parse('grade.grade.value != "BLOCKER"',mode='eval').body
    elif mode=='missing_grade_gate':gate.test=ast.parse('not self.closed_now()',mode='eval').body
    else:
        call=next(n for n in ast.walk(gate) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='open_market_schema')
        if mode=='recovery_wait_false':call.keywords[0].value=ast.Constant(False)
        else:call.func.value=ast.Name('foreign_runtime',ast.Load())
    ast.fix_missing_locations(mutant)
    try:qualify(ast.parse(ast.unparse(mutant)))
    except (AssertionError,StopIteration):mutants.append({'name':mode,'result':'REFUSED'})
    else:raise AssertionError(('accepted causal mutant',mode))
literal=[]
for name in (bootstrap,tests):
    parsed=ast.parse((A/'target'/name).read_text(encoding='utf-8'))
    for n in ast.walk(parsed):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
            try:value=ast.literal_eval(n.args[0])
            except (ValueError,TypeError):continue
            names=value.split(',') if isinstance(value,str) else value
            assert 'request' not in [p.strip() for p in names]
            literal.append({'path':name,'line':n.lineno,'names':names})
proof={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS_SOURCE_ONLY_INVERSE_OLD_BODY_AND_FINITE_CAUSAL_GRAPH','source3':rows,'r16_helper_bodies_byteheld':len(r16),'old4tests_byte_AST_held':old_tests,'new5tests_ALL_UNRUN':new_tests,'actual_selectors_new':[tests+'::'+n for n in new_tests],'causal_AST':{'healthy_original':'PASS','normalized_positive':'PASS','order':positive,'mutants':mutants,'scope':'Only literal original_preflight source/data/control graph. Not execution or generic authority check.'},'literal_parametrize':literal,'runtime':'UNRUN; actual native job/scheduling/import/source joins require independent review and Root window'}
patch_receipt=put('WHOLE_BYTE_INVERSES.json',patch);proof['byte_inverse_payload']=patch_receipt
receipt=put('SOURCE_PROOF.json',proof);print(json.dumps({'proof':receipt,'pins':{n:r['after_sha256'] for n,r in rows.items()},'old_tests':len(old_tests),'new_tests':len(new_tests),'causal_mutants':len(mutants)},indent=2))
