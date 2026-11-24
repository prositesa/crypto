"""Record terminal 905a result and the next bounded measurement lease."""
from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json

root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon=Path('C:/Users/NSDAA/CRYPTO')
coord=root/'.cache/market-data-recorder-20261124'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
guard=module('g',root/'.cache/p5-closure-20261123/checked_git_evidence.py')
commit=module('c',canon/'_wf/codex-01a20b61/checked_commit.py')
head='905abcc568d3c453d246d533acc8bfc4e333bc2e'
assert guard.git(root,'rev-parse','HEAD')==head and not guard.git(root,'status','--porcelain')
area=canon/'.cache/integration/p5-closure-20261123/fill-protection-20261124/DIAG-P5-TX2-REPORT-905abc-B'
assert json.loads((area/'cleanup.json').read_text())['removed']
assert json.loads((area/'archive.json').read_text())['sha256']=='8695b328d00db01614941d301c5a8a707100c4efcefdd4f2b7cec1f37893e0d5'
fact=json.loads((area/'first-cause-measured.json').read_text(encoding='utf-8'))
assert fact['overflow']==0 and fact['events'][2]['exception']['message']=='PAPER_ECONOMIC_OPERATION_REVOKED'
prefix='- **P5-PROTECTION-WRITER-COST-MEASURE-20261124:'
note=(prefix+' Exact905a staticdelta GREEN0/B1/Aempty/archivef184e7c4 and SAME integrated review CLOSED0/SHA9ebf76fa. ONE original consumer now naturally RED1/31.24s (runner33.7), sourceclean/ownedcleanup/archive8695b328; complete first-cause JSON now serializes without observer error. Actual target jobs are PROTECT_STOP SYSTEM TX1(start2.167635618s), TX2(1.146248719s), READ(.075061873s), all under SAME original5s deadline;18810-character origin. Retained queue .159/.168/.112ms. About1.021/1.071s between starts is NOT CPU/body/Writer duration. Original submit error PAPER_ECONOMIC_OPERATION_REVOKED after Venue economic_operation; later finish_dispatch stage horizon expiry is secondary. No accepted normalstop/cover/flat/emergency or phasecredit. ROOT TECHNICAL DECISION PROTECTION-WRITER-COST-MEASURE-20261124 authorizes ONLY bounded test performance spans: distinguish actual Writer queue/wall/body-thread CPU and exact sync/read_events inclusive subspans using diagnostic perf_counter_ns/thread_time_ns, no functional deadline/control/productClock/newSQL/query/worker/task/bodydecode; max4 actualjobs, scalars/dropcounters, originalcall exactlyonce/returns/errors/assertions held. Core p5_waveb_core owns ONLY new fill_protection observer test, Root edits docs only until clean release. Claim/sync/static/fullPGdelta before Root-run ONE bounded changed measurement after SAME review; no own runtime/native/source fix. H3 B180+A180 already GREEN/unchanged, public closure/C0 held. All18/fullaffected/native/container/hardening/mutations/merge/release/deploy remainOPEN.')
current='- **Current P5 source:** Clean905a product/src/scripts equal2a44, fullstaticGREEN66B65A/3ca0 plus905a testdeltaGREENB1/Aempty/f184 and SAME integrated source C0/9ebf. H3 bounded actualB180+A180 GREEN/b6f9+f96e/ownedcleanup. Latest905a consumer RED1/31.24s/8695, completeobserverJSON restored; actualSYSTEM TX1/TX2/READ consume original5s, retainedqueues<.2ms, original economic_operation revoked then secondary stageexpiry. Writerqueue/body/CPU causeUNMEASURED. Core sole test-only costspan lease; Rootdocs only, no activeRootruntime/native. Fullnormalcover/emergency/FULLmoney/all18/currentcohort/fullaffected/native/container/hardening/mutations/review/verifiedmerge/release/deployOPEN. Dedicatedtargets P5test3/P6test/P7test2 unchanged.'
row='| Phase5 full closure | Root Codex01a20925 / win-naji | FullintegratedstaticGREEN66B65A/3ca0;905a deltaGREEN/f184 +SAMEC0/9ebf;publicF3F4closed;H3boundedB180+A180GREEN/b6f9+f96e. Latestconsumer905a RED1/31.24s/8695/cleanownedcleanup: actualSYSTEMTX1/TX2 thenREAD nearlyexpire5s, originaleconomicoperationrevoked; bodyCPU/WriterqueueUNKNOWN. Coretest-only boundedcostprobelease, no activeRootruntime/native. Normalstop/emergency/FULLmoney/all18/fullgate/review/merge/release/deploy OPEN. |'
fill='| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / p5_waveb_core / win-naji | Latest905a RED1/31.24s/8695, completeobserverJSON/cleanownedcleanup. ActualSYSTEM TX1 2.168s/TX2 1.146s/READ .075s left, queues<.2ms; originaleconomicoperationrevoked, secondary stageexpiry. BodyCPU/WriterqueueUNKNOWN; Rootdecision boundedtestcostspans only, Core sole observerlease/noownrun. Acceptednormalcover/emergency/FULLmoney/fullgate/phase OPEN. |'
checkpoint='Current checkpoint (2026-11-24): Phase5 OPEN; all18 exits unaccepted. Assembled905a product/source equals2a44; fullintegratedstatic GREEN66B65A/archive3ca0,905a observer-only staticdeltaGREENB1/Aempty/f184 and SAME integrated review CLOSED0/9ebf. PublicF3/F4 repaired and H3 current-context threefilesB180+A180 GREEN/b6f9+f96e/clean; no wholephasecredit. Latest905a consumer RED1/31.24s/archive8695/cleanownedcleanup, fullobserverJSON restored: actualSYSTEM TX1/TX2 followedbyREAD begin with2.168/1.146/.075s remaining in SAME original5s; retainedqueues<.2ms, actualCPU/Writerqueue/body stillUNMEASURED. Original economic_operation revoked before later stageexpiry. Core owns boundedtest-only Writer performance spans under Rootnameddecision; no productrepair guessed or Clock/deadline/safety/assertion change, no activeRootruntime/native. Acceptednormalstop/cover-or-flat/genuineemergency/FULLmoney, fullcurrentaffectedx86/router/container/hardening/mutations/finalreview/verifiedmerge/release/deploy/delegatedapproval and all18OPEN. No unchanged passed scope replay.'

