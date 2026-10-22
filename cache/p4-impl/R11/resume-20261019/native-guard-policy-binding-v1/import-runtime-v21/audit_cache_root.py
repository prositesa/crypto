"""Close exact7+repaired2 cache evidence and original whole causal failure without reruns."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
p=load(here/'candidate.json')
assert sha(here/'candidate.json')=='da46278d4aff1aeeb3c5255ecf9838afcdac753c281dab37bf990b1b4c7a6591'
prior=here.parent/'import-runtime-v20'
assert sha(prior/'runtime-binding-v20-independent-source-peer-closure-r11-v1.json')=='0e237dc0e02ee16a5eb2084d637560fb89db04208f92bdddf72bdff18b56593e'
for name,row in p['paths'].items():
    assert sha(here/'source'/name)==row['candidate_sha256'] and sha(root/name)==row['old_sha256']
    if '/risk/' in name:
        assert (here/'source'/name).read_bytes()==(prior/'source'/name).read_bytes()
    else:
        a=ast.parse((here/'source'/name).read_bytes());b=ast.parse((prior/'source'/name).read_bytes())
        a.body=[n for n in a.body if not(isinstance(n,ast.ImportFrom) and n.module=='pathlib')]
        for fn in a.body:
            if isinstance(fn,ast.FunctionDef) and fn.name in ('test_early_metadata_preseed_stops_real_owner_before_donor_call','test_first_concurrent_paper_and_simulation_owners_share_original_metadata'):
                assert isinstance(fn.body[1],ast.Assign)
                del fn.body[1]
        assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
freeze=load(here/'before-repair2.json')
assert sha(here/'before-repair2.json')==sha(prior/'before-cache9.json')=='4051ac26216635651e8e04d25ac372a15d693fffaa1eed67b4d3606dc18c872f'
def stable():
    assert all(sha(root/n)==d for n,d in freeze['pins'].items())
    assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
    assert all(sha(root/n)==d for n,d in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())
    assert subprocess.check_output(['git','status','--porcelain'],cwd=root)==b''
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=root).decode().strip()==freeze['head']
stable()
details={}
for label,folder,expected,exitcode in (
    ('R11-GUARD-IMPORT-RUNTIME-CACHE9',prior,{'failed':2,'passed':7},1),
    ('R11-GUARD-IMPORT-RUNTIME-REPAIR2',here,{'passed':2},0),
):
    run=root/'.cache/linux-gate'/label/'run-0001'
    raw=(run/'run.log').read_text(encoding='utf-8')
    marker='IMPORT-RUNTIME-'+('CACHE9' if exitcode else 'REPAIR2')+'-RESULT '
    results=[json.loads(line.removeprefix(marker)) for line in raw.splitlines() if line.startswith(marker)]
    assert len(results)==1
    result=results[0]
    assert result['candidate_sha256']==sha(folder/'candidate.json')
    assert result['freeze_sha256']==sha(folder/('before-cache9.json' if exitcode else 'before-repair2.json'))
    assert result['actual_source969_and_overlay969_stable']
    report=result['report']
    assert report['exit_status']==exitcode and report['outcomes']==expected
    assert report['deselected']==0 and not report['skips']
    if exitcode:
        assert {v['id'] for v in report['failures']}=={'tests/unit/ctl/test_native_guard_policy_binding.py::test_early_metadata_preseed_stops_real_owner_before_donor_call','tests/unit/ctl/test_native_guard_policy_binding.py::test_first_concurrent_paper_and_simulation_owners_share_original_metadata'}
        assert raw.count("ModuleNotFoundError: No module named 'tests'")>=2
    else:
        assert report['failures']==[] and '2 passed in 4.70s' in raw
    outer=[json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
    assert len(outer)==1 and outer[0]['python']=='3.14.8' and outer[0]['machine']=='x86_64'
    assert outer[0]['steps']['snapshot']['files']==970 and outer[0]['steps']['snapshot']['skipped']==0
    assert outer[0]['steps']['run']['exit']==exitcode
    details[label]={'raw_sha256':sha(run/'run.log'),'summary_sha256':sha(run/'summary.json'),'report':report}
static=load(here/'statics-run0001/receipt.json')
assert static['all_pass'] and len(static['checks'])==7
for row in static['checks']:
    stem='mypy' if row['label'].startswith('strict') else row['label']
    assert row['exit']==0
    for stream in ('stdout','stderr'):
        assert sha(here/'statics-run0001'/(stem+'.'+stream))==row[stream+'_sha256']
old=load(here.parent/'whole-root-RED-audit-01a16039-v1.json')
assert not old['acceptance_eligible']
assert old['details']['pytest-A']['new_exact_failure']['fingerprint']==old['details']['pytest-B']['new_exact_failure']['fingerprint']=='56d5a5efa987efd779d40847a4de4611ee135627994fb70aa2f2cc09677390a6'
stable()
out=here/'root-cache-closed-review.json'
assert not out.exists()
out.write_text(json.dumps({'status':'CLOSED_CACHE_IMPORT_PURITY_REPAIR_REVIEW',
    'candidate_sha256':sha(here/'candidate.json'),'statics_sha256':sha(here/'statics-run0001/receipt.json'),
    'proofs':details,'unique9_evidence':'7 prior passing selected cases inferred from complete9/no deselect/no collection-error and exact2 failures; disjoint repaired2 explicitPASS. Production2 unchanged; whole test AST differs only Path import and2child fixture paths. Not a full9 v21 runtime claim.',
    'original_source_causal':'Original unchanged architecture test failed on whole2c60 at bare binder call HYG56d5; same byte-exact architecture test passes in v20 overlay, with only exact3 reviewed paths. Original failure reused, not a new old-source run.',
    'current_source969_memory2_hashonly_extra_and_head_exact':True,
    'adoption_scope':'Only published exact3 claim; actual statics and full affected215+architecture1=216 focused selection then whole gate still required.',
    'whole_or_full_R11_acceptance':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'actual_or_whole_acceptance':False}))
