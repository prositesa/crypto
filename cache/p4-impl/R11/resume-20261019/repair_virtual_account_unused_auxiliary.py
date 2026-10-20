"""Cache-only exact unused AUX removal; no wrapper/product execution."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
HISTORY = HERE / 'virtual-account-runner-preparation' / 'pre-unused-aux-repair'
HISTORY.mkdir(exist_ok=False)
EXPECTED = {
    'windows': '68124f0acbf29cb2015f07ea5d047213a86013f92e911841817c20f325da8c76',
    'linux': '5e0cf52bdd053c2297f82d66fe32e15bfdeacaa0858acc32a3837ffbe931a642',
}
UNUSED_MODULE = 'tests.unit.marketdata.hubrig'
UNUSED_PATH = 'tests/unit/marketdata/hubrig.py'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def constant(tree, name):
    return next(node for node in tree.body if isinstance(node, ast.Assign)
                and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == name)


def child(tree):
    return next(ast.literal_eval(node.value) for node in ast.walk(tree)
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == 'child' for target in node.targets))


receipt_path = HERE / 'virtual-account-runner-preparation' / 'final-receipt.json'
old_receipt = receipt_path.read_bytes()
assert sha(old_receipt) == '42ea69769e0707e003c036a0362f5bb1b3090ca5b1c3a186f59c070a2afca435'
(HISTORY / 'final-receipt.json').write_bytes(old_receipt)
report = {'status': 'CACHE_ONLY_UNUSED_AUX_REPAIR_AFTER_TWO_PRESERVED_FIRST_INFRA',
          'cause': 'No selected module/fixture imports hubrig; eager AUX assertion stopped collection before functional cases.',
          'removed_module': UNUSED_MODULE, 'removed_path': UNUSED_PATH, 'wrappers': {}}
new_receipt = json.loads(old_receipt)
for leg, digest in EXPECTED.items():
    path = HERE / f'check_virtual_account_{leg}.py'
    raw = path.read_bytes()
    assert sha(raw) == digest
    (HISTORY / path.name).write_bytes(raw)
    source = raw.decode('utf-8')
    before = ast.parse(source)
    filename_constant = 'FILES' if leg == 'windows' else 'PINNED_FILES'
    replacements = []
    for name in ('AUXILIARY', filename_constant):
        node = constant(before, name)
        value = ast.literal_eval(node.value)
        if name == 'AUXILIARY':
            assert value.pop(UNUSED_MODULE) == UNUSED_PATH
        else:
            assert value.count(UNUSED_PATH) == 1
            value = tuple(item for item in value if item != UNUSED_PATH)
        assert node.lineno == node.end_lineno
        replacements.append((node.lineno - 1, name + ' = ' + repr(value) + '\n'))
    lines = source.splitlines(keepends=True)
    for index, line in replacements:
        lines[index] = line
    modified = ''.join(lines)
    after = ast.parse(modified)
    compile(after, str(path), 'exec')
    assert child(before) == child(after)
    compile(ast.parse(child(after)), leg + '-child.py', 'exec')
    for name in ('PRODUCTION', 'TESTS', 'TEST_MODULES', 'EXPECTED_DESELECTION'):
        assert ast.dump(constant(before, name), include_attributes=False) == ast.dump(constant(after, name), include_attributes=False)
    # Entire parent AST differs only by the two literal removed entries.
    constant(before, 'AUXILIARY').value = constant(after, 'AUXILIARY').value
    constant(before, filename_constant).value = constant(after, filename_constant).value
    assert ast.dump(before, include_attributes=False) == ast.dump(after, include_attributes=False)
    path.write_text(modified, encoding='utf-8', newline='\n')
    final = path.read_bytes()
    auxiliary = ast.literal_eval(constant(after, 'AUXILIARY').value)
    files = ast.literal_eval(constant(after, filename_constant).value)
    assert len(auxiliary) == 5 and len(files) == (48 if leg == 'windows' else 59)
    new_receipt['wrappers'][leg]['sha256'] = sha(final)
    new_receipt['wrappers'][leg]['auxiliary'] = 5
    new_receipt['wrappers'][leg]['external_path_count'] = len(files)
    report['wrappers'][leg] = {'before': digest, 'after': sha(final),
                              'child_unchanged': True, 'other_parent_AST_exact': True,
                              'external_path_count': len(files), 'auxiliary_count': 5}
    (HISTORY / ('repaired-' + path.name)).write_bytes(final)
new_receipt['unused_auxiliary_repair'] = report
new_receipt['proof'] = [item.replace('ALREADYLOADEDaux6', 'ALREADYLOADEDaux5') for item in new_receipt['proof']]
receipt_path.write_text(json.dumps(new_receipt, indent=2) + '\n', encoding='utf-8', newline='\n')
report['final_receipt_sha256'] = sha(receipt_path.read_bytes())
with (HISTORY / 'repair-receipt.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(report, stream, indent=2)
    stream.write('\n')
print(json.dumps(report))
