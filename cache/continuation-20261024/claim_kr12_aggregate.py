from pathlib import Path
import hashlib
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');cache=root/'.cache/continuation-20261024'
tree=root/'.claude/worktrees/codex-kr12-aggregate';branch='codex/p4-kr12-aggregate'
base='7c821ff47ff7e9677e1f2b505421b06f63bb7d3f'
scope=['src/trader_domain/risk_inputs.py','src/trader_domain/risk_aggregate.py','src/trader_domain/risk_book.py','src/trader_domain/risk_evaluate.py','src/trader_domain/risk_verify.py','src/trader/risk/inputs.py','src/trader/risk/settlement.py','tests/unit/risk/test_kr12_aggregate.py','tests/unit/risk/test_kr12_composition.py','tests/property/test_engine_gate_properties.py','tests/property/test_engine_limit_properties.py','tests/property/test_risk_math_properties.py']
# Resolve actual existing property paths, preserving their established logical names.
tracked=subprocess.check_output(['git','ls-tree','-r','--name-only',base],cwd=root,text=True).splitlines()
for i,name in enumerate(scope):
    if name.startswith('tests/property/'):
        matches=[p for p in tracked if p.endswith('/'+Path(name).name)]
        assert len(matches)==1,(name,matches)
        scope[i]=matches[0]
def git(where,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=where,text=True,encoding='utf-8').strip()
assert not tree.exists() and not git(root,'branch','--list',branch)
assert not git(root,'status','--porcelain=v1')
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','-b',branch,str(tree),base],cwd=root,check=True)
claim={'status':'CLAIMED_BEFORE_SOURCE_EDITS_WAIT_SYNC','owner':'Codex01a16a93 / handoff_audit / win-naji','branch':branch,'base':base,'worktree':str(tree),'scope':scope,'preimages':{p:hashlib.sha256((tree/p).read_bytes()).hexdigest() if (tree/p).exists() else None for p in scope},'canonical_cache_and_memory_owner':str(root),'source_release_requires_sync':True}
out=cache/'h4-execution/packs/kr12-proposal/claim-before-code.json';assert not out.exists();out.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
block='''
- 2026-10-24, Codex01a16a93 / handoff_audit / win-naji: CLAIM KR12 AGGREGATE INTEGRATION.
  Temporary review branch codex/p4-kr12-aggregate, base7c821ff47, worktree
  .claude/worktrees/codex-kr12-aggregate; originalCRYPTO owns cache/sharedmemory/synchronizer.
  Existing PR9 unfinished guard draft b63060b6 preserved/pushed before creating this branch.
  Disjoint exact12path ownership in h4-execution/packs/kr12-proposal/claim-before-code.json:
  risk_inputs/risk_aggregate/risk_book/risk_evaluate/risk_verify, trader/risk/inputs,
  new trader/risk/settlement and two ordinary KR12 tests, append-only three existing property
  files. No guard/manifest/architecturegrant/otheragent writes; extend claim before widening.
  Required PLAN KR12/P4AMD10 integration is missing, not accepted from existing KR1 kernels.
  Reuse existing settlement kernels unchanged, typed observed facts only, distinct aggregate
  versus venue USD flow accounting, no fabricated quote/index or relaxed owner/limit facts.
  Fourteen original KR12 mutations plus focused native checks/independent review required.
  Source implementation starts only after this published claim syncs. No completed H4 replay;
  root must explicitly assess changed producer impact before rebinding earlier proofs.
  Merge reviewed work into existing PR9 delivery; no extra duplicate delivery PR now. Completed
  verified PRs merge automatically under latest user rule; no router/LIVE authorization.
'''
message=cache/'kr12-claim-commit.txt';message.write_text('docs: claim missing KR12 aggregate integration with disjoint source ownership\n',encoding='utf-8')
records=[]
for current,currentbranch in [(tree,branch),(root,'claude/project-status-remaining-dd262f')]:
    assert git(current,'branch','--show-current')==currentbranch and not git(current,'status','--porcelain=v1')
    names=['docs/HANDOFF.md']
    if current==tree:
        assert (current/'AGENTS.md').read_bytes()==subprocess.check_output(['git','show',base+':AGENTS.md'],cwd=root)
        (current/'AGENTS.md').write_bytes((root/'AGENTS.md').read_bytes());names.append('AGENTS.md')
        answer=(root/'docs/spec/readme-answers.md').read_text(encoding='utf-8').split('## 2026-10-24 — Automatically merge completed, verified pull requests',1)[1]
        p=current/'docs/spec/readme-answers.md';text=p.read_text(encoding='utf-8')
        p.write_text(text+'\n## 2026-10-24 — Automatically merge completed, verified pull requests'+answer,encoding='utf-8',newline='\n');names.append('docs/spec/readme-answers.md')
    p=current/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8');marker=next(l for l in text.splitlines() if l.startswith('## Now ('))+'\n'
    assert 'CLAIM KR12 AGGREGATE INTEGRATION' not in text
    text=text.replace(marker,marker+block,1)
    text+='\n| P4 KR12 aggregate integration | Codex01a16a93 / handoff_audit / win-naji; codex/p4-kr12-aggregate | CLAIMED12paths; published claim/sync before source writes; 14originalmutations, focusednative/review and PR9 integration pending. |\n'
    p.write_text(text,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--',*names],cwd=current,check=True)
    assert set(git(current,'diff','--cached','--name-only').splitlines())==set(names)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=current,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','push','-u','origin',currentbranch],cwd=current,check=True)
    records.append({'branch':currentbranch,'head':git(current,'rev-parse','HEAD')})
out=cache/'h4-execution/packs/kr12-proposal/claim-publication.json';out.write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text=memory.read_text(encoding='utf-8');memory.write_text(text+'\n2026-10-24 KR12 missingintegration CLAIMED exact12paths by handoff_audit / Codex01a16a93 / win-naji\non temporary codex/p4-kr12-aggregate from7c821ff47 afterPR9guarddraftb630 preserved. Canonical.cache\nand sameClaude memory only. No newduplicatePR; deliverreviewedbranch intoPR9. claim-before-code\nand publication in h4-execution/packs/kr12-proposal; sourcewriter waitsforactualsync.\n',encoding='utf-8',newline='\n')
print(json.dumps({'claims':records,'scope':scope,'source_release':'WAIT_SYNC'}),flush=True)
