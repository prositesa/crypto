from pathlib import Path
from datetime import datetime,timezone,timedelta
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/hist227/control-port-current'
packet=Q/'INTEGRATED_REVIEW_READY.json';assert hashlib.sha256(packet.read_bytes()).hexdigest()=='fa5d9c8ac11bc80c9bbc641c08da991f4d0727bc3e25084771e4bce764553833'
source='516f62fc7';baseline='77e97161f982793c5f9586d00aedc9db070f5ea7'
def git(*args):return subprocess.check_output(['git',*args],cwd=R)
code7=['src/trader/sys/control/authority.py','src/trader/sys/service/control_fallback.py','src/trader/sys/service/control_fallback_files.py','tests/unit/control/support.py','tests/unit/control/test_authority.py','tests/unit/service/test_control_runtime.py','tests/unit/service/test_admin_live_status.py']
for path in code7:assert git('show',source+':'+path)==git('show','af49ee15:'+path),path
before=json.loads((Q/'native-v2/ACTUAL_RED_BASELINE_QUALIFICATION.json').read_text(encoding='utf-8'));assert before['outcomes']=={'passed':1305,'failed':19} and before['source_and_cleanup_held']
# Use the author's exact terminal proof; independently verify its linked original result.
ready=json.loads(packet.read_text(encoding='utf-8'))
results=[]
for p in Q.rglob('RESULT.json'):
 try:d=json.loads(p.read_text(encoding='utf-8'))
 except (ValueError,OSError):continue
 if d.get('outcomes')=={'passed':23} or d.get('actual_report',{}).get('outcomes')=={'passed':23} or d.get('source_head','').startswith('f4725248a'):
  results.append((p,d))
assert results,'terminal23 result missing'
match=None
for p,d in results:
 if d.get('raw_exit')==0 and d.get('outcomes')=={'passed':23} and not d.get('check_errors') and not d.get('checks',{}).get('source') and not d.get('checks',{}).get('own_containers'):
  match=(p,d);break
assert match,[(str(p),list(d)) for p,d in results]
path,terminal=match;assert terminal['log_sha256']=='f0166ba25626826a47afe37940bb64942e718a6b099b8a5f6ed575a619c2783f'
review={'status':'BOUNDED_INTEGRATED_SOURCE_REVIEW_CLOSED_ZERO','reviewer':'Root01a187fc nonauthor','head':git('rev-parse',source).decode().strip(),
 'reused_control_review':'ROOT_AF49_INTEGRATED_SOURCE_REVIEW.json: seven exactaf49 bytes independently equal; no newapp/runtime/liveauthority waiver',
 'new_hardening_review':'H1 hits actual _claim_operation nestedCREATED fence; H3 truly spies execution_bootstrap and records actual factory GET, not whitelist only; H4 independent exact ordered9-role CIDmatrix/configuredattempts, no countwaiver; patient originalfunctional30000 wait remains exact, no product500change; M5-04 removes onlytwo redundant guards ofsame publicno-resume invariant with allotherAST/existingkiller exact; M5-07 actual originalnativeStoreadmission nowCALL-phase and independentSQL/rollback/schemaassertions retained, typedrealSQLite/migrationfailure andfinallyclose, no credit-policy change.',
 'budget':'Reviewed6h AST/source input retained; comments differ fromcanonicalPR148 only, source exact-byte normalization remains a nonblocking integration companion.',
 'baseline':{'source':baseline,'outcomes':before['outcomes'],'raw':before['raw_sha256'],'status':'originalwholeRED retained'},
 'remedy':{'source':terminal['source_head'],'outcomes':terminal['outcomes'],'raw':terminal['log_sha256'],'result':str(path),'all_guards_held':True,'ownCID':0},
 'qualification':'Required actual pre-move hardening execution completed, original19 failures diagnosed and all failed/affected23 controlled. This permits claimed source authoring/extraction with exact original math proofs. It is NOT a freshwholeH1-H5GREEN or phase/task acceptance; current source affected/postmove/full gates remain required.',
 'handoff':'Release exact coherent21-path dependency for ordinaryintegration to CURRENT P6child/UIDaggregate/PAPER149 and Rootasyncbranch under respective owners; preserve conflicts/allunique work; no whole142app transplant and no fixturebaseline replay.',
 'phase_accepted':False}
review_path=Q/'ROOT_INTEGRATED_PORT_HARDENING_REVIEW.json';review_path.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
stamp=datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M AST')
body='Root independent integrated review CLOSED0 on exactcontrolport516f62fc7; sevencontrol/source/test files byte-exactaf49, priorprefix38/race16+1/CF03two reviews reused; actual currenthardeningbaseline77e9 remains originalRED1305P19F/raw39d099b9. Exactfailed19+new/affected4 remedyf472 strict23PASS/rawf0166ba2/all2476+ZIP97f2f5ec/source/index/physical/caller/imageguards/CID0; no1305replay or freshwholeGREEN. Actual H1callback/H3spyGET/H4orderedN13matrix/H5patient/input and genuineCALL-killers qualified, no policy/assertion/source guard waiver. Precise pre-move duty (actualrun+fix/reportbreakage) nowfulfilled, so Root RELEASES conditional sharedprivatebook-bound STEP/Memoryafter-refusal kernel authoring to UID SAME149; preservepublicLIVE wrappers/errors/canonicalbytes and bothMemoryV3refusals, no copiedmath/fullROOTperevent/callerpermissionflags. UIDmust ordinaryintegrate exactcontrol/testdependency and qualify currentPAPERmodel/sourceinputs before movement; currentpostmove/affected/fullgates/batchreview/MAINremainOPEN. Rootasyncbranchmayconsume same dependency. ScopeDossier ROOT_INTEGRATED_PORT_HARDENING_REVIEW.json. No phase5/6acceptance.'
def run(a):return subprocess.check_output(a,cwd=R,text=True,encoding='utf-8').strip()
assert not run(['git','status','--porcelain'])
p=R/'docs/HANDOFF.md';prior=p.read_bytes();t=prior.decode('utf-8');anchor='## Now (current entries only)\n\n';assert t.count(anchor)==1
t=t.replace(anchor,anchor+'- **ROOT current hardening disposition and kernel release CURRENT:** '+body+'\n',1)
table='| PR | Exact head | Source status and dependency |\n|---|---|---|\n';assert t.count(table)==1
t=t.replace(table,table+'| Current control port / hardening pre-move disposition | E11 source / Root review / UID+P6+Root consumers | '+body+' |\n',1)
assert p.read_bytes()==prior;p.write_text(t,encoding='utf-8',newline='\n')
for a in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: close coherent control review and release source kernel after real hardening disposition'],['git','push','origin','main']]:subprocess.run(a,cwd=R,check=True)
head=run(['git','rev-parse','HEAD']);assert run(['git','ls-remote','origin','refs/heads/main']).split()[0]==head
print(json.dumps({'main':head,'review_sha256':hashlib.sha256(review_path.read_bytes()).hexdigest(),'new_native':23,'whole_gate_GREEN':False,'source_kernel_authoring_released':True}))
