from pathlib import Path
import hashlib
import json
import re

base=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/public-market-sse-next-preflight-v1')
p=base/'QUALIFICATION.json'
original=p.read_bytes(); data=json.loads(original.decode('utf-8'))
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(original)=='41e8abf1cd9b7b3ae9489db31a9fca5ef805b55dd2febb1a0dd7d996c895e3e9'
rows=data['ownership']['relevant_current_rows']
actual=[r for r in rows if re.search(r'\bsse\b|market[- ]stream',r['task'],flags=re.IGNORECASE)]
assert actual==[]
historical=base/'QUALIFICATION.initial-owner-substring.json'
assert not historical.exists()
assert p.resolve().parent==historical.resolve().parent==base.resolve()
p.rename(historical)
assert historical.read_bytes()==original
data['ownership']['dedicated_active_sse_source_rows']=actual
data['ownership']['owner_match_correction']={'initial_artifact':str(historical),'sha256':sha(original),'cause':'Substring sse falsely matched JESSE and assets; corrected to standalone SSE or market-stream task wording. Those rows remain relevant existing dependencies, not active dedicated SSE source ownership. No source/gate action arose from initial preparation.'}
data['activity']='Readonly source/plans/HF and stdlib AST/hash only. No source/Git/HF/main/runtime/tests/native/network or repeated exitmapping/gates. Final output plus preserved initial owner-keyword preparation correction; no product work.'
p.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
print(json.dumps({'path':str(p),'sha256':sha(p.read_bytes()),'dedicated_sse_source_rows':actual,'historical_preserved':str(historical)},indent=2))
