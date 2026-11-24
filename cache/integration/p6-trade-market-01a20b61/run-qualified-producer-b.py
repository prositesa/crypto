from pathlib import Path
import subprocess
repo=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-trade-join-01a20b61')
for args,want in [(['rev-parse','HEAD'],'f1302c750eadb61314fa07a046165ceaac1642cb'),(['status','--porcelain'],'')]:
 got=subprocess.run(['git','-C',str(repo),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
 if got!=want: raise RuntimeError('Exact clean allocated source not proved')
subprocess.run(['C:/Python314/python.exe','-I','C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/qualify.py',str(repo),'P6-TRADE-F130-B','--leg','B','--target','x86','--base','6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b'],check=True,encoding='utf-8')
