from pathlib import Path
import hashlib
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/phase56-pr-closure-20261107';Q.mkdir(exist_ok=True)
def run(*args,ok=True):
 p=subprocess.run(args,cwd=R,capture_output=True,timeout=60)
 if ok and p.returncode:raise RuntimeError((args,p.returncode,p.stderr.decode('utf-8','replace')[:300]))
 return p
def out(*args):return run(*args).stdout.decode('utf-8').strip()
original=R/'.cache/continuation-20261024/audit_open_pr_stacks_20261107.py'
old=Q/'audit-v1-original.py'
if old.exists():assert old.read_bytes()==original.read_bytes()
else:old.write_bytes(original.read_bytes())
interrupted=Q/'AUDIT_V1_INTERRUPTED.json'
if not interrupted.exists():interrupted.write_text(json.dumps({'status':'INTERRUPTED_OWN_READ_ONLY_AUDIT_NO_RESULT','cause':'Per-file/per-pair Git subprocess orchestration was inefficient; own exact Python process197392 stopped. No PR mutation/test/gate result. Source preserved and changed to batched ls-tree/rev-list.','source_sha256':hashlib.sha256(old.read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
rows=json.loads(out('C:/Program Files/GitHub CLI/gh.exe','pr','list','--repo','prositesa/crypto','--state','open','--limit','100','--json','number,title,headRefName,headRefOid,baseRefName,isDraft,autoMergeRequest'))
main=out('git','rev-parse','origin/main')
def tree(h):
 result={}
 for record in run('git','ls-tree','-r','-z',h).stdout.split(b'\0'):
  if not record:continue
  meta,name=record.split(b'\t',1)
  result[name.decode('utf-8')]=meta.decode('ascii')
 return result
mt=tree(main)
main_anc=set(out('git','rev-list',main).splitlines())
ancestors={}
for r in rows:
 h=r['headRefOid']
 if run('git','cat-file','-e',h+'^{commit}',ok=False).returncode:run('git','fetch','--no-tags','origin',h)
 base=out('git','merge-base',main,h)
 paths=out('git','diff','--name-only',base,h).splitlines()
 content=[p for p in paths if p!='docs/HANDOFF.md']
 ht=tree(h)
 equal=[{'path':p,'main_equal':ht.get(p)==mt.get(p)} for p in content]
 ancestors[h]=set(out('git','rev-list',h).splitlines())
 r.update(merge_base=base,changed_paths=paths,coordination_only=not content,
          head_ancestor_main=h in main_anc,all_noncoord_changed_objects_equal_main=all(v['main_equal'] for v in equal),
          exact_objects=equal,contained_in_open_heads=[])
for a in rows:
 a['contained_in_open_heads']=[b['number'] for b in rows if a is not b and a['headRefOid'] in ancestors[b['headRefOid']]]
result={'status':'ACTUAL_GITHUB_READ_ONLY_PR_STACK_AUDIT_NOT_MERGE_ACK','main':main,'open_count':len(rows),'draft_count':sum(r['isDraft'] for r in rows),'rows':rows,'limits':'Exact Git ancestry and changed-object mode/type/blob equality only. No PR closed/merged/deleted. Containment in an unmerged parent is not main/gate/phase acceptance.'}
f=Q/'OPEN_PR_STACK_AUDIT_V2.json';assert not f.exists();f.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'main':main,'open':len(rows),'draft':result['draft_count'],'coordination_only':[{k:r[k] for k in ('number','title','headRefOid','changed_paths','contained_in_open_heads')} for r in rows if r['coordination_only']],'already_ancestor_main':[r['number'] for r in rows if r['head_ancestor_main']],'exact_source_in_main':[r['number'] for r in rows if not r['coordination_only'] and r['all_noncoord_changed_objects_equal_main']],'selected_stack':{str(r['number']):r['contained_in_open_heads'] for r in rows if r['number'] in (134,140,142,131,130,128,127,106,95,129,87,91)}},indent=2))
