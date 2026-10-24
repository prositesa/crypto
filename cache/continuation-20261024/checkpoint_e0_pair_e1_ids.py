from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024'
e0=root/'.claude/worktrees/codex-p5-e0-guardrails'
e1=root/'.claude/worktrees/codex-p5-e1-vocabulary'
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
def pinned(path,digest):
 p=base/path
 assert hashlib.sha256(p.read_bytes()).hexdigest()==digest,path
 return json.loads(p.read_text(encoding='utf-8'))
fix=pinned('phase5-continuation/E0/repair-v2/native-repair2/exact-pair-source-review.json','dfe1a0340a35c00437bbde458b7d6c3a826270cd6369d2c6aee3d2700ba74639')
ids=pinned('phase5-continuation/E1-ids/source-ready.json','4b4a959b441cb5170ccddc482aae91bd71424f298477b566de9563054156d051')
e0path='tests/architecture/test_import_contracts.py'
assert hashlib.sha256((e0/e0path).read_bytes()).hexdigest()=='c07267434a702573c333fd8fa1eef7b6be5331f9d658cc3cfab57e97621991ed'
assert git(e0,'rev-parse','HEAD')=='5a596759ef238439c50bffd50ae21989d157c020'
assert git(e1,'rev-parse','HEAD')=='77f3358baa64bc4767d0f2a982f11a168fd1b4cf'
assert set(git(e0,'diff','--name-only').splitlines())=={e0path}
assert not git(root,'status','--porcelain=v1')
assert not git(e1,'diff','--name-only')
assert set(git(e1,'ls-files','--others','--exclude-standard').splitlines())==set(ids['source_pins'])
for name,digest in {**ids['source_pins'],**ids['reused_unchanged_L0']}.items():
 assert hashlib.sha256((e1/name).read_bytes()).hexdigest()==digest,name
e0block='''
- 2026-10-24, Codex01a16a93 ROOT / kr4_review / win-naji: E0 exact-pair fixture correction checkpoint.
  Source5a596759 native repair TERMINAL28PASS/1callAssertionFAIL/0errors/skip;1261unchanged,
  rawlog7c24c0dd3f47f4ecc0c47487ba71b1af29e4e01ff01e36844a82d9808fb586a6,
  verificationbb1a1ffde0867786938e1e4fd31af402e95f41939a47ed20bdd5e5acead21969.
  All7original048 failures nowPASS; one new execution-parent fixture correctly broke BOTH
  TRADEFACE and pre-existing AR-R-01-ENG. Only exact expectedset corrected for that param,
  allother4parent params still exactTRADEFACE; no subset/policy/source/oldoracle changes.
  Root reviewed actual3line diff; staticGREEN and ASTdelta pinned dfe1a0340a35c00437bbde458b7d6c3a826270cd6369d2c6aee3d2700ba74639.
  Native next ONLY failednode[execution], qualifyingunchanged28; do not replay28or321.
  Five strictactualmutants pending0 untilGREEN; no E0/fullPhase5acceptance.
'''
e1block='''
- 2026-10-24, Codex01a16a93 ROOT / mv14c_review / win-naji: E1 IDs source checkpoint.
  Exact3newpaths staticRuff/format/strictmypyGREEN; readyreceipt4b4a959b441cb5170ccddc482aae91bd71424f298477b566de9563054156d051.
  Reused canonical_json/ContractVenue bytes unchanged; 32char deterministic segment+book
  binding, original15+drl/lgu mintable and gps/gfl/gfd classify-only. OWNshape grants no send/
  guard-SENT/adoption authority; adapter nativeexchangefacts separate. Three literalgoldens
  checked by independentstdlibcodec, plaininteger and frozen/revalidatedkey controls.
  Native94static-expectedcases pending actualLinux, not reportedPASS yet. Source peer/finalgate
  pending; E0integration/fullE1/propertyOP4/outcomes/24codes/models/ports remain explicit.
  User-directed pureparallelprep only; no clock/entropy/financialwrites/providercalls.
'''
def update(place,block):
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
 assert block.splitlines()[1] not in before
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+block,1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
def commit(place,branch,paths,message):
 assert git(place,'branch','--show-current')==branch
 assert not git(place,'diff','--cached','--name-only')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--',*paths],cwd=place,check=True)
 assert set(git(place,'diff','--cached','--name-only').splitlines())==set(paths)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m',message],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 return git(place,'rev-parse','HEAD')
heads={}
update(e0,e0block)
heads['e0']=commit(e0,'codex/p5-e0-guardrails',[e0path,'docs/HANDOFF.md'],'test(execution): expect both exact parent import refusals')
update(e1,e1block)
heads['e1']=commit(e1,'codex/p5-e1-vocabulary',[*ids['source_pins'],'docs/HANDOFF.md'],'feat(execution): add deterministic segment-bound client order identities')
update(root,e0block+e1block)
heads['canonical']=commit(root,'claude/project-status-remaining-dd262f',['docs/HANDOFF.md'],'docs: preserve focused E0 results and publish E1 identity checkpoint')
with (base/'phase5-continuation/two-source-checkpoints.json').open('x',encoding='utf-8') as f:json.dump({'heads':heads,'native_next':{'e0':'single failed execution-parent node','e1':'new94case module only'},'phase_acceptance':False},f,indent=2)
print(json.dumps(heads),flush=True)
