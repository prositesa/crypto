"""Git/index metadata source equation. No generic tracked-file filesystem reads."""
import argparse,hashlib,json,os,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path);p.add_argument('--head');a=p.parse_args();A=Path(__file__).resolve().parent;P=json.loads((A/'PREVIEW.json').read_text())
def git(*args):
 if args[0] in {'diff','status'}:args=(*args,':(exclude,glob)**/bootstrap*.toml') if '--' in args else (*args,'--','.',':(exclude,glob)**/bootstrap*.toml')
 return subprocess.check_output(['git','-C',str(a.repo),*args],env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'})
assert a.head=='9c333e0b4dec344db4e07e736672ce0e1f4f18d4' and git('rev-parse','HEAD').decode().strip()==a.head
assert git('rev-parse','MERGE_HEAD').decode().strip()==P['main_head']
actual={}
for record in git('ls-files','--stage','-z').split(b'\0'):
 if record:
  meta,path=record.split(b'\t');mode,oid,stage=meta.decode().split();path=path.decode()
  if not path.startswith('docs/'):
   assert stage=='0';actual[path]=[mode,oid]
assert actual==P['all_expected_non_doc']
assert set(git('diff','--name-only').decode().splitlines())<=set(P['conflicts'])
doc=json.loads((A/'ACTUAL-DOCS.json').read_text())
for row in doc['files']:
 data=(a.repo/row['path']).read_bytes();assert hashlib.sha256(data).hexdigest()==row['sha256']
 assert not any(x.startswith((b'<<<<<<< ',b'=======',b'>>>>>>> ')) for x in data.splitlines())
names=set(git('diff','--name-only','HEAD').decode().splitlines())|set(git('diff','--cached','--name-only').decode().splitlines())
assert names==set(json.loads((A/'EXPLICIT-COMMIT-FILES.json').read_text()))
assert not git('ls-files','--others','--exclude-standard').strip()
r={'status':'GREEN_BEFORE_ADD_COMMIT_PUSH_METADATA_ONLY','source_objects':len(actual),'outside_public4_exact_Root':P['outside_public4'],'public4_exact_Main_and_qualified_fcac':True,'source_hunk_manual_edits':False,'protected_names':'UNREAD_UNQUALIFIED,Git/indexmetadataONLY','source11_overlay':False,'currentdefault_R11_Source17privateRoot':'HELD','runtime_phase_grant':False}
(A/'ACTUAL-PREFLIGHT.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8');print(json.dumps(r))