def replace_line(text,prefix,value):
    lines=text.splitlines(keepends=True)
    ids=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(ids)==1,(prefix,ids)
    lines[ids[0]]=value+'\n'
    return ''.join(lines)

def update(repo):
    p=repo/'docs/HANDOFF.md'
    original=p.read_bytes()
    text=original.decode('utf-8')
    assert prefix not in text
    text=text.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+note+'\n\n',1)
    text=replace_line(text,'- **Current P5 source:**',current)
    text=replace_line(text,'| Phase5 full closure |',row)
    text=replace_line(text,'| P5-FILL-PROTECTION-20261124 |',fill)
    assert p.read_bytes()==original
    p.write_text(text,encoding='utf-8',newline='\n')
    p=repo/'docs/evidence/phase-5/report.md'
    p.write_text(replace_line(p.read_text(encoding='utf-8'),'Current checkpoint (2026-11-24):',checkpoint),encoding='utf-8',newline='\n')

update(root)
commit.pipeline(root,'docs: record actual protection job costs still unmeasured',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',guard.runner,expected_head=head)
root_head=guard.git(root,'rev-parse','HEAD')
assert not guard.git(coord,'status','--porcelain')
guard.git(coord,'fetch','origin','main')
guard.git(coord,'merge','--ff-only','origin/main')
base=guard.git(coord,'rev-parse','HEAD')
update(coord)
commit.pipeline(coord,'docs: share protection cost measurement ownership',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:main',guard.runner,expected_head=base)
main_head=guard.git(coord,'rev-parse','HEAD')
p=canon/'.cache/integration/p5-continuity-20261124/current-v7.json'
state=json.loads(p.read_text(encoding='utf-8'))
state.update(p5_root_head=root_head,main_pointer_head=main_head,p5_financial_review='SAME integrated905a C0_SOURCE_ONLY/9ebf76fa; no runtime acceptance',
    p5_last_actual_diagnostic='905a actual consumerRED1/31.24s, completeobserverJSON, archive8695b328/clean/ownedcleanup. ActualTX1/TX2/READ underoriginal5s, queues<.2ms. Originaleconomicoperationrevoked, laterstageexpiry; bodyCPU/WriterqueueUNKNOWN',
    p5_current_block='Actualprotection original5s spent acrossSYSTEMTX1/TX2/READ; bodyCPU/Writerqueue causeUNKNOWN. Corebounded testonlycostspans active, no productfixguessed. All18/fullgatesOPEN',
    p5_integrated_full_static='2a44 fullstaticGREEN66B65A/3ca0;905a observerdeltaGREENB1/Aempty/f184, sameC09ebf',
    root_active_diagnostic={'label':'DIAG-P5-TX2-REPORT-905abc-B','head':head,'terminal':True,'exit':1,'archive':'8695b328d00db01614941d301c5a8a707100c4efcefdd4f2b7cec1f37893e0d5','owned_frozen_removed':True,'owned_containers_absent':True},
    p5_next_source='Coretest-onlyboundedWriterCostSpans after905a; claim/sync/static/currentPG/SAMEreview thenRootONEboundeddiagnostic; no source/nativechanges',
    next='Measure actual Writer CPU/queue/substage cost, fix one measured real cause; then fullcurrentacceptance/mergedtree/release/deploy/all18',
    updated_utc=datetime.now(timezone.utc).isoformat(),phase_acceptance=False)
p.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
for name in ('record_writer_cost_measurement_20261124.py','workflow_tx2_complete_report.py','monitor_complete_report_diagnostic_20261124.py'):
    (canon/'.cache/p5-closure-20261123'/name).write_bytes((root/'.cache/p5-closure-20261123'/name).read_bytes())
print(json.dumps({'root_head':root_head,'main_pointer':main_head,'phase_acceptance':False}))
