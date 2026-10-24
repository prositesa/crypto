from pathlib import Path
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
delivery=root/'.claude/worktrees/codex-phase4-integration'
def git(tree,*args):
 return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert git(delivery,'rev-parse','HEAD')=='6d8ed76a85e13ef929e2555a122c38b305b0094e'
assert not git(delivery,'status','--porcelain=v1')
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: repair6d8 actual focused Linux76PASS, no failures/skips:
  replay/schema/import53 log83d7b673, R8/scanner/flows18 logd495d39c, package/MANIFEST4 loga77fff6c,
  original catalog positive1 log7ac336d0. All1279pins unchanged. Sandbox package attempt0tests
  retained separately. New16 gate findings covered; catalog full-load failure NOT explained by
  isolatedPASS. DDD P4-V2-FINAL88293 finished naturally RED log80e6ccf9: legB33439PASS/22FAIL,
  same17new, legA-9/no report/maxRSS4204900KiB; cause unproven, not called GREEN. V1 remains
  running naturally per explicit user decision. THOROUGH23033 naturally EXIT3/wall7200s; no
  terminal per-property statistics, so its59dots are not10000 evidence. No source assertion failure
  inferred. Existing3 terminal R14 10000 proofs stay retained subject exact applicability.
  CLAIM before new edits, handoff_audit owns ONLY test_risk_math_properties.py and
  test_engine_gate_properties.py: refine two newly appended KR12 quote grids1e-4->1e-5 within
  identical price bounds, keeping original assertions/laws/examples. Current finite domains4004
  and2001 cannot meet actual10000; new real-price domains40004/20001, no unused random padding.
  Cache-only observational statistics/sharding may retain each actual completed test's raw counts
  without altering profile/oracles or official7200s timeout. Run only remaining37 properties if
  old3 terminal proofs match source; original killed dots earn no numeric credit.
  kr4_review owns ONLY risk_support.py/test_risk_command.py: cache-first design dedicated native
  catalog-helper retry contract after genuine preparation, separate from full-command shared
  readiness deadline. DO NOT give a production full-command call a fresh test deadline viawrapper,
  alter production clocks/deadlines/verdicts, or accept refusal aspositive. Retain unpatched full
  PAPER/SIM command controls and map all17 meaningful original predicates. ROOT reviews proposal
  then releases these2files. No tracked production scope expansion. Sync before release.
  mv14c_review is READONLY delta13 proof applicability; no mutationcampaign replay. New final
  authoritative pair only after coherent source/focused fixes; avoid concurrently launching both
  new whole gates given measured oldleg resource loss; existing oldV1 is never stopped.
  Phase4 OPEN; correct report/formal5booleanAPI/publication+PR9merge remain. Same heartbeat continues.
'''
heads={}
for tree,branch in [(delivery,'codex/phase4-integration'),(root,'claude/project-status-remaining-dd262f')]:
 assert git(tree,'branch','--show-current')==branch
 assert not git(tree,'diff','--cached','--name-only')
 assert 'docs/HANDOFF.md' not in git(tree,'diff','--name-only').splitlines()
 p=tree/'docs/HANDOFF.md'
 before=p.read_text(encoding='utf-8')
 assert 'repair6d8 actual focused Linux76PASS' not in before
 marker=next(line for line in before.splitlines() if line.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+block,1)
 row=next(line for line in after.splitlines() if line.startswith('| P4 whole-gate KR12 replay/schema repair |'))
 after=after.replace(row,row+'\n| P4 actual property-count completion | win-naji; Codex01a16a93 / handoff_audit; PR9 | CLAIMED two KR12 strategy decorators in math/gate properties only; identical bounds/oracles, true10000 statistics; sync before edits. |',1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=tree,check=True)
 assert git(tree,'diff','--cached','--name-only')=='docs/HANDOFF.md'
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: retain 76 native repair passes and claim bounded final evidence fixes'],cwd=tree,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
 heads[branch]=git(tree,'rev-parse','HEAD')
out=root/'.cache/continuation-20261024/gate-closure-A70/evidence-completion-claim.json'
with out.open('x',encoding='utf-8') as f:
 json.dump({'heads':heads,'code_release':'WAIT_SYNC','property_paths':['tests/unit/risk/test_risk_math_properties.py','tests/unit/risk/test_engine_gate_properties.py'],'catalog_paths':['tests/unit/ctl/risk_support.py','tests/unit/ctl/test_risk_command.py'],'catalog_release':'WAIT_ROOT_PROPOSAL_REVIEW'},f,indent=2)
print(json.dumps({'heads':heads,'code_release':'WAIT_SYNC'}),flush=True)
