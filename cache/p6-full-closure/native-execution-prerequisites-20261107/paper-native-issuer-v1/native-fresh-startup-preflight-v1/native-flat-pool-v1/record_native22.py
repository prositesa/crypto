from pathlib import Path
import hashlib
import json
import subprocess
import re

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent
GH='C:/Program Files/GitHub CLI/gh.exe'
BASE='940a3edd45369470cb6190a81b5056c604e79cdb'
def cmd(args):return subprocess.run(args,cwd=W,check=True,capture_output=True).stdout
def git(*args):return cmd(['git',*args])
assert git('rev-parse','HEAD').decode().strip()==BASE and not git('status','--porcelain')
runs=[('root-flat22-b431','ROOT-FLAT22-B431-ARM',3,1),
      ('root-flat19-fbba','ROOT-FLAT19-FBBA-ARM',7,1),
      ('root-flat12-940','ROOT-FLAT12-940-ARM',12,0)]
evidence=[]
for tree,label,passed,failed in runs:
    folder=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees')/tree/'.cache/linux-gate'/label
    receipt=(folder/'receipt.json').read_bytes();summary=(folder/'run-0001/summary.json').read_bytes()
    r=json.loads(receipt);s=json.loads(summary);report=s['steps']['pytest-A']['report']
    assert r['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert report['outcomes']==({'passed':passed} if not failed else {'failed':failed,'passed':passed})
    evidence.append({'label':label,'source':r['before']['head'],
                     'passed':passed,'failed':failed,'receipt':str(folder/'receipt.json'),
                     'receipt_sha256':hashlib.sha256(receipt).hexdigest(),
                     'summary_sha256':hashlib.sha256(summary).hexdigest(),'wrapper_pytest_seconds':s['steps']['pytest-A']['seconds']})
assert sum(r['passed'] for r in evidence)==22
assert not git('diff','b4315687b9ec3ea944dd32f3407f995905d37422','fbbabbcf0987d0f495ec7d9fba35abb12d6a5e58','--','src')
assert git('diff','--name-only','fbbabbcf0987d0f495ec7d9fba35abb12d6a5e58',BASE,'--','src').decode().splitlines()==['src/trader/marketdata/supervisor.py','src/trader/sys/service/paper_funding.py']
proof={'status':'BOUNDED22_DISTINCT_NATIVE_ARM_PASS_NOT_GENUINE_GR1_OR_PHASE_ACCEPTANCE',
       'latest_source':BASE,'evidence':evidence,'distinct':22,'no_replay':'Prior3 then prior10 omitted from successor legs',
       'source_input_qualification':'First10 are Core arithmetic/pure financial DATA cases: actual referenced Domain/Core/policy/codec/fixture helpers unchanged after b431 except failed book fixture; only2 product dependency files supervisor/funding changed by a48 and neither is executed by those10. Current12 executes remaining financial/custody/service cases on actual940/a48. Only failed mixed-policy node+3imports changed, allother oldnodes exact. No current whole-suite/architecture/hardening pass inferred.',
       'bounded_scope':'13 arithmetic/cash DATA +9 real Core/Writer/retained owner refusal controls',
       'preserved_failures':'Original b431 locked99/99 book; fbb strict mappingproxy reconstruction; both retained, no product guard/math relaxed',
       'open':'Genuine original Source/GR1 positive and current/cancel/FULL controls; finalPAPERClock/default/ENTRY integration; integratedreview/currentaffectedgates/fullARM+whole/main/deploy/phase5/6',
       'next':'Integrate genuine calibrated HTTPX2/WS/SystemClock positive draft with actual risk listing+RTT and original commit-before-risk monitor; no fake facts/actor/READY'}
(Q/'NATIVE22_BOUNDED_QUALIFICATION.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
hf=W/'docs/HANDOFF.md';raw=hf.read_bytes();(Q/'NATIVE22_RESULT_HANDOFF_BEFORE.bin').write_bytes(raw)
text=raw.decode('utf-8');old=re.search(r'^E11 SAME149 coherenta48fundingunion.*?(?=\r?\n\r?\n)',text,re.M|re.S);assert old
now=('E11 SAME149 ACTUAL boundednativeARM22distinct PASS COMPLETE (not wholefactory/phase): b4313PASS beforebooksetupRED +fbb7PASS beforemixedfixtureRED +current94012PASS/0skip/0deselect CLEAN =22, no3/10replay. FinalROOT-FLAT12-940-ARM exact940 officialreceipt retained; pytestelapsed32.76 reportedRoot, wrapperstep36.3; originalbothREDpayloads/receipts saved. Current12 ranoncoherenta48union; first10 Core/arithmetic/cash code+helper inputs unchanged (a48changedonlysupervisor/funding, unexecutedby10), exactwhole-node/file inverses saved. Scope=13native arithmetic/cashDATA +9actualCore/Writer/retained refusal controls, NOThealthySource/GR1. TestONLY bid98book and originaltypedJSON mixedpolicyfix preserveallmoney/intent/payload/oneunderlyingFinancialError oracles; product0. Current940 defaultPG168GREEN/CLEAN unchanged tool+inputs a32f1dafe8c71e09cea6397b205abb59e5122584316073b4e44e4e9cd0fe25da, printedALLownerscope retained. QNATIVE22_BOUNDED_QUALIFICATION.json currentresult; SOURCE/proof/history unchanged. Roota48product exacte01healthyfundingwire21 bounded accepted, originalcalibration-beforeHub +ORIGINALownedRISK_LISTING fetch +actualMeteredREST RTT are realprofile prerequisites, not donatedDTO/latency. Next E11-owned FinancialSource/Runtime genuinefreshGENESIS positive draft5b79e361 (Ruff/mypy1GREEN ignoredUNRUN) willbe integrated: actualonce-openStore/Coreload/source/ownedVenue/one10000pool/flatunset +fixedoriginalcommitPY_RETURN beforeRiskPY_START/UNRESTOREDnoS9. Currentactualbootstrapcode unchangedfromb431 exceptfunding/supervisor dependency. Rootowns finalPAPERClock/market/ENTRY/descriptor changes ondisjointbranch; E11 Runtime/FinancialSource files retained. ProfileisolatedARM31/source3exact78 boundedreused/no104upgrade. ActualhealthyownGR1/current/cancel/FULL controls, Sourceintegratedreview/currentaffectedarchitecture+H1-H5/fullgates/main/deploy/whole5/6 remainOPEN; no new userfinancialdecision.')
text=text[:old.start()]+now+text[old.end():]
lines=text.splitlines(keepends=True);idx=[i for i,s in enumerate(lines) if s.startswith('| P5 MV20 native PAPER profile DATA |')];assert len(idx)==1
nl='\r\n' if b'\r\n' in raw else '\n'
lines[idx[0]]=('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 | ACTUALARM22distinctPASS clean(3+7+12)/no replay; originalRED preserved. Current940PG168GREEN/CLEAN; boundedarithmetic/cash/custody ONLY. Next actualgenuineSource/GR1positive onacceptedRootwire, notfakefacts; Rootfinalclock/ENTRYdisjoint. Profile31bounded retained; fullfactory/review/currentgates/whole5/6OPEN. |'+nl)
text=''.join(lines)
oldsum='- E11: فحص Profile نجح٣١/٣١، واجتاز الربط المالي١٠ حالات مختلفة فعليًا على الراوتر. إصلاح بيانات اختبار الدفتر نجح، وجُهّز إصلاح اختبار مزج السياسات للوصول للتحقق المقصود؛ المتبقي١٢ حالة دون إعادة العشر. التمويل الأصلي نجح وتهيئةGENESIS الكاملة قيد الإكمال؛ ٥و٦ مفتوحتان.'
newsum='- E11: نجحت اختبارات Profile٣١/٣١، و٢٢ حالة جديدة للحسابات والحماية والملكية على الراوتر، دون إعادة الناجح. الآن يُجهّز فحص GENESIS الفعلي من بيانات التمويل الأصلية وحفظه قبل بدء المخاطر؛ الربط والقبول الكامل ل٥و٦ مستمران.'
assert text.count(oldsum)==1;text=text.replace(oldsum,newsum,1);hf.write_bytes(text.encode('utf-8'))
git('diff','--check');git('add','--','docs/HANDOFF.md');git('commit','-m','Record 22 distinct native flat arithmetic and custody passes')
head=git('rev-parse','HEAD').decode().strip();assert git('diff','--name-only',BASE,head).decode().splitlines()==['docs/HANDOFF.md']
assert not git('status','--porcelain');git('push','origin','codex/p5-native-paper-issuer')
pr=json.loads(cmd([GH,'pr','view','149','--repo','prositesa/crypto','--json','body,headRefOid,isDraft']))
assert pr['headRefOid']==head and pr['isDraft'];(Q/'PR149_BEFORE_NATIVE22.json').write_text(json.dumps(pr,indent=2),encoding='utf-8')
body=pr['body'].replace('\r\n','\n')
start=body.index('This continuation has Ruff/format/mypy GREEN')
end=body.index('\n\nSeparately, the profile/configuration identity fix',start)
body=body[:start]+('This continuation has 22 distinct bounded native ARM passes, retained across original3 then subsequent7 then final12 (no3/10 replay), with clean unchanged-source receipts and zero skips/deselections in the final leg. '
 'The first two REDs were actual invalid test setup: locked99/99 book, then strict frozen-mapping reconstruction before the intended mixed-policy guard. Both original payloads/results remain. Only fixture inputs/typed JSON reconstruction changed; product guards, exact money and duplicate oracles remain. '
 'The scope is13 arithmetic/cash DATA cases plus9 genuine Core/Writer/retained custody refusals. Current940 has a GREEN current-default static pregate over168 affected paths, complete printed scope retained. '
 'This does not exercise healthy fresh GENESIS: that actual original Source/GR1/currentness/cancellation/FULL positive work remains OPEN. The funding supplier\'s actual healthy HTTPX2/WebSocket/SystemClock pair is now qualified separately, including original calibration before hub start; real owned risk-listing and metered RTT prerequisites will feed the new positive. '
 'ENTRY, advanced-position restore and final native PAPER clock/default composition remain HELD. See NATIVE22_BOUNDED_QUALIFICATION.json and the three retained receipt sources; current result-only carrier '+head+'.')+body[end:]
bodyfile=Q/'PR149_NATIVE22_BODY.md';bodyfile.write_text(body,encoding='utf-8',newline='\n')
cmd([GH,'pr','edit','149','--repo','prositesa/crypto','--body-file',str(bodyfile)])
actual=json.loads(cmd([GH,'pr','view','149','--repo','prositesa/crypto','--json','body,headRefOid,isDraft']))
assert actual['headRefOid']==head and actual['isDraft'] and actual['body'].replace('\r\n','\n')==body
result={'head':head,'only_change':'docs/HANDOFF.md','executed_source':BASE,'bounded_native_distinct':22,
        'qualification_sha256':hashlib.sha256((Q/'NATIVE22_BOUNDED_QUALIFICATION.json').read_bytes()).hexdigest(),
        'pr149_body_utf8_verified':True,'body_sha256':hashlib.sha256(bodyfile.read_bytes()).hexdigest()}
(Q/'NATIVE22_RESULT_CARRIER.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result))
