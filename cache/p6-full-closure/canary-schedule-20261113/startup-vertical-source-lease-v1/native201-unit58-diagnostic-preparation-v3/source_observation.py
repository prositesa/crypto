"""Native201 diagnostic source observation only. No project pre-gate or runtime."""
from pathlib import Path
import ast, hashlib, json, os, re, stat, subprocess
HEAD='c1bea7fe0ca5aa20ea282d10a0fd38cf31c4aeb7'
TREE='382a90d888fb50d5474c8a5e9b88c1495e32c1f2'
ORIGIN_MAIN='7e38c337b82860cebe0e592b34528eeb49ea2ff3'
BASE='e9e5c4bc8f19774bf40cbad0cc94c26de50ff0e4'
OID7='007735c8c2f6a76bc7e5788597dbf8b32228b47f'
TSHA='42f09de2ed39fcfc74b8e9bc51a6e4c424839bcb1abd65dec5f89db8a07d2ae9'
HSHA='d01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58'
NAMED=('tests/unit/scaffold/test_linux_gate_router.py','tests/unit/deploy/test_wrappers_static.py')
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(repository,*args):
 return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=repository,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'))
def rows(raw,index=False):
 assert raw.endswith(b'\0')
 result={};folded=set()
 for record in raw[:-1].split(b'\0'):
  meta,name_raw=record.split(b'\t',1);a,b,c=meta.decode('ascii').split();name=name_raw.decode('utf-8')
  mode,kind,oid=(a,'blob',b) if index else (a,b,c)
  assert not index or c=='0'
  assert kind=='blob' and mode in ('100644','100755') and re.fullmatch('[0-9a-f]{40}',oid) and oid!=OID7
  assert name and all(x not in ('','.','..') for x in name.split('/')) and not any(x in name for x in ('\\',':','\n','\r','\x00'))
  assert name.rsplit('/',1)[-1].casefold()!='bootstrap.toml'
  assert name not in result and name.casefold() not in folded
  result[name]={'mode':mode,'git_blob':oid};folded.add(name.casefold())
 return result
def metadata(repository,detached=None):
 assert git(repository,'rev-parse','HEAD').decode().strip()==HEAD
 assert git(repository,'rev-parse','HEAD^{tree}').decode().strip()==TREE
 assert git(repository,'rev-parse','--show-object-format').strip()==b'sha1'
 assert git(repository,'rev-parse',ORIGIN_MAIN+'^{commit}').decode().strip()==ORIGIN_MAIN
 assert git(repository,'merge-base',ORIGIN_MAIN,HEAD).decode().strip()==BASE
 branch=git(repository,'branch','--show-current').decode().strip()
 if detached is True:assert not branch
 raw=git(repository,'ls-tree','-r','-z',HEAD);idx=git(repository,'ls-files','--stage','-z')
 a=rows(raw);b=rows(idx,True);assert a==b and len(a)==2546
 return a,raw,idx,branch

def capture(repository,evidence,detached=None):
 repository=Path(repository);a,raw,idx,branch=metadata(repository,detached)
 # Complete names/OIDs/index pass above precedes any tracked path stat or read.
 files={}
 for name,item in a.items():
  path=repository
  for part in name.split('/'):
   path=path/part;st=path.lstat();assert not stat.S_ISLNK(st.st_mode) and not (getattr(st,'st_file_attributes',0)&0x400)
  assert stat.S_ISREG(st.st_mode)
  data=path.read_bytes();assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==item['git_blob'],name
  files[name]={**item,'bytes':len(data),'sha256':sha(data),'physical_status':'RAW_MATCHES_GIT_BLOB'}
 assert metadata(repository,detached)[:3]==(a,raw,idx)
 assert sha((evidence/'tools/pregate.py').read_bytes())==TSHA
 assert sha((evidence/'tools/self_oracle_guard.py').read_bytes())==HSHA
 return {'status':'SOURCE_ONLY_OBSERVATION','head':HEAD,'tree':TREE,'git_metadata_count':2546,'physical_included_count':2546,'metadata_sha256':sha(raw),'index_sha256':sha(idx),'files':files,'branch':branch,'protected_NAME':None,'protected_physical':None,'origin_main':ORIGIN_MAIN,'default_merge_base':BASE,'tool_sha256':TSHA,'helper_sha256':HSHA,'git_optional_locks':'0','qualification':'No projectPG invocation, exit-code acceptance or runtime evidence'}

def check(repository,evidence):
 a,meta,idx,_=metadata(repository)
 tool=(evidence/'tools/pregate.py').read_bytes();helper=(evidence/'tools/self_oracle_guard.py').read_bytes()
 assert sha(tool)==TSHA and sha(helper)==HSHA
 ns={'__name__':'native201_source_oracle_only','__file__':str(evidence/'tools/self_oracle_guard.py')};exec(compile(helper,ns['__file__'],'exec'),ns)
 reads={}
 def source(name):
  assert name in a and name.endswith('.py')
  data=git(repository,'cat-file','blob',a[name]['git_blob']);assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==a[name]['git_blob']
  reads[name]={**a[name],'sha256':sha(data),'bytes':len(data)};return data.decode('utf-8')
 def read_module(module):
  assert re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*',module)
  rel=module.replace('.','/')
  for candidate in (rel+'.py',rel+'/__init__.py','src/'+rel+'.py','src/'+rel+'/__init__.py'):
   if candidate in a:return source(candidate)
  return None
 controls=[];issues=[]
 for name in NAMED:
  old=git(repository,'ls-tree','-z',BASE,'--',name)
  if old:rows(old)
  diff=git(repository,'diff','-U0',BASE,HEAD,'--',name).decode('utf-8');added=set()
  for line in diff.splitlines():
   if line.startswith('@@'):
    first,_,count=line.split('+',1)[1].split(' ',1)[0].partition(',');added.update(range(int(first),int(first)+(int(count) if count else 1)))
  text=source(name);findings=ns['findings'](text,name,added,read_module);issues.extend(findings);controls.append({'path':name,'added_lines':sorted(added),'findings':findings})
 assert metadata(repository)[:3]==(a,meta,idx)
 assert (evidence/'tools/pregate.py').read_bytes()==tool and (evidence/'tools/self_oracle_guard.py').read_bytes()==helper
 return {'status':'SOURCE_ORACLE_RED_HOLD' if issues else 'SOURCE_ORACLE_PASS_BOUNDED_NOT_PREGATE','head':HEAD,'tree':TREE,'origin_main':ORIGIN_MAIN,'base':BASE,'count':2546,'tool_sha256':TSHA,'helper_sha256':HSHA,'metadata_sha256':sha(meta),'index_sha256':sha(idx),'named_controls':controls,'literal_module_source_reads':reads,'findings':issues,'product_test_imports':0,'historical_5b_executed':False,'projectPG_executed':False}
