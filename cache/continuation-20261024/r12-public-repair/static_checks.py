"""Scoped static tools and byte/AST reuse proofs for only the three owned R12 paths."""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
FILES = ('src/trader/admin/ctl/risk_wiring.py', 'tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py')
run = HERE / 'static-r1'
run.mkdir(exist_ok=False)
env = os.environ.copy()
env.update({'PYTHONPATH': str(WT / 'src') + os.pathsep + str(WT), 'PYTHONDONTWRITEBYTECODE': '1', 'MYPY_CACHE_DIR': str(run / 'mypy-cache')})
commands = {
    'ruff': [str(ROOT / '.venv/Scripts/ruff.exe'), 'check', *FILES],
    'format': [str(ROOT / '.venv/Scripts/ruff.exe'), 'format', '--check', *FILES],
    'mypy': [str(ROOT / '.venv/Scripts/python.exe'), '-m', 'mypy', '--strict', *FILES],
}
results = {}
for name, command in commands.items():
    with (run / (name + '.log')).open('xb') as stream:
        result = subprocess.run(command, cwd=WT, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=240, check=False)
    results[name] = {'exit': result.returncode, 'command': command, 'log_sha256': hashlib.sha256((run / (name + '.log')).read_bytes()).hexdigest()}
    print(name + ': ' + str(result.returncode), flush=True)
baseline = ROOT / '.cache/continuation-20261024/linux-archives/P4-R12-PUBLIC-BOUNDARY-BASELINE/source'
test_ast_same = {rel: ast.dump(ast.parse((baseline / rel).read_bytes()), include_attributes=False) == ast.dump(ast.parse((WT / rel).read_bytes()), include_attributes=False) for rel in FILES[1:]}
v1 = (HERE / 'minimal-fix-proposal/risk_wiring.py').read_text(encoding='utf-8')
start = v1.index('    rest = runtime.clock_bundle.market\n', v1.index('async def _bootstrap_market('))
stop = v1.index('    inputs.schedule = await _optional_public(', start)
expected_body = ast.parse('if True:\n' + v1[start:stop]).body[0].body
actual = ast.parse((WT / FILES[0]).read_bytes())
helper = next(node for node in actual.body if isinstance(node, ast.AsyncFunctionDef) and node.name == '_bootstrap_risk_listings')
helper_body_same = ast.dump(ast.Module(body=helper.body, type_ignores=[]), include_attributes=False) == ast.dump(ast.Module(body=expected_body, type_ignores=[]), include_attributes=False)
assert all(test_ast_same.values()) and helper_body_same
receipt = {'status': 'SCOPED_STATIC_TERMINAL', 'tools': results, 'files': {rel: hashlib.sha256((WT / rel).read_bytes()).hexdigest() for rel in FILES}, 'baseline_test_AST_identical_after_formatter': test_ast_same, 'extracted_listing_loop_body_AST_identical_to_approved_v1': helper_body_same, 'no_native_functional_or_network_runs': True, 'original_Windows_baseline': 'collectionfcntlINFRA0; root native9 is causal authority'}
(run / 'receipt.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps(receipt))
raise SystemExit(max(row['exit'] for row in results.values()))
