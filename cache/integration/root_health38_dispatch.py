from pathlib import Path
from datetime import UTC,datetime
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1';label='ROOT-STORE-HEALTH38-4DA-ARM'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(w,*a):return subprocess.run(['git',*a],cwd=w,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
receipt=R/'.cache/integration/receipts/ROOT-S1-ORIGINAL-2F7-R2-ARM.json';d=json.loads(receipt.read_text(encoding='utf-8'));assert d['exit']==0 and d['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raw=Path(d['worktree'])/'.cache/linux-gate/ROOT-S1-ORIGINAL-2F7-R2-ARM/run-0001/router-pytest-A.log';report=json.loads(next(s.removeprefix('LINUX-GATE-RESULT ') for s in raw.read_text(encoding='utf-8').splitlines() if s.startswith('LINUX-GATE-RESULT ')));assert report['complete'] and report['steps']['pytest-A']['report']['outcomes']=={'passed':1}
copy=R/'.cache/integration/receipts/ROOT-S1-ORIGINAL-2F7-R2-ARM.router.log';copy.write_bytes(raw.read_bytes())
result={'grade':'ACTUAL_ORIGINAL_S1_DEFECT_WITNESS_PASS_ONLY_NOT_HEALTH_ACCEPTANCE','head':d['before']['head'],'receipt_sha256':sha(receipt),'raw_sha256':sha(copy),'seconds':4.97,'report':report,'meaning':'Real original0d6 Runtime reopens existing event_cursor CHECK violation, schema/FK/audit validators pass and actualstartup COMMIT occurs, then actualquick_check still finds bad row. Original owners/filelocks closed. NEVERMERGE test branch, not repaired health/wholephaseGREEN.','previous':'Unsupported-s dispatch rejected beforepytest/sourceCLEAN; retained separate failure. R2 only supportedCLI changed.'}
rp=Q/'original-s1-native-control-v1/ROOT_ORIGINAL_S1_NATIVE_DEFECT_WITNESS_PASS.json';rp.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
ready=json.loads((Q/'FINAL_NATIVE_READY_E11.json').read_text(encoding='utf-8'));W=Path(ready['worktree']);assert git(W,'rev-parse','HEAD')==ready['head']=='4da330f45aa9f31a61938276ac22e4f02f9303e7';assert not git(W,'status','--porcelain')
assert sha(Q/'ROOT_STORE_HEALTH_INTEGRATED_REVIEW.json')=='245c4691ee153cb90ff8440ea02ece7fc9eb3b6735814d49cc6b851714a9fc98'
pg=json.loads(Path(ready['PG_receipt']).read_text(encoding='utf-8'));assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
for f,s in ready['native_controls']['test_sha256'].items():assert sha(W/f)==s
sels=ready['native_controls']['selectors'];assert len(sels)==38 and 'test_s1_refuses_' in sels[0]
for s in sels:
 f,name=s.split('::',1);name=name.split('[',1)[0];tree=ast.parse((W/f).read_text(encoding='utf-8'));assert any(isinstance(n,ast.FunctionDef) and n.name==name for n in tree.body)
h=R/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC');line=f'ANSWER {stamp} TO CLAUDE/E11/UID/RECON/ROOT: OriginalS1 R2 actual1PASS/CLEAN4.97s exact2f7, ROOT_ORIGINAL_S1_NATIVE_DEFECT_WITNESS_PASS SHA{sha(rp)}. This proves ORIGINALBUG acceptance of actual CHECK-damaged existing image with valid schema/FK/audit/startup COMMIT and realclose, nothealthGREEN; NEVERMERGE. Unsupported-s prep rejection retained/no pytestfailure invented. START ONLY {label} on exact4da now: all37new+affectedold1, correctedS1 FIRST then remaining37, currentPG171GREEN/CLEAN/SAME review245c closed0/ASTselectorsqualified, originalhealthSQL/replay/math unchanged. Native9 current773/544PGGREEN+NEWcofactorreviewactive; genuine N1 capsys diagnostic cofactor inprogress, old1/7passed scopes retained. Whole TRAIN7Ftarget2857GREEN; x86full/actualPAPER/default/SI9/release/fullphaseOPEN.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1);ls=new.splitlines()
for i,s in enumerate(ls):
 if s.startswith('| P5 native Store integrity and audit operating facts |'):ls[i]='| P5 native Store integrity and audit operating facts | E11source / Rootreview+native / win-naji; PR165DRAFT | OriginalS1 realdefect witness1PASS/CLEAN4.97s on2f7 NEVERMERGE/nothealthcredit; unsupported-s firstpreflight retained. Corrected4da actual38 native STARTING (S1FIRST), PG171GREEN/CLEAN/SAMEreviewclosed0. Whole affected architecture/H1-H5/A/B union/default/merge/deploy/phase OPEN. |'
assert h.read_text(encoding='utf-8')==old;h.write_text('\n'.join(ls)+'\n',encoding='utf-8',newline='\n');git(R,'add','docs/HANDOFF.md');print(git(R,'commit','-m','Prove original S1 defect and dispatch corrected Store health controls'));print(git(R,'push','origin','HEAD'))
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'router-pytest','--leg','A','--label',label,'--','-x',*sels],cwd=R,check=True)
