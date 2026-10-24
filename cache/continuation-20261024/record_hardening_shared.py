from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-p4-hardening'
cache = root / '.cache/continuation-20261024/hardening-recovery/shared'
names = ['src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_verify.py']
before = {name: ast.dump(ast.parse((tree / name).read_text(encoding='utf-8'))) for name in names}
ruff = root / '.venv/Scripts/ruff.exe'
checks = []
for command in ([str(ruff), 'check', *names], [str(ruff), 'format', '--check', *names]):
    proc = subprocess.run(command, cwd=tree, capture_output=True, text=True)
    checks.append({'command': command, 'exit_code': proc.returncode, 'output': proc.stdout + proc.stderr})
if checks[-1]['exit_code']:
    proc = subprocess.run([str(ruff), 'format', *names], cwd=tree, capture_output=True, text=True, check=True)
    checks.append({'command': 'ruff format (AST-preserving)', 'exit_code': proc.returncode, 'output': proc.stdout + proc.stderr})
    assert all(ast.dump(ast.parse((tree / name).read_text(encoding='utf-8'))) == before[name] for name in names)
    proc = subprocess.run([str(ruff), 'format', '--check', *names], cwd=tree, capture_output=True, text=True)
    checks.append({'command': 'ruff format --check after formatting', 'exit_code': proc.returncode, 'output': proc.stdout + proc.stderr})
text = (tree / names[0]).read_text(encoding='utf-8')
verify = (tree / names[1]).read_text(encoding='utf-8')
assert 'BracketSource.VENUE_PUBLIC_READ: 1' in verify
assert 'unit_margin_exact' not in text
assert 'exact=None' in text and 'step=self.spec.market_step' in text
receipt = {
    'before': {'risk_evaluate.py': '240e32d136c75089b1cf0d696a539deed5d6a603453a09f294d5bd4e7ea4d16e', 'risk_verify.py': '449fe86a1e16d046b7f7394d9a54c8aeb1ff99f74504cc72582a04a71a514cb6'},
    'patches': [{'label': label, 'sha256': hashlib.sha256((cache / (label + '-shared.patch')).read_bytes()).hexdigest()} for label in ('H1', 'H2')],
    'after': {name: hashlib.sha256((tree / name).read_bytes()).hexdigest() for name in names},
    'preserved_public_provenance_rank': True,
    'migration_fixes': ['Effective LIMIT native cap builder for non-management MARKET with original MARKET step.', 'Management clears entry exact uses after substituting held unit row.'],
    'checks': checks,
    'note': 'Both patches applied once. Initial receipt-only assertion used GuardOrigin instead of BracketSource; corrected offline without reapplying patches or rerunning tests.'
}
(cache / 'applied-result.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt, indent=2))
assert all(check['exit_code'] == 0 for check in checks)
