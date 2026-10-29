from pathlib import Path
import ast,asyncio,json,sys,hashlib
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
r=Path("C:/Users/NSDAA/.codex/worktrees/p5-dispatch-runtime/CRYPTO")
q=Path(__file__).parent
sys.path.insert(0,str(r/"src"))
def audit(event,args):
 if event=="import" and (args[0]=="fcntl" or str(args[0]).startswith(("trader.store","tests."))):
  raise RuntimeError("DATA_ONLY_NO_STORE_FCNTL_TEST_IMPORT")
sys.addaudithook(audit)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def parsed(path):return ast.parse((r/path).read_text(encoding="utf-8"))
def imports(path,ns):
 nodes=[n for n in parsed(path).body if isinstance(n,ast.ImportFrom) and n.module and (n.module.startswith("trader_domain.") or n.module in {"trader.adapters.paper.market","trader.adapters.paper.wire","trader.adapters.paper.state","trader.adapters.paper.settings"})]
 exec(compile(ast.Module(body=nodes,type_ignores=[]),path+"::dataimports","exec"),ns)
def load(path,name,ns):
 node=next(n for n in parsed(path).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==name)
 exec(compile(ast.Module(body=[node],type_ignores=[]),path+"::"+name,"exec"),ns)
ns={"D":Decimal,"Decimal":Decimal,"Any":Any,"Rig":SimpleNamespace,"FinancialRig":SimpleNamespace}
for path in ["tests/unit/sim/__init__.py","tests/unit/paper/__init__.py","tests/unit/paper/test_financial_root.py","tests/unit/domain/market_support.py"]:imports(path,ns)
ns["NOW"]=1_800_000_000_000_000_000;ns["PERPETUAL_DELIVERY_MS"]=4_133_404_800_000
load("tests/unit/sim/__init__.py","profile",ns);ns["sim_profile"]=ns["profile"]
load("tests/unit/paper/__init__.py","profile",ns);base_profile=ns["profile"]()
load("tests/unit/domain/market_support.py","make_record",ns)
for name in ["Inputs","Faults","Intents"]:load("tests/unit/paper/__init__.py",name,ns)
for name in ["inverse_profile","second_profile","InverseInputs","configure_inverse_market"]:load("tests/unit/paper/test_financial_root.py",name,ns)
riskns={"D":Decimal,"NOW":1_000_000_000_000,"SHA":"a"*64};imports("tests/unit/risk/test_ceilings.py",riskns);riskns["BINANCE"]=riskns["VenueId"].BINANCE
for name in ["_ceiling","_steps"]:load("tests/unit/risk/test_ceilings.py",name,riskns)
ns["_ceiling"],ns["_steps"]=riskns["_ceiling"],riskns["_steps"]
clock=ns["ManualClock"](ns["NOW"])
basefn=next(n for n in parsed("tests/unit/paper/__init__.py").body if isinstance(n,ast.FunctionDef) and n.name=="rig")
settingsnode=next(n for n in basefn.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="settings" for t in n.targets))
ns.update(p=base_profile,collateral=".01")
exec(compile(ast.Module(body=[settingsnode],type_ignores=[]),"actual_rig_settings","exec"),ns)
data=SimpleNamespace(clock=clock,settings=ns["settings"])
ns.update(r=data,wallet=".01",collateral=".01",inverse=True,two_instruments=True)
financialfn=next(n for n in parsed("tests/unit/paper/test_financial_root.py").body if isinstance(n,ast.FunctionDef) and n.name=="financial_rig")
withnode=next(n for n in financialfn.body if isinstance(n,ast.With))
prefix=[]
for node in withnode.body:
 if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="source" for t in node.targets):break
 prefix.append(node)
exec(compile(ast.Module(body=prefix,type_ignores=[]),"actual_financial_rig_settings_complete_prefix","exec"),ns)
settings=data.settings
from trader.adapters.paper.venue import PaperVenue
from trader.adapters.paper.state import capture_engine,restore_engine
from trader_domain.canonical_json import canonical_bytes,loads_strict
from trader_domain.paper_ports import PaperSaved,PaperState,encode_state
from trader_domain.paper_cash import PaperCashScalarUnavailableError
from trader_domain.paper_financial import policy_hash
from trader_domain.risk_records import canonical_json,plain_object
settings_json=canonical_bytes(loads_strict(settings.model_dump_json(warnings="error").encode("utf-8")))
settings_ref=canonical_json(plain_object(loads_strict(settings.model_dump_json(warnings="error").encode("utf-8")))).encode("ascii")
assert settings_json==settings_ref
assert set(json.loads(settings_json))==set(type(settings).model_fields)
assert settings.financial_policy_sha256==policy_hash(ns["policy"])
cores=tuple(ns["VenueCore"](p,clock,wallet=Decimal('.01'),isolated_collateral=Decimal('.01'),leverage=10) for p in settings.profiles)
manual_state=PaperState(format_version=1,fill_model_version=1,calibration="UNCALIBRATED",scope=settings.scope,contexts=(),wire_counter=0,engines=tuple(capture_engine(c,book_update_id=None,mark_event_ms=None,captured_utc_ns=clock.now_utc_ns()) for c in cores))
class DataPort:
 def __init__(self):self.saved=[];self.scalar_refusal=False
 def latest(self,scope):return self.saved[-1] if self.saved else None
 def operation(self,scope,operation_id):return next((v for v in self.saved if v.transition.operation_id==operation_id),None)
 async def commit(self,t):
  assert t.expected_revision==len(self.saved)
  v=PaperSaved(transition=t,revision=len(self.saved)+1,sequence=len(self.saved)+1,audit_sequence=len(self.saved)+1,event_id="PUBLIC-DATA-GENESIS")
  self.saved.append(v);return v
 def financial_cut(self):
  if self.scalar_refusal:
   class RefusingPool:
    venue=settings.scope.venue_id;segment=settings.scope.segment;asset="BTC"
    @property
    def wallet(self):raise PaperCashScalarUnavailableError("PAPER_EXACT_CASH_COMPONENT_READER_REQUIRED")
   pools=(RefusingPool(),)
  else:pools=(SimpleNamespace(venue=settings.scope.venue_id,segment=settings.scope.segment,asset="BTC",wallet=Decimal('.01'),available_cash=Decimal('.01'),unrealized_pnl=Decimal(0)),)
  return SimpleNamespace(policy_sha256=settings.financial_policy_sha256,inputs=SimpleNamespace(utc_ns=clock.now_utc_ns()),pools=pools)
