import datetime
import hashlib
import json
from pathlib import Path

base = Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124')
packet = base / 'p7-e919-773-custody-20261125'
review_path = packet / 'independent-workflow-review.json'
assert hashlib.sha256(review_path.read_bytes()).hexdigest() == 'be5a193e03f5ea9c1ed2618129bd3b5ef1ae47b8fbcdc54669837f504021c164'
review = json.loads(review_path.read_bytes())
assert review['status'] == 'SCOPED_CURRENT773_PUBLIC_METADATA_READ_WORKFLOW_CONTENT_CLOSED0' and not review['findings']
manifest_path = packet / 'MANIFEST.json'
manifest_hash = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
assert manifest_hash == '7ea5152e505a7ff55ceec4c0c871ff80f52e53b590728daae2f290768540277a'
manifest = json.loads(manifest_path.read_bytes())
for name, digest in manifest['files'].items():
    assert hashlib.sha256((packet / name).read_bytes()).hexdigest() == digest
assert not (packet / 'observation').exists()
record = {
    'decision': 'ROOT_P7_ONE_CURRENT773_FIXED_PUBLIC_METADATA_READ',
    'decided_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'source_of_authority': 'User router/device tests authority and dedicated P7 test2 allocation; original official tools and closed target',
    'manifest_sha256': manifest_hash, 'same_workflow_review_sha256': hashlib.sha256(review_path.read_bytes()).hexdigest(),
    'parent_inspection_sha256': 'a4918e786aa10db2757d12b205781eac53ed6994062b5dd635b9079875a29b3a',
    'source_head': manifest['head'], 'tool_head': manifest['tool_head'],
    'target': 'test2', 'run': manifest['run'], 'dev': manifest['dev'], 'ino': manifest['ino'],
    'action': 'ONE original admitted SAMEcheck with original witness plus ONE fixed public metadata read; original120s/2s/15s; all outcomes consume decision',
    'no_automatic_retry': True,
    'no_ownership_inference_signal_flock_delete_restore_or_native_case': True,
    'prior_old280_facts_or_decisions_reused': False,
    'future_disposition_requires_actual_current_facts_and_separate_content_review_and_Root_decision': True,
}
out = Path(__file__).resolve().parent / 'ROOT_CURRENT773_ONE_READ_DECISION.json'
assert not out.exists()
out.write_bytes((json.dumps(record, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'target': 'test2', 'only': 'fixed public metadata read'}))
