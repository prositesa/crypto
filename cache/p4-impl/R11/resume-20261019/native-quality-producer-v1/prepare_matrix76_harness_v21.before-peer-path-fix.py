"""Prepare, never launch, a pinned normal Linux run after root releases a fresh freeze."""
from pathlib import Path
import hashlib
import json
import runpy
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert len(sys.argv) == 3, 'Pass the root-released freeze path and its explicit SHA256; this helper never starts Docker.'
released = Path(sys.argv[1]).resolve()
assert released.is_relative_to(ROOT/'.cache/p4-impl/R11/resume-20261019')
assert sha(released) == sys.argv[2]
assert sys.argv[2] != '629af01ea57081f818a6890e1a5ccbfae7dd3a7f501412e58da4ef9ce82800ed', 'Historical freeze is held; await a fresh root release.'
bundle_path = HERE/'candidate-bundle-source20-test21-pinned.json'
assert sha(bundle_path) == 'e7f0bccfadb5d3c4c96b84e6aeff315600e20afb0e9be9c66fcf686bee4eed6a'
peer = HERE.parent/'native-quality-source20-test21-independent-peer-r11-v1.json'
assert sha(peer) == 'ac0e5f020776287489d811d416f226ab1d2caad61c7e1802ca1cd67e56710556'
freeze, bundle = json.loads(released.read_bytes()), json.loads(bundle_path.read_bytes())
meta = runpy.run_path(str(HERE.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='source_metadata_only')
assert len(freeze['pins']) == 969
extras = freeze['ignored_extra_file_pins_hash_only_no_config_content']
assert len(extras) == 1
assert all(sha(ROOT/p)==h for p,h in freeze['pins'].items())
assert all(sha(Path(p))==h for p,h in freeze['shared_memory_pins'].items())
assert meta['inventory']() == set(freeze['pins']) | set(extras)
assert all(sha(ROOT/p)==h for p,h in extras.items())
assert meta['git']('rev-parse','HEAD') == meta['git']('rev-parse','origin/main') == freeze['head']
assert meta['git']('status','--porcelain') == ''
for name,row in bundle['paths'].items():
    assert sha(HERE/'candidates-v21'/name) == row['candidate_sha256']
    if row['actual_preimage_sha256'] is None:
        assert name not in freeze['pins'] and not (ROOT/name).exists()
    else:
        assert freeze['pins'][name] == row['actual_preimage_sha256']
target_freeze = HERE/'quality-runtime76-fresh-root-v21.json'
assert not target_freeze.exists()
target_freeze.write_bytes((json.dumps(dict(freeze,status='',root_released_freeze_sha256=sha(released)),indent=2)+'\n').encode())

inner = (HERE/'run_matrix45_linux_v5.py').read_text(encoding='utf-8')
replacements = {
    'quality-before-root-guard21-v5.json':target_freeze.name,
    'candidate-bundle-v5-pinned2.json':bundle_path.name,
    '25bbc688ba62974c04cce9b0d710efbf676bab96e9b377c62e0c9beb9a41a6a6':sha(target_freeze),
    '7eb45eac698fc4582e9e03f6ee01edd39ce1ecd3bb578ed501e53f13046a79ad':sha(bundle_path),
    'candidates-v5':'candidates-v21',
    'matrix45':'matrix76', 'MATRIX45':'MATRIX76',
    "'expected_cases': 45":"'expected_cases': 76",
    'inner-result-v5':'inner-result-v21', 'matrix76-v5':'matrix76-source20-test21',
}
for before,after in replacements.items():
    assert before in inner, before
    inner = inner.replace(before,after)
inner = inner.replace('json.loads(FREEZE.read_text()), json.loads(BUNDLE.read_text())','json.loads(FREEZE.read_bytes()), json.loads(BUNDLE.read_bytes())')
inner = inner.replace('report_path.read_text()', 'report_path.read_bytes()')
inner_path = HERE/'run_matrix76_linux_source20_test21.py'
assert not inner_path.exists()
inner_path.write_bytes(inner.encode())

host = (HERE/'run_late_causal2_host_v8.py').read_text(encoding='utf-8')
replacements = {
    'quality-before-root-guard21-v5.json':target_freeze.name,
    '25bbc688ba62974c04cce9b0d710efbf676bab96e9b377c62e0c9beb9a41a6a6':sha(target_freeze),
    'candidate-bundle-v8-unfixed-causal.json':bundle_path.name,
    'run_late_causal2_linux_v8.py':inner_path.name,
    'LATE-CAUSAL2':'MATRIX76', 'late-causal2':'matrix76',
    'host-start-v8':'host-start-source20-test21',
    'host-result-v8':'host-result-source20-test21',
}
for before,after in replacements.items():
    assert before in host,before
    host = host.replace(before,after)
host = host.replace('json.loads(FREEZE.read_text())','json.loads(FREEZE.read_bytes())')
host_path = HERE/'run_matrix76_host_source20_test21.py'
assert not host_path.exists()
host_path.write_bytes(host.encode())
receipt = HERE/'matrix76-harness-preparation-source20-test21.json'
assert not receipt.exists()
receipt.write_bytes((json.dumps({
    'status':'PREPARED_NOT_RUN', 'root_released_freeze_path':str(released),'root_released_freeze_sha256':sha(released),
    'runtime_freeze_sha256':sha(target_freeze),'bundle_sha256':sha(bundle_path),'source_test_peer_sha256':sha(peer),
    'host_helper_sha256':sha(host_path),'inner_helper_sha256':sha(inner_path),'builder_sha256':sha(Path(__file__)),
    'normal_immutable_image_network_none_4GiB':True, 'source969_same2_extra_inventory970_exact':True,
    'normal_snapshot_970_overlay_5existing_2new_then971code_972snapshot':True,
    'selectors_two_new_modules_all76_only':True,
    'no_Docker_execution_product_import_or_actual_edits':True,
},indent=2)+'\n').encode())
print(json.dumps({'receipt':str(receipt),'sha256':sha(receipt),'host':str(host_path),'prepared_only':True}))
