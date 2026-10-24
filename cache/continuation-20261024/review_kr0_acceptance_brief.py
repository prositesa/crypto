from pathlib import Path
import json
area=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution/acceptance-proposals/kr0-eighteen')
d=json.loads((area/'acceptance-proposal.json').read_bytes())
print(json.dumps({k:v for k,v in d.items() if k not in {'rows','pinned_inputs','packs'}},indent=2),flush=True)
for row in d['rows']:
    print(json.dumps({k:row[k] for k in ['id','description','raw_status','causal_summary','primary_nodes','failures'] if k in row}),flush=True)
