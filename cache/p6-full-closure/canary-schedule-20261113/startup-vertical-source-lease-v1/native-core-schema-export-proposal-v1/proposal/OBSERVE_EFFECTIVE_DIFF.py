from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,difflib
R=Path('C:/Users/NSDAA/CRYPTO');E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1';P=E/'proposal';proof=json.loads((P/'freeze-v1/SOURCE_PROOF.json').read_text(encoding='utf-8'));rows={}
for name,entry in proof['effective_current'].items():
    if entry['current_exact']:continue
    before=(E/'preflight/before/effective'/name).read_bytes();after=(R/name).read_bytes()
    assert hashlib.sha256(after).hexdigest()==entry['observed_current_sha256']
    diff=list(difflib.unified_diff(before.decode('utf-8').splitlines(),after.decode('utf-8').splitlines(),n=2));rows[name]=entry|{'diff':diff}
out={'at':datetime.now(timezone.utc).isoformat(),'status':'CURRENT_EFFECTIVE_CHANGES_READONLY_NOT_REQUALIFIED_PHASE_ACCEPTANCE','rows':rows,'scope':'Frozen claim/effective bytes retained; current amendments are exposed for owner review before physical adoption, not silently substituted.'}
(P/'freeze-v1/EFFECTIVE_CURRENT_DIFF.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({name:{'sha256':v['observed_current_sha256'],'diff_lines':len(v['diff']),'diff':v['diff'][:100]} for name,v in rows.items()},ensure_ascii=False,indent=2))
