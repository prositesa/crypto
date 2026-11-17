from pathlib import Path
import ast,hashlib,json,subprocess
E=Path(__file__).parent.parent
source=E/'src/pregate.py';raw=source.read_bytes();ns={'__name__':'inert_installed','__file__':str(source)}
exec(compile(raw,str(source),'exec'),ns)
helper=ns['load_fast_fence']();provider_path,pr,provider=ns['load_history_provider']()
scratch=E/'control-installed-public';scratch.mkdir()
calls=[]
def run(*args):return subprocess.run(args,cwd=scratch,capture_output=True,check=True).stdout
run('git','init','-b','main');run('git','config','user.name','Public');run('git','config','user.email','public@example.invalid')
(scratch/'public.txt').write_text('before\n',encoding='utf-8');run('git','add','.');run('git','commit','-m','before')
base=run('git','rev-parse','HEAD').decode().strip();run('git','update-ref','refs/remotes/origin/main',base)
(scratch/'public.txt').write_text('after\n',encoding='utf-8');run('git','add','.');run('git','commit','-m','after')
original=ns['_raw_git']
def counted(wt,*args,**kw):
 calls.append(args)
 assert not (args[:2]==('cat-file','blob') and args[2]==provider['OID'])
 return original(wt,*args,**kw)
ns['_raw_git']=counted
policy=ns['_PublicSourcePolicy'](str(scratch),provider)
assert policy.head!=policy.default
original_validate=provider['validate'];before=len(calls)
with helper['installed'](ns,policy,provider) as mode:
 assert mode['git_mode']=='COMBINED_GIT_REFS'
 entered=len(calls)
 assert policy.body(policy.head,'public.txt')==b'after\n'
 actual=calls[entered:]
 assert actual==[('rev-parse','HEAD','origin/main'),('cat-file','blob',policy.current['public.txt'][1]),('rev-parse','HEAD','origin/main')],actual
assert ns['_raw_git'] is counted
assert provider['validate'] is original_validate
ref=scratch/'.git/refs/remotes/origin/main';old=ref.read_bytes();refused=False
try:
 with helper['installed'](ns,policy,provider):
  ref.write_text(policy.head+'\n',encoding='utf-8');prior=len(calls)
  try:policy.body(policy.head,'public.txt')
  except RuntimeError:refused=True
  else:raise AssertionError('ref drift accepted')
  assert not any(args[:2]==('cat-file','blob') for args in calls[prior:])
except RuntimeError:
 assert refused
finally:ref.write_bytes(old)
assert ns['_raw_git'] is counted and provider['validate'] is original_validate
result={'status':'PASS_INSTALLED_PUBLIC_LIFECYCLE','calls':calls[before:],'head_distinct_default':True,'original_class_used':True,'no7body':True,'source_sha256':hashlib.sha256(raw).hexdigest()}
(E/'INSTALLED_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(result['status'])
