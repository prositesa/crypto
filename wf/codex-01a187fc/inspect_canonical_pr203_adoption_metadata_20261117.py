from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=R,env=env)
head=git('rev-parse','HEAD').decode().strip();branch=git('symbolic-ref','--quiet','HEAD').decode().strip();gdir=Path(git('rev-parse','--absolute-git-dir').decode().strip())
tree={};index={}
for v in git('ls-tree','-r','-z','HEAD').split(b'\0'):
    if not v:continue
    f,n=v.split(b'\t',1);mode,kind,oid=f.decode('ascii').split();assert kind=='blob';tree[n.decode('utf-8')]={'mode':mode,'oid':oid}
for v in git('ls-files','-s','-z').split(b'\0'):
    if not v:continue
    f,n=v.split(b'\t',1);mode,oid,stage=f.decode('ascii').split();assert stage=='0';name=n.decode('utf-8');assert name not in index;index[name]={'mode':mode,'oid':oid}
aliases=[n for n,row in index.items() if row['oid']=='007735c8c2f6a76bc7e5788597dbf8b32228b47f']
root=R.resolve(strict=True);gitdir=gdir.resolve(strict=True);parent=(R/'deploy/router').resolve(strict=True)
assert gitdir==root/'.git' and gitdir.is_relative_to(root) and parent==root/'deploy/router'
delta={n:{'HEAD':tree.get(n),'INDEX':index.get(n)} for n in sorted(set(tree)|set(index)) if tree.get(n)!=index.get(n)}
result={'at':datetime.now(timezone.utc).isoformat(),'root':str(root),'gitdir':str(gitdir),'source_parent':str(parent),'head':head,'branch':branch,'origin_main':git('rev-parse','refs/remotes/origin/main').decode().strip(),'metadata_count':len(tree),'index_count':len(index),'index_HEAD_delta':delta,'protected_aliases_NAME_OID_ONLY':aliases,'actual_private_name_tracked':('deploy/router/bootstrap.toml' in tree),'scope':'Git metadata +parent directory resolution ONLY; no protected/publicexample/privatefile stat/hash/body/open/move; no genericstatus/pull/sync; no mutation'}
p=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/PR203_CANONICAL_ADOPTION_METADATA_20261117.json';assert not p.exists();p.write_bytes(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'));print(json.dumps(result),flush=True);print('RECEIPT',hashlib.sha256(p.read_bytes()).hexdigest(),flush=True)
