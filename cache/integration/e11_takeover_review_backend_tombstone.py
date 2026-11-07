import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-issuer'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/backend-origin-remedy-v1/same-owner-remint'
HEAD = 'f1d34c0b6e1a7f74a5f9023a36fa4939ed4d618e'
OLD = '78bf367ebf8597416d5031a0f4541a4958b68f75'
OUT = Q / 'INDEPENDENT_TOMBSTONE_REVIEW_E11_CLOSED0_SOURCE.json'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def nodes(tree: ast.Module) -> dict[str, str]:
    return {n.name: ast.dump(n, include_attributes=False) for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}

assert not OUT.exists()
assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert not git('status', '--porcelain')
product = 'src/trader/risk/native_paper.py'
store = 'src/trader/store/repos/paper.py'
test = 'tests/unit/service/test_paper_runtime.py'
before_raw = git('show', f'{OLD}:{product}')
after_raw = (W / product).read_bytes()
new = b'            if previous is not None:\n'
old = b'            if previous is not None and previous() is not None:\n'
assert after_raw.count(new) == 1
assert after_raw.replace(new, old, 1) == before_raw
assert (W / store).read_bytes() == git('show', f'{OLD}:{store}')
old_test = ast.parse(git('show', f'{OLD}:{test}').decode('utf-8'))
new_test = ast.parse((W / test).read_text(encoding='utf-8'))
old_nodes, new_nodes = nodes(old_test), nodes(new_test)
assert all(new_nodes[name] == value for name, value in old_nodes.items())
new_only = sorted(set(new_nodes) - set(old_nodes))
assert new_only == ['test_issued_backend_tombstone_survives_gc_with_unchanged_completed_source']
imports = lambda t: [ast.dump(n, include_attributes=False) for n in ast.walk(t) if isinstance(n, (ast.Import, ast.ImportFrom))]
for path in (product, store, test):
    assert imports(ast.parse(git('show', f'{OLD}:{path}').decode('utf-8'))) == imports(ast.parse((W / path).read_text(encoding='utf-8')))
before_receipt = json.loads((Q / 'BEFORE_HOST_MEASUREMENT.json').read_text(encoding='utf-8'))
after_receipt = json.loads((Q / 'AFTER_HOST_MEASUREMENT.json').read_text(encoding='utf-8'))
assert before_receipt['exit'] == after_receipt['exit'] == 0
before_data, after_data = json.loads(before_receipt['stdout']), json.loads(after_receipt['stdout'])
assert before_data['source_head'] == OLD
assert before_data['source_sha256'] == sha(before_raw)
assert after_data['source_sha256'] == sha(after_raw)
assert before_data['unchanged_owner_no_ctor_replay_reminted'] is True
assert after_data['unchanged_owner_no_ctor_replay_reminted'] is False
assert not before_data['native_acceptance'] and not after_data['native_acceptance']
assert not before_data['SQL_or_network_or_native_owner'] and not after_data['SQL_or_network_or_native_owner']
record = {
    'utc': datetime.now(timezone.utc).isoformat(),
    'kind': 'SAME_BATCH_NONAUTHOR_FIXED_DELTA_SOURCE_REVIEW',
    'head': HEAD,
    'base': OLD,
    'working_tree': str(W),
    'clean': True,
    'files': {p: sha((W / p).read_bytes()) for p in (product, store, test)},
    'review_basis': 'Reuse integrated constructor-owner review cc79bd66725d63c6804d20266fe6d5404ad8b227cdce730dcaee8bde3347a757, original physical/issued-work review f88d90a1 and bounded concrete issuer design3410e466. No second broad source review or native replay.',
    'disposition': 'CLOSED0_SOURCE_ONLY',
    'closed': [{
        'id': 'NP-BACKEND-REISSUE-05',
        'reason': 'The persistent completed[source] non-None backend weakref is now an issuance tombstone regardless of target liveness. Original binding returning its still-live existing backend remains valid; after clearing source._native_backend and collecting the old backend, materialize rejects fresh issuance even with exact original Source/Writer/financial/Clock/witness. Construct wrapper cannot overwrite completed entry and retained original ctor cannot replace old witness. No path in the unchanged closure resets issued state for same source.',
        'causal_measurement': 'Actual exact78 metadata AST/declaration DATA cause retained: unchanged owner/no ctor replay remintedTrue before -> False after. Source sha hashes verified against actual old/new source. This is metadata-only host cause qualification, not actual Store/native SQL proof.',
        'product_inverse': 'ENTIRE product raw bytes exact78 after inverse of this ONE condition; actual Store file raw bytes exact78/75. All original canonical source-definition/callback/global checks, completed original Writer/financial/Clock witness, one-use invocation ticket, existing live-backend identity authentication and physical original post-FULL receipt lifetime edges unchanged.',
        'new_test': 'Read full real-native-fixture body: obtains genuine first backend through original native_binding, retains original owner/financial/Clock, clears only _native_backend, drops first backend and gc.collect then proves former weakref dead/all three identities exact, expects original backend already issued on actual original rebinding, and confirms None result/Writer open. Asyncio.to_thread keeps owner calls outside event loop. No changed timeout/assertions, fake owner, original ctor replay or financial replacement in this new case.'
    }],
    'open_source_findings': [],
    'invariants': {
        'old_top_level_test_nodes_ast_exact': len(old_nodes),
        'new_functions': new_only,
        'all_three_import_asts_exact': True,
        'original_store_bytes_exact': True,
        'physical_lifetime': 'Existing original backend/work/receipt remains strongly held while relevant; registered weakref still identifies it. Physical mode original witness/Store registry is independent of current owner/observer close/deadline. New tombstone only restricts additional issuance; no current lifetime guard added to physical accounting.',
        'collection': 'Global completion map weak source/witness/backend design remains unchanged; no new strong cycle/global owner pin introduced.'
    },
    'qualification': {'author_statics': 'Ruff/format/strictmypy3 GREEN retained; actual task import32 reused only after all3 current import AST exact; 221 catalogue anchors static only, not native H5.', 'native_new': '1 UNRUN', 'all_native': '75 UNRUN', 'affected_original_store_tests': '2 UNRUN/current-input qualification required', 'execution_by_reviewer': 'NONE: no import/test/native/Docker/router/SQL/network/effect execution.'},
    'remaining_acceptance': 'Source-only integrated origin review has no open finding. Default clean current-main pregate+printed all-owner affected leg, actual new/affected native controls, whole authoritative x86/ARM gates, exact train/main merge and full phase5/6 acceptance remain OPEN. CLOSED0_SOURCE is not product/native/phase acceptance.'
}
OUT.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert not git('status', '--porcelain')
print(str(OUT))
print('SHA256', sha(OUT.read_bytes()))
print('CLOSED0_SOURCE; old test nodes exact', len(old_nodes), '; new1/all75 nativeUNRUN')
