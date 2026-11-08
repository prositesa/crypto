from pathlib import Path
import ast
import hashlib
import json
import re
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'genuine-genesis-positive-v1'/'risk-read-order-remedy-v1'
P='tests/unit/service/test_native_paper_fresh_bootstrap.py'
NAME='test_genuine_wire_fresh_flat_gr1_precedes_original_risk_and_seeds_one_pool'
BASE='90e0971a77003573e198b62c915b1ba32602a72a'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(name,value):(Q/name).write_text(json.dumps(value,indent=2),encoding='utf-8')
claim=json.loads((Q/'CLAIM_COMMIT.json').read_text(encoding='utf-8'))['head']
assert git('rev-parse','HEAD').decode().strip()==claim and not git('diff','--','src')
old=ast.parse((Q/'ORIGINAL_test.py').read_text(encoding='utf-8'))
raw=(W/P).read_bytes();new=ast.parse(raw.decode('utf-8'))
class Inverse(ast.NodeTransformer):
    count=0
    def visit_Try(self,node):
        matches=[n for n in node.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='returned_listing']
        if matches:
            assert len(matches)==1
            row=matches[0]
            assert isinstance(row.value,ast.Await) and isinstance(row.value.value,ast.Call) and isinstance(row.value.value.func,ast.Attribute) and row.value.value.func.attr=='fetch_instrument_risk'
            node.body.remove(row)
            index=next(i for i,n in enumerate(node.body) if isinstance(n,ast.Expr) and isinstance(n.value,ast.Await) and isinstance(n.value.value,ast.Call) and isinstance(n.value.value.func,ast.Attribute) and n.value.value.func.attr=='fetch_server_time')
            node.body.insert(index,row);self.count+=1
        return self.generic_visit(node)
inverse=Inverse();restored=inverse.visit(new)
assert inverse.count==1 and ast.dump(restored,include_attributes=False)==ast.dump(old,include_attributes=False),'WHOLE MODULE ORDER INVERSE FAILED'
assert git('diff','--name-only',BASE,'--','src').decode()==''
test=ast.parse(raw.decode('utf-8'))
target=next(n for n in test.body if isinstance(n,ast.FunctionDef) and n.name==NAME);assert not target.decorator_list
for node in ast.walk(test):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
        assert 'request' not in [s.strip() for s in ast.literal_eval(node.args[0]).split(',')]
proof={
 'status':'MEASURED_TEST_INITIAL_READ_ORDER_REMEDY_SOURCE_STATIC_ONLY_NATIVE1_UNRUN',
 'base':BASE,'claim':claim,'selector':P+'::'+NAME,'test_sha256':sha(raw),
 'measured_original':'Actual ARM3.14.8 90e cleanRED1/0PASS: parserreturned BTC USDT/USDT/TRADING, notskipped; current+historical NULL, private RISK_LISTING fence CLOSED/RISK_LISTING_REFRESH/seq10. No GR1/Riskinit occurred.',
 'cause':'Original read succeeds as DATA but original publication can return STALE when competing Hub publication replaces its captured wholeRoot; no owned row available under original current filter guard.',
 'remedy':'Move EXACT SAME actual fetch_instrument_risk assignment before Hub.start, after original real calibration. Keep actual meteredRest.fetch_server_time in original position after Hub.start/watch, thus after riskread. Original Source binding already complete before actual runtimeyield.',
 'inverse':'WHOLE module AST EXACT90e after moving ONLY that one original assignment back to its previous position. Comments only additionally changed. All original assertions/arguments/operational bodies/exception observer/cleanup byte-equivalent AST.',
 'product':'ALLsrc byteexact90e/ba5. No filter/default/CAS/Source/clock/fee/math guard edits; original parsed as_of and HOST_UTC_UNMAPPED remain; actual current private closures still checked.',
 'checks':'Ruff/check+format/mypy wholemodule1 GREEN; literal selector/reservedparam AST verified without target import/native',
 'retained':'Original ba5RED and90e diagnosticRED preserved; original22distinctARM/profile31 passes retained/not replayed',
 'lesson':'Existing initial whole-root probe/producer prerequisite and fixture-upstream rules apply. Parsed read success alone is not owned native publication; no new defect class/AGENTS number introduced.',
 'open':'Actual post-ordering GENESIS1 UNRUN. Required foreignRuntime lifetime/currentness/cancel/source integratedreview/defaultproduction caller same order/financial ENTRY/fullphase remainOPEN. Root alone native/resource dispatch after Claude release.',
 'diagnostic_receipt_sha256':sha((Q/'NATIVE_DIAG_RECEIPT.json').read_bytes()),
 'diagnostic_raw_sha256':sha((Q/'NATIVE_DIAG.log').read_bytes()),
}
save('SOURCE_PROOF.json',proof)
hf=W/'docs/HANDOFF.md';text=hf.read_text(encoding='utf-8')
oldnow=re.search(r'^E11 SAME149 actual GENESIS90e.*?(?=\n\n)',text,re.M|re.S);assert oldnow
now=('E11 SAME149 MEASURED initial risk-read ordering remedy PREPARED/static1GREEN/product0: exact SAME genuinefetch_instrument_risk now beforeHub.start afteroriginalcalibration; originalmeteredRTT remainsafterread/Hub/watch. Sourcebinding alreadyactualbeforeyield; wholemoduleASTinverseEXACT90e after restoringONLYoneassignment order, allcaseguards/oracles/cleanup/diagnosticunchanged. Actual90e cleanARMdiagRED1/0PASS retained: returnedBTCvalid, current+historicalNULL/RISK_LISTINGCLOSEDseq10; parsed success wasnotownedpublication understrictRootCAS. Evidence genuine-genesis-positive-v1/risk-read-order-remedy-v1/SOURCE_PROOF.json. NextcurrentdefaultPG/sourcefreeze/Rootofficial oneoriginalpositive AFTERClaude resource release; nativeHOLD. Existing22distinctARM+profile31 retained/noreplay. HealthyGR1, genuineforeignRuntimeSource-retirement control, lifetime/current/cancel, finalRootPAPERClock/ENTRY/defaultfactory/full5/6OPEN. E11/e11_takeover/win-naji SAME149.')
text=text[:oldnow.start()]+now+text[oldnow.end():]
text=text.replace('TESTONLY initialriskread-beforeHub claimed; product/guard0. Statics/inverse/currentPG thennative1 AFTERClaude release;', 'TESTONLY initialriskread-beforeHub remedy PREPARED/static1GREEN/product0/wholeASTinverseexact. CurrentPG thennative1 AFTERClaude release;')
hf.write_text(text,encoding='utf-8')
git('diff','--check');git('add','--',P,'docs/HANDOFF.md');git('commit','-m','Complete genuine initial risk filter read before competing hub producers')
head=git('rev-parse','HEAD').decode().strip();assert not git('status','--porcelain')
assert git('diff','--name-only',claim,head).decode().splitlines()==['docs/HANDOFF.md',P]
commit={'head':head,'test_sha256':proof['test_sha256'],'source_proof_sha256':sha((Q/'SOURCE_PROOF.json').read_bytes()),'selector':proof['selector'],'status':'CLEAN_FROZEN_STATIC_ONLY_NATIVE1_UNRUN'}
save('SOURCE_COMMIT.json',commit);git('push','origin','codex/p5-native-paper-issuer');print(json.dumps(commit,indent=2))
