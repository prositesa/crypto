from pathlib import Path
import ast,copy,json,sys,hashlib
from decimal import Decimal
from types import MappingProxyType,SimpleNamespace
from pydantic import PydanticErrorCodes,ValidationError
from pydantic_core import PydanticSerializationError
r=Path("C:/Users/NSDAA/.codex/worktrees/p5-dispatch-runtime/CRYPTO")
q=Path(__file__).parent
# Reuse only prior DATA builder definitions/imports; no old assertions/derivation/control replay.
recipe=(q.parent/"codec-inverse-repair-v1/pure_codec_market.py").read_text(encoding="utf-8")
prefix=recipe.split('policy=ns["policy"];original_maps=')[0]
exec(compile(prefix,"retained-pure-data-builders-only","exec"),globals())
from trader_domain.paper_financial import PaperFinancialInputs,PaperDayOpening,PaperPoolPrice,PaperCashFlow,FinancialError,copy_financial_inputs
from trader_domain.guard_wire import RegisteredAuthority,AuthorityKind,AuthoritySide
from trader.adapters.paper.state import capture_engine
clock=ns["ManualClock"](ns["NOW"])
core=ns["VenueCore"](p,clock,wallet=Decimal(1),isolated_collateral=Decimal(".01"),leverage=10)
core.observe(ns["frame"](now=clock.now_utc_ns(),mark="19000",contract="19000",bids=(("18999","100"),),asks=(("19000","100"),)))
req=ns["order"](p,price="19000")
assert core.accept(req).executed_quantity==1
original400=core.wallet
assert len(original400.as_tuple().digits)==400
context=ns["Intents"]().context(req.dispatch_key)
engine=capture_engine(core,book_update_id=None,mark_event_ms=None,captured_utc_ns=clock.now_utc_ns())
state=ns["PaperState"](format_version=1,fill_model_version=1,calibration="UNCALIBRATED",scope=p.capabilities.scope,engines=(engine,),contexts=(context,),wire_counter=0)
orders,fills=ns["native_facts"](state)
transition=ns["PaperTransition"](format_version=1,scope=state.scope,operation_id="PUBLIC-PURE-ACTUAL-CAPTURE",operation="GENESIS",input_digest="9"*64,expected_revision=0,utc_ns=clock.now_utc_ns(),state=state,orders=orders,fills=fills,events=(),wire_fault="NONE",reply_kind="NONE",reply_json="null")
day=clock.now_utc_ns()//86_400_000_000_000*86_400_000_000_000
opening=PaperDayOpening(venue=state.scope.venue_id,day_start_utc_ns=day,pools=(PaperPoolPrice(venue=state.scope.venue_id,pool_id="COIN_M:BTC",usd_price=Decimal(20000),utc_ns=day,source="PUBLIC-EXPLICIT-OPENING-QUOTE"),),marks=((p.key,Decimal(20000)),),source="PUBLIC-SYNTHETIC-CAPTURE-OPENING",window_start_utc_ns=day-1,window_end_utc_ns=day,window_sha256="4"*64,state_prefix=(state,))
authority=RegisteredAuthority(kind=AuthorityKind.PLAN,symbols=(p.key.symbol,),families=(p.family,),excluded_symbols=(),exclude_venues=(),sides=(AuthoritySide.LONG,),size_factor=Decimal(1),valid_until_utc_ns=clock.now_utc_ns()+1)
flow=PaperCashFlow(flow_id="PUBLIC-PURE-CAPTURE-NEGATIVE-FLOW",venue=state.scope.venue_id,pool_id="COIN_M:BTC",amount=Decimal("-.01"),usd_price=Decimal(20000),utc_ns=clock.now_utc_ns(),source="PUBLIC-DECLARED-NEGATIVE-VIRTUAL-CAPITAL")
def inputs(authorities):
 return PaperFinancialInputs(utc_ns=clock.now_utc_ns(),source="PUBLIC-FAKE-DATA-NOT-ISSUER",prices=opening.pools,funding=(),intents=(),reservation_ledger=ns["ReservationLedger"](ns["RiskBook"].PAPER),flows=(flow,),day_openings=(opening,),registered_authorities=authorities)
# Compile byte/AST-exact repository capture method only, avoiding its Windows-inapplicable Store imports.
repo_path="src/trader/store/repos/paper_financial.py"
def captured_class(path):
 root=ast.parse(path.read_text(encoding="utf-8"))
 owner=next(n for n in root.body if isinstance(n,ast.ClassDef) and n.name=="PaperFinancialRepository")
 node=next(n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name=="capture")
 c=ast.ClassDef(name="ActualRepositoryCapture",bases=[],keywords=[],body=[copy.deepcopy(node)],decorator_list=[])
 module=ast.fix_missing_locations(ast.Module(body=[c],type_ignores=[]))
 scope={"PaperTransition":ns["PaperTransition"],"PaperFinancialInputs":PaperFinancialInputs,"TypeAdapter":TypeAdapter,"copy_financial_inputs":copy_financial_inputs}
 exec(compile(module,str(path)+"::actual-capture-only","exec"),scope)
 return scope["ActualRepositoryCapture"],hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()
