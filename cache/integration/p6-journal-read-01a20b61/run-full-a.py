from pathlib import Path
import subprocess
repo=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-closure-01a20b61')
for args,want in [(['rev-parse','HEAD'],'ab10e9b20e18c95ef0544f9dfc33eb60fcac7001'),(['status','--porcelain'],'')]:
 got=subprocess.run(['git','-C',str(repo),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
 if got!=want: raise RuntimeError('Exact clean qualifying source not proved')
subprocess.run(['C:/Python314/python.exe','-I','C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/qualify.py',str(repo),'P6-JOURNAL-AB10-A','--leg','A','--target','x86','--base','a8b22822cfa3630d2125beb10d41a0a3cc366dfb'],check=True,encoding='utf-8')
