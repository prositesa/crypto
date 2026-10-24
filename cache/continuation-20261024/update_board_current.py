from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024'
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root,text=True,encoding='utf-8').strip()
assert git('branch','--show-current')=='claude/project-status-remaining-dd262f'
assert not git('status','--porcelain=v1')
p=base/'phase5-continuation/E1-ids/native/verification.json'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='5710a553f6312af04c52d7a9d786b2369033d1fd2ea3555c8a69421f726c1a8b'
peer=base/'phase5-continuation/E1-ids/kr4-source-review.json'
assert hashlib.sha256(peer.read_bytes()).hexdigest()=='9de9fe1f05c961867d0d435bfa5591cc3d8c78f7b2ac63ca777ac2d60029a082'
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: current board reconciliation, not repeated work.
  Correct stale CLAIMED/main-user-only text against actual saved delivery evidence. Quicklist
  H4/R9/residual234/R14/H3/KR6foundation is boundedDONE, mapping5f897dac; whole-phase acceptance
  is separate. No new proof executions or mutation credit from this documentation update.
  PR15 https://github.com/prositesa/crypto/pull/15 source74c0b891 actualLinux94PASS/0fail/error/skip,
  all1282pins unchanged; native5710a553f6312af04c52d7a9d786b2369033d1fd2ea3555c8a69421f726c1a8b,
  independentpeer9de9fe1f05c961867d0d435bfa5591cc3d8c78f7b2ac63ca777ac2d60029a082 closedissues[].
  Initial DockerTempINFRA executed0tests, retained0credit. This is IDsfoundation, notfullE1.
  PR14 sourcee1b4e89e exactfailednode nativeGREEN1/raw1eb4b35d266f2bc4661da71aafd40cb2bfe7de01ac5443cee07b44179aa3fc96;
  prior28retained, original7nowPASS. ActualstrictmutantM01 freshPASS/causalcallFAIL/restoredPASS;
  M02running andM03-M05pending, no blanketE0acceptance. ROOT will record finalunion beforegate.
  Phase4 actual36newproperties x10000 plus3qualifiedR14 =39/40; P37worker94629running.
  GateV1actualGREEN retained, V2ROOT75901running. No finalphaseverdict or merge before terminals.
  Phase6 currentpureSI6A8paths agenthandoff_audit RELEASED aftersync81927 EXIT0, missingruntime
  dependencies remain; boundedGrok145/corpus97/B6component70 preserved. No account/provider calls.
'''
states={
'Phase 6 B13 provider programming (Codex retained, Grok continuation)':'win-naji; Codex01a16a93 ROOT / mv14c_review / handoff_audit; SAME PR13 | Grok native145 + corpus97 + B6component70 PASS; priorCodex2327 retained. SI6A protocol/profile prep active; S09/realbackend/remainingproviders/fullPhase6 OPEN, accounts deferred.',
'B13 Grok (grok_cli) slice: spec, parsers, corpus':'win-naji; Codex01a16a93 successor to Kimi kimi-p6; SAME PR13 | Bounded source/corpus delivery native145+97 GREEN. S09 explicitly110/111; no fakecapture/waiver. Real attestd/IMAGE/toolobserver/fullacceptance remain OPEN.',
'P5 E0 independent guardrail preparation':'win-naji; Codex01a16a93 ROOT / kr4_review; PR14 | Corrected focused native28+1 GREEN, original321/7RED retained and7 repaired. Strict5actualmutants running; no E0/fullPhase5 acceptance.',
'H4 R9 economic depth equality witness041':'win-naji; Codex01a16a93 ROOT; PR9 | Focused delivery CLOSED: exact3 nativebaseline/041causal kill/restored3, current source applicability qualified. No new cases or proof replay.',
'P5 E1 deterministic IDs foundation':'win-naji; Codex01a16a93 ROOT / mv14c_review; PR15 | Exact3paths source74c0b891 actual94LinuxPASS/1282unchanged; static and independentpeer closed. E0integration/restE1/fullgate remain OPEN.',
'P4 whole-gate KR12 replay/schema repair':'win-naji; Codex01a16a93 / handoff_audit; PR9 | Focused repairedsource6d8 native53 GREEN incl typed optionalsettlement operands/import inventories. Final97e whole pair/property acceptance pending.',
'P4 actual property-count completion':'win-naji; Codex01a16a93 / handoff_audit; PR9 | Actual39/40 properties qualified at10000passing each (36new+3priorR14); P37running94629. Physicalbounds/oracles preserved, no dots credit.',
'P4 whole-gate guard package/import metadata':'win-naji; Codex01a16a93 / mv14c_review; PR9 | Focused4native controls GREEN; pureSettlementPool type/inertpackage/MANIFEST exact allowlist. Finalwhole-phase acceptance pending.',
'P4 whole-gate R8 pre-flow ledger ownership':'win-naji; Codex01a16a93 ROOT; PR9 | Focused18native controls GREEN; pure pre-flow delegator/61oldASTs exact, working limits unchanged. Finalwhole-phase acceptance pending.',
'P4 whole-gate catalog retry fixture diagnosis':'win-naji; Codex01a16a93 / kr4_review; PR9 | Focused7native controls GREEN on97e; isolatedcontract10s fixture plus unpatched PAPER/SIM controls preserved. No productdeadline change; finalgates pending.',
'Coherent phase4/venue integration review':'win-naji; Codex01a16a93 ROOT; PR9 | Bounded H3/R14/residual234/H4 repairs CLOSED; source97e V1 ledger-exactGREEN, V2/lastproperty/finalreport pending. Responsibleagent merges when allrequired evidence GREEN.',
'P4 chunk B (R8-R14, H1-H4, then the Phase 4 verifier; COIN-M collateral allowance in R8/R9)':'win-naji; Codex01a16a93 ROOT and disjoint reviewers, successor to stoppedClaude85437152 | SAME ACTIVE on PR9; oldPR4 externallymerged/superseded context preserved. Source97e finalpair/actualproperties then formalclose and agentmerge; do not redo boundedwork.'
}
p=root/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
assert 'current board reconciliation, not repeated work.' not in before
marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
after=before.replace(marker,marker+block,1)
for task,state in states.items():
 prefix=f'| {task} |'
 rows=[x for x in after.splitlines() if x.startswith(prefix)]
 assert len(rows)==1,task
 after=after.replace(rows[0],f'| {task} | {state} |',1)
assert p.read_text(encoding='utf-8')==before
p.write_text(after,encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: reconcile finished work and record native E1 identity proof'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','claude/project-status-remaining-dd262f'],cwd=root,check=True)
print(json.dumps({'head':git('rev-parse','HEAD'),'tracked_paths':['docs/HANDOFF.md'],'new_checks':0}),flush=True)
