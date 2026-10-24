"""Cache-only R12 source/fixture review; no project imports or execution."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
CACHE = ROOT / '.cache/continuation-20261024'
HERE = Path(__file__).parent
BASELINE = CACHE / 'linux-archives/P4-R12-PUBLIC-BOUNDARY-BASELINE/source'
V1 = HERE.parent / 'minimal-fix-proposal/risk_wiring.py'

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path): return json.loads(path.read_text(encoding='utf-8'))
def norm(node): return ast.dump(node, include_attributes=False)
def functions(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    found = {}
    def walk(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                found[name] = node
                walk(node.body, name + '.')
    walk(tree.body)
    return found

verification_path = HERE / 'verification.json'
verification = read(verification_path)
assert sha(verification_path) == 'ef4bb4d0128776f1d30073d2a7f6b60a1e97fc1d2418fb644b4b8b971e90e059'
assert sha(HERE / 'production-and-tests.patch') == verification['patch_sha256']
assert all(sha(HERE / rel) == pin for rel, pin in verification['files'].items())
source = 'src/trader/admin/ctl/risk_wiring.py'
support = 'tests/unit/ctl/risk_support.py'
test = 'tests/unit/ctl/test_risk_command.py'
new_source, v1 = functions(HERE / source), functions(V1)
new_support, old_support = functions(HERE / support), functions(BASELINE / support)
new_test, old_test = functions(HERE / test), functions(BASELINE / test)
old_listing = next(n for n in v1['_bootstrap_market'].body if isinstance(n, ast.For))
new_listing = next(n for n in new_source['_bootstrap_risk_listings'].body if isinstance(n, ast.For))
assert norm(old_listing) == norm(new_listing)
assert norm(old_support['PublicScenarioHttp.optional_response']) == norm(new_support['PublicScenarioHttp.optional_response'])
old_send = old_support['PublicScenarioHttp.send']
catalog = next(n for n in old_send.body if isinstance(n, ast.If) and ast.unparse(n.test) == "path.endswith('/exchangeInfo')")
payload_start = next(i for i, n in enumerate(catalog.body) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'document' for t in n.targets))
old_payload = catalog.body[payload_start:]
new_payload = new_support['PublicScenarioHttp.catalog_response'].body
assert [norm(n) for n in old_payload] == [norm(n) for n in new_payload]
test_deltas = sorted(k for k, v in old_test.items() if k in new_test and norm(v) != norm(new_test[k]))
assert test_deltas == ['test_r12_optional_public_read_failure_reaches_the_native_verdict']
name = test_deltas[0]
old_node, new_node = old_test[name], new_test[name]
old_body = []
for node in old_node.body:
    if isinstance(node, ast.Assert) and isinstance(node.test, ast.BoolOp) and isinstance(node.test.op, ast.And):
        old_body.extend(ast.Assert(test=value, msg=node.msg) for value in node.test.values)
    else:
        old_body.append(node)
assert [norm(n) for n in old_body] == [norm(n) for n in new_node.body]
assert norm(old_node.args) == norm(new_node.args)
assert [norm(n) for n in old_node.decorator_list] == [norm(n) for n in new_node.decorator_list]

result = {
    'status': 'INDEPENDENT_SOURCE_FIXTURE_ORACLE_REVIEW_CLOSED_NO_SOURCE_BLOCKER_NATIVE_RESULT_PENDING',
    'verification_sha256': sha(verification_path),
    'patch_sha256': sha(HERE / 'production-and-tests.patch'),
    'reviewed_final_pins': verification['files'],
    'listing_extraction_loop_AST_exact_to_v1': True,
    'fixture_catalogue_payload_body_AST_exact_to_test_only_native_baseline': True,
    'fixture_fault_response_method_AST_exact': True,
    'old_test_functions_changed': test_deltas,
    'sole_changed_test_body_exact_after_splitting_same_order_AND_assert': True,
    'reviewed_semantics': [
      '_optional_public catches only MarketRestError, returns actual None, and records fixed operation plus fault enum without response body/URL. It preserves local REJECTED with noHTTP and all unrelated exceptions on the original fatal path.',
      'Risk listing recovery remains sequential with the original bounded attempts, shared native budget, monotonic deadline and original owned publication checks. Extraction adds no catalog row authority or favorable fallback.',
      'Schedule, directD1 history fallback and requested depth retain unknown facts on declared public read errors. New helper does not substitute data, retimestamp inputs or manufacture an approval/refusal.',
      'Known nonTRADING snapshot skips depth so native status gates can judge it. This is distinct from an unanticipated native local argument REJECTED, which remains fatal.',
      'R12 _preview still builds and calls the real risk engine dry_run, preserves repository nonmutation/approval-none/dry_run/reservation checks, and computes weight from the actual owned pool. Only the fixed gap tuple is appended to CheckResult.',
      'The fixture keeps transport responses and measured source/time/publication paths. Its extracted fault dispatch increments physical catalog reads before the same publication boundary; payload construction and failure body are exact to the native test-only baseline.',
      'The six optional failure cases assert actual native result/exit mapping, dry_run, no reservation/writes, charged weight, fixed safe ASCII output and resource cleanup. NonTRADING asserts native rejection/no candidate depth; clock and unexpectedValueError retain noresult/exit4.',
    ],
    'scope_boundaries': [
      'The klines wrapper covers the explicit bootstrap D1 fallback; the market hub separate history-repair path is unchanged. Do not claim all hub klines errors or the original production ValueError cause fixed solely from this source review.',
      'The current tests do not directly inject MarketRestFault.REJECTED/http_statusNone into this wrapper; the narrow source rethrow is explicit. This is an additional coverage boundary, not a discovered source regression or reason to replay completed nine cases.',
      'Original public smoke exit4, UNKNOWN weight and production input availability remain unaccepted until separately evidenced. No forced exit3 or fake raw verdict was added.',
    ],
    'saved_baseline_not_reexecuted': verification['native_baseline'],
    'native_repair_result': 'Root owns the single current focused native9 execution; no result is inferred from static source review.',
    'execution': {'tests': 0, 'project_imports': 0, 'mutants': 0, 'docker': 0, 'network': 0, 'tracked_source_writes': 0},
}
out = HERE / 'mv14-source-review.json'
out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'path': str(out), 'sha256': sha(out)}))
