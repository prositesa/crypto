from pathlib import Path
import ast
import hashlib
import json
import re
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'genuine-genesis-positive-v1'/'risk-listing-failure-diagnostic-v1'
P='tests/unit/service/test_native_paper_fresh_bootstrap.py'
NAME='test_genuine_wire_fresh_flat_gr1_precedes_original_risk_and_seeds_one_pool'
BASE='ba5f48129be48082faf68f4046a74893076edeee'
def git(*args): return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
def sha(raw): return hashlib.sha256(raw).hexdigest()
def save(name,value): (Q/name).write_text(json.dumps(value,indent=2),encoding='utf-8')

assert not git('diff','--','src')
claim=json.loads((Q/'CLAIM_COMMIT.json').read_text(encoding='utf-8'))['head']
assert git('rev-parse','HEAD').decode().strip()==claim
old=ast.parse((Q/'ORIGINAL_test.py').read_text(encoding='utf-8'))
new=ast.parse((W/P).read_text(encoding='utf-8'))
assert not next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name==NAME).decorator_list
oldimports={ast.dump(n,include_attributes=False) for n in old.body if isinstance(n,(ast.Import,ast.ImportFrom))}
helpers={'_risk_listing_fields','_risk_listing_failure_diagnostic','_note_risk_listing_refusal'}
class Inverse(ast.NodeTransformer):
    def visit_With(self,node):
        if len(node.items)==1 and isinstance(node.items[0].context_expr,ast.Call) and isinstance(node.items[0].context_expr.func,ast.Name) and node.items[0].context_expr.func.id=='_note_risk_listing_refusal':
            assert len(node.body)==1
            return self.visit(node.body[0])
        return self.generic_visit(node)
    def visit_Assign(self,node):
        if len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id=='returned_listing':
            assert isinstance(node.value,ast.Await) and isinstance(node.value.value,ast.Call) and isinstance(node.value.value.func,ast.Attribute) and node.value.value.func.attr=='fetch_instrument_risk'
            return ast.Expr(value=node.value)
        return self.generic_visit(node)
restored=Inverse().visit(new)
restored.body=[n for n in restored.body if not (isinstance(n,ast.FunctionDef) and n.name in helpers) and not (isinstance(n,(ast.Import,ast.ImportFrom)) and ast.dump(n,include_attributes=False) not in oldimports)]
restored.body[0]=old.body[0]
assert ast.dump(restored,include_attributes=False)==ast.dump(old,include_attributes=False),'WHOLE MODULE INVERSE FAILED'
for node in ast.walk(ast.parse((W/P).read_text(encoding='utf-8'))):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
        assert 'request' not in [s.strip() for s in ast.literal_eval(node.args[0]).split(',')]
assert git('diff','--name-only',BASE,'--','src').decode()==''
proof={
 'status':'TESTONLY_FAILURE_DIAGNOSTIC_SOURCE_STATIC_PREPARED_NATIVE_UNRUN',
 'base_actual_failed_source':BASE,'claim':claim,'selector':P+'::'+NAME,
 'test_sha256':sha((W/P).read_bytes()),
 'wholemodule_inverse':'EXACT ba5 after removing only 3 diagnostic helpers/new imports, unwrapping observer context, restoring discarded fetch result and historical docstring',
 'product':'ALLsrc byteexact ba5; no runtime/guard/CAS/codec/facts change',
 'original_case':'All setup/actual operations/functional waits/oracles/cleanup/monitor unchanged. Same single case invokes real profile once; no rerun22/profile31.',
 'observation':'Only upon original PaperConfigurationUnavailable, read original returned/historical/current BTC margin_asset/quote_asset/status_raw plus returned skipped-symbol membership and private same-segment RISK_LISTING closed/sequence/cause. Original error.add_note then bare raise SAME refusal; no values supplied to product.',
 'limits':'Sequential failure-only observation, not simultaneous root proof or performance acceptance. No native cause inferred until actual diagnostic. HealthyGR1 stillOPEN.',
 'statics':'Ruff/check+format/mypy changedmodule1 GREEN; no target imports/native run',
 'preparatory_failures':'Ruff initially rejected nested diagnostic complexity/long line then formatting. Extracted bounded helper functions with no noqa/rule change; final whole inverse exact. No native performed during preparation.',
 'original_native_receipt_sha256':sha((Q/'ORIGINAL_NATIVE_RECEIPT.json').read_bytes()),
}
save('SOURCE_PROOF.json',proof)
hf=W/'docs/HANDOFF.md';raw=hf.read_bytes();text=raw.decode('utf-8')
oldnow=re.search(r'^E11 SAME149 actual GENESIS1 ba5.*?(?=\r?\n\r?\n)',text,re.M|re.S);assert oldnow
now=('E11 SAME149 actual GENESIS1 ba5 clean nativeARM RED1/0PASS BEFORE GR1: PAPER_PROFILE_FUNDED_USDM_FILTERS_UNAVAILABLE. TESTONLY failure diagnostic PREPARED/static1GREEN, causeUNMEASURED: actual returned/historical/current BTC margin+quote+status and private RISK_LISTING closed/sequence/cause; original exception add_note+bare raise SAME refusal. Wholemoduleinverse EXACT ba5 except3helpers/imports/context/fetchresult retention/docstring; ALLsrc byteexact, original case/waits/oracles/cleanup unchanged. Source evidence genuine-genesis-positive-v1/risk-listing-failure-diagnostic-v1/SOURCE_PROOF.json. NextcurrentdefaultPG then Rootofficial exact1diagnostic; no guessed filters/default/CAS/ordering remedy. Existing22distinctARM andprofile31 retained/no replay. HealthyGR1/lifetime/current/ENTRY/default/fullfactory/integratedreview/full5/6 remainOPEN. E11/e11_takeover/win-naji SAME149; Rootfinalclock/bridge disjoint.')
text=text[:oldnow.start()]+now+text[oldnow.end():]
text=text.replace('TESTONLY failure diagnostic claimed; actual returned/current/historical BTC+RISK_LISTING fence cause unmeasured.', 'TESTONLY failure diagnostic PREPARED/static1GREEN/wholeinverseexact; actual returned/current/historical BTC+RISK_LISTING fence cause unmeasured.')
hf.write_bytes(text.encode('utf-8'))
git('diff','--check');git('add','--',P,'docs/HANDOFF.md')
git('commit','-m','Observe actual native risk listing publication on genesis profile refusal')
head=git('rev-parse','HEAD').decode().strip();assert not git('status','--porcelain')
assert git('diff','--name-only',claim,head).decode().splitlines()==['docs/HANDOFF.md',P]
commit={'head':head,'test_sha256':proof['test_sha256'],'selector':proof['selector'],'source_proof_sha256':sha((Q/'SOURCE_PROOF.json').read_bytes()),'native':'UNRUN_DIAGNOSTIC1','status':'CLEAN_FROZEN_SOURCE_STATIC_ONLY'}
save('SOURCE_COMMIT.json',commit)
git('push','origin','codex/p5-native-paper-issuer')
print(json.dumps(commit,indent=2))
