from pathlib import Path
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
h4=root/'.cache/continuation-20261024/h4-execution'
records=[]
for label in ['R11-165-CEF','R0-R8-169-CEF']:
    pid=json.loads((h4/'launchers'/f'{label}-process.json').read_bytes())['pid']
    r=subprocess.run(['tasklist.exe','/FI',f'PID eq {pid}','/FO','CSV','/NH'],capture_output=True,text=True)
    records.append({'label':label,'pid':pid,'exit':r.returncode,'tasklist':r.stdout.strip(),'stderr':r.stderr.strip()})
ps=subprocess.run(['docker','ps','-a','--format','{{json .}}'],capture_output=True,text=True)
print(json.dumps({'processes':records,'docker_exit':ps.returncode,'containers':ps.stdout,'stderr':ps.stderr}),flush=True)
(h4/'phase4-native-process-snapshot.json').write_text(json.dumps({'processes':records,'docker_exit':ps.returncode,'containers':ps.stdout,'stderr':ps.stderr},indent=2)+'\n',encoding='utf-8')
