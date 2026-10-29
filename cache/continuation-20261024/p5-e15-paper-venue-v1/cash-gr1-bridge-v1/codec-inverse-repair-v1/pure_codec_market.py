from pathlib import Path
import ast,json,sys,hashlib,traceback
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType,SimpleNamespace
from typing import Any
from pydantic import TypeAdapter,ValidationError
r=Path("C:/Users/NSDAA/.codex/worktrees/p5-dispatch-runtime/CRYPTO")
q=Path(__file__).parent
sys.path.insert(0,str(r/"src"))
def audit(event,args):
 if event=="import" and (args[0]=="fcntl" or str(args[0]).startswith("trader.store")):
  raise RuntimeError("PURE_CODEC_MARKET_MUST_NOT_IMPORT_STORE_OR_FCNTL")
sys.addaudithook(audit)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def parsed(path):return ast.parse((r/path).read_text(encoding="utf-8"))
def imports(path,ns):
 nodes=[n for n in parsed(path).body if isinstance(n,ast.ImportFrom) and n.module and (n.module.startswith("trader_domain.") or n.module in {"trader.adapters.paper.market","trader.adapters.paper.wire","trader.adapters.paper.state"})]
 exec(compile(ast.Module(body=nodes,type_ignores=[]),path+"::pureimports","exec"),ns)
def load(path,name,ns):
 node=next(n for n in parsed(path).body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name==name)
 exec(compile(ast.Module(body=[node],type_ignores=[]),path+"::"+name,"exec"),ns)
ns={"D":Decimal,"Decimal":Decimal,"Any":Any,"Rig":SimpleNamespace}
for path in ["tests/unit/sim/__init__.py","tests/unit/paper/__init__.py","tests/unit/paper/test_financial_root.py","tests/unit/domain/market_support.py"]:imports(path,ns)
ns["NOW"]=1_800_000_000_000_000_000
ns["PERPETUAL_DELIVERY_MS"]=4_133_404_800_000
load("tests/unit/sim/__init__.py","profile",ns);ns["sim_profile"]=ns["profile"]
load("tests/unit/sim/__init__.py","frame",ns)
load("tests/unit/paper/test_financial_root.py","inverse_profile",ns)
load("tests/unit/paper/__init__.py","order",ns)
load("tests/unit/domain/market_support.py","make_record",ns)
for name in ["Inputs","Faults","Intents"]:load("tests/unit/paper/__init__.py",name,ns)
for name in ["InverseInputs","configure_inverse_market"]:load("tests/unit/paper/test_financial_root.py",name,ns)
# Exact existing independent fixture ceiling/step constructors, with original constants.
riskns={"D":Decimal,"NOW":1_000_000_000_000,"SHA":"a"*64}
imports("tests/unit/risk/test_ceilings.py",riskns);riskns["BINANCE"]=riskns["VenueId"].BINANCE
for name in ["_ceiling","_steps"]:load("tests/unit/risk/test_ceilings.py",name,riskns)
ns["_ceiling"],ns["_steps"]=riskns["_ceiling"],riskns["_steps"]
p=ns["inverse_profile"]();ns.update({"profiles":(p,),"wallet":"1","collateral":"0.01","inverse":True})
rigfn=next(n for n in parsed("tests/unit/paper/test_financial_root.py").body if isinstance(n,ast.FunctionDef) and n.name=="financial_rig")
policyassign=next(n for n in ast.walk(rigfn) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="policy" for t in n.targets))
exec(compile(ast.Module(body=[policyassign],type_ignores=[]),"actual_financial_rig::policy","exec"),ns)
from trader_domain.paper_financial import encode_financial,decode_financial,derive_financial,FinancialError,PaperFinancialPolicy,PaperFinancialInputs,PaperPoolPrice,PaperFundingForecast,PaperIntentFinancial,PaperCashFlow
from trader_domain.paper_ports import encode_transition
from trader_domain.paper_cash import PaperCashPart,PaperCashScalarUnavailableError,asset_dimensions
policy=ns["policy"];original_maps=(policy.ceilings.values,policy.ceilings.f_v,policy.steps.venues)
assert any(type(v) is MappingProxyType for v in original_maps)
policybytes=encode_financial(policy);policy2=TypeAdapter(PaperFinancialPolicy).validate_json(policybytes,strict=True)
assert encode_financial(policy2)==policybytes
assert original_maps==(policy.ceilings.values,policy.ceilings.f_v,policy.steps.venues)
assert any(type(v) is MappingProxyType for v in original_maps)
policyjson=json.loads(policybytes);assert set(policyjson)==set(PaperFinancialPolicy.model_fields)
assert set(policyjson["ceilings"]['values'])=={v.value for v in policy.ceilings.values}
# Pure actual inverse Market consumer: listing, mark, book, contract and owned-clock composition.
clock=ns["ManualClock"](ns["NOW"]);pure=SimpleNamespace(clock=clock);ns["configure_inverse_market"](pure,p)
assert pure.inputs.record.contract_size==p.contract_value==100
core=ns["VenueCore"](p,clock,wallet=Decimal(1),isolated_collateral=Decimal('.01'),leverage=10)
from trader.adapters.paper.state import capture_engine
prior=capture_engine(core,book_update_id=None,mark_event_ms=None,captured_utc_ns=clock.now_utc_ns())
observation=pure.market.observation(p,prior,pure.market.capture_clock(),max_age_ns=10**12)
assert observation.frame.mark_price==observation.frame.contract_price==20000
assert observation.frame.bids[0].price==19999 and observation.frame.asks[0].price==20000
# Actual public pure financial derivation and complete codec: no database/Store fixture imports.
def transition(operation,revision,contexts):
 state=ns["PaperState"](format_version=1,fill_model_version=1,calibration="UNCALIBRATED",scope=p.capabilities.scope,engines=(capture_engine(core,book_update_id=None,mark_event_ms=None,captured_utc_ns=clock.now_utc_ns()),),contexts=contexts,wire_counter=revision)
 orders,fills=ns["native_facts"](state)
 return ns["PaperTransition"](format_version=1,scope=state.scope,operation_id="PUBLIC-PURE-CODEC-"+str(revision),operation=operation,input_digest="9"*64,expected_revision=revision,utc_ns=clock.now_utc_ns(),state=state,orders=orders,fills=fills,events=(),wire_fault="NONE",reply_kind="NONE",reply_json="null")
