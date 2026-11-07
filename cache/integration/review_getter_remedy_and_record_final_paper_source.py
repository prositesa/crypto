from pathlib import Path
import ast
import hashlib
import json
import subprocess

r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/p5-native-query-publication'
base='6523861e2e2dac5ce0fd9d13769c4e5f1fce9d69';head='444a8d1f9da56eb0cba3739685841fcaf7c4d7ad'
path='src/trader/sys/service/runtime_inputs.py'
def blob(ref,p):return subprocess.check_output(['git','show',f'{ref}:{p}'],cwd=w)
old=ast.parse(blob(base,path).decode('utf-8'));new=ast.parse(blob(head,path).decode('utf-8'))
def nodes(tree):
    result={}
    for n in tree.body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):result[n.name]=ast.dump(n,include_attributes=False)
        if isinstance(n,ast.ClassDef):
            for child in n.body:
                if isinstance(child,(ast.FunctionDef,ast.AsyncFunctionDef)):result[n.name+'.'+child.name]=ast.dump(child,include_attributes=False)
    return result
before=nodes(old);after=nodes(new)
changed=[k for k in before if before[k]!=after.get(k)]
assert set(changed)=={'NativeMarketPlans.__init__','NativeMarketPlans._private_dispatch_reader'},changed
test='tests/unit/service/test_runtime_inputs.py';assert blob(base,test)==blob(head,test)
for p in ['src/trader/sys/service/order_records.py','src/trader/store/repos/order_machine.py']:
    assert blob(base,p)==blob(head,p)
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/predispatch-context-v1/hot-owner-causal-v1/pregate-remedy-v1'
proof={'status':'CLOSED0_SOURCE_ONLY_POST_CAUSAL_NATIVE_UNRUN','reviewer':'Root nonauthor same integrated E11 batch','source':head,'source_file_sha256':hashlib.sha256(blob(head,path)).hexdigest(),'scope_changed_methods':changed,'original_other_methods':'all other function/method ASTs exact; original two other product files and whole causal test bytes exact','cause':'Actual823 diagnostic reached intended watchdog assertion while original real FULL Writer held; source before/after clean receipt/log preserved. Snapshot extra.git explanation is postrun only, never a retrospective exactpack claim.','remedy':'Constructor retains actual same _core and original _generation under original short RLock lifetime, original frozen _generation_current checks same actual owner/current token/Clock/closed state. Hot path never calls core_writer/Writer.call/legacy IO lock. Existing projection/financial/reader/Task/clock ownership predicates remain; no runtime.py edit, new pool or broader permission.','callee_check':'Read actual original _generation_current: only _lifetime lock and pointer/Clock/closed comparisons; actual WriterThread.closed is direct flag, financial store owner is retained original Writer; no SQL or Writer wait in new capture/check. Reentrant same _lifetime RLock allowed, no inverse legacy lock order.','static_pregate':'Exact444 clean defaultGREEN6a1aa5f5/tool632c5397,148 affected paths stillUNRUN; docsuccessorb9 code inputs exact','postfix_native':'UNRUN during exclusiveTRAIN7; SAME original unchanged 2s/20k actual case after release then all affected/current train/full/router requirements','phase_accepted':False}
(q/'ROOT_METADATA_GETTER_REMEDY_REVIEW_CLOSED0_SOURCE.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
paper=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/backend-origin-remedy-v1/same-owner-remint/INDEPENDENT_TOMBSTONE_REVIEW_E11_CLOSED0_SOURCE.json'
assert hashlib.sha256(paper.read_bytes()).hexdigest()=='6ae6e2a9561aa134ac3319e8f3d6a5f4d2fe90db0b285de993084f2ad678bf40'
p=r/'docs/HANDOFF.md';oldbytes=p.read_bytes();lines=oldbytes.decode('utf-8').splitlines()
state='Actual UIDf1d34c0b6e1a7f74a5f9023a36fa4939ed4d618e native issuer origin source final: genuine concrete Store/completed ctor/one binding ticket/fixed9 originals/actualbackendregistry, immutable originalWriter/financial/Clock witness, permanent one-use tombstone even deadbackend; physical originalreceipt proof independent caller expiry/currentclose. E11 SAMEbatch final6ae6 CLOSED0_SOURCE, all formerphysical/work/counterfeit/ownerreplay/remint source findingsclosed. New75 +originalStore2 genuinelyaffected =first77 proposalASTqualified, ALL75nativeUNRUN; old observedpasses retained, no source-only wholeacceptance. Actual native PAPER ACTIVE config/fees producer next readonlypreflight under samepriority; policyfees alone notactivation. S9/native state/lifecycle/prepared/default/full market graph and allcurrent gates/release/deploy/phase5/6 OPEN. Rootclock211 sourceCLOSED0/16nativeUNRUN.'
for i,x in enumerate(lines):
    if x.startswith('- **ROOT native PAPER owner review CURRENT:'):
        lines[i]='- **ROOT native PAPER owner review CURRENT:** '+state
    if x.startswith('| P5 native PAPER issuer producer |'):
        lines[i]='| P5 native PAPER issuer producer | UID source / E11 samebatch review / Root coordination / SAME149 | '+state+' |'
    if x.startswith('- **P5 native PAPER issuer producer CURRENT:'):
        lines[i]='- **P5 native PAPER issuer producer CURRENT:** '+state
    if x.startswith('- **ROOT/E11 native pre-dispatch context CURRENT:') or x.startswith('| Native pre-dispatch read context and audited baseline |'):
        value='Measured actual823 original getter case failed intended Core-watchdog; narrow source444/docb9 remedy now Root nonauthor SOURCE_CLOSED0, original all other methods/testaf52/2s/20k exact. New capture/check uses actualcore/generation under shortoriginal_lifetime plus frozen original generation-current/owner/Clock/closed checks, NO hot core_writer/Writer.call/legacyIOLock. Default cleanpregate444GREEN6a1aa5f5,148 affected scope/postsamecase/nativeARM/fulltrain UNRUN. QGET ROOT_METADATA_GETTER_REMEDY_REVIEW_CLOSED0_SOURCE.json. Actual count2499=2498tracked+.git from postrun reconstruction only, no retrospectivepackclaim. RootDocker0 duringTRAIN7; E11 samecapacity next SYSTEMstartup async recovery preflight before consumed synchronous journalIO, no unclaimed source edits. FullE11/source/phase OPEN.'
        lines[i]=('- **ROOT/E11 native pre-dispatch context CURRENT:** '+value) if x.startswith('-') else '| Native pre-dispatch read context and audited baseline | E11 source / Root source review / win-naji | '+value+' |'
assert p.read_bytes()==oldbytes;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: close measured getter and native PAPER origin source reviews'],['git','push','origin','main']]:subprocess.run(args,cwd=r,check=True)
