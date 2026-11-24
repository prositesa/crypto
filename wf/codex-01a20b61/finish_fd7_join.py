"""Keep both complete documentation histories and prove the exact helper join."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
O=C/'.cache/integration/p6-phase-join-01a20b61/fd7-ordering-join-v1'
B='694ad997ee30fc40e0db3ea431f1b48c8d6b1c07'
H='eea229150fa0dfe5300e96b01a4c96c5689d0b4a'
def git(*args):return subprocess.check_output(['git','-C',str(R),*args])
def sha(b):return hashlib.sha256(b).hexdigest()
assert git('rev-parse','HEAD').decode().strip()==B
assert git('rev-parse','MERGE_HEAD').decode().strip()==H
assert git('diff','--name-only','--diff-filter=U').decode().splitlines()==['docs/HANDOFF.md']
assert not O.exists()
O.mkdir(parents=True)
saved={str(n):git('show',f':{n}:docs/HANDOFF.md') for n in (1,2,3)}
raw=(R/'docs/HANDOFF.md').read_bytes()
saved['working-conflict']=raw
with zipfile.ZipFile(O/'CONFLICT-STAGES.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,value in saved.items():z.writestr(name+'.md',value)
text=raw.decode(); start=text.index('<<<<<<< HEAD\n'); middle=text.index('=======\n',start); end=text.index('>>>>>>> '+H+'\n',middle)
assert text.count('<<<<<<<')==text.count('=======')==text.count('>>>>>>>')==1
resolved=text[:start]+text[start+len('<<<<<<< HEAD\n'):middle]+text[middle+len('=======\n'):end]+text[end+len('>>>>>>> '+H+'\n'):]
pins={'tests/unit/dash/test_server_inherited_tls.py':'c7f2a8ae0ee99834d0f243aa17d8f794893af3070736fb8123f856e92b71dd8b','tests/unit/dash/test_inherited_tls_process_lifetime.py':'f3b92c18d7a5d19cf7b1210e087772567fcf06cfa9b6bffe5ea05d8cd40accaa'}
for path,pin in pins.items():
    value=git('show',H+':'+path)
    assert sha(value)==pin and (R/path).read_bytes()==value
changed=set(git('diff','--name-only',B).decode().splitlines())
assert changed-set(pins)<= {'docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md'}
review=C/'.cache/integration/p6-fd7-process-lifetime-01a20b61/ordering-repair-v2/independent-review.json'
assert sha(review.read_bytes())=='d0c7b7e00b0e8fea50c21faf0daa9d5998f6906c26822901dc7ee4cfb465371f'
proof={'base':B,'incoming':H,'exact_source_pins':pins,'all_other_source_held':True,'conflict':'Only prepended HANDOFF history; all3 stages and working conflict archived then both complete sides retained','review_sha256':sha(review.read_bytes()),'runtime':'Ordinary4GREEN05c48 reused; full/native/default unrun','consumer':'Graph91c8 awaits owner exactc7f2 successor'}
proofraw=(json.dumps(proof,indent=2,sort_keys=True)+'\n').encode();(O/'SOURCE-GUARD.json').write_bytes(proofraw)
row='- **P6-EXACT-FD7-ORDERING-HELPER-JOIN-20261124:** Ordinarily joined explicit releasedeea22915/source9b8 helper2 onto694; exact helperc7f2/testf3b9 and allother-source held proof'+sha(proofraw)+'. Same reviewd0c7 CLOSED0 and real ordinary4GREEN05c48 reused; both causal96bd/73245 and earlier81747 held. Only prepended HANDOFF conflict, allstages archived and both complete histories retained. Graph exactconsumer successor still pending owner, no stale91c8 waiver. Production17/SBX/native4/originalbudgets held; sharedpregate temporaryP5 custody, full qualifying/native/default/phase/release remain OPEN.\n\n'
(R/'docs/HANDOFF.md').write_bytes((row+resolved).encode())
git('add','--','docs/HANDOFF.md')
assert not git('diff','--name-only','--diff-filter=U')
git('diff','--cached','--check')
print(json.dumps({'expected_head':B,'incoming':H,'proof_sha256':sha(proofraw),'staged':git('diff','--cached','--name-only').decode().splitlines()}))
