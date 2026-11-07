import ast
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

w = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-async-publication')
q = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1')
r = Path('C:/Users/NSDAA/CRYPTO/.cache/async847-k3-27')
head = '8476f08b4cd730b1ad08fa0c5a35ba1c0e48ba75'
priorhead = 'dd36aa7c840664c53e135b49692234f25c907d0e'
label = 'P5-ASYNC-847-K3-NEW15-AFFECTED12-X86'
def git(*args):
    return subprocess.check_output(['git','-C',str(w),*args])
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
assert git('rev-parse',head+'^').decode().strip() == priorhead
changed = git('diff','--name-only',priorhead,head).decode().splitlines()
assert changed == ['docs/HANDOFF.md','src/trader/execution/engine.py']
assert ast.dump(ast.parse(git('show',head+':src/trader/execution/engine.py').decode('utf-8'))) == ast.dump(ast.parse(git('show',priorhead+':src/trader/execution/engine.py').decode('utf-8')))
outer = json.loads((r/'RESULT.json').read_text(encoding='utf-8'))
innerpath = r/'frozen-source'/f'{label}-result.json'
inner = json.loads(innerpath.read_text(encoding='utf-8'))
raw = r/'frozen-source'/f'{label}.log'
assert outer['qualified'] and outer['after'] == [] and outer['monitor_errors'] == [] and outer['own_remaining_containers'] == []
assert outer['actual_report'] == {'exit_status':0,'outcomes':{'passed':27},'deselected':0,'failures':[],'skips':{},'skip_ids':{}}
assert outer['raw_log_sha256'] == sha(raw) == 'eabf3fa6c986a61df726fe1fbff04708016d66ad464d1787ceba5fa8ab33554c'
assert outer['raw_result_sha256'] == sha(innerpath)
assert inner['head'] == head and inner['file_count'] == 2479 and inner['before'] == inner['after'] == []
assert inner['image_before'] == inner['image_after'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
assert inner['summary']['steps']['snapshot']['files'] == 2479 and inner['summary']['steps']['snapshot']['skipped'] == 0
assert inner['summary']['steps']['pytest-A']['report'] == outer['actual_report']
archive = r/'frozen-source/frozen.zip'
assert sha(archive) == inner['archive_sha256'] == '886f4e396637b6f762481ee28f8d135904a33ca704d202a64c6a5ab20faf3886'
blobs = {}
for row in git('ls-tree','-r','-z',head).split(b'\0'):
    if row:
        info, path = row.split(b'\t',1)
        mode, kind, oid = info.decode().split()
        assert kind == 'blob' and mode in ('100644','100755')
        blobs[path.decode()] = oid
with zipfile.ZipFile(archive) as z:
    names = [n for n in z.namelist() if not n.endswith('/')]
    assert len(names) == len(set(names)) == len(blobs) == 2479 and set(names) == set(blobs)
    for path, oid in blobs.items():
        data = z.read(path)
        assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest() == oid
prior = q/'INDEPENDENT_ENGINE_K3_DELTA_REVIEW_DD36.json'
assert sha(prior) == '8920833f759dbcaa202015d998a5bdedcf990c374e9f2d165149ffec020ce56c'
report = {
    'status':'CLOSED_ZERO_ROOT_ENGINE_SOURCE_FINDINGS_BOUNDED_CONTROLS',
    'reviewer':'/root/e11_integrated_review',
    'source_review_sha256':sha(prior),
    'old_b61e_preserved':True,
    'actual_executed_source':head,
    'reviewed_source':priorhead,
    'source_relation':'Actual Git parent is dd36. Only HANDOFF and Ruff engine layout differ; whole engine AST independently exact. Tests unchanged.',
    'native27_report':outer['actual_report'],
    'raw_path':str(raw),'raw_sha256':sha(raw),
    'original_outer_result_sha256':sha(r/'RESULT.json'),
    'original_inner_result_sha256':sha(innerpath),
    'archive_sha256':sha(archive),
    'all2479_archive_entries_independently_match_actual_Git_blobs':True,
    'original_afterguards_retirement_receipt':'Outer after[]/monitor_errors[]/own remaining containers[] and inner before[]/after[]/same image. Reused original executed evidence, no second run.',
    'summary_head_unknown':'Preserved. Bounded component is externally source-chain-qualified by original immutable source wrapper and independently checked Git archive, not an inner Git exact-head gate.',
    'finding':'ASYNC-K3-POSTAWAIT-01 Root-authored Engine continuation part is source-remedied and its actual new/affected controls pass.',
    'dispatcher_exclusion':'Reviewer authored dispatch subtask; no independent self-review. Root separately owns that source/test review and closure. The actual combined27 report includes direct dispatch10 as evidence only.',
    'historical_results_preserved':'Original35PASS1fixtureFAIL plus isolated corrected1PASS stay separate; no fresh36 or replay.',
    'not_accepted':['Native PAPER authority','Actual production async receiver/factory completeness','Full required gates','MAIN merge','Phases5/6']
}
dest = q/'INDEPENDENT_ROOT_ENGINE_K3_CONTROL_CLOSURE_847.json'
dest.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(str(dest))
print(sha(dest))
