from pathlib import Path
import hashlib
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
cache=root/'.cache/continuation-20261024'
h4=cache/'h4-execution'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha((h4/'acceptance/first583.json').read_bytes())=='904ea9a74f630c3c085bba02324760dcc3c66e12c391710debcacbdab597a177'
block='''
- 2026-10-24, Codex01a16a93 / win-naji: FIRST583 BOUNDED H4 CAUSAL PROOFS CLOSED.
  first583904ea9a7 extends361 with223 actual trials (single11+semantic42+V5-170),
  one globally identical payload adds only a new original witness,0extra uniquecredit.
  Peer raw receipts db951f9c/e40602f2/a5c56b4b independently pin actual named causes,
  full1257source/private restoration and fresh/reused provenance. Root5170af2f narrowly
  qualifies43 exact mixed/semantic call contracts; all rawINFRA/actualassertionfalse kept.
  No arbitrary exception-class rule, test rewrite, completed assertion invention or oldkill replay.
  Two original configured portfolio cases recovered and accepted under peer3c26c225;
  first36182139ae0 and every parent acceptance snapshot preserved.
  Scratch-only driver and v3baseline reuse native good/bad controls CLOSED (17336ae7/f9a941b9).
  R11-165-SCRATCH uses107 priorGREEN+20fresh groups; all165 trials recorded, finalrestore
  stillpending at checkpoint. Original old165/169 baselineINFRA receipts remain unmodified.
  R0-R8-205-ALL-CEF PID20416/exec54389 executes ALL206original obligations in205physical
  trials (canonical_json alias union0extra),33priorGREEN+137fresh groups; rawaudit ongoing.
  Old175 was prepared-only superseded before ANYexecution, NEVERlaunch175/169 again.
  Complete two-target driver controls CLOSED6b87a8c4: both actualimports/backups/aggregate/
  fullrestore; wrongsecondpin actually refused before output/native; controls0H4credit.
  Genuine R11-COMPOSITE-8-CEF PID26100/exec81644 launched from311d8562, bothsites mandatory.
  Last4KR1 CTX original CASE20 rows root/source reviewed023119ea, current-source observation
  KR1-CTX4-CEF PID12880/exec66359 launched65f7b3bb; no accepted16 replay or donated old20.
  User explicitly requests continue through formal Phase4 closure and GitHub publication.
  NEXT finish native165/205/composite8/CTX4 and exact rawcausereviews; reconcile EVERYoriginal
  obligation and scope boundary, then authoritative H4gate, finalVtwice/sametree/ARM/thorough/
  scope/report/exit handoffs.583counts are NOT phaseacceptance. PR9/canonical pointers published;
  main remains usermerge, router/LIVE not changed. Phase5 draft preserved/deferred.
'''
decision='''
## 2026-10-24 — Complete Phase 4 and publish its verified result

User: «كمل الى ان تقفلها رسميا وتنشرها».
Continue the existing Phase4 work through its required acceptance gates, formal closure evidence
and GitHub publication. Reuse completed evidence; finish remaining original obligations and
independent reviews in parallel. Do not declare acceptance from mutation counts or waive a failed
gate. Existing main-merge ownership and router deployment rules remain in force.
'''
message=cache/'phase4-583-checkpoint-message.txt'
message.write_text('docs: publish Phase4 native proof checkpoint and formal closure instruction\n',encoding='utf-8')
checkpoints=[]
for tree,branch in [(root,'claude/project-status-remaining-dd262f'),(root/'.claude/worktrees/codex-phase4-integration','codex/phase4-integration')]:
    def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
    assert git('branch','--show-current')==branch and not git('status','--porcelain=v1')
    p=tree/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8')
    marker=next(line for line in text.splitlines() if line.startswith('## Now ('))+'\n'
    assert 'FIRST583 BOUNDED H4 CAUSAL PROOFS CLOSED' not in text
    text=text.replace(marker,marker+block,1)
    old=next(line for line in text.splitlines() if line.startswith('| P4 H4 final mutation campaign |'))
    text=text.replace(old,'| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review / mv14c_review; PR9 | first583 CLOSED bounded proofs, duplicate0extra; v3reuse and complete2target controls CLOSED. Native165/205/composite8/CTX4 underway or finishing, read terminal before relaunch. Exact original scope reconciliation, H4gate/finalV OPEN. User requests formal closure/publication. |',1)
    p.write_text(text,encoding='utf-8',newline='\n')
    p=tree/'docs/spec/readme-answers.md';text=p.read_text(encoding='utf-8')
    assert 'Complete Phase 4 and publish its verified result' not in text
    p.write_text(text+decision,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md','docs/spec/readme-answers.md'],cwd=tree,check=True)
    assert set(git('diff','--cached','--name-only').splitlines())=={'docs/HANDOFF.md','docs/spec/readme-answers.md'}
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=tree,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
    checkpoints.append({'branch':branch,'head':git('rev-parse','HEAD')})
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text=memory.read_text(encoding='utf-8')
memory.write_text(text+'''\n\n2026-10-24 LATEST first583904ea9a7 bounded H4 proofs CLOSED; one new original witness0extra.
Native single11/semantic42/V5-170 independently closeddb951/e406/a5c56; root exact43mixed/semantic
qualification5170af2f preserves rawINFRA and actualassertionfalse, no blanketclassrule/rerun.
361parent includes recoveredportfolio2peer3c26. Scratch/v3reuse controls17336/f9a94CLOSED;
R11-165recovery all165recorded finalrestorepending; R0complete205all206origins PID20416exec54389
running,33reused+137fresh baselinegroups. Old175preparedonly superseded NEVERlaunch.
Two-target completecontrols6b87CLOSED; genuinecomposite8PID26100exec81644running311d8562.
OriginalCASE20CTX4 proposal023119ea, nativePID12880exec66359running65f7b3bb, no accepted16replay.
UserrequestsformalPhase4closureandGitHubpublication; first583NOTwholeacceptance. NEXT terminal
native4packs/exactrawreviews+alloriginalobligation/scopeclosure->H4gate->Vtwice/ARM/thorough/
scope/report/SI1productionfacts/publiccommands. Mainusermerge, no router/LIVE. P5preserved/deferred.
''',encoding='utf-8',newline='\n')
(cache/'phase4-583-checkpoints.json').write_text(json.dumps(checkpoints,indent=2)+'\n',encoding='utf-8')
print(json.dumps(checkpoints),flush=True)
