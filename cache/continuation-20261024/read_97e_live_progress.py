import json
import re
import subprocess
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P4-CLOSE-97E')
for p in ['sequential-final-pair/state.json','P4-THOROUGH37/state.json']:
 path=root/p
 if path.exists():
  obj=json.loads(path.read_text(encoding='utf-8'))
  print(json.dumps({'state':p,'keys':list(obj),'summary':{k:v for k,v in obj.items() if isinstance(v,(str,int,bool,type(None)))}}),flush=True)
ps=subprocess.run(['docker','ps','--filter','name=trader-linux-slot-','--format','{{.ID}} {{.Names}}'],capture_output=True,text=True)
for row in ps.stdout.splitlines():
 identifier,name=row.split()
 top=subprocess.run(['docker','top',identifier,'-eo','pid,etimes,pcpu,rss,args'],capture_output=True,text=True)
 logs=subprocess.run(['docker','logs','--tail','3',identifier],capture_output=True,text=True)
 tail=logs.stdout+logs.stderr
 print(json.dumps({'container':name,'top':top.stdout[-1500:],'top_error':top.stderr[-300:],'tail':tail[-600:],'percent':re.findall(r'\[\s*(\d+)%\]',tail)[-1:],'not_terminal_acceptance':True}),flush=True)
