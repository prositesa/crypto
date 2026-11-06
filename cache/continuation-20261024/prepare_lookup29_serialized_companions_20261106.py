from pathlib import Path
import ast
import copy
import hashlib
import json
import re
import subprocess
import tomllib
import zipfile

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
T=P/'implementation/root/lookup29-integrated-v4';assert not T.exists();T.mkdir()
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()=='60abde459d105332a07ff2518aa62757930e41db'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W,text=True).strip()
groups={
 'Core14':(P/'implementation/e11/retained-lookup-v4/v3','candidate14.zip','35c6e205633eaa0459518f1ddcaafed8e29a6f17f4133ec1a90b66392a560f3d','4ef28372eb6b06f9af22fdf30d8e5807c2cd307d3ea3057d934182214c036720','9286867b365eb8475257b443600b4e765eeb68f927b667a0fbac73c161c4766d'),
 'UID12':(P/'implementation/uid/retained-lookup-v4/v3','candidate-uid12-v3.zip','126ffa816f5268b5aa3ff43d7a9086e9f77d62132adb2308273a86629e7a41bd','8eb164cdce4aed19785e57146bc244e12f7cd81534bc8741b330bae50835e0d5','d3805d7359c9321d0e48834baa9cb811bbd7c3ceb3d26bafd80252a5d954375b'),
 'Root3':(P/'implementation/p6/retained-lookup-v4/v3','FROZEN_SOURCE_3.zip','ab470de883e329e5af76a2bb431fd7f47d2131861dcc01b1965c1702d29aac5f','acf9976f607856763b15a81be7369e54070afcc05be11840b8742979c6514973','425f30feef7330719bac4a3147397f5060c95a97c97aa7252f8b763b6d78bf5c')}
candidates={};originals={};provenance={}
for group,(base,zipname,ready,freeze,review) in groups.items():
 assert sha((base/'SOURCE_READY.json').read_bytes())==ready
 assert sha((base/'FREEZE.json').read_bytes())==freeze
 assert sha((base/'INDEPENDENT_DELTA_REVIEW_ROOT.json').read_bytes())==review
 f=read(base/'FREEZE.json')
 assert sha((base/zipname).read_bytes())==f['zip_sha256']
 with zipfile.ZipFile(base/zipname) as z:
  for name in z.namelist():
   assert name not in candidates and not Path(name).is_absolute() and '..' not in Path(name).parts
   blob=z.read(name)
   if group=='Core14':
    expected=f['pins'][name]['candidate'];old=f['pins'][name]['original']
   elif group=='UID12':
    expected=f['files'][name]
    old=sha((P/'implementation/uid/retained-lookup-v4/originals'/name).read_bytes())
   else:
    expected=f['files'][name]['sha256']
    old=read(P/'implementation/p6/retained-lookup-v4/SOURCE_READY.json')['files'][name]['predecessor_sha256']
   assert sha(blob)==expected
   assert sha((W/name).read_bytes())==old,(name,'actual frozen parent changed')
   candidates[name]=blob;originals[name]=(W/name).read_bytes()
   provenance[name]={'group':group,'original':old,'candidate':expected,'ready':ready,'freeze':freeze,'review':review}
assert len(candidates)==29
scope=P/'implementation/root/lookup-scope-v4'
for name in ['tests/architecture/rules/scope_sb.py','tests/architecture/rules/scope_brain.py']:
 original=(W/name).read_bytes();theirs=(scope/'files'/name).read_bytes();baseline=(scope/'originals'/name).read_bytes()
 if name.endswith('scope_sb.py'):
  assert original==baseline;candidate=theirs
 else:
  assert sha(original)=='615515ecfa730fe69f42b1e8290dfc8f915cf712e2972db2d3e006c56891cfd0'
  merge=T/'scope-threeway';merge.mkdir()
  for n,b in [('ours',original),('base',baseline),('theirs',theirs)]: (merge/n).write_bytes(b)
  done=subprocess.run(['git','merge-file','-p',str(merge/'ours'),str(merge/'base'),str(merge/'theirs')],cwd=R,capture_output=True)
  (merge/'stderr.txt').write_bytes(done.stderr)
  assert done.returncode==0,'Scope threeway conflict preserved, STOP'
  candidate=done.stdout
 def normalized(raw):
  tree=ast.parse(raw.decode('utf-8'))
  if isinstance(tree.body[0],ast.Expr) and isinstance(tree.body[0].value,ast.Constant):tree.body[0].value=ast.Constant('DOC')
  for node in ast.walk(tree):
   if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='Grant':
    assert len(node.args)==5;node.args[3:]=[ast.Constant('PLAN'),ast.Constant('WHY')]
  return ast.dump(tree,include_attributes=False)
 assert normalized(candidate)==normalized(original),name
 candidates[name]=candidate;originals[name]=original
 provenance[name]={'group':'RootserializedScope','original':sha(original),'candidate':sha(candidate),
  'grant_identity_count_order_functions_packages_PINNED_AST_exact':True,'new_raw_grant_rows':0,
  'native_import_row615_retained':True}
name='src/trader_safebox/data/MANIFEST.toml';original=(W/name).read_bytes();text=original.decode('utf-8');before=tomllib.loads(text)
rows={x['path']:x for x in before['file']};updates={}
for path,blob in list(candidates.items()):
 if path in rows:
  row=rows[path];assert row['kind']=='FILE'
  assert row['sha256']==sha((W/path).read_bytes())
  updates[path]={'old':row['sha256'],'new':sha(blob)}
  pattern=r'(\[\[file\]\]\npath = "'+re.escape(path)+r'"\nkind = "FILE"\nsha256 = ")'+row['sha256']+r'(")'
  text,n=re.subn(pattern,lambda m:m.group(1)+sha(blob)+m.group(2),text)
  assert n==1,(path,n)
after=tomllib.loads(text);expected=copy.deepcopy(before)
for row in expected['file']:
 if row['path'] in updates:row['sha256']=updates[row['path']]['new']
assert after==expected and len(updates)==10
candidates[name]=text.encode('utf-8');originals[name]=original
provenance[name]={'group':'RootserializedManifest','original':sha(original),'candidate':sha(candidates[name]),
 'updates':updates,'file_count':len(rows),'kinds_PIN_INVARIANT_deps_other_fields_exact':True}
assert len(candidates)==32
for name,blob in candidates.items():
 for bucket,b in [('files',blob),('originals',originals[name])]:
  dest=T/bucket/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b)
proof={'status':'PREPARED32_SOURCE_ONLY_FOR_SERIALIZED_ADOPTION_AND_COMBINED_STATICS',
 'actual_parent':'60abde459d105332a07ff2518aa62757930e41db','lease33':'4f682ca9627bd1f42040281645f372c2380a0d30c65247e597ebc244d156f4aa',
 'groups':provenance,'counts':{'frozen_metadata':29,'scope_companions':2,'manifest':1,'image_changes':0},
 'conditional_supervisor_image_unchanged':sha((W/'deploy/router/supervisor_image.py').read_bytes()),
 'CLAUDE29_PIN_LEASE3_UNTOUCHED':True,'new_native_cases':'ALL_UNRUN','phase_accepted':False}
(T/'PREPARED_SOURCE.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':proof['status'],'files':len(candidates),'proof_sha256':sha((T/'PREPARED_SOURCE.json').read_bytes())}),flush=True)
