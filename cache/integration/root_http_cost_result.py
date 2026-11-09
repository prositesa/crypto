from pathlib import Path
import hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');D=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/http-phase-diagnostic-v1'
rp=R/'.cache/integration/receipts/ROOT-HTTP-COST-A027-ARM.json';r=json.loads(rp.read_text(encoding='utf-8'));assert r['exit']!=0 and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raw=Path(r['worktree'])/'.cache/linux-gate/ROOT-HTTP-COST-A027-ARM/run-0001/router-pytest-A.log';copy=rp.with_suffix('.router.log');copy.write_bytes(raw.read_bytes());lines=raw.read_text(encoding='utf-8').splitlines()
line=next(s for s in lines if s.startswith('E ') and 'original_http_trace=' in s);trace=json.JSONDecoder().raw_decode(line.split('original_http_trace=',1)[1])[0]
out={'grade':'ACTUAL_COARSE_SYNC_COST_DIAGNOSTIC_NOT_PHASE_OR_UNIQUE_CAUSE','head':r['before']['head'],'receipt_sha256':hashlib.sha256(rp.read_bytes()).hexdigest(),'raw_sha256':hashlib.sha256(copy.read_bytes()).hexdigest(),'http_event_overflow':trace['overflow'],'cost_count_total_max_ns':trace['cost_count_total_max_ns'],'cost_open':trace['cost_open'],'cost_overlap':trace['cost_overlap'],'faults':trace['faults']}
(D/'ROOT_COST_RESULT.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,indent=2))
