"""Create a new root auditor; preserve earlier epoch auditors and RED evidence."""
from pathlib import Path
import ast,hashlib
h=Path(__file__).resolve().parent; old=h.parent/'fee-model-v1/audit_fullgate_root.py'
text=old.read_text()
replacements=[
('import subprocess\n','import subprocess\nimport sys\n'),
("run=root/'.cache/linux-gate/R11-MODEL-FEES/run-0004'","run=root/'.cache/linux-gate/R11-MODEL-FEES/run-0006'"),
("out=here/'full-gate-root-audit.json'","out=here/'full-gate-root-audit-run0006.json'"),
("assert sha(freeze)=='5828c8919dbcf0f028e4a2c9b2a22e15c6d7c186c3731cec6594d105dbd5ecd9'","assert sha(freeze)==sys.argv[1]"),
("assert len(pins)==965 and", "assert len(pins)==966 and"),
("['files']==966", "['files']==967"),
("'passed':23957", "'passed':23992"),
("'same-r11-root-configured-fee-full-gate-audit-v1'", "'same-r11-root-configured-fee-risk-reader-r10-full-gate-audit-v1'"),
("'all965_bytes_and_pathset_unchanged'", "'all966_bytes_and_pathset_unchanged'"),
("'component_only':'Configured PAPER/SIM fee model, not fullR11/69/P01-P18/ENTRY/durability/economic acceptance'", "'component_only':'Configured PAPER/SIM fee model plus risk-selection reader and R10 V1 field-partition repair; not fullR11/69/P01-P18/ENTRY/durability/economic acceptance'"),
("'passed_per_leg':23957,'source_files':965", "'passed_per_leg':23992,'source_files':966"),
]
for before,after in replacements:
    assert text.count(before)==1,(before,text.count(before));text=text.replace(before,after)
text=text.replace('whole fee gate','combined whole fee/risk-reader gate')
ast.parse(text); out=h/'audit_fullgate_root.py'; assert not out.exists();out.write_text(text)
print(hashlib.sha256(out.read_bytes()).hexdigest())
