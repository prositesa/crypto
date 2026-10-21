"""Prepare read-only next whole-epoch auditor from the proven raw parser."""
import ast
from pathlib import Path

here = Path(__file__).resolve().parent
original = here.parent / 'minimum-feasibility-v1/audit_combined_root_01a16039.py'
text = original.read_text()
for before, after in (
    ('combined-before-01a16039.json','whole-before-01a16039.json'),
    ('combined-host-01a16039-receipt.json','whole-host-01a16039-receipt.json'),
    ('R11-STAGEA-MINIMUM/run-0001','R11-CONFIGURED-BINDING/run-0001'),
    ('967','968'),
    ("inner['steps']['snapshot']['files'] == 968", "inner['steps']['snapshot']['files'] == 969"),
    ('24071','24109'),
    ('combined-root-audit-01a16039-v1.json','whole-root-audit-01a16039-v1.json'),
    ('Combined native StageA, loopback batch correction and minimum feasibility source epoch;',
     'Configured risk policy custody component source epoch;'),
):
    assert before in text, before
    text = text.replace(before, after)
anchor = "    assert all(sha(Path(p)) == digest for p, digest in freeze['shared_memory_pins'].items())\n"
assert anchor in text
text = text.replace(anchor, anchor + "    assert all(sha(root / p) == digest for p, digest in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())\n")
anchor = "    'all968_tracked_paths_and_bytes_exact': True, 'same_existing_memory2_exact': True,\n"
assert anchor in text
text = text.replace(anchor, anchor + "    'known_ignored_app_setting_extra_hash_only_exact': True,\n")
ast.parse(text)
target = here / 'audit_whole_root_01a16039.py'
with target.open('x') as stream:
    stream.write(text)
print(target)
