from pathlib import Path
import hashlib
import json

base = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-runtime-reconciliation')
v3 = base/'reference-candidate-v3'
out = base/'reference-candidate-v4'
assert not out.exists()
out.mkdir()
receipt = json.loads((v3/'proposal.json').read_text(encoding='utf-8'))
source = v3/'candidate/docs/README.md'
old = source.read_text(encoding='utf-8')
a = 'Native Windows has no sandbox, so tool removal is the boundary [V RT CLI-11]'
b = 'Historical native-Windows observation [V RT CLI-11]; current Linux isolation and tool restrictions require their own IMAGE/profile evidence'
assert old.count(a) == 1
new = old.replace(a, b, 1)
target = out/'candidate/docs/README.md'
target.parent.mkdir(parents=True)
target.write_text(new, encoding='utf-8', newline='\n')
for record in receipt['records']:
    candidate = target if record['path'] == 'docs/README.md' else v3/'candidate'/record['path']
    if record['path'] == 'docs/README.md':
        record['after_sha256'] = hashlib.sha256(candidate.read_bytes()).hexdigest()
    record['candidate_path'] = str(candidate)
receipt['status'] = 'FROZEN_FINAL_REFERENCE_DOCS_AND_DISPLAY_FIXTURE_AFTER_PEER_LITERAL_CORRECTION'
receipt['v3_sha256'] = '7a81e631b06c95d44561a4b2518883eff9071b9a6c29ea274fd835ef4080271b'
receipt['final_delta'] = {'path': 'docs/README.md', 'before': a, 'after': b, 'count': 1, 'requested_by': 'mv14c_review independent peer'}
(out/'source-ready.json').write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding='utf-8', newline='\n')
print(json.dumps({'source_ready_sha256': hashlib.sha256((out/'source-ready.json').read_bytes()).hexdigest(), 'readme_final_sha256': hashlib.sha256(target.read_bytes()).hexdigest()}))
