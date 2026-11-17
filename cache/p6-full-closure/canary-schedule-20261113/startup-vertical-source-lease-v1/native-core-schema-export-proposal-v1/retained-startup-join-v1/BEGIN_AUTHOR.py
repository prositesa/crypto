from pathlib import Path
from datetime import datetime, timezone
import difflib
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1'
J = E / 'retained-startup-join-v1'
F = E / 'proposal/freeze-v1'
lease = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/P6_CURRENT_META_RETAINED_STARTUP_CACHE_JOIN3_LEASE_20261117.json'

def sha(data):
    return hashlib.sha256(data).hexdigest()

raw = lease.read_bytes()
assert sha(raw) == '4108908eccf795767644aa916e75bef3aedf805520eb5cfae68c0ce9ae60c518'
claim = json.loads(raw.decode('utf-8'))
for name, expected in {'CHECKPOINT.json': '875b56cfa553a433989be9281a8ba293ec08c181efe8976888086b649e1fe31a', 'PRE_EDIT_PREFLIGHT.json':'2b62b9fbdce3c326aa6611c17f26c1a833aa3cf21f2438a48bb59f0de0c58873', 'BEFORE_EDIT_CLAIM_REQUEST.json':'e532cb4af2b177c2f26963d0efdb333ee42f7c14de4a9ded83fee0520a792f04'}.items():
    assert sha((J/name).read_bytes()) == expected
author = J / 'author-v1'
assert not author.exists()
author.mkdir()
(author/'LEASE.json').write_bytes(raw)
pins = {}
for name, expected in claim['exact_cache_paths_before_sha256'].items():
    data = (J/'before/currentP5'/name).read_bytes()
    assert sha(data) == expected
    for stage in ('base', 'target'):
        path = author/stage/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    pins[name] = {'sha256':expected, 'bytes':len(data)}
name = 'src/trader/store/runtime.py'
old = (F/'base'/name).read_bytes().splitlines(keepends=True)
new = (F/'target'/name).read_bytes().splitlines(keepends=True)
current = (author/'base'/name).read_bytes().splitlines(keepends=True)
result = list(current)
hunks = []
# Exact unchanged context joins each minimal old source hunk to current R16.
# No whole-file transplantation; every replacement requires unique actual bytes.
for group in reversed(list(difflib.SequenceMatcher(None, old, new, autojunk=False).get_grouped_opcodes(3))):
    a0, a1 = group[0][1], group[-1][2]
    b0, b1 = group[0][3], group[-1][4]
    before, after = old[a0:a1], new[b0:b1]
    positions = [at for at in range(len(result)-len(before)+1) if result[at:at+len(before)] == before]
    assert len(positions) == 1, (a0,a1,'nonunique-or-conflicting-current-context',len(positions))
    at = positions[0]
    result[at:at+len(before)] = after
    hunks.append({'old_lines':[a0+1,a1], 'target_lines':[b0+1,b1], 'current_at':at+1, 'before_sha256':sha(b''.join(before)), 'after_sha256':sha(b''.join(after))})
(author/'target'/name).write_bytes(b''.join(result))
diff = ''.join(difflib.unified_diff([x.decode('utf-8') for x in current], [x.decode('utf-8') for x in result], fromfile='current-fab734/runtime.py', tofile='contextual-Meta-export/runtime.py'))
(author/'RUNTIME_CONTEXTUAL.patch').write_text(diff,encoding='utf-8')
record = {'at':datetime.now(timezone.utc).isoformat(),'status':'AUTHOR_CACHE_EXACT3_STARTED_WITH_CURRENT_RUNTIME_CONTEXTUAL_HUNKS','lease_sha256':sha(raw),'base3':pins,'Runtime_contextual_hunks':list(reversed(hunks)), 'Runtime_after_contextual_sha256':sha(b''.join(result)), 'no_physical_git_hf_or_old20_writes':True}
(author/'BEGIN.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'author':str(author),'hunks':len(hunks),'Runtime_sha':record['Runtime_after_contextual_sha256'],'BEGIN_sha':sha((author/'BEGIN.json').read_bytes())},indent=2))
