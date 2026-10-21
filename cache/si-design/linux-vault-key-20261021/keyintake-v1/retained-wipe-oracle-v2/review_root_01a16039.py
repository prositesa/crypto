"""Independent correction review, preserving distinct test/evidence epochs."""
import ast
import copy
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
parent = here.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
path = here / 'correction-packet.json'
assert sha(path) == '647b7e8590defd0a2bd97f0d1080c27668fd94295c774e38dac1c205ae284b23'
packet = json.loads(path.read_text())
for name, digest in packet['evidence_pins'].items():
    assert sha(parent / name) == digest, name
for name, digest in packet['final_candidate_pins'].items():
    assert sha(here / packet['final_candidate'] / name) == digest, name
old = parent / 'source/tests/safebox/vault/test_key_intake.py'
behavioral = here / 'source/tests/safebox/vault/test_key_intake.py'
final = here / 'final/source/tests/safebox/vault/test_key_intake.py'
assert sha(behavioral) == packet['behavioral_proofs']['test_byte_epoch']
assert sha(final) == packet['behavioral_proofs']['final_test_byte_epoch']
function = 'test_a_valid_current_key_is_wiped_when_next_key_parse_fails'
def defs(p):
    return {n.name:n for n in ast.parse(p.read_bytes()).body if isinstance(n, ast.FunctionDef)}
a, b, c = defs(old), defs(behavioral), defs(final)
assert set(a) == set(b) == set(c)
assert all(ast.dump(a[name]) == ast.dump(c[name]) for name in a if name != function)
class GroupWith(ast.NodeTransformer):
    def visit_With(self, node):
        node = self.generic_visit(node)
        while len(node.body) == 1 and isinstance(node.body[0], ast.With):
            inner = node.body[0]
            assert node.type_comment is inner.type_comment is None
            node.items += inner.items
            node.body = inner.body
        return node
assert ast.dump(GroupWith().visit(copy.deepcopy(b[function]))) == ast.dump(GroupWith().visit(copy.deepcopy(c[function])))
text = ast.unparse(c[function])
for required in ('allocated.append(key)', 'sum((key is allocated[0] for key in captured)) == 1',
                 'allocated[0].is_wiped', 'allocated[0]._buffer == bytes(32)',
                 'allocated[0].view()', 'all((key.is_wiped for key in captured))',
                 'all((key._buffer == bytes(32) for key in captured))'):
    assert required in text, required
assert sha(here / 'final/source/src/trader_safebox/vault/vaultkey.py') == '22f2c4e0937f440a5e20e496b0866a60ebc7495a1245193552618b1d2b858102'
markers = {}
for folder in ('amd64-A', 'amd64-B', 'arm64-A', 'arm64-B', 'amd64-mutant', 'arm64-mutant'):
    raw = (here / 'checks' / folder / 'stdout.txt').read_text()
    assert raw.strip()
    markers[folder] = {'stdout_sha256': sha(here / 'checks' / folder / 'stdout.txt')}
out = here / 'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLEAR_CACHE_CORRECTED_RETAINED_KEY_ORACLE_AND_EPOCH_REUSE',
 'packet_sha256': sha(path), 'all_final18_and_packet_evidence_pins_exact': True,
 'production_unchanged_sha256': sha(here / 'final/source/src/trader_safebox/vault/vaultkey.py'),
 'all_other_test_functions_AST_exact': True, 'behavioral_vs_final_same_AST_except_equivalent_with_grouping': True,
 'audit_repair': 'First read-only pass stopped at a textual with-prefix assertion because final groups context managers. Auditor now checks the view expression; full normalized AST equality had already passed. No candidate or runtime changed.',
 'review': 'Read full corrected test and held-reference protocol. The retained parsed object remains externally alive, exactly one wipe capture must match its identity, is_wiped/zero32/view refusal are asserted; all prior captured-wiped/zero assertions retained. Unrelated destructor deliberately precedes parse, so list ordering cannot become an oracle. No destructor monkeypatch makes omission pass.',
 'runtime_evidence': 'Reviewed packet and pinned receipts: original ARM43/1 retained; behavioral29a epoch corrected AMD1 A/B and ARM44 A/B pass; both architecture explicit-wipe mutant baseline1PASS then1FAIL. Finalbbc has only LF and equivalent combined-with, final3statics0. No runtime re-execution performed by reviewer.',
 'raw_markers': markers,
 'limits': 'Previous x86 unique553 proof reused only by explicit AST mapping, no final full553/current-byte runtime or SI3 acceptance. Key385/Secret125 are separate historical foundations; no actual source/MANIFEST/root/crypto/storage/mail adoption.'}, indent=2)+'\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out)}))
