from pathlib import Path
import hashlib
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration';cache=root/'.cache/continuation-20261024'
out=cache/'kr12-implementation/integration';out.mkdir(exist_ok=True)
def run(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree)
def git(*args):return run(*args).decode('utf-8').strip()
assert not git('status','--porcelain=v1')
target='0691ca07073a2114187176a2ccfba76153e4f2e1';before=git('rev-parse','HEAD')
pins=json.loads((cache/'kr12-implementation/api-r5/receipt.json').read_bytes())['pins']
docs={'AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'}
base=git('merge-base',before,target);allowed=set(pins)|docs
assert set(git('diff','--name-only',base,target).splitlines())<=allowed
assert not git('diff',before,target,'--','AGENTS.md')
decision=(tree/'docs/spec/readme-answers.md').read_text(encoding='utf-8')
start=decision.index('## 2026-10-24 — Leave Phase 5, start Phase 6 (ChatGPT provider)')
end=decision.index('## 2026-10-24 — Complete Phase 4 and publish its verified result',start)
incoming_decision=run('show',target+':docs/spec/readme-answers.md').decode('utf-8')
assert [line for line in (decision[:start]+decision[end:]).splitlines() if line.strip()]==[line for line in incoming_decision.splitlines() if line.strip()]
kept_docs={name:(tree/name).read_bytes() for name in ['AGENTS.md','docs/spec/readme-answers.md']}
for name,digest in pins.items():assert hashlib.sha256(run('show',target+':'+name)).hexdigest()==digest,name
ours=(tree/'docs/HANDOFF.md').read_text(encoding='utf-8')
(out/(target+'-HANDOFF.md')).write_bytes(run('show',target+':docs/HANDOFF.md'))
protected={name:git('rev-parse','HEAD:'+name) for name in ['src/trader_safebox','tests/safebox','tests/invariants/fakes','tests/integration/risk/test_guard_independence.py','src/trader/admin/ctl/risk_wiring.py']}
merged=subprocess.run(['git','-c','core.fsmonitor=false','merge','--no-ff','--no-commit','--no-edit',target],cwd=tree,capture_output=True)
assert merged.returncode in [0,1],merged.stderr.decode('utf-8',errors='replace')
conflicts=set(git('diff','--name-only','--diff-filter=U').splitlines());assert conflicts<=docs,conflicts
if 'docs/HANDOFF.md' in conflicts:(tree/'docs/HANDOFF.md').write_text(ours,encoding='utf-8',newline='\n')
for name,data in kept_docs.items():(tree/name).write_bytes(data)
p=tree/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8');marker=next(l for l in text.splitlines() if l.startswith('## Now ('))+'\n'
block=f'''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: KR12 reviewed branch integrated into PR9, NOT main acceptance.
  Ordinary merge preserves complete0691ca070 source/history and HANDOFF parent. Source13
  exact api-r5 pins0143927a; reviews418341ce/0ed89c38/edee578d. Focused native84PASS,
  full1260unchanged/fd8faa10. VenueUSD reference/unit projections distinct; no revaluation,
  no crossvenueUSD parity, missing accounts estimated, empty0E account retains old noFX path.
  Existing property ASTs94/119/92 unchanged,4newproperties appended. No new knobs/slot grants.
  R12 source709822d4 native13PASS/0FAIL/0SKIP/0deselect, full1275unchanged,
  log87d532607929759767ee10b20dda1b9a38c85915479d4d26a2748f8db1068e80.
  This closes7new native failures plus original retry/positive witnesses; external public
  check still needs actual current-source execution. No-verdict/internal errors remain4.
  KR12-14-0691 rootreleased7cd7ea4b, peer01e8262c; native job running, no kills claimed yet.
  first991 remains bounded original-source evidence; explicit final dependency/AST impact
  review pending. Guard/FakeGuard source and frozen test blobs unchanged by integration.
  Root additionally CLAIMS docs/evidence/phase-4/report.md for required final report update;
  author prepares cache-only draft, root adopts after sync. No acceptance until actual exits.
  NEXT14mutants/raw review, current publiccheck, affectedproofimpact, requiredH4/Vtwice/ARM/
  thorough/scope/report, then user-authorized verified agent merge. No router/LIVE action.
'''
text=text.replace(marker,marker+block,1)
row=next(l for l in text.splitlines() if l.startswith('| P4 H4 final mutation campaign |'))
text=text.replace(row,row+'\n| P4 final phase report | win-naji; Codex01a16a93 ROOT; PR9 | CLAIMED docs/evidence/phase-4/report.md. Cache proposal only until synced; limits unchanged, source/evidence accurate, no acceptance before final exits. |',1)
p.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*sorted(docs),*pins],cwd=tree,check=True)
assert not git('diff','--name-only','--diff-filter=U')
assert set(git('diff','--cached','--name-only').splitlines())<=allowed
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Merge reviewed KR12 component aggregate integration into phase4 delivery'],cwd=tree,check=True)
after=git('rev-parse','HEAD')
for name,digest in pins.items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==digest,name
for name,digest in protected.items():assert git('rev-parse','HEAD:'+name)==digest,name
assert set(git('diff','--name-only',before,after).splitlines())<=allowed
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/phase4-integration'],cwd=tree,check=True)
record={'before':before,'kr12_head':target,'integrated':after,'all13_source_pins_match':True,'protected_blobs_unchanged':protected,'phase_acceptance':False}
(out/'receipt.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
