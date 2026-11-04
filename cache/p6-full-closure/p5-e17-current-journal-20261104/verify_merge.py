import hashlib,json,pathlib,subprocess
BASE=pathlib.Path('C:/Users/NSDAA/CRYPTO')
OUT=BASE/'.cache/p6-full-closure/p5-e17-current-journal-20261104'
def git(*args):
    return subprocess.check_output(['git','-C',str(BASE),*args]).decode('utf-8').strip()
p=json.loads((OUT/'FINAL-REVIEW-RECORD-BRIDGE.json').read_text(encoding='utf-8'))
data=json.loads(subprocess.check_output(['C:/Program Files/GitHub CLI/gh.exe','pr','view','84','--repo','prositesa/crypto','--json','state,mergeCommit,headRefOid']))
assert data['state']=='MERGED' and data['headRefOid']==p['final_head']
merge=data['mergeCommit']['oid']
git('fetch','origin','main')
parents=git('show','-s','--format=%P',merge).split()
assert parents==[p['current_main'],p['final_head']],parents
tree=git('rev-parse',merge+'^{tree}')
assert tree==git('rev-parse',p['final_head']+'^{tree}')
assert not git('status','--porcelain')
git('merge','--ff-only','origin/main')
assert git('merge-base','--is-ancestor',merge,'HEAD')==''
proof={'PR':84,'url':'https://github.com/prositesa/crypto/pull/84','state':'VERIFIED_MERGED','merge':merge,'expected_head':p['final_head'],'parents':parents,'merged_tree':tree,'tree_exact':True,'canonical_fast_forward_verified':True,'CORE':p['CORE'],'full_passed_each':46256,'native_passed_each':726,'review_sha256':p['review_sha256'],'phase_closed':False}
(OUT/'PR84-VERIFIED-MERGE.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
path=BASE/'docs/HANDOFF.md'
old=path.read_text(encoding='utf-8')
lines=[]
for line in old.splitlines():
    if line.startswith('- **P5 E17 safe journal tail ') or line.startswith('| P5 E17 safe journal tail |'):
        continue
    if line.startswith('- ROOT current2026-11-04:'):
        line=line.replace('JournalPR84full46256each/native726each/SAMEee0badREADYmergeNEXT','JournalPR84VERIFIED05f94aee/CORE282/full46256each/native726each')
    if line.startswith('- **Phase5 CURRENT FULL CLOSURE'):
        line=line.replace('journal84full46256each/READYee0bad','journal84VERIFIED05f94aee/full46256each/native726each/CORE282')
    if line.startswith('| Phase 5 full closure |'):
        line=line.replace('journal726PASSeach/fullRUNNING','journal84verified05f94aee/full46256each/native726each/CORE282; authorityfullRED3findings')
    lines.append(line)
path.write_text('\n'.join(lines)+'\n',encoding='utf-8')
git('add','docs/HANDOFF.md')
git('commit','-m','docs: verify journal PR84 merge and advance open phase work')
print(json.dumps(proof))
