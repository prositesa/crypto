from pathlib import Path
from datetime import datetime, timezone
import ast
import difflib
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1'
O=E/'physical-adoption-request-v1';F=E/'proposal/freeze-v1';J=E/'retained-startup-join-v1/author-v1/freeze-v3'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(path):return {'path':str(path),'sha256':sha(path.read_bytes())}
def read(path):return json.loads(path.read_text(encoding='utf-8'))
def put(name,data):
    p=O/name;assert not p.exists(),name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8');return pin(p)
def git(*args):return subprocess.run(['git',*args],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
old=read(F/'MANIFEST.json');fresh=read(J/'MANIFEST.json')
assert sha((F/'CHECKPOINT.json').read_bytes())=='26514d580bdd1d493754e93a2dd03916a4a9ce17d6baeb0f0e87e3b7567e1834'
assert sha((J/'CHECKPOINT.json').read_bytes())=='badd7599a9902318635b1e5450aed5458b9e64f497a596ff57627318962c6e68'
names=sorted(set(old['snapshots20'])|set(fresh['target3']));assert len(names)==22
deps=fresh['current_dependency5'];selected=sorted(set(names)|set(deps));head=git('rev-parse','HEAD');tree=git('rev-parse','HEAD^{tree}')
index={}
for line in git('ls-files','--stage','--',*selected).splitlines():
    info,name=line.split('\t',1);mode,oid,stage=info.split();assert stage=='0' and not oid.startswith('007735'),name;index[name]={'mode':mode,'index_oid':oid}
metadata=put('BEFORE_SOURCE_METADATA.json',{'at':datetime.now(timezone.utc).isoformat(),'owner_worktree':str(W),'HEAD':head,'tree':tree,'branch':git('branch','--show-current'),'selected27_metadata':index,'untracked_exact_names':[n for n in selected if n not in index],'screen':'Exact selected metadata only; stage0/OID prefix007735 refused before reads. No protected7/template/general capture.'})
held=set(fresh['held3']);rows={};effects=[];drifts=[]
for name in names:
    incoming=Path(fresh['target3'][name]['path']) if name in fresh['target3'] else F/'target'/name
    target=incoming.read_bytes();expected=fresh['target3'][name]['sha256'] if name in fresh['target3'] else old['snapshots20'][name]['target']['sha256'];assert sha(target)==expected
    targetpath=O/'targets'/name;targetpath.parent.mkdir(parents=True,exist_ok=True);targetpath.write_bytes(target)
    before=(J/'base'/name).read_bytes() if name in fresh['target3'] else ((F/'base'/name).read_bytes() if old['snapshots20'][name]['base'] is not None else None)
    current=None
    if name in index:
        current=(W/name).read_bytes();currentpath=O/'current'/name;currentpath.parent.mkdir(parents=True,exist_ok=True);currentpath.write_bytes(current)
    if current is not None and current==target:kind='TARGET_EQUALS_CURRENT'
    elif current is None:kind='NEW_TRACKED_ABSENT'
    elif before is not None and current==before:kind='OLD_BEFORE_EQUALS_CURRENT'
    else:kind='NEEDS_CONTEXT_JOIN'
    row={'classification':kind,'incoming':pin(incoming),'target':pin(targetpath),'current':None if current is None else index[name]|{'sha256':sha(current),'bytes':len(current),'dirty':git('status','--porcelain','--untracked-files=no','--',name)},'frozen_before_sha256':None if before is None else sha(before),'effective_write':name not in held and kind!='TARGET_EQUALS_CURRENT'}
    if row['effective_write']:effects.append(name)
    if kind=='NEEDS_CONTEXT_JOIN':
        drifts.append(name)
        # Observation only: no composition or edited target produced.
        if before is not None:
            diff=''.join(difflib.unified_diff(before.decode('utf-8').splitlines(keepends=True),current.decode('utf-8').splitlines(keepends=True),fromfile='frozen-before/'+name,tofile='current/'+name))
            short=str(len(drifts)).zfill(2)+'.diff';p=O/'observed-drift'/short;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(diff,encoding='utf-8');row['observed_drift_diff']=pin(p)
        row['required_action']='P5 owner contextual application of only immutable incoming delta onto current bytes, preserving new current content. Do not whole-file copy. No joined target authored here.'
    if name in held:
        row['effective_write']=False;row['held_reason']='app/test_app/test_execution_runtime explicitly byteheld; retained-startup change lives in execution_bootstrap'
    rows[name]=row
after={}
for name,row in rows.items():
    if row['current'] is not None:
        after[name]=sha((W/name).read_bytes());assert after[name]==row['current']['sha256']
dep_rows={}
for name,entry in deps.items():
    raw=(W/name).read_bytes();assert sha(raw)==entry['sha256'],(name,'dependency drift')
    p=O/'current-dependencies'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);dep_rows[name]=index[name]|pin(p)
