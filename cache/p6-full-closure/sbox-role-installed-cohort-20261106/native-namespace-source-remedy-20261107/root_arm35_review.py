import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=Path(__file__).resolve().parent
HEAD='859dd2cfff3fb5925b99cfb1a58686af33fd8a19'
OLD='adbd532870e8fbaf88617b1a6ae45f988c8f63e9'
def git_source(ref):
    return subprocess.check_output(['git','show',ref+':scripts/linux_gate.py'],cwd=ROOT).decode('utf-8')
def named(source):
    return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(source).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
before,after=named(git_source(OLD)),named(git_source(HEAD))
chain=('snapshot_files','snapshot_refusal','write_pack','_tar_member','RouterLink','check_target','_make_run','_fetch_result','_clean','_router_run')
assert all(before[n]==after[n] for n in chain)
receipts=json.loads((Q/'ARM35_ACTUAL_RECEIPT_PATHS_AND_LIMITS.json').read_text(encoding='utf-8'))
for item in receipts['actual_host_receipts'].values():
    assert hashlib.sha256(Path(item['path']).read_bytes()).hexdigest()==item['sha256']
summary=json.loads(Path(receipts['actual_host_receipts']['summary.json']['path']).read_text(encoding='utf-8'))
assert summary['verdict']=='GREEN' and summary['machine']=='aarch64' and summary['python']=='3.14.8'
assert summary['complete'] is True and summary['findings']==[] and summary['router']['removed'] is True
report=summary['steps']['pytest-B']['report']
assert report=={'exit_status':0,'outcomes':{'passed':35},'deselected':0,'failures':[],'skips':{},'skip_ids':{}}
assert summary['pack']=={'files':2408,'directories':200,'skipped':0,'refused':{'secret name':1}}
assert summary['steps']['snapshot']['files']==2408 and summary['steps']['snapshot']['skipped']==0
assert summary['steps']['tree-B']['files']==2408 and summary['steps']['tree-B']['skipped']==0
projection=json.loads((Q/'ARM35_SNAPSHOT_PROJECTION_PREFLIGHT.json').read_text(encoding='utf-8'))
assert projection['head']==HEAD and projection['full_git_files']==2409
assert projection['expected_refused_files']=={'deploy/router/bootstrap.toml':'secret name'}
outer=json.loads((Q/'ARM35_OUTER_QUALIFICATION.json').read_text(encoding='utf-8'))
assert outer['after']==[] and outer['source_head']==HEAD and outer['raw_original_exit']==1 and outer['raw_original_qualified'] is False
raw_path=Path(outer['raw_result_path']); raw=json.loads(raw_path.read_text(encoding='utf-8'))
assert raw['head']==HEAD and raw['exit']==0 and raw['after']==[] and raw['summary']==summary
assert raw['qualified'] is False and raw['pack_exact_frozen_Git_tree'] is False
frozen=Q/'original-runner-frozen-859dd'
manifest=json.loads((frozen/'manifest.json').read_text(encoding='utf-8'))
assert manifest['head']==HEAD and manifest['file_count']==2409
assert hashlib.sha256((frozen/'frozen.zip').read_bytes()).hexdigest()==manifest['archive_sha256']
result={
 'status':'ROOT_BOUNDED_ARM_NAMESPACE_COMPONENT_REVIEW_CLOSED_ZERO_FINDINGS',
 'reviewer':'Root01a187fc / win-naji', 'source_head':HEAD,
 'official_native_result':'Strict35PASS, native aarch64/Python3.14.8, no skips/deselection/failures, complete and removed.',
 'actual_source_chain':'Unchanged original official snapshot/filtered pack/Windows OpenSSH/target check/unpack/test/fetch/cleanup chain reviewed; actual2408 projection is expected full2409 minus the original secret-name refusal, separate job metadata. Full committed physical source, index and frozen archive held before/after.',
 'original_source_chain_AST_exact':list(chain),
 'raw_outer_qualified':False, 'raw_outer_exit':1, 'raw_official_native_exit':0,
 'raw_outer_failure_preserved':'Original generic wrapper incorrectly demands a retained temporary pack and exact all-Git equality. Temporary pack is removed by the official runner; one known bootstrap file is intentionally refused. No raw result is changed and no post-run expected tar is presented as transmitted evidence.',
 'transmitted_tar_sha256':None,'actual_per_entry_transmitted_receipt_retained':False,
 'bounded_engineering_disposition':'Accept the actual native namespace/command observations through the reviewed held-source official producer chain. This is not a claim that the absent transmitted-byte receipt exists, or that the raw outer wrapper passed.',
 'remaining_acceptance':'The next installed control must independently authenticate its actual full projected source/payload hashes, native Root owner/lifetime, original 180-second timerfd/pidfd/reap/fence and strict cleanup. Root must separately review and pin the exact one-attempt caller before release.',
 'actual_receipts':receipts['actual_host_receipts'],
 'raw_result_sha256':hashlib.sha256(raw_path.read_bytes()).hexdigest(),
 'native_root_or_role_accepted':False,'pytest_leg_accepted':False,'phase_accepted':False,
 'old_run_retirement_accepted':False,'installed_run_released_by_this_file':False,
}
path=Q/'installed-purpose-proposal-v1/ROOT_ARM35_DISPOSITION.json'
assert not path.exists()
path.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':result['status'],'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}))
