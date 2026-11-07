import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-issuer'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/backend-origin-remedy-v1/ctor-owner-replay'
HEAD = '78bf367ebf8597416d5031a0f4541a4958b68f75'
OLD = '75c5a4cd0ee77dc5833958482905249da96704ec'
OUT = Q / 'INDEPENDENT_OWNER_WITNESS_REVIEW_E11_OPEN1.json'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

assert not OUT.exists()
assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert not git('status', '--porcelain')
store = 'src/trader/store/repos/paper.py'
assert (W / store).read_bytes() == git('show', f'{OLD}:{store}')
test = 'tests/unit/service/test_paper_runtime.py'
old_ast = ast.parse(git('show', f'{OLD}:{test}').decode('utf-8'))
new_ast = ast.parse((W / test).read_text(encoding='utf-8'))
old_nodes = {node.name: ast.dump(node, include_attributes=False) for node in old_ast.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
new_nodes = {node.name: ast.dump(node, include_attributes=False) for node in new_ast.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
assert all(new_nodes[name] == node for name, node in old_nodes.items())
new_only = sorted(set(new_nodes) - set(old_nodes))
assert new_only == ['test_completed_constructor_clock_identity_cannot_be_replaced_before_binding', 'test_retained_original_constructor_cannot_remint_for_changed_completed_owner']
source = 'src/trader/risk/native_paper.py'
text = (W / source).read_text(encoding='utf-8')
assert 'if previous is not None and previous() is not None:' in text
assert 'completed[source] = (origin_ref, ref(backend))' in text
assert 'origin = require_instance(source, current=current)' in text
record = {
    'utc': datetime.now(timezone.utc).isoformat(),
    'kind': 'NONAUTHOR_INTEGRATED_SOURCE_REVIEW_SAME_BATCH_SUPPLEMENT',
    'source_head': HEAD,
    'base': OLD,
    'working_tree': str(W),
    'clean': True,
    'files': {p: sha((W / p).read_bytes()) for p in (source, store, test)},
    'design': 'Reuse CONCRETE_ISSUER_DESIGN_E11.json SHA3410e466; trusted actual loaded Store concrete module/class/functions/canonical constant boundary, not arbitrary sys.modules/globals replacement security.',
    'review_scope': 'Read fixed75->78 whole product/test delta, current entire concrete issuer/constructor/binding/materialize/authenticate, current NativePaperBackend ctor/current/restore/publish/physical checks, actual Store original constructor/native_binding/owner/current/physical/return/publish/capture paths. Prior full75 source review reused, no duplicate execution.',
    'source_closed': [
        {'id': 'NP-PHYSICAL-01', 'disposition': 'CLOSED_SOURCE_REUSED', 'reason': 'Actual Store post-FULL registry and immediate original account_physical remain byte exact; physical authentication checks registered original source/backend/witness independent of current owner/observer closed/deadline, and original receipt/Writer/work/capture digest registry remains required.'},
        {'id': 'NP-ISSUED-WORK-02', 'disposition': 'CLOSED_SOURCE_REUSED', 'reason': 'Immutable issued-work/provenance and actual physical-return registration remain unchanged from previous integrated review; no observer result pointer promoted to actual Store completion.'},
        {'id': 'NP-BACKEND-ORIGIN-03', 'disposition': 'COUNTERFEIT_BACKEND_REMEDY_SOURCE_QUALIFIED', 'reason': 'Canonical actual Store constant/class/original functions/global namespace plus actual completed instance and closed per-binding ticket reject donated callbacks/direct backend/exact-class shell/duplicate capsule before restore. Original Store ctor/binding bodies remain exact except original issuer(self) seam. This does not close same-source lifetime reissuance finding below.'},
        {'id': 'ORIGINAL_CTOR_CHANGED_OWNER_REPLAY', 'disposition': 'CLOSED_SOURCE_MEASURED_HOST_ONLY', 'reason': 'Completed immutable original Writer/financial/Clock witness is held by Source/backend, registry weakly references witness/backend; current binding/materialize/authenticate checks exact source witness/owner/financial and owner.clock. Actual original ctor replay changes financial even on same Writer, so new source cannot remint from old witness. Physical mode deliberately retains old original witness auth without current field requirement. Host before/after AST DATA measurements reused; no actual native acceptance.'}
    ],
    'open': [{
        'id': 'NP-BACKEND-REISSUE-05',
        'priority': 'P1',
        'file': source,
        'line': 1699,
        'finding': 'Dead weak backend reference is treated as never issued, so unchanged original completed source can mint a second backend.',
        'cause': 'materialize rejects only previous is not None AND previous() is not None. completed[source] keeps non-None weakref after first issuance; once that backend is unreachable, previous() becomes None and this check permits another issuance.',
        'actual_path': 'Genuine completed original Source/Writer/financial/Clock -> original native_binding -> actual first backend. Clear source._native_backend without changing original witness/owner/financial/Clock, drop former backend and collect it -> original native_binding wrapper require_instance succeeds -> actual original binding owner verification -> issue fresh invocation ticket -> materialize accepts dead previous weakref -> second backend becomes source._native_backend and passes current origin check.',
        'test_gap': 'New same_writer ctor replay case explicitly reconstructs paper.financial and asserts it changed; require_instance now rejects that financial change, so it cannot prove unchanged original-owner/financial backendGC tombstone. New Clock substitution test covers a separate identity change.',
        'required_next': 'Author measures exact original-source metadata/backend-GC causal case first under current no-guessing law, retains failure evidence, then persist issuance tombstone independent of weakref liveness. Do not weaken original physical registration or owner/current checks. Add genuine native control only under Root native turn.',
        'execution': 'SOURCE_FINDING_ONLY_NOT_RUN'
    }],
    'test_qualification': {'old_top_level_functions_classes_exact': len(old_nodes), 'new_functions': new_only, 'new_cases': 3, 'all_native_cases': 74, 'native': 'UNRUN', 'notes': 'Whole new test bodies read; actual native Source/Writer fixtures and retained original constructor invoked; original test AST nodes exact. Source witness identity/GC host measurement is metadata DATA only, not native SQL proof.'},
    'limits': 'No import/test/native/Docker/router/SQL/network/effect execution in this nonauthor review. Statics3/import32/221 anchor counts are author evidence, not replayed. No READY/merge/custody/phase acceptance; integrated origin remains OPEN1 until measured same-source reissuance remedy and actual required checks.'
}
OUT.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert not git('status', '--porcelain')
print(str(OUT))
print('SHA256', sha(OUT.read_bytes()))
print('SOURCE_ONLY OPEN1 NP-BACKEND-REISSUE-05; old nodes exact', len(old_nodes), '; new cases3/all74 native UNRUN')
