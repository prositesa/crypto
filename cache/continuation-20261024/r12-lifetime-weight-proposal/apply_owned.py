"""Apply only root-claimed files after exact preimage comparison."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).parent
WT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-phase4-integration')
proposal = json.loads((HERE / 'proposal.json').read_text())
targets = {}
for path in proposal['owned_paths']:
    original = (WT / path).read_bytes()
    assert hashlib.sha256(original).hexdigest() == proposal['base_sha256'][path], path
    content = (HERE / 'candidate' / path).read_text()
    if path.endswith('budget.py') and path.startswith('src/'):
        old = '_refund: _RefundReceipt | None = field(default=None, repr=False, compare=False)'
        assert content.count(old) == 1
        content = content.replace(old, old[:-1] + ', kw_only=True)', 1)
    if path.startswith('tests/'):
        old = '    assert ticket == old_shape\n'
        assert content.count(old) == 1
        content = content.replace(old, '''    assert Ticket.__match_args__ == ("number", "lane", "weight", "admitted_mono_ns")
    assert ticket == old_shape
''', 1)
    targets[path] = content
for path, content in targets.items():
    (WT / path).write_text(content, encoding='utf-8', newline='\n')
print(json.dumps({'status': 'OWNED2_APPLIED', 'pins': {
    p: hashlib.sha256((WT / p).read_bytes()).hexdigest() for p in targets}}))
