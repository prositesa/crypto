import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
area = Path(__file__).resolve().parent
raw_path = area / 'R13_FINAL_DELIVERY_PARENT_INSPECTION.json'
raw = raw_path.read_bytes()
assert hashlib.sha256(raw).hexdigest() == '4651a2d4fb95c454f0cfe7cb1a8197b7604d4b17f6196ef98000d7c38816919a'
commit = '045c4951e2'
handoff = subprocess.check_output(['git', 'show', f'{commit}:docs/HANDOFF.md'], cwd=root)
entries = [line for line in handoff.splitlines() if line.startswith(b'- **P7 R13 SOURCE2 RETURNED / INDEPENDENT A COMPLETED, 2026-11-25:**')]
assert len(entries) == 1
entry = entries[0]
assert b'Root P7 also releases the NEW exactc37 test to P6 for contextual adoption, with no P7 writer remaining' in entry
assert b'returns journal EXCLUSIVELY P6' in entry
out = area / 'R13_CUSTODY_METADATA_ERRATUM.json'
assert not out.exists()
result = {
    'format': 'p7.r13.custody-metadata-erratum.v1',
    'original_parent_sha256': hashlib.sha256(raw).hexdigest(),
    'corrected_field': 'explicit_test_adoption_release',
    'correction': 'Remove unsupported after-packet-publication chronology. The Root release is established by the concrete committed HANDOFF entry and authorized P6 message; the frozen writer packet retains its earlier Root-P7-until-release wording. No ordering against packet publication is needed for custody.',
    'authority_commit': subprocess.check_output(['git', 'rev-parse', f'{commit}^{{commit}}'], cwd=root).decode().strip(),
    'authority_path': 'docs/HANDOFF.md',
    'exact_entry_sha256': hashlib.sha256(entry).hexdigest(),
    'explicit_exclusive_owner_of_both_paths_for_contextual_adoption': 'P6',
    'new_test_sha256': 'c37e8b26524fb05b291cb2ee068dd31c5638edec54234cc6eaab7fc330cd465b',
    'original_raw_parent_and_packet_preserved': True,
    'archive_source_runtime_review_or_qualification_changed': False,
    'guard': 'Read the actual pinned authority entry and derive custody; do not invent publication-relative chronology.',
}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest()}))
