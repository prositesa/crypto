"""Deliver the actual reviewed tool and thirteen controls for sole P7 execution."""
from pathlib import Path
import hashlib
import json
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
O = C / '.cache/integration/p6-cli-disposition-adoption-01a20b61/historical-pin-tool-v5-windows-evidence'
T = C / '_wf/claude-85437152/pregate.py'
R = O / 'independent-review.json'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(T) == 'e6e5fadc11c6a72a6a7b4fca14ec96363eb727267b67009c53a0a6696d384628'
review = json.loads(R.read_bytes())
assert review['status'] == 'TOOL_SOURCE_CLOSED0_ACTUAL13_CONTROLS' and review['open_findings'] == []
controls = O / 'ACTUAL-TOOL-CONTROLS.json'
assert sha(controls) == '5205bea8887166b189c489b5cc0001385d3dd896624b557bde6b7af5e103d7a8'
cases = json.loads(controls.read_bytes())['cases']
assert len(cases) == 13 and all(c['status'] == 'PASS' for c in cases)
p = O / 'TOOL-DELIVERY.json'
assert not p.exists()
d = {
    'status': 'ACTUAL_TOOL_SOURCE_CLOSED0_CONTROLS13_GREEN_READY_SOLE_P7_QUALIFICATION',
    'source_head': 'dcd66fa6561e22b641e307cc4d10576fff30549a',
    'source_base': 'e36773bbba3a79642f21e4544bee3b059f586bd0',
    'actual_source_review_sha256': 'bb7147202d124431b6a0c07d350a55c721c3710fd41f7f89e433c31311d76320',
    'helper_consumer_sha256': '314032b2d0664a188e83effa53edf184a1a943ef3909fa13629b7167ad4cf157',
    'native_program_sha256': 'b31f9eb465edf229750b596bfd47c83ff3fa34f4e563447444f29e2d012740f4',
    'tool_before_sha256': 'ee47b284a7eea863125a82a07b21bf0ea04906a6fbf62d41b52a5e0a14d665ed',
    'actual_tool_sha256': sha(T), 'tool_review_sha256': sha(R),
    'actual_controls': 13, 'actual_controls_sha256': sha(controls),
    'delta': 'ONLY exact reviewed consumer4d->314; all predicates, complete5b, step5/current guards and history80573+8bcc/history-once held',
    'old_e367_and_cc65': 'Both actual raw negatives: two stale failures/no history reads; no oldsource exception reused',
    'actual_qualifying_native_or_phase_accepted': False,
    'next': 'P7 sole official fullpreGate/tool-selectedB/requiredA exact dcd vs e367. After actual GREEN/archive/cleanup, fresh official census. Root reads actual new census/report/log/archive and authors NEW exact-head ACK; old4fe ACK cannot be reused. Same qualified source guarded fresh recheck before retire. No Root duplicate qualifier/SSH/native. Namespace/test2 and failed freezes remain held until actual terminal retirement and verified owned cleanup.'
}
p.write_text(json.dumps(d, indent=2) + '\n', encoding='utf-8')
files = {x.name: x.read_bytes() for x in [O / 'pregate-before.py', O / 'pregate-after.py', O / 'ACTUAL-REBIND.json', controls, R, p]}
archive = O / 'TOOL-DELIVERY.zip'
with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
    for name, raw in sorted(files.items()):
        z.writestr(name, raw)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and set(z.namelist()) == set(files) and all(z.read(n) == raw for n, raw in files.items())
print(json.dumps({'delivery_sha256': sha(p), 'tool_review_sha256': sha(R), 'archive_sha256': sha(archive), 'byte_CRC_members': len(files), 'source': d['source_head']}))
