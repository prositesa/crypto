"""Immutable metadata/public4 inspection; isolated merge objects; no protected reads."""
import hashlib,json,os,re,subprocess
from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO');A=Path(__file__).resolve().parent;H='a7300bcf79398162ae9bd8bac1044736d1ebcb3c';M='f577ed11676b3ce868de061262b755958f4b6b98';Q='fcac7539efa78daa45496acdb9ef33e2c3c95783'
(A/'objects').mkdir(exist_ok=True)
E=dict(os.environ,GIT_OBJECT_DIRECTORY=str(A/'objects'),GIT_ALTERNATE_OBJECT_DIRECTORIES=str(R/'.git/objects'),GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git',*args],cwd=R,env=E,capture_output=True)
def checked(*args):
 p=git(*args);assert p.returncode==0,(args,p.returncode,p.stderr);return p.stdout
def entries(t):
 out={}
 for rec in checked('ls-tree','-rz',t).split(b'\0'):
  if rec:
   meta,path=rec.split(b'\t');mode,kind,oid=meta.decode().split();out[path.decode()]=[mode,oid]
 return out
public=['deploy/router/start-public-market.sh','scripts/public_liquidation_recorder.py','tests/unit/scaffold/test_public_liquidation_recorder.py','tests/unit/scaffold/test_public_market_startup.py']
assert checked('diff','--name-only','ccf08ed81bc201191ff03377b89ea63e86254cf2',M,'--','.',':(exclude)docs/**').decode().splitlines()==public
assert not checked('diff','--name-only','7b40de9f693113af816edb6799116dfd15b6250f',M,'--','.',':(exclude)docs/**').strip()
root,main,qualified=(entries(t) for t in (H,M,Q))
assert all(main[p]==qualified[p] for p in public)
r=git('merge-tree','--write-tree','--messages',H,M);assert r.returncode in (0,1),(r.returncode,r.stderr)
(A/'merge-tree.stdout.txt').write_bytes(r.stdout);(A/'merge-tree.stderr.txt').write_bytes(r.stderr)
tree=r.stdout.decode().splitlines()[0];merged=entries(tree);conflicts={}
for line in r.stdout.decode().splitlines():
 match=re.match(r'^(\d+) ([0-9a-f]{40}) ([123])\t(.+)$',line)
 if match:
  mode,oid,stage,path=match.groups();conflicts.setdefault(path,{})[stage]={'mode':mode,'oid':oid}
assert all(p.startswith('docs/') for p in conflicts),conflicts
expected={p:v for p,v in root.items() if not p.startswith('docs/')}
expected.update({p:main[p] for p in public})
assert {p:v for p,v in merged.items() if not p.startswith('docs/')}==expected
for p,stages in conflicts.items():
 for label,t in [('ours',H),('main',M),('raw',tree)]:
  out=A/label/p;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(checked('show',f'{t}:{p}'))
 for stage,meta in stages.items():
  out=A/('stage'+stage)/p;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(checked('cat-file','blob',meta['oid']))
for p in public:
 for label,t in [('ours',H),('main',M)]:
  out=A/label/p;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(checked('show',f'{t}:{p}'))
evidence=R/'.cache/integration/okx-margin-reload-20261125'
for name in ['qualifications-final.json','review-fcac753.json','review-a2e02e3.json','metadata-activation-review.json','metadata-workflow-delivery.json']:
 out=A/'inherited-evidence'/name;out.parent.mkdir(exist_ok=True);out.write_bytes((evidence/name).read_bytes())
qual=json.loads((evidence/'qualifications-final.json').read_text());assert len(qual['legs'])==4 and all(v['status']=='GREEN' and v['head']==Q and v['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and v['worktree_removed'] for v in qual['legs'].values())
review=json.loads((evidence/'review-fcac753.json').read_text());assert review['status']=='CLOSED0_SOURCE_REVIEW_ONLY' and not review['findings'] and review['head']==Q
record={'root_head':H,'main_head':M,'main_PR219_merge':'7b40de9f693113af816edb6799116dfd15b6250f','main_later_delta':'HF ONLY; allsourceexact7b40','qualified_PR219_source':Q,'public4':public,'public4_source_test_blobs_exact_qualified_head':True,'preview_tree':tree,'merge_tree_exit':r.returncode,'conflicts':conflicts,'all_expected_non_doc':expected,'outside_public4':len(expected)-len(public),'all_outside_public4_exactRoot':True,'protected_bootstrap_names_metadata_only':[p for p in expected if re.search(r'(?:^|/)bootstrap[^/]*\.toml$',p)],'tracked_root_source_contents_opened':'ONLY public4 anddocs; allotheridentitybyGitmetadata','actual_WT_source_write':False,'whole_current_qualification_reuse':False}
(A/'PREVIEW.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
pr=subprocess.run(['gh','pr','view','219','--repo','prositesa/crypto','--json','number,title,state,headRefName,headRefOid,mergeCommit,mergedAt,body,url'],capture_output=True,check=True);(A/'PR219.json').write_bytes(pr.stdout)
print(json.dumps({'preview_tree':tree,'conflicts':list(conflicts),'source4exactqualified':True,'outside_root':record['outside_public4'],'main':M}))
