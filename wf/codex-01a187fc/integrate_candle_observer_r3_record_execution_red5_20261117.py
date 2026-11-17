from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os, subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
sha=lambda b:hashlib.sha256(b).hexdigest()
xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=W,env=env)
def save(p,obj):
    with p.open('xb') as f:f.write(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
    return sha(p.read_bytes())

assert git('rev-parse','HEAD').decode().strip()=='826c422e85c11863d992979c9dd71aab3766feb9'
meta=git('ls-files','-s','-z');names=[];aliases=[]
for row in meta.split(b'\0'):
    if not row:continue
    fields,n=row.split(b'\t',1);n=n.decode('utf-8');assert fields.split()[2]==b'0'
    if fields.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f':aliases.append(n)
    if n.endswith('.py') or n.endswith('/py.typed') or n in ('pyproject.toml','requirements.lock','requirements-dev.lock'):names.append(n)
assert aliases==['deploy/router/bootstrap.toml'] and len(names)==2112
basepath=TA/'funding-real-hub-fixture1-integration-20261117-v1/STATIC_PHYSICAL2112_AFTER.json'
raw=basepath.read_bytes();assert sha(raw)=='761406fd9bf1a9957a8d2369e48cf6dfe3d48870119b3d3972fdf38423f1fbd4'
base=json.loads(raw)['physical2112'];assert set(names)==set(base)
before={}
for n in names:
    assert n!='deploy/router/bootstrap.toml'
    b=(W/n).read_bytes();before[n]={'sha256':sha(b),'bytes':len(b)}
assert before==base

job=json.loads((R/'.cache/p5-candle-raise-branch-observer-r3-type/JOB.json').read_bytes())
n='tests/unit/ctl/test_stage_a_wiring.py';row=job['shadows'][n]
longpath=Path(row['original_delivery_path']);D=longpath.parents[4]
assert D.name=='setup-before-tool-final-v1'
raw=xp(D/'SOURCE_FREEZE.json').read_bytes();assert sha(raw)=='3ed00c2cc254c7a4823e3f813a8fc806873429e621b5a4c280985dab32af07e0'
source=xp(longpath).read_bytes();assert sha(source)=='24f5528f42e64967fa2f2acfefd8ecc728342b743bc71a754c75367934ddc89d'
assert row['before_sha256']==before[n]['sha256']=='fd2c2f9e9d2e72e7224a8021f2f274b46160b50d3d56ce5bc17ea7e77497f8d9'
checks=[
    (R/'.cache/p5-candle-raise-branch-observer-r3-type/RESULT.json','b6abbf59803eca3e44edf77b1638c85152c6fd7a01b71d1746c4e13e7c1b54e2'),
    (D/'independent-observer-r3-review-v1/INDEPENDENT_OBSERVER_R3_REVIEW.json','ab3b993b150f8f42ab9f127855d8a100a432858028b123582cad266d6630ddaa'),
    (R/'.cache/p5-default-execution-a4-r5-failed3-type/RESULT.json','019ff1bdd182aa053eb17d267e099d18d2d9f8bcf45cf339ca6eb5564f0e9e59'),
]
for p,h in checks:assert sha(xp(p).read_bytes())==h
types=json.loads(checks[0][0].read_bytes());assert types['process_exit']==0 and types['all_static2112_long_short_tools_metadata_identity']
types5=json.loads(checks[2][0].read_bytes());assert types5['process_exit']==1 and types5['all_public_archive2114_long4_tools_identity']
stdout=(R/'.cache/p5-default-execution-a4-r5-failed3-type/MYPY.stdout.txt').read_bytes()
assert sha(stdout)=='6ef990f02578eb4813e9a8b0982020e640bc0a4338b80007b091efbae9cc0f9a' and b'Found 5 errors in 3 files' in stdout

out=TA/'candle-observer-r3-test1-integration-20261117-v1';out.mkdir(exist_ok=False)
at=datetime.now(timezone.utc).isoformat()
checkpoint=save(out/'CHECKPOINT.json',{'at':at,'source_before':'826c422e85c11863d992979c9dd71aab3766feb9','path':n,'before_sha256':row['before_sha256'],'after_sha256':sha(source),'observer_type1':checks[0][1],'observer_independent':checks[1][1],'execution_type_RED5':checks[2][1],'execution_errors':'2 redundant-expr live metadata checks; Service local no-redef; 2 stale test None narrowings. Preserve actual hostile DATA refusal/reads/assertions; sameowner R6 narrow repair only.','native9':'All3 physical targets each3PASS/CLEAN, source858/2487, cleanupremoved/OOMdelta0. Strict3-way nativepytest/process lifetime overlap UNPROVEN (audit1dbf24c1); no three-heavy capacity claim/no blind repeat.','runtime':'UNRUN; next ONE original healthy governed Linux diagnostic only, conditional subsequent-code trace/no Source guard fix','phase5':'OPEN','publication':'canonical main/origin hold unchanged, W branch source+docs only'})
assert (W/n).read_bytes()==xp(Path(row['short_shadow_path'])).read_bytes() or sha((W/n).read_bytes())==row['before_sha256']
(W/n).write_bytes(source)
after={}
for name in names:
    b=(W/name).read_bytes();after[name]={'sha256':sha(b),'bytes':len(b)}
assert {k:v for k,v in after.items() if k!=n}=={k:v for k,v in before.items() if k!=n}
assert after[n]=={'sha256':sha(source),'bytes':len(source)}
static_sha=save(out/'STATIC_PHYSICAL2112_AFTER.json',{'physical2112':after,'changed_only':[n],'physical_integration_source_only_not_a_whole_type_or_runtime_gate':True,'prior_map':'761406fd9bf1a9957a8d2369e48cf6dfe3d48870119b3d3972fdf38423f1fbd4','actual_type1':checks[0][1]})

p=W/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
ix=[i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s];assert len(ix)==1
s=lines[ix[0]]
start=s.index('CURRENT FINITE REPAIRS');end=s.index('DEFAULT EXECUTION A4:',start)
s=s[:start]+f'CURRENT FINITE REPAIRS receipt{checkpoint}: observer R3physical24f5528f/freezed3ed00, independentab3b993b and failedONE strictMypyPASSb6abbf59/all2112+tools+Git held. PriorR2RED4f0be and literal-getattr RuffB009 preserved; finite native-int event lookup setup precedes tool acquisition, all47 oldtests and sameawait/oracles held. PhysicaltestONLY; productionSourcef2ff unchanged. ONE original healthy governed Linux diagnostic NEXT, not54/68 replay; first raise hasno branch and only later sameCode can expose branch. Exact18-arm cause stillUNKNOWN. '+s[end:]
start=s.index('DEFAULT EXECUTION A4:');end=s.index('Fullpath Bootstrap3',start)
s=s[:start]+'DEFAULT EXECUTION A4: prior102521cd retained. R4ee164 helper-census reviewOPEN1 fixed byR5fab6544c (Service56ce1024/executione2d033f0/newtesta97cd5c1/heldold4a81), independent residual6cee9fd8 CLOSED0 plus R4testbde6c2e6 CLOSED0; actualcold originalService.start alias+Code controls added,42cases. ActualR5 failed3 strictMypy RED5 019ff1bd/all2114+long4+toolsheld: execution2 redundant-expr liveguards, Service1localno-redef, newtest2staleNone. SameownerR6 narrow repair next, retain realmutablemetadata checks/real.hub behavior/allassertions; no runtime/physical A4 acceptance. Default restart prerequisite actual originalExecEngine.resume notyetwired, readonly proposalfromsameowner/B3author coordination, no rawengine extraction/fake recovery. '+s[end:]
s=s.replace('Original845 three-small-job driver launched preparation after independent repair review; actual native test execution/overlap NOT YET CONFIRMED.','Original845 three-small batch actually completed: each3PASS0other/CLEAN from858/2487, fullpublicRAW stable/removedtrue/noownedprocess/OOMdelta0. Strict three-way nativepytest/body/ownedprocess overlap UNPROVEN audit1dbf24c1; host wrapper intervals overlap only, no three-heavy capacity claim. Queue released toP5; no blindtinyprobe repeat.')
s=s.replace('current carrier3643db71/HF only','current carrier2015603f/HF only')
s=s.replace('NEXT fix current two bounded source/type blockers, qualify ONE healthy Source diagnostic, implement actual Bootstrap path','NEXT launch ONE original healthy Source diagnostic on physicalR3, preserveactualRED5 and fixexactfailed3, implement actual Bootstrap path')
lines[ix[0]]=s
replacements={
    '| Phase 5 full closure |':'| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. Fullstartup/PAPER/durable/restart/recovery FIRST. Source4241/Candle14P54F retained; observerR3 physical24f552 typePASSb6abb/IRab3 thenONEhealthyLinuxprobe. A4R5IR6cee CLOSED0/typeRED5 019ff, prior102 preserved; R6repair. Native9PASS/cleanup proof but3-waybodyoverlapUNPROVEN. Finalscope/gates/review/merges/releaseOPEN. |',
    '| P5 original candle observation producer |':'| P5 original candle observation producer | RootCodex01a1d35d / postcommit_controls / win-naji; PR181 | Diagnostic test1 physical24f552 R3freeze3ed00/IRab3/typePASSb6abb; newstatic2112map'+static_sha[:12]+'. PriorR2RED4f0be/RuffB009/actual68=14P54F/currentstartup4241 retained. ONEhealthy originalLinuxprobe NEXT; firstRAISEbranchNone/later sameCodeconditional, productionSourceunchanged/no54replay/guardwaiver. |',
    '| P5 default native primary and MARKET execution |':'| P5 default native primary and MARKET execution | RootCodex01a1d35d / maintenance_recovery / win-naji; PR181 | R5fab6544c/Service56ce1024/executione2d/newtesta97c/heldold4a81;42cases, actualcold-originalstart donorcontrols. ResidualIR6cee CLOSED0/R4testIRbde6 held. Actualfailed3strictRED5 019ff archive2114+long4+toolsheld (exec2/Service1/test2), prior102preserved. R6narrowfix next; genuine defaultengine.resume gap readonlyproposal/no addedcapabilityyet. |',
    '| P56 standalone router target selector |':'| P56 standalone router target selector | Rootreview/verifiedmerge; Claude854 source/P6qualification / win-naji; PR206 | Currentcarrier2015603f HF-only/source858/bbe3/IR7137. Actual3targets3PASS each/CLEAN/RAW2487/cleanupremoved/OOM0; audit1dbf24c1 strict3wayprocess/pytestbodyoverlapUNPROVEN/no3heavycapacityclaim/no blindrepeat. CurrentPG/allaffected7x86+nativeA/B/dependency203/IR/verifiedmergepending; onefinaltrainregime/no intermediatewholegate. |',
}
for prefix,replacement in replacements.items():
    found=[i for i,s in enumerate(lines) if s.startswith(prefix)];assert len(found)==1,prefix;lines[found[0]]=replacement
h=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
summary='- استُخدمت الحاويات الثلاث ونجحت٩ اختبارات مع تنظيف كامل ودون نفاد ذاكرة؛ تداخل أجسام الاختبارات الثلاثة لم يثبت، فلا ندّعي قدرة ثلاث مهام ثقيلة. محدِّدها٢٠٦ ينتظر فحوصه ودمج متطلبه٢٠٣. مراقب عطل المصدر اجتاز الأنواع ووُضع لاختبار واحد؛ ملاحظات أنواع تنفيذ PAPER انخفضت من١٠٢ إلى٥ محفوظة ويُصلحها صاحبه. الطريق الكامل٥ جارٍ والمرحلة مفتوحة.'
for i in range(h+1,min(h+8,len(lines))):
    if lines[i].startswith('- الحاويات الثلاث متصلة'):lines[i]=summary;break
else:lines.insert(h+2,summary)
assert p.read_bytes()==old;p.write_bytes(('\n'.join(lines).rstrip()+'\n').encode('utf-8'))
p=W/'docs/evidence/phase-5/report.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines();ix=[i for i,s in enumerate(lines) if s.startswith('Current checkpoint')];assert len(ix)==1
lines[ix[0]]=f'Current checkpoint ({at}): Phase5 OPEN. Source production unchangeda762/Source4241 startupRED and Candle14P54F preserved. Diagnostic R3test1 physically24f552/typePASSb6abb/IRab3, static2112map{static_sha}; ONEhealthy originalLinuxprobe next/no54or68replay/guardweakening. A4R5fab6544c/sourceIR6ceeCLOSED0 actualfailed3typesRED5 019ff archive2114+long4+toolsheld, prior102preserved; exactR6narrowrepair thenworkingdefaultpath/resumeproducer. Actualnative9PASS/cleanup/OOM0 on3containers/source858, strict3waybodyoverlapUNPROVEN/no3heavyclaim. PR203fullHOSTGREEN/privatePGactive/mainhold;206currentPG/affectedA+B/IR/dependency+verifiedmergepending. 7-20PAUSED; BootstrapB3actualsource+2fullpathWIP, runtimeUNRUN. All17exits/HYG82+5/defaultC/finalgates/review/merges/releaseOPEN. Receipt{checkpoint}.'
assert p.read_bytes()==old;p.write_bytes(('\n'.join(lines).rstrip()+'\n').encode('utf-8'))
p=W/'docs/spec/mistakes-ledger.md';old=p.read_bytes();text=old.decode('utf-8').rstrip()
lesson='2026-11-17 original-history observer: Python3.14 runtime events BRANCH_LEFT/RIGHT are absent from the unchanged configured3.13 typing surface; direct access caused actualRED4 f0be0feb. A finite native-event name lookup with object locals and exact retained int checks fixes the type boundary without changing projectconfig/API/fallback, and setup precedes tool acquisition to avoid reservation leaks. R3typePASSb6abb/sourceIRab3; all47 prior test functions and original await/oracles held. The first exception has no prior branch; later same-Code events are conditional diagnostic evidence, never first-event proof or source-guard acceptance. Preserve direct-literal RuffB009 and all earlier failures.'
assert lesson not in text;assert p.read_bytes()==old;p.write_bytes((text+'\n\n'+lesson+'\n').encode('utf-8'))
owned=[n,'docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md']
subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*owned],cwd=W,env=env,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','test: retain a bounded trace of original history refusal','--',*owned],cwd=W,env=env,check=True)
head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
receipt={'source_head':head,'source_tree':tree,'path':n,'before_sha256':row['before_sha256'],'after_sha256':sha(source),'source_freeze':'3ed00c2cc254c7a4823e3f813a8fc806873429e621b5a4c280985dab32af07e0','actual_type1':checks[0][1],'independent_review':checks[1][1],'physical_integration_source_only':True,'static2112_map_sha256':static_sha,'checkpoint_sha256':checkpoint,'canonical_publication_hold':True}
receipt_sha=save(out/'SOURCE_INTEGRATION.json',receipt)
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'integrate_observer_test1_R3_typePASS_record_A4typeRED5_native9strictlimits','source':head,'receipt':receipt_sha,'phase5':'OPEN'})+'\n')
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD:refs/heads/claude/p5-primary-receiver'],cwd=W,env=env,check=True)
assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
print(json.dumps({'source_head':head,'source_tree':tree,'receipt_path':str(out/'SOURCE_INTEGRATION.json'),'receipt_sha256':receipt_sha,'static2112_map':static_sha,'remote_verified':True}),flush=True)