assert git('rev-parse','HEAD')==head,'HEAD changed during read-only capture'
afterindex={}
for line in git('ls-files','--stage','--',*selected).splitlines():
    info,name=line.split('\t',1);mode,oid,stage=info.split();afterindex[name]={'mode':mode,'index_oid':oid};assert stage=='0'
assert afterindex==index
for name in selected:
    if name in rows and rows[name]['current'] is not None:assert sha((W/name).read_bytes())==rows[name]['current']['sha256']
    elif name in dep_rows:assert sha((W/name).read_bytes())==deps[name]['sha256']
current_rows=put('PATH_CLASSIFICATION.json',{'at':datetime.now(timezone.utc).isoformat(),'metadata_before_source':metadata,'paths22':rows,'class_counts':{k:sum(r['classification']==k for r in rows.values()) for k in ('TARGET_EQUALS_CURRENT','OLD_BEFORE_EQUALS_CURRENT','NEW_TRACKED_ABSENT','NEEDS_CONTEXT_JOIN')},'effective_write_paths':effects,'held3':sorted(held),'current_dependency5':dep_rows,'HEAD_before_after':head,'index_before_after_equal':True,'selected_bytes_before_after_equal':True})
proof=read(J/'evidence/proof-v5/SOURCE_PROOF.json')
selectors=put('MEANINGFUL_SELECTORS.json',{'new5_UNRUN':proof['actual_selectors_new'],'old_affected':read(J/'AFFECTED_SELECTORS.json'),'old20_additional_affected':'Actual admin reads/composition/server/wire/architecture test selectors from immutable original proposal FUNCTION_CENSUS/NEW_TEST_SELECTORS; P5 owner must qualify current package/grant/doc inputs before runtime. No new runtime performed.', 'old20_selector_source':pin(E/'proposal/NEW_TEST_SELECTORS.json'),'no_repeat':'Reuse exact old20 IR/static/inverses. Re-run only changed/failed/new/concretely affected scopes after real contextual joins, then required whole gates.'})
packet=put('ADOPTION_REQUEST.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'CONCRETE_SOURCE_ONLY_PHYSICAL_ADOPTION_REVIEW_REQUEST_NOT_AUTHORIZATION','purpose':'P5 reviews and leases actual contextual adoption of currentMeta/startup/schema export after resolving current tracked drifts. No physical write/Git/import/runtime performed.','current_owner':{'worktree':str(W),'HEAD':head,'tree':tree},'source_components':{'old20_CP':pin(F/'CHECKPOINT.json'),'old20_manifest':pin(F/'MANIFEST.json'),'fresh3_CP':pin(J/'CHECKPOINT.json'),'fresh3_manifest':pin(J/'MANIFEST.json'),'old_IR0151':pin(E/'independent-review-v1/SOURCE_REVIEW.json'),'fresh_IRa880':'Root-declared source C0 receipt a880; exact path/pin to be attached on receipt'},'classification':current_rows,'target_count':22,'effective_write_count':len(effects),'effective_write_paths':effects,'held3_excluded':sorted(held),'needs_context_join':drifts,'context_join_rules':['Never whole-copy stale AGENTS/docs/architecture over current owner additions. Use exact original frozen append or dependency islands, preserving current file bytes outside those hunks.','Runtime incoming3 was composed onto currentfab734 and holds R16 helper body bytes. If current differs, P5 must contextualize only original Meta/schema islands; no oldfullfile overwrite.','New imports/schema readers retain original current5dependency source and nativeCore/Root boundary. Core/PAPER does not call or depend on Root export.','Any required new author hunk outside immutable3 needs exact owner lease/review; this packet authors none.'],'selectors':selectors,'gates':'Source C0/focused statics only; physical dependency join, native/default full flow, source-qualified architecture/whole5/6 acceptance/merge/release remain OPEN. No automatic ready/merge.','owners':'P5/Root controls physical release. Active A4/Source5/Candle/current4 owners retained. Cache author hands back; no repair/physical/Git authority.'})
cp=put('CHECKPOINT.json',{'status':'READONLY_ADOPTION_PACKET_FROZEN','request':packet,'classification':current_rows,'selectors':selectors,'metadata_before_source':metadata,'source_targets22':{n:r['target'] for n,r in rows.items()},'no_new_candidate_or_physical_edits':True})
print(json.dumps({'checkpoint':cp,'request':packet,'classification':current_rows,'counts':{k:sum(r['classification']==k for r in rows.values()) for k in ('TARGET_EQUALS_CURRENT','OLD_BEFORE_EQUALS_CURRENT','NEW_TRACKED_ABSENT','NEEDS_CONTEXT_JOIN')},'writes':len(effects),'drifts':drifts},indent=2))
