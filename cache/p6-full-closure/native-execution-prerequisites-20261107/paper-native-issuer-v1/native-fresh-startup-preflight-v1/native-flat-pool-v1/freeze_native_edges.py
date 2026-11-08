from pathlib import Path
import ast
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
ROOT=Path(__file__).parent;Q=ROOT/'financial-edge-controls-v1'
P='tests/unit/sim/test_native_allocation.py'
BASE='932c6c6545c452ddb660ea239b7642511db15a7c'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
def sha(raw):return hashlib.sha256(raw).hexdigest()
def dump(n):return ast.dump(n,include_attributes=False)
def save(name,value):(Q/name).write_text(json.dumps(value,indent=2),encoding='utf-8')
claim=json.loads((Q/'CLAIM_COMMIT.json').read_text(encoding='utf-8'))['head']
assert git('rev-parse','HEAD').decode().strip()==claim and not git('diff','--','src')
old=ast.parse((Q/'ORIGINAL_test.py').read_text(encoding='utf-8'));raw=(W/P).read_bytes();new=ast.parse(raw.decode('utf-8'))
draft=ast.parse((Q/'ORIGINAL_DRAFT.py').read_text(encoding='utf-8'))
added={n.name:n for n in draft.body if isinstance(n,ast.FunctionDef)}
newnodes={n.name:n for n in new.body if isinstance(n,ast.FunctionDef)}
for name,node in added.items():assert dump(node)==dump(newnodes[name])
restored=ast.Module(body=[n for n in new.body if not (isinstance(n,ast.FunctionDef) and n.name in added) and not (isinstance(n,ast.ImportFrom) and n.module=='fractions')],type_ignores=new.type_ignores)
assert dump(restored)==dump(old),'OLD WHOLEMODULE INVERSE FAILED'
oldtests=[n for n in old.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
assert len(oldtests)==6
oldcases=0
for node in oldtests:
    count=1
    for decorator in node.decorator_list:
        count*=len(ast.literal_eval(decorator.args[1]))
    oldcases+=count
assert oldcases==8
cases=[]
for name,node in added.items():
    count=1
    for decorator in node.decorator_list:
        assert isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and decorator.func.attr=='parametrize'
        params=ast.literal_eval(decorator.args[0]);assert 'request' not in [p.strip() for p in params.split(',')]
        count*=len(ast.literal_eval(decorator.args[1]))
    cases.append({'selector':P+'::'+name,'cases':count})
assert sum(c['cases'] for c in cases)==5
assert git('diff','--name-only',BASE,'--','src').decode()==''
assert git('diff','201c02504eb95fd88b16a7715120713a1aed4e35','--','tests/unit/service/test_native_paper_fresh_bootstrap.py').decode()==''
proof={
 'status':'TESTONLY_ADDITIONAL_FINANCIAL_EDGE5_SOURCE_STATIC_ONLY_NATIVE_UNRUN',
 'base':BASE,'claim':claim,'test_sha256':sha(raw),'selectors':cases,
 'inverse':'WHOLE original module ASTexact after removing ONLY4newfunctionnodes+Fractionimport. All original6 testfunctions/8 passed cases plus helper/import/assertion nodes exact. New4nodes exact ignored prepared draft AST; bankruptcy parameter gives5cases.',
 'product':'ALLsrc byteexact201/932c; genuineGENESISwholemodule byteexact201, its separate exactnative1 remainsqueued/unrun.',
 'causal_coverage':[
  'Actual original VenueCore.funding applies one debit to native wallet/collateral while original executed principal remains unchanged; duplicate event refuses with complete export_state unchanged.',
  'Actual original computed liquidation boundary independently equals1010/11; actual closing fee boundary/80, original wallet equals initial plus realizedPnl minus both fees, principal fully released, negative flat debt retained.',
  'Actual original funding bankruptcy at mark100 retains exact -192.35 debt/wallet9797.7005, principal0 and selected10; original gap replay flag bothFalse/True and original capture/restore exact.',
  'Actual original outer funding_transaction caller failure after liquidation restores entire original/native export state including allocation and once-ID; same ID retry then applies exactly once.'
 ],
 'qualification':'Explicit synthetic profile/book DATA +original ManualClock. No native physical Source/funding history/clock/actor/authority, no performance or ENTRY claim. Actual target execution stillUNRUN.',
 'statics':'Ruff/check+format/mypy changedwholemodule1GREEN; literalselectors/paramname ASTpreflight, no target imports or native',
 'preparation':'One HF claim anchor capitalization assertion stopped before HF/source write; reread exact lowercase prior anchor then claimed/committed before test edits. Initial proof wrongly counted8 testfunctions instead of actual6 functions/8 parameterized cases; corrected to literal AST function+case count before commit. Draft formatting only normalized; no newproduct or guard change.',
 'retained':'Existing22distinct nativeARM andprofile31 bounded proofs unchanged/notreplayed. Original ba5/90e REDs remain. New5notcountedPASS.',
 'next':'CurrentdefaultPG/sourcefreeze; Rootintegrated review and officialONLYnew5 afterresource release; firstgenuineGR1 remains priority; lifetime/current/cancel/default/wholeacceptance OPEN',
}
save('SOURCE_PROOF.json',proof)
hf=W/'docs/HANDOFF.md';text=hf.read_text(encoding='utf-8')
needle='CLAIM SAMElease financial-edge TESTONLY5 controls in wholeowned test_native_allocation.py during nativeHOLD: fundingonce/principal, computedliquidationcost, bankruptcygap2/debt, outerrollback+sameIDretry. Product0, original8ASTretained; new5UNRUN. GENESIS201/native1 preserved; no Source authority or phaseupgrade.'
assert text.count(needle)==1
text=text.replace(needle,'SAMElease financial-edge TESTONLY5 PREPARED/static1GREEN duringnativeHOLD: fundingonce/principal, computedliquidationcost, bankruptcygap2/debt, outerrollback+sameIDretry. WHOLEoldmoduleASTinverseexact/original8passednodesheld, new4functionnodes/5casesUNRUN; product0/GenuineGENESISwholemodulebyteexact201. Evidence financial-edge-controls-v1/SOURCE_PROOF.json; currentPGnext then RootONLYnew5 afterresource release, no old8/22/profile31 replay. No Source/funding authority or phaseupgrade.')
text=text.replace('TESTONLYfinancialedge5 claimed/UNRUN duringnativeHOLD, original8held/product0.', 'TESTONLYfinancialedge5PREPARED/static1GREEN/UNRUN duringnativeHOLD, wholeoldASTexact/original8held/product0/currentPGnext.')
hf.write_text(text,encoding='utf-8');git('diff','--check');git('add','--',P,'docs/HANDOFF.md');git('commit','-m','Cover native flat funding liquidation debt and rollback invariants')
head=git('rev-parse','HEAD').decode().strip();assert not git('status','--porcelain')
assert git('diff','--name-only',claim,head).decode().splitlines()==['docs/HANDOFF.md',P]
commit={'head':head,'test_sha256':proof['test_sha256'],'source_proof_sha256':sha((Q/'SOURCE_PROOF.json').read_bytes()),'selectors':cases,'status':'CLEAN_FROZEN_STATIC_ONLY_NEW5_NATIVE_UNRUN'}
save('SOURCE_COMMIT.json',commit);git('push','origin','codex/p5-native-paper-issuer');print(json.dumps(commit,indent=2))
