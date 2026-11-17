"""Prepare a non-executable pending template; no Mypy or product imports."""
from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
D = R / '.cache/p5-original-universe-producer-observer2-type-preparation'
TA = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
runner = R / '_wf/codex-01a187fc/run_current_native_readiness_observer_type1_v14_20261117.py'
raw = runner.read_bytes()
assert sha(raw) == '687f52500a14b6815884d37e641673a2260b48564a3ead65218a003f4fd6e00e'
tree = ast.parse(raw.decode('utf-8'))
compile(tree, str(runner), 'exec')
schemas = {}
base = TA / 'native-execution-birth8-factory20-integration-20261117-v1'
for var, name, expected in (
    ('base_result', 'SOURCE_INTEGRATION.json', '3a1134637fb0a99ad60d697432bd85262944dd2508aa6bf82873d232da9dce59'),
    ('base_map', 'STATIC_PHYSICAL2115_AFTER.json', '907f89af99de0ebef77a916fbab91a4215f50e30a4a0c074d377d3595e501b6b'),
):
    data = (base / name).read_bytes()
    assert sha(data) == expected
    values = json.loads(data)
    keys = sorted({n.slice.value for n in ast.walk(tree) if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == var and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str)})
    assert all(key in values for key in keys), (var, keys)
    schemas[var] = {'literal_keys': keys, 'all_present': True, 'source_sha256': expected}
claim_path = TA / 'P5_ORIGINAL_UNIVERSE_PRODUCER_OBSERVATION2_TEST1_CACHE_LEASE_20261117.json'
claim_raw = claim_path.read_bytes()
assert sha(claim_raw) == '2409be6d13c302a94d57091a9c7e99e2595d58e858a6525cbbd5b13bedbe57a0'
claim = json.loads(claim_raw)
assert claim['path'] == 'tests/unit/service/test_default_paper_execution.py'
assert claim['physical_before'] == '5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b'
assert not D.exists()
D.mkdir(parents=True)
pending = {
    'status': 'PREPARED_TEMPLATE_NOT_RUNNABLE_NO_JOB_YET',
    'runner_path': str(runner), 'runner_sha256': sha(raw), 'runner_byte_exact_reused': True,
    'literal_key_schema_audit': schemas, 'compile_pass': True,
    'claim_path': str(claim_path), 'claim_sha256': sha(claim_raw),
    'target': claim['path'], 'physical_before_sha256': claim['physical_before'],
    'physical_base_integration_sha256': '3a1134637fb0a99ad60d697432bd85262944dd2508aa6bf82873d232da9dce59',
    'physical_map2115_sha256': '907f89af99de0ebef77a916fbab91a4215f50e30a4a0c074d377d3595e501b6b',
    'tool_count': 1686, 'tool_manifest_sha256': '4a7ee55e6ae9d90c17bd4f6cee63a0b2b0a97b57ebad80abed09ec20e7e6ff00',
    'root_delegate_count': 704, 'root_delegate_base_sha256': '8818c5000b6218d4c033bb34559cb571e389e302588a32159279ddfb911efdc5',
    'editable_pth_sha256': 'd459e8ea4d6ee997a3964fc1e50d206c4fe3f81e7bc7ca180bf1d79d10a2f02a',
    'direct_shadow_count': 1, 'context_only_shadows': [],
    'pending_required': ['immutable candidate delivery path and exact SHA', 'SOURCE_FREEZE exact path and SHA', 'independent observer2 SOURCE review C0', 'Root release and frozen W HEAD', 'byteexact short shadow', 'F821 and all literal-key/schema audit before launch'],
    'candidate_path': None, 'candidate_sha256': None, 'source_freeze': None, 'source_review': None,
    'safety': 'No JOB.json created, no Mypy/subprocess/product imports or full inventory capture. Future actual job binds candidate/freeze/review in author_artifacts before/after; original v14 checks physical2115, short+long shadow, tool1686, Rsrc704/editable.pth, and W metadata unchanged.',
    'runtime': 'UNRUN', 'phase5': 'OPEN',
}
encoded = json.dumps(pending, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
with (D / 'PREPARATION_PENDING.json').open('xb') as file:
    file.write(encoded)
print(json.dumps({'path': str(D / 'PREPARATION_PENDING.json'), 'sha256': sha(encoded), 'runner_sha256': sha(raw), 'runnable': False}))
