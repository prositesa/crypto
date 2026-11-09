import ast,hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
def git(*a):return subprocess.check_output(['git','-C',str(W),*a]).decode('utf-8').strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert git('rev-parse','HEAD')=='ae5604af1ac1d96b09eface358858fe420e0b610'
assert not git('status','--porcelain')
assert sha(Q/'ROOT_SYSTEMCLOCK_N1_TEST_SOURCE_LEASE.json')=='4add46dfb31d29c47efaa61689c59f89a65e9d9a330c1940df681f9a757714e5'
assert sha(Q/'HISTORICAL_SYSTEMCLOCK_TYPED_DATA_CENSUS_V2.json')=='503e77a0059138abbd5fb022c39169e641be7e8bfb2ffb52e5dc5193a29da565'
old={
 'tests/unit/store/test_order_machine.py':'native_machine_risk',
 'tests/unit/service/test_binance_capabilities.py':'_native_parts',
 'tests/unit/service/test_native_recon_absence_receiver.py':'_receiver',
}
before=Q/'systemclock-fixture-before'
before.mkdir(exist_ok=True)
rows=[]
for i,(rel,name) in enumerate(old.items()):
 p=W/rel;b=p.read_bytes();(before/f'{i}.bin').write_bytes(b)
 t=ast.parse(p.read_text(encoding='utf-8'));n=[x for x in t.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==name];assert len(n)==1
 rows.append({'file':rel,'node':name,'sha256':sha(p),'node_ast_sha256':hashlib.sha256(ast.dump(n[0],include_attributes=False).encode()).hexdigest(),'before':f'{i}.bin'})
for rel in ['tests/support/recon_real_clock.py','tests/unit/service/test_native_system_history_real_clock.py']:
 assert not (W/rel).exists(),rel
hf=W/'docs/HANDOFF.md';s=hf.read_text(encoding='utf-8')
oldtext='Exact newhelper sourcelease/fieldqualification remainspending, no newimplementation/native byauthor.'
newtext=('CLAIM BEFORECODE canonical0e709/lease4add: exact3testhelpers native_machine_risk/_native_parts/_receiver +NEW tests/support/recon_real_clock.py and tests/unit/service/test_native_system_history_real_clock.py ONLY. Typed34-field census503e77 complete (coin mapping ms closure correction retained beforecode); no generic restamper. Actual SystemClock from initial Writer, dynamic sameClock declared FixtureTime replacement, fresh pre-admission DATA aftersetup, same SQLite/Clock/kernelboot onreopen. None defaults/testbodies/product exact, no admitted-context or persistedtime refresh, original1s entry/30sFULL unchanged. N1 FIRST, hostile4 authoredbuthelduntilN1, N16/N128 NOTreleased. Implementation/currentchecks/PG/ONEreview/native UNRUN; Rootonly native. ProductionAAL ownerPhase9 per bounded P5_AAL_EFFECTIVE_SCOPE_READONLY fb227, not P5-specific blocker; P5 controlled originalP4/native pipeline+protected default/gates remainrequired.')
assert s.count(oldtext)==3
hf.write_text(s.replace(oldtext,newtext),encoding='utf-8',newline='\n')
(before/'BEFORE.json').write_text(json.dumps({'base':'ae5604af1ac1d96b09eface358858fe420e0b610','lease':'4add46df','census':'503e77a0','nodes':rows,'new_files':['tests/support/recon_real_clock.py','tests/unit/service/test_native_system_history_real_clock.py'],'native':'ROOTONLY_UNRUN','product':'4404 byteexact'},indent=2)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','-C',str(W),'diff','--check'],check=True)
assert git('diff','--name-only')=='docs/HANDOFF.md'
subprocess.run(['git','-C',str(W),'add','docs/HANDOFF.md'],check=True)
subprocess.run(['git','-C',str(W),'commit','-m','docs(recon): claim original SystemClock fixture controls'],check=True)
print(json.dumps({'claim':git('rev-parse','HEAD'),'before_packet_sha256':sha(before/'BEFORE.json')},indent=2))
