"""Only grouping of one new mutant string; preserve refused static and adapter inputs."""
from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-runtime-next-v1/root-architecture-client-v1/review-repair-v1'
D = R / '_wf/codex-01a187fc'
P = W / 'tests/architecture/test_tripwires.py'
N = E / 'literal-grouping-repair-v1'
assert not N.exists()
N.mkdir()
raw = P.read_bytes()
(N / 'BEFORE.py').write_bytes(raw)
source = raw.decode('utf-8').replace('\r\n', '\n')
old = ('            "def _require(*, condition: bool) -> None:\\n    condition = True\\n    "\n'
       '            "if not condition:",\n')
new = ('            (\n'
       '                "def _require(*, condition: bool) -> None:\\n    condition = True\\n    "\n'
       '                "if not condition:"\n'
       '            ),\n')
assert source.count(old) == 1
updated = source.replace(old, new, 1)
assert ast.dump(ast.parse(source)) == ast.dump(ast.parse(updated))
nl = '\r\n' if b'\r\n' in raw else '\n'
P.write_bytes(updated.replace('\n', nl).encode('utf-8'))
host = D / 'run_portal_core_architecture_repair_ast_controls_20261113.py'
before = host.read_bytes()
text = before.decode('utf-8')
assert text.count('static-001/RESULT.json') == 1
text = text.replace('static-001/RESULT.json', 'static-002/RESULT.json', 1)
ast.parse(text)
target = D / 'run_portal_core_architecture_repair_ast_controls_v2_20261113.py'
assert not target.exists()
target.write_bytes(text.encode('utf-8'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
(N / 'PROOF.json').write_text(json.dumps({'source_AST_exact': ast.dump(ast.parse(source)) == ast.dump(ast.parse(updated)),
                                       'host_predecessor_sha256': sha(before), 'host_after_sha256': sha(target.read_bytes()),
                                       'host_only_static_receipt_binding': ['static-001/RESULT.json', 'static-002/RESULT.json'],
                                       'host_whole_byte_inverse_exact': text.replace('static-002/RESULT.json', 'static-001/RESULT.json', 1).encode('utf-8') == before}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'source_after_sha256': sha(P.read_bytes()), 'host_v2_sha256': sha(target.read_bytes())}))
