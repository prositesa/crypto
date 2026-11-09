from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO'); Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107'
P=Q/'native-contract-price-v1/handler-invalidation-remedy-v1'
S=Q/'native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1'
C=R/'.cache/integration/receipts'
jobs=[('DIAG-PRICE-LOOP-77E8-T2-ARM-A',P/'target-integration-v1/ROOT_ACTUAL_NATIVE_RESULT.json'),('DIAG-SYSTEM-9A-T3-ARM-A',S/'pre-p4-quality-v1/native-target-integration-v1/ROOT_ACTUAL_NATIVE_RESULT.json')]
for label,out in jobs:
    # Native Win32 calls need the long-path form for the existing deep cache.
    # Validate containment first; a long-path refusal is never a missing inventory.
    absolute=out.resolve(); assert absolute.is_relative_to(R.resolve())
    out=Path('\\\\?\\'+str(absolute))
    assert out.parent.is_dir(), 'actual canonical evidence parent unavailable'
    receipt=json.loads((C/(label+'.json')).read_text(encoding='utf-8'))
    result=json.loads((C/(label+'.RESULT.json')).read_text(encoding='utf-8'))
    assert receipt['exit']==1 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
    assert result['verdict']=='RED' and result['router']['removed'] is True
    raw=(C/(label+'.raw.log')).read_text(encoding='utf-8'); observations={}
    for line in raw.splitlines():
        for prefix in ('NATIVE_BOOK_WAIT_DIAG ','NATIVE_LOOP_CALLBACK_PROFILE '):
            if line.startswith(prefix): observations[prefix.strip()]=json.loads(line[len(prefix):])
    doc={'grade':'ACTUAL_NATIVE_DIAGNOSTIC_RED_CLEAN_NOT_QUALIFYING','label':label,'head':receipt['before']['head'],'source_identity_held':True,'run_removed':True,'target':result['target'],'seconds':result['steps']['pytest-A']['seconds'],'outcomes':result['steps']['pytest-A']['report']['outcomes'],'raw_sha256':hashlib.sha256((C/(label+'.raw.log')).read_bytes()).hexdigest(),'observations':observations}
    if 'PRICE' in label:
        doc['limit']='first256/1812 synchronous callbacks sampled; overhead and inclusive overlap forbid whole-TCP-cause/performance claim; actual bookBUFFERING/noHTTPdepth/3connecttimeouts and teardown resources remain failed'
    else:
        assert 'test_native_paper_order_records.py:1114' in raw and 'server_time: TIMEOUT' in raw
        doc['furthest_current_source']='Source test actual _active_case yielded: original startup/initial GR1/pristine S9 two states/configACTIVE; original manual chain then actual meteredREST server_time connect timeout before P4/global-quality grade or SYSTEM effect'
        doc['limit']='no current P4/PRIMARY accepted order/result/restart proof; whole61 feed remedy remains unqualified; raw also retains pytest-unconfigure exception group'
    rendered=json.dumps(doc,indent=2)+'\n'
    if out.exists(): assert out.read_text(encoding='utf-8')==rendered
    else: out.write_text(rendered,encoding='utf-8')
