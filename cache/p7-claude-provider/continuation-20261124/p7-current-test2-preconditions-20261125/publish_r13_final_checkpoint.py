from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
marker = b'P7 R13 FROZEN DELIVERY VERIFIED / ROOT'
entry = b'- **P7 R13 FROZEN DELIVERY VERIFIED / ROOT, 2026-11-25:** Manifest0e4efda3/DELIVERY9e888f2d/ZIP8a11d17c (66 unique CRC and byte-verified members) bind source2 to clean pushed c3c43eee, actual tested/reviewed bb06; Root final parent4651a2d4 verifies payload Git bytes, docs-only return, remote head and owned mutant absence. Completed-case parentd13b710a retains AFTER/MUTANT/requiredA archives and SAME reviewd128. Root custody erratum2298f459 derives both-path P6 adoption custody from actual pinned HANDOFF045c4951e2, correcting only unsupported publication-relative wording in raw parent4651; raw packet/parent and all runtime remain held. record_r13_custody.py guards the actual authority-entry hash instead of inventing chronology. PR204 pushed a1cb79436f and body now publish these scoped results and known B31/HYG8 debt. No deployment/current native/whole-phase grant; official sync54861 is live, prior LOCK_HELD attempts preserved and automatic normal continuation remains authorized.\n\n'
hf = root / 'docs/HANDOFF.md'
raw = hf.read_bytes()
assert marker not in raw
hf.write_bytes(entry + raw)
lesson = b'\n- R13 custody metadata (2026-11-25): derive an ownership release from the exact committed authority entry and its hash. Do not infer chronology against artifact publication. Parent4651 had unsupported after-publication wording; erratum2298 preserves the raw record, while record_r13_custody.py checks actual HANDOFF045c authority. Source bytes,66-member delivery and all measured runtime outcomes remain unchanged.\n'
ledger = b'\n- 2026-11-25 / Root P7 / R13 descriptive custody chronology: final read-only parent4651 incorrectly described the release as after frozen packet publication. Concrete Root authority already existed; raw record retained and hash-linked erratum2298 corrects only that wording. Automated CACHE guard record_r13_custody.py reads the pinned HANDOFF entry, checks the exact release text and emits its hash; no temporal claim, source change, runtime replay or ownership waiver.\n'
for path, block in ((root / 'docs/spec/lessons.md', lesson), (root / 'docs/spec/mistakes-ledger.md', ledger)):
    old = path.read_bytes()
    assert block not in old
    with path.open('ab') as file:
        file.write(block)
print('Published owned final checkpoint and measured metadata lesson; all pre-existing bytes preserved.')
