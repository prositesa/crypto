import ast
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
label = 'tests/unit/service/test_native_system_query.py'
before = subprocess.check_output(['git', 'show', 'HEAD:' + label], cwd=root).decode('utf-8')
after = (root / label).read_text(encoding='utf-8')
a, b = ast.parse(before), ast.parse(after)
changes = 0
for old, new in zip(ast.walk(a), ast.walk(b)):
    # Compared below after removing only the new original-stage assertion message.
    pass
for node in ast.walk(b):
    if isinstance(node, ast.Assert) and isinstance(node.msg, ast.Tuple):
        if node.msg.elts and isinstance(node.msg.elts[0], ast.Constant) and node.msg.elts[0].value == 'original Engine SYSTEM phase':
            node.msg = None
            changes += 1
assert changes == 1
assert ast.dump(a, include_attributes=False) == ast.dump(b, include_attributes=False)
q = Path(__file__).parent
(q / 'SYS_FAILURE_DIAGNOSTIC_PROOF.json').write_text(json.dumps({
    'scope': 'one unchanged original stage predicate; lazy failure message only',
    'whole_module_inverse': True, 'source_sha256': hashlib.sha256((root / label).read_bytes()).hexdigest(),
    'product_checkpoint': '4e35a2cde', 'native': 'UNRUN',
    'prior_pg': '63086 input-changed while running; preserved UNQUALIFIED, never native readiness',
}, indent=2) + '\n', encoding='utf-8')
p = root / 'docs/HANDOFF.md'
text = p.read_text(encoding='utf-8')
text = text.replace('## Now\n', '## Now\n\n- **SAME134 diagnostic preparation:** original SYS94 stage assertion unchanged; lazy fixed report status/code/row-state/purpose/scope/origin/emitter metadata message added, no payload/method replacement. Whole test-module inverse and Ruff/mypy PASS; product4e35 exact. Original native rowsEMPTY cause remains UNKNOWN. HOST PG63086 was still running when this test-only input changed: retain original log as INPUT_CHANGED/UNQUALIFIED; fresh clean checkpoint/current-input PG required, no native launched.\n', 1)
text = text.replace('Next current merged-input PG, Root coordinated new38', 'Next fresh clean current-input PG after explicit63086 input-change qualification, Root coordinated new38')
p.write_text(text, encoding='utf-8')
print('one-message whole-module inverse PASS; product unchanged')
