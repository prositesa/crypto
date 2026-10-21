"""Root audit closed raw, independent review and fixed-source cache evidence."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
parser = argparse.ArgumentParser()
parser.add_argument('--peer',required=True)
parser.add_argument('--peer-sha256',required=True)
args = parser.parse_args()
peer_path = here/args.peer
assert peer_path.resolve().is_relative_to(here) and sha(peer_path) == args.peer_sha256
peer = json.loads(peer_path.read_text())
assert peer['status'] == 'CLEAR_CACHE_READY_FOR_ACTUAL7_REVIEW'
assert peer['raw_source_and_unique211_checked'] is True
freeze_path = here/'prototype-before-d992815e-v1.json'
bundle_path = here/'candidate-bundle-v18-pinned.json'
assert sha(freeze_path) == '00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46'
assert sha(bundle_path) == '4542605c6c5399f638c8f5d4dc8f15a47f9344a6dd24f45c8da039cee2299328'
freeze,bundle = json.loads(freeze_path.read_text()),json.loads(bundle_path.read_text())
assert len(freeze['pins']) == 968 and len(bundle['paths']) == 7
for name,digest in freeze['pins'].items():
    assert sha(root/name) == digest
for name,digest in freeze['shared_memory_pins'].items():
    assert sha(Path(name)) == digest
extras = freeze['ignored_extra_file_pins_hash_only_no_config_content']
assert all(sha(root/name) == digest for name,digest in extras.items())
inventory = runpy.run_path(str(here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
assert inventory() == set(freeze['pins'])|set(extras) and len(inventory()) == 969
assert not subprocess.check_output(['git','status','--porcelain'],cwd=root)
assert subprocess.check_output(['git','rev-parse','HEAD','origin/main'],cwd=root).decode().splitlines() == [freeze['head'],freeze['head']]
for name,row in bundle['paths'].items():
    assert sha(Path(row['candidate'])) == row['candidate_sha256']
    if row['actual_preimage_sha256'] is not None:
        assert sha(root/name) == row['actual_preimage_sha256']
    else:
        assert not (root/name).exists()
runs = []
for label,marker,outcomes in [
    ('R11-GUARD-BINDING-FOCUSED211','GUARD-FOCUSED211-RESULT ',{'failed':1,'passed':52}),
    ('R11-GUARD-BINDING-REPAIRED159','GUARD-REPAIRED159-RESULT ',{'passed':159}),
    ('R11-GUARD-BINDING-ORIGINALSOURCE-CAUSAL1','GUARD-CAUSAL1-RESULT ',{'failed':1}),
]:
    folder = root/'.cache/linux-gate'/label/'run-0001'
    raw_path = folder/'run.log'
    raw = raw_path.read_text(encoding='utf-8')
    obj, = [json.loads(line.removeprefix(marker)) for line in raw.splitlines() if line.startswith(marker)]
    receipt = obj['receipt']
    canonical = (json.dumps(receipt,indent=2)+'\n').encode()
    assert hashlib.sha256(canonical).hexdigest() == obj['sha256']
    assert receipt['freeze_sha256'] == sha(freeze_path)
    expected_bundle = 'ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300' if label.endswith('FOCUSED211') else 'f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8'
    assert receipt['bundle_sha256'] == expected_bundle
    collected = 176 if label.endswith('FOCUSED211') else (159 if label.endswith('REPAIRED159') else 1)
    assert f'collected {collected} item' in raw
    assert all(receipt['source_stable'].values()) and len(receipt['source_stable']) == 4
    report = receipt['pytest_report']
    assert report['outcomes'] == outcomes and report['deselected'] == 0 and report['skips'] == {}
    summary = json.loads((folder/'summary.json').read_text())
    assert summary['head'] == freeze['head'] and summary['python'] == '3.14.8' and summary['machine'] == 'x86_64'
    assert summary['steps']['snapshot']['files'] == 969 and summary['steps']['snapshot']['skipped'] == 0
    passed = re.findall(r'^(tests/\S+) PASSED$',raw,flags=re.MULTILINE)
    failed = re.findall(r'^(tests/\S+) FAILED$',raw,flags=re.MULTILINE)
    assert len(passed) == len(set(passed)) == outcomes.get('passed',0)
    assert len(failed) == outcomes.get('failed',0)
    if label.endswith('REPAIRED159'):
        assert summary['verdict'] == 'GREEN' and summary['findings'] == []
        assert report['failures'] == [] and receipt['pytest_exit'] == report['exit_status'] == 0
    else:
        assert summary['verdict'] == 'RED' and receipt['pytest_exit'] == report['exit_status'] == 1
        assert len(report['failures']) == 1
    runs.append({'label':label,'raw_sha256':sha(raw_path),'inner_sha256':obj['sha256'],'passed':passed,'failed':failed,'report':report})
first,second,causal = runs
assert not set(first['passed'])&set(second['passed'])
union = set(first['passed'])|set(second['passed'])
assert len(union) == 211
assert Counter(x.split('::')[0] for x in union) == {
    'tests/unit/ctl/test_native_guard_policy_binding.py':56,
    'tests/unit/ctl/test_native_risk_policy_binding.py':38,
    'tests/unit/ctl/test_paper_fee_wiring.py':28,
    'tests/unit/ctl/test_native_risk_config_source.py':35,
    'tests/unit/ctl/test_stage_a_wiring.py':47,
    'tests/unit/ctl/test_paper_guard_wiring.py':7,
}
causal_id, = causal['failed']
assert causal_id in first['passed'] and causal['report']['failures'][0]['lines'] == ['E   Failed: DID NOT RAISE InvalidCommit']
assert first['failed'][0] in second['passed']
union_audit = json.loads((here/'cache-v17-union211-completed-audit-v1.json').read_text())
assert union_audit['cache_union211_pass'] is True and set(union_audit['all211_unique_nodeids']) == union
proof_pins = dict(union_audit['proof_pins'])
proof_pins.update({
    'cache-v17-union211-completed-audit-v1.json':'ea4de7c50cd01594761e4830d11471589bbc966e68df2859bac2883dc9f538e2',
    'cache-v17-oldsource-causal1-audit-v1.json':'6bcb3b4e7ef3b90c0688d86be185bbdcfcae6a4dbfd81580ad1ca10ba84c0d62',
})
assert all(sha(here/name) == digest for name,digest in proof_pins.items())

lf_path = here/'candidate-v18-LF-only-full-AST-bytecode-proof-v1.json'
ruff_path = here/'statics-v18-final-five/receipt.json'
assert sha(lf_path) == '4dc5c5a07299cce6ee0d2c6335e2f248e325b1b916b939d6b60d1331313db870'
assert sha(ruff_path) == '71faa72b96365f3ddf182cfabf4258fb781f93400e6a14d526ba595dd2e5cf6a'
lf,ruff = json.loads(lf_path.read_text()),json.loads(ruff_path.read_text())
assert ruff['all_pass'] and len(ruff['checks']) == 10
assert lf['runtime211_and_causal1_executed_v17_only'] and not lf['v18_runtime_or_adoption_or_gate_acceptance']
old_bundle = json.loads((here/'candidate-bundle-v17-pinned.json').read_text())
for name,row in bundle['paths'].items():
    old = Path(old_bundle['paths'][name]['candidate']).read_bytes()
    new = Path(row['candidate']).read_bytes()
    assert old.replace(b'\r\n',b'\n') == new
    assert compile(old,name,'exec',dont_inherit=True) == compile(new,name,'exec',dont_inherit=True)
for index,name in enumerate(lf['exact_changed_paths']):
    matched = [r for r in ruff['checks'] if r['file'] == name]
    assert len(matched) == 2 and all(r['exit'] == 0 for r in matched)
for index,row in enumerate(ruff['checks']):
    group = index//2
    for stream in ['stdout','stderr']:
        assert sha(ruff_path.parent/(str(group)+'-'+row['step']+'.'+stream)) == row[stream+'_sha256']
proof_pins.update({lf_path.name:sha(lf_path),'statics-v18-final-five/receipt.json':sha(ruff_path)})

out = here/'cache-v18-root-completed-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({
    'status':'CLEAR_CACHE_READY_FOR_ACTUAL7_REVIEW','cache_ready_for_actual7_review':True,
    'actual_source_adoption_or_runtime_claimed':False,'bundle_sha256':sha(bundle_path),'freeze_sha256':sha(freeze_path),
    'completed_independent_audit':{'path':args.peer,'sha256':sha(peer_path),'raw_source_and_unique211_checked':True},
    'actual968_same2_inventory969_hash_only_extra_and_candidate7_exact':True,
    'unique_successful_cases':211,'runs':runs,'proof_pins':proof_pins,
    'runtime_versions':'Passing52 v14, passing159 and functional oldsource1 v17. No v18 pytest execution claimed; final18 only five CRLF-to-LF changes with full code-object/AST equality and final-byte Ruff10. Actual18 statics and211 full focus remain mandatory.',
    'manual_review':'Read full source3/fixtures3/test53 delta from actual throughv10, then exactv14 delta and3new sibling/audit cases, finalv17 repaired fixture. New owner-local once-cell/private original cutset captured before completion; binds actual original ceiling/facts/origin and first financial anchor. Native original C slots/fields/functions/mapping entries retained before changed-object dereference; explicit proxies are not treated as immutable backing storage. Private once-bound operation metadata resolves importcycle and refuses early/double seed. Initial validators/read/control/finalizer unchanged under closed AST proofs. Context numeric canonical matching grants no donor source authority. Positive-first financial closure and source-free duplicate/reduction/rejected audits retained. Fixed fixture debt and label/count mistake preserved, not reclassified as original GREEN.',
    'limits':'No component/whole/fullR11 acceptance yet. Actual7 statics/normal imports/focus211 then clean published source+one authoritative whole gate required. Guard source remains initial financial snapshot; no renewal/nonflat/durable orders/evaluate-recheck/complete69/effective18P/ENTRY or economic proof. Clock invalidation sibling tests only guard financial-anchor independence with synthetic PreparedDecision, not native temporal authority. No guarantee against arbitrary simultaneous FunctionType closure-cell and full private graph/metadata rewrites. No limits/ledger/baseline/skip waiver/router/account/model action.'
},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'cache_ready_for_actual7_review':True,'unique_successful_cases':211}))
