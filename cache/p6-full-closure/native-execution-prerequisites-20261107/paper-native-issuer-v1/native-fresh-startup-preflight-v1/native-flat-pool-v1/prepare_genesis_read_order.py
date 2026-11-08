from pathlib import Path
import datetime
import hashlib
import json
import re
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'genuine-genesis-positive-v1'/'risk-read-order-remedy-v1'
DIAG=Q.parent/'risk-listing-failure-diagnostic-v1'
BASE='90e0971a77003573e198b62c915b1ba32602a72a'
P='tests/unit/service/test_native_paper_fresh_bootstrap.py'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(name,data):(Q/name).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
assert git('rev-parse','HEAD').decode().strip()==BASE and not git('status','--porcelain')
Q.mkdir(parents=True,exist_ok=True)
root=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-genesisdiag1-90e/.cache/linux-gate/ROOT-GENESIS1-DIAG90E-ARM/run-0001')
receipt=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/ROOT-GENESIS1-DIAG90E-ARM.json').read_bytes()
native=json.loads(receipt);assert native['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and native['exit']==1 and native['before']['head']==BASE
summaryraw=(root/'summary.json').read_bytes();summary=json.loads(summaryraw)
assert summary['machine']=='aarch64' and summary['python']=='3.14.8'
failure=summary['steps']['pytest-A']['report']['failures'][0]
note=next(line.split('GENESIS-RISK-LISTING-DIAGNOSTIC ',1)[1] for line in failure['lines'] if 'GENESIS-RISK-LISTING-DIAGNOSTIC ' in line)
observed=json.loads(note)
assert observed=={'current':None,'historical':None,'returned':{'margin_asset':'USDT','quote_asset':'USDT','status_raw':'TRADING'},'returned_skipped_btc':False,'risk_listing_fence':{'cause':'RISK_LISTING_REFRESH','closed':True,'sequence':10}}
(Q/'NATIVE_DIAG_RECEIPT.json').write_bytes(receipt)
(Q/'NATIVE_DIAG_SUMMARY.json').write_bytes(summaryraw)
(Q/'NATIVE_DIAG.log').write_bytes((root/'router-pytest-A.log').read_bytes())
before=(W/P).read_bytes();(Q/'ORIGINAL_test.py').write_bytes(before)
save('PRECODE_CLAIM.json',{'utc':datetime.datetime.now(datetime.UTC).isoformat(),'base':BASE,'owner':'E11/e11_takeover/win-naji SAME149','lease':'Root measured-cause release: ONLY original genuine risk fetch before Hub.start; actual metered RTT after read; no source/product/guard edits','actual':observed,'cause':'Native parser returned valid BTC but no original owned row installed; private RISK_LISTING refresh fence remained closed during active Hub. Original complete can return STALE under strict original-root CAS, and read caller still returns parsed row.','binding_preflight_sha256':sha((DIAG/'BEFORE_HUB.json').read_bytes()),'retained':'All guards/CAS/deadlines/row fields/as_of timestamps/oracles and existing22/profile31 actual passes unchanged.','next':'Test-only actual initial read order; statics/inverse/currentPG then official ONE after Claude router release. HealthyGR1 remains OPEN.'})
hf=W/'docs/HANDOFF.md';raw=hf.read_bytes();(Q/'HANDOFF_BEFORE.bin').write_bytes(raw);text=raw.decode('utf-8')
old=re.search(r'^E11 SAME149 actual GENESIS1 ba5.*?(?=\r?\n\r?\n)',text,re.M|re.S);assert old
now=('E11 SAME149 actual GENESIS90e diagnostic cleanARM RED1/0PASS MEASURED: returned BTC USDT/USDT/TRADING/not-skipped, current+historicalNULL; original private RISK_LISTING fence CLOSED/RISK_LISTING_REFRESH/seq10. Native parsed valid but no owned publication while Hubactive; original guard correctly refused beforeGR1. CLAIM E11/e11_takeover/win-naji TESTONLY move SAME genuinefetch_instrument_risk BEFOREHub.start, actualmeteredRTT staysafterread; originalSourcealreadybound before runtimeyield as118c preflight. No source/CAS/guard/filter/default/time/oracle changes; before/remedy packet risk-read-order-remedy-v1. Existing22distinctARM+profile31 retained/no replay. Nextstatics/inverse/currentPG/frozenexact1 AFTERClaudeexclusive release; healthyGR1/foreignRuntime lifetime/defaultfactory/finalClock/ENTRY/full5/6OPEN.')
text=text[:old.start()]+now+text[old.end():]
lines=text.splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('- E11:'):
        lines[i]='- E11: التشخيص الفعلي أثبت صحة فلاتر BTC وفشل نشرها أثناء تدفق السوق. يجري تصحيح ترتيب الجلب الأصلي قبل تشغيل التدفق؛ GENESIS والقبول الكامل باقيان، مع حفظ نجاح Profile٣١ و٢٢ حالة دون إعادة.\n'
    if line.startswith('| P5 MV20 native PAPER profile DATA |'):
        lines[i]='| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 | Actual90e cleanARMdiagRED1: returnedBTCvalid/current+historicalNULL/RISK_LISTINGCLOSEDseq10. TESTONLY initialriskread-beforeHub claimed; product/guard0. Statics/inverse/currentPG thennative1 AFTERClaude release; prior22+profile31PASS retained. HealthyGR1/fullfactory/5/6OPEN. |\n'
hf.write_bytes(''.join(lines).encode('utf-8'))
git('diff','--check');git('add','--','docs/HANDOFF.md');git('commit','-m','Record measured risk publication refusal and claim initial read ordering')
claim=git('rev-parse','HEAD').decode().strip();git('push','origin','codex/p5-native-paper-issuer')
save('CLAIM_COMMIT.json',{'head':claim,'source_and_test':'EXACT90e','precode_sha256':sha((Q/'PRECODE_CLAIM.json').read_bytes())})
text=before.decode('utf-8')
read='''                            returned_listing = await source._bundle.market.fetch_instrument_risk(
                                ContractVenue.USD_M
                            )
'''
assert text.count(read)==1
text=text.replace(read,'')
anchor='''                            assert calibrated.usable_for_signing
'''
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'''                            # Complete the genuine initial filter read before
                            # competing Hub producers; original CAS stays strict.
'''+read)
text=text.replace('''                            # These distinct original prerequisites are not created
                            # by normal hub listing or clock calibration alone.
''','''                            # The genuine measured RTT remains separate from both
                            # initial filter reading and clock calibration.
''')
(W/P).write_bytes(text.encode('utf-8'))
save('EDIT_CHECKPOINT.json',{'claim':claim,'status':'WIP_TESTONLY_ORDER_REMEDY_STATICS_UNRUN','test_sha256':sha((W/P).read_bytes())})
print(json.dumps({'claim':claim,'path':str(Q),'test':'WIP original risk fetch moved before Hub.start; original RTT slot retained'},indent=2))
