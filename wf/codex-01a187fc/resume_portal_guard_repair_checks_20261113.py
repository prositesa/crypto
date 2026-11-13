"""Resume only exact partial adapter preparation after a checked ambiguous-anchor refusal."""
from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
D = R / '_wf/codex-01a187fc'
N = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-runtime-next-v1/root-architecture-client-v1/review-repair-v1/checks-preparation-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
refused = D / 'prepare_portal_guard_repair_checks_20261113.py'
failure = {'exit': 1, 'workflow_sha256': sha(refused.read_bytes()),
           'reason': "AssertionError: ('run_portal_core_architecture_ast_controls_20261113.py', 'p6-portal-core-')",
           'actual_anchor_occurrences': 2, 'effect': 'Static checks not launched; first two exact derived scripts preserved. No Git or product runtime.'}
assert not (N / 'REFUSAL.json').exists()
(N / 'REFUSAL.json').write_text(json.dumps(failure, indent=2) + '\n', encoding='utf-8')
derivatives = [
    ('portal_architecture_static2_20261113.py', 'portal_architecture_repair_static1_20261113.py', [
        ("root-architecture-client-v1'", "root-architecture-client-v1/review-repair-v1'"),
        ("names = ['tests/architecture/rules/scope_portal.py', 'tests/architecture/test_tripwires.py']", "names = ['tests/architecture/test_tripwires.py']"),
    ]),
    ('portal_core_architecture_ast_controls_linux_20261113.py', 'portal_core_architecture_repair_ast_controls_linux_20261113.py', [
        ('len(set(faults)) == 16', 'len(set(faults)) == 19'),
    ]),
    ('run_portal_core_architecture_ast_controls_20261113.py', 'run_portal_core_architecture_repair_ast_controls_20261113.py', [
        ("root-architecture-client-v1'", "root-architecture-client-v1/review-repair-v1'"),
        ('portal_core_architecture_ast_controls_linux_20261113.py', 'portal_core_architecture_repair_ast_controls_linux_20261113.py'),
        ('static-002/RESULT.json', 'static-001/RESULT.json'),
        ("'--name', 'p6-portal-core-' + sys.argv[1]", "'--name', 'p6-portal-core-review-' + sys.argv[1]"),
    ]),
]
rows = []
for old_name, new_name, edits in derivatives:
    before = (D / old_name).read_bytes()
    source = before.decode('utf-8')
    for old, new in edits:
        assert source.count(old) == 1
        source = source.replace(old, new, 1)
    ast.parse(source)
    inverse = source
    for old, new in reversed(edits):
        assert inverse.count(new) == 1
        inverse = inverse.replace(new, old, 1)
    assert inverse.encode('utf-8') == before
    target = D / new_name
    encoded = source.encode('utf-8')
    if target.exists():
        assert target.read_bytes() == encoded
    else:
        target.write_bytes(encoded)
    rows.append({'predecessor': old_name, 'predecessor_sha256': sha(before), 'derived': new_name,
                 'derived_sha256': sha(encoded), 'edits': edits, 'whole_byte_inverse_exact': inverse.encode('utf-8') == before})
result = {'refusal_sha256': sha((N / 'REFUSAL.json').read_bytes()), 'adapters': rows,
          'portal_source_W_unchanged': "W = R / '.claude/worktrees/p6-portal-core-ipc'" in (D / derivatives[-1][1]).read_text(encoding='utf-8')}
assert result['portal_source_W_unchanged']
assert not (N / 'RESULT.json').exists()
(N / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'result_sha256': sha((N / 'RESULT.json').read_bytes()), 'partial_bytes_resumed_exact': True}))
