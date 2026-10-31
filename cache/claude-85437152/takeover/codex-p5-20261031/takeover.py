from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/project-status-remaining-dd262f'
P6=ROOT/'.claude/worktrees/wf_9d669769-6a3-9'
HERE=Path(__file__).resolve().parent
MEM=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(w,*a):return subprocess.check_output(['git',*a],cwd=w,encoding='utf-8').strip()
assert git(WORK,'branch','--show-current')=='claude/p5-e17-compose'
assert git(WORK,'rev-parse','HEAD')=='694f9bfd458ea34c5f42bd615280fe958283385d'
assert not git(WORK,'status','--porcelain')
assert git(ROOT,'branch','--show-current')=='main' and not git(ROOT,'status','--porcelain')
names=git(WORK,'diff','--name-only','HEAD^','HEAD').splitlines()
assert set(names)=={'src/trader/admin/api/api.py','src/trader/store/audit_db.py','src/trader/sys/service/admin_wiring.py','tests/unit/service/test_admin_api.py','tests/unit/service/test_admin_wiring.py'}
plans={name:sha(ROOT/'.cache'/name/'PLAN.md') for name in ('p5-design','si-design','linux-design','mv-design','fv-design')}
gate=WORK/'.cache/linux-gate/adhoc/run-0184/summary.json'
reported=json.loads(gate.read_text(encoding='utf-8'))
assert reported['verdict']=='GREEN' and reported['steps']['pytest-B']['report']['outcomes']=={'passed':2262}
claim=dict(format='p5.claude-85437152-explicit-user-takeover.v1',owner='ROOT Codex01a187fc / win-naji',previous_owner='Claude85437152; stopped as explicitly confirmed by human',user_date='2026-10-31',user_decisions=['Take over unfinished Phase5 from Claude through full closure, then complete Phase6 fully.','Subsequent explicit steering: work on Phase5 andPhase6 in parallel.'],effective_order='Independent P5/P6 work parallel with disjoint leases; full closure of5 and6 remains required, then preserved7 then8. No transfer of9-20 or waiver of user-only acts/gates.',plans_sha256=plans,effective_amendments='P5 AMENDMENT5 keyless Core/SafeBox IO custody; P5 AMD4/FV named cross-plan ownership; LinuxAMENDMENT6; SI6A; Q-SI3-1/A3 retained Linux vault until SI9; latest user parallel5/6 ownership. No Core exchange writes.',source_pr76='694f9bfd458ea34c5f42bd615280fe958283385d',source_main=git(ROOT,'rev-parse','HEAD'),source_p6=git(P6,'rev-parse','HEAD'),existing_pr='https://github.com/prositesa/crypto/pull/76',code_before={n:sha(WORK/n) for n in names},worktrees_clean=True,last_claude_step='StoreControlAudit/AuthorityAudit using real core.db WriterThread; uid-n actor fixes AuthorityState rejection. Last assistant messages read safely; no transcript content copied.',reported_check=dict(path=str(gate),sha256=sha(gate),passed=2262,head=reported['head'],source_binding='UNRESOLVED: old receipt says head unknown; no full current acceptance borrowed. Preserve result; qualify exact identity before claiming current pass.'),next='Qualify existing PR76 audit-only goal using saved checks/source identity and meaningful affected/authoritative/router checks + review; continue E17 Store reads then real service composition/account.subscribe and named portal integration. SI9 follows E17; other current P5 open debts/exit report preserved.',parallel_leases='Parent P5 admin/store/service files; SAME running P6 code author only runtime.py + new status_cancel_cleanup_lifetime test, cache-only e8e50a50. No concurrent app.py/admin_wiring.py edit. Parent owns gates/git/merge/deploy; one integrated review per substantive PR.',sync='Start sync22675 and status24577 returned LOCK_BUSY; existing publisher retained, no unlock/deletion override. Ordinary branch/source pushes continue; mirror completion not claimed.',phase5_closed=False,phase6_closed=False)
path=HERE/'CLAIM.json';assert not path.exists();path.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
for n in names:
    p=HERE/'before'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((WORK/n).read_bytes())
for name in ('AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'):
    p=HERE/'before'/'canonical'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/name).read_bytes())
