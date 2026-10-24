from pathlib import Path
import json
b=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
d=json.loads((b/'packs/r11-semantic-42-observation/kr4-runtime-review.json').read_bytes())
for r in d['rows']:
    print(json.dumps({'id':r['id'],'kind':r['native_classification'],'cause':r['independent_valid_fixture_causal_review'],'failures':[(f['exception_type'],f['message'][:140],f['longrepr_sha256']) for f in r['actual_failures']]}))
v=json.loads((b/'runs/R11-V5-170-CEF/results.json').read_bytes())
for r in v['results']:
    if r['status']!='KILLED_CANDIDATE':print(json.dumps({'v5':r['id'],'row_keys':list(r),'failures':r['proof']['failures']}))
