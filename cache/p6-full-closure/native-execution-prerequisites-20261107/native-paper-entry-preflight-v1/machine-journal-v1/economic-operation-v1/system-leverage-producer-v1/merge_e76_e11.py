from pathlib import Path
import subprocess,json,re,hashlib
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings');Q=Path(__file__).parent/'merge-e76-v1';Q.mkdir(exist_ok=True)
def run(*args):return subprocess.run(args,cwd=W,check=True,capture_output=True).stdout
base=run('git','rev-parse','HEAD').decode().strip();assert base=='c47e9fc712dcc39e68c9f5d817626e7d593b0d18';incoming=run('git','rev-parse','e76e9e370').decode().strip()
for rel in ('AGENTS.md','docs/HANDOFF.md'):
 for i in (1,2,3):(Q/f'{Path(rel).name}.stage{i}').write_bytes(run('git','show',f':{i}:{rel}'))
 p=W/rel;t=p.read_text(encoding='utf-8')
 def resolve(m):
  if rel=='AGENTS.md':return m[1]+m[2]
  ours=m[1].splitlines();theirs=m[2].splitlines()
  return '\n'.join([x for x in ours if x.startswith('- E11:')]+[x for x in theirs if x.startswith('- UID:')])+'\n'
 t,n=re.subn(r'<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>>[^\n]+\n',resolve,t,flags=re.S);assert n==1;(p).write_text(t,encoding='utf-8',newline='\n')
for rel in ('src/trader/store/repos/paper.py','src/trader/store/repos/paper_risk.py','tests/unit/service/test_native_paper_system_journal.py','tests/unit/service/test_native_paper_initial_state.py'):
 assert (W/rel).read_bytes()==run('git','show',f'{incoming}:{rel}'),rel
assert not run('git','diff',base,'--','src/trader/risk','src/trader/sys','src/trader/adapters','src/trader_domain','tests/unit/service/test_native_paper_system_settings.py')
p=W/'docs/HANDOFF.md';t=p.read_text(encoding='utf-8');old=next(x for x in t.splitlines() if x.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
t=t.replace(old,old.replace('NEXT ordinary latestUID helper/reopen tests and closedContext supplier,','Ordinary latestUIDe76 actualGENESIS/reopen helper+15tests now integrated, all4incomingfiles byteexact/own7 exactc47. NEXT closedContext supplier,'),1);p.write_text(t,encoding='utf-8',newline='\n')
run('git','add','AGENTS.md','docs/HANDOFF.md');run('git','diff','--cached','--check');run('git','commit','-m','Merge genuine SYSTEM reopen tests preserving actual worker supplier')
run('git','push','origin','codex/p5-native-paper-system-settings')
v={'head':run('git','rev-parse','HEAD').decode().strip(),'parents':[base,incoming],'incoming4_byteexact':True,'own7_bytes_exact':True,'conflicts':'all3 stages bothdocs saved; latest E11 and UID statuses preserved, bothAGENTSlessons retained','native':0}
raw=(json.dumps(v,indent=2)+'\n').encode();(Q/'PROOF.json').write_bytes(raw);print(json.dumps({'head':v['head'],'sha256':hashlib.sha256(raw).hexdigest()}))
