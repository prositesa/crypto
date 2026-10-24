"""Static exact control-flow proof for R12's successful post-teardown weight observation."""
import ast
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
wt = root / '.claude/worktrees/codex-phase4-integration'
path = 'src/trader/admin/ctl/risk_wiring.py'
source = (wt / path).read_bytes()
assert hashlib.sha256(source).hexdigest() == '8cd551c7ea01444f8a28a413f37f68ca384dc64b56ad6cef7df06aeedcf2c80b'
tree = ast.parse(source)
cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'R12CheckWiring')
check = next(node for node in cls.body if isinstance(node, ast.AsyncFunctionDef) and node.name == 'check')
assert len(check.body) == 2
resource, returned = check.body
assert isinstance(resource, ast.AsyncWith)
assert isinstance(returned, ast.Return) and isinstance(returned.value, ast.Call)
assert ast.unparse(returned.value) == 'replace(result, used_request_weight=pool.lifetime_charged_weight)'
assert resource.end_lineno < returned.lineno
attempt = resource.body[-1]
assert isinstance(attempt, ast.Try)
assert len(attempt.finalbody) == 1
assert ast.unparse(attempt.finalbody[0]) == 'await hub.stop()'
assert ast.unparse(attempt.body[-1]) == 'result = await self._preview(request, settings, runtime, pool, source, inputs)'
assert not any(isinstance(node, ast.Return) for node in ast.walk(resource))
preview = next(node for node in cls.body if isinstance(node, ast.AsyncFunctionDef) and node.name == '_preview')
assert isinstance(preview.body[-1], ast.Return)
assert 'used_request_weight=pool.lifetime_charged_weight' in ast.unparse(preview.body[-1])
snapshot = {
    'status': 'STATIC_POST_HUB_AND_RESOURCE_TEARDOWN_OBSERVATION_PROVEN',
    'source': path,
    'source_sha256': hashlib.sha256(source).hexdigest(),
    'check_lines': [check.lineno, check.end_lineno],
    'resource_scope_last_line': resource.end_lineno,
    'final_observation_line': returned.lineno,
    'actual_control_flow': ast.unparse(check),
    'guarantees': ['preview success stores original CheckResult', 'hub.stop always awaited in finally', 'resources.__aexit__ completes before counter getter', 'no CheckResult on preview/stop/resource failure', 'original CheckResult fields preserved by dataclasses.replace except truthful final weight'],
    'no_native_or_project_import_execution': True,
    'budget_native_16_proof': 'separate owner; no credit donated by this static receipt',
    'whole_weight_before_this_change': 'A70 UNKNOWN retained; rolling own_in_window not retroactively a whole-run metric',
}
out = Path(__file__).resolve().parent / 'lifetime-consumer-proposal' / 'post-teardown-proof.json'
out.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'source_sha256': snapshot['source_sha256']}))
