"""Independent read-only portable contract AST/pin/raw audit."""
import ast
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
repo = Path('C:/Users/NSDAA/CRYPTO')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
packet_path = here / 'packet.json'
assert sha(packet_path) == 'b3bcdf4e5e1baeec7977d31783bf434830ff8f7db3238ae8e8336d793f8e18c0'
packet = json.loads(packet_path.read_text())
for name, digest in packet['current_candidate_pins'].items():
    assert sha(here / 'source' / name) == digest
for name, digest in packet['source_input_pins'].items():
    assert sha(repo / name) == digest
for name, digest in packet['evidence_pins'].items():
    assert sha(here / name) == digest
class Namespace(ast.NodeTransformer):
    def visit_ImportFrom(self, node):
        if node.module:
            node.module = node.module.replace('trader.admin.vault', 'trader_safebox.vault')
            node.module = node.module.replace('trader.config.secret_scan', 'trader_safebox.vault.secret_scan')
        return node
    def visit_Constant(self, node):
        if type(node.value) is str:
            node.value = node.value.replace('trader.admin.vault', 'trader_safebox.vault')
            node.value = node.value.replace('trader.config.secret_scan', 'trader_safebox.vault.secret_scan')
            if node.value == 'trader-desktop':
                node.value = 'trader'
        return node
def tree(path):
    return Namespace().visit(ast.parse(path.read_bytes()))
for name in ('vault.py', 'memory.py'):
    assert ast.dump(tree(repo / 'src/trader/admin/vault' / name)) == ast.dump(tree(here / 'source/src/trader_safebox/vault' / name))
retained = {}
for name, count in (('test_vault_contract.py', 15), ('test_names.py', 10)):
    old = {n.name:n for n in tree(repo / 'tests/unit/vault' / name).body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')}
    new = {n.name:n for n in tree(here / 'source/tests/safebox/vault' / name).body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')}
    assert len(new) == count
    assert all(ast.dump(old[key]) == ast.dump(value) for key,value in new.items())
    retained[name] = {'retained_functions': count, 'omitted_functions': sorted(set(old)-set(new)),
                      'retained_assertions': sum(isinstance(n, ast.Assert) for value in new.values() for n in ast.walk(value))}
runtime = []
for run, machine in (('run0003', 'x86_64'), ('run0004', 'aarch64')):
    for leg in ('A', 'B'):
        raw = (here / 'runs' / run / ('pytest-' + leg + '.stdout.txt')).read_text()
        row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in raw.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
        assert row['cases'] == 86 and row['exit'] == row['failures'] == row['errors'] == row['skips'] == 0
        assert row['machine'] == machine and row['uid'] == 1000 and row['home'] == '/home/tester'
        assert row['utf8_mode'] == (leg == 'B') and row['python'].startswith('3.14.8 ')
        assert row['source_pins'] == packet['current_candidate_pins']
        runtime.append({'machine': machine, 'leg': leg, 'cases': 86})
raw = (here / 'runs/run0002/statics.stdout.txt').read_text()
row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in raw.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
assert len(row['tools']) == 3 and all(tool['exit'] == 0 for tool in row['tools'])
assert row['source_pins'] == packet['current_candidate_pins']
out = here / 'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLEAR_PORTABLE_VAULT_CONTRACT_CACHE_FOUNDATION',
 'packet_sha256': sha(packet_path), 'all24_candidate_original_and_raw_evidence_pins_exact': True,
 'production2_whole_AST_namespace_import_docnames_and_documented_default_only': True,
 'audit_repair': 'Initial read-only test-count assertion included the explicitly changed memory-only fixture. Corrected count/AST scope to retained test functions; production2 full AST comparison already passed. No candidate/runtime changed.',
 'retained_tests': retained, 'runtime': runtime, 'final3_statics_all0': True,
 'review': 'Read both complete production modules and all10 new portable controls. Vault/validators unchanged apart from own imports and documented Linux default; InMemoryVault remains an explicitly test-only fake retaining immutable bytes and no persistence. Old15 contract and10 names functions/assertions exact; config integration omission explicit.',
 'limits': 'No final whole combined foundations or actual safebox/MANIFEST/root selection, encrypted file format/writer/lock/rotation/mail/outage implementation or SI3 phase acceptance. Historical platform docstrings preserved for provenance.'}, indent=2)+'\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'retained_tests': retained, 'runtime': runtime}))
