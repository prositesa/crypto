import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
q=Path(__file__).parent
head='4fa80de8f80ccdc502ec61fbd19a72d8579bf13b'
base='2260b549f3a3ca72dac3362cb17a315abd2345e7'
paths=['src/trader/sys/service/paper_clock.py','src/trader/admin/ctl/paper_clock_binding.py','src/trader/admin/ctl/market_source.py','src/trader/admin/ctl/market_real_wiring.py','src/trader/sys/service/paper_funding.py','tests/unit/service/test_native_paper_market_clock.py']

def read(commit,path):
 return subprocess.check_output(['git','show',f'{commit}:{path}'],cwd=root)

def nodes(tree,prefix=''):
 result={}
 for node in tree.body:
  if isinstance(node,ast.ClassDef):result.update(nodes(node,prefix+node.name+'.'))
  elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):result[prefix+node.name]=ast.dump(node,include_attributes=False)
 return result

evidence={}
allowed={'NativePaperClockBundle.require_current_metadata','NativePaperClockBundle._drain','NativePaperClockBundle.release_ready','_require_original_clock_class'}
for p in paths:
 before,after=read(base,p),read(head,p)
 (q/('UID_PIN_'+p.replace('/','__'))).write_bytes(after)
 old,new=nodes(ast.parse(before.decode('utf-8'))),nodes(ast.parse(after.decode('utf-8')))
 changed=[n for n in old if old[n]!=new.get(n)]
 assert set(old)<=set(new)
 assert set(changed)<=allowed if p==paths[0] else not changed,(p,changed)
 evidence[p]={'sha256':hashlib.sha256(after).hexdigest(),'changed_original_named_nodes':changed,'all_other_original_named_nodes_exact':True,'new_nodes':sorted(set(new)-set(old))}
 if p==paths[-1]:
  t=ast.parse(after.decode('utf-8'));t.body=[n for n in t.body if not(isinstance(n,ast.FunctionDef) and n.name=='test_donated_empty_loan_map_cannot_issue_a_closed_clock_lifetime')]
  assert ast.dump(t,include_attributes=False)==ast.dump(ast.parse(before.decode('utf-8')),include_attributes=False)

module='trader.admin.ctl.paper_clock_binding'
for p in paths[2:5]:
 old=ast.parse(read(base,p).decode('utf-8'));new=ast.parse(read(head,p).decode('utf-8'))
 originals=[n for n in old.body if isinstance(n,ast.ImportFrom) and n.module==module]
 assert len(originals)==1
 body=[];inserted=False
 for n in new.body:
  if isinstance(n,ast.ImportFrom) and n.module==module:
   if not inserted:body.append(originals[0]);inserted=True
  else:body.append(n)
 new.body=body
 assert ast.dump(new,include_attributes=False)==ast.dump(old,include_attributes=False),p
 evidence[p]['whole_module_inverse_after_only_defining_original_import_aliases']=True

clock_tree=ast.parse(read(head,paths[0]).decode('utf-8'))
clock=next(n for n in clock_tree.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperClockBundle')
drain=next(n for n in clock.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='_drain')
await_node=next(n for n in ast.walk(drain) if isinstance(n,ast.Await))
retire=next(n for n in ast.walk(drain) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='_retire_completed')
guards=[n.lineno for n in ast.walk(drain) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_require_original_clock_class']
assert len(guards)==1 and guards[0]<await_node.lineno<retire.lineno
r={'utc':datetime.now(timezone.utc).isoformat(),'verdict':'OPEN1_SOURCE_DELTA_REVIEW_NO_NATIVE_ACCEPTANCE','reviewer':'UID independent nonauthor SAME Root155 batch','head':head,'base':base,'source_proof_sha256':hashlib.sha256((q/'SOURCE_REMEDY_PROOF.json').read_bytes()).hexdigest(),'files':evidence,'qualified':['Five product deltas read with actual original callees; no author source/test changes by reviewer.','Root successful-drain marker is non-rooting object, original weak key retains no active owner graph after successful truthful drain; active graph identity verified before and after await and false donated-map retirement refused. Current constructor/storage field census remains exact26 and original23 active reference identities retained.','Class original namespace plus actual MRO/bases object identity pinned before synchronous metadata binding; fixed original __dict__ descriptor reads raw completed-instance fields. No foreign type/shape or reflected callback grants native construction.','Defining paper_clock_binding closures capture original3 public function/code/globals at defining module execution before consumer import. Consumer Source/real-wiring/funding changes are import aliases ONLY; whole module inverses exact. Original canonical loaded service/capsule/constructor/registry/current lifetime checks remain. Trusted module/source execution boundary reused, not broad arbitrary Python private-global rewrite protection.','Whole old25 test AST exact after removing new held-original-HTTP loan-map donation control. Its original map restored before actual HTTP release/drain; no fake Task/physical ack or substituted product callable. Native current remedy cases still UNRUN.'],'finding':{'id':'PAPER-CLOCK-DRAIN-POSTAWAIT-GUARD-04','status':'OPEN_ACKNOWLEDGED_BY_ROOT_SOURCE_ONLY','severity':'original-call/physical-retirement custody','file':paths[0],'anchors':{'drain':[drain.lineno,drain.end_lineno],'only_class_check':guards[0],'await_original_gather':await_node.lineno,'first_postawait_dynamic_binding':retire.lineno},'cause':'_drain checks original class namespace/MRO only BEFORE awaiting actual gathered loans. After await it binds self._retire_completed and reads self._loans/_close_failure/_closed before final graph_current. Current graph_current uses captured raw field identities but does NOT recheck current class/MRO; a scoped original-class property replacement across that genuine await can execute getter before rejection. No actual native cause/pass inferred.','required_boundaries':['Recheck defining original class immediately after gather BEFORE any self method/property binding or getter.','Recheck before closed issuance; preserve exact actual active origin registry and actual physical loan/session debt on integrity failure. No marker from mere apparent empty donated map.','Keep original calibration/HTTP close/interrupt/effect algorithms unchanged. Root owns actual source remedy; no Source/test edit by reviewer.'],'isolated_control':'Actual held original HTTP +actual _drain fixed CodeObject PY_RESUME at gather-return installs adverse class _retire_completed property. Donor restores original slot immediately and returns bound original so old behavior fails getter0 while cleanup is truthful. Fixed path original guard raise LINE restores class before original raise (condition already true), same actual drain Task only, preventing unrelated _invoke finally/_observe contamination. Assert exact original class refusal/getter0/unchanged original _ISSUED tuple. Then actual original reaper/HTTP cleanup only. Author must pin actual local monitoring API/codes; no fake owner or invented cleanup.','limits':'If other actual cleanup callbacks can be affected by the same injection, isolate before/after guard via fixed-code observation; do not grade unrelated donor execution as drain cause.'},'original_open3':'Existing issuance/MRO/preimport remedies source-inspected as above; new asynchronous drain boundary remains OPEN so no overallSOURCE_CLOSED0 until narrow remedy reviewed. Actual baseline6RED retained, new26+affected16 UNRUN.','no_mutation':'No tracked/HF/AGENTS/product/test/native/resources/inboxACK; ignored same-Q source pins/review only. Initial guessed Q path miss preserved as preparation, exact canonical Q found by bounded file inventory.'}
(q/'INDEPENDENT_UID_4FA_SOURCE_DELTA_REVIEW_OPEN1.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
print(hashlib.sha256((q/'INDEPENDENT_UID_4FA_SOURCE_DELTA_REVIEW_OPEN1.json').read_bytes()).hexdigest())
