from pathlib import Path
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1/affected-old-inputs-v1/failed13-journal-directory-v1'
FIRST = ROOT / '.cache/p6-coreold1'
SECOND = ROOT / '.cache/p6-coreold2'
NAME = 'tests/unit/brain/test_runtime.py'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


before = json.loads((FIRST / 'manifest.json').read_text(encoding='utf-8'))
after = json.loads((SECOND / 'manifest.json').read_text(encoding='utf-8'))
assert before['head'] == '4f24ef2218914830da669f65460270d1326a52e3'
assert after['head'] == 'd435e16514cbb39d0a2be9822fec7be41b6522d5'
assert set(before['files']) == set(after['files'])
delta = {name for name in before['files'] if before['files'][name] != after['files'][name]}
assert delta == {NAME, 'docs/HANDOFF.md'}, delta
claim = json.loads((BASE / 'CLAIM.json').read_text(encoding='utf-8'))
selected = {row['selector'].split('::')[1] for row in claim['write_scope'][NAME]}
# Reuse the completed source proof, binding its exact source bytes to both
# actual native manifests. Integrated review remains separately independent.
proof_path = BASE / 'author-ready-v1/AST-normalization-proof.json'
assert sha(proof_path) == '0b4ae15bbebf16c657b6269a492a33bacad02b10cd473a24d2217e73a40c004b'
proof = json.loads(proof_path.read_text(encoding='utf-8'))
assert proof['all_other_old_definitions_exact'] is True
assert {row['selector'].split('::')[1] for row in proof['six_functions']} == selected
assert all(row['normalized_AST_equals_before'] is True and row['decorators_params_imports_helpers_unchanged'] is True for row in proof['six_functions'])
assert all(row['held'] is True and row['before_AST_sha256'] == row['after_AST_sha256'] for row in proof['unchanged_imported_helpers'].values())
assert before['files'][NAME] == 'c62aca521e5920ca20aa80e7626cd8cae686e7be72090a46fcbfec2eb1ed503f'
assert after['files'][NAME] == '27a841cac2e5cd20f7300730da55e0980764e8ce8c4f71367a986ca24307db33'
result_path = SECOND / 'P6-R12-FAILED13-JOURNAL-PATH-result.json'
result = json.loads(result_path.read_text(encoding='utf-8'))
assert result['qualified'] is True and result['exit'] == 0 and result['before'] == result['after'] == []
assert result['summary']['steps']['pytest-B']['report'] == {'exit_status': 0, 'outcomes': {'passed': 13}, 'deselected': 0, 'failures': [], 'skips': {}, 'skip_ids': {}}
assert sha(result_path) == '471a5aae1cc54e04f87f4e8e922a494c2399658522cf21ff1d62ccff7e2417c1'
assert result['log_sha256'] == sha(SECOND / 'P6-R12-FAILED13-JOURNAL-PATH.log') == '2c67e99fb2624aa7d08031bc5fb7cde23e9c8be75c9db66979def954582c60bb'
target = BASE / 'ROOT-native13-and-prior13-input-bridge.json'
assert not target.exists()
target.write_text(json.dumps({
    'state': 'FRESH_FAILED13_NATIVE_PASS_WITH_EXACT_PRIOR13_INPUT_BRIDGE_ONLY',
    'source_before': before['head'], 'source_after': after['head'], 'after_zip': after['archive_sha256'],
    'files': 2029, 'changed_files': sorted(delta), 'changed_functions': sorted(selected),
    'reused_author_exact_AST_proof_sha256': sha(proof_path),
    'all_old_assertions_decorators_params_imports_globals_defaults_otherdefs_held': True,
    'fresh_native_result_sha256': sha(result_path), 'fresh_raw_sha256': result['log_sha256'], 'fresh_passes': 13,
    'prior_original_result_sha256': '91fbe9cffbe4cd8b5723b7b700b1fb378417c5e10bb804eaa5c8f5b6b0f27cba',
    'prior_original_RED': '13PASS13FAIL remains on4f24; failed bodies were unreached because of fixture-directory collision.',
    'retained_prior_passes': 13, 'overlap': 0,
    'input_qualification': 'All other2027 source/config/grant/package/test files exact; shared imported owner/connect/probe/answer/class/default AST and top-level effects identical. Only six failed function bodies changed; these bodies are not invoked by other selected test functions. Prior13 passing cases in other files keep their actual inputs. No fresh26/39/fullgate claim.',
    'remaining': 'Same integrated source/native/input review, transitive nonselected cycle/pool qualification, actual SIZE split/manualclassifier/SI925/coupled producers/Core1001/target/P0/gates/phase/merge/release/deployOPEN.'
}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'bridge_sha256': sha(target), 'fresh_passes': 13, 'prior_retained': 13}))
