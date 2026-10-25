"""Freeze one explicitly claimed task worktree into the canonical cache; never restore cache there."""
from pathlib import Path
import hashlib,json,re,subprocess,sys,zipfile
root=Path('C:/Users/NSDAA/CRYPTO').resolve();base=root/'.cache/continuation-20261024';claim_path=base/'p6-sf1-read-source-claim/claim.json';release=json.loads((claim_path.parent/'source-release.json').read_text(encoding='utf-8'));claim=json.loads(claim_path.read_text(encoding='utf-8'));sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();assert sha(claim_path)==release['claim_sha256']=='a96c8639d9f3d0f8ad5c306b656ec7461a6fa5bafd59917805f10b4d9fe55c65'
tree=Path(sys.argv[1]).resolve();expected,label=sys.argv[2:4];assert tree==Path(claim['worktree']).resolve() and re.fullmatch('[0-9a-f]{40}',expected) and re.fullmatch(r'[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*',label)
def git(t,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=t,text=True,encoding='utf-8').strip()
assert git(tree,'branch','--show-current')==claim['branch'] and git(tree,'rev-parse','HEAD')==expected and not git(tree,'status','--porcelain');assert Path(git(tree,'rev-parse','--path-format=absolute','--git-common-dir')).resolve()==Path(git(root,'rev-parse','--path-format=absolute','--git-common-dir')).resolve();subprocess.run(['git','merge-base','--is-ancestor',claim['source_base'],expected],cwd=tree,check=True)
extension_path=base/'pr10-merged-e0-18-and-sf1-write-claim/claim.json'
extension_release=json.loads((extension_path.parent/'source-release.json').read_text(encoding='utf-8'))
assert sha(extension_path)==extension_release['claim_sha256']=='08a9ed2813de120a365005fdef8843a18bcc3a611910204c7283c172e8ab863a'
adoption_path=base/'p6-sf1-coherent-source-adoption/receipt.json'
adoption=json.loads(adoption_path.read_text(encoding='utf-8'))
assert expected==adoption['source_head']=='c9a6bace3a24b5243291c603a1d7c334580398a4'
assert sha(tree/'src/trader_safebox/data/MANIFEST.toml')==adoption['manifest_sha256']=='915822732fd9b237544a156dc530eb356e940fe6443d36c19a3d386dda0423ea'
assert all(sha(tree/name)==digest for name,digest in adoption['owned_new2'].items())
out=base/'linux-archives'/label;out.mkdir(exist_ok=False);archive=out/'source.zip';subprocess.run(['git','archive','--format=zip','--output='+str(archive),expected],cwd=tree,check=True);source=out/'source';source.mkdir();pins={}
with zipfile.ZipFile(archive) as z:
 for item in z.infolist():
  name=item.filename;assert not name.startswith('/') and '..' not in Path(name).parts;p=source/name
  if item.is_dir():p.mkdir(parents=True,exist_ok=True)
  else:p.parent.mkdir(parents=True,exist_ok=True);data=z.read(item);p.write_bytes(data);pins[name]=hashlib.sha256(data).hexdigest()
record={'scope_extension_sha256':sha(extension_path),'coherent_adoption_sha256':sha(adoption_path),'source_ready_sha256':adoption['ready_sha256'],'head':expected,'files':pins,'archive_sha256':sha(archive),'source_claim_sha256':sha(claim_path),'source_release_sync_state':release['sync_state'],'actual_tree_at_freeze':str(tree),'cache_owner':str(root)};(out/'manifest.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({'head':expected,'files':len(pins),'out':str(out),'archive_sha256':record['archive_sha256']}),flush=True)