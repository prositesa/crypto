"""AST and pin proof only; no native execution."""
import ast
import hashlib
import json
from pathlib import Path

out = Path(__file__).parent
rel = 'tests/unit/service/test_admin_read_isolation.py'
old = out / 'preserved423-before-ADMIN-ISO-01/files' / rel
new = out / 'files' / rel
def functions(path):
    return {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
before, after = functions(old), functions(new)
assert all(after[name] == body for name, body in before.items())
assert hashlib.sha256(old.read_bytes()).hexdigest() == 'a4297f175d9ebb2ba47fcd0c25ec1b8a7094c8007aa4d929055e2c92f1180e7c'
proof = {
    'finding': 'ADMIN-ISO-01 P2; review f472d900 + supplement2606e91b',
    'claim_before_source': 'main00e874203; SAME existing7filecachelease',
    'disposition': 'SOURCE_REMEDY_PROPOSED; independent disposition and causal native still OPEN',
    'preserved423': 'preserved423-before-ADMIN-ISO-01/files plus old SOURCE_READY_HELD/AST-proof/pins. Whole original188 test a429 preserved byteexact.',
    'all_original188_functions_AST_exact': sorted(before),
    'added_negative_test': 'test_equal_reading_foreign_clock_never_replaces_native_read_owner_clock[moment=before-admission|inflight]',
    'remedy': [
        'WriterThread._make_reader captures original Clock by identity, original Store and WriterConnection and DatabaseFile by identity/live lifetime. Frozen Settings and SchemaFact preserve existing value semantics with exact original types; equal-value immutable replacement is allowed, incompatible metadata is refused. No gratuitous identity requirement on equivalent configuration.',
        'ReaderThread admission checks captured owner predicate BEFORE forming any deadline. Fresh absolute deadline is built only from original captured Clock and actual forwarded StoreAdminReads timeout_ms. No busy_timeout/default/reported-age fallback and no dynamic owner.clock deadline mixed with worker old clock.',
        'Repository keeps original Clock at composition for AuditLog, row decode and snapshot timestamps; native worker checks captured domain before callback/each query/audit row/after operation. Replacement Clock or owner handle never acquires new data authority.',
        'Final eventloop handoff invokes SAME worker check closure with original last monotonic reading, cancel generation, captured deadline and owner predicate. This additionally refuses rollback between worker completion and result delivery; does not claim arbitrary concurrent-mutation atomicity.',
        'Two tests substitute real equal-reading ManualClock into actual WriterThread before admission or while genuine delegated audit query is suspended. They use actual existing compose_admin/API/database and require RefusedReply; original clock restored, admitted work retired, following actual read succeeds. No SQL/financial response fabricated.'
    ],
    'native_plan': 'On preserved423 source, same NEW2 negative witnesses should fail accepted-vs-refused without missing API classification (they use existing consumer APIs). Keep all7 original native scenarios byte/AST semantics unchanged. After precise adoption and slots, run remedy new2 and affected original7 + original retained admin/Store scopes on both native x86/ARM with exact identities. No native run by author.',
    'remaining': 'SIZE489beforecoordHELD; review finding not self-closed; synchronous shutdown/kernelIO/hugeJSON limits, directRepository explicitbudget fixtures and obsoletewriter-stall oracle disposition remain OPEN. No source adoption/gate/merge/fullphase claim.',
    'static': 'Current complete V2 Ruff/format7 and strictmypy7 GREEN. v2 initialmypy capturedNone inference failure and transient cache-only helper-indentation/packager errors corrected; no product/native failure. No tests/imports/Docker/router.'
}
(out / 'REMEDY_PROOF_V2.json').write_text(json.dumps(proof, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
path = out / 'SOURCE_READY_V2_HELD.json'
packet = json.loads(path.read_text(encoding='utf-8'))
packet['lease_commits'].append('00e874203')
packet['checks'] = proof['static']
packet['review_remedy'] = proof
packet['native_plan']['clock_replacement_baseline'] = proof['native_plan']
packet['native_plan']['case_count'] = 9
packet['native_plan']['test_limits'] += ' Added2 real equalreadingClock replacement witnesses, no fabricated data.'
path.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'packet': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'size': packet['whole_source_test_added_deleted'], 'old_functions_AST_exact': len(before)}))
