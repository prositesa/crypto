from pathlib import Path
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
def run(*args):return subprocess.check_output(args,cwd=ROOT,encoding='utf-8').strip()
assert run('git','status','--porcelain')==''
claim={'owner':'UID / existing PR134 continuation / win-naji; Root technical reviewer',
 'paths':['src/trader/sys/control/authority.py','tests/unit/control/test_authority_lifetime.py','src/trader/sys/service/admin_reads.py','tests/unit/service/test_admin_live_status.py'],
 'cause':'Real delivered read-surface + original Root safety dependency makes actual live_authorized wait on native lifetime RLock held across grant audit. Earlier2166 old-input pass does not qualify this graph edge.',
 'public_API':'AuthorityState.status_nowait() -> tuple[bool,bool,bool] | None',
 'algorithm':'Acquire SAME native lifetime RLock with blocking=False. Busy returnsNone. While held capture unchanged original live_authorized, stop_live_active, emergency_active properties exactly once, finallyrelease. No await/Writer/clock/permission or altered grant/getter.',
 'consumer_delta':'ONLY _authority and LiveStatusRequest _status branch consume this real original-owner snapshot once; busy returns original UNAVAILABLE. All remaining Claude reader algorithms/peer checks/wire unchanged.',
 'tests':'Whole original test_authority_lifetime.py and test_admin_live_status.py. Actual blocked grant audit/RLock thread, event-loop progress, current flags and original refusal/retirement. No increased product budgets.',
 'rejected_alternative':'No coroutine.send/close pump: an unknown future callee can start owned I/O beforeyield, and forcedclose cannot prove physicalretirement.',
 'source_authoring':'Claim before this supplemental four-file edit; existing source integration stages remain preserved.',
 'phase_accepted':False}
(Q/'NONBLOCKING_AUTHORITY_STATUS_SUPPLEMENT.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
body=('CLAIM BEFORE SOURCE: UID owns src/trader/sys/control/authority.py plus WHOLE tests/unit/control/test_authority_lifetime.py, '
 'and ONLY _authority/live-status helper adaptation in src/trader/sys/service/admin_reads.py plus WHOLE tests/unit/service/test_admin_live_status.py. '
 'Actual merged safety lifetime RLock makes the earlier delivered reader block on a grant audit; old2166 passes remain old-input evidence. '
 'Add real AuthorityState.status_nowait()->tuple[bool,bool,bool] orNone, SAME RLock acquireFalse/finallyrelease and original three getters; no await, Writer, new authority or grant/getter change. '
 'The real reader captures once; busy gives original UNAVAILABLE, all other Claude reader algorithms and native peer/wire semantics exact. '
 'No coroutine pump, donated flags or lock held across a real await. Actual blocked-native-audit/thread/loop/currentflag/retirement controls required. '
 'Evidence native-execution-prerequisites-20261107/NONBLOCKING_AUTHORITY_STATUS_SUPPLEMENT.json. Branch claim before source; same PR134/current integrated gates/review/phase acceptance remain OPEN.')
path=ROOT/'docs/HANDOFF.md';before=path.read_bytes();text=before.decode('utf-8')
anchor='## Now (current entries only)\n\n';table='| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor)==text.count(table)==1
text=text.replace(anchor,anchor+'- **P5 nonblocking native authority status integration CURRENT:** '+body+'\n',1)
text=text.replace(table,table+'| P5 nonblocking native authority status integration | UID author / Root review / win-naji | '+body+' |\n',1)
old='Preserve exact delivered codec/read algorithms/compose_admin semantics and the Root factory body where both exist; preserve all conflict stages.'
assert text.count(old)==2
text=text.replace(old,'Preserve delivered codec/read algorithms/compose_admin semantics and the Root factory body where both exist, except the precisely claimed native authority status helper integration; preserve all conflict stages.')
assert path.read_bytes()==before
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','diff','--check'],cwd=ROOT,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=ROOT,check=True)
subprocess.run(['git','commit','-m','docs: claim bounded native authority status integration'],cwd=ROOT,check=True)
subprocess.run(['git','push','origin','main'],cwd=ROOT,check=True)
head=run('git','rev-parse','HEAD');assert run('git','ls-remote','origin','refs/heads/main').split()[0]==head
print(json.dumps({'main':head,'claim':'NONBLOCKING_AUTHORITY_STATUS_SUPPLEMENT.json'}),flush=True)
