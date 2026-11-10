from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
receipts=base/'u0-9d92eeda'
q=root/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
commands=json.loads((receipts/'LOG_CAPACITY_PROPOSAL.json').read_bytes())['commands_in_order_after_user_approval']
outputs=['', '0  name=nvme1/si9b-pre-log-9d92eeda.txt type=.txt file\n   size=166.5KiB last-modified=2026-11-10 19:30:52', '', 'Flags: * - DEFAULT\n0  * name="memory" target=memory memory-lines=4096\n     memory-stop-on-full=no', 'Flags: * - DEFAULT\nColumns: TOPICS, ACTION\n#   TOPICS    ACTION\n0 * info      memory\n1 * error     memory\n2 * warning   memory\n3 * critical  echo', '1014']
actual_commands=commands[1:]+[':put [:len [/log/find]]']
assert len(outputs)==len(actual_commands)==6
for index,(command,output) in enumerate(zip(actual_commands,outputs,strict=True),2):
    p=receipts/f'LOG_CAPACITY_{index:02}.txt'
    assert not p.exists()
    p.write_text(f'[admin@ALBALAWI_ROUTER] > {command}\n'+(output+'\n' if output else '')+'[admin@ALBALAWI_ROUTER] >\n',encoding='utf-8',newline='\n')
paths=[receipts/f'LOG_CAPACITY_{i:02}.txt' for i in range(1,8)]
record={'status':'ACTUAL_APPROVED_LOG_CAPACITY_STEP_CLOSED_ONLY; ROLE_ACCEPTANCE_STILL_OPEN','decision':'SI9-LOG-CAPACITY-20261110','source':'User-pasted command/output excerpts, whitespace normalized in the file-detail/rules tables; no log content read/copied','snapshot':{'router_file':'nvme1/si9b-pre-log-9d92eeda.txt','display_size':'166.5KiB','exact_bytes':'UNMEASURED_DISPLAY_ONLY','last_modified_local':'2026-11-10 19:30:52','nonempty':True,'contents_not_read':True},'before':{'capacity':1000,'count':1000},'after':{'capacity':4096,'count':1014,'stop_on_full':False,'rules':{'info':'memory','error':'memory','warning':'memory','critical':'echo'}},'receipt_index':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},'floor4096_unchanged':True,'not_inferred':['No general resize retention guarantee','No log attribution of future role probes','No Root role ACK/transport/window/deploy/full6']}
p=receipts/'ACTUAL_LOG_CAPACITY_CLOSURE.json'
assert not p.exists()
p.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
closure_sha=hashlib.sha256(p.read_bytes()).hexdigest()
n=q/'DIAG-PAPER-COPY2BD-ARM-A'
assert hashlib.sha256((n/'ROOT_ACTUAL_RESULT.json').read_bytes()).hexdigest()=='49049fed0d6fe925c9b802e01e5b089fb7926ef5c606f0465d5f099ec3db074d'
t=json.loads((n/'ROOT_TYPED_COPY_CONTRIBUTORS.json').read_bytes())
c=t['typed_copy_contributors']
assert c['grade']=='UNKNOWN' and c['counted_returns']==4874 and c['existing_typed_copy_returns']==6106
hf=root/'docs/HANDOFF.md'
raw=hf.read_bytes()
s=raw.decode('utf-8').replace('\r\n','\n')
anchor='## Now (current entries only)\n'
assert s.count(anchor)==1
entry='ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO ROOT: ActualuserlogcapacitystepCLOSEDONLY '+closure_sha+': savedlocalNVMe166.5KiB backup beforeguardedresize, actual4096/noStopOnFull/rulesunchanged/currentcount1014;7receiptINDEXbound/NOlogcontentsread. UserdecisionSI9-LOG-CAPACITY-20261110 scopedexception supersedesNoLogSettingChange onlythisstep; floor4096held. Stage1actualtwofieldpreview2421/01c76b/stage1f4b8 prepared/noACK/transport/window. Actualcopy2bd FIRSTnative1FAIL1teardownERROR93.5s/CLEAN/public2563RAW+metadata2564held/complete+removed49049fed; trace df8dbd64/COST3=5/global0/masksqualified. ContributorgradeUNKNOWN:4874labelled/6106returns,1232unmapped/noopen-overlap-overflow. Partialidentityqualifiedrows InstrumentUpdateROOT_PUBLISH3617/6.002s; ScheduleUpdate250/4.885s; Connection999/.546s; Series3/.723s INCLUSIVE_OVERHEAD_UNQUALIFIED, no exclusivesum/solecause/benefit. UIDSourceproposalONLY foractualmiddleinstrument/schedulecopy boundary; no productedit beforeRootlease. Readonlysyncaudit actualowner175264/pythonw watch alive/lockcreated15:56UTC; nooverride/kill/processsteal; cachemirrorUNCONFIRMED. Full5/6OPEN.\n'
s=s.replace(anchor,anchor+'\n'+entry,1)
lines=s.splitlines(keepends=True)
for prefix,value in {
    '| P6 SI9 authenticated initialization and recovery |':'| P6 SI9 authenticated initialization and recovery | Root01a187fc / actualuserU0 / win-naji | U0projection0478/allowlist4af/14RSCheld. ActualapprovedlogstepCLOSED '+closure_sha[:8]+': NVMe166.5KiB preserved,4096/noStopOnFull/rulesunchanged/count1014. Stage1twofields2421/01c76b/stage1f4b8prepared; actualSTOPPEDfutureU1. NoACK/transport/window; Rootroles/lifecycle/full6OPEN. |\n',
    '| P5 PRICE native target integration |':'| P5 PRICE native target integration | Rootqualification / UIDmeasuredcopyproposal / win-naji | Actualcopy2bdFIRSTnative1FAIL1teardownERROR93.5s/CLEAN/complete+removed49049fed. ContributorUNKNOWN4874/6106/nooverflow; partialInstrument3617/6.002s+Schedule250/4.885s overheadUNQUALIFIED, noexclusivecause/benefit. Originalscenario/PAGE/product4+22held. UIDproposesboundedmiddlecopy pathBEFOREproductedit; readiness/PRIMARY/fullphaseOPEN. |\n'
}.items():
    hits=[i for i,l in enumerate(lines) if l.startswith(prefix)]
    assert len(hits)==1,prefix
    lines[hits[0]]=value
s=''.join(lines)
s=s.replace('المستخدم أنهى قراءات الراوتر فقط؛ أوامر التغيير والتشغيل والنشر لم تُعتمد بعد.', 'المستخدم أنهى القراءات وحفظ نسخة السجل ثم رفع سعته إلى٤٠٩٦ بموافقته؛ تشغيل الخزنة ونقل الحزمة والنشر لم تُعتمد بعد.')
assert hf.read_bytes()==raw
hf.write_text(s,encoding='utf-8',newline='\n')
for args in [['diff','--check'],['add','--','docs/HANDOFF.md'],['commit','-m','Close measured log-capacity step and preserve actual copy contributors'],['push','origin','main']]:
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'),check=True)
print('LOG_CLOSURE_SHA256',closure_sha)
