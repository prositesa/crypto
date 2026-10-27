"""Actual deploy UID/GID metadata recovery only; not SSH/native producer acceptance."""
import os,sys,json,errno
from pathlib import Path
sys.path.insert(0,'/receiver-source')
from deploy.router import trader_release as release
rootpath=Path(sys.argv[1]);root=release.Directory(rootpath,1003,1004)
class NoCommands:
 def run(self,*args):raise RuntimeError('NO_COMMAND_MAY_RUN')
name='stage-'+'b'*32;original=os.stat;created=[]
def failing(path,*args,**kwargs):
 if path==name and kwargs.get('dir_fd')==root.fd and not created:
  info=original(path,*args,**kwargs);created.append((info.st_dev,info.st_ino));raise OSError(errno.EIO,'owned first-stat witness')
 return original(path,*args,**kwargs)
os.stat=failing
try:
 try:root.create(name)
 except OSError as e:assert e.errno==errno.EIO
 else:raise RuntimeError('FIRST_STAT_NOT_REFUSED')
finally:os.stat=original
held=(rootpath/name).lstat();assert held.st_gid==1003 and held.st_uid==1003 and created==[(held.st_dev,held.st_ino)]
listing=release.Receiver(root,NoCommands(),None,None).listing()
assert listing['releases']==[] and listing['incomplete_staging']==[{'name':name,'state':'HOLD','reason':'EMPTY_UNRECEIPTED'}]
assert (rootpath/name).lstat().st_ino==held.st_ino and list((rootpath/name).iterdir())==[]
# A nonempty primary-GID stage cannot inherit the metadata-only group exception.
case=root.create('case_nonempty');bad='stage-'+'a'*32;os.mkdir(bad,0o750,dir_fd=case.fd)
p=case.path/bad/'foreign';p.write_bytes(b'public retained fixture');p.chmod(0o640)
refused=[]
for label,directory in [('nonempty_primary_gid',case),('foreign_gid',root.child('case_foreign_gid')),('foreign_owner',root.child('case_foreign_owner')),('symlink',root.child('case_symlink'))]:
 try:
  try:release.Receiver(directory,NoCommands(),None,None).listing()
  except (OSError,release.ReleaseError):refused.append(label)
  else:raise RuntimeError('UNQUALIFIED_DIRECTORY_WAS_ACCEPTED')
 finally:directory.close()
assert refused==['nonempty_primary_gid','foreign_gid','foreign_owner','symlink']
profile={}
for line in Path('/proc/self/status').read_text(encoding='utf-8').splitlines():
 k,_,v=line.partition(':')
 if k in {'Uid','Gid','Groups','NoNewPrivs','CapEff','CapBnd'}:profile[k]=v.strip()
assert profile['Uid'].split()==['1003']*4 and profile['Gid'].split()==['1003']*4
assert profile['NoNewPrivs']=='1' and int(profile['CapEff'],16)==int(profile['CapBnd'],16)==0
root.close()
print(json.dumps({'qualified':True,'native_profile':profile,'pre_chown_stage_gid':1003,'verified_parent_gid':1004,'empty_unknown_inode_retained':True,'explicit_hold_without_accepted_release':True,'negative_refusals':refused,'installed_authority':False,'native_release_root_producer':False,'SSH_authentication_proof':False,'phase_complete':False}),flush=True)
