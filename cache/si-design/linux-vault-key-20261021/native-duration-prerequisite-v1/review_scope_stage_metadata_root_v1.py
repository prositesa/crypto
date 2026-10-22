"""Root metadata/source review; original private981 content is not rehashed here."""
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
fixed = {'scope-stage-preparation-packet-linux-v1.json': '0bd32cdedc5ac3277ab816b0f8dbe35d141af03f5e8900ab20c799574ee47fd1',
 'scope-stage-independent-source-harness-review-worker-v1.json': '664f72b29e398b80d504ffa0b327c7ec02ab5353d8a468a96095331fb231b8be',
 'scope_stage_host_linux_01a16039_v1.py': 'c722e57c66ec94a455b6678f56966ff3a12c19438d8a10acf0ef11c955eb9ac8',
 'scope_stage_inner_linux_01a16039_v1.py': '6b2994d1a3fb1c1b2c07afd4d78276a049bfe97fb7fe99b85a90233f051fc051',
 'scope-stage-plan-linux-v1.json': '6375c5f84a461d52ef9078215eeba0db54d313c7c52613f91bfe412782f07f56',
 'runtime-source981-pins.json': 'd24576138f7d85165e9d344aed57ab9717ae1b65d3eb9c60dcb47d0c7243a399'}
assert all(sha(H / n) == d for n, d in fixed.items())
packet = load(H / 'scope-stage-preparation-packet-linux-v1.json')
ep = H / 'scope-stage-preparation-evidence-pins-linux-v1.json'
assert sha(ep) == packet['evidence_pins_sha256']
pins = load(ep); assert len(pins) == 20 and all(sha(H / n) == d for n, d in pins.items())
peer = load(H / 'scope-stage-independent-source-harness-review-worker-v1.json'); assert peer['findings'] == []
plan = load(H / 'scope-stage-plan-linux-v1.json')
assert [(g['architecture'], g['leg'], g['cohort'], g['expected_cases'], g['hard_timeout_seconds']) for g in plan['cohorts']] == [('arm64', 'A', 'SCOPE', 1, 300), ('arm64', 'B', 'SCOPE', 1, 300)]
assert len(plan['stage_order']) == len(set(plan['stage_order'])) == 13
manifest = load(H / 'runtime-source981-pins.json'); assert len(manifest) == 981
for n, d in packet['candidate6_pins'].items():
 assert sha(H / 'candidate' / n) == sha(H / 'frozen-candidate6' / n) == sha(H / 'runtime-source' / n) == manifest[n] == d
for leg, reuse in plan['retained_complete46_per_leg'].items():
 assert leg in ('A', 'B') and len(set(reuse['complete_ids'])) == 46
 assert all(sha(H / n) == d for n, d in reuse['artifact_pins'].items())
out = H / 'scope-stage-completed-root-metadata-review-v1.json'; assert not out.exists()
result = {'status': 'ROOT_SCOPE_STAGE_METADATA_CLEAR_PENDING_SEPARATE_FRESH_RUNTIME_RELEASE',
 'fixed_basis_pins': fixed, 'new_evidence20_raw_exact': True, 'candidate6_frozen6_private6_raw_exact': True,
 'retained_completed46_per_ARM_leg_artifacts_exact': True, 'full981_content_rehash_performed_here': False,
 'root_read': 'Read full host/inner diffs, root guard/release mechanics and source/whole-loop inverse proofs plus independent peer. Changes are exactly two SCOPE cohorts, reuse of completed46, 13 flushed closed-schema tool stamps and matching prefix parser/receipt. Original hash pass count/order/security/300/kill30/query30 remain; stale nine-cohort header is nonfunctional.',
 'inverse_scope': 'Author plus independent worker performed whole inner/whole container-loop AST inverse; root reviewed their exact diffs and proof. Root does not claim a third inverse execution.',
 'runtime_or_fresh_actual_guard': False,
 'limits': 'No old47/AMD/baseline rerun or partial-SCOPE donation. Stamps report last reached tool boundary, not CPU/IO/teardown cause or product Clock. Old3RED and source981 manifest immutable. Execute only separately after active private job is dualclosed and with fresh actual HEAD/SAME2 guard; no actual SI3/5s relaxation.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'status': result['status']}))
