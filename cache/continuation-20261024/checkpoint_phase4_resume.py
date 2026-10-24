from pathlib import Path
import hashlib
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
cache=root/'.cache/continuation-20261024'
h4=cache/'h4-execution'
accepted=json.loads((h4/'acceptance/first356.json').read_bytes())
assert accepted['total_accepted']==356 and not accepted['phase_acceptance']
assert hashlib.sha256((h4/'acceptance/first356.json').read_bytes()).hexdigest()=='5ce7c647057846c564ad1545e9cc09118640a6b0609d75f8a9698c73ff29343b'
block='''
- 2026-10-24, Codex01a16a93 / win-naji: PHASE4 RESUMED; LIVE SYNC LOCK RESOLVED SAFELY.
  Startup normal sync could not inspect the watcher from the sandbox. Native tasklist proved
  PID39240/pythonw alive; no lock was broken. Normal escalated sync completed:up27/down0,
  conflicts0; retained refused7691 deletions, no allow-deletions. Canonical cache/memory owner
  unchanged. Existing first356 receipt5ce7c647 is CLOSED bounded acceptance (parent302 plus54
  R11-57 strict original kills), independentc399c1ac; do not repeat their execution/review.
  The3 semantic exceptions remain0credit. v4b100 is already FROZEN89eligible/11held;
  its previous in-progress line was stale. Preserve v4a76 and v4b89 source reviews.
  Current disjoint original review ownership restored:kr4 v5a267-366, mv14c v5b367-467.
  Their prior manual producer/oracle inspection is reused; do not repeat completed v4b.
  R0-R8-169-CEF is TERMINAL EXIT3 before ANY mutant:33 GREEN baseline groups, then
  R0.M7 baseline528e1dda fails16 tmp_path setups because the cache driver never mkdir'd
  /scratch/<child> before pytest's basetemp child. All38 intended nodes collected,22PASS;
  this is driver scratch preparation, no product/selector fault. All169 mutants unexecuted.
  CLAIMED handoff_audit: disjoint cache harness-v3 proposal with minimal scratch-parent fix
  and pinned GREEN baseline reuse; root independent review/native validation/release next.
  R11-165-CEF existing PID10304 remains the same run,104 baselines saved at checkpoint;
  read terminal artifacts before relaunch; six R9 payload aliases give0extra distinct credit.
  Root owns source docs/Git/PR9 and final obligation assembly; agents cache-only.
  NEXT finish new disjoint source reviews, repair/validate driver, execute only unexecuted
  mutations and failed/pending baseline scope, then actual-cause reviews and unresolved H4
  obligations. H4gate/finalVtwice/ARM/thorough/scope/exit handoffs remain OPEN. Phase5 draft
  remains preserved/deferred. No phase acceptance, main merge or router/LIVE action.
'''
message=cache/'phase4-resume-checkpoint-message.txt'
message.write_text('docs: resume Phase4 with exact closed evidence and scratch-driver repair claim\n',encoding='utf-8')
checkpoints=[]
for tree,branch in [(root,'claude/project-status-remaining-dd262f'),(root/'.claude/worktrees/codex-phase4-integration','codex/phase4-integration')]:
    def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True).strip()
    assert git('branch','--show-current')==branch and not git('status','--porcelain=v1')
    path=tree/'docs/HANDOFF.md'
    text=path.read_text(encoding='utf-8')
    marker=next(line for line in text.splitlines() if line.startswith('## Now ('))+'\n'
    assert 'PHASE4 RESUMED; LIVE SYNC LOCK RESOLVED SAFELY' not in text
    text=text.replace(marker,marker+block,1)
    old=next(line for line in text.splitlines() if line.startswith('| P4 H4 final mutation campaign |'))
    text=text.replace(old,'| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review / mv14c_review; PR9 | 356 exact bounded kills CLOSED; R0-R8 all169 unexecuted after scratch-parent baseline INFRA, harness repair/reuse claimed. R11-165 existing run retained; v5a/v5b disjoint remaining source reviews. H4gate/V open. |',1)
    path.write_text(text,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=tree,check=True)
    assert git('diff','--cached','--name-only')=='docs/HANDOFF.md'
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=tree,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
    checkpoints.append({'branch':branch,'head':git('rev-parse','HEAD')})
(cache/'phase4-resume-checkpoints.json').write_text(json.dumps(checkpoints,indent=2)+'\n',encoding='utf-8')
print(json.dumps(checkpoints),flush=True)
gh=subprocess.run(['C:/Program Files/GitHub CLI/gh.exe','pr','list','--repo','prositesa/crypto','--state','open'],cwd=root,capture_output=True,text=True,encoding='utf-8',errors='replace')
print('PRS',gh.returncode,gh.stdout,gh.stderr)
