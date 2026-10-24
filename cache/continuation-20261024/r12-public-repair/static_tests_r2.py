"""Recheck only the two fixture/assertion files changed after first static run."""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
FILES = ('tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py')
run = HERE / 'static-r2'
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


class SplitAnd(ast.NodeTransformer):
    def visit_Assert(self, node):
        if isinstance(node.test, ast.BoolOp) and isinstance(node.test.op, ast.And):
            assert node.msg is None
            return [ast.Assert(test=value, msg=None) for value in node.test.values]
        return node


def normalized(raw):
    return ast.dump(SplitAnd().visit(ast.parse(raw)), include_attributes=False)


assert normalized((baseline / FILES[0]).read_bytes()) == normalized((WT / FILES[0]).read_bytes())
old = ast.parse((baseline / FILES[1]).read_bytes())
new = ast.parse((WT / FILES[1]).read_bytes())


def method(tree, cls, name):
    owner = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == cls)
    return next(node for node in owner.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)


old_send = method(old, 'PublicScenarioHttp', 'send')
catalog_if = next(node for node in old_send.body if isinstance(node, ast.If) and isinstance(node.test, ast.Call) and ast.unparse(node.test) == "path.endswith('/exchangeInfo')")
document_start = next(i for i, node in enumerate(catalog_if.body) if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'document' for target in node.targets))
assert ast.dump(ast.Module(body=catalog_if.body[document_start:], type_ignores=[]), include_attributes=False) == ast.dump(ast.Module(body=method(new, 'PublicScenarioHttp', 'catalog_response').body, type_ignores=[]), include_attributes=False)
assert ast.dump(method(old, 'PublicScenarioHttp', 'optional_response'), include_attributes=False) == ast.dump(method(new, 'PublicScenarioHttp', 'optional_response'), include_attributes=False)
source_pin = hashlib.sha256((WT / 'src/trader/admin/ctl/risk_wiring.py').read_bytes()).hexdigest()
assert source_pin == json.loads((HERE / 'static-r1/receipt.json').read_bytes())['files']['src/trader/admin/ctl/risk_wiring.py']
receipt = {'status': 'SCOPED_TEST_STATIC_R2_TERMINAL', 'tools': results, 'files': {rel: hashlib.sha256((WT / rel).read_bytes()).hexdigest() for rel in FILES}, 'source_unchanged_from_static_r1': source_pin, 'reused_production_Ruff_format_mypy_PASS': True, 'test_module_AST_same_under_exact_AND_assert_split': True, 'catalog_fixture_payload_body_AST_exact_after_extraction': True, 'fault_response_method_AST_unchanged': True, 'original_native7RED_and2PASS_not_repeated': True, 'no_native_or_network_execution': True}
(run / 'receipt.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps(receipt))
raise SystemExit(max(row['exit'] for row in results.values()))