def inputs(intents=(),flows=()):
 return PaperFinancialInputs(utc_ns=clock.now_utc_ns(),source="PUBLIC-PURE-CODEC-CUT",prices=(PaperPoolPrice(venue=p.capabilities.scope.venue_id,pool_id=policy.pools[0].pool_id,usd_price=Decimal(20000),utc_ns=clock.now_utc_ns(),source="PUBLIC-EXACT-INDEX"),),funding=(PaperFundingForecast(key=p.key,predicted_rate=Decimal(0),last_rate=Decimal(0),utc_ns=clock.now_utc_ns(),source="PUBLIC-ZERO-FORECAST"),),intents=intents,reservation_ledger=ns["ReservationLedger"](ns["RiskBook"].PAPER),flows=flows,day_openings=(),registered_authorities={})
firsttransition=transition("GENESIS",0,());first=derive_financial(policy,None,firsttransition,inputs())
assert decode_financial(encode_financial(first))==first
core.observe(observation.frame);clock.advance_ns(1)
req=ns["order"](p,price="19000");assert core.accept(req).executed_quantity==0
context=ns["Intents"]().context(req.dispatch_key);secondtransition=transition("SUBMIT_ORDER",1,(context,))
term=PaperIntentFinancial(dispatch_key=req.dispatch_key,is_fast=False,declared_stop=Decimal(18000))
flow=PaperCashFlow(flow_id="PUBLIC-PURE-NEGATIVE-VIRTUAL-FLOW",venue=p.capabilities.scope.venue_id,pool_id=policy.pools[0].pool_id,amount=Decimal('-.01'),usd_price=Decimal(20000),utc_ns=clock.now_utc_ns(),source="PUBLIC-EXPLICIT-VIRTUAL-CAPITAL")
cut=derive_financial(policy,first,secondtransition,inputs((term,),(flow,)))
encoded=encode_financial(cut);decoded=decode_financial(encoded);assert encode_financial(decoded)==encoded
assert decoded.transition_sha256==hashlib.sha256(encode_transition(secondtransition)).hexdigest()
assert decoded.previous_sha256==hashlib.sha256(encode_financial(first)).hexdigest()
assert type(decoded.account_graph.registered_authorities) is MappingProxyType
assert decoded.account_graph.book is ns["RiskBook"].PAPER
assert decoded.pools[0].external_flows_terms.fraction()==Fraction('-.01')
assert any(part.native_amount<0 for part in decoded.pools[0].wallet_terms.parts)
assert any(len(part.native_amount.as_tuple().digits)==400 for part in decoded.pools[0].pending_margin_terms.parts)
assert all(len(part.native_amount.as_tuple().digits)<=400 for part in decoded.pools[0].available_cash_terms.parts)
assert decoded.pools[0].available_cash_terms.root_sha256==cut.transition_sha256
assert decoded.pools[0].available_cash_terms.utc_ns==cut.inputs.utc_ns
assert decoded.pools[0].available_cash_terms.fraction()==Fraction('.99')-Fraction(decoded.pools[0].pending_margin)
try:decoded.pools[0].available_cash
except PaperCashScalarUnavailableError:pass
else:raise AssertionError('403scalar must remain unavailable')
# Explicit refusals at real input boundaries; no encoder repr/default/drop relaxation.
negative=[]
try:encode_financial(object())
except FinancialError:negative.append('foreign codec root')
else:raise AssertionError('foreign root accepted')
for amount in [Decimal('1'*401),Decimal('1e1024')]:
 try:PaperCashPart(component_id="INVALID",native_amount=amount,sign=1,unit="BTC",dimensions=asset_dimensions("BTC"),source_id="PUBLIC-INVALID",source_utc_ns=1,prefix_sha256="a"*64)
 except ValidationError:negative.append('400-or-1024 component bound')
 else:raise AssertionError('component bound widened')
