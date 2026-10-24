from pathlib import Path
import json
root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
d=json.loads((root/'acceptance-proposals/mv01-16/acceptance-proposal.json').read_bytes())
print(json.dumps({'manual_required_failure_signatures':d['manual_required_failure_signatures'],'late_scope_import_ids':d['late_scope_import_ids'],'late_scope_import_proof':d['late_scope_import_proof']},indent=2),flush=True)
for row in d['rows']:
    if row['raw_status']=='INFRA': print(json.dumps(row,indent=2),flush=True)
