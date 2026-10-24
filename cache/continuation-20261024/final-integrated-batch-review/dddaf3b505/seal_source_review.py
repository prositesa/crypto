"""One integrated read-only source review, no project imports or native executions."""
from __future__ import annotations
import ast
import copy
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
CACHE=ROOT/'.cache/continuation-20261024'
HERE=Path(__file__).parent
CURRENT=ROOT/'.claude/worktrees/codex-phase4-integration'
A70=CACHE/'linux-archives/P4-INTEGRATED-A70/source'
R5=CACHE/'kr12-implementation/api-r5/source'
H4=CACHE/'h4-execution'
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path): return json.loads(path.read_text(encoding='utf-8'))
def norm(node): return ast.dump(node,include_attributes=False)
def parse(root,rel): return ast.parse((root/rel).read_text(encoding='utf-8'))
def functions(tree):
    out={}
    def walk(body,prefix=''):
        for n in body:
            if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                key=f'{prefix}.{n.name}' if prefix else n.name
                out[key]=n
                if isinstance(n,ast.ClassDef): walk(n.body,key)
    walk(tree.body)
    return out
def pins(rel): return {'path':rel,'sha256':sha(CURRENT/rel)}

prefixes={
 'src/trader/adapters/binance/budget.py':'fa6773b0',
 'src/trader/admin/ctl/risk_wiring.py':'8cd551c7',
 'tests/unit/ctl/test_risk_command.py':'43662bd0',
 'tests/unit/ctl/risk_support.py':'7e9edbee',
 'tests/unit/binance_read/test_budget.py':'b68bf5d8',
}
for rel,prefix in prefixes.items(): assert sha(CURRENT/rel).startswith(prefix),(rel,sha(CURRENT/rel))

budget='src/trader/adapters/binance/budget.py'
old=parse(A70,budget)
new=parse(CURRENT,budget)
old_defs,new_defs=functions(old),functions(new)
changed_budget=sorted(k for k in old_defs if norm(old_defs[k])!=norm(new_defs[k]))
assert set(changed_budget)=={'Ticket','WeightBudget','WeightBudget.__init__','WeightBudget.admit','WeightBudget.refund'},changed_budget
rev=copy.deepcopy(new)
rev.body=[n for n in rev.body if not isinstance(n,ast.ClassDef) or n.name not in {'_RefundMark','_RefundReceipt'}]
for n in rev.body:
    if isinstance(n,ast.ImportFrom) and n.module=='dataclasses': n.names=[a for a in n.names if a.name!='field']
    if isinstance(n,ast.ClassDef) and n.name=='Ticket':
        n.body=[s for s in n.body if not isinstance(s,ast.AnnAssign) or ast.unparse(s.target)!='_refund']
    if isinstance(n,ast.ClassDef) and n.name=='WeightBudget':
        n.body=[s for s in n.body if not isinstance(s,ast.FunctionDef) or s.name!='lifetime_charged_weight']
        for f in n.body:
            if not isinstance(f,ast.FunctionDef): continue
            if f.name=='__init__':
                f.body=[s for s in f.body if not isinstance(s,ast.Assign) or ast.unparse(s.targets[0]) not in {'self._lifetime_owner','self._lifetime_charged_weight'}]
            elif f.name=='admit':
                for s in f.body:
                    if isinstance(s,ast.Assign) and ast.unparse(s.targets[0])=='ticket':
                        s.value.keywords=[kw for kw in s.value.keywords if kw.arg!='_refund']
                f.body=[s for s in f.body if not isinstance(s,ast.AugAssign) or ast.unparse(s.target)!='self._lifetime_charged_weight']
            elif f.name=='refund':
                assert isinstance(f.body[1],ast.Assign) and ast.unparse(f.body[1].targets[0])=='receipt'
                assert isinstance(f.body[2],ast.If)
                del f.body[1:3]
assert norm(rev)==norm(old),'budget reversible exact old quota/window API proof failed'

