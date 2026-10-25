import ast
import hashlib
import json
from pathlib import Path
base = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-runtime-reconciliation/opaque-layer-test-correction')
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(base / 'source-ready.json') == '64bd89b7ca2ed9f64f430c61b47f2cc41bf666aa4b0bdebe7588311b2d759138'
before = base / 'before.py'
after = base / 'source/tests/unit/vault/test_authenticated_payload.py'
assert sha(before) == '02b23198c9bc6e02459d7ab62f4d0c3043d26bd96bf0075e7e6ac943a3a956e7'
assert sha(after) == '29dee3ca4478575bcc328f1dd25a1034ea31eadeec851aadd857482d540ff4f0'
a = ast.parse(before.read_text(encoding='utf-8'))
b = ast.parse(after.read_text(encoding='utf-8'))
name = 'test_opaque_payload_roundtrips_without_json_or_entry_claim'
old = next(n for n in a.body if isinstance(n, ast.FunctionDef) and n.name == name)
new = next(n for n in b.body if isinstance(n, ast.FunctionDef) and n.name == name)
def dump(n):
    return ast.dump(n, include_attributes=False)
assert dump(ast.Module(body=[n for n in a.body if n is not old], type_ignores=[])) == dump(ast.Module(body=[n for n in b.body if n is not new], type_ignores=[]))
assert [dump(n) for n in old.decorator_list] == [dump(n) for n in new.decorator_list]
old_asserts = [n for n in old.body if isinstance(n, ast.Assert)]
new_asserts = [n for n in new.body if isinstance(n, ast.Assert)]
assert len(old_asserts) == 6 and len(new_asserts) == 5
retained = old_asserts[:2] + old_asserts[-2:]
assert [dump(n) for n in retained] == [dump(n) for n in new_asserts if dump(n) != dump(ast.parse('assert higher_layer_calls == []').body[0])]
assert [dump(n) for n in new.body[-3:-2]] == [dump(ast.parse('assert higher_layer_calls == []').body[0])]
loop = next(n for n in new.body if isinstance(n, ast.For))
assert ast.literal_eval(loop.iter) == ('make_index', 'decode_index', 'open_entry')
assert dump(loop.body[0]) == dump(ast.parse('monkeypatch.setattr(m, name, forbidden)').body[0])
poison = next(n for n in new.body if isinstance(n, ast.FunctionDef))
assert isinstance(poison.body[-1], ast.Raise)
assert dump(poison.body[0]) == dump(ast.parse('higher_layer_calls.append("index-or-entry")').body[0])
producer = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery/format-key-candidate/source/src/trader/admin/vault/fileformat.py')
producer_ast = ast.parse(producer.read_text(encoding='utf-8'))
producer_names = {n.name for n in producer_ast.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
assert {'make_index', 'decode_index', 'open_entry_record', 'open_payload', 'seal_payload'} <= producer_names
assert 'open_entry' not in producer_names
receipt = {'status': 'INDEPENDENT_OPAQUE_LAYER_TEST_DELTA_CHANGES_REQUESTED', 'issues': [{'id': 'OPAQUE-01', 'target': 'tests/unit/vault/test_authenticated_payload.py', 'cause': 'The new poison loop names open_entry, but consolidated fileformat declares only open_entry_record. monkeypatch.setattr defaults to raising=True and would fail before roundtrip.', 'repair': 'Change only the literal poison target to open_entry_record. Keep all assertions and defaults.'}], 'source_ready_sha256': sha(base / 'source-ready.json'), 'before_sha256': sha(before), 'after_sha256': sha(after), 'producer_sha256': sha(producer), 'review': 'Exactly one test changes. Four original literal payload cases/decorators, opaque roundtrip, exact envelope length, and both forbidden short aliases are preserved. Only obsolete VaultIndex/EntryRecord module-placement assertions are replaced by poisoning three actual higher-layer functions before seal/open, immediate failure on invocation, and explicit zero-call observation. Every other module AST node is exact. No producer or product rule change.', 'actions': {'product_imports': 0, 'tests_native_mypy': 0, 'tracked_edits_Git_docs': 0}, 'limit': 'Source-only peer review; actual failed four native cases remain ROOT-owned and pending.'}
out = base / 'kr4-independent-review.json'
out.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'path': str(out), 'sha256': sha(out)}, indent=2))

