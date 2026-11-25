from pathlib import Path
from datetime import datetime, timezone
import importlib.util
import json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO'); A=C/'.cache/integration/p5-continuity-20261124'
BEFORE='3f5933ff63d54a713b3590c970a5cb68fcd99284'; H='76bcee2c7f081e849f8bc66247e1505c9fa92fee'
def module(name,path):
    s=importlib.util.spec_from_file_location(name,path); v=importlib.util.module_from_spec(s); s.loader.exec_module(v); return v
g=module('own_terminal_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py'); c=module('own_terminal_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BEFORE and not g.git(R,'status','--porcelain')
records={}
for suffix in ('B','NB'):
    label='DIAG-P5-OWN-76bcee-'+suffix; area=A/'writer-cost-baseline'/label
    receipt=json.loads((C/'.cache/integration/receipts'/(label+'.json')).read_text()); assert receipt['state']=='TERMINAL' and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert json.loads((area/'cleanup.json').read_text())['removed']
    summary=json.loads((area/'terminal-summary.json').read_text()); assert summary['head']==H; step=summary['steps']['pytest-B']; measured=json.loads((area/'after-measured.json').read_text()); pre=measured['protection_prelude']; assert pre['physical_drops']==0
    records[suffix]=dict(label=label,exit=receipt['exit'],archive_sha256=json.loads((area/'archive.json').read_text())['sha256'],outcomes=step['report']['outcomes'],runner_seconds=step['seconds'],failures=step['report']['failures'],owned_frozen_removed=True,async_spans=pre['async_spans'],physical_calls=pre['physical_calls'],physical_drops=0,errors=measured['errors'])
pub_b=[x for x in records['B']['physical_calls'] if x.get('physical_read_method')=='_publish_native_protection_checkpoint']; pub_nb=[x for x in records['NB']['physical_calls'] if x.get('physical_read_method')=='_publish_native_protection_checkpoint']
assert len(pub_b)==5 and all(not x['async_run_raised'] for x in pub_b) and not records['B']['errors']
assert records['B']['failures'][0]['fingerprint']=='22571c2bb96fe43beeaf34dfec5a8e2c5a3f38af84e60a312a29e97b11224e79'
assert len(pub_nb)==2 and not pub_nb[0]['async_run_raised'] and pub_nb[1]['async_run_raised']
out=A/'checkpoint-own-full-terminal-20261125'; out.mkdir(exist_ok=False); (out/'results.json').write_text(json.dumps(dict(head=H,records=records,all_terminal_archived_owned_cleanup=True,phase_acceptance=False),indent=2)+'\n')
msg=('Current76b own-FULL v2 original Fill diagnostics TERMINAL/archived/owned freeze+remote cleanup, both RED. X8629.90s pytest/32.3runner/archiveee51d48c:30calls/drops0, all5checkpoint publications complete, no guard exception; trade reception4.864223s/protect4.596538s. It now reaches a different real assertion at test_native_paper_market_delivery1514: pending_primary_effects still contains PROTECT_FILL after the protection return. This is NOT whole protection/normal-cover acceptance and no assertion is weakened. Native99.31s pytest/103.9runner/archivea705172e:11calls/drops0, firstPUB completes1.397724s wall/1.157613CPU; secondPUB deadline in check_checkpoint→_protection_origin_at scan. Commit1.448263s/origin1.219145s/trade5.012752s; no isolated savings. Root next disjoint CACHE claims: Core paper.py/paper_protection.py substantial historical lookup/replay algorithm repair with exact validated-prefix/foreign/rollback/source-order proof, no blanket skip/filter or authority cache; SourceReuse paper_financial_source.py actual protection/mixed-effect debt lifecycle repair, preserving whole debt/actual causal QUERY/physical proof and original ACK/entry boundaries. No raw-debt masking/filtering, fake/partial completion, changed assertion or deadline lift. Extra paths/design require Root ACK. Prior59aGREEN4 held source-bound; current35B/prior38B6A/broader gates/mutations/final merged-tree qualification/review/merge/release/deploy/all18 OPEN. Read-only successful before cat load2.23/2.23/2.13 is context only; no during/peak/causal attribution. Three-doc merge proposal prepared/preserved, not applied.')
replacements={
'- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current76 x86 passes prior deadline but reaches unresolved PROTECT_FILL debt assertion; native still history-scan deadline. Both archived/cleaned. Disjoint lifecycle+history repairs claimed; all18OPEN.\n',
'- **Current P5 source:**':'- **Current P5 source:** '+msg+'\n',
'| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / win-naji | Current76 x86 new unresolved-PROTECT-debt assertion; native history deadline. Allterminal/archived/cleaned; Core Store history + SourceReuse lifecycle disjoint claims. All18OPEN. |\n',
'| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | X86 actual trade4.864223s/all5PUB complete but later pending PROTECT_FILL assertion fails; native secondPUB historical scan deadline. No whole/normal-cover pass. |\n',
'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |':'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / win-naji; Core CACHE author | Claim ONLY paper.py/paper_protection.py substantial repeated historical lookup/replay algorithm repair from actual76native secondPUB origin-scan deadline. Preserve complete physical prefix validation/currentness/foreign/rollback; no speculative small codec cache, blanket filter/skip, authority cache or deadline lift. Root design ACK before adoption; extra paths need ACK. |\n',
'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |':'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / win-naji; SourceReuse CACHE author | Claim ONLY paper_financial_source.py actual mixed-effect protection/QUERY lifecycle repair for current x86 real pending-PROTECT assertion after successful5PUB. Preserve whole debt, real causal proof, original cursor/ACK/entry boundary, no raw-debt masking/partial completion/assertion weakening/deadline lift. Exact product contract/design before fix; extra paths need Root ACK. |\n',
}
p=R/'docs/HANDOFF.md'; raw=p.read_bytes(); rows=raw.decode().splitlines(keepends=True)
for prefix,text in replacements.items():
    i,=[i for i,line in enumerate(rows) if line.startswith(prefix)]; rows[i]=text
assert p.read_bytes()==raw; p.write_text(''.join(rows),newline='\n')
p=R/'docs/evidence/phase-5/report.md'; rows=p.read_text().splitlines(keepends=True); i,=[i for i,line in enumerate(rows) if line.startswith('Current checkpoint (2026-11-24):')]; rows[i]='Current checkpoint (2026-11-24): '+msg+'\n'; p.write_text(''.join(rows),newline='\n')
c.pipeline(R,'docs: retain protection progress and claim remaining lifecycle and history repairs',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=BEFORE)
head=g.git(R,'rev-parse','HEAD'); p=A/'current-v7.json'; v=json.loads(p.read_text()); assert v['p5_root_head']==BEFORE
v.update(p5_root_head=head,p5_live_runtime_jobs=0,p5_checkpoint_own_full_terminal=dict(head=H,results=str(out/'results.json'),all_terminal_archived_owned_cleanup=True,x86='RED_NEW_PENDING_PROTECT_ASSERTION',native='RED_ORIGIN_SCAN_DEADLINE'),p5_followup_claims=dict(core=['src/trader/store/repos/paper.py','src/trader/store/repos/paper_protection.py'],source_reuse=['src/trader/sys/service/paper_financial_source.py'],state='CLAIMED_CACHE_REPAIRS'),updated_utc=datetime.now(timezone.utc).isoformat(),next='Disjoint actual debt lifecycle and historical lookup/replay repairs under exact source contracts; no masking/partial ACK/cache/deadline lift. All18OPEN.')
v['p5_checkpoint_own_full_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP',sessions={},receipts={k:{x:r[x] for x in ('label','exit','archive_sha256','outcomes','runner_seconds','failures','owned_frozen_removed')} for k,r in records.items()}); v['p5_current_diagnostics']['all_terminal']=True; p.write_text(json.dumps(v,indent=2)+'\n')
(C/'.cache/p5-closure-20261123'/Path(__file__).name).write_bytes(Path(__file__).read_bytes()); print(json.dumps(dict(head=head,source=H,test_jobs=0,phase_acceptance=False)))
