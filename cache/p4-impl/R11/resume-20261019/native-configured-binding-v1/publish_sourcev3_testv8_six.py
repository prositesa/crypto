from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
head = 'f3470df1cbd4f9262952412d39e29b145544aa6e'
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == head
assert git('status', '--porcelain') == ''
prior_freeze_path = HERE / 'prototype-before-ac2fe0dd.json'
assert sha(prior_freeze_path) == 'c3ae3ab2b0cc2848b2d88642782919be04a34c7817c3fd486d3b96d72c6b6cbf'
prior = json.loads(prior_freeze_path.read_text())
paths = list(filter(None, subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')))
assert len(paths) == len(set(paths)) == 967 and set(paths) == set(prior['pins'])
pins = {p: sha(ROOT / p) for p in paths}
changed = sorted(p for p in pins if pins[p] != prior['pins'][p])
assert changed == ['docs/HANDOFF.md'] and git('diff', '--name-only', prior['head'], head) == 'docs/HANDOFF.md'
published = subprocess.check_output(['git', 'show', head + ':docs/HANDOFF.md'], cwd=ROOT)
assert (ROOT / 'docs/HANDOFF.md').read_bytes().replace(b'\r\n', b'\n') == published
memory = {p: sha(Path(p)) for p in prior['shared_memory_pins']}
freeze = {'schema': 'configured-native-binding-six-path-cache-current-published967-freeze-v1', 'head': head, 'origin': head, 'status': '', 'pins': pins, 'shared_memory_pins': memory, 'published_delta_from_previous_prototype_freeze': changed, 'published_delta_commit': head, 'prior_prototype_freeze_sha256': sha(prior_freeze_path), 'scope': 'Actual published967 read-only snapshot for cache6 overlay. Claim6 extension precedes actual adoption; all product/source bytes unchanged.'}
freeze_path = HERE / 'prototype-before-f3470df1.json'
assert not freeze_path.exists()
freeze_path.write_text(json.dumps(freeze, indent=2) + '\n')
bundle = json.loads((HERE / 'candidate-bundle-sourcev3-testv7.json').read_text())
stagea = 'tests/unit/ctl/test_stage_a_wiring.py'
bundle['paths'][stagea] = {'candidate': '', 'candidate_sha256': '', 'actual_preimage_sha256': pins[stagea]}
for path, row in bundle['paths'].items():
    candidate = HERE / ('candidates-v3' if path.startswith('src/') else 'test-candidates-v8') / path
    row['candidate'], row['candidate_sha256'] = str(candidate), sha(candidate)
    if row['actual_preimage_sha256'] is not None:
        assert row['actual_preimage_sha256'] == pins[path]
    else:
        assert path not in pins and not (ROOT / path).exists()
bundle['schema'] = 'native-configured-binding-bounded-six-path-cache-candidate-sourcev3-testv8'
bundle['status'] = 'SOURCE3_AND_TEST3_STATICS_PASS_REPAIRED_CACHE148_AND_SIXTH_PATH_PEER_PENDING'
bundle['source_freeze_path'], bundle['source_freeze_head'], bundle['fullgate_freeze_sha256'] = str(freeze_path), head, sha(freeze_path)
bundle['test_static_sha256'] = sha(HERE / 'test-statics-v8/receipt.json')
bundle['stagea_fixture_only_ast_proof_sha256'] = sha(HERE / 'stagea-fixture-migration-v8-ast-proof.json')
bundle['sourcev3_testv7_peer_sha256'] = sha(HERE / 'sourcev3-testv7-peer-review-01a16039.json')
bundle['scope_extension'] = 'One existing StageA test fixture block projects real selected configured operands after proving unchanged method/limits prerequisite; all original189 assertions retained and case count47 unchanged. Production/source3 and fee/newbindingv7 byte exact.'
bundle['full_four_module_case_counts'] = {'tests/unit/ctl/test_native_risk_policy_binding.py': 38, 'tests/unit/ctl/test_paper_fee_wiring.py': 28, 'tests/unit/ctl/test_native_risk_config_source.py': 35, stagea: 47}
bundle['actual_fullgate967_and_same2_unchanged_now'] = 'Closed whole12f followed by root published docs/memory checkpoints ac2 and f347; all actual product/source bytes unchanged, current967/SAME2 pinned.'
bundle['no_product_imports_or_tests'] = 'Sourcev3 firstcasePASS1 only. Prior full146 SIGKILL/no pytest report and StageA diagnostic11pass/1fail preserved. Final repaired cache148 unexecuted.'
out = HERE / 'candidate-bundle-sourcev3-testv8-six.json'
assert not out.exists()
out.write_text(json.dumps(bundle, indent=2) + '\n')
print(json.dumps({'bundle_sha256': sha(out), 'freeze_sha256': sha(freeze_path), 'head': head, 'candidate6': {n: r['candidate_sha256'] for n, r in bundle['paths'].items()}, 'expected_cases': 148, 'no_actual_adoption': True}))
