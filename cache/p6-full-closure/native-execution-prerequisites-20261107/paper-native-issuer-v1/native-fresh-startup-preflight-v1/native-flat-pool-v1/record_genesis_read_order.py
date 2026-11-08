from pathlib import Path
import hashlib
import json
import re
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
ROOT=Path(__file__).parent
Q=ROOT/'genuine-genesis-positive-v1'/'risk-read-order-remedy-v1'
SOURCE='201c02504eb95fd88b16a7715120713a1aed4e35'
GH='C:/Program Files/GitHub CLI/gh.exe'
def run(args):return subprocess.run(args,cwd=W,check=True,capture_output=True).stdout
def git(*args):return run(['git',*args])
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(name,data):(Q/name).write_text(json.dumps(data,indent=2),encoding='utf-8')
current=git('rev-parse','HEAD').decode().strip()
assert current in (SOURCE,'932c6c6545c452ddb660ea239b7642511db15a7c') and not git('status','--porcelain')
pgpath=Q/'PG_RISK_ORDER_201C_RECEIPT.json';pg=json.loads(pgpath.read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head']==SOURCE
commit=json.loads((Q/'SOURCE_COMMIT.json').read_text(encoding='utf-8'))
if current==SOURCE:
    hf=W/'docs/HANDOFF.md';text=hf.read_text(encoding='utf-8')
    old=re.search(r'^E11 SAME149 MEASURED initial risk-read ordering.*?(?=\n\n)',text,re.M|re.S);assert old
    now=('E11 SAME149 initial risk-read ordering remedy source201c02504 CLEAN/PUSHED, currentDEFAULT PG GREEN168 STATIC/CLEAN/tool+inputs unchanged; original source/test/wholemoduleASTinverse qualification held. Exact SAME genuinefetch_instrument_risk occurs beforeHub.start afteractualcalibration; originalmeteredRTT remainsafterread/Hub/watch; allsrc byteexact90e/ba5, no guard/CAS/filter/default/timestamp/oracle change. Actual90e cleanARMdiagRED1/0PASS preserved: returnedBTCvalid but current+historicalNULL/privateRISK_LISTINGCLOSEDseq10 while Hubactive. Actualpost-remedyGENESIS1 remainsUNRUN, exactoriginalselector1 prepared/queued AFTERClaude7C resource release, no22/profile31 replay. Evidence genuine-genesis-positive-v1/risk-read-order-remedy-v1 SOURCE_PROOF+PG_RISK_ORDER_201C_RECEIPT+NATIVE1_PREPARED. This HF-only carrier doesnotupgrade staticPG to whole/nativeGREEN; executed201 retained separately. GenuineforeignRuntimeSource-retirement ignoredhelper staticGREEN/UNRUN readyforfirsthealthypositive, notproductfix. HealthyGR1/lifetime/current/cancel/finalPAPERClock/ENTRY/defaultfactory/wholegates/merge/deploy/full5/6 OPEN. E11/e11_takeover/win-naji SAME149.')
    text=text[:old.start()]+now+text[old.end():]
    text=text.replace('TESTONLY initialriskread-beforeHub remedy PREPARED/static1GREEN/product0/wholeASTinverseexact. CurrentPG thennative1 AFTERClaude release;', 'TESTONLY originalriskread-beforeHub source201/currentPG168GREEN STATIC/CLEAN/product0/wholeASTinverseexact. Native1UNRUN queuedAFTERClaude release;')
    hf.write_text(text,encoding='utf-8')
    git('diff','--check');git('add','--','docs/HANDOFF.md');git('commit','-m','Record qualified initial risk read ordering and queued native genesis scope')
carrier=git('rev-parse','HEAD').decode().strip();assert not git('status','--porcelain')
assert git('diff','--name-only',SOURCE,carrier).decode().splitlines()==['docs/HANDOFF.md']
assert git('diff',SOURCE,carrier,'--','src','tests').decode()==''
if current==SOURCE:
    git('push','origin','codex/p5-native-paper-issuer')
else:
    save('PR_IDENTITY_STOP.json',{'status':'PREPARATORY_IDENTITY_GUARD_STOPPED_BEFORE_PR_WRITE','observation':'Immediate post-push gh head equality assertion failed; exact returned value not retained. Subsequent independent ls-remote and gh actual head both equal current clean carrier932c; no product/native or PR write occurred before stop.','current':carrier})
before=json.loads(run([GH,'pr','view','149','--repo','prositesa/crypto','--json','headRefOid,isDraft,body']))
assert before['headRefOid']==carrier and before['isDraft']
save('PR149_BODY_BEFORE.json',before)
body=before['body']
old='The funding supplier\'s actual healthy HTTPX2/WebSocket/SystemClock pair is now qualified separately, including original calibration before hub start; real owned risk-listing and metered RTT prerequisites will feed the new positive.'
new='The funding supplier\'s actual healthy HTTPX2/WebSocket/SystemClock pair is qualified separately. The first genuine fresh-start case was then exercised: ba5 and the bounded90e diagnostic both refused before GR1. The actual parser returned valid BTC USDT/USDT/TRADING, but current and historical native rows were absent and the private RISK_LISTING refresh fence remained closed while the Hub was active. The original strict native publication guard is preserved.'
assert body.count(old)==1;body=body.replace(old,new)
addition=('\nCurrent test-only remedy source201c02504 completes the SAME original risk-listing HTTP read after real calibration and BEFORE Hub.start. The separate measured RTT stays after the read in its original slot. A whole-module AST inverse proves that only this assignment order and comments changed; every product byte, original timestamp, guard, oracle and cleanup is retained. Ruff/format/mypy pass, and the current default static pregate is GREEN over168 affected paths with unchanged source/tool/inputs. The actual post-remedy ONE genuine-GR1 case remains UNRUN and queued after Claude\'s exclusive resource turn. The earlier native22 and profile31 are not replayed. This is no healthy GR1, native/default performance or whole-phase acceptance. Evidence: native-flat-pool-v1/genuine-genesis-positive-v1/risk-read-order-remedy-v1/.\n')
assert 'Current test-only remedy source201c02504' not in body
body+=addition
bodypath=ROOT/'PR149_ORDER_BODY.txt';bodypath.write_bytes(body.encode('utf-8'))
run([GH,'pr','edit','149','--repo','prositesa/crypto','--body-file',str(bodypath)])
after=json.loads(run([GH,'pr','view','149','--repo','prositesa/crypto','--json','headRefOid,isDraft,body']))
assert after['headRefOid']==carrier and after['isDraft']
assert after['body'].replace('\r\n','\n')==bodypath.read_bytes().decode('utf-8').replace('\r\n','\n')
job={'status':'CURRENT_DEFAULT_PG_GREEN_ON_EXACT_SOURCE_NATIVE1_UNRUN_RESOURCE_HOLD',
 'source':SOURCE,'result_only_carrier':carrier,'label':'ROOT-GENESIS1-ORDER201C-ARM','leg':'A','pytest_args':['-x',commit['selector']],'cases':1,
 'test_sha256':commit['test_sha256'],'source_proof_sha256':commit['source_proof_sha256'],'pregate_sha256':sha(pgpath.read_bytes()),
 'all_owner_affected_command':pg['printed_affected_command'],
 'carrier_qualification':'ONLYdocs/HANDOFF.md difference from executed201; ALLsrc/tests exact. PG executed201 only, not falsely claimed wholeidentity oncarrier.',
 'scope':'One original genuine freshGR1 case after measured initialriskread order; no22/profile31 replay',
 'resource':'Root official isolatedsnapshot only AFTER Claude7C release; author native0'}
save('NATIVE1_PREPARED.json',job)
record={'executed_static_source':SOURCE,'carrier':carrier,'changes':['docs/HANDOFF.md'],'source_and_tests':'Byteexact201','pregate_sha256':sha(pgpath.read_bytes()),'job_sha256':sha((Q/'NATIVE1_PREPARED.json').read_bytes()),'pr149_utf8_body_sha256':sha(bodypath.read_bytes()),'pr149_head_verified':after['headRefOid'],'draft':after['isDraft'],'native':'UNRUN_POST_ORDERING_ONE_RESOURCE_HOLD'}
save('RESULT_CARRIER.json',record);print(json.dumps(record,indent=2))
