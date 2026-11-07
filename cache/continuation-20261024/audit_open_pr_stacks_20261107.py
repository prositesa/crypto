from pathlib import Path
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/phase56-pr-closure-20261107'
Q.mkdir(exist_ok=True)
def run(*args,ok=True):
 p=subprocess.run(args,cwd=R,capture_output=True)
 if ok and p.returncode: raise RuntimeError((args,p.returncode,p.stderr.decode('utf-8','replace')[:400]))
 return p
def out(*args):return run(*args).stdout.decode('utf-8').strip()
gh='C:/Program Files/GitHub CLI/gh.exe'
rows=json.loads(out(gh,'pr','list','--repo','prositesa/crypto','--state','open','--limit','100','--json','number,title,headRefName,headRefOid,baseRefName,isDraft,autoMergeRequest'))
main=out('git','rev-parse','origin/main')
for r in rows:
 h=r['headRefOid']
 if run('git','cat-file','-e',h+'^{commit}',ok=False).returncode:
  run('git','fetch','--no-tags','origin',h)
 base=out('git','merge-base',main,h)
 paths=out('git','diff','--name-only',base,h).splitlines()
 content=[x for x in paths if x!='docs/HANDOFF.md']
 exact=[]
 for p in content:
  a=run('git','rev-parse','--verify',h+':'+p,ok=False)
  b=run('git','rev-parse','--verify',main+':'+p,ok=False)
  exact.append({'path':p,'main_equal':a.returncode==b.returncode and a.stdout==b.stdout})
 r.update(merge_base=base,changed_paths=paths,coordination_only=not content,
          head_ancestor_main=run('git','merge-base','--is-ancestor',h,main,ok=False).returncode==0,
          all_noncoord_changed_objects_equal_main=all(x['main_equal'] for x in exact),
          exact_objects=exact,contained_in_open_heads=[])
for a in rows:
 for b in rows:
  if a is not b and run('git','merge-base','--is-ancestor',a['headRefOid'],b['headRefOid'],ok=False).returncode==0:
   a['contained_in_open_heads'].append(b['number'])
result={'status':'ACTUAL_GITHUB_READ_ONLY_PR_STACK_AUDIT_NOT_MERGE_ACK','main':main,
 'open_count':len(rows),'draft_count':sum(r['isDraft'] for r in rows),'rows':rows,
 'limits':'Git ancestry and exact changed-object equality only. Different objects are not proof work is absent; equality/contained parent is not gate/main/phase acceptance. No PR closed/merged/deleted by this audit.'}
f=Q/'OPEN_PR_STACK_AUDIT.json'
assert not f.exists();f.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'main':main,'open':len(rows),'draft':result['draft_count'],
 'coordination_only':[{k:r[k] for k in ('number','title','headRefOid','changed_paths','contained_in_open_heads')} for r in rows if r['coordination_only']],
 'already_ancestor_main':[r['number'] for r in rows if r['head_ancestor_main']],
 'exact_source_in_main':[r['number'] for r in rows if not r['coordination_only'] and r['all_noncoord_changed_objects_equal_main']],
 'selected_stack':{str(r['number']):r['contained_in_open_heads'] for r in rows if r['number'] in (134,140,142,131,130,128,127,106,95,129,87,91)}},indent=2))
