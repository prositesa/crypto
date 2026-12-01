"""Verify one actual selected DIAG, then use official archive/owned cleanup functions."""
import ast
import hashlib
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
CANON=Path(r'C:/Users/NSDAA/CRYPTO')
STAGING=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p10-l0-current-e4de')
manifest_path=ROOT/'mutation-manifest.json'
m=json.loads(manifest_path.read_text())
rows=[r for r in m['mutants'] if r['id']==sys.argv[1]]
assert len(rows)==1
row=rows[0]
source=Path(row['worktree'])
assert source.resolve().parent==ROOT.resolve() and source.resolve().is_relative_to((CANON/'.cache').resolve())
owner=json.loads((ROOT/'OWNER.json').read_text())
assert str(source) in owner['owned_worktrees']
label=row['actual_job']['label']
output=CANON/'.cache/integration/diagnostics'/label
meta=json.loads((output/'diagnostic.json').read_text())
process=json.loads((output/'diagnostic.process.json').read_text())
summaries=list((source/'.cache/linux-gate'/label).glob('run-*/summary.json'))
assert len(summaries)==1
summary_path=summaries[0]
summary_raw=summary_path.read_bytes()
summary=json.loads(summary_raw)
report=summary.get('steps',{}).get('pytest-B',{}).get('report',{})
assert process['terminal'] is True and process['exit']==1
assert meta['status']=='DIAGNOSTIC_NOT_QUALIFYING' and meta['exit']==1
assert meta['head']==meta['head_after']==row['commit']
assert meta['status_before']==meta['status_after']==[]
assert summary['head']==row['commit'] and summary['verdict']=='RED'
assert summary['machine']=='x86_64' and summary['python'].startswith('3.14.')
assert report['outcomes']=={'failed':1} and report['exit_status']==1
assert report['deselected']==0 and report['skips']=={} and report.get('skip_ids',{})=={}
failures=report['failures']
assert len(failures)==1 and failures[0]['id']==row['selector'] and failures[0]['kind']=='failed'
failure=failures[0]
lines='\n'.join(failure['lines'])
if row['id']=='finbert-late-audit':
    assert 'E   assert 0 == 1' in lines and '.late_observations' in lines
elif row['id']=='chronos-late-result':
    assert "ForecastStatus.EXPIRED" in lines and "ForecastStatus.LATE" in lines
    assert 'assert' in lines
else:
    raise AssertionError('unapproved diagnostic')
assert len(failure['fingerprint'])==64
raw_log=summary_path.parent/'pytest-B.log'
raw=raw_log.read_bytes()
assert row['selector'].encode() in raw
assert b'LINUX-GATE-RESULT ' in raw
spec=importlib.util.spec_from_file_location('p10_official_qualify',CANON/'_wf/claude-85437152/qualify.py')
assert spec is not None and spec.loader is not None
q=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=q
spec.loader.exec_module(q)
identity=q.receipt.ident(source)
assert identity['detached'] is True and identity['status_porcelain']==[]
assert identity['head']==row['commit'] and identity['tree']==row['tree']
if row.get('identity_before_run') is not None:
    assert q.receipt.unchanged(row['identity_before_run'],identity)
assert q.receipt.git(source,'rev-parse',row['branch']).stdout.strip()==row['commit']
actual_source=q.receipt.git(source,'show','HEAD:'+row['source_file']).stdout.encode('utf-8')
actual_test=q.receipt.git(source,'show','HEAD:'+row['test_file']).stdout.encode('utf-8')
assert hashlib.sha256(actual_source).hexdigest()==row['source_after_sha256']
assert hashlib.sha256(actual_test).hexdigest()==row['test_sha256_unchanged']
record={
 'schema':'p10.model-mutation-diagnostic-result.v1','status':'KILLED_EXPECTED_ASSERTION',
 'qualification':'DIAGNOSTIC_NOT_QUALIFYING','phase_accepted':False,
 'label':label,'target':'x86','source_commit':row['commit'],'source_tree':row['tree'],
 'source_file':row['source_file'],'source_sha256':row['source_after_sha256'],
 'test_file':row['test_file'],'test_sha256':row['test_sha256_unchanged'],
 'selector':row['selector'],'report':report,'actual_failure_fingerprint':failure['fingerprint'],
 'summary_sha256':hashlib.sha256(summary_raw).hexdigest(),
 'raw_log_member':'linux-gate/'+summary_path.parent.name+'/pytest-B.log',
 'raw_log_sha256':hashlib.sha256(raw).hexdigest(),
 'official_diagnostic_head_status_before_after_held':True,
 'post_terminal_cleanup_identity':identity,
 'ordinary_qualification_receipt':None,
 'control_association':m['selected_control_association'],
 'gate_findings_preserved':summary['findings'],
 'gate_floor_note':'The selected single mutation case failed. Zero passed triggers the ordinary1-pass floor too; the actual one-node assertion, not that floor or a tool refusal, proves this diagnostic kill.',
 'actual_runtime_assets_or_phase_claim':False,
}
(output/'mutation-result.json').write_text(json.dumps(record,indent=2)+'\n')
archive,archive_sha=q.archive_logs(output,source,label)
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None
    assert saved.read(record['raw_log_member'])==raw
    assert saved.read('linux-gate/'+summary_path.parent.name+'/summary.json')==summary_raw
    assert json.loads(saved.read('workflow/mutation-result.json'))==record
row.update(status='KILLED_EXPECTED_ASSERTION_ARCHIVED_CLEANUP_PENDING',actual_failure_fingerprint=failure['fingerprint'],archive=str(archive),archive_sha256=archive_sha,raw_log_member=record['raw_log_member'],raw_log_sha256=record['raw_log_sha256'],report=report,actual_job={**row['actual_job'],'state':'TERMINAL','exit':1,'qualification':'DIAGNOSTIC_NOT_QUALIFYING'},worktree_removed=False)
manifest_path.write_text(json.dumps(m,indent=2)+'\n')
# Exact owned, detached, unchanged, no nested worktrees/locks; official guards own removal.
q.cleanup(source,ROOT,STAGING,identity)
assert not source.exists()
assert q.receipt.git(CANON,'rev-parse',row['branch']).stdout.strip()==row['commit']
row.update(status='KILLED_EXPECTED_ASSERTION_ARCHIVED_CLEANED',worktree_removed=True,branch_ref_preserved=True)
all_done=all(r.get('worktree_removed') and r.get('status')=='KILLED_EXPECTED_ASSERTION_ARCHIVED_CLEANED' for r in m['mutants'])
m['status']='TWO_DIAG_KILLS_ARCHIVED_CLEANED_NONQUALIFYING' if all_done else 'ONE_DIAG_KILL_ARCHIVED_CLEANED_SECOND_PENDING'
m['execution']['actual_failure_fingerprints']={r['id']:r.get('actual_failure_fingerprint') for r in m['mutants']}
m['execution']['all_jobs_terminal']=all_done
m['execution']['phase_accepted']=False
manifest_path.write_text(json.dumps(m,indent=2)+'\n')
print(json.dumps({'id':row['id'],'status':row['status'],'label':label,'commit':row['commit'],'fingerprint':failure['fingerprint'],'archive':str(archive),'archive_sha256':archive_sha,'raw_log_sha256':record['raw_log_sha256'],'worktree_removed':True,'branch_ref_preserved':True}))
