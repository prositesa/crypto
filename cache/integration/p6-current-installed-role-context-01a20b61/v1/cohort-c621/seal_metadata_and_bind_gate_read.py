"""Seal existing terminal metadata bytes and bind the next original closed case."""
import ast
import hashlib
import json
import zipfile
from pathlib import Path

C = Path('C:/Users/NSDAA/CRYPTO')
A = Path(__file__).parent
LABEL = 'DIAG-P6-SBOX-META-C621-TEST-20261126'
OUT = A / 'runs' / LABEL


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


terminal = json.loads((OUT / 'terminal.json').read_bytes())
assert terminal['receipt_return'] == 0
assert terminal['receipt']['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert terminal['original_namespace_removed'] is True
assert terminal['owned_frozen_removed'] is True
assert not Path(terminal['frozen']).exists()
archive = Path(terminal['archive'])
assert sha(archive.read_bytes()) == terminal['archive_sha256']
with zipfile.ZipFile(archive) as zipped:
    names = zipped.namelist()
    assert len(names) == len(set(names)) and zipped.testzip() is None
    for name in names:
        if name.startswith('workflow/'):
            path = OUT / name.removeprefix('workflow/')
        elif name.startswith('receipts/'):
            path = C / '.cache/integration/receipts' / name.removeprefix('receipts/')
        elif name == 'linux-gate/receipt.json':
            path = C / '.cache/integration/receipts' / (LABEL + '.json')
        elif name.startswith('linux-gate/'):
            path = C / '.cache/linux-gate' / LABEL / name.removeprefix('linux-gate/')
        else:
            raise AssertionError(name)
        assert zipped.read(name) == path.read_bytes(), name

summary = json.loads(Path(terminal['original_summary']).read_bytes())
root = summary['root_control']
assert root['oracle_assertions'] == 15 and root['oracle_wait_status'] == 0
assert root['source_before_after_held'] is True
for name in ('product_runtime_creation_accepted', 'slot_or_initialization_accepted', 'final_arm_image_accepted'):
    assert root[name] is False
inspection = {
    'scope': 'ACTUAL_INSTALLED_ARM_METADATA_COMPONENT_ONLY',
    'label': LABEL,
    'head': terminal['source_head'],
    'receipt_exit': terminal['receipt_return'],
    'receipt_identity': terminal['receipt']['identity'],
    'archive_sha256': terminal['archive_sha256'],
    'unique_CRC_and_all_member_bytes': len(names),
    'root_control': root,
    'source_guard_held': True,
    'namespace_removed': True,
    'official_q_cleanup_owned_frozen_removed': True,
    'whole_phase_accepted': False,
}
inspection_path = A / 'ACTUAL-C621-INSTALLED-METADATA-INSPECTION.json'
with inspection_path.open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(inspection, stream, indent=2, sort_keys=True)
    stream.write('\n')

old_path = A / 'run_original_installed_metadata_once.py'
old = old_path.read_text(encoding='utf-8')
new = old.replace('DIAG-P6-SBOX-META-C621-TEST-20261126', 'DIAG-P6-SBOX-GATE-READ-C621-TEST-20261126')
new = new.replace('sbox-installed-metadata', 'sbox-installed-gate-read')
new = new.replace('metadata=True', 'gate_read=True')
new = new.replace('ONE next original declared installed-metadata after current bootstrap terminal/archive/ownedcleanup and coherent H3 adoption', 'ONE next original installed gate-read after metadata terminal/archive/ownedcleanup on the same coherent c621 source')
new = new.replace('distinct metadata15 VERSION/cohort/registry/Core3-subset original case on current c621; bootstrap18 retained not replayed', 'distinct original H3 dropped App UID1001/1010, KEY_MISSING and purpose/revocation boundaries; accepted bootstrap18 and metadata15 are retained without replay')
anchor = "    assert not FROZEN.exists() and not OUT.exists() and not NATIVE.exists()\n"
addition = f"    current_metadata=Path({str(inspection_path)!r})\n    assert sha(current_metadata)=={sha(inspection_path.read_bytes())!r}\n    current_metadata_data=json.loads(current_metadata.read_bytes())\n    assert current_metadata_data['namespace_removed'] and current_metadata_data['official_q_cleanup_owned_frozen_removed']\n"
assert old.count(anchor) == 1
new = new.replace(anchor, addition + anchor)
ast.parse(new)
new_path = A / 'run_original_installed_gate_read_once.py'
with new_path.open('x', encoding='utf-8', newline='\n') as stream:
    stream.write(new)
print(json.dumps({'metadata_inspection': str(inspection_path), 'inspection_sha256': sha(inspection_path.read_bytes()), 'verified_archive_members': len(names), 'host': str(new_path), 'host_sha256': sha(new_path.read_bytes()), 'generated_program_executed': False}))
