"""V3 static packet and precise admission rollback remedy proof."""
import ast
import hashlib
import json
from pathlib import Path

base = Path(__file__).parent
source = (base / 'package_v2.py').read_text(encoding='utf-8')
source = source.replace('candidate-v2.patch', 'candidate-v3.patch')
source = source.replace('AST-proof-V2.json', 'AST-proof-V3.json')
source = source.replace('SOURCE_READY_V2_HELD.json', 'SOURCE_READY_V3_HELD.json')
source = source.replace("\"'case_count': 9\"", "\"'case_count': 10\"")
source = source.replace('same unchanged test plus other8', 'same unchanged test plus other9')
source = source.replace('9 tests cover', '10 tests cover')
exec(compile(source, str(base / 'package_v2.py'), 'exec'))

rel = 'tests/unit/service/test_admin_read_isolation.py'
old = ast.parse((base / 'preserved489-before-ADMIN-ISO-02/files' / rel).read_text(encoding='utf-8'))
new = ast.parse((base / 'files' / rel).read_text(encoding='utf-8'))
name = 'test_same_clock_rollback_between_admission_and_worker_never_lends_budget'
new.body = [node for node in new.body if not isinstance(node, ast.FunctionDef) or node.name != name]
assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False)
proof = {
    'finding': 'ADMIN-ISO-02 from independent V2 review da80; source remedy only pending independent disposition/native',
    'original489_preserved': 'preserved489-before-ADMIN-ISO-02/files/pins/V2packet/independent-review.json',
    'source_remedy': 'Pass actual admission now sample into submitted _work as admitted_mono_ns; initialize last to THAT sample rather than -1. Same Clock, same actual timeout_ms and deadline arithmetic, same final worker closure. No clock cap/default/new duration or Clock substitution.',
    'all_original188_and_V2_clock_cases': 'WHOLE original223-line V2 module AST exact after removing ONLY new rollback test; includes original188 helpers/assertions and both Clock identity cases.',
    'new_case': name,
    'genuine_test_shape': 'Actual compose_admin/runtime/core.db. Original ManualClock advanced to native nonzero admission. A delegating worker-entry gate pauses after real submit but BEFORE first worker check; fault same ManualClock private backing state backward (public advance correctly forbids rollback), no Clock instance or DB answer substituted. Require refused reply, restore original reading and prove subsequent actual read works. Gate release and task reaping in finally.',
    'native_plan': 'Freeze unchanged new ONE selector against preserved489V2 and V3 candidates. Old last=-1 can accept rollback after admission, V3 must refuse. Preserve actual baseline failure and source identities; then affected9 prior cases + new1=10 on native x86/ARM only after Root slot/authorization. Author ran NONE.',
    'static': 'Current V3 Ruff/format7 and strictmypy7 GREEN; host AST/hash only.',
    'limits_preserved': 'SIZE_HELD; synchronous close/eventloop, kernelIO/hugeJSON cooperative boundaries, original directRepository budget-fixture and writerstall oracle disposition, FD-level replace-and-restore limit. No wholephase/gate/merge/adoption claim.',
    'authoring_status': 'V3 frozen; stop authoring per Root. No producer extraction or arbitrary consumer test partition.'
}
(base / 'REMEDY_PROOF_V3.json').write_text(json.dumps(proof, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
path = base / 'SOURCE_READY_V3_HELD.json'
packet = json.loads(path.read_text(encoding='utf-8'))
packet['review_remedy'] = proof
packet['checks'] = proof['static']
packet['native_plan']['case_count'] = 10
packet['native_plan']['rollback_baseline'] = proof['native_plan']
packet['native_plan']['test_limits'] = proof['all_original188_and_V2_clock_cases']
packet['next'] = 'V3 frozen; Root independent review and genuine producer ownership decisions first. No further authoring/native without exact release. All known debt and SIZE_HELD remain.'
path.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'v3_packet_sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'whole_source_test': packet['whole_source_test_added_deleted'], 'native': 'UNRUN', 'prior_whole_module_AST': 'EXACT'}))