try:PaperPoolPrice(venue=p.capabilities.scope.venue_id,pool_id=policy.pools[0].pool_id,usd_price=Decimal('1.'+'1'*40),utc_ns=clock.now_utc_ns(),source='PUBLIC-REAL41-REFUSED')
except ValidationError:negative.append('real40 unchanged')
else:raise AssertionError('real40 widened')
from trader_domain.canonical_json import canonical_bytes
bad=json.loads(encoded);bad['unclaimed_field']='PAPER';
try:decode_financial(canonical_bytes(bad))
except ValidationError:negative.append('unknown field refused')
else:raise AssertionError('field discarded')
# Original native H1 Fraction wire contract, compared to its existing typed adapter.
from trader_domain.risk_reservations import ReservationEvent,ReservationEventKind,OrderBinding
from trader_domain.paper_financial import _codec_typed
binding=OrderBinding(ns["RiskBook"].PAPER,p.key,None,req.client_id)
event=ReservationEvent(ReservationEventKind.FILL,"PUBLIC-PURE-FRACTION-WIRE",binding,Fraction(1,3),"b"*64)
reference=TypeAdapter(ReservationEvent).dump_json(event,warnings="error")
projected=canonical_bytes(_codec_typed(event,ReservationEvent))
assert json.loads(reference)==json.loads(projected)
assert TypeAdapter(ReservationEvent).validate_json(projected,strict=True)==event
fraction_parity=True
for fault in ("key","value"):
 badpolicy=TypeAdapter(PaperFinancialPolicy).validate_json(policybytes,strict=True)
 if fault=="key":badpolicy.ceilings.f_v[object()]=Decimal(".0006")
 else:badpolicy.ceilings.f_v[p.capabilities.scope.venue_id]=object()
 try:encode_financial(badpolicy)
 except (FinancialError,ValidationError,ValueError):negative.append("unsupported mapping "+fault+" refused")
 else:raise AssertionError("unknown "+fault+" serialized or dropped")
badtype=TypeAdapter(PaperFinancialPolicy).validate_json(policybytes,strict=True)
badtype.ceilings.f_v[p.capabilities.scope.venue_id]="0.0006"
try:encode_financial(badtype)
except (FinancialError,ValidationError,ValueError):negative.append("Pythonstr in nativeDecimal field refused BEFORE JSON normalization")
else:raise AssertionError("native field type normalized from string")
assert 'fcntl' not in sys.modules and all(not name.startswith('trader.store') for name in sys.modules)
result={'status':'PURE_ACTUAL_TYPED_POLICY_CUT_GRAPH_CODEC_AND_INVERSE_MARKET_GREEN_NOT_STORE_OR_LINUX_ACCEPTANCE','policy_sha256':hashlib.sha256(policybytes).hexdigest(),'cut_sha256':hashlib.sha256(encoded).hexdigest(),'policy_full_fields':sorted(policyjson),'policy_original_mappingproxy_unchanged':True,'cut_account_graph_and_policy_roundtrip_exact':True,'actual_inverse_ContractRecord_size':'100','actual_inverse_market_frame':{'mark':'20000','contract':'20000','bid':'19999','ask':'20000'},'original400_pending_piece':True,'signed_negative_flow_preserved':True,'scalar403_refused':True,'source_UTC_root_prefix_provenance_exact':True,'negative_refusals':negative,'original_H1_Fraction_typedwire_parity':fraction_parity,'Store_fcntl_pytest_Docker_imports_or_runs':0,'limitations':'No database/audit/restart/runtime/PAPER-RESTORED acceptance inferred; originalA65/39REDheld; onlyfailed39+concreteaffected thenfirstB110 requiregovernedrelease.'}
(q/'pure-codec-market-qualified.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result));print('proofsha',sha(q/'pure-codec-market-qualified.json'))
