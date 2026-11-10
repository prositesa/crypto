from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
e=root/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/current-bridge-source-v1/review-remedy-v1'
p=e/'DIAG-S9-F82-ARM-A/ROOT_ACTUAL_RESULT.json'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='d826c76671a88f487aaef2b3fbab5a543091144351d2f00aa4803cac99e71351'
actual=json.loads(p.read_bytes())
assert actual['outcomes']=={'passed':38} and actual['router']['removed'] and actual['included_RAW_and_all_metadata_before_after_exact']
hf=root/'docs/HANDOFF.md'
raw=hf.read_bytes()
s=raw.decode('utf-8').replace('\r\n','\n')
anchor='## Now (current entries only)\n'
assert s.count(anchor)==1
markers=['f82actualfailed9-only localA','Currentf82DEFAULTPG TERMINAL0','RootTEST-onlyONEidentifierrepair FROZEN','ActualFIRSTe5local38 terminal29PASS9FAIL','CurrentS9twofindingrepair e5d30','E11handoff CURRENToperatingS9bridge Source5e774','CurrentoperatingS9bridge Source5e774']
lines=s.splitlines(keepends=True)
removed=[]
kept=[]
for line in lines:
    if line.startswith('ANSWER 2026-11-10') and any(marker in line for marker in markers):
        removed.append(line)
    else:
        kept.append(line)
assert removed
s=''.join(kept)
entry='ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO ROOT: CURRENT S9operatingbridge producte5/test-onlyissuerAPIcarrierf82a4948613e0dcaa63019f430eda318c7499290/tree13c78db2: SAMEintegratedSourceIR59bCLOSED0_SOURCE_ONLY/defaultPG0/179pathsheld. Actuallocal29PASSe5 +failed9-only9PASS331aa3d6 =38distinctlocal, NOTfreshwhole38; old29PASS9FAIL2e2 preserved. ActualFIRSTnativeWHOLE38 TERMINAL38PASS0other/394.1s/aarch64Py3.14.8/CLEAN/complete+removedTRUE/d826c766. Includedpublic2565RAW+all2566Gitmetadataheld/courier2565skip0/soleprotectedNAMErefused1/physicalUNQUALIFIED. SourcefixedRAMreturn+explicitSAMEWriterphysicalguard+earlierfixedparentorigin(beforeBOTHcallbacks) qualifiedboundedcontrols; testONEinlinecheck→canonical actualABI/static3/wholeinverse held. No native38orold29 replay withoutnewcause. ActualcompletedPRIMARY/effectsclosedproducer/genuinecompletedflatworkerpositive/cancel/defaultService/midnight/fullS9 STILLHOLD; no fakeemptydebt orService/funding/financialgrant. Next originalfinancialPAPERproducer aftercurrentcopyrepair; suppliedports stilldoNOTclose defaultintegration. .3ordinaryqueueFREE/no protectedRolewindow.\n'
s=s.replace(anchor,anchor+'\n'+entry,1)
lines=s.splitlines(keepends=True)
hits=[i for i,l in enumerate(lines) if l.startswith('| P5 nonempty S9 operating recovery facts |')]
assert len(hits)==1
lines[hits[0]]='| P5 nonempty S9 operating recovery facts | Rootqualification / win-naji; SAMEbranchf82 | Bounded38controls qualified: oldlocal29+fixed9PASS331a, FIRSTnativewhole38PASS/CLEAN/removedd826c766/public2565RAW+metadata2566held. SourceIR59b/defaultPG0; e5product+f82testAPIheld/original2e2REDpreserved. Actualeffectsclosed/PRIMARY/completedflatworkerpositive/cancel/defaultService/midnight/fullS9HOLD; nofakeemptydebt/grant. |\n'
hits=[i for i,l in enumerate(lines) if l.startswith('- اختبار التداول الحالي حفظ ثلاث صفحات فعلية')]
assert len(hits)==1
lines.insert(hits[0],'- ضوابط استعادة PAPER اجتازت٣٨ حالة على الراوتر بعد تصحيح إعداد الحالات التسع؛ نتائج Linux السابقة محفوظة والمصدر مطابق والفحص نظيف. الاستعادة الفعلية بعد أمر مكتمل وإغلاق آثاره والتشغيل الافتراضي ما زالت باقية.\n\n')
assert hf.read_bytes()==raw
hf.write_text(''.join(lines),encoding='utf-8',newline='\n')
for args in [['diff','--check'],['add','--','docs/HANDOFF.md'],['commit','-m','Record first native operating controls and current recovery debt'],['push','origin','main']]:
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'),check=True)
print('superseded_own_S9_now_entries_replaced',len(removed))
