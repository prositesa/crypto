"""Independent read-only source/reuse/raw audit of the portable cache foundation."""
import ast
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
packet_path = here / 'packet.json'
assert sha(packet_path) == 'de8b92c6fc5815073fdd30f090dcb1cdd1637f8b3ff7b27dfdb6b7988d59af28'
packet = json.loads(packet_path.read_text())
for name, digest in packet['candidate_pins'].items():
    assert sha(here / 'source' / name) == digest
for name, digest in packet['evidence_raw_pins'].items():
    assert sha(here / name) == digest
reuse = json.loads((here / 'reuse-proof-final.json').read_text())
class Normalize(ast.NodeTransformer):
    def visit_Constant(self, node):
        if isinstance(node.value, str):
            node.value = node.value.replace('trader.admin.vault', 'trader_safebox.vault')
            node.value = node.value.replace('trader.config.secret_scan', 'trader_safebox.vault.secret_scan')
        return node
    def visit_ImportFrom(self, node):
        if node.module:
            node.module = node.module.replace('trader.admin.vault', 'trader_safebox.vault')
            node.module = node.module.replace('trader.config.secret_scan', 'trader_safebox.vault.secret_scan')
        return node
    def generic_visit(self, node):
        node = super().generic_visit(node)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
                node.body = node.body[1:]
        return node
def tree(path):
    return Normalize().visit(ast.parse(path.read_text()))
for name, row in reuse['production'].items():
    original = root / row['origin']
    candidate = here / 'source' / name
    assert sha(original) == row['origin_sha256']
    assert sha(candidate) == row['candidate_sha256']
    assert ast.dump(tree(original)) == ast.dump(tree(candidate))
for name, row in reuse['tests'].items():
    if 'retained_functions' not in row:
        continue
    origin = row.get('origin', name)
    target = name if 'origin' in row else 'tests/safebox/vault/test_secret_scan.py'
    original = {n.name: ast.dump(n) for n in tree(root / origin).body if isinstance(n, ast.FunctionDef)}
    candidate = {n.name: ast.dump(n) for n in tree(here / 'source' / target).body if isinstance(n, ast.FunctionDef)}
    assert all(original[n] == candidate[n] for n in row['retained_functions'])
runtime = []
for run, machine in (('run0001', 'x86_64'), ('run0003', 'aarch64')):
    for leg in ('A', 'B'):
        text = (here / 'runs' / run / ('pytest-' + leg + '.stdout.txt')).read_text()
        rows = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in text.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
        assert len(rows) == 1
        row = rows[0]
        assert row['machine'] == machine and row['python'].startswith('3.14.8 ')
        assert row['cases'] == 125 and row['exit'] == row['failures'] == row['errors'] == row['skips'] == 0
        assert row['utf8_mode'] == (leg == 'B') and row['uid'] == 1000 and row['home'] == '/home/tester'
        assert row['hypothesis'] == {'max_examples': 500, 'derandomize': True, 'database': None, 'deadline': None}
        runtime.append({'run': run, 'leg': leg, 'machine': machine, 'cases': 125})
final = (here / 'runs/run0002/statics.stdout.txt').read_text()
row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in final.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
assert all(item['exit'] == 0 for item in row['tools']) and len(row['tools']) == 3
target = here / 'root-review-01a16039.json'
assert not target.exists()
target.write_text(json.dumps({'status': 'CLEAR_PORTABLE_CACHE_FOUNDATION_SOURCE_REUSE_AND_RUNTIME',
    'packet_sha256': sha(packet_path), 'all9_candidate_pins_exact': True,
    'all4_production_AST_exact_except_own_namespace_and_docstrings': True,
    'retained_test_function_AST_independently_exact_except_own_namespace_and_docstrings': True, 'evidence_raw_pins_exact': True,
    'audit_repair': 'First read-only audit stopped at test_secret monkeypatch string pointing at the new owned namespace. Corrected only namespace string normalization and scanner proof origin/target mapping; no candidate or runtime evidence changed or rerun.',
    'runtime': runtime, 'final_statics_all0': True,
    'review': 'Read Secret/scrub behavior and exact scanner/errors AST. No new blocker in namespace-only port. Existing variable-length Secret copies the actual buffer before emptiness check; it does not share the former exact32 VaultKey length flaw.',
    'bounds': 'Registered renderings only, immutable Masker needles, best-effort owned-buffer wiping. No caller-memory/arbitrary transformation isolation guarantee.',
    'not_accepted': 'No actual source/MANIFEST adoption, frozen-boundary/whole SI3 gate, root migration, FIFO, encryption/storage/mail/runtime acceptance.'}, indent=2)+'\n')
print(json.dumps({'receipt': str(target), 'sha256': sha(target), 'status': 'CLEAR_PORTABLE_CACHE_FOUNDATION_SOURCE_REUSE_AND_RUNTIME'}))
