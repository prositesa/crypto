from pathlib import Path
from datetime import datetime,timezone
import base64,difflib,hashlib,json,subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1'
P=E/'physical-adoption-request-v1';O=P/'contextual-agents-v1';F=E/'proposal/freeze-v1'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(path):return {'path':str(path),'sha256':sha(path.read_bytes())}
def put(name,data):
    path=O/name;assert not path.exists(),name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8');return pin(path)
def git(*args):return subprocess.run(['git',*args],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
before_class=json.loads((P/'PATH_CLASSIFICATION.json').read_text(encoding='utf-8'))
names=sorted(set(before_class['paths22'])|set(before_class['current_dependency5']))
head=git('rev-parse','HEAD');tree=git('rev-parse','HEAD^{tree}')
metadata={}
for line in git('ls-files','--stage','--',*names).splitlines():
    info,name=line.split('\t',1);mode,oid,stage=info.split();assert stage=='0' and not oid.startswith('007735'),name;metadata[name]={'mode':mode,'index_oid':oid}
meta=put('BEFORE_SOURCE_METADATA.json',{'at':datetime.now(timezone.utc).isoformat(),'worktree':str(W),'HEAD':head,'tree':tree,'selected27':metadata,'exact_absent_names':[n for n in names if n not in metadata],'screen':'Selected public metadata before bytes; no protected7/template/generalcapture.'})
original=(F/'base/AGENTS.md').read_bytes();prior_target=(F/'target/AGENTS.md').read_bytes()
assert sha(original)=='9948586414bf88e9eb1be7b86c9f87dad75accd3a27f8a6b8c0445cade3a30ca'
assert sha(prior_target)=='20b7c0496a2728ffcb639361c0d637345c1c69647a6378a6680702c4377a79b8'
assert prior_target.startswith(original)
lesson=prior_target[len(original):]
assert lesson.startswith(b'\n\n### 2026-11-14: bounded schema producer proposal\n')
assert lesson.count(b'### ')==1 and len(lesson)<1200
assert b'cache/static pass never qualifies' in lesson
current=(W/'AGENTS.md').read_bytes();assert lesson not in current
assert b'2026-11-17 Core fixture and retained-absence lessons' in current
target=current+lesson
(O/'AGENTS.before.md').write_bytes(current);(O/'AGENTS.target.md').write_bytes(target);(O/'ORIGINAL_LESSON.txt').write_bytes(lesson)
assert target[:-len(lesson)]==current
inverse=put('BYTE_INVERSE.json',{'before_sha256':sha(current),'target_sha256':sha(target),'original20_base_sha256':sha(original),'original20_target_sha256':sha(prior_target),'prefix_bytes':len(current),'append_bytes':len(lesson),'append_sha256':sha(lesson),'append_b64':base64.b64encode(lesson).decode(),'forward_exact':current+lesson==target,'inverse_exact':target[:-len(lesson)]==current,'original_lesson_identity_exact':lesson==prior_target[len(original):],'preserved_current_prefix_byte_exact':True})
patch=''.join(difflib.unified_diff(current.decode('utf-8').splitlines(keepends=True),target.decode('utf-8').splitlines(keepends=True),fromfile='current/AGENTS.md',tofile='target/AGENTS.md'))
(O/'AGENTS.patch').write_text(patch,encoding='utf-8')
observed={};drifts=[]
for name in names:
    if name not in metadata:
        oldrow=before_class['paths22'].get(name)
        if oldrow is None or oldrow['current'] is not None:drifts.append(name)
        observed[name]={'present':False,'source_bytes_read':False};continue
    raw=(W/name).read_bytes()
    oldrow=before_class['paths22'].get(name)
    expected=(oldrow['current']['sha256'] if oldrow is not None and oldrow['current'] is not None else before_class['current_dependency5'][name]['sha256'])
    changed=sha(raw)!=expected
    if changed:drifts.append(name)
    observed[name]=metadata[name]|{'present':True,'sha256':sha(raw),'expected_AP_sha256':expected,'same_AP':not changed,'dirty':git('status','--porcelain','--untracked-files=no','--',name)}
assert (W/'AGENTS.md').read_bytes()==current
assert git('rev-parse','HEAD')==head
after_metadata={}
for line in git('ls-files','--stage','--',*names).splitlines():
    info,name=line.split('\t',1);mode,oid,stage=info.split();assert stage=='0';after_metadata[name]={'mode':mode,'index_oid':oid}
assert after_metadata==metadata
check=put('CURRENT27_RECHECK.json',{'at':datetime.now(timezone.utc).isoformat(),'HEAD_before_after':head,'metadata_before_source':meta,'all_index_before_after_equal':True,'paths27':observed,'drifts_from_original_AP':drifts,'status':'PASS' if not drifts else 'HOLD_CURRENT_DRIFT_NO_AUTOMATIC_JOIN','code_drift_rule':'Any drift remains explicit HOLD; this packet changes only original AGENTS lesson, no other code/doc target joined.'})
status='CONTEXTUAL_AGENTS_READY_FOR_P5_PHYSICAL_REVIEW' if not drifts else 'HOLD_CURRENT_DRIFT_REQUIRES_OWNER_RECONCILIATION'
updated=put('UPDATED_ADOPTION_REQUEST.json',{'at':datetime.now(timezone.utc).isoformat(),'status':status,'original_AP_final':pin(P/'FINAL_CHECKPOINT.json'),'original_AP_request':pin(P/'ADOPTION_REQUEST.json'),'original_AP_classification':pin(P/'PATH_CLASSIFICATION.json'),'original_unique_targets':22,'original_effective_writes':19,'sole_target_override':{'AGENTS.md':{'before':pin(O/'AGENTS.before.md'),'target':pin(O/'AGENTS.target.md'),'original_lesson':pin(O/'ORIGINAL_LESSON.txt'),'inverse':inverse,'patch':pin(O/'AGENTS.patch'),'semantics':'Only exact original20 bounded-schema-producer lesson appended; all current Nov17/P5 notes byteheld.'}},'other21_targets':'Exactly as originalAP; no Runtime/Bootstrap/test/docs changes','current_recheck':check,'source_reviews_reused':{'old20':'0151d1a73fe3189d96b8ac47578a785670a1b876a96200fe21c9a40cafc18f37','current3':'a88094a80e05f992140414f2671b65b8bd5bc934602ad20039033be3ae015b9c'},'physical_release':'P5/Root pending; no physical Git/source/index/HF/runtime/test/static actions by author.'})
cp=put('CHECKPOINT.json',{'status':status,'request':updated,'candidate':pin(O/'AGENTS.target.md'),'inverse':inverse,'recheck':check,'old_AP_unchanged':True,'no_physical_edits':True})
print(json.dumps({'checkpoint':cp,'updated_request':updated,'target':pin(O/'AGENTS.target.md'),'recheck':check,'drifts':drifts,'lesson_bytes':len(lesson)},indent=2))
