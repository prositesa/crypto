from pathlib import Path
import ast
import hashlib
import json
import subprocess
import re

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'genuine-genesis-positive-v1'
BASE='f70ad566a01aa0fe693a8def75c41e450220dc97'
P='tests/unit/service/test_native_paper_fresh_bootstrap.py'
NAME='test_genuine_wire_fresh_flat_gr1_precedes_original_risk_and_seeds_one_pool'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
assert git('rev-parse','HEAD').decode().strip()==BASE
assert not git('diff','--','src')
before=(Q/'ORIGINAL_test_native_paper_fresh_bootstrap.py').read_bytes()
after=(W/P).read_bytes();old=ast.parse(before.decode('utf-8'));new=ast.parse(after.decode('utf-8'))
old_fn=next(n for n in old.body if isinstance(n,ast.FunctionDef))
new_fn=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name==old_fn.name)
assert ast.dump(old_fn,include_attributes=False)==ast.dump(new_fn,include_attributes=False)
target=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name==NAME)
assert not target.decorator_list
for node in ast.walk(new):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
        assert 'request' not in [s.strip() for s in ast.literal_eval(node.args[0]).split(',')]
proof={'status':'SOURCE_PREPARED_TESTONLY_FIRST_GENUINE_GENESIS_POSITIVE_UNRUN',
       'base':BASE,'selector':P+'::'+NAME,'test_sha256':hashlib.sha256(after).hexdigest(),
       'product':'ALLsrc exact940/a48 union; no product or passed22-body delta',
       'original_negative':'Wholefunction ASTexact; actual22 scope retained/not replayed',
       'actual_constructor_chain':'Actual SystemClock/Core+paperWriter/productionHTTPX2+WS publicSource; originalcalibrate_adapter BEFOREHub.start; actual ownedfetch_instrument_risk +MeteredRest.fetch_server_time; genuine funding pair; originalCoreloan/native profile/source; originalonceopenRuntime',
       'operation_order':'Twofixed originalCodeObjects only: real Repo.commit PY_RETURN(PaperSaved) before original initialize_native_risk PY_START. Second genuine public start occurs while SAME observer remains active; no extra commit/init allowed. Unconditional local-monitor cleanup.',
       'oracles':'ActualemptySQL before construction; same actualWriter/history/latest saved; one original10000pool; zero posted/pending/flows/fees; unset selectedleverage; UNRESTORED/noS9/noVirtualAccount/ACTIVE/guard; actual physicalreap before borrowedStore disposal',
       'fixture':'Only peer synthetic markperiod/rates/emission controlled; captured real exchangeInfofields intact, no installedClock samples/Root/actor/READY/price donation. Freshness/deadlines/budgets unchanged except existing explicit functional30s settings shared with actualCore rows.',
       'statics':'Ruff/check+format andmypy changedwholemodule GREEN1; no import/collection/native run used',
       'open':'Firstpositive UNRUN; actual cancel/close/generation/foreign-source/FULL controls stillOPEN. RootfinalClock/market/ENTRY/default/sourceintegratedreview/fullgates/main/deploy/whole5/6OPEN'}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
hf=W/'docs/HANDOFF.md';raw=hf.read_bytes();(Q/'HANDOFF_BEFORE.bin').write_bytes(raw)
text=raw.decode('utf-8');oldnow=re.search(r'^E11 SAME149 ACTUAL boundednativeARM22distinct.*?(?=\r?\n\r?\n)',text,re.M|re.S);assert oldnow
now=('E11 SAME149 FIRST genuineGENESISpositive test AUTHORED/UNRUN (product0): existingactualCore/paperWriter+SystemClock andproductionHTTPX2/WS Source; originalcalibrate_adapter-beforeHub, realownedriskListing read andmeteredRTT beforeclosed profile/financialSource; originalRuntime onceopen ->actualSource/ownedVenueGENESIS ->unchangedRisk. TwofixedoriginalCodeObjects observe committedPaperSaved PY_RETURN BEFOREoriginalRiskInit PY_START; SAMEobserver coverssecondstartnoextraeffect, localmonitorfinallyrestores. ActualemptySQL/sameWriter/realhistory/one10000seedpool/postedpending0/unsetleverage/UNRESTOREDnoS9/actualreap oracles. Onlypeer syntheticperiod/rates/frameemission controlled; no fakeRoot/clock samples/actor/READY/currentness or financialdefault. Oneexistingnegative WHOLEfunctionASTexact; Ruff/format/mypywholemodule1GREEN. Source/genuine-genesis-positive-v1/SOURCE_PROOF.json/selector/hash records firstactualpositiveUNRUN; nextcurrentdefaultPG+Rootsourcepreflight/exactnative1 resource turn. ActualboundedARM22distinctPASSevidence retained(no replay), profileARM31 boundedretained, previousboth REDfixtures saved. Suppliera48 productexacte01 realfundingwire21bounded accepted. E11 Runtime/FinancialSource untouched, Rootowns finalactualPAPERClock/market/ENTRY/descriptor bridge ondisjointbranch. Newcurrent/cancel/FULL/foreignownerSourcecontrols andSourceintegratedreview/currentaffectedarchitecture+H1-H5/fullgates/main/deploy/whole5/6OPEN; no freshfinancialuserdecision.')
text=text[:oldnow.start()]+now+text[oldnow.end():]
lines=text.splitlines(keepends=True);idx=[i for i,s in enumerate(lines) if s.startswith('| P5 MV20 native PAPER profile DATA |')];assert len(idx)==1
nl='\r\n' if b'\r\n' in raw else '\n'
lines[idx[0]]=('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 | New genuineGENESISpositive1 AUTHORED/UNRUN/static1GREEN/product0; existingnegative ASTexact. NextcurrentPG+exactnative1. Actual22distinctARM+profile31 bounded retained/no replay. Realwire/Core/Clock/riskListing/RTT/onepool/commit-beforeRisk; nofakefacts. Rootfinalclock/ENTRYdisjoint; review/currentlifetimecontrols/fullfactory/whole5/6OPEN. |'+nl)
hf.write_bytes(''.join(lines).encode('utf-8'))
git('diff','--check');git('add','--',P,'docs/HANDOFF.md')
git('commit','-m','Prepare genuine native wire to fresh PAPER genesis startup control')
head=git('rev-parse','HEAD').decode().strip();assert not git('status','--porcelain')
assert git('diff','--name-only',BASE,head).decode().splitlines()==['docs/HANDOFF.md',P]
commit={'head':head,'source_proof_sha256':hashlib.sha256((Q/'SOURCE_PROOF.json').read_bytes()).hexdigest(),
        'selector':proof['selector'],'test_sha256':proof['test_sha256'],'status':'CLEAN_SOURCE_STATIC_ONLY_UNRUN1'}
(Q/'SOURCE_COMMIT.json').write_text(json.dumps(commit,indent=2),encoding='utf-8')
git('push','origin','codex/p5-native-paper-issuer');print(json.dumps(commit,indent=2))