pin=sha(path)
decision='''

## 2026-10-31 — Codex takes Phase5 from stopped Claude; parallel Phase5 andPhase6

The user says Claude has stopped and explicitly transfers his unfinished Phase5 to
Codex01a187fc through complete closure, continuing from Claude's last task, then asks
to finish Phase6 completely. His next instruction is «اشتغل بالتوازي عليهم».
Codex therefore owns both5 and6 and progresses their independent work in parallel,
using the SAME existing branches/PRs, preserved edits/checks and shared memory.
The current Phase5 continuation is PR76/claude/p5-e17-compose after Claude's saved
audit ports and actor repair; continue E17 reads/composition before SI9. Parallel
work has disjoint file leases; dependencies still gate final acceptance. Full scope,
authoritative x86/router checks, mutations, independent integrated review, verified
merges, required release/deployment and formal acceptance remain required for each
phase. Saved7/8 wait until5/6 are complete;9-20 ownership is not transferred here.
No LIVE, paid request, credential access or user-only RouterOS/sign-in act is added.
'''
answers=(ROOT/'docs/spec/readme-answers.md').read_text(encoding='utf-8')
assert 'Codex takes Phase5 from stopped Claude; parallel Phase5 andPhase6' not in answers
answers=answers.rstrip()+'\n'+decision
agents=(ROOT/'AGENTS.md').read_text(encoding='utf-8')
a=agents.index('- Order (user 2026-10-29:');b=agents.index('- Kimi Code helps',a)
agents=agents[:a]+'''- Current ownership/order (user 2026-10-31): Claude has stopped; Codex (session
  01a187fc) takes over his SAME unfinished Phase5 through full closure. The user then
  explicitly asks «اشتغل بالتوازي عليهم»: independent Phase5 andPhase6 work runs in
  parallel with disjoint file ownership. Dependencies and all phase acceptance gates
  remain; complete5 and6 fully before continuing the saved7, then8 work.
- Phase5: Codex01a187fc, successor to Claude85437152. Continue existing PR76 and its
  branch/evidence; E17 reads/service composition follow the saved audit-port slice,
  then SI9 under the existing E17-before-SI9 decision. No completed checks are replayed
  without a changed input, failure or concrete unresolved concern.
- Phase6, then7, then8: Codex01a187fc. Phase6 runs alongside5 now; temporary task
  worktrees retain the canonical CRYPTO coordination/cache/memory owner. Each source
  file has one current lease; integrate, gate, review, merge, release and deploy with
  exact source identity. Preserved7/8 remain deferred until5/6 are fully complete.
'''+agents[b:]
handoff=(ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8')
lines=handoff.splitlines()
current='- **Phase5 CURRENT FULL CLOSURE (ROOT Codex01a187fc / win-naji; user takeover2026-10-31):** ACTIVE successor to stoppedClaude85437152, exactexistingPR76/claude-p5-e17-compose694f9bfd4, clean/current5codefiles preserved; claim'+pin+'. Savedlaststep auditports overrealcore.db+uid-n actor repair, reported2262PASS/adhoc0184; oldreceipt headunknown so exactsourcebinding remainsOPEN/no inventedwholegate. E17slices1-4 alreadyVERIFIEDMERGEDPR74/main684e; no replaywithoutnewinput/failure/concern. NEXT qualify/finish audit-onlyPR76 then E17Store reads, actualAdminPorts/AuthorityState/ControlDesk/recon/engine servicecomposition+account.subscribe; E17portal buttons dependonP6. ThenSI9/image/vaultinit-import-restore/confirmedexport/DBsequence/RouterOSkit/rollback underexistingpreconditionsP0/E24/userV0-V8/Q25default. RemainingP5scope includes namedmergedPRintegrationdebts (E12/protection dispatch/SystemLedger/E14/MV/SI6/SI7/recon/PAPER-S9/H1 ledgergrowth), E18PAPERintake, MV20-24/Kraken/Fakevenues, SI8page, E19crashcampaigns, H1-H5, V/fullx86+router/container/mutations, release/deploy/useracceptance. Verifyolddebt againstactualmergedsource beforeworking; no inferencefromhistoricalNOTSTARTEDmaps. P5+P6 nowparallel byexplicitlatestuserdecision, disjointleases; parentP5admin/store/service, codeauthorP6runtime-onlye8e50a50/cacheonly. Sameexistingmemory/branches/evidence, no9-20takeover/LIVE/paid/secrets/user-onlyacts. Startsync/statusLOCK_BUSY existingpublisher retained, cachemirrorcompletionnotclaimed.'
# Replace only the previous owner's latest P5 entry; preserve the open integration
# lists of the legacy handover until their actual source disposition is recorded.
at=next(i for i,x in enumerate(lines) if x.startswith('- **Claude 85437152 (2026-10-31 ~19:40):'))
lines[at]=current
row=next(i for i,x in enumerate(lines) if x.startswith('| Phase 5 full closure |'))
lines[row]='| Phase 5 full closure | ROOT Codex01a187fc / win-naji; explicit user successor to stoppedClaude85437152,2026-10-31 | ACTIVE parallelwith6; continueSAMEPR76/694f9bfd4 auditports andsaved2262pass/sourceidentity debt. NEXT qualify/finishauditgoal, E17reads/composition/account.subscribe, thenSI9 andallnamedscope/gates/review/release/deploy/useracceptance. Claim'+pin[:16]+'. No fullphasepass. |'
lines.insert(row+1,'| P5 E17 audit ports and service composition | ROOT Codex01a187fc / win-naji; samePR76/claude-p5-e17-compose | CLAIMED beforecontinuation; fiveexistingaudit/actor/testfiles held; saved2262GREEN/headunknown receipt preserved. Parentownsadmin/store/service; P6authorruntime-onlydisjoint. NEXT exact-sourcequalification/review/router andE17Store reads+composition. No Sourcechange yet. |')
for i,x in enumerate(lines):
    if x.startswith('| P6 Phase5 authority producer dependencies |'):
        lines[i]=x.replace('ROOT integration / Claude85437152 Phase5 owner','ROOT01a187fc ownsPhase5+6; Claude85437152 predecessor').replace('No Phase5takeover/Gateedits.','ExplicitPhase5takeover2026-10-31; noGateweakening.')
    if x.startswith('- 2026-10-30 (ROOT '):
        lines[i]=x+' Latestuser2026-10-31 transfers5fromstoppedClaude toROOT; independent5/6runparallel withdisjointleases. P5currentPR76/694f auditports, nextE17reads/composition thenSI9; full5/6OPEN.'
    if x.startswith(('- **P6 ','- **Phase 6 CURRENT')):
        for obsolete in ('NoPhase5takeover/','noClaude5 takeover/','no5takeover/','No Phase5takeover/'):
            lines[i]=lines[i].replace(obsolete,'LatestuserPhase5ROOTtakeover/parallel5+6; ')
    if x.startswith('  - OWNERS (user decisions,'):
        lines[i]='  - CURRENT OWNERS (latestuser2026-10-31): ROOTCodex01a187fc succeedsstoppedClaude85437152 onPhase5 andownsPhase6; independent5/6workrunsparallelwithdisjointleases. Preserved7then8followfull5/6closure;9-20nottransferred. Existingbranches/PRs/evidenceandallgates/user-onlyacts remain.'
handoff='\n'.join(lines)+'\n'
for name,text in [('AGENTS.md',agents),('docs/HANDOFF.md',handoff),('docs/spec/readme-answers.md',answers)]:
    (WORK/name).write_text(text,encoding='utf-8',newline='\n')
for a in (['git','add','AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'],['git','commit','-m','docs: transfer Phase5 to Codex and run Phase5/6 in parallel'],['git','push','origin','claude/p5-e17-compose']):subprocess.run(a,cwd=WORK,check=True)
claim_commit=git(WORK,'rev-parse','HEAD')
# Coordination-only copy: no P5 product code goes to main here.
assert not git(ROOT,'status','--porcelain')
for name in ('AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'):
    assert (ROOT/name).read_bytes()==(HERE/'before/canonical'/name).read_bytes()
    (ROOT/name).write_bytes((WORK/name).read_bytes())
for a in (['git','add','AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'],['git','commit','-m','docs: record Phase5 takeover and parallel Phase5/6 ownership'],['git','push','origin','main']):subprocess.run(a,cwd=ROOT,check=True)
# Update only current ownership in the parallel P6 branch as well; keep its exact
# source-specific current-entry names and every product file unchanged.
assert not git(P6,'status','--porcelain')
ps=(P6/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
at=next(i for i,x in enumerate(ps) if x.startswith('- **Claude 85437152 (2026-10-31 ~19:40):'))
ps[at]=current
for prefix in ('| Phase 5 full closure |','| P5 E17 audit ports and service composition |','| P6 Phase5 authority producer dependencies |'):
    value=next(x for x in lines if x.startswith(prefix));indexes=[i for i,x in enumerate(ps) if x.startswith(prefix)]
    assert len(indexes)<=1
    if indexes:ps[indexes[0]]=value
    else:ps.insert(next(i for i,x in enumerate(ps) if x.startswith('| Phase 5 full closure |'))+1,value)
for i,x in enumerate(ps):
    if x.startswith(('- **P6 ','- **Phase 6 CURRENT')):
        for obsolete in ('NoPhase5takeover/','noClaude5 takeover/','no5takeover/','No Phase5takeover/'):
            ps[i]=ps[i].replace(obsolete,'LatestuserPhase5ROOTtakeover/parallel5+6; ')
    if x.startswith('- 2026-10-30 (ROOT '):ps[i]=x+' Latestuser2026-10-31 ROOTowns5+6parallel; P5PR76auditports→E17reads/composition→SI9. BothfullphasesOPEN.'
    if x.startswith('  - OWNERS (user decisions,'):ps[i]=next(t for t in lines if t.startswith('  - CURRENT OWNERS (latestuser2026-10-31):'))
(P6/'docs/HANDOFF.md').write_text('\n'.join(ps)+'\n',encoding='utf-8',newline='\n')
for name in ('AGENTS.md','docs/spec/readme-answers.md'):(P6/name).write_bytes((ROOT/name).read_bytes())
for a in (['git','add','AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'],['git','commit','-m','docs(p6): coordinate explicit Phase5 takeover and parallel file leases'],['git','push','origin','claude/p6-attestd-runkinds']):subprocess.run(a,cwd=P6,check=True)
p=MEM/'MEMORY.md';text=p.read_text(encoding='utf-8');old=next(x for x in text.splitlines() if x.startswith('- 2026-10-30 latest priority:'))
text=text.replace(old,'- 2026-10-31 latest ownership: user transfers stoppedClaude85437152 Phase5 toROOTCodex01a187fc, continuingSAMEPR76/branch/work. His nextinstruction explicitly runs independent5/6 inparallel withdisjointfileleases. Fullyclose5/6, thenpreserved7then8. Samecanonicalmemory/GitHub/evidence; currentHANDOFF controls. No9-20transfer oracceptance/user-only waiver.')
p.write_text(text,encoding='utf-8',newline='\n')
p=MEM/'project_pr-workflow.md';text=p.read_text(encoding='utf-8');rows=text.splitlines();at=next(i for i,x in enumerate(rows) if x.startswith('CURRENT2026-10-30 user transfer:'))
rows[at]='CURRENT2026-10-30 user transfer: UPDATED2026-10-31 explicitstoppedClaude takeover: ROOT01a187fc owns5and6, workindependent5/6parallel; samePR76 auditports694f/claimcommit'+claim_commit+' andP6PR48/cancellatione8e50a50codeauthorRUNNING cacheonly. Allsavedchecks/evidence reusedonlyontheiractualsources; full5/6remainOPEN. LatestHANDOFF/AGENTS/readme-answers areauthoritative. Preserved7then8after5/6, no9-20transfer/user-onlywaiver.'
p.write_text('\n'.join(rows)+'\n',encoding='utf-8',newline='\n')
(HERE/'CLAIM-COMMIT.json').write_text(json.dumps({'claim_sha256':pin,'claim_commit':claim_commit,'canonical_commit':git(ROOT,'rev-parse','HEAD'),'source_code_unchanged':all(sha(WORK/n)==v for n,v in claim['code_before'].items())},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'claim':pin,'branch_claim_commit':claim_commit,'canonical':git(ROOT,'rev-parse','HEAD'),'phase5_closed':False,'phase6_closed':False}),flush=True)
