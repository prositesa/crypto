"""Pinned real registered task tree, original router-pytest, no source mutations."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO').resolve()
tree, archive = (Path(v).resolve() for v in sys.argv[1:3])
label = sys.argv[3]
nodes = ["scripts/linux_gate.py", "scripts/linux_si9_root_control.py"]
assert (tree.is_relative_to(root) or tree == Path(
    'C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO').resolve())
assert archive.is_relative_to(root / '.cache')
assert label.replace('-', '').isalnum() and nodes
m = json.loads((archive / 'manifest.json').read_text(encoding='utf-8'))
pins = m['files']

def git(*args):
    return subprocess.check_output(['git', *args], cwd=tree, text=True).strip()

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

assert Path(git('rev-parse', '--path-format=absolute', '--git-common-dir')).resolve() == root / '.git'

def check():
    return (git('rev-parse', 'HEAD') == m['head']
            and not git('status', '--porcelain', '-uno')
            and all(digest(tree / n) == h for n, h in pins.items())
            and all(digest(archive / 'source' / n) == h for n, h in pins.items())
            and digest(archive / 'source.zip') == m['archive_sha256'])

assert check(), 'original Git HEAD/index/actual source/archive identity failure'
for selector in nodes:
    filename, _, suffix = selector.partition('::')
    path = tree / filename
    assert path.resolve().is_relative_to(tree) and path.is_file()
    syntax = ast.parse(path.read_text(encoding='utf-8'))
    if suffix:
        name = suffix.split('[', 1)[0]
        assert any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and n.name == name for n in syntax.body)
    for n in ast.walk(syntax):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and n.func.attr == 'parametrize' and n.args):
            names = n.args[0]
            if isinstance(names, ast.Constant) and isinstance(names.value, str):
                values = names.value.split(',')
            elif isinstance(names, (ast.Tuple, ast.List)):
                values = [v.value for v in names.elts if isinstance(v, ast.Constant)]
            else:
                continue
            assert 'request' not in [str(v).strip() for v in values]

log = archive / (label + '.log')
assert not log.exists(), 'never overwrite evidence'
command = [sys.executable, '-I', str(tree / 'scripts/linux_gate.py'),
           'router-pytest', '--leg', 'A', '--root-control', 'si9-fd3', '--label', label]
with log.open('w', encoding='utf-8') as handle:
    done = subprocess.run(command, cwd=tree, stdout=handle, stderr=subprocess.STDOUT)
held = check()
runs = sorted((tree / '.cache/linux-gate' / label).glob('run-*/summary.json'))
summary = json.loads(runs[-1].read_text(encoding='utf-8')) if runs else {}
strict = (summary.get('verdict') == 'GREEN' and summary.get('machine') == 'aarch64'
          and summary.get('router', {}).get('removed') is True
          and summary.get('pack', {}).get('files') == len(pins)
          and summary.get('pack', {}).get('skipped') == 0
          and summary.get('root_control', {}).get('python_version') == '3.14.8')
qualified = done.returncode == 0 and held and strict
record = {'head': m['head'], 'exit': done.returncode,
          'source_archive_identity_held_before_after': held, 'qualified': qualified,
          'literal_AST_preflight': True, 'fixed_entrypoints': nodes, 'official_summary': summary,
          'strict_native_control_summary': strict,
          'log_sha256': digest(log), 'phase_closed': False,
          'state': 'MECHANICAL_NATIVE_ROOT_ONLY' if qualified
                   else 'RED_OR_UNQUALIFIED'}
(archive / (label + '-result.json')).write_text(
    json.dumps(record, indent=2), encoding='utf-8')
print(json.dumps(record), flush=True)
print(log.read_text(encoding='utf-8')[-5000:], flush=True)
raise SystemExit(0 if qualified else 1)
