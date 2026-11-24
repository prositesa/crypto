"""Format and prove CACHE proposal only, preserving preliminary bytes/results."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-scaffold-reconcile-01a20b61'
I = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/portal-single-owner-v1'
O = I.with_name('portal-single-owner-v2')
P = 'scripts/linux_default_ca_control.py'
T = 'tests/unit/scaffold/test_default_ca_library_copy.py'
sha = lambda b: hashlib.sha256(b).hexdigest()
assert not O.exists()
O.mkdir(parents=True)
reports = []
for name, original in [(P, I / 'source' / P), (T, I / 'ordinary-control-proposal' / Path(T).name)]:
    destination = O / 'source' / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    raw = original.read_bytes()
    formatting = subprocess.run([str(C / '.venv/Scripts/ruff.exe'), 'format', '--stdin-filename', name, '-'], cwd=R, input=raw, capture_output=True)
    assert formatting.returncode == 0, formatting.stderr
    formatted = formatting.stdout
    assert ast.dump(ast.parse(raw)) == ast.dump(ast.parse(formatted))
    destination.write_bytes(formatted)
    for kind, args in [('format', ['format', '--check']), ('check', ['check', '--no-cache'])]:
        result = subprocess.run([str(C / '.venv/Scripts/ruff.exe'), *args, '--stdin-filename', name, '-'], cwd=R, input=formatted, capture_output=True)
        reports.append({'path': name, 'kind': kind, 'exit': result.returncode, 'stdout': result.stdout.decode(errors='replace'), 'stderr': result.stderr.decode(errors='replace')})
    assert all(row['exit'] == 0 for row in reports)
before = (I / 'before.py').read_bytes()
after = (O / 'source' / P).read_bytes()
(O / 'before.py').write_bytes(before)
patch = ''.join(difflib.unified_diff(before.decode().splitlines(True), after.decode().splitlines(True), fromfile='a/' + P, tofile='b/' + P)).encode()
(O / 'PORTAL_SINGLE_OWNER.patch').write_bytes(patch)
proof = json.loads((I / 'PROPOSAL.json').read_bytes())
proof.update({'after_sha256': sha(after), 'patch_sha256': sha(patch), 'formatting_only_AST_preserved': True, 'optional_test_path': T, 'optional_test_sha256': sha((O / 'source' / T).read_bytes()), 'optional_control_scope': 'Actual source table/loop read as DATA. Real ordinary own-UID Linux dirFD exclusive-create. No constructor, Root guards, ownership authority or installer execution. Source labels used as payload DATA, not product bytes.', 'optional_control_runtime': 'UNRUN; Root must explicitly grant sixth test path and Linux failed subset after full B terminal', 'preliminary_proposal_preserved': str(I)})
(O / 'PROPOSAL.json').write_bytes((json.dumps(proof, indent=2, sort_keys=True) + '\n').encode())
(O / 'RUFF.json').write_bytes((json.dumps(reports, indent=2, sort_keys=True) + '\n').encode())
mypy = subprocess.run([str(C / '.venv/Scripts/mypy.exe'), '--strict', '--cache-dir', str(O / 'mypy'), '--shadow-file', P, str(O / 'source' / P), P, str(O / 'source' / T)], cwd=R, capture_output=True)
(O / 'MYPY.json').write_bytes((json.dumps({'exit': mypy.returncode, 'stdout': mypy.stdout.decode(errors='replace'), 'stderr': mypy.stderr.decode(errors='replace'), 'runtime_executed': False}, indent=2) + '\n').encode())
print(json.dumps({'proposal': proof, 'mypy_exit': mypy.returncode, 'mypy_stdout': mypy.stdout.decode(errors='replace'), 'mypy_stderr': mypy.stderr.decode(errors='replace')}))
assert mypy.returncode == 0
