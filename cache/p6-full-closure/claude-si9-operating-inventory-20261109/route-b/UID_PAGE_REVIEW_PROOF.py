import ast
import collections
import hashlib
import json
import subprocess
from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-paper-current-integration'
Q=Path(r'\\?\C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\native-execution-prerequisites-20261107\native-paper-entry-preflight-v1\machine-journal-v1\economic-operation-v1\system-leverage-producer-v1\primary-observed-v1\coherent-union-v1\first-primary-market-union-v1\cost-only-off-v1\owned-cleanup-v1\page-receipt-v1')
HEAD='3deba0214e92b2cba11dc0805018d035a3f847c5';BASE='748c1b2e65d766e2bfc430f0338cf8c9346f3976'
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==HEAD and not git('status','--porcelain')
expected={'FROZEN.json':'9010bae96e9aae99702516a7b682216233ace646c9ba7bf37243a9d14520721b','SOURCE_PROOF_FINAL.json':'02a71fd460ebd255c29b7c31f0642d9d69b3cedb6d6362d44ca62ae00dd12c7c','HOST_PAGE_R3_RESULT.json':'0531f516828d3e114abc85d7e3e2cb33de52bcc41284ba17b546c15d0c8865b0'}
for name,sha in expected.items():assert hashlib.sha256((Q/name).read_bytes()).hexdigest()==sha
frozen=json.loads((Q/'FROZEN.json').read_text(encoding='utf-8'))
actual={}
for item in git('ls-tree','-rz','--full-tree',HEAD).split(b'\0'):
    if not item:continue
    meta,name=item.split(b'\t',1);mode,kind,blob=meta.decode().split();assert kind=='blob'
    actual[name.decode('utf-8')]={'mode':mode,'git_blob':blob}
assert actual==frozen['all_tracked_git_blobs']
proposal=json.loads((Q.parent/'E11_PER_PAGE_RECEIPT_SOURCE_PROPOSAL.json').read_text(encoding='utf-8'))
assert hashlib.sha256((Q.parent/'E11_PER_PAGE_RECEIPT_SOURCE_PROPOSAL.json').read_bytes()).hexdigest()=='e81fe84a248ba0a644bb6ade63d886fb097c14a4febe273fd03ad6106f6f101d'
for path,details in proposal['source_inputs'].items():
    if path.startswith('src/'):
        assert hashlib.sha256((W/path).read_bytes()).hexdigest()==details['sha256']
def functions(t):
    result={}
    def walk(n,prefix=''):
        for x in getattr(n,'body',[]):
            if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                name=prefix+x.name
                if not isinstance(x,ast.ClassDef):result[name]=x
                walk(x,name+'.')
    walk(t);return result
records={};assertions=0
for path,entry in frozen['selected_scope']['source_hashes_by_selected_file'].items():
    raw=(W/path).read_bytes();assert hashlib.sha256(raw).hexdigest()==entry['sha256']
    old=ast.parse(git('show',BASE+':'+path).decode('utf-8'));new=ast.parse(raw.decode('utf-8'))
    count=lambda n:collections.Counter(ast.dump(a,include_attributes=False) for a in ast.walk(n) if isinstance(a,ast.Assert))
    old_count=count(old);new_count=count(new);assert not (old_count-new_count)
    assertions+=sum(old_count.values())
    o,n=functions(old),functions(new)
    changed=[name for name in o if ast.dump(o[name],include_attributes=False)!=ast.dump(n[name],include_attributes=False)]
    for name in o:assert not (count(o[name])-count(n[name])),name
    records[path]={'sha256':entry['sha256'],'old_function_count':len(o),'changed_old_function_nodes':changed,'all_original_assertion_nodes_preserved':True,'all_other_old_function_AST_exact':True}
assert assertions==569
changed_paths=git('diff','--name-only',BASE,HEAD).decode().splitlines()
assert set(changed_paths)=={'docs/HANDOFF.md','docs/spec/mistakes-ledger.md',*records}
result={'format':'uid.page.receipt.independent-source-review.v1','disposition':'CLOSED0_SOURCE_ONLY','head':HEAD,'tree':frozen['tree'],'base':BASE,'input_hashes_verified':expected,'whole_frozen_gitblob_table_exact':len(actual),'files':records,'original_assertions_preserved':assertions,'all_products_tools_clocks_peer61_quality_cutoff30s_unchanged':True,'review':[
    'Read full three-test delta and original exact six monitored function definitions plus _complete_source_series direct caller. Six actual defining class namespace FunctionType/line identities pinned before events; no global events enabled.',
    'Task ordinal, fetch-frame ID, original returned-page ID, exact job/end coordinates bind HTTP receipt/decoded JSON/KlinePage/store/add/HistoryMerge. IDs only retained, no Task/frame/page/body objects retained; ambiguous reused IDs mark UNKNOWN.',
    'Scalar projection checks exact object kinds and original native C descriptor kind/owner/name before __get__, raw exact-string-key dicts before lookup; enum string projected via str primitive. No body/header/error args/repr, prices/volume or invented startTime retained.',
    'Bounded32 rows and each range<=1500, first2/last2 UTC and scalar violations only; overflow/missing stages/unsupported values cannot grade COMPLETE_TO_SNAPSHOT. COMPLETE refers capture completeness, never publication success/authority; STALE remains explicit.',
    'Dynamic _complete RETURN mask opens only add_history854; exact caller _complete_source_series and add-frame identity required. Normal855, exception857 before abort, actual return and context final retirement close only owned mask; original BaseException/cancellation path unchanged.',
    'Original global0/known preexisting local0 preflight, owned callback/mask lists and final tool/timer retirement preserved. Shared unrelated completions fail closed/UNKNOWN rather than treated as page publication.',
    'HOST15 final read, no rerun: actual CAPI/collector mechanics with explicit standalone six DATA producers; no native Code/owner/publication/authority/performance credit. Historical failed/partial preps retained.'
], 'findings':[], 'limitations':['Original native CP3.14.8 PAGE execution UNRUN in reviewed packet; source review does not qualify runtime Code/task/line delivery or startup cause.', 'No observer-free timing/performance or TCP/history-root-cause conclusion; same exact changed failedpositive remains Root-owned.', 'No source/native/merge approval transfer or phase acceptance.'], 'reviewer_actions':'READONLY Git/AST/JSON hashes only; no project/test imports, HOST controls rerun, pytest/PG/native, source/HF edits'}
p=Q/'UID_PAGE_SOURCE_REVIEW.json'
assert not p.exists()
p.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf-8')
assert git('rev-parse','HEAD').decode().strip()==HEAD and not git('status','--porcelain')
print(hashlib.sha256(p.read_bytes()).hexdigest());print(json.dumps(records,indent=2))
