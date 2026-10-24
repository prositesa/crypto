from pathlib import Path
import json
import hashlib
root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
for label in ['R0-R8-169-CEF','R11-165-CEF']:
    for rel in [f'launchers/{label}-process.json',f'launchers/{label}-result.json',f'runs/{label}/results.json']:
        p=root/rel
        if not p.exists():
            print('ABSENT',rel)
            continue
        d=json.loads(p.read_bytes())
        print(rel, json.dumps({k:d[k] for k in ['pid','exit','label','bundle_sha256','source_head','status','summary','source_unchanged','private_fully_restored','completed_selected_rows','error','fatal_error'] if k in d}),flush=True)
        if 'results' in d:
            print('NONSTRICT',json.dumps([{k:r[k] for k in ['id','status','reason','log','primary_nodes','failure_types'] if k in r} for r in d['results'] if r['status']!='KILLED_CANDIDATE']),flush=True)
            print('RESULT_KEYS',list(d),'BASELINES',len(d.get('baselines',{})),'COMPLETED',len(d['results']))
    p=root/'launchers'/f'{label}.log'
    print('LOGTAIL',label,'\n',p.read_text(encoding='utf-8',errors='replace')[-5000:])
for p in sorted((root/'packs/r0-r8-release-review').iterdir()):
    print('R0REVIEWFILE',p.name)
for p in sorted((root/'packs/r11-reviewed').iterdir()):
    print('R11FILE',p.name)
for name in ['current-inventory.json']:
    p=root/'obligations'/name
    d=json.loads(p.read_bytes())
    print('OBLIGATIONS_KEYS',name,list(d))
for name in ['first356.json']:
    p=root/'acceptance'/name
    d=json.loads(p.read_bytes())
    print('ACCEPTANCE',name,hashlib.sha256(p.read_bytes()).hexdigest(),d['total_accepted'])
