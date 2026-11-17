from pathlib import Path
import hashlib
import json

C = Path(__file__).parent
P = C.parent
review_path = C / 'root-binding-review-v1/RESULT.json'
raw_review = review_path.read_bytes()
review_sha = hashlib.sha256(raw_review).hexdigest()
assert review_sha == 'd51c94a99cc2386de6bd489a8d90268ca5faceb8e54d69db78ee8fa37e3d51ac'
review = json.loads(raw_review)
source = json.loads((C / 'FROZEN.json').read_text(encoding='utf-8'))['source']
assert review['status'] == 'CLOSED_C0_CURRENT26E_EXECUTION_BINDINGS' and review['source'] == source
assert review['ongoing_external_static_lease']['status'] == 'CONTINUES_FOR_SAME_PR206_CURRENT_DOC_CUT'
for name, record in review['scripts'].items():
    assert hashlib.sha256((C / name).read_bytes()).hexdigest() == record['sha256']
def save(path, value):
    data = value if isinstance(value, bytes) else (json.dumps(value, indent=2)+'\n').encode('utf-8')
    assert not path.exists()
    path.write_bytes(data)
    return {'path': str(path), 'sha256': hashlib.sha256(data).hexdigest()}
binding = save(C / 'ROOT_BINDING_REVIEW.json', raw_review)
lease = json.loads((P / 'STATIC_INPUT_LEASE.json').read_text(encoding='utf-8'))
assert hashlib.sha256((P / 'STATIC_INPUT_LEASE.json').read_bytes()).hexdigest() == '726bdb03803df38fe3ee1384cd9be85b910b8e1f38945de08a151a78787f8de5'
lease['source'] = source
lease['continuation_review'] = binding
lease['prior_lease'] = {'path': str(P / 'STATIC_INPUT_LEASE.json'), 'sha256': '726bdb03803df38fe3ee1384cd9be85b910b8e1f38945de08a151a78787f8de5'}
lease['continuation_scope'] = review['ongoing_external_static_lease']
lease_pin = save(C / 'STATIC_INPUT_LEASE.json', lease)
tail = json.loads((C / 'TAIL_CONTRACT_DRAFT.json').read_text(encoding='utf-8'))
assert tail['source_head'] == source['head'] and tail['source_tree'] == source['tree']
tail['status'] = 'REVIEWED_COMPLETE_DISTRIBUTION_REUSE_FOR_TAIL'
tail['independent_source_review_sha256'] = review_sha
tail['lease_evidence_sha256'] = lease_pin['sha256']
tail['ongoing_static_lease_review_pending'] = False
tail_pin = save(C / 'TAIL_CONTRACT.json', tail)
metadata = json.loads((C / 'reader-preflight-v1/CONTRACT_DRAFT.json').read_text(encoding='utf-8'))
metadata['status'] = 'REVIEWED_CURRENT_METADATA_CONTRACT'
metadata['contract_review'] = 'Root current26e binding/source review ' + review_sha + '; actual metadata and input qualification required.'
metadata_pin = save(C / 'reader-preflight-v1/CURRENT_CONTRACT.json', metadata)
result = {'status': 'SEALED_REVIEWED_CURRENT_INPUT_CONTRACTS', 'source': source,
          'review': binding, 'lease': lease_pin, 'tail_contract': tail_pin, 'metadata_contract': metadata_pin}
save(C / 'SEALED_INPUT_CONTRACTS.json', result)
print(json.dumps(result))
