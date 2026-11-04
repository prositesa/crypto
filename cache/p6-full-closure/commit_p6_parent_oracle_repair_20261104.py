from pathlib import Path
import ast
from collections import Counter
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = root / '.claude/worktrees/wf_9d669769-6a3-9'
folder = root / '.cache/p6-full-closure/p6-worker-parent-death-20261104/native-oracle-repair'
folder.mkdir(exist_ok=True)
name = 'tests/unit/deploy/test_brain_worker_parent_death.py'
old = subprocess.check_output(['git', 'show', 'HEAD:' + name], cwd=work)
new = (work / name).read_bytes()
(folder / 'original-test.py').write_bytes(old)
before, after = ast.parse(old.decode('utf-8')), ast.parse(new.decode('utf-8'))
assertions = lambda tree: Counter(ast.dump(node) for node in ast.walk(tree) if isinstance(node, ast.Assert))
assert assertions(before) <= assertions(after)
for node in before.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name != '_scenario':
        actual = next(item for item in after.body if isinstance(item, type(node)) and item.name == node.name)
        assert ast.dump(node) == ast.dump(actual), node.name
proof = {'state': 'SOURCE_REPAIRED_NATIVE_PENDING', 'original_sha256': hashlib.sha256(old).hexdigest(), 'new_sha256': hashlib.sha256(new).hexdigest(), 'all_original_assertions_retained': True, 'other_function_AST_exact': True, 'original_native': {'x86': '4PASS0ddc3421', 'arm': '4FAIL889f8a54'}, 'cause': 'ENOENT at finally proc-child census. The trace does not establish kernel config or previous body success.', 'new_oracle': 'After actual known-positive-PID cleanup, native waitpid(-1,WNOHANG) must raise ECHILD. Returned0 orpositive fails. Available proc census still discovers adopted children. No missing proc path can imply empty success.', 'limitation': 'If proc census is unavailable, an unreported live orphan is detected as failure but cannot be identified/killed by this fixture. Early birth-report initialization cleanup remains unqualified debt; full Root/IMAGE/P0/phase not accepted.', 'checks': {'ruff': 0, 'format': 0, 'mypy': 0}, 'first_static_stops': 'Line wrap/PT017 repaired without assertion loss; explicit optional children annotation repairs mypy. Original failure outputs preserved in session.'}
(folder / 'PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n')
path = work / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
lines = text.splitlines()
indices = [i for i, line in enumerate(lines) if line.startswith('- **P6 actual worker parent-death kernel controls CURRENT')]
assert len(indices) == 1
lines[indices[0]] = '- **P6 actual worker parent-death kernel controls CURRENT (ROOT01a187fc / win-naji):** Original269/test589fe/helpercd242: x864 PASS0ddc3421, official ARM4 FAIL889f8a54 at finally proc-child census ENOENT; earlier body may be masked, no ARM assertion-pass/kernel-config inference. Test-only repair preserves all original assertions and every non-scenario function AST; available proc census still discovers adopted children, then actual known positive-PID waits and native ECHILD are mandatory, returned0/positive FAIL. Scoped static3 GREEN; original bytes/proof retained under native-oracle-repair. NEXT changed4 on BOTH platforms; no old4 automatic transfer. Unknown unreported orphan cannot be identified if census unavailable, remains explicit setup-fault cleanup debt, never empty-success. Helper/production unchanged; full Root birth/UID-drop/IMAGE/P0/final actual SIZE/gates/phase OPEN.'
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
subprocess.run(['git', 'add', '--', name, 'docs/HANDOFF.md'], cwd=work, check=True)
subprocess.run(['git', 'commit', '-m', 'test(deploy): require native ECHILD after worker cleanup'], cwd=work, check=True)
subprocess.run(['git', 'push', 'origin', 'HEAD'], cwd=work, check=True)
