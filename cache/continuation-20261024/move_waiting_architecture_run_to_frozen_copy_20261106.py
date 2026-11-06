from pathlib import Path
import hashlib
import json
import os
import signal
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
A=R/'.cache/continuation-20261024/linux-archives/P6-ARCH-REPAIR-CURRENT-20261106'
W=R/'.claude/worktrees/p6-arch-review-60ab'
label='P6-ARCH-FAILED2-AND-AFFECTED-ARM'
assert not (A/(label+'.log')).exists()
read='Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,CommandLine | ConvertTo-Json -Compress'
allrows=json.loads(subprocess.check_output(['powershell.exe','-NoProfile','-Command',read],text=True,encoding='utf-8'))
rows=[x for x in allrows if x['Name']=='python.exe' and (x['CommandLine'] or '').endswith(
 ' -I -X utf8 .cache/continuation-20261024/queue_architecture_repair_scope_20261106.py')]
assert len(rows)==1
row=rows[0];pid=row['ProcessId']
assert not any(x['ParentProcessId']==pid for x in allrows),'Own waiting queue has a child: do not interrupt'
assert not (A/(label+'.log')).exists()
dest=A/'ORIGINAL_WAIT_QUEUE_STOP.json';assert not dest.exists()
dest.write_text(json.dumps({'state':'STOP_OWN_WAIT_ONLY_BEFORE_NATIVE_LAUNCH',
 'pid':pid,'command':row['CommandLine'],'child_count':0,'tests_launched':False,
 'earlier_script_failure':'PowerShell file execution policy refused before any action; policy unchanged; ordinary Python process control used.',
 'reason':'Same exact native test moved to preclaimed immutable Git review copy; no passed/native test replay.'},indent=2)+'\n',encoding='utf-8')
os.kill(pid,signal.SIGTERM)
assert not (A/(label+'.log')).exists()
assert not W.exists()
subprocess.run(['git','worktree','add','--detach',str(W),
 '60abde459d105332a07ff2518aa62757930e41db'],cwd=R,check=True)
m=json.loads((A/'manifest.json').read_text(encoding='utf-8'))
assert all(hashlib.sha256((W/n).read_bytes()).hexdigest()==h for n,h in m['files'].items())
assert not (W/'.cache').exists(),'Never restore cache/memory to test review copy'
old=R/'.cache/continuation-20261024/queue_architecture_repair_scope_20261106.py'
source=old.read_text(encoding='utf-8')
assert source.count("W = R / '.claude/worktrees/p6-attestd-runkinds'")==1
source=source.replace("W = R / '.claude/worktrees/p6-attestd-runkinds'",
                      "W = R / '.claude/worktrees/p6-arch-review-60ab'")
source=source.replace("f'QUEUE_READONLY_LOCK_{attempt:03d}.json'","f'COPY_QUEUE_READONLY_LOCK_{attempt:03d}.json'")
new=R/'.cache/continuation-20261024/queue_frozen_copy_architecture_scope_20261106.py'
assert not new.exists();new.write_text(source,encoding='utf-8')
(A/'FROZEN_REGISTERED_REVIEW_COPY.json').write_text(json.dumps({'copy':str(W),
 'head':m['head'],'archive_sha256':m['archive_sha256'],'all2309pins_equal':True,
 'cache_memory_restored':False,'new_branch':False,'claimed_main':'111ac46c3fa6c32ce08f223b2827147c1e2fbce0',
 'native_tests_replayed':False,'production_source_copy_freed':True},indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I','-X','utf8',str(new)],cwd=R,check=True)
