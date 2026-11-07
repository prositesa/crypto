from pathlib import Path
import hashlib
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1'
result=json.loads((R/'.cache/async847-k3-27/RESULT.json').read_text(encoding='utf-8'))
assert result['qualified'] is True and result['actual_report']['outcomes']=={'passed':27}
assert result['after']==result['monitor_errors']==result['own_remaining_containers']==[]
assert result['raw_log_sha256']=='eabf3fa6c986a61df726fe1fbff04708016d66ad464d1787ceba5fa8ab33554c'
peer=Q/'INDEPENDENT_ROOT_ENGINE_K3_CONTROL_CLOSURE_847.json'
assert hashlib.sha256(peer.read_bytes()).hexdigest()=='f56412da9b944e0f0fa1ab560ab5baa256e874b11d81096324e4d54d9ffb30b1'
review={'status':'CLOSED0_BOUNDED_ASYNC_SOURCE_BATCH','executed_source':'8476f08b4cd730b1ad08fa0c5a35ba1c0e48ba75','root_review_scope':'E11-authored dispatch.py and new whole test_async_dispatch_uncertainty.py; Root read actual complete diff and original dispatch handoff/CAS semantics','root_dispatch_findings':[],'relations':['Optional uncertainty metadata can only deny after actual claimedTrue and original time checks; no caller receipt/permission flag.','Strict None/bool/negative/float/string/above-bound refuses; exact integer boundary preserves one actual journal claim/write.','New refusal retains durable SENT, correct rule and CLOCK_SKEW; never O2/POST/retry/renewal.','Original dispatcher canonical clone, claim/no-claim, monotonic and legacy optionalNone behavior preserved.','Tests use original real DbJournal and controlled async barrier/ObservedWrites, not financial/native authority.'],'independent_root_engine_review':{'path':str(peer),'sha256':hashlib.sha256(peer.read_bytes()).hexdigest(),'reviewer':'E11 nonauthor for Root Engine/test delta; own dispatch excluded'},'coherent_actual_report':result,'historical':'Original91d 35PASS1fixtureFAIL plus isolated1cbb1PASS retained separately; no fresh36','full_native_receiver_factory_ARM_full_gates_MAIN_phase_accepted':False}
out=Q/'ROOT_ASYNC_INTEGRATED_DELIVERY_REVIEW.json';assert not out.exists();out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
status=('DELIVERED bounded async execution supplier on executed8476f08b4: actual15new+12affected strict27PASS/raw eabf3fa6/full2479/ZIP886f4e39/source/index/allphysical/caller/imageguards/CID0. Root nonauthor dispatcher review CLOSED0; E11 same integrated Root Engine/K3 review f56412da CLOSED0, actual archive/source proof reused. Original35PASS1fixtureFAIL and failed1-only1PASS retained, not fresh36. Same original guards after TX1/slice/SYSTEM waits and actual TX2: no send on invalid uncertainty, truthful CREATED asyncO2 vs SENT held/noO2; original horizons/one-use actual receiver contract/recovery owner/no extra Writer/math intact. Source lease RELEASED to UID/P6 ordinary coherent development integration; complete genuine native PAPER receiver/physical lease/factory/ARM/current fullgates/MAIN/phase5/6 remainOPEN. Root samebatch artifacts ROOT_ASYNC_INTEGRATED_DELIVERY_REVIEW.json; no prerequisite/gate bypass from protocol shape. Current doc successor only; no repeated27/35/1 requested.')
for i,x in enumerate(lines):
    if x.startswith('- **ROOT native async publication seam CURRENT:**'):lines[i]='- **ROOT native async publication seam CURRENT:** '+status
    if x.startswith('| Native async publication seam |'):lines[i]='| Native async publication seam | Root01a187fc + E11 / UID+P6 consumers / win-naji | '+status+' |'
i=lines.index('## Summary for the user');lines.insert(i+2,'- مسار انتظار التنفيذ سُلّم بعد نجاح٢٧ حالة جديدة ومتأثرة وإغلاق المراجعة المستقلة للمكوّن. المصدر الحقيقي لـPAPER وربط المصنع والبوابات الشاملة باقية؛ لا إغلاق٥ و٦ من نجاح المكوّن.')
assert p.read_bytes()==old;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: deliver reviewed async publication and coherent clock controls'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=W,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip())