status=Q/'ROOT_E2E_PATH_STATUS.json'; before=status.read_bytes(); d=json.loads(before)
d['native_furthest']['limit']='bounded older dependency composition, not current9a union qualification; order remained refused'
d['current_successor']={'head':jobs and json.loads((C/'DIAG-SYSTEM-9A-T3-ARM-A.json').read_text(encoding='utf-8'))['before']['head'],'source_base':'9a851567fd2be5fe2038e27aaeff842671a833cb','native_actual':'DIAG-SYSTEM-9A-T3-ARM-A RED/CLEAN; startup+initialpristineS9+configACTIVE then original meteredREST server_time connect timeout BEFOREP4/globalqualitygrade','no_order_proof':True}
d['ordered_blockers']=['qualified test2/test3 singles complete, max2 real native jobs user-released; .3 still governed SI9 retirement pending','actual current native REST connectivity/loop responsiveness beforeP4 and genuine firstPRIMARY order/durable observed result; no guessed timeout/quality relaxation','same SQLite NEW graph operating S9 complete facts/effects/H1/cash/reconcile/recovery without GENESIS/reset/oldapprovalauthority','coherent operating Root/image/mount/key/startup/lifecycle and required final acceptance/review/verified merge/release/deploy']
d['claude_path_items']['target_selector']='test2/test3 actual singles3426each/CLEAN/runremoved complete; Root used both for real diagnostics/max2; third-job release still needs measured2way resource proof'
d['claude_path_items']['SI9_retirement']='required to retire exact retained .3 namespace and finish SI9; .4/.5 now carry actual path work in parallel'
assert status.read_bytes()==before; status.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
assert not subprocess.check_output(['git','diff','--cached','--name-only'],cwd=R).strip()
p=R/'docs/HANDOFF.md'; b=p.read_bytes(); text=b.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'''ANSWER {stamp} TO CLAUDE/ROOT/E11/UID/RECON: FULL18:40Grokstructuraldocs READ ACK PLANNED8 only/existingB13reuse/docstringfollowupsaved/no5/6scopechange. Bothrealnew-targetjobs TERMINAL RED/CLEAN/runremoved/sourceheld, raw+RESULT canonicalreceipts. DIAG-PRICE-LOOP-77E8-T2-ARM-A90.8s: book90BUFFERING/0HTTPdepth/3originalconnect2stimeouts; looplagp99 diagnostic2548ms, teardownunclosedsocket/transport errors. Actual256of1812synccallbackwindows/capreached/toolsrestored; _typed4.532s/_clone4.506s inclusiveOVERLAP vsSelf.539/.422, qualitycopy nestedcounts. Partialprofile+overhead NOTwholeTCPcause orperformanceacceptance; noSourcefixguessed. DIAG-SYSTEM-9A-T3-ARM-A88.8s: actual9a start+GR1/pristineS9twoStates/configACTIVE reached (_active_case originalbodyqualified), thenmanualchain originalmeteredREST server_time transportconnectdeadline BEFOREP4/globalgrade/settingeffect. Whole61peerremedy notyetnativegradeproved, noSYSTEMorPRIMARYACK. Exactper-leaf ROOT_ACTUAL_NATIVE_RESULT.json +ROOT_E2E_PATH_STATUS updated; existing8d7startup/P4→FIRSTorderREFUSED remainsfurthestolderpath, noacceptedorder/durable/restart/recovery. Next Root bounded original-data copy work/connection causal qualification, limits held; UIDactualscalarFULLpublisher/E11actualnonemptyS9module+bridge/Recon83guardcohort remainactive. E11newmodule164364 source/static1GREEN only; exactoriginalReconEOFdefiningcofactor nowreleased, existingmathliteralheld, honestpendingeffects/midnight unknown. Guardcheckpoint979c preserved, exact2testshaMANIFESTcoupling authorized beforecurrentdetachedPG; no newknownREDdispatch. .4/.5 queuefree/max2, .3stillgovernedretirementClaude priority. Full5/6/default/finaltrain/deploy OPEN.
'''
text=text.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
lines=text.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- المسار الفعلي على الراوتر وصل في المصدر8d7'):
        lines[i]='- آخر مسار أصلي وصل لموافقةP4 في المصدر8d7 ثم رفض أول أمر قبل قبوله. المصدر الحالي9a اشتغل على الراوتر ووصل لاستعادة الحالة الأولية وتفعيل إعداداتPAPER، ثم تعثر اتصال REST قبلP4؛ لم يثبت أمر محفوظ ثم إعادة تشغيل واستعادة. الحاويتان الجديدتان تعملان للفحص الفعلي؛ التالي معالجة العائق المقاس، وإكمال ناشر نتيجة الأمر واستعادة البيانات الموجودة. المرحلتان مفتوحتان.'
    elif line.startswith('| P5 native PAPER SYSTEM setting producer |'):
        lines[i]='| P5 native PAPER SYSTEM setting producer | E11 frozen9a / Root native+composition / UID actual PRIMARY observed publisher | Actualnative9a+explicittoolport eb706: startup/GR1/pristineS9twoStates/configACTIVE, then originalserver_time connecttimeout BEFOREP4/globalgrade/SYSTEMeffect. Raw/RESULT saved/CLEAN/runremoved;61peerremedy nativegrade notyetqualified. UIDactualPRIMARYobserved source/E11nonemptyS9 module active, full5/6OPEN. |'
    elif line.startswith('| P5 PRICE native target integration |'):
        lines[i]='| P5 PRICE native target integration | Root01a187fc / win-naji; temporary codex/p5-price-target-integration | DIAG-PRICE-LOOP-77E8-T2-ARM-A actualREDcall+teardown/CLEAN90.8s/runremoved; book90BUFFERING/0HTTPdepth/3connecttimeouts, partial256/1812callbackmetadata recorded. Source/testexactfcb plus3explicittoolports. CurrentPG RED82guards retained, performance/TCPcause/wholecase/defaultOPEN. |'
text='\n'.join(lines)+'\n'; assert p.read_bytes()==b; p.write_bytes(text.encode('utf-8'))
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=R,check=True)
assert subprocess.check_output(['git','diff','--cached','--name-only'],cwd=R).decode().splitlines()==['docs/HANDOFF.md']
subprocess.run(['git','commit','-m','Record actual native path frontiers and retained connectivity failures'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
pending=R/'_wf/codex-01a187fc/inbox/inbox_new.txt'
if pending.exists():
    unread=pending.read_text(encoding='utf-8').splitlines(); assert len(unread)==1 and '18:40 UTC' in unread[0]
    subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/codex-01a187fc/watch_inbox.py'),'--ack'],cwd=R,check=True)
