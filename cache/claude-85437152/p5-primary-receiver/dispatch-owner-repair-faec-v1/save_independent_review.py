"""Read-only source review proof. No product/test import or execution."""
from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
N=Path(__file__).parent
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
HEAD='faec6a0acd6ee5d44d6886da6493c353b6243a1e'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
dump=lambda x:ast.dump(x,include_attributes=False)
expected=json.loads((N/'FORMATTED_PREPARATION.json').read_bytes())
assert sha((N/'candidate-formatted.patch').read_bytes())=='72e027f145d1c8142883d9d9b7eef9727bced8a7d103703c33efcd018e608018'
paths=list(expected['paths'])
old={}; new={}; old_ast={}; new_ast={}; rows=[]
def defs(tree):
    found={}
    def walk(node,prefix=''):
        for child in getattr(node,'body',[]):
            if isinstance(child,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                key=prefix+child.name; found[key]=child
                walk(child,key+'.')
    walk(tree)
    return found
for p in paths:
    original=subprocess.run(['git','show',HEAD+':'+p],cwd=R,capture_output=True,check=True).stdout
    candidate=(N/'candidate'/p).read_bytes()
    assert sha(original)==expected['paths'][p]['before']
    assert sha(candidate)==expected['paths'][p]['after']
    assert (N/'original'/p).read_bytes()==original and (W/p).read_bytes()==original
    old[p],new[p]=original,candidate
    old_ast[p],new_ast[p]=ast.parse(original.decode('utf-8')),ast.parse(candidate.decode('utf-8'))
    a,b=defs(old_ast[p]),defs(new_ast[p])
    assert a.keys()==b.keys()
    changes=[name for name in a if dump(a[name])!=dump(b[name])]
    rows.append({'path':p,'original_sha256':sha(original),'candidate_sha256':sha(candidate),'existing_definition_AST_changes':changes,'unchanged_definitions':len(a)-len(changes),'physical_original_byte_exact':True})

dp='src/trader/execution/dispatch.py'
dd0,dd1=defs(old_ast[dp]),defs(new_ast[dp])
assert dump(dd0['_write'])==dump(dd1['_write'])
assert isinstance(dd1['_write'],ast.AsyncFunctionDef)
lines0=old[dp].decode('utf-8').splitlines(True); lines1=new[dp].decode('utf-8').splitlines(True)
write0=dd0['_write']; write1=dd1['_write']
assert lines0[write0.lineno-1:write0.end_lineno]==lines1[write1.lineno-1:write1.end_lineno]
assert write1.end_lineno<dd1['_complete_dispatch_binding_originals'].lineno
factory=copy.deepcopy(dd1['_complete_dispatch_binding_originals'])
class RestoreName(ast.NodeTransformer):
    def visit_Name(self,node):
        if node.id=='_DispatchFunctionRoles': node.id='_DispatchPureRoles'
        return node
factory=RestoreName().visit(factory)
role=next(x for x in factory.body if isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=='roles')
roles=role.value.args[0].generators[0].iter
assert isinstance(roles,ast.Tuple) and len(roles.elts)==3
assert ast.unparse(roles.elts[2])=="('_write', _write)"
roles.elts.pop()
assert dump(factory)==dump(dd0['_complete_dispatch_binding_originals'])

sp='src/trader/sys/service/paper_financial_source.py'
sd0,sd1=defs(old_ast[sp]),defs(new_ast[sp])
run_name='NativePaperFinancialSource._run_economic'
assert run_name in sd1
run=copy.deepcopy(sd1[run_name]); changed=[]
class RestoreWrites(ast.NodeTransformer):
    def visit_Call(self,node):
        self.generic_visit(node)
        if isinstance(node.func,ast.Subscript) and ast.unparse(node.func)=="_economic_dispatch_originals()['_write']":
            assert len(node.args)==5 and not node.keywords
            assert ast.unparse(node.args[0])=='operation.binding.venue'
            operation=ast.unparse(node.args[1])
            name={'WriteOperation.ORDER_NEW':'submit_order','WriteOperation.LEVERAGE':'set_leverage'}[operation]
            assert ast.unparse(node.args[2])=="cast('DispatchToken', operation.token)"
            request={'submit_order':"cast('OrderRequest', operation.request)",'set_leverage':"cast('SettingRequest', operation.request)"}[name]
            assert ast.unparse(node.args[3])==request
            assert ast.unparse(node.args[4])=='operation.deadline_ns'
            node.func=ast.Attribute(value=node.args[0],attr=name,ctx=ast.Load())
            node.keywords=[ast.keyword(arg='deadline_ns',value=node.args[4])]
            node.args=node.args[2:4]
            changed.append(name)
        return node
run=RestoreWrites().visit(run)
assert changed==['submit_order','set_leverage'] and dump(run)==dump(sd0[run_name])
lookup=copy.deepcopy(sd1['_economic_dispatch_originals'])
dicts=[x for x in ast.walk(lookup) if isinstance(x,ast.Dict) and any(isinstance(k,ast.Constant) and k.value=='_write' for k in x.keys)]
assert len(dicts)==1
table=dicts[0]; index=next(i for i,k in enumerate(table.keys) if isinstance(k,ast.Constant) and k.value=='_write')
assert ast.unparse(table.values[index])=='_dispatch_write'
table.keys.pop(index); table.values.pop(index)
assert dump(lookup)==dump(sd0['_economic_dispatch_originals'])

pp='src/trader/sys/service/paper_protection_source.py'
pd0,pd1=defs(old_ast[pp]),defs(new_ast[pp])
before,after=pd0['dispatch_economic'],pd1['dispatch_economic']
assert isinstance(after,ast.AsyncFunctionDef)
assert dump(ast.Module(body=before.body[:-4],type_ignores=[]))==dump(ast.Module(body=after.body[:-4],type_ignores=[]))
assert dump(before.body[-3])==dump(after.body[-3])
selected=after.body[-4]
assert isinstance(selected,ast.Assign) and ast.unparse(selected.targets[0])=='selected'
mapping={ast.literal_eval(k):ast.unparse(v) for k,v in zip(selected.value.value.keys,selected.value.value.values,strict=True)}
assert mapping=={'SUBMIT_ALGO':'WriteOperation.ALGO_NEW','SUBMIT_ORDER':'WriteOperation.ORDER_NEW','CANCEL_ALGO':'WriteOperation.ALGO_CANCEL','CANCEL_ORDER':'WriteOperation.ORDER_CANCEL'}
call=after.body[-1].value.value
assert isinstance(after.body[-1].value,ast.Await) and not call.keywords
assert [ast.unparse(x) for x in call.args]==['venue','selected','operation.token','operation.request','operation.deadline_ns']

tp='tests/unit/service/test_native_paper_economic_operation.py'
td0,td1=defs(old_ast[tp]),defs(new_ast[tp])
test_name='test_defining_dispatch_metadata_refuses_replacement_before_consumer_import'
test=td1[test_name]
assert ast.literal_eval(test.decorator_list[0].args[1])==['getter','roles','holder','write_function','write_code']
script_node=next(x for x in test.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='script' for t in x.targets))
script=ast.parse(ast.literal_eval(script_node.value))
consumer=next(x for x in script.body if isinstance(x,ast.ImportFrom) and x.module=='trader.sys.service')
poison=next(x for x in script.body if isinstance(x,ast.If))
assert poison.lineno<consumer.lineno
assert all(x in ast.literal_eval(script_node.value) for x in ['defining._write = donated','original_write.__code__ = donated.__code__','assert called == []','original_write.__code__ = original_write_code','assert restored["_write"] is defining._write'])
for tree in new_ast.values():
    for x in ast.walk(tree):
        if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='parametrize' and x.args and isinstance(x.args[0],ast.Constant):
            assert 'request' not in str(x.args[0].value).split(',')

