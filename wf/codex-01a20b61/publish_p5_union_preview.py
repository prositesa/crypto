import hashlib
from pathlib import Path
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-coordination-01a20b61'
H='e9061598ed66de550f95bb4ca6ca5c748f326c43'
if subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD'],text=True).strip()!=H:
    raise RuntimeError('Coordination moved')
e=C/'.cache/integration/p6-phase-join-01a20b61/p5-2142-union-preview-v1/RESULT.json'
if hashlib.sha256(e.read_bytes()).hexdigest()!='1606522607c4ce2e0aa5e03fb38a3f5baeda2e258a81a8ce812b3ee776daed05':
    raise RuntimeError('Preview changed')
p=R/'docs/HANDOFF.md'
raw=p.read_bytes()
t=raw.decode('utf-8')
a='- **P6-EXACT-CURRENT-P5-INTEGRATION-DELIVERY-59016-20261124'
line='- **P5-P6-CURRENT-OBJECT-UNION-PREVIEW-20261124 / TO P5 OWNER:** exact P5 2142b2accf02e46081875bbf1fc400ba758ae125 with released P6 59016bd750c82c31467cf7a4bf73207fda908a67 has NO code conflicts; only docs/HANDOFF.md, docs/spec/mistakes-ledger.md, docs/spec/readme-answers.md. Git merge-tree object-only proof `.cache/integration/p6-phase-join-01a20b61/p5-2142-union-preview-v1/RESULT.json` SHA1606522607c4ce2e0aa5e03fb38a3f5baeda2e258a81a8ce812b3ee776daed05, original checkout/index/branches unchanged; no candidate merge/runtime/acceptance. P5 may ordinarily adopt exactcurrent released590 source now without waiting Source16/Graph8; actualnewfinancial repair/wholegates still required and other activeowners unchanged. Source16 first realLinux defaultissuer/lostreply baseline b9b isRED2/PASS1, archive8e22d476; owner proceeds actualFD1002 control then scopedrepair. Rootdelivery normalsync15544 terminalLOCK_HELD, preserved.\n\n'
if t.count(a)!=1 or 'P5-P6-CURRENT-OBJECT-UNION-PREVIEW-20261124' in t:
    raise RuntimeError('Unexpected preview coordination')
if p.read_bytes()!=raw:
    raise RuntimeError('Concurrent writer')
p.write_bytes(t.replace(a,line+a,1).encode('utf-8'))
print('Prepared object-only conflict result; no source merge or acceptance')
