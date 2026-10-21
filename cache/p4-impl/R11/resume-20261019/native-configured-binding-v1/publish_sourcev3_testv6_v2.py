from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
head = 'ac2fe0ddff76126edbc7b5b12fb41f0059292cdc'
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == head
assert git('status', '--porcelain') == ''
old_freeze_path = HERE.parent / 'minimum-feasibility-v1/combined-before-01a16039.json'
assert sha(old_freeze_path) == 'ee7781d09cf576601634c0b5f044bee22199bad8e96310d669d959106b794afd'
old_freeze = json.loads(old_freeze_path.read_text())
paths = list(filter(None, subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')))
assert len(paths) == len(set(paths)) == 967 and set(paths) == set(old_freeze['pins'])
pins = {p: sha(ROOT / p) for p in paths}
changes = sorted(p for p in pins if pins[p] != old_freeze['pins'][p])
assert changes == ['docs/HANDOFF.md', 'docs/spec/readme-answers.md']
assert git('diff', '--name-only', old_freeze['head'], head).splitlines() == changes
for path in changes:
    committed = subprocess.check_output(['git', 'show', head + ':' + path], cwd=ROOT)
    assert (ROOT / path).read_bytes().replace(b'\r\n', b'\n') == committed
memory = {p: sha(Path(p)) for p in old_freeze['shared_memory_pins']}
assert len(memory) == 2
freeze = {'schema': 'configured-native-binding-prototype-current-published967-freeze-v1', 'head': head, 'origin': head, 'status': '', 'pins': pins, 'shared_memory_pins': memory, 'published_delta_from_closed_whole_freeze': changes, 'published_delta_commit': head, 'whole_audit_independent_sha256': sha(HERE.parent / 'minimum-feasibility-v1/combined-independent-full-audit-01a16039.json'), 'scope': 'Actual published967 read-only snapshot for cache5 overlay only; no actual candidate adoption or full-gate acceptance of candidate.'}
freeze_path = HERE / 'prototype-before-ac2fe0dd.json'
assert not freeze_path.exists()
freeze_path.write_text(json.dumps(freeze, indent=2) + '\n')
bundle = json.loads((HERE / 'candidate-bundle-sourcev2-testv4.json').read_text())
for name, row in bundle['paths'].items():
    directory = 'candidates-v3' if name.startswith('src/') else 'test-candidates-v6'
    candidate = HERE / directory / name
    row['candidate'] = str(candidate)
    row['candidate_sha256'] = sha(candidate)
    if row['actual_preimage_sha256'] is not None:
        assert pins[name] == row['actual_preimage_sha256']
    else:
        assert not (ROOT / name).exists() and name not in pins
bundle['schema'] = 'native-configured-binding-minimal-five-path-cache-candidate-sourcev3-testv6'
bundle['status'] = 'STATICS_PASS_CURRENT_SOURCE_PEER_AND_FIRSTCASE_RUNTIME_PENDING'
bundle['new_test_cases']['test_independently_valid_math_cannot_replace_selected_configured_operands'] = 13
bundle['new_test_cases']['test_context_comparison_keeps_exact_value_finite_and_native_type'] = 8
bundle['new_test_total_cases'] = 36
bundle['prototype_runtime_expected_cases'] = 146
bundle['source_ast_proof_sha256'] = sha(HERE / 'sourcev3-testv6-ast-proof.json')
bundle['source_static_sha256'] = sha(HERE / 'static-v3/receipt.json')
bundle['test_static_sha256'] = sha(HERE / 'test-statics-v6/receipt.json')
bundle['source_peer_boundary'] = 'Priorv2 source mapping only; currentv3 exact numeric context repair+new helper identity review pending.'
bundle['preserved_RED_diagnosis_sha256'] = sha(HERE / 'context-canonical-scale-RED-diagnosis-v1.json')
bundle['fullgate_freeze_sha256'] = sha(freeze_path)
bundle['source_freeze_path'] = str(freeze_path)
bundle['source_freeze_head'] = head
bundle['actual_fullgate967_and_same2_unchanged_now'] = 'Closed full epoch12f followed by root published HANDOFF+readme decision-only checkpointac2; actual product/source965 outside these2docs and same2 current originals pinned in new freeze.'
bundle['no_product_imports_or_tests'] = 'Newsourcev3/testv6 not executed; priorv2/testv4 measured RED preserved.'
bundle['repair_scope'] = 'Only canonical context Decimal representation may differ in scale with exact finite native numeric equality. Actual source selection/provenance/storage/identity matching unchanged and exact; no tolerance, policy defaults, limits or oracle weakening.'
out = HERE / 'candidate-bundle-sourcev3-testv6.json'
assert not out.exists()
out.write_text(json.dumps(bundle, indent=2) + '\n')
print(json.dumps({'bundle': str(out), 'bundle_sha256': sha(out), 'freeze': str(freeze_path), 'freeze_sha256': sha(freeze_path), 'head': head, 'source_paths': {n: row['candidate_sha256'] for n, row in bundle['paths'].items()}, 'current_memory2_pins': memory, 'cases': bundle['new_test_cases'], 'expected_full_four_modules': 146, 'runtime_pending': True}))

