import hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
def git(*args):return subprocess.check_output(['git','-C',str(W),*args]).decode('utf-8').strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert git('rev-parse','HEAD')=='9a9be43e8eaba608e985809f4638006bdb475673' and not git('status','--porcelain')
run=W/'.cache/linux-gate/ROOT-HISTORICAL7-9A9-ARM'
r=json.loads((run/'receipt.json').read_text(encoding='utf-8'))
root=json.loads((Q/'ROOT_HISTORICAL_NEW7_NATIVE_PASS.json').read_text(encoding='utf-8'))
assert r['exit']==0 and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert r['before']['head']==r['after']['head']==git('rev-parse','HEAD')
assert root['receipt_sha256']==sha(run/'receipt.json')
assert root['raw_sha256']==sha(run/'run-0001/router-pytest-A.log')
report=root['report']['steps']['pytest-A']['report']
assert report['outcomes']=={'passed':7} and report['deselected']==0 and report['skips']=={}
result={'grade':'INDEPENDENTLY_READ_ACTUAL_BOUNDED_NATIVE7_PASS','source_head':r['before']['head'],'receipt_sha256':root['receipt_sha256'],'raw_sha256':root['raw_sha256'],'root_result_sha256':sha(Q/'ROOT_HISTORICAL_NEW7_NATIVE_PASS.json'),'native_cases':7,'seconds':137.71,'identity':r['identity'],'complete':True,'scope':'Store actualSystemClock actualEngine/OMS nonemptycauses+20k metadata retention/4 defining-origin negatives; Source2 class-swap controls originalManualClock fixture. Not actualrealclock wholeB3 volume.','earlier_two_setup_reds_preserved':True,'no_originalONE_or_old14_replay':True,'remaining':'Exact SystemClock helper qualification, N1 then4 strict intervals then16/128 actualSYSfillcauses; unsupported history/default/fullgates/merge/deploy/phase5+6OPEN'}
(Q/'HISTORICAL_NEW7_9A9_ACTUAL_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
hf=W/'docs/HANDOFF.md'
lines=hf.read_text(encoding='utf-8').splitlines()
state=('Actual corrected ROOT-HISTORICAL7-9A9-ARM GREEN7/CLEAN/complete137.71s with exacthead9a9/tree3bb/2515 and no skip-deselect; independentlyread receipt442bb00d/raw7f1faf45, Rootresultaca96c20, own HISTORICAL_NEW7_9A9_ACTUAL_RESULT.json. '
'Actual originalmixed historicalSource ONE on4404 GREEN1/CLEAN148.95s/original113asserts+30s retained separately; old NONE1+schema11+fault2=14 distinct boundedpasses retained, NOT a newcombinedgate. '
'Original NEW7 PATH_INVALID20.48s and strictrecursive-model-dump21.69s setupREDs preserved. Fixture-only directory0b3+one shallow-native expression9a9 fixes retained; product4404/alloldtests/sharedfixture unchanged. OriginalEngine/OMS genuinecause plus20k unrelatedauditmetadata retention+4original-definition negative controls and2Sourceclass-swap controls qualified; Store20k uses actualSystemClock, wholeSource functional fixtures useManualClock. '
'Current9a9 defaultPG underlying159GREEN with originalauxHF identityfalse preserved and Root independent doc-only qualification; Ruff/format/mypy1 and wholemoduleinverse exact. NormalSync65183LOCK_HELD/nooverride, branchpushed. '
'NEXT test-only real-SystemClock-from-initial-Store fixture N1 FIRST, then4 strict Source-backed history interval/hash/reception negatives, then16/128 genuineSYSfillcauses only afteractualN1. Readonly exacthelperproposal ec1df14/HISTORICAL_SYSTEMCLOCK_N1_HELPER_PROPOSAL.json +prerequisite75ce417; originalClock/age/entry1s/Source30s unchanged, no oldONE invocation or persistedmono/time reinterpretation. Exact newhelper sourcelease/fieldqualification remainspending, no newimplementation/native byauthor. '
'Lease448/d9b96/d63 mixedhistory/currentSource/originalold+currentFULL/physicalreceipt/finalB retained; Protection/Domain/OMS/B1B2/full5/money/freshguards unchanged. Historical-only/no-fresh/different-record/crossboot/STREAM/metadata16/default/currentunion/fullgates/merge/deploy/phases5+6 remainOPEN. Root native/queue/canonicalHF owner.')
prefixes=['SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:','- **P5 E13/E17 native reconciliation runtime CURRENT:**','| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |']
for prefix in prefixes:
    ids=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(ids)==1
    lines[ids[0]]=prefix+' '+state+(' |' if prefix.startswith('|') else '')
ids=[i for i,line in enumerate(lines) if line.startswith('- المصالحة:')]
assert len(ids)==1
lines[ids[0]]='- المصالحة: سبع ضوابط إضافية نجحت على الراوتر بإيصال نظيف، مع حفظ فشلي تجهيز الاختبار وإصلاحهما فقط. نجاح المسار التاريخي الحقيقي و١٤نجاحًا سابقًا محفوظة كلٌ بإيصاله؛ لا إعادة للفحوص الناجحة. التالي تجهيز اختبار المصدر بساعة نظام حقيقية، حالة واحدة أولًا ثم ضوابط التلاعب والحجم الفعلي. التشغيل الافتراضي والفحوص الشاملة والدمج والنشر والقبول الكامل ل٥و٦ ما زالت مفتوحة.'
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','-C',str(W),'diff','--check'],check=True)
assert git('diff','--name-only')=='docs/HANDOFF.md'
subprocess.run(['git','-C',str(W),'add','docs/HANDOFF.md'],check=True)
subprocess.run(['git','-C',str(W),'commit','-m','docs(recon): record seven bounded historical controls'],check=True)
assert git('diff','--name-only','HEAD^','HEAD')=='docs/HANDOFF.md'
print(json.dumps({'head':git('rev-parse','HEAD'),'result_sha256':sha(Q/'HISTORICAL_NEW7_9A9_ACTUAL_RESULT.json'),'source_test_unchanged':True},indent=2))
