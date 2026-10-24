from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/kimi-p6-chatgpt'
base=root/'.cache/continuation-20261024'
archive=base/'linux-archives/P6-GROK-SOURCE'
def git(place,*args):
 return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
result=json.loads((archive/'P6-GROK-FOCUSED/result.json').read_text(encoding='utf-8'))
assert result['exit']==0 and result['source_unchanged'] is True
log=(archive/'P6-GROK-FOCUSED/run.log').read_text(encoding='utf-8')
assert hashlib.sha256((archive/'P6-GROK-FOCUSED/run.log').read_bytes()).hexdigest()==result['log_sha256']
native=json.loads(next(line.removeprefix('LINUX-GATE-RESULT ') for line in log.splitlines() if line.startswith('LINUX-GATE-RESULT ')))
report=native['steps']['pytest-B']['report']
assert report['outcomes']=={'passed':145} and not report['failures'] and not report['skips']
manifest=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
assert result['head']==manifest['head']=='b3ab9a91dde7dcd1535a330c3bae56cd97535bab'
assert len(manifest['files'])==native['steps']['snapshot']['files']==1223
assert all(hashlib.sha256((archive/'source'/name).read_bytes()).hexdigest()==sha for name,sha in manifest['files'].items())
verification={**result,'actual_passed':145,'actual_failures':0,'actual_skips':0,'files':1223,'machine':native['machine'],'python':native['python'],'phase_acceptance':False}
with (base/'phase6-grok-continuation/native-verification.json').open('x',encoding='utf-8') as f:json.dump(verification,f,indent=2)
corpus=base/'phase6-grok-continuation/corpus'
pins=json.loads((corpus/'after-pins.json').read_text(encoding='utf-8'))
assert len(pins)==30
for name,sha in pins.items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==sha,name
claim_paths=['src/trader_harness/supervisor/__init__.py','src/trader_harness/supervisor/runner.py','src/trader_harness/supervisor/env.py','tests/unit/brain/test_runner.py','tests/unit/brain/test_env.py','tests/unit/brain/test_prep_grok.py','tests/architecture/rules/scope_brain.py','tests/architecture/test_tripwires.py']
block='''
- 2026-10-24, Codex01a16a93 ROOT / handoff_audit / win-naji: B6 typed coordinator CLAIM.
  SAME PR13, no new lane/memory. handoff_audit owns exact8paths: supervisor/__init__.py,
  supervisor/runner.py, supervisor/env.py, tests/unit/brain/test_runner.py, test_env.py,
  test_prep_grok.py (package census only), architecture/rules/scope_brain.py,
  architecture/test_tripwires.py (one B6 package-opening control ONLY AFTER kr4_review explicitly
  freezes/releases its E0 version; reserved pending release, no concurrent edit).
  Afterclaim+sync implement real bounded component: fixed provider/account nativeBrainCallRequest,
  failclosed admission/model/version/tree-pin/deadline, constant-only env, typed execution port
  receives original request only, validates nativeBrainCallResult/correlation and no retry/account
  selection. Missing backend/handshake/pins refuses; no fabricated trusted/attested booleans.
  AMEND6: runner never spawns decisionCLI, reads ai-owned0700authhome, owns authoritativelimits,
  or sendsattestframes. Execution/bytecustody/limits stay in missing SI6A attestd/IMAGEbackend.
  No process/socket grants. Fakeport tests are component evidence, never operational attestation
  or authenticGrok tool observation; S09 and B6 runtime/fullphase acceptance remain OPEN.
  Grok13 checkpointb3ab9a91: nativeLinux3.14.8 actual145PASS/0fail/0skip,1223files unchanged;
  raw35a344439c264a783772a9d9919777e07886587042707007433bce6ac719fcd3.
  Corpus27 saved now:7CAPTURED/20SYNTHETIC,83oldJSON bytes/old3matrixcolumns exact; missingS09
  explicitly retained (110actual/111required), no skip/N/A/success replacement or corpusacceptance.
  Its focused native outcomes remain pending, no reason to replay145unaffectedcases.
  Existing H4/R9/residual234/H3177/R14/KR6foundation evidence reused; P4 jobs75901/94629 continue.
'''
heads={}
for place,branch in [(tree,'kimi/p6-chatgpt-provider'),(root,'claude/project-status-remaining-dd262f')]:
 assert git(place,'branch','--show-current')==branch
 assert not git(place,'diff','--cached','--name-only')
 assert 'docs/HANDOFF.md' not in git(place,'diff','--name-only').splitlines()
 p=place/'docs/HANDOFF.md'
 before=p.read_text(encoding='utf-8')
 assert 'B6 typed coordinator CLAIM.' not in before
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+block,1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 paths=['docs/HANDOFF.md']+([*pins] if place==tree else [])
 subprocess.run(['git','-c','core.fsmonitor=false','add','--',*paths],cwd=place,check=True)
 assert set(git(place,'diff','--cached','--name-only').splitlines())==set(paths)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','test(brain): preserve Grok corpus progress and claim bounded B6 coordination'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=memory.read_text(encoding='utf-8')
assert 'B6 typed coordinator CLAIM.' not in before
assert memory.read_text(encoding='utf-8')==before
memory.write_text(before.rstrip()+'\n\n'+block+'\nPublishedheads '+json.dumps(heads)+'.\n',encoding='utf-8',newline='\n')
with (base/'phase6-grok-continuation/b6-claim-and-corpus-checkpoint.json').open('x',encoding='utf-8') as f:json.dump({'heads':heads,'paths':claim_paths,'corpus_pins':pins,'native145':verification,'release':'WAIT_SUCCESSFUL_SYNC_AND_E0_TEST_TRIPWIRES_FREEZE'},f,indent=2)
print(json.dumps({'heads':heads,'native145':verification,'claim_paths':claim_paths}),flush=True)
