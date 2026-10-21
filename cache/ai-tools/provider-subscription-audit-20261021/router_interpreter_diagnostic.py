"""Bounded version-only checks of existing Python runtimes, no provider/account/files."""
import datetime
import json
import pathlib
import shlex
import subprocess
import time

root=pathlib.Path(__file__).resolve().parent
target=root/'router-interpreter-diagnostic.json'
assert not target.exists()
commands=[['/usr/bin/timeout','-k','1','5','/usr/local/bin/python3','-I','-S','--version'],
          ['/usr/bin/timeout','-k','1','5','/usr/bin/python3','-I','-S','--version'],
          ['/usr/bin/stat','-c','%n %F %s','/home/trader/ai-setup/install_verified_dsh.py',
           '/home/trader/.local/bin/dsh','/home/trader/.local/opt/dsh-0.2.1-rc.2']]
base=['ssh','-i',str(pathlib.Path.home()/'.ssh/trader_vps_ed25519'),'-p','22',
      '-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes',
      '-o','ConnectTimeout=10','--','trader@172.31.0.2']
receipt={'started_utc':datetime.datetime.now(datetime.UTC).isoformat(),
         'scope':'existing interpreter --version only and exact install-path stat', 'checks':[]}
for command in commands:
    started=time.monotonic()
    item={'command':command}
    try:
        result=subprocess.run([*base,shlex.join(command)],capture_output=True,text=True,timeout=20)
        item.update(exit=result.returncode,stdout=result.stdout[:1800],stderr=result.stderr[:1800])
    except subprocess.TimeoutExpired as error:
        item.update(exit=None,status='SSH_EXEC_TIMEOUT20',
                    stdout=(error.stdout or b'').decode(errors='replace')[:1800],
                    stderr=(error.stderr or b'').decode(errors='replace')[:1800])
    item['seconds']=round(time.monotonic()-started,3)
    receipt['checks'].append(item)
target.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
