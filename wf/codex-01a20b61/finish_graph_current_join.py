"""Preserve append-only histories and verify the exact returned Graph consumer."""
from pathlib import Path
import ast,hashlib,json,subprocess,zipfile
C=Path('C:/Users/NSDAA/CRYPTO');R=C/'.claude/worktrees/p6-phase-join-01a20b61';O=C/'.cache/integration/p6-phase-join-01a20b61/graph-current-join-v1'
B='522180900d58d0770ce69ecb7877a3b69c54a0f2';H='31e54c3c119ac71d87d114b708b884ded9acf816'
def git(*args):return subprocess.check_output(['git','-C',str(R),*args])
def sha(b):return hashlib.sha256(b).hexdigest()
assert git('rev-parse','HEAD').decode().strip()==B and git('rev-parse','MERGE_HEAD').decode().strip()==H
assert git('diff','--name-only','--diff-filter=U').decode().splitlines()==['docs/spec/mistakes-ledger.md']
assert not O.exists();O.mkdir(parents=True)
path='docs/spec/mistakes-ledger.md';stages={str(i):git('show',f':{i}:'+path) for i in (1,2,3)};raw=(R/path).read_bytes();stages['working']=raw
with zipfile.ZipFile(O/'CONFLICT-STAGES.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
    for k,v in stages.items():z.writestr(k+'.md',v)
t=raw.decode();assert t.count('<<<<<<<')==t.count('=======')==t.count('>>>>>>>')==1
a=t.index('<<<<<<< HEAD\n');b=t.index('=======\n',a);c=t.index('>>>>>>> '+H+'\n',b)
resolved=t[:a]+t[a+len('<<<<<<< HEAD\n'):b]+t[b+len('=======\n'):c]+t[c+len('>>>>>>> '+H+'\n'):]
script='scripts/linux_trade_portal_control.py';test='tests/unit/service/test_trade_portal_native_controls.py'
s=git('show',H+':'+script);old=git('show',B+':'+script)
assert sha(s)=='4ffcc50b4cdceab874979b649f55c6c00f9d8231107cca3f825c7ef6b5a030f4'
new='c7f2a8ae0ee99834d0f243aa17d8f794893af3070736fb8123f856e92b71dd8b'
tree=ast.parse(old);prior=next(n.value.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='SOURCE16_FIXTURE_SHA256' for x in n.targets))
assert old.count(prior.encode())==s.count(new.encode())==1 and s.replace(new.encode(),prior.encode())==old
assert sha((R/'tests/unit/dash/test_server_inherited_tls.py').read_bytes())==new
traw=git('show',H+':'+test);told=git('show',B+':'+test)
assert sha(traw)=='691c23e667b6798dd15c6be7651bc7a0d3c832eb523b932e6afb8f4997831a42'
assert traw.replace(b'test_actual_control_peer_cannot_send_duplicate_or_nonfinite_document',b'test_actual_control_peer_cannot_donate_duplicate_or_nonfinite_document')==told
for p,value in ((script,s),(test,traw)):assert (R/p).read_bytes()==git('show',':'+p)==value
changed=set(git('diff','--name-only',B).decode().splitlines());assert changed-{script,test}<={'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
proof={'base':B,'incoming':H,'script_sha256':sha(s),'test_sha256':sha(traw),'helper_sha256':new,'inverse_script_one_constant':True,'test_one_name_only_all_frames_held':True,'all_other_source_held':True,'history':'All3 conflict stages saved; both complete append histories kept','qualification':'Full coherent review/PG/B/A/native4/Graph/default remains unrun'}
pr=(json.dumps(proof,indent=2,sort_keys=True)+'\n').encode();(O/'SOURCE-GUARD.json').write_bytes(pr)
(R/path).write_bytes(resolved.encode());git('add','--',path)
hf=R/'docs/HANDOFF.md';current=hf.read_bytes();row='- **P6-GRAPH-CURRENT-HELPER-CONSUMER-JOIN-20261124:** Ordinarily joined explicitly returned31e54 into522180; exactoneconstant91c8→actualreviewedc7f2 plus donate→send test name only, all external frames/assertions/native guards held. Proof'+sha(pr)+', Source9b reviewd0c7/ordinary4GREEN05c48 reused. Only append-ledger conflict, stages saved and both complete histories retained. Root now owns Graphcontrol/test again; DEFAULT9 adoption/contextual same review/full qualifying gates/native/phase still OPEN.\n\n';hf.write_bytes(row.encode()+current);git('add','--','docs/HANDOFF.md');git('diff','--cached','--check')
print(json.dumps({'proof_sha256':sha(pr),'staged':git('diff','--cached','--name-only').decode().splitlines()}))
