from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
Q=Path(__file__).parent
packet=Q/'INTEGRATED_SOURCE_REVIEW_READY.json'
assert hashlib.sha256(packet.read_bytes()).hexdigest()=='183b3390908e2499228c56fb4eb5c972ca61147fb22fa64f28682cdde7cd4f9b'
p=json.loads(packet.read_text(encoding='utf-8'))
W=Path(p['worktree'])
verified={}
for path,info in {**p['source_files'],**p['tests']}.items():
    raw=subprocess.check_output(['git','show',p['head']+':'+path],cwd=W)
    assert hashlib.sha256(raw).hexdigest()==info['sha256'],path
    verified[path]={'sha256':info['sha256'],'lines':len(raw.splitlines())}
result={'reviewer':'recon_takeover / Root01a187fc / win-naji / ONE nonauthor integrated ENTRY batch','target':p['head'],'base':'b11698bea','claim':'Root explicit dispatch; canonicalHF owned Root while Source156 d916 nativefault2 frozen','mode':'readonly immutablegit objects only; no UID/source/tracked edits/testimports/native/Docker','files_verified':verified,'known_OPEN':p['open'],'onebatch':'Reuse closed prior plans metadata review; inspect new sixsource+twowhole tests/inverse/current interfaces; no per-slice newreview or default/ENTRY success inferred.'}
(Q/'RECON_REVIEW_CLAIM.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
