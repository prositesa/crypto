from pathlib import Path
import json
import sys
b=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
for label in sys.argv[1:] or ['R11-165-SCRATCH','R0-R8-205-ALL-CEF','R11-COMPOSITE-8-CEF','KR1-CTX4-CEF']:
    p=b/'runs'/label/'results.json'
    if not p.exists():print(label,'NO_NATIVE_RESULTS');continue
    d=json.loads(p.read_bytes())
    print(json.dumps({'label':label,'status':d['status'],'baselines':len(d.get('baselines',{})),'completed':len(d.get('results',[])),'summary':d.get('summary'),'non_strict':[(r['id'],r['status']) for r in d.get('results',[]) if r['status']!='KILLED_CANDIDATE'],'restored':d.get('source_unchanged') and d.get('private_fully_restored'),'wrapper_result':(b/'launchers'/f'{label}-result.json').exists()}))
