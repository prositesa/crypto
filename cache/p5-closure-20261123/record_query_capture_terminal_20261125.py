from pathlib import Path
from datetime import datetime, timezone
import importlib.util
import json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO'); A=C/'.cache/integration/p5-continuity-20261124'
BEFORE='8802848a361f8a4fde7083e9a4335966c65c6ab2'; H='59a039a5976ee72dd6b93c0a6d474bbe8cbb4f99'

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path); value=importlib.util.module_from_spec(spec); spec.loader.exec_module(value); return value

g=module('pair_terminal_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py'); c=module('pair_terminal_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BEFORE and not g.git(R,'status','--porcelain')
records={}
for suffix in ('NEW4','B','NB'):
    label='DIAG-P5-PAIR-59a039-'+suffix; area=A/'writer-cost-baseline'/label
    receipt=json.loads((C/'.cache/integration/receipts'/(label+'.json')).read_text()); assert receipt['state']=='TERMINAL' and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert json.loads((area/'cleanup.json').read_text())['removed']
    summary=json.loads((area/'terminal-summary.json').read_text()); assert summary['head']==H; step=summary['steps']['pytest-B']
    records[suffix]=dict(label=label,exit=receipt['exit'],archive_sha256=json.loads((area/'archive.json').read_text())['sha256'],outcomes=step['report']['outcomes'],runner_seconds=step['seconds'],failures=step['report']['failures'],owned_frozen_removed=True)
    if suffix!='NEW4':
        measured=json.loads((area/'after-measured.json').read_text()); pre=measured['protection_prelude']; assert pre['physical_drops']==0
        records[suffix].update(async_spans=pre['async_spans'],physical_calls=pre['physical_calls'],physical_drops=0,errors=measured['errors'])
assert records['NEW4']['outcomes']=={'passed':4} and records['B']['outcomes']==records['NB']['outcomes']=={'failed':1}
pubs_b=[r for r in records['B']['physical_calls'] if r.get('physical_read_method')=='_publish_native_protection_checkpoint']; pubs_nb=[r for r in records['NB']['physical_calls'] if r.get('physical_read_method')=='_publish_native_protection_checkpoint']
assert len(pubs_b)==5 and all(not r['async_run_raised'] for r in pubs_b[:4]) and pubs_b[-1]['async_run_raised']
assert len(pubs_nb)==2 and not pubs_nb[0]['async_run_raised'] and pubs_nb[1]['async_run_raised']
load_area=A/'native-load-observations/DIAG-P5-PAIR-59a039-NB'; load=[json.loads(p.read_text()) for p in load_area.iterdir() if p.suffix=='.json' and p.name[:3].isdigit()]; assert len(load)==1 and load[0]['status']=='TIMEOUT_INCOMPLETE' and load[0]['exit'] is None
sync_path=A/'sync-observed-capture-claim-20261125/progress.json'; sync=json.loads(sync_path.read_text()); assert sync['state']=='COMPLETE' and sync['attempt']==5
out=A/'query-capture-terminal-20261125'; out.mkdir(exist_ok=False); (out/'results.json').write_text(json.dumps(dict(head=H,records=records,all_terminal_archived_owned_cleanup=True,native_load=dict(complete=False,successful_samples=0,samples=load,attribution='UNKNOWN'),phase_acceptance=False),indent=2)+'\n')
msg=('Current59a combined original diagnostics all TERMINAL/archived/owned frozen+remote cleanup. NEW4 genuine source/foreign-commit/rollback controls GREEN4/100.70s pytest/102.8runner/archive8314f794. Fill x86 RED1/28.42s pytest/30.5runner/archive009f8a28:30 physical calls/drops0, first4checkpoint publications complete; fifth now fails physical deadline during post-FULL replay consume_checkpoint→check_checkpoint→protection_origin history scan, rather than the earlier missing QUERY refusal. This is progress past that prior error, not proof later-QUERY completion or protection success. Native RED1/98.42s pytest/102.8runner/archive2a20a05d:11calls/drops0, first checkpoint publication now completes (2.030742497s wall/1.616844569CPU); second fails replay_primary_effects→complete_effect_replay→require_full budget. Observed native commit1.178589s/origin1.266363s/trade5.056011s; no isolated savings/load attribution. Current checkpoint publication and replay/history verification are real remaining cost. Root next Core CACHE source repair claim paper.py/paper_protection.py: reduce repeated same-job historical verification using already validated physical prefix/original owned-FULL machinery ONLY with exact source/foreign-write/rollback/currentness proof; no new authority cache, skipped validation or deadline lift. Any broader path/design change needs Root ACK before writing. All current38B/A6, prior broader debt/full phase exits/mutations/final qualifying merged-tree review/merge/release/deploy OPEN. Load firstSSH Timeout25/0success is INCOMPLETE, no absence/causal claim. Normal sync91159 succeeded attempt5, main5330236c/up2623/down0/conflicts0, still refused161860deletions/drift5; no full alignment/deploy claim.')
replacements={
'- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current59a NEW4 GREEN4; Fill x86/native remain deadlineRED after further progress. All archived/cleaned. Next measured checkpoint replay/history repair, all18/merge/release/deploy OPEN.\n',
'- **P5-SYSTEM-SOURCE-REUSE-CURRENT-':'- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Current59a genuine four source/foreign-commit/rollback controls boundedGREEN4/archive8314f794, allowned cleanup. Retain unchanged evidence; no native/phase acceptance credit.\n',
'- **Current P5 source:**':'- **Current P5 source:** '+msg+'\n',
'| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / win-naji | Current59a NEW4GREEN4; x86/native Fill still deadlineRED in checkpoint replay/history. Allterminal/archived/cleaned; next bounded Store repair claimed, all18OPEN. |\n',
'| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Current59a first native checkpoint now completes; second hits replay budget. X865th checkpoint now post-FULL history deadline; prior QUERY refusal not repeated. Real5s6s held; protection not passed. |\n',
'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |':'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / win-naji; Core CACHE author | Claim ONLY paper.py/paper_protection.py measured repeated checkpoint same-job replay/history repair with existing validated prefix/own-FULL machinery and exact foreign-write/rollback/currentness proof. No new authority cache, skip or deadline lift. Broader path/design needs Root ACK before write. |\n',
'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |':'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / win-naji | Current PFS recapture removal actual NEW4 boundedGREEN4; native observed commit1.17859s measured, not isolated saving. Author lease returned; no remaining Source code lease or runtime. |\n',
}
p=R/'docs/HANDOFF.md'; raw=p.read_bytes(); rows=raw.decode('utf-8').splitlines(keepends=True)
for prefix,replacement in replacements.items():
    index,=[i for i,row in enumerate(rows) if row.startswith(prefix)]; rows[index]=replacement
assert p.read_bytes()==raw; p.write_text(''.join(rows),encoding='utf-8',newline='\n')
p=R/'docs/evidence/phase-5/report.md'; rows=p.read_text().splitlines(keepends=True); index,=[i for i,row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]; rows[index]='Current checkpoint (2026-11-24): '+msg+'\n'; p.write_text(''.join(rows),newline='\n')
c.pipeline(R,'docs: retain genuine repair results and claim checkpoint replay cost',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=BEFORE)
head=g.git(R,'rev-parse','HEAD'); p=A/'current-v7.json'; value=json.loads(p.read_text()); assert value['p5_root_head']==BEFORE
value.update(p5_root_head=head,p5_live_runtime_jobs=0,p5_query_capture_terminal=dict(head=H,results=str(out/'results.json'),all_terminal_archived_owned_cleanup=True,protection_x86_native='RED',primary_controls='GREEN4'),p5_result_sync=dict(session=91159,progress_path=str(sync_path),snapshot=sync,full_alignment_or_deployment=False),updated_utc=datetime.now(timezone.utc).isoformat(),next='Core CACHE paper.py/paper_protection.py measured checkpoint same-job history/replay repair with real original prefix checks; Root coordinates design. No new cache/deadline/validation skip. All18OPEN.')
value['p5_query_capture_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP',sessions={},observed_receipt_states={s:'TERMINAL' for s in records},receipts=records); value['p5_current_diagnostics']['all_terminal']=True
p.write_text(json.dumps(value,indent=2)+'\n'); (C/'.cache/p5-closure-20261123'/Path(__file__).name).write_bytes(Path(__file__).read_bytes()); print(json.dumps(dict(head=head,source=H,runtime_jobs=0,phase_acceptance=False)))