plan=R/'.cache/p5-design/PLAN.md'
assert sha(plan.read_bytes())=='d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'
proof={'status':'STATIC_SOURCE_REVIEW_PROOF_ONLY','base':HEAD,'inputs':rows,
       'original_dispatch_write_entire_source_and_AST_exact':True,
       'dispatch_factory_entire_AST_inverse_after_only_third_role_and_type_name':True,
       'economic_worker_entire_AST_inverse_after_only_two_routes':True,
       'economic_lookup_entire_AST_inverse_after_only_third_alias':True,
       'protection_authority_prefix_and_venue_declaration_AST_exact':True,
       'protection_operation_mapping':mapping,
       'no_runtime_or_import_of_test_product':True,'new_cold_cases':['write_function','write_code'],
       'existing_cases':['getter','roles','holder'],'cold_poison_precedes_consumer_import':True}
proof_path=N/'INDEPENDENT_SOURCE_PROOF.json'; assert not proof_path.exists()
proof_path.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
report={'status':'CLOSED0_SOURCE_REVIEW_ONLY','reviewer':'Codex / root/anyio_maintenance','base':HEAD,
        'formatted_preparation_sha256':sha((N/'FORMATTED_PREPARATION.json').read_bytes()),
        'patch_sha256':sha((N/'candidate-formatted.patch').read_bytes()),
        'proof_sha256':sha(proof_path.read_bytes()),'findings':[],
        'accepted_source_findings':[
            {'area':'Ownership','source':'P5 PLAN518/559; dispatch.py231-252; Source2482-2495; protection_source653-662','result':'Both economic writes and all four protection verbs reach unchanged defining execution.dispatch._write; no scanner grant, new token, extra TX2, new task or deadline/budget is introduced.'},
            {'area':'Before-consumer provenance','source':'dispatch.py357-424; paper_financial_source.py5114-5149','result':'Defining module captures original function object/Code/globals including _write at its own completion before consumers import. Closed holder/checker and defining namespace are validated before returning functions, then consumer aliases must match all three exact originals. Function/Code poison is rejected before invocation.'},
            {'area':'Async lifetime','source':'paper_financial_source.py2465-2541; dispatch.py231-252','result':'Direct await of original async _write stays in the retained economic task. Worker ownership, revoked/caller/root/venue/lock checks and original FIFO barrier/retirement remain AST-exact; one original VenueWrites call receives the same token, request and deadline.'},
            {'area':'Protection authority','source':'paper_protection_source.py507-530,607-663; paper_financial_source.py246-265','result':'Issued stage, exact token/request/deadline and reducing envelope checks remain. Original venue declaration verifies bound method identity before dynamic dispatch. Mapping ALGO_NEW/ORDER_NEW/ALGO_CANCEL/ORDER_CANCEL matches original four verbs without an intervening scheduling await before the direct call.'},
            {'area':'Role arity','source':'dispatch factory/closed checker; economic lookup; scoped faec Git references','result':'Only the defining function roles tuple grows2to3. Each role remains4fields, closure/checker return shape unchanged, consumer constructs dictionary and validates exact3. Old private type alias has no external reference in the inspected src/tests namespace.'},
            {'area':'Controls','source':'test_native_paper_economic_operation.py298-359','result':'Two real cold process substitutions change defining function or its Code before consumer import; they require the exact defining rejection and no donated invocation, restore original objects/code, and verify all three lookups. Original3 cases retained. Same subprocess lifetime bound unchanged.'}
        ],
        'runtime_status':'UNRUN_BY_REVIEWER; author strict static4 PASS receipt read only, not repeated. Source review does not qualify H3, genuine economic/protection effects, source integration or phase closure.',
        'remaining':['Apply only after Root current source/ownership check','Current affected H3 and genuine async economic/protection scope under original Linux gates','Preserve original H3 failures and source-coherent integration/acceptance debt'],
        'operations':'Read candidate/original cache and exact faec public Git source; physical4 originals verified held. No source/index/docs mutation, test imports/runs, Docker/SSH/RouterOS/network changes, sync or protected bootstrap access.'}
review=N/'INDEPENDENT_SOURCE_REVIEW.json'; assert not review.exists()
review.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':report['status'],'review_sha256':sha(review.read_bytes()),'proof_sha256':sha(proof_path.read_bytes()),'input_rows':rows},indent=2))