port=DataPort();venue=PaperVenue(settings,data.market,data.wire,port,ns["Intents"](),SimpleNamespace(),financial_store=port)
result=asyncio.run(venue.balances(deadline_ns=10**15))
assert result.snapshot[0].wallet_balance==Decimal('.01')
assert len(port.saved)==1
native=port.saved[0].transition
assert native.operation_id==native.operation=="GENESIS"
assert native.input_digest==hashlib.sha256(settings_json).hexdigest()
assert native.expected_revision==native.state.wire_counter==0
assert encode_state(native.state)==encode_state(manual_state)
assert native.utc_ns==clock.now_utc_ns()
assert native.orders==native.fills==native.events==()
profile_fields={}
for record,p in zip(native.state.engines,settings.profiles,strict=True):
 assert record.profile==p
 assert set(type(p).model_fields)==set(json.loads(p.model_dump_json(warnings="error")))
 cap=next(v for v in settings.capital if v.key==p.key)
 restored=restore_engine(record,data.market.capture_clock(),p,initial_wallet=cap.wallet,initial_collateral=cap.isolated_collateral,initial_leverage=cap.leverage)
 assert restored.export_state()==cores[settings.profiles.index(p)].export_state()
 profile_fields[p.key.symbol]=list(type(p).model_fields)
# Actual constructor runs the complete original identity/profile/time restoration path.
reopened=PaperVenue(settings,data.market,data.wire,port,ns["Intents"](),SimpleNamespace(),financial_store=port)
port.scalar_refusal=True;before=len(port.saved)
try:asyncio.run(reopened.balances(deadline_ns=10**15))
except PaperCashScalarUnavailableError:pass
else:raise AssertionError("scalar failure did not propagate before publish")
assert len(port.saved)==before
badvalues={name:getattr(settings,name) for name in type(settings).model_fields};badvalues["fault_rate"]=Decimal('.001')
badsettings=type(settings).model_validate(badvalues,strict=True)
try:PaperVenue(badsettings,data.market,data.wire,port,ns["Intents"](),SimpleNamespace(),financial_store=port)
except ValueError as error:assert str(error)=="original complete Paper configuration changed across restart"
else:raise AssertionError("changed full settings accepted")
assert "fcntl" not in sys.modules and all(not n.startswith(("trader.store","tests.")) for n in sys.modules)
proof={"status":"PURE_ACTUAL_PUBLIC_GENESIS_FULL_SETTINGS_STATE_PROFILE_PARITY_GREEN_DATA_PORT_ONLY","settings_all_fields":list(type(settings).model_fields),"settings_canonical_sha256":hashlib.sha256(settings_json).hexdigest(),"settings_public_codec_native_reference_bytes_exact":True,"two_profiles_all_fields":profile_fields,"state_bytes_native_GENESIS_equal_original_manual_initial_state":True,"operation_id":"GENESIS","revision":1,"wire_counter":0,"native_current_time_and_unobserved_budget_held":True,"no_extra_read_transition":True,"full_original_install_and_profile_restore_executed":True,"changed_valid_settings_refused":True,"scalar_unavailable_propagates_before_any_DataPort_commit":True,"fake_port_not_actual_Store_acceptance":True,"imports_Store_fcntl_tests":0,"pytest_Docker_or_DB_runs":0,"limitations":"Only the new actual public-GENESIS initialization path and complete DATA configuration/restore/parity; no financial math/audit/Store/restart/tail PASS inferred. FailedA2 then FIRSTB114 still require Root release."}
(q/"pure-public-genesis-qualified.json").write_text(json.dumps(proof,indent=2),encoding="utf-8")
print(json.dumps(proof));print("proofsha",sha(q/"pure-public-genesis-qualified.json"))
