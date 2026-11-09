from pathlib import Path
import hashlib,json,os,subprocess,sys,time
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/run-system-11d9-e11';Q=Path(__file__).parent;TOOL=R/'_wf/claude-85437152/pregate.py'
def git(*a):return subprocess.run(['git',*a],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
def identity():
 return {'head':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}'),'index_tree':git('write-tree'),'tracked_status':git('status','--porcelain','--untracked-files=no'),'origin_main':git('rev-parse','origin/main'),'effective_base':git('merge-base','HEAD','origin/main'),'tool_sha256':hashlib.sha256(TOOL.read_bytes()).hexdigest(),'inputs':{str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [R/'.cache/p5-design/PLAN.md',R/'.cache/brain-design/PLAN.md',R/'.cache/mv-design/PLAN.md',R/'docs/spec/readme-answers.md',R/'docs/spec/RULES-PRECEDENCE.md']}}
before=identity();assert before['head']=='11d9b0da30a55054cbf2d856165ceccce3935bcf' and not before['tracked_status']
argv=['C:/Python314/python.exe','-I',str(TOOL),str(W)];started=time.time();env=dict(os.environ,MYPYPATH=str(W/'src'),PYTHONIOENCODING='utf-8')
with (Q/'PG_COMPLETE_PEER_11D9.log').open('wb') as log:process=subprocess.run(argv,cwd=R,env=env,stdout=log,stderr=subprocess.STDOUT)
after=identity();raw=(Q/'PG_COMPLETE_PEER_11D9.log').read_bytes();v={'grade':'DEFAULT_CURRENT_PREGATE_ONLY_NOT_NATIVE','argv':argv,'exit':process.returncode,'elapsed_s':time.time()-started,'before':before,'after':after,'identity_stable':before==after,'log_sha256':hashlib.sha256(raw).hexdigest(),'printed_affected_scope':[line for line in raw.decode('utf-8','replace').splitlines() if 'run_with_receipt.py' in line],'native':0}
(Q/'PG_COMPLETE_PEER_11D9.json').write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8');print(json.dumps({'exit':v['exit'],'identity_stable':v['identity_stable'],'receipt':str(Q/'PG_COMPLETE_PEER_11D9.json'),'log_sha256':v['log_sha256']}));sys.exit(process.returncode if v['identity_stable'] else 3)
