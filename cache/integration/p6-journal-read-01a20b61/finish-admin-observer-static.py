from pathlib import Path
import subprocess
repo=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-closure-01a20b61')
area=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-journal-read-01a20b61')
p=repo/'tests/unit/brain/test_admin.py'
p.write_bytes(p.read_bytes().replace(b'\r\n',b'\n'))
if b'\r\n' in p.read_bytes(): raise RuntimeError('LF source authoring guard')
python='C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
commands=[['ruff','check','--no-cache','tests/unit/brain/test_admin.py'],['ruff','format','--check','--no-cache','tests/unit/brain/test_admin.py'],['mypy','--strict','--cache-dir',str(area/'mypy-admin-observer'),'tests/unit/brain/test_admin.py']]
for i,args in enumerate(commands):
 with (area/f'admin-observer-static-{i}.stdout.txt').open('wb') as out,(area/f'admin-observer-static-{i}.stderr.txt').open('wb') as err:
  subprocess.run([python,'-m',*args],cwd=repo,check=True,stdout=out,stderr=err)
 print((area/f'admin-observer-static-{i}.stdout.txt').read_text(encoding='utf-8'),flush=True)
p=repo/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8').replace('Claim b9a6913b plus normal sync result recorded separately; static/focused/full changed-input qualification pending.','Claim b9a6913b normal sync terminal LOCK_HELD preserved; Ruff/format1 + strictMypy1 GREEN. Python source authoring now explicitly keeps LF bytes before format/commit; focused/full changed-input qualification pending.',1);p.write_text(s,encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I','C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/checked_commit.py','--repo',str(repo),'--message','test(p6): observe actual bounded account lookup row frontier','--push','HEAD:claude/p6-canary','docs/HANDOFF.md','tests/unit/brain/test_admin.py'],check=True,encoding='utf-8')
