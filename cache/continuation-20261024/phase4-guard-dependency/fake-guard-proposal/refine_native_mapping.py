"""Cache-only one-assert move after an actual masked native omission trial."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
OUT = Path(__file__).resolve().parent / 'mapping-refinement-v2'
SOURCE = ROOT / '.cache/continuation-20261024/linux-archives/P4-INDEP-BASELINE/source'
REL = 'tests/integration/risk/test_guard_independence.py'
OUT.mkdir(exist_ok=False)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


raw = (SOURCE / REL).read_bytes()
assert sha(raw) == 'bf9807e44be4845d4d148e8b60d61276d4f772c544eba1ac3cea3bf02c2ee3a3'
before = raw.decode()
line = '    assert approval.target_leverage == 1\n'
anchor = '    assert emitted.size is not None\n'
assert before.count(line) == before.count(anchor) == 1
after = before.replace(line, '', 1).replace(anchor, anchor + line, 1)
compile(after, REL, 'exec', dont_inherit=True)
old_defs = {n.name: n for n in ast.parse(before).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
new_defs = {n.name: n for n in ast.parse(after).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
changed = [name for name in old_defs if ast.dump(old_defs[name], include_attributes=False) != ast.dump(new_defs[name], include_attributes=False)]
assert changed == ['_raw_output', '_bridge']
assert after.count(line) == 1
bridge = ast.get_source_segment(after, new_defs['_bridge'])
assert bridge.index('guard.check(emitted') < bridge.index('assert approval.target_leverage == 1')
assert 'target_leverage=approval.target_leverage' in ast.get_source_segment(after, new_defs['_raw_output'])
codes = (SOURCE / 'src/trader_safebox/codes.py').read_bytes()
ct = ast.parse(codes)
enums = {}
for name in ('GuardCode', 'RefusalKind'):
    node = next(n for n in ct.body if isinstance(n, ast.ClassDef) and n.name == name)
    assert any(isinstance(base, ast.Name) and base.id == 'StrEnum' for base in node.bases)
    assert not any(isinstance(n, ast.FunctionDef) and n.name in ('__str__', '__format__') for n in node.body)
    enums[name] = {'inherits': 'enum.StrEnum', 'no_custom_str_or_format': True}
patch = ''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), fromfile='a/' + REL, tofile='b/' + REL))
for name, data in (('test_guard_independence.py', after.encode()), ('one-assert-move.patch', patch.encode())):
    with (OUT / name).open('xb') as stream:
        stream.write(data)
receipt = {
    'status': 'CACHE_ONLY_EXACT_BASELINE_ASSERT_MOVE_SOURCE_REVIEW_READY_NOT_APPLIED',
    'path': REL, 'before_sha256': sha(raw), 'after_sha256': sha(after.encode()),
    'patch_sha256': sha(patch.encode()), 'changed_top_functions': changed,
    'all_other_function_class_AST_exact': True,
    'exact_change': 'Remove only baseline L1 assertion from raw-output mapping and place the identical assertion in _bridge after actual FakeGuard PASS. Map actual emitted target_leverage before judging; preserve the owned-world leverage1 and every other assertion/record/kernel/ceiling.',
    'causal_reason': 'The first actual native complete omission trial emitted a real approval quantity15.000 at leverage5. A pre-guard baseline-only L1 assertion masked the judge. It remains UNRELATED_ASSERTION0; no intended G6 catch is fabricated.',
    'native_guard_order': 'Unchanged _entry_checks computes leverage race but runs categorical snapshot G6; _first selects categorical RISK_PER_TRADE before a leverage race. Real native15 has W19.761>HUMAN10 on both owned live/cited worlds. Future actual trace must still prove this cause.',
    'enum_message_metadata': {'source_path': 'src/trader_safebox/codes.py', 'sha256': sha(codes), 'classes': enums,
                              'literal_code': 'GUARD.RISK_PER_TRADE', 'literal_kind': 'CATEGORICAL',
                              'expected_original_assertion_marker_preserved': 'guard code=GUARD.RISK_PER_TRADE kind=CATEGORICAL',
                              'basis': 'Both native classes inherit standard enum.StrEnum with no str/format override; the existing f-string formats the value. Previous trace never reached the judge, so it provided no contradictory observed marker.'},
    'previous_raw_trial_accepted_as_intended_catch': False,
    'new_archive_and_single_primary_baseline_mutant_restored_green_pending': True,
    'native_pack_queued_or_launched': False, 'imports_tests_or_tracked_edits': 0,
    'next': 'Root reads/applies exact assertion move, freezes new head/archive, then rebinds the previously approved exact two producer targets. Native one-node metadata baseline/trial/restored only; preserve original unrelated raw result and reuse unaffected functional10 proof causally.',
    'generator_sha256': sha(Path(__file__).read_bytes()),
}
target = OUT / 'source-review.json'
with target.open('xb') as stream:
    stream.write((json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii'))
print(json.dumps({'review_sha256': sha(target.read_bytes()), 'new_ordinary_sha256': sha(after.encode()), 'patch_sha256': sha(patch.encode())}))
