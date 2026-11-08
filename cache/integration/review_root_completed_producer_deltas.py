from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
def read(W,ref,path):return subprocess.check_output(['git','show',ref+':'+path],cwd=W).decode('utf-8')
def dump(node):return ast.dump(node,include_attributes=False)
def fn(tree,name):return next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
def save(Q,name,record):
 out=Q/name;assert len(str(out))<260;out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({'status':record['status'],'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'path':str(out)}))
W=R/'.claude/worktrees/p5-native-paper-issuer';base='4f0ca61d82f106d0822eb8954bebb6edd8843590';head='7e86740c39ddd8065b9260d324601db10511cbfb'
p='src/trader_domain/paper_config.py';old=ast.parse(read(W,base,p));inv=ast.parse(read(W,head,p));f=fn(inv,'native_paper_risk_selection_record')
assigns=[n for n in f.body if isinstance(n,ast.Assign) and ast.unparse(n.value)=='{key: str(value) if type(value) is Decimal else value for key, value in values.items()}'];assert len(assigns)==1;f.body.remove(assigns[0])
matches=[]
for node in ast.walk(f):
 for field,value in ast.iter_fields(node):
  if isinstance(value,list):
   for i,n in enumerate(value):
    if isinstance(n,ast.If) and ast.unparse(n.test)=='type(origin.default_value) is Decimal':matches.append((value,i,n))
assert len(matches)==1;items,i,n=matches[0];assert ast.unparse(n.body[0])=="record['default_value'] = str(origin.default_value)";items.pop(i)
assert dump(inv)==dump(old)
changed=subprocess.check_output(['git','diff','--name-only',base,head,'--','src'],cwd=W).decode().splitlines();assert changed==[p]
t='tests/unit/service/test_paper_configuration.py';oldt=ast.parse(read(W,base,t));invt=ast.parse(read(W,head,t));new=fn(invt,'test_native_risk_codec_preserves_decimal_representation_not_only_value');invt.body.remove(new)
for imp in invt.body:
 if isinstance(imp,ast.ImportFrom) and imp.module=='trader_domain.paper_config':
  imp.names=[name for name in imp.names if name.name not in ('native_paper_risk_selection_from_record','native_paper_risk_selection_record')]
assert dump(invt)==dump(oldt)
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/remaining-issuer-config-scope-v1/risk-selection-representation-remedy'
save(Q,'ROOT_REPR_BATCH_REVIEW.json',{'status':'CLOSED0_BOUNDED_DECIMAL_FIDELITY_DELTA','reviewer':'Root01a187fc nonauthorUIDfix','source':head,'result_carrier':'e842a679c763b89cf68fecb81634f8c5253a7c37','findings':[],'independent_whole_product_module_inverse_exact':True,'all_original_test_module_ast_exact':True,'all_other_product_files_exact':True,'conclusion':'Original exactfiniteDecimal validation/copy precedes nativepersistence. str of the exactvalidatedfiniteDecimal preserves its tuple representation while outeroriginalplain_object retains stringlexemes. Bothselectedvalues andpaireddefaultorigin persist without numeric/representation drift. Existingdecoder/comparator/legacycodecs/math/authority andclosedfieldsets unchanged; pairednegative keepsdefaultjoinvalid andproves economic equality isinsufficient fornativeidentity.','native':'Originalfailedpositive now1PASS; failednewnegative fixtureRED retained then22PASS clean=17newdistinct+5justifiedCFGcallee replays. Prior81unaffectedcontrols explicitlyqualified;104distinct across receipts, notfresh104/fullgate.','remaining':'Production500performancedeadline/profiledebt/defaultGENESIS/factory/StageA/nativeARM/fullgates/integratedmainmerge/deploy/phase5+6 OPEN. Priorissuer/source/configowner/fourfixture reviews reused withtheiractualbounds.'})
W=R/'.claude/worktrees/p5-native-reconciliation-runtime';base='f1b3ed8141a5bbadcf73e04fb27450127dad56da';head='b31a4cd2c6050544d2e6b5c681a8206f3afa4522'
assert not subprocess.check_output(['git','diff',base,head,'--','src'],cwd=W)
t='tests/unit/execution/test_ownership_supplier.py';old=ast.parse(read(W,base,t));inv=ast.parse(read(W,head,t));f=fn(inv,'test_actual_query_order_history_refuses_audited_donated_successors');write=next(n for n in ast.walk(f) if isinstance(n,ast.FunctionDef) and n.name=='write')
removed=0
for node in ast.walk(write):
 for field,value in ast.iter_fields(node):
  if isinstance(value,list):
   drop=[]
   for i,n in enumerate(value):
    if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='expected' for x in n.targets):drop.append(i)
    if isinstance(n,ast.If) and ast.unparse(n.test) in ("damage != 'missing-note'","damage in {'foreign-actor', 'foreign-component'}"):drop.append(i)
   for i in sorted(set(drop),reverse=True):value.pop(i);removed+=1
assert removed==3
for node in ast.walk(write):
 if isinstance(node,ast.With):
  for item in node.items:
   if isinstance(item.optional_vars,ast.Name) and item.optional_vars.id=='caught':item.optional_vars=None
assert dump(inv)==dump(old)
t='tests/unit/service/test_native_recon_adoption.py';old=ast.parse(read(W,base,t));inv=ast.parse(read(W,head,t));name='test_native_query_fill_reception_is_separate_from_order_time_and_association_is_once';f=fn(inv,name);oldf=fn(old,name)
for imp in inv.body:
 if isinstance(imp,ast.ImportFrom) and imp.module=='threading':imp.names=[a for a in imp.names if a.name!='get_ident']
allnodes=[n for n in ast.walk(f) if isinstance(n,ast.FunctionDef)];pending=next(n for n in allnodes if n.name=='associations_pending');assoc=next(n for n in allnodes if n.name=='associations');abort=next(n for n in allnodes if n.name=='abort_after_actual_append')
oldassoc=next(n for n in ast.walk(oldf) if isinstance(n,ast.FunctionDef) and n.name=='associations');oldabort=next(n for n in ast.walk(oldf) if isinstance(n,ast.FunctionDef) and n.name=='abort_after_actual_append')
assert ast.unparse(pending.body[0])=="return tuple(AuditLog(writer, runtime.clock).rows_with_prefix('execution.native.trade.'))"
assert ast.unparse(abort.body[0])=='assert get_ident() == actual_writer._owner'
assert ast.unparse(abort.body[1])=='writer = actual_writer._writer' and ast.unparse(abort.body[2])=='assert writer is not None'
assert isinstance(abort.body[3],ast.If) and ast.unparse(abort.body[3].test)=='associations_pending(writer)'
assert [dump(x) for x in abort.body[3].body]==[dump(x) for x in oldabort.body[0].body]
for node in ast.walk(f):
 for field,value in ast.iter_fields(node):
  if isinstance(value,list) and pending in value:value.remove(pending)
for node in ast.walk(assoc):
 if isinstance(node,ast.Call) and ast.unparse(node.func)=='actual_writer.call':node.args=copy.deepcopy(next(n for n in ast.walk(oldassoc) if isinstance(n,ast.Call) and ast.unparse(n.func)=='actual_writer.call').args)
abort.body=copy.deepcopy(oldabort.body)
for node in ast.walk(f):
 for field,value in ast.iter_fields(node):
  if isinstance(value,list) and abort in value:
   i=value.index(abort);assert ast.unparse(value[i-1])=='assert associations() == ()';value.pop(i-1)
assert dump(inv)==dump(old)
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/query-first-reception-v1'
save(Q,'ROOT_SUP_REVIEW_CLOSED.json',{'status':'CLOSED0_SUPPLIER_AND_GUARD_CAUSALITY_BATCH','reviewer':'Root01a187fc nonauthorReconfix','source':head,'findings':[],'prior_source_review':'ROOT_SUP_REVIEW.json wholeproductmodule/originaltestmodule inverse andclosedactualproducerprotocol reused','independent_two_whole_test_module_inverses_exact':True,'product_files_exact_f1':True,'disposition':'OPEN1 closed:17exactearlyerror assertions plusactual originalnestedcontext codeobject andfixedactualauditsequence check for2collidinglabels. Oneintentional missingnote case remainsgeneric. Actualproducerhealthy4/physical5/ABI1 priorf1passes preserved; actualchanged18+originalFalse/True positives now20PASSclean. ActualWriterabortfixture readsSAME originalconnection onlyonactualwriterthread; offwriterboundedcall andoriginalrollback/identity/restart/financialassertions preserved.','native':'Original20PASS147.58s clean; whole104/115/default/ARM/phase notclaimed. Separate earliestactualSource testthenRED at authenticearlier-receptionselection guard, notthissupplierfinding.','remaining':'Earliestonehelper remedy/newhostile2 underauthorlease; original8causalnegative setupdebt/defaultfactory/STREAM/startup/ARM/fullgates/merge/deploy/phaseOPEN.'})
