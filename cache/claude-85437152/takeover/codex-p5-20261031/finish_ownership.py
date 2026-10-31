from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/project-status-remaining-dd262f';P6=ROOT/'.claude/worktrees/wf_9d669769-6a3-9'
HERE=Path(__file__).resolve().parent;MEM=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
def git(w,*a):return subprocess.check_output(['git',*a],cwd=w,encoding='utf-8').strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert git(ROOT,'rev-parse','HEAD')=='2eb76d6b756eae0959e8bb3302d54c8f8df47ece'
assert git(WORK,'rev-parse','HEAD')=='d569f5e8d8313f828dcd3cf1be5b2c6b5072d196'
assert git(P6,'rev-parse','HEAD')=='cc6a42427dc7248b3651089c888e0daf3fd00e81'
assert not git(P6,'status','--porcelain')
(HERE/'takeover-first-stop.json').write_text(json.dumps({'state':'OWNERSHIP_MAIN_AND_PR76_COMMITTED; P6_DOC_UPDATE_STOPPED','reason':'P6 HANDOFF has older17:30 E17 pointer, not19:40; no source touched. Resolve only current ownership from canonical verified latest.','PR76_claim_commit':git(WORK,'rev-parse','HEAD'),'main_coordination_commit':git(ROOT,'rev-parse','HEAD')},indent=2)+'\n',encoding='utf-8')
lines=(ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
ps=(P6/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
current=next(x for x in lines if x.startswith('- **Phase5 CURRENT FULL CLOSURE'))
at=next(i for i,x in enumerate(ps) if x.startswith('- **Claude 85437152') and 'E17 slices' in x)
ps[at]=current
for prefix in ('| Phase 5 full closure |','| P5 E17 audit ports and service composition |','| P6 Phase5 authority producer dependencies |'):
    value=next(x for x in lines if x.startswith(prefix));indexes=[i for i,x in enumerate(ps) if x.startswith(prefix)];assert len(indexes)<=1
    if indexes:ps[indexes[0]]=value
    else:ps.insert(next(i for i,x in enumerate(ps) if x.startswith('| Phase 5 full closure |'))+1,value)
for i,x in enumerate(ps):
    if x.startswith(('- **P6 ','- **Phase 6 CURRENT')):
        for old in ('NoPhase5takeover/','noClaude5 takeover/','no5takeover/','No Phase5takeover/'):
            ps[i]=ps[i].replace(old,'LatestuserPhase5ROOTtakeover/parallel5+6; ')
    if x.startswith('- 2026-10-30 (ROOT '):ps[i]=x+' Latestuser2026-10-31 ROOTowns5+6parallel; P5PR76auditports→E17reads/composition→SI9. BothfullphasesOPEN.'
    if x.startswith('  - OWNERS (user decisions,'):ps[i]=next(t for t in lines if t.startswith('  - CURRENT OWNERS (latestuser2026-10-31):'))
(P6/'docs/HANDOFF.md').write_text('\n'.join(ps)+'\n',encoding='utf-8',newline='\n')
for name in ('AGENTS.md','docs/spec/readme-answers.md'):(P6/name).write_bytes((ROOT/name).read_bytes())
for a in (['git','add','AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'],['git','commit','-m','docs(p6): coordinate Phase5 takeover and parallel leases'],['git','push','origin','claude/p6-attestd-runkinds']):subprocess.run(a,cwd=P6,check=True)
p=MEM/'MEMORY.md';text=p.read_text(encoding='utf-8');old=next(x for x in text.splitlines() if x.startswith('- 2026-10-30 latest priority:'))
text=text.replace(old,'- 2026-10-31 latest ownership: user transfers stoppedClaude85437152 Phase5 toROOTCodex01a187fc, continuingSAMEPR76/branch/work. His nextinstruction explicitly runs independent5/6 inparallel withdisjointfileleases. Fullyclose5/6, thenpreserved7then8. Samecanonicalmemory/GitHub/evidence; currentHANDOFF controls. No9-20transfer oracceptance/user-only waiver.')
p.write_text(text,encoding='utf-8',newline='\n')
p=MEM/'project_pr-workflow.md';rows=p.read_text(encoding='utf-8').splitlines();at=next(i for i,x in enumerate(rows) if x.startswith('CURRENT2026-10-30 user transfer:'))
rows[at]='CURRENT2026-10-30 user transfer: UPDATED2026-10-31 explicitstoppedClaude takeover: ROOT01a187fc owns5and6, independent5/6parallel; samePR76 auditports694f/claimcommitd569f5e8d andP6PR48/cancellatione8e50a50codeauthorRUNNING cacheonly. Savedchecks/evidence reusedonlyontheiractualsources; full5/6OPEN. LatestHANDOFF/AGENTS/readme-answers authoritative. Preserved7then8after5/6, no9-20transfer/user-onlywaiver.'
p.write_text('\n'.join(rows)+'\n',encoding='utf-8',newline='\n')
claim=json.loads((HERE/'CLAIM.json').read_text(encoding='utf-8'));assert all(sha(WORK/n)==v for n,v in claim['code_before'].items())
result={'claim_sha256':sha(HERE/'CLAIM.json'),'claim_commit':git(WORK,'rev-parse','HEAD'),'canonical_commit':git(ROOT,'rev-parse','HEAD'),'P6_doc_commit':git(P6,'rev-parse','HEAD'),'source_code_unchanged':True,'memory_existing_notes_updated':True}
(HERE/'CLAIM-COMMIT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result),flush=True)
