from pathlib import Path
import subprocess,json,hashlib,re
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings');Q=Path(__file__).parent/'merge-811-v1';Q.mkdir(exist_ok=True)
def run(*args):return subprocess.run(args,cwd=W,check=True,capture_output=True).stdout
base=run('git','rev-parse','HEAD').decode().strip();incoming=run('git','rev-parse','81158e657').decode().strip()
for i in (1,2,3):(Q/f'AGENTS.stage{i}').write_bytes(run('git','show',f':{i}:AGENTS.md'))
p=W/'AGENTS.md';t=p.read_text(encoding='utf-8');t,n=re.subn(r'<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>>[^\n]+\n',lambda m:m[1]+m[2],t,flags=re.S);assert n==1;p.write_text(t,encoding='utf-8',newline='\n')
for rel in ('src/trader/store/repos/paper.py','src/trader/store/repos/paper_risk.py','tests/unit/service/test_native_paper_system_journal.py'):
    assert (W/rel).read_bytes()==run('git','show',f'{incoming}:{rel}'),rel
assert not run('git','diff',base,'--','src/trader/risk','src/trader/sys','src/trader/adapters','src/trader_domain')
run('git','add','AGENTS.md','docs/HANDOFF.md');run('git','diff','--cached','--check');run('git','commit','-m','Merge actual Store SYSTEM context supplier preserving all physical paths')
run('git','push','origin','codex/p5-native-paper-system-settings')
v={'head':run('git','rev-parse','HEAD').decode().strip(),'parents':[base,incoming],'conflict':'all3 AGENTS stages archived; both retained','incoming3_byteexact':True,'other_source_bytes_exact':True,'native':0}
(Q/'PROOF.json').write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8');print(v['head'])
