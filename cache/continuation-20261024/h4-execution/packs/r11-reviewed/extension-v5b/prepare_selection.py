"""Select only the final101 original rows for static review; execute no project code."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
PARENT = ROOT / '.cache/continuation-20261024/h4-execution/packs/r11-reviewed'
OUT = PARENT / 'extension-v5b'
v2path = PARENT / 'extension-v2/catalogue.json'
v3path = PARENT / 'extension-v3/catalogue.json'
v2 = json.loads(v2path.read_bytes())
v3 = json.loads(v3path.read_bytes())
covered = {r['origin']['id'] for r in v3['mutations']}
pending = sorted((r for r in v2['mutations'] if r.get('primary_causal_review', {}).get('status') == 'PENDING_NOT_REVIEWED' and r['origin']['id'] not in covered), key=lambda r: r['origin']['row_index'])
assert len(pending) == 401
selected = pending[300:401]
indexes = [r['origin']['row_index'] for r in selected]
assert indexes == list(range(367,468)) and len(selected) == 101
data = {'count':101,'slice_start':300,'slice_end_exclusive':401,'indexes':indexes,'source_inputs_sha256':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (v2path,v3path)},'original_rows':selected}
(OUT / 'selection.json').write_text(json.dumps(data,indent=2,sort_keys=True)+'\n',encoding='utf-8')
for r in selected:
    print(json.dumps({k:r.get(k) for k in ('id','origin','application','tests','primary_nodes','status','blocked_reasons')},ensure_ascii=True))
