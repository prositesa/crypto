"""Seal a failure-only observation seam and source raise candidates, without network."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ROOT = BASE.parents[2]
SOURCE = ROOT / '.cache/continuation-20261024/linux-archives/P4-INDEP-BASELINE/source'


def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


trace = HERE / 'trace_cli.py'
compile(trace.read_bytes(), str(trace), 'exec', dont_inherit=True)
tree = ast.parse((SOURCE / 'src/trader/admin/ctl/risk_wiring.py').read_bytes())
candidates = []
for node in ast.walk(tree):
    if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and isinstance(node.exc.func, ast.Name) and node.exc.func.id == 'ValueError':
        candidates.append({'line': node.lineno, 'expression': ast.unparse(node.exc), 'not_observed_cause': True})
path = SOURCE / 'scripts/linux_gate.py'
spec = importlib.util.spec_from_file_location('r12_diag_pinned_gate_prepare', path)
assert spec is not None and spec.loader is not None
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
command = gate.inner_command('run', rest=('python', '/diagnostic/trace_cli.py'))
receipt = {
    'status': 'FAILURE_ONLY_TRACE_SOURCE_PREPARED_ROOT_REVIEW_REQUIRED_BEFORE_NETWORK',
    'trace': pin(trace), 'source_head': '59ac6ae2515365fbd17cb19191cd3c356742e8d4',
    'source_manifest_sha256': '734ca39ea3440ba233c93efc56ed031593c0514b081596baf92f2dd8f8660d86',
    'original_failure_result': pin(BASE / 'runs/check/result.json'),
    'original_raw_public_exit4_weight_unknown': True,
    'plausible_source_only_ValueError_raise_sites': candidates,
    'plausible_sites_limit': 'These are direct risk_wiring raises only, not an exhaustive caller closure or observed failure. HubRiskInputs.now can refuse absent native corrected time; _preview can refuse absent guard/book. Config/parser validation already passed, but original actual cause is unknown without a trace.',
    'diagnostic_native_inner_command': command,
    'same_original_native_module_argv': ['python', '-m', 'trader.admin.ctl', 'risk', 'check', '--intent', 'tests/integration/risk/data/intent_btc_long.json'],
    'explicit_observer_delta': 'runpy invokes the unchanged module with the same arguments under sys.settrace; native exception-only tracing is limited to /work/src/trader/ and /work/src/trader_domain/. Lines/opcodes disabled, bounded last64 events, only ValueError/ValidationError names. Full public resources/defaults/clock/limits remain native. This is DIAGNOSTIC, never the original operator-run/timing/weight acceptance.',
    'message_privacy': 'Only exact static ValueError literals present in their own native traceback source may be emitted; dynamic messages and ValidationError detail values are redacted. Never read frame locals, headers, config or credentials.',
    'mounts': ['unchanged readonly immutable /src', 'unchanged anonymous /scratch', 'same reviewed readonly public bootstrap at /etc/trader/bootstrap.toml', 'one extra readonly cache trace file at /diagnostic/trace_cli.py'],
    'resources': {'image': 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba', 'network': True, 'user': gate.CONTAINER_USER, 'memory': gate.MEMORY_LIMIT, 'timeout_s': gate.PYTEST_TIMEOUT_S, 'slots': gate.SLOT_COUNT},
    'source_pins': {rel: pin(SOURCE / rel)['sha256'] for rel in ('scripts/linux_gate.py', 'src/trader/admin/ctl/risk_wiring.py', 'src/trader/admin/ctl/risk.py', 'src/trader/admin/ctl/virtual_account.py', 'src/trader/risk/memory_store.py')},
    'bootstrap': pin(BASE / 'preparation/bootstrap.public.toml'),
    'network_or_native_tests_runs': 0, 'tracked_source_gate_test_or_router_changes': 0,
    'next': 'Root reviews trace source/pin and releases one diagnostic public check only; no limits replay or production edit/catch normalization. Preserve exact original CLI4/weightUNKNOWN and trace-source/module/runtime before-after proof.',
}
target = HERE / 'source-review.json'
with target.open('xb') as stream:
    stream.write((json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii'))
print(json.dumps({'trace': pin(trace), 'review': pin(target), 'candidates': candidates}))
