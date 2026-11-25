import ast,hashlib,json,subprocess,zipfile
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
folder=root/'.cache/p7-claude-provider/continuation-20261124/b6-journal-own-seal-cost-r13-01a20b62'
out=Path(__file__).resolve().parent/'R13_OLD_AND_CANDIDATE_PARENT_INSPECTION.json'
assert not out.exists()
sha=lambda data:hashlib.sha256(data).hexdigest()
raw=(folder/'MANIFEST.json').read_bytes()
assert sha(raw)=='6940cc40e1d054eadabd0d096667bda44d3ce577621dc0af37e052d2de43b6a8'
manifest=json.loads(raw)
archives=[p for p in folder.glob('*.zip') if sha(p.read_bytes())=='98344cfce5fe073a0d7d9690d15a9eabb079d70ebcf98ff329e85cf30838ea00']
assert len(archives)==1
with zipfile.ZipFile(archives[0]) as z:
    assert len(z.namelist())==len(set(z.namelist()))==60 and z.testzip() is None
    assert z.read('MANIFEST.json')==raw
    for row in manifest['artifacts']:
        data=(folder/row['path']).read_bytes()
        assert sha(data)==row['sha256'] and len(data)==row['bytes'] and z.read(row['path'])==data
    for row in manifest['source_payload']:
        assert sha(z.read(row['path']))==row['sha256']
before=subprocess.check_output(['git','show','e6da23e7697c4a26d212c474536696e50880c976:src/trader/agent/brain/journal.py'],cwd=root)
assert sha(before)=='6704a611f935c7028ae66167597acbe7aca4dde97f0cfad1b2da38c2dae59bd6'
candidate=(folder/'source/src/trader/agent/brain/journal.py').read_bytes()
assert sha(candidate)=='0bf7a89ff3b4185b7527ec96b03b2e4ccf9b9e31919f02853e3f8aa64db8a902'
old=b'entry = read_entry(JournalEntry.seal(self.tip, record).line())'
new=b'entry = JournalEntry.seal(self.tip, record)'
assert before.count(old)==1 and before.replace(old,new)==candidate
original_tree,candidate_tree=ast.parse(before),ast.parse(candidate)
def append(tree):
    owner=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='BrainJournal')
    return next(n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name=='_append')
first,second=append(original_tree),append(candidate_tree)
assert isinstance(first.body[0],ast.Assign) and isinstance(second.body[0],ast.Assign)
first.body[0].value=second.body[0].value
assert ast.dump(original_tree,include_attributes=False)==ast.dump(candidate_tree,include_attributes=False)
for row in manifest['artifacts']:
    if row['sha256']==manifest['actual_runtime']['official_archive_sha256']:
        official=folder/row['path'];break
else:raise AssertionError('official archive path absent')
assert sha(official.read_bytes())=='61eb7afed541c2407539e47ca89440ace8b43b85702ce26c2cb916c7323ff891'
with zipfile.ZipFile(official) as z:
    assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
    summaries=[name for name in z.namelist() if name.endswith('/summary.json')]
    assert len(summaries)==1
    summary=json.loads(z.read(summaries[0]))
    assert summary['head']==manifest['measured_head'] and summary['verdict']=='RED'
    report=summary['steps']['pytest-B']['report']
    assert report['outcomes']=={'failed':1,'passed':1} and report['skips']=={} and report['deselected']==0
    assert len(report['failures'])==1
    logs=[name for name in z.namelist() if name.endswith('/pytest-B.log')]
    assert len(logs)==1 and b'assert 3 == 1' in z.read(logs[0])
receipt_path=root/f".cache/integration/receipts/{manifest['actual_runtime']['label']}.json"
receipt=json.loads(receipt_path.read_bytes())
assert receipt['state']=='TERMINAL' and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit']==1
assert not Path(receipt['worktree']).exists()
for moment in ('before','after'):
    assert receipt[moment]['head']==manifest['measured_head'] and receipt[moment]['status_porcelain']==[]
lease=root/'.cache/integration/p6-journal-private-append-lease-01a20b61/v1/INPUT-PROOF.json'
assert sha(lease.read_bytes())=='3ff360f2615a3e55cc98edfe103d084f1844c7f7077bd74e51537d4064f5eeb1'
assert json.loads(lease.read_bytes())['head']=='e6da23e7697c4a26d212c474536696e50880c976'
review=Path(__file__).resolve().parent.parent/'brain-approved-vendor-control/current-cohort-execution-preparation-20261124/r6b_existing_review_component13/independent-workflow-review.json'
assert sha(review.read_bytes())=='de8b18144fb36349740e9fe822a614d4fa7a8ae2ca1e178790169f5cb4935db6'
reviewed=json.loads(review.read_bytes())
assert reviewed['workflow_source_review_closed0_in_this_scope'] and reviewed['findings']==[]
result={'format':'p7.r13.old-and-one-hunk-parent-inspection.v1','manifest_sha256':sha(raw),'ZIP60_CRC_unique_bytes_verified':True,'official_old_RED_archive_sha256':sha(official.read_bytes()),'old_outcomes':report['outcomes'],'only_cost_failure3vs1_verified':True,'old_receipt_source_index_clean_unchanged':True,'owned_old_frozen_absent':True,'candidate_exact_one_assignment_value_delta':True,'leased_base_head':'e6da23e7697c4a26d212c474536696e50880c976','lease_sha256':sha(lease.read_bytes()),'candidate_production_file_sha256':sha(candidate),'candidate_after_mutant_runtime_from_this_packet':'UNRUN','R6b_same_workflow_review_sha256':sha(review.read_bytes()),'review_scope_limits_read':True,'no_gain_or_current_qualification_or_phase_grant':True}
out.write_bytes((json.dumps(result,indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes()),'old_RED_preserved':True,'one_hunk_verified':True}))
