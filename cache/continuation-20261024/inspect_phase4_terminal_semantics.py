from pathlib import Path
import json
import sys
b=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
for label in sys.argv[1:]:
    d=json.loads((b/'runs'/label/'results.json').read_bytes())
    assert d['completed_selected_rows'] and d['private_fully_restored']
    for r in d['results']:
        if r['status']=='INFRA':
            print(json.dumps({'id':r['id'],'path':r['path'],'hash':r.get('mutant_sha256'),'failures':r['proof']['failures']}))
