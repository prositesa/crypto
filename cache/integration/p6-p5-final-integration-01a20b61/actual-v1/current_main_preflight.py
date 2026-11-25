"""Exact source equation + documentation proof before final ordinary merge commit."""
import argparse,ast,hashlib,json,os,re,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--head',required=True);a=p.parse_args()
A=Path(__file__).resolve().parent;R=Path('C:/Users/NSDAA/CRYPTO');H='5a9cec63fcb1e350f2da8f4b7c16cbc987d63a44';M='ccf08ed81bc201191ff03377b89ea63e86254cf2'
assert a.head==H
def git(*args):
 if args[0] in {'diff','status'}:args=(*args,':(exclude,glob)**/bootstrap*.toml') if '--' in args else (*args,'--','.',':(exclude,glob)**/bootstrap*.toml')
 return subprocess.check_output(['git','-C',str(a.repo),*args])
assert git('rev-parse','HEAD').decode().strip()==H and git('rev-parse','MERGE_HEAD').decode().strip()==M
base=json.loads((A.parent/'v1/SOURCE-GUARD.json').read_text())
preview=json.loads((A/'current-main-preview/PREVIEW.json').read_text())
expected={path:row['candidate'] for path,row in base['all_non_doc_files'].items()}
main={}
for rec in git('ls-tree','-rz',M).split(b'\0'):
 if rec:
  meta,path=rec.split(b'\t');mode,kind,oid=meta.decode().split();main[path.decode()]=[mode,oid]
for path in preview['public7_exactMain']:expected[path]=main[path]
tracked=set(git('ls-files','-z').decode().split('\0'))-{''}
assert {path for path in tracked if not path.startswith('docs/')}==set(expected)
protected_name=re.compile(r'(?:^|/)bootstrap[^/]*\.toml$')
index_metadata={}
for record in git('ls-files','--stage','-z').split(b'\0'):
 if record:
  meta,filename=record.split(b'\t',1);mode,oid,stage=meta.decode().split()
  if stage=='0':index_metadata[filename.decode()]=[mode,oid]
for path,(_,oid) in expected.items():
 if protected_name.search(path):
  assert index_metadata[path]==expected[path],(path,'metadata only')
  continue
 data=(a.repo/path).read_bytes();actual=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
 assert actual==oid,(path,'source outside exact ordinary equation')
 if path.endswith('.py') and (path in preview['public7_exactMain'] or base['all_non_doc_files'][path]['candidate']!=base['all_non_doc_files'][path]['root']):ast.parse(data)
docs=json.loads((A/'CURRENT-MAIN-DOCS-RESOLUTION.json').read_text())
for row in docs['files']:
 data=(a.repo/row['path']).read_bytes();assert hashlib.sha256(data).hexdigest()==row['actual_after_sha256']
 assert not any(line.startswith((b'<<<<<<< ',b'=======',b'>>>>>>> ')) for line in data.splitlines())
assert not git('ls-files','--others','--exclude-standard').strip()
planned=set(json.loads((A/'CURRENT-MAIN-COMMIT-FILES.json').read_text()))
actual=set(git('diff','--name-only','HEAD').decode().splitlines())|set(git('diff','--cached','--name-only').decode().splitlines())
assert actual==planned
guard={'status':'EXACT_CURRENT_MAIN_SOURCE_EQUATION_BEFORE_COMMIT','head_before_commit':H,'root_head':base['root_head'],'p5_source_parent':'a8363197b0413a85308f29fd3a2d3c550752affa','p5_docs_parent':'89db91dcca8d1bb004867343bc2dfe3f562a5cf6','main_parent':M,'all_non_doc_expected':expected,'source_count':len(expected),'Root_to_P5_code_equation':base['source_changes_from_Root'],'additional7_exactMain':preview['public7_exactMain'],'P5_product_hunks_manually_changed':False,'owner11_new_overlay_applied':False,'P7_health_reader_manually_changed':False,'Root_account_fixture_sha256':hashlib.sha256((a.repo/'tests/unit/brain/test_admin_accounts.py').read_bytes()).hexdigest(),'whole_static_runtime_native_review_phase_acceptance':False}
(A/'FINAL-SOURCE-GUARD-BEFORE-COMMIT.json').write_text(json.dumps(guard,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':'GREEN_BEFORE_ADD_COMMIT_PUSH','source_count':len(expected),'main_source7_exact':True,'explicit_paths':len(planned)}))
