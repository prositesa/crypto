import os,sys,json,stat
from pathlib import Path
sys.path.insert(0,'/receiver-source')
from deploy.router import trader_release as release
root=release.native_root()
try:
 root.check();actual=root.path.lstat()
 assert root.owner==1003 and root.group==1004 and actual.st_uid==1003 and actual.st_gid==1004
 assert stat.S_IMODE(actual.st_mode)==0o755
 profile={}
 for line in Path('/proc/self/status').read_text(encoding='utf-8').splitlines():
  k,_,v=line.partition(':')
  if k in {'Uid','Gid','Groups','NoNewPrivs','CapEff','CapBnd'}:profile[k]=v.strip()
 assert profile['Uid'].split()==['1003']*4 and profile['NoNewPrivs']=='1'
 assert int(profile['CapEff'],16)==int(profile['CapBnd'],16)==0
 print(json.dumps({'native_root_bound':True,'path':str(root.path),'owner':actual.st_uid,'group':actual.st_gid,'mode':oct(stat.S_IMODE(actual.st_mode)),'profile':profile,'scope':'ACTUAL_CONTROLLED_DEPLOY_ROLE_NOT_SSH','schema_or_install_authority':False,'phase_complete':False}),flush=True)
finally:root.close()