Capture,capture_ast=captured_class(r/repo_path)
Old,old_ast=captured_class(q/"before"/repo_path)
class DataSource:
 def __init__(self,value):self.value=value;self.calls=[]
 def capture(self,actual):
  assert actual is transition
  self.calls.append(actual)
  return self.value
def call(cls,value):
 source=DataSource(value);subject=cls();subject.source=source
 answer=subject.capture(transition)
 assert source.calls==[transition]
 return answer
first=inputs({})
try:call(Old,first)
except PydanticSerializationError as exc:
 assert "mappingproxy" in str(exc)
 old_failure="PydanticSerializationError:mappingproxy at actual capture body"
else:raise AssertionError("old actual capture did not reproduce pinned boundary")
checks=[]
for supplied in (first,inputs({"PUBLIC-SYNTHETIC-DATA-ONLY":authority})):
 captured=call(Capture,supplied)
 assert type(captured) is PaperFinancialInputs and captured is not supplied and captured==supplied
 assert type(captured.registered_authorities) is MappingProxyType
 assert captured.registered_authorities is not supplied.registered_authorities
 assert captured.day_openings[0] is not supplied.day_openings[0]
 assert captured.day_openings[0].state_prefix[0] is not supplied.day_openings[0].state_prefix[0]
 assert captured.day_openings[0].state_prefix[0].engines[0].wallet==original400
 assert captured.flows[0].amount==Decimal("-.01")
 assert captured.reservation_ledger==supplied.reservation_ledger and captured.reservation_ledger is not supplied.reservation_ledger
 assert set(vars(captured))==set(PaperFinancialInputs.model_fields)
 assert copy_financial_inputs(captured)==captured
 if supplied.registered_authorities:
  key="PUBLIC-SYNTHETIC-DATA-ONLY"
  assert captured.registered_authorities[key] is not supplied.registered_authorities[key]
  assert type(captured.registered_authorities[key].size_factor) is Decimal
 try:captured.registered_authorities["FOREIGN"]=authority
 except TypeError:pass
 else:raise AssertionError("copy became mutable")
 checks.append("actual capture empty authority" if not supplied.registered_authorities else "actual capture populated typed authority")
negative=[]
for value in (object(),dict(vars(first))):
 try:call(Capture,value)
 except FinancialError as exc:
  assert "NATIVE_INPUT_ROOT_REQUIRED" in str(exc);negative.append("exact public Inputs root")
 else:raise AssertionError("foreign root accepted")
bad=RegisteredAuthority(kind=AuthorityKind.PLAN,symbols=(p.key.symbol,),families=(p.family,),excluded_symbols=(),exclude_venues=(),sides=(AuthoritySide.LONG,),size_factor="1",valid_until_utc_ns=clock.now_utc_ns()+1)
try:
 bad_inputs=inputs({"PUBLIC-WRONG-PYTHON-SCALAR":bad})
 call(Capture,bad_inputs)
except (ValidationError,PydanticSerializationError,FinancialError):negative.append("wrong Python Decimal field refused before JSON normalization")
else:raise AssertionError("native Decimal string coerced by copy")
try:inputs({object():authority})
except ValidationError:negative.append("unknown authority key refused by original strict input schema")
else:raise AssertionError("foreign key accepted")
assert "fcntl" not in sys.modules and not any(n.startswith("trader.store") for n in sys.modules)
result={"status":"GREEN_PURE_ACTUAL_CAPTURE_BODY_PUBLIC_STRICT_INPUTS_CLONE_NOT_DATABASE_OR_NATIVE_ACCEPTANCE","capture_method_AST_sha256":capture_ast,"old_capture_AST_sha256":old_ast,"source_pins":{f:hashlib.sha256((r/f).read_bytes()).hexdigest() for f in ("src/trader_domain/paper_financial.py",repo_path)},"old_actual_capture_failure":old_failure,"positive":checks,"all_declared_fields_complete_canonical_roundtrip":True,"original_400_digit_native_wallet_preserved":str(original400),"negative_flow_preserved":"-0.01","H1_ledger_detached_native_shape":True,"prior_H1_Fraction_typedwire_proof_retained":"d06d0d397c66c6c360a857be2d0717eea9a16fd25291ecbd05612554b5c391fa","immutable_maps_and_nested_native_data_detached":True,"negative":negative,"Store_fcntl_Docker_pytest_DB_imports_or_runs":0,"no_publish_or_writer_access":True,"whole_PAPER_financial_RESTORED":False}
(q/"pure-capture-qualified.json").write_bytes((json.dumps(result,indent=2)+"\n").encode("utf-8"))
print(json.dumps(result))
