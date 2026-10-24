from pathlib import Path
from collections import Counter
import json
root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
for label in ['R11-V5-170-CEF','R11-165-SCRATCH','R11-SEMANTIC-42-OBSERVATION','R11-SINGLES-11-CEF','R0-R8-205-ALL-CEF']:
    path=root/'runs'/label/'results.json'
    if not path.exists():
        print(label,'NOT_STARTED')
        continue
    try:d=json.loads(path.read_bytes())
    except ValueError:
        print(label,'CHECKPOINT_WRITING')
        continue
    record={k:d[k] for k in ['status','summary','source_unchanged','private_fully_restored','completed_selected_rows','error'] if k in d}
    record.update(label=label,baselines=Counter(r['status'] for r in d['baselines'].values() if 'status' in r),completed_rows=len(d['results']),baseline_reuse=d.get('baseline_reuse',{}))
    if 'group_ids' in record['baseline_reuse']:record['baseline_reuse']['group_ids']=len(record['baseline_reuse']['group_ids'])
    record['non_strict_rows']=[{'id':r['id'],'status':r['status']} for r in d['results'] if r['status']!='KILLED_CANDIDATE']
    print(json.dumps(record),flush=True)
