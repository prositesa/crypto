import ast
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
cache = Path(__file__).parent
test = 'tests/unit/execution/test_ownership_supplier.py'
old = subprocess.check_output(['git', 'show', 'HEAD:' + test], cwd=root).decode('utf-8')
current = (root / test).read_text(encoding='utf-8')
before = ast.parse(old)
after = ast.parse(current)
nodes = {node.name: ast.dump(node, include_attributes=False) for node in after.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
checked = []
for node in before.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        if nodes.get(node.name) != ast.dump(node, include_attributes=False):
            raise SystemExit('OLD_NODE_CHANGED:' + node.name)
        checked.append(node.name)
for node in ast.walk(after):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
        names = ast.literal_eval(node.args[0])
        if isinstance(names, str):
            names = names.split(',')
        if 'request' in [name.strip() for name in names]:
            raise SystemExit('RESERVED_PARAMETER')
paths = ['src/trader/store/repos/execution.py', test]
result = {'status': 'SOURCE_WIP_NOT_READY', 'head_before': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(), 'files': {p: hashlib.sha256((root/p).read_bytes()).hexdigest() for p in paths}, 'old_named_nodes_exact': checked, 'new_cases': 9, 'native': 'UNRUN', 'static': 'Ruff/format/strict mypy both files PASS', 'remaining': ['actual same-FULL writer and live Source authorization', 'rollback/forgery/partial/cancel and actual reader compatibility controls', 'full native publisher and integrated gates/review'], 'permission': 'DATA codec/history hashes are not adoption authority; no DELETE/schema/base/authorizer/Portfolio changes'}
(cache/'CODEC_HISTORY_WIP_PROOF.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'status':result['status'],'old_nodes':len(checked),'new_cases':9}))
handoff = root/'docs/HANDOFF.md'
text = handoff.read_text(encoding='utf-8')
start = text.index('P6 is RUNNING, NOT READY. The claimed append-only position-absence')
end = text.index('\n\n', start)
text = text[:start] + ('P6 is RUNNING, NOT READY. The claimed append-only position-absence codec/history source is now authored. Strict replay binds the actual before row/hash/audit sequence, derived financial projection, adjacent proof/effect and unique later full-pass references; old or borrowed references and unmatched effects refuse. The materialized position map must match its audited history. No exchange zero is fabricated: derived market facts remain unknown, and conservative reservations remain unchanged. All 30 old named whole-test nodes are exact. New DATA roundtrip plus eight donated/foreign-fact negatives are UNRUN. Ruff, format and strict mypy pass both changed files. This is deliberate source WIP, not adoption authority or readiness: actual same-FULL writer/Source custody, rollback/cancel/forgery controls and original reader compatibility remain to implement. Schema, trigger, base, authorizer, Portfolio and trade_wiring are unchanged. No native slot was used. Evidence: native-position-absence-preflight-v1/CODEC_HISTORY_WIP_PROOF.json. Next: connect the actual complete native publisher without accepting hash or audit DATA as authority.') + text[end:]
lines = text.splitlines()
for index, line in enumerate(lines):
    if line.startswith('| E13/E17 native reconciliation runtime |'):
        lines[index] = '| E13/E17 native reconciliation runtime | P6 / p6_parent_failure_cleanup / win-naji | RUNNING, NOT READY. Append-only absence codec/history authored; static2 pass, old30 nodes exact, new9 DATA controls UNRUN. Actual owned FULL writer/Source and reader/rollback/cancel controls remain unfinished. No native dispatch or acceptance. Orders6 and prior receipts remain bounded. |'
    elif line.startswith('- P6 claims the exact append-only absence companion'):
        lines[index] = '- P6 authored append-only absence codec/history WIP with strict paired references and actual position-history comparison. Static2 pass; old30 nodes exact and new9 DATA controls UNRUN. Actual FULL publisher/Source custody remains open; no schema/delete/hold changes or acceptance.'
handoff.write_text('\n'.join(lines)+'\n', encoding='utf-8')
