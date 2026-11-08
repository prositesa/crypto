"""Read immutable current source contracts only; no imports/runtime/branch edits."""
import ast
import hashlib
import json
import subprocess
from pathlib import Path

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-paper-issuer'
Q=Path(__file__).parent
OWN='eec81418a0621ea3fc75d1d13919d1959af68521'
DEP='1f21d4c807f6fdd2e19abe251db4ad1a7bd2e7d0'
def git(*args):
    return subprocess.check_output(['git',*args],cwd=W)
def source(ref,path):
    return git('show',f'{ref}:{path}')
def module(ref,path):
    return ast.parse(source(ref,path).decode('utf-8'))
def node(ref,path,cls,name):
    t=module(ref,path)
    parent=next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name==cls)
    return next(n for n in parent.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
def pin(ref,path,cls,name):
    n=node(ref,path,cls,name)
    return {'path':path,'class':cls,'method':name,'line':n.lineno,'signature':ast.unparse(n.args),'AST_sha256':hashlib.sha256(ast.dump(n).encode()).hexdigest()}
assert git('rev-parse','HEAD').decode().strip()==OWN
assert not git('status','--porcelain').strip()
incoming=git('diff','--name-only',OWN+'...'+DEP).decode().splitlines()
runtime='src/trader/sys/service/paper_runtime.py'
start=node(OWN,runtime,'NativePaperRuntime','start')
assert not any(isinstance(n,ast.Attribute) and n.attr=='activate_initial_async' for n in ast.walk(start))
assert any(isinstance(n,ast.Attribute) and n.attr=='bind_configuration' for n in ast.walk(start))
named=lambda t:{n.name:ast.dump(n) for n in t.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
ours,theirs=named(module(OWN,runtime)),named(module(DEP,runtime))
details={
 'grade':'READONLY_NEXT_CONSUMED_TEST_CONTRACT_NO_SOURCE_EDIT_OR_NATIVE',
 'current149':OWN,'actual_PR155_clean_local_and_GH_head':DEP,'PR155_state':'OPEN/DRAFT (verified gh pr view)',
 'effective_scope':{'P5_sha256':hashlib.sha256((R/'.cache/p5-design/PLAN.md').read_bytes()).hexdigest(),'brain_sha256':hashlib.sha256((R/'.cache/brain-design/PLAN.md').read_bytes()).hexdigest(),'scope':'Existing P5/P6 fresh nativePAPER prerequisite continuation/AM5 owner boundaries; no LIVE/Core exchange writes/ENTRY authority; no new plan feature.'},
 'before':{'fresh_initialS9':'7 distinct bounded ARM controls qualified; originalsetupcausesUNKNOWN preserved; generalS9OPEN','current155':'HF actual28+11+3=42distinct bounded / product153/current379testfix; Root result36c76b9e5e88bc5132341bd0a008d097fe9060fea8271a7ab3d033b7922278af; no replay/fresh42 claim','ACTIVE':'Actual start binds NativePaperConfigurationOwner in UNAVAILABLE state; original activate_initial_async is present, no startup activation call. Delivered API/default not composed, not missing implementation.'},
 'actual_contracts':[
   pin(OWN,runtime,'NativePaperRuntime','start'),
   pin(OWN,runtime,'NativePaperRuntime','restore_initial_risk'),
   pin(OWN,runtime,'NativePaperRuntime','_publish_configuration'),
   pin(OWN,'src/trader/risk/paper_config.py','NativePaperConfigurationOwner','activate_initial_async'),
   pin(DEP,'src/trader/admin/ctl/market_real_wiring.py','BinanceMarketWiring','paper_runtime'),
 ],
 'dependency':{'ordinary_development_merge_only_candidate':DEP,'incoming_paths':incoming,'Runtime_toplevel_nodes_from155_only':sorted(theirs.keys()-ours.keys()),'Runtime_current149only':sorted(ours.keys()-theirs.keys()),'Runtime_shared_nodes_differ':sorted(n for n in ours.keys()&theirs.keys() if ours[n]!=theirs[n]),'important':'Triple-dot actualincoming8 paths contain noRuntime/Engine/Store/FinancialSource/UIDENTRY source. Preserve all149S9/financial/schema/rootport guards and bothHF+AGENTS conflicts. No merge executed; Root exactlease first. Requalify actual package/definingoriginal imports/pins onunion; not blindold104 replay.'},
 'existing_controls_reuse':{'fresh_fixture':'tests/unit/service/test_native_paper_initial_state.py::actual_initial_case/initial_inputs: actual CoreStore/SystemClock/publicHTTPX2WS/GR1/NativePaperClock/initial2actors; nofake grants','legacy_active':'tests/unit/service/test_paper_runtime.py::test_native_configuration_full_activation_and_same_task_source_read (1450): existingprovisioned financial DATA and _DeclaredPublicClock, originalactivation/math proof reusable; not fresh-native-wire composition','current155_wire':'tests/unit/service/test_native_paper_market_clock.py::test_actual_paper_clock_market_and_funding_keep_one_native_financial_owner (263): genuine samePaperRoot/HTTPX2/WS/control but _financial preprovisioned beforeRisk; no freshGR1/S9 claim'},
 'smallest_proposed_owned_test_slice':{
   'files':'ONLY existingowned whole test_native_paper_initial_state.py after ordinary155dependency; no production code change proposed',
   'positive_FIRST':'genuine actual_initial_case -> original runtime.restore_initial_risk -> original owner.paper_configuration(PAPER) exact nativeowner/UNAVAILABLE -> await activate_initial_async -> actualACTIVEview with original configurationpublication/audit/complete selected fee+risk origin; verify originalsamePaperFULL/custody/currenthistory/financial+ledger unchanged; same-task actual capture_source_async retainsACTIVE. No privateavailability/state injection.',
   'native_current155_join':'Separate genuinelyconsumed companion: expose actual existingwiring instance fromfixture (not reconstructedsettings/donatedparts); asyncwith case.wiring.paper_runtime(case.clock) builds originalnativehub/source. Originalsourcecontroller is owner.market_source and actualborrowedClock/HTTP remainthroughclose; genuine calibration/publicRISK_LISTING/WS/refreshedfunding only. Root15542controls remainreuse boundaries, no fake market/cut/sourceDTO.',
   'subject_checks':'original complete configuration selection/fees equal actualloan/policy; all nativeclass/function/Task/Clock/Store/generation guards unchanged. Any genuine refusal remainsactualdebt; no fakeACTIVE/fixedflags/no new budgets.',
   'known_fixture_limit':'Currentfixture intentionally stops selected mark at actualbootstrap to drain original4s cut; it is not a continuous ENTRY market fixture. NewpostS9 positive must use genuine live peer/new receivedfacts asneeded through explicitRoot-approved fixtureflow, never restamp cached marks/widen4s/holdaDATAcut asauthority. Do not guess schedule remedy before measured failure.',
   'lease_required':'Root coordination beforedependencymerge/newtest edit; UID sixENTRYfiles untouched. E17/defaultcompiler consumedfactory belongsRoot. No native selflaunch.',
 },
 'acceptance_remaining':['Root source/integration review of exactnewtest/dependency','currentdefaultpregate+actualall-owner inputclosure','genuine freshACTIVEnativepositiveFIRST then exactnewrefusals/bridge asreleased','currentintegration/fullgates/verifiedmerges/defaultfactory/deployment/phase5-6'],
 'preparation_refusal':'Earlier inline AST comparison used literal\\n SyntaxError before read; corrected fixedscript only. No product import/execution or acceptance from failedprep.',
}
out=Q/'NEXT_ACTIVE_CURRENT155_PREFLIGHT_E11.json'
out.write_text(json.dumps(details,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'incoming_paths':incoming,'original_activation':details['actual_contracts'][3],'source_changes':0,'native':0}))