wiring='src/trader/admin/ctl/risk_wiring.py'
wo,wn=parse(A70,wiring),parse(CURRENT,wiring)
od,nd=functions(wo),functions(wn)
changed_wiring=sorted(k for k in od if norm(od[k])!=norm(nd[k]))
assert set(changed_wiring)=={'_bootstrap_market','R12CheckWiring','R12CheckWiring.check','R12CheckWiring._preview'},changed_wiring
assert set(nd)-set(od)=={'_corrected_public_now'}
check=nd['R12CheckWiring.check']
assert len(check.body)==2 and isinstance(check.body[0],ast.AsyncWith) and isinstance(check.body[1],ast.Return)
assert ast.unparse(check.body[1].value)=='replace(result, used_request_weight=pool.lifetime_charged_weight)'
scope=check.body[0]
tryblock=scope.body[-1]
assert isinstance(tryblock,ast.Try) and len(tryblock.finalbody)==1
assert ast.unparse(tryblock.finalbody[0])=='await hub.stop()'
assert isinstance(tryblock.body[-1],ast.Assign) and ast.unparse(tryblock.body[-1].targets[0])=='result'
assert not tryblock.handlers and not tryblock.orelse
helper=nd['_corrected_public_now']
assert ast.unparse(helper.body[-2])=='await runtime.clock_bundle.service.refresh_once()'
assert ast.unparse(helper.body[-1])=='return inputs.now()'
assert len([n for n in ast.walk(wn) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_corrected_public_now'])==3

# Budget tests retain all original function/class oracles; new independent tests append only.
testbudget='tests/unit/binance_read/test_budget.py'
bt_old,bt_new=functions(parse(A70,testbudget)),functions(parse(CURRENT,testbudget))
assert all(norm(bt_new[k])==norm(v) for k,v in bt_old.items())
new_budget_functions=sorted(set(bt_new)-set(bt_old))
assert len(new_budget_functions)==6

# Rebind financial source13 and guard/scope obligations without re-executing source/tests.
impact=read(CACHE/'kr12-implementation/h4-impact-inventory/inventory-frozen13-r5.json')
domain13=[
 'src/trader/risk/inputs.py','src/trader/risk/settlement.py',
 'src/trader_domain/risk_aggregate.py','src/trader_domain/risk_book.py',
 'src/trader_domain/risk_evaluate.py','src/trader_domain/risk_inputs.py',
 'src/trader_domain/risk_state.py','src/trader_domain/risk_verify.py',
 'tests/unit/risk/test_engine_gate_properties.py','tests/unit/risk/test_engine_limit_properties.py',
 'tests/unit/risk/test_kr12_aggregate.py','tests/unit/risk/test_kr12_composition.py',
 'tests/unit/risk/test_risk_math_properties.py']
assert all(sha(CURRENT/p)==sha(R5/p)==sha(A70/p) for p in domain13)
indep=read(H4/'bundles/INDEP02-NATIVE-MAPPING-V2/catalogue.json')['mutations'][0]
protected=indep['protected_oracle_and_manifest_whole_file_sha256']
assert len(protected)==18 and all(sha(CURRENT/p)==h for p,h in protected.items())
scope_paths=[
 'tests/architecture/rules/scope.py','tests/architecture/rules/contracts.py',
 'tests/architecture/rules/sources.py','tests/architecture/test_tripwires.py',
 'tests/architecture/test_ctl_risk_scope.py','tests/architecture/test_risk_static.py',
 'tests/architecture/test_venue_static.py','src/trader/config/keys.py',
 'src/trader/config/phase_gate.py','docs/GLOSSARY.md']
assert all(sha(CURRENT/p)==sha(A70/p) for p in scope_paths)

review={
 'status':'FINAL_INTEGRATED_BATCH_SOURCE_BOUNDARIES_REVIEWED_EVIDENCE_OPEN',
 'candidate_head_authority':'Parent frozen PR9 dddaf3b50576d68acd9c160b73c90c92e42835b2; file pins checked independently, no Git executed.',
 'source_pins':{r:sha(CURRENT/r) for r in prefixes},
 'budget_exact_old_AST_reduction':True,'changed_existing_budget_scopes':changed_budget,
 'unchanged_original_budget_test_definition_count':len(bt_old),
 'new_appended_budget_test_functions':new_budget_functions,
 'clock_and_teardown_findings':[
   'Clock helper first reads original owned corrected clock. A non-None corrected time is returned unchanged. Only unavailability invokes one existing native refresh_once, then original inputs.now stillraises if no corrected sample exists. No host UTC substitute, newendpoint, freshness/clockidentity/quota change.',
   'Exactlythree callsites: D1 fallback history end timestamp, depth corrected-time mapping boundary, virtual account snapshot time. Refresh is not permission to retimestamp old source publications; native original clock/repository/generation checks remain unchanged.',
   'Success stores the original real _preview CheckResult, awaits hub.stop in finally, exits resource context, then reads the native cumulative counter. Preview/hub-stop/resource failures do not reach final return. dataclasses.replace changes only used_request_weight; verdict/gaps remain actual native values.',
   'Default public resources creates fresh native default_budgets for this invocation; FUTURES and COIN_M share one native pool. Counter includes admitted bootstrap/hub/clock/teardown requests. Unknown sends stay charged, proved never-sent refunds subtractonce; foreign/rebuilt/different-number/weight receipts cannot adjust lifetime. No IP/header/window expiry resets the observation.',
   'The mutable refund mark is private trusted native receipt state, not new customer credentials or a cryptographic custody boundary. It remains shared by shallow copies, bounding valid refund idempotence. Public Ticket four positional arguments/repr/equality/hash stay compatible; native dedicated tests are pending/reused separately.',
 ],
 'domain13_rebind':{p:sha(CURRENT/p) for p in domain13},
 'historical_scope_review_sha256':'241e17e1ba17c4e6b4c630876cb97f1a302b0266659368a9bcf494c35e51201e',
 'protected18_INDEP02_and_manifest_exact':protected,
 'scope_invariant_definition_paths_unchanged_A70':{p:sha(CURRENT/p) for p in scope_paths},
 'invariant_coverage_rebind':{
   'INV02':'Stop/loss/liquidation financial kernels and original named oracles are exact13; no changed clock/meter function edits stops or liquidation.',
   'INV05':'Sizing/recheck/domain functions and Fraction oracles exact13; telemetry does not enter risk fraction or size. No realized-loss/drawdown sizing new input.',
   'INV06':'Limit-set application/hash/version paths exact13; meter modifies no registry/limits/default/source. Corrected clock remains native fail-closed and makes no approval.',
   'INV17':'Benchmark/source scanner/constants and original named schema-negative oracles exact. Added helper/counter introduces no benchmark field or free-text financial judgment.',
   'GUARD-FENCE':'Original guard kernel/protected frozen properties/INDEP02 oracle and both target producer scope proof remainexact. No caller-supplied judgment or LIVE authority added. Native15/G6 proof retained onoriginal source, not replayed or donatednewcredit.'},
 'scope_review_conclusion':'No new direct vault/signing/read_adapter/trader_safebox import, signedendpoint/write/custody capability, ceiling path, restrictedgrant or SCOPE-TRADE addition in the new2production deltas. Existing scoped scanner/guard tests remain exactA70 and final authoritative gate must provide actual results.',
 'source_issues':[],
 'actual_evidence_open':['Native corrected-clock2 result','Native lifetime-meter16 result','One actual postrepair public command verdict/whole-run weight','Final same-tree gatepair and actual40-property thorough terminalstats','Finalsource/report consistency and complete1031-obligation disposition/ROOTformal H4 acceptance'],
 'no_blanket_replay':'This rebinds original conditional reviews and final exact13/scope pins. Old1005 accepted native sources/statuses remain unchanged. No1005 test/mutant replay or additional own20 credit.',
 'execution':{'project_imports':0,'tests':0,'mutants':0,'docker':0,'git':0,'tracked_writes':0},
 'formal_phase_acceptance':False}
out=HERE/'source-review.json'
out.write_text(json.dumps(review,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'source_issues':[],'evidence':'OPEN'}))
