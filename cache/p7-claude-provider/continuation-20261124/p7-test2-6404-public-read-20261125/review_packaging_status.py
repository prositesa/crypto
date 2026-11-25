"""CACHE packaging metadata: matching reviews are read, never called pending by omission."""
from pathlib import Path
import hashlib
import json
import subprocess

A=Path(__file__).resolve().parent
W=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/worktrees/p7-target-witness-source2-01a20b62')

def matching_review_status(head: str) -> dict:
    records=[]
    for folder in (A/'source2-static/final',A/'source2-admission-r1'):
        for path in sorted(folder.glob('independent-source-review-*.json')):
            value=json.loads(path.read_bytes())
            if value.get('actual_head')!=head:
                continue
            pins=value.get('source_pins')
            if type(pins) is not dict or set(pins)!={'scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py'}:
                raise RuntimeError('Matching review schema requires explicit inspection, never PENDING')
            for name,row in pins.items():
                raw=subprocess.run(['git','-C',str(W),'show',head+':'+name],capture_output=True,check=True).stdout
                if hashlib.sha256(raw).hexdigest()!=row['after_sha256']:
                    raise RuntimeError('Matching-head review source pin differs')
            records.append({'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'recorded_at_utc':value['recorded_at_utc'],'status':value['status'],'findings':[x['id'] for x in value['findings']],'complete_source_batch':value.get('complete_source_batch',False)})
    if not records:
        return {'head':head,'status':'NO_MATCHING_REVIEW_RECORD_YET','findings':None,'records':[]}
    records.sort(key=lambda value:value['recorded_at_utc'])
    return {'head':head,'status':records[-1]['status'],'findings':records[-1]['findings'],'records':records}

if __name__=='__main__':
    head=subprocess.run(['git','-C',str(W),'rev-parse','HEAD'],capture_output=True,text=True,check=True).stdout.strip()
    print(json.dumps(matching_review_status(head),indent=2))
