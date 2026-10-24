from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-p5-e0-guardrails'
base=root/'.cache/continuation-20261024/phase5-continuation'
out=base/'e0-resume-claim'
pins={'tests/architecture/rules/exec_static.py':'b358d0bda5439726b687c5d1e4357493eb9ef523d0c61d59da6444aff89567c7','tests/architecture/test_exec_static.py':'a818e330b8db916cf6b55ec2f84e0c991db856a0224fae6b46dbd22a7e0ceb5a'}
paths=[*pins,'tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py','pyproject.toml','tests/architecture/rules/contracts.py','tests/architecture/test_import_contracts.py','tests/security/test_write_path_confinement.py','tests/security/test_no_withdraw_path.py']
def git(place,*args):
 return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
assert git(tree,'branch','--show-current')=='codex/p5-e0-guardrails'
assert git(tree,'rev-parse','HEAD')=='eb2501614a1331d64d1a10e9e5c4642b06b997f2'
assert not git(tree,'status','--porcelain=v1')
assert git(root,'rev-parse','HEAD')=='4e7a6827f7f643ea738791e2944f6984d3b52b72'
assert not out.exists()
for name,sha in pins.items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==sha,name
out.mkdir()
with zipfile.ZipFile(out/'original-e0-two-files.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
 for name in pins:z.writestr(name,(tree/name).read_bytes())
decision_heading='### 2026-10-24: complete phases 4, 5 and 6; continue Kimi\'s existing work'
answers=(root/'docs/spec/readme-answers.md').read_text(encoding='utf-8')
assert decision_heading in answers
decision=answers[answers.index(decision_heading):]
block='''
- 2026-10-24, Codex01a16a93 ROOT / kr4_review / win-naji: RESUME existing Phase5 E0 by latest direct user request.
  SAME codex/p5-e0-guardrails/.claude/worktrees/codex-p5-e0-guardrails from committedeb2501614;
  originaltwofiles pinnedb358d0bd/a818e330 and recoveryZIP saved; no new worktree or memory.
  Existing53WindowsPASS is historical HANDOFF evidence (rawreceipt notestablished), notfresh
  orLinuxacceptance. P1/P2 DONE: reuse27canonicalresearchfiles +11tableartifacts and saved
  validation; doNOTredo. H5-01 six riskL0types/events exist inPR9, reuse—not durableexecution.
  CLAIM kr4_review FULL E0 exact9paths: tests/architecture/rules/exec_static.py,
  tests/architecture/test_exec_static.py, rules/scope.py, test_tripwires.py, pyproject.toml,
  rules/contracts.py, test_import_contracts.py, tests/security/test_write_path_confinement.py,
  tests/security/test_no_withdraw_path.py. Finishscopedstaticdraft thenfull emptyPHASE5 grants/
  packages, five importcontracts+negativefixtures, endpoint/writepathsecurity pins and genuine
  fiveE0mutation witnesses. Do not stop at twofilelint; no production/order/provider/networkcode,
  no withdrawal path or blanketgrants. Keep valid durableLiveAuthorization perP5AMENDMENT3/
  SIAMENDMENT5; older blanketlive_authorized persistenceban superseded. Native/gates after
  coherentcheckpoint+sourcebinding; P4-V/LX-V/B12 formalprerequisites notinventedGREEN.
  Source edits ONLY afterthisclaim+syncsuccess. Preserveoldtests/knownproofs; meaningfulnew/
  affectedchecks only;53Windowsnotroutine-repeated. ROOTGit/index/docs; kr4nocommits.
  Remaining E1-E19/H1-H5/V genuinely OPEN, stubs are not completion. User wantsfull5/6with4;
  subscriptions/accountactivationlater, no paid/provider calls or LIVE. P5PLAN441hasnomodelcalls.
  Phase4 immutable97e pair75901/properties94629 continue; Phase6Grok samePR13 disjoint scopes
  mv14parser/handoffprep/ROOTspec+corpus continue. No concurrent edits to same relativepath;
  ROOT coordinates test_tripwires ownership withP6scope_brain-only edit. Allphases OPEN.
'''
heads={}
for place,branch in [(tree,'codex/p5-e0-guardrails'),(root,'claude/project-status-remaining-dd262f')]:
 assert git(place,'branch','--show-current')==branch
 assert not git(place,'diff','--cached','--name-only')
 assert 'docs/HANDOFF.md' not in git(place,'diff','--name-only').splitlines()
 p=place/'docs/HANDOFF.md'
 before=p.read_text(encoding='utf-8')
 assert 'RESUME existing Phase5 E0 by latest direct user request.' not in before
 marker=next(line for line in before.splitlines() if line.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+block,1)
 old=next((line for line in after.splitlines() if line.startswith('| P5 E0 independent guardrail preparation |')),None)
 row='| P5 E0 independent guardrail preparation | win-naji; Codex01a16a93 ROOT / kr4_review; SAME codex/p5-e0-guardrails | RESUMED FULL E0 exact9paths in Now; two-file draft and historical53Windows retained; P1/P2 reused; static/contracts/security/5mutants/native+gate pending. No live/product writes. |'
 if old:after=after.replace(old,row,1)
 else:
  old=next(line for line in after.splitlines() if line.startswith('| P4 H4 final mutation campaign |'))
  after=after.replace(old,old+'\n'+row,1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 docs=['docs/HANDOFF.md']
 if place==tree:
  p=place/'docs/spec/readme-answers.md'
  before=p.read_text(encoding='utf-8')
  assert decision_heading not in before
  assert p.read_text(encoding='utf-8')==before
  p.write_text(before.rstrip()+'\n\n'+decision,encoding='utf-8',newline='\n')
  docs.append('docs/spec/readme-answers.md')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--',*docs],cwd=place,check=True)
 assert set(git(place,'diff','--cached','--name-only').splitlines())==set(docs)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: resume preserved phase5 E0 and claim full execution guardrails'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=memory.read_text(encoding='utf-8')
assert 'Phase5 E0 resumed full guardrails (Codex01a16a93)' not in before
assert memory.read_text(encoding='utf-8')==before
memory.write_text(before.rstrip()+'\n\n## Phase5 E0 resumed full guardrails (Codex01a16a93)\n'+block+'\nHeads '+json.dumps(heads)+'.\n',encoding='utf-8',newline='\n')
with (out/'receipt.json').open('x',encoding='utf-8') as f:
 json.dump({'heads':heads,'owner':'Codex01a16a93/kr4_review/win-naji','paths':paths,'preserved_draft_pins':pins,'historical53':'HANDOFF_ONLY_NOT_NATIVE_OR_FRESH_CREDIT','P1_P2':'REUSE_COMPLETED','code_release':'WAIT_SUCCESSFUL_SYNC'},f,indent=2)
print(json.dumps({'heads':heads,'paths':len(paths),'code_release':'WAIT_SUCCESSFUL_SYNC'}),flush=True)
