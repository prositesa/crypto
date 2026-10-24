import json
import subprocess
for name in ['trader-linux-slot-2','trader-linux-slot-3']:
 r=subprocess.run(['docker','logs','--tail','35',name],capture_output=True,text=True,encoding='utf-8',errors='replace')
 t=subprocess.run(['docker','top',name,'-eo','pid,etimes,pcpu,rss,args'],capture_output=True,text=True,encoding='utf-8',errors='replace')
 print(json.dumps({'container':name,'log_exit':r.returncode,'logs':(r.stdout+r.stderr)[-6500:],'top_exit':t.returncode,'top':t.stdout[-2200:]},ensure_ascii=False),flush=True)
