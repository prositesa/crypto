from pathlib import Path
import hashlib
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration';cache=root/'.cache/continuation-20261024'
draft=cache/'phase4-report-proposal/report.md';assert hashlib.sha256(draft.read_bytes()).hexdigest()=='a152d45cc1077dff47877a7f0b7ffa8e1a3c5c36adc10d434bafc388bf8e478c'
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert not git('status','--porcelain=v1'),'do not overlap active source edits'
p=tree/'docs/evidence/phase-4/report.md';old=p.read_text(encoding='utf-8');text=draft.read_text(encoding='utf-8')
def limits(value):
    section=value.split('## Limit label and shipped values\n',1)[1]
    return section.split('\n## ',1)[0].strip()
assert limits(old)==limits(text)
edits={
'2026-10-24 review checkpoint: KR12 source `0691ca070` and R12 public-boundary repair\n`709822d407`.':'2026-10-24 review checkpoint: integrated source `a70bb5ec662869300df12c7ccb26ac5d44cfc024`\n(KR12 `0691ca070`, R12 boundary repair `709822d407`).',
'Accepted **first991** retains distinct, scoped mutation proofs on recorded snapshots.':'Accepted **first1005** retains distinct, scoped mutation proofs on recorded snapshots\n(root receipt `08504c291856909b146217f0ed161202fc059021c637bf12c1deb097aebaad7f`).',
'source files unchanged; fourteen independently reviewed mutation proposals await native proof.':'source files unchanged. All fourteen original KR12 mutations were caught at their real\nassertions: 41 fresh processes, 137 case executions, zero errors/skips, exact source/private\nrestoration; each complete payload is distinct and adds no own-mutation extra credit.',
'failures and 2 passes**; its repair\'s 13 native cases remain pending here. Existing property':'failures and 2 passes**; its repair passed **13 native cases**, with all 1275 files unchanged.\nExisting property',
'does not establish the first cause. A current-source post-repair public check and measured\nrequest weight below 40 remain open. Unprinted weight is UNKNOWN, not zero.':'does not establish the first cause. The actual integrated public check also exited 4, with\nno verdict/weight (119.4 s). One bounded diagnostic pinned this run to an unavailable native\ncorrected clock at `risk_wiring.py:202`, consumed by the history bootstrap. A legitimate\nnative refresh is being investigated; host-time fallback, age relaxation and exit remapping\nremain forbidden. Current public completion and measured weight below 40 remain open.\nUnprinted weight is UNKNOWN, not zero.',
'Evidence index: `.cache/continuation-20261024/phase4-report-proposal/claims.json` pins the\nsupporting receipts and keeps pending result fields empty for the lead to fill from actual\nterminal evidence. Plans, raw evidence and previous failures remain at their existing paths.':'Evidence index: `.cache/continuation-20261024/phase4-report-proposal/root-current-claims.json`.\nThe user cancelled per-slice peer-review blocking (readme-answers, 2026-10-24); completed\nreviews remain saved, and one final batch review must cover the integrated delivery before\nmerge. Plans, raw evidence and unsuccessful runs remain at their existing paths.'
}
for before,after in edits.items():assert text.count(before)==1,before;text=text.replace(before,after,1)
assert limits(old)==limits(text)
p.write_text(text,encoding='utf-8',newline='\n')
claims={'source_head':'a70bb5ec662869300df12c7ccb26ac5d44cfc024','report_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'accepted_h4':{'count':1005,'sha256':'08504c291856909b146217f0ed161202fc059021c637bf12c1deb097aebaad7f','full_acceptance':False},'kr12_native':84,'kr12_original_mutations':14,'r12_native_repaired':13,'current_public_check':{'exit':4,'verdict':None,'weight':None,'seconds':119.4,'result_sha256':'21b5e34471f65e34b804498509d3bca40e5d5596126d62952e733b86fffae7b6','diagnosed_current_run':'native corrected clock unavailable','diagnostic_sha256':'79ac09ce1ed79e9a6b8c7bad01dd9bb3711b9110d7343dd3124c55f3d02934a0'},'gateV1':'RUNNING','ARM':'RUNNING','thorough':'RUNNING','V2':None,'final_batch_review':None,'phase_acceptance':False,'no_limits_changed':True}
(cache/'phase4-report-proposal/root-current-claims.json').write_text(json.dumps(claims,indent=2)+'\n',encoding='utf-8')
h=tree/'docs/HANDOFF.md';content=h.read_text(encoding='utf-8');marker=next(l for l in content.splitlines() if l.startswith('## Now ('))+'\n'
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: first1005 CLOSED bounded receipts; publicclock blocker pinned.
  Rootaccepted14KR12 actual primary causal kills/32assertions,41PIDs/137caseexec, all1260
  source/private/backups restored. first100508504c291856909b146217f0ed161202fc059021c637bf12c1deb097aebaad7f;
  peerf9052e52, originalproposalsbadaliases0/ownextra0. Originalfirst991 unchanged.
  Actual A70publiccheck EXIT4/119.4s/noverdict/no metric, result21b5e344. One diagnostic
  79ac09ce pinsnativeclockNone atHubRiskInputs.now202 from_bootstrap_market424; NOT a
  reason to inventhostUTC/raiseclockage/normalize3. kr4_review owns existing3paths for
  legitimate native-refresh repair/new expiry regression; no freshnetworkretry withoutfix.
  A70gateV1/ARM/thorough3files running; exactlogs/process/result inP4-INTEGRATED-A70.
  Rootadopted accurate OPEN report, limitstable exact; currentclaims underphase4-report-proposal.
  LATEST shared userdecision readme895 cancels per-slice independent-review blocking:
  continue source work withoutpeerwait, retainreviewdebt for ONE finalbatch beforemerge.
  Existingcompletedreviewsremainvalid; no repeatedoldcampaigns. NEXT nativeclockrepair,
  final sourceimpact/batchreview/publicweight andrequiredexits. Still noPhase4acceptance.
'''
assert 'first1005 CLOSED bounded receipts; publicclock blocker pinned.' not in content
h.write_text(content.replace(marker,marker+block,1),encoding='utf-8',newline='\n')
names=['docs/evidence/phase-4/report.md','docs/HANDOFF.md'];subprocess.run(['git','-c','core.fsmonitor=false','add','--',*names],cwd=tree,check=True)
assert set(git('diff','--cached','--name-only').splitlines())==set(names)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: reconcile phase4 report with verified integration and public clock blocker'],cwd=tree,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/phase4-integration'],cwd=tree,check=True)
print(json.dumps({'head':git('rev-parse','HEAD'),'report_sha256':claims['report_sha256'],'phase_acceptance':False}),flush=True)
